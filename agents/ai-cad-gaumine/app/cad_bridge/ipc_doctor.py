"""Read-only IPC & environment diagnostic helper ("IPC Doctor")."""

from __future__ import annotations

import importlib.util
import sys
from typing import Any

from app.cad_bridge.base import ActionResult, CadAdapter
from app.cad_bridge.dotnet_ipc import DotNetIpcCadAdapter
from app.config import AppConfig

REQUIRED_PACKAGES: tuple[str, ...] = (
    "customtkinter",
    "PIL",
    "pypdf",
    "openpyxl",
)


def _read_bridge_level(cad: CadAdapter) -> str | None:
    attr = getattr(cad, "bridge_level", None)
    if callable(attr):
        try:
            val = attr()
            return str(val) if val is not None else None
        except Exception:  # noqa: BLE001
            return None
    if attr is not None:
        return str(attr)
    return None


def _is_stale_bundle_error(exc: Exception) -> bool:
    code = str(getattr(exc, "code", "")).upper()
    msg = str(exc).lower()
    if code in {"METHOD_NOT_FOUND", "UNKNOWN_METHOD", "UNSUPPORTED_METHOD", "INVALID_HANDSHAKE"}:
        return True
    stale_tokens = (
        "method not found",
        "unknown method",
        "not implemented",
        "-32601",
        "inspect_qa_issues",
        "stale",
        "unsupported",
    )
    return any(tok in msg for tok in stale_tokens)


def run_ipc_doctor(
    cad: CadAdapter, config: AppConfig | None = None
) -> ActionResult:
    """Run strictly read-only environment, CAD connection, and IPC/.bundle checks."""
    del config  # Reserved for future config-level diagnostics (read-only).

    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    packages: dict[str, bool] = {}
    missing_packages: list[str] = []
    for pkg in REQUIRED_PACKAGES:
        found = importlib.util.find_spec(pkg) is not None
        packages[pkg] = found
        if not found:
            missing_packages.append(pkg)

    issues: list[str] = []
    hints: list[str] = []

    if missing_packages:
        missing_str = ", ".join(missing_packages)
        issues.append(f"Thiếu thư viện Python: {missing_str}")
        hints.append("Chạy lại CAI_DAT_VA_TAO_ICON.bat để cài đủ thư viện.")

    adapter_name = type(cad).__name__
    try:
        connected = bool(cad.is_connected())
    except Exception as exc:  # noqa: BLE001
        connected = False
        issues.append(f"Lỗi kiểm tra kết nối CAD: {exc}")

    drawing_name = ""
    unit_status = ""
    bridge_level = _read_bridge_level(cad)
    qa_probe_ok: bool | None = None
    bundle_stale = False
    ping_info: dict[str, Any] | None = None

    if connected:
        try:
            state = cad.get_drawing_state()
            drawing_name = state.drawing_name or "(Chưa có tên)"
            unit_status = state.unit_status or ""
            if not state.connected:
                connected = False
                issues.append("AutoCAD chưa sẵn sàng hoặc không có bản vẽ đang mở.")
        except Exception as exc:  # noqa: BLE001
            issues.append(f"Không đọc được trạng thái bản vẽ: {exc}")

        if unit_status.upper() == "UNKNOWN":
            issues.append("Đơn vị bản vẽ chưa xác định (UNKNOWN).")
            hints.append("Chạy lệnh UNITS trong AutoCAD để đặt đơn vị (mm/m).")

        # Read-only ping probe if adapter exposes ping()
        ping_fn = getattr(cad, "ping", None)
        if callable(ping_fn):
            try:
                ping_res = ping_fn()
                if isinstance(ping_res, dict):
                    ping_info = ping_res
                    if not bridge_level and ping_res.get("bridge_level"):
                        bridge_level = str(ping_res["bridge_level"])
            except Exception as exc:  # noqa: BLE001
                bundle_stale = _is_stale_bundle_error(exc)
                issues.append(f"Lỗi probe ping IPC: {exc}")
                hints.append("Bấm 'Cài Plugin' để cập nhật .bundle rồi khởi động lại AutoCAD.")

        # Read-only QA probe
        qa_fn = getattr(cad, "inspect_qa_issues", None)
        if callable(qa_fn):
            try:
                qa_fn()
                qa_probe_ok = True
            except Exception as exc:  # noqa: BLE001
                qa_probe_ok = False
                if _is_stale_bundle_error(exc) or isinstance(cad, DotNetIpcCadAdapter):
                    bundle_stale = True
                    issues.append(
                        f"Plugin .bundle cũ hoặc chưa hỗ trợ cad.inspect_qa_issues ({exc})."
                    )
                    hints.append("Bấm 'Cài Plugin' để cài mới .bundle rồi mở lại AutoCAD.")
                else:
                    issues.append(f"Probe cad.inspect_qa_issues thất bại: {exc}")
    else:
        issues.append("Chưa kết nối AutoCAD.")
        if isinstance(cad, DotNetIpcCadAdapter):
            hints.append(
                "Mở AutoCAD + bản vẽ, đảm bảo đã bấm 'Cài Plugin' (nếu thiếu .bundle), rồi bấm 'Kết nối AutoCAD đang mở'."
            )
        else:
            hints.append("Mở AutoCAD + bản vẽ rồi bấm 'Kết nối AutoCAD đang mở'.")

    # Build concise Vietnamese diagnostic report
    status_tag = "OK" if not issues else f"Cần kiểm tra ({len(issues)} vấn đề)"
    pkg_summary = (
        f"đủ ({len(REQUIRED_PACKAGES)}/{len(REQUIRED_PACKAGES)})"
        if not missing_packages
        else f"thiếu {', '.join(missing_packages)}"
    )
    lines = [
        f"[IPC Doctor] {status_tag}",
        f"- Python {py_ver} | Thư viện: {pkg_summary}",
    ]
    if connected:
        unit_label = unit_status or "N/A"
        lines.append(
            f"- CAD: Đã kết nối ({adapter_name}) | Bản vẽ: {drawing_name} | Đơn vị: {unit_label}"
        )
    else:
        lines.append(f"- CAD: Chưa kết nối ({adapter_name})")

    ipc_parts: list[str] = []
    if bridge_level:
        ipc_parts.append(f"Cầu nối: {bridge_level}")
    if qa_probe_ok is True:
        ipc_parts.append("inspect_qa_issues: OK")
    elif qa_probe_ok is False:
        ipc_parts.append("inspect_qa_issues: Lỗi/.bundle cũ" if bundle_stale else "inspect_qa_issues: Lỗi")
    if ipc_parts:
        lines.append("- " + " | ".join(ipc_parts))

    if issues:
        lines.append("Vấn đề:")
        for item in issues:
            lines.append(f"  • {item}")
    if hints:
        lines.append("Gợi ý khắc phục:")
        for hint in dict.fromkeys(hints):
            lines.append(f"  → {hint}")

    return ActionResult(
        ok=len(issues) == 0,
        message="\n".join(lines),
        data={
            "python_version": py_ver,
            "packages": packages,
            "missing_packages": missing_packages,
            "adapter": adapter_name,
            "connected": connected,
            "drawing_name": drawing_name,
            "unit_status": unit_status,
            "bridge_level": bridge_level,
            "qa_probe_ok": qa_probe_ok,
            "bundle_stale": bundle_stale,
            "ping_info": ping_info,
            "issues": issues,
            "hints": list(dict.fromkeys(hints)),
        },
    )
