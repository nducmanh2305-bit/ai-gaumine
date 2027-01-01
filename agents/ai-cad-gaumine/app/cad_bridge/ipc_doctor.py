"""Read-only IPC & environment diagnostics ("IPC Doctor", Idea #16 step 1)."""

from __future__ import annotations

import importlib.util
import platform
import sys
from dataclasses import dataclass, field
from typing import Any, Callable

from app.cad_bridge.base import CadAdapter

DEFAULT_PACKAGES: tuple[tuple[str, str], ...] = (
    ("openpyxl", "Xuất BOQ Excel (.xlsx)"),
    ("fitz", "Đọc PDF bằng PyMuPDF"),
    ("pypdf", "Đọc PDF dự phòng (pypdf)"),
    ("customtkinter", "Giao diện Desktop UI"),
    ("PIL", "Chụp màn hình / xử lý ảnh (Pillow)"),
)

_OUTDATED_MARKERS = (
    "unknown_method",
    "method not found",
    "unsupported method",
    "-32601",
    "not implemented",
)


@dataclass
class DoctorCheck:
    """Single read-only diagnostic check item."""

    name: str
    status: str  # "OK" | "WARN" | "FAIL"
    detail: str


@dataclass
class DoctorReport:
    """Aggregated read-only diagnostic report."""

    checks: list[DoctorCheck] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(c.status != "FAIL" for c in self.checks)

    @property
    def summary_counts(self) -> dict[str, int]:
        counts = {"OK": 0, "WARN": 0, "FAIL": 0}
        for c in self.checks:
            counts[c.status] = counts.get(c.status, 0) + 1
        return counts

    def format_report(self) -> str:
        counts = self.summary_counts
        lines = [
            f"IPC Doctor — OK: {counts['OK']} | WARN: {counts['WARN']} | FAIL: {counts['FAIL']}",
            "-" * 48,
        ]
        for c in self.checks:
            lines.append(f"[{c.status}] {c.name}: {c.detail}")
        return "\n".join(lines)


def _default_has_module(module_name: str) -> bool:
    return importlib.util.find_spec(module_name) is not None


def _is_outdated_bundle_message(text: str) -> bool:
    low = text.lower()
    return any(marker in low for marker in _OUTDATED_MARKERS)


def run_ipc_doctor(
    cad: CadAdapter | None = None,
    *,
    packages: tuple[tuple[str, str], ...] = DEFAULT_PACKAGES,
    has_module: Callable[[str], bool] = _default_has_module,
) -> DoctorReport:
    """Run read-only diagnostics on Python env, packages, and active CAD bridge.

    Never writes files, never installs packages, and never mutates the CAD drawing.
    """
    report = DoctorReport()

    # 1. Python environment
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    report.checks.append(
        DoctorCheck(
            name="Python",
            status="OK",
            detail=f"{py_ver} ({platform.system()}) — {sys.executable}",
        )
    )

    # 2. Required / optional Python packages
    for mod_name, purpose in packages:
        present = bool(has_module(mod_name))
        if present:
            report.checks.append(
                DoctorCheck(name=f"Gói {mod_name}", status="OK", detail=f"Sẵn sàng ({purpose})")
            )
        else:
            # pypdf is fallback when PyMuPDF is missing; others warn clearly.
            status = "WARN"
            report.checks.append(
                DoctorCheck(
                    name=f"Gói {mod_name}",
                    status=status,
                    detail=f"Chưa cài ({purpose})",
                )
            )

    # 3. CAD bridge & read-only capability probe
    if cad is None:
        report.checks.append(
            DoctorCheck(
                name="Cầu nối AutoCAD",
                status="WARN",
                detail="Chưa khởi tạo adapter CAD.",
            )
        )
        return report

    adapter_name = type(cad).__name__
    bridge_level = getattr(cad, "bridge_level", None)
    connected = False
    try:
        connected = bool(cad.is_connected())
    except Exception as exc:  # pragma: no cover - defensive read-only guard
        report.checks.append(
            DoctorCheck(
                name="Cầu nối AutoCAD",
                status="FAIL",
                detail=f"{adapter_name}: lỗi kiểm tra kết nối ({exc})",
            )
        )
        return report

    if not connected:
        last_err = str(getattr(cad, "last_error", "") or "").strip()
        detail = f"{adapter_name}: chưa kết nối AutoCAD đang mở."
        if last_err:
            detail += f" Lỗi gần nhất: {last_err}"
        report.checks.append(DoctorCheck(name="Cầu nối AutoCAD", status="WARN", detail=detail))
        return report

    meta_parts = [adapter_name]
    if bridge_level:
        meta_parts.append(f"level={bridge_level}")
    session_id = getattr(cad, "session_id", None)
    if session_id:
        meta_parts.append(f"session={session_id}")
    doc_id = getattr(cad, "document_id", None)
    if doc_id:
        meta_parts.append(f"doc={doc_id}")
    report.checks.append(
        DoctorCheck(
            name="Cầu nối AutoCAD",
            status="OK",
            detail="Đã kết nối — " + ", ".join(meta_parts),
        )
    )

    # 4. Read-only probe for QA IPC capability (detects outdated .bundle plugin)
    probe_fn: Any = getattr(cad, "inspect_qa_issues", None)
    if callable(probe_fn):
        try:
            res = probe_fn()
            # Real adapters (MockCadAdapter / DotNetIpcCadAdapter) return QaIssuesSummary directly.
            if hasattr(res, "dim_override_count") or getattr(res, "ok", False):
                report.checks.append(
                    DoctorCheck(
                        name="Probe cad.inspect_qa_issues",
                        status="OK",
                        detail="Hàm QA read-only phản hồi tốt.",
                    )
                )
            elif hasattr(res, "ok"):
                msg = str(getattr(res, "message", "") or "không phản hồi")
                if _is_outdated_bundle_message(msg):
                    report.checks.append(
                        DoctorCheck(
                            name="Probe cad.inspect_qa_issues",
                            status="FAIL",
                            detail=(
                                "Phát hiện plugin .bundle cũ chưa hỗ trợ cad.inspect_qa_issues. "
                                "Hãy bấm 'Cài Plugin' và mở lại AutoCAD."
                            ),
                        )
                    )
                else:
                    report.checks.append(
                        DoctorCheck(
                            name="Probe cad.inspect_qa_issues",
                            status="WARN",
                            detail=f"Chưa đọc được QA: {msg}",
                        )
                    )
            else:
                report.checks.append(
                    DoctorCheck(
                        name="Probe cad.inspect_qa_issues",
                        status="WARN",
                        detail=f"Phản hồi QA không đúng định dạng: {type(res).__name__}",
                    )
                )
        except Exception as exc:
            err_text = f"{getattr(exc, 'code', '')} {exc}".strip()
            if _is_outdated_bundle_message(err_text):
                report.checks.append(
                    DoctorCheck(
                        name="Probe cad.inspect_qa_issues",
                        status="FAIL",
                        detail=(
                            "Phát hiện plugin .bundle cũ chưa hỗ trợ cad.inspect_qa_issues. "
                            "Hãy bấm 'Cài Plugin' và mở lại AutoCAD."
                        ),
                    )
                )
            else:
                report.checks.append(
                    DoctorCheck(
                        name="Probe cad.inspect_qa_issues",
                        status="WARN",
                        detail=f"Lỗi gọi probe read-only: {exc}",
                    )
                )
    else:
        report.checks.append(
            DoctorCheck(
                name="Probe cad.inspect_qa_issues",
                status="WARN",
                detail="Adapter hiện tại không hỗ trợ inspect_qa_issues.",
            )
        )

    return report
