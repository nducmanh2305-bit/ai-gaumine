"""Unit tests for read-only IPC Doctor (Idea #16 step 1)."""

from __future__ import annotations

import unittest

from app.cad_bridge.base import ActionResult
from app.cad_bridge.ipc_doctor import run_ipc_doctor
from app.cad_bridge.mock_adapter import MockCadAdapter


class _FakeIpcAdapter:
    def __init__(self, *, connected: bool = True, qa_result: ActionResult | None = None, last_error: str = ""):
        self._connected = connected
        self._qa_result = qa_result or ActionResult(ok=True, message="QA ok")
        self.bridge_level = "L1"
        self.session_id = "sess-1"
        self.document_id = "doc-1"
        self.last_error = last_error

    def is_connected(self) -> bool:
        return self._connected

    def inspect_qa_issues(self) -> ActionResult:
        return self._qa_result


class TestIpcDoctor(unittest.TestCase):
    def test_no_adapter_warns_without_failing(self) -> None:
        report = run_ipc_doctor(None, has_module=lambda _: True)
        self.assertTrue(report.ok)
        self.assertEqual(report.summary_counts["WARN"], 1)
        self.assertIn("Chưa khởi tạo adapter CAD", report.format_report())

    def test_disconnected_adapter_reports_last_error(self) -> None:
        cad = _FakeIpcAdapter(connected=False, last_error="pipe not found")
        report = run_ipc_doctor(cad, has_module=lambda _: True)  # type: ignore[arg-type]
        self.assertTrue(report.ok)
        text = report.format_report()
        self.assertIn("chưa kết nối AutoCAD", text)
        self.assertIn("pipe not found", text)

    def test_missing_packages_reported_as_warn(self) -> None:
        report = run_ipc_doctor(None, has_module=lambda name: name != "openpyxl")
        self.assertTrue(report.ok)
        pkg_checks = [c for c in report.checks if c.name == "Gói openpyxl"]
        self.assertEqual(len(pkg_checks), 1)
        self.assertEqual(pkg_checks[0].status, "WARN")
        self.assertIn("Chưa cài", pkg_checks[0].detail)

    def test_healthy_mock_adapter_passes_probe(self) -> None:
        cad = MockCadAdapter()
        cad.connect()
        report = run_ipc_doctor(cad, has_module=lambda _: True)
        self.assertTrue(report.ok)
        self.assertEqual(report.summary_counts["FAIL"], 0)
        self.assertIn("[OK] Probe cad.inspect_qa_issues", report.format_report())

    def test_outdated_bundle_detected_as_fail(self) -> None:
        cad = _FakeIpcAdapter(
            connected=True,
            qa_result=ActionResult(ok=False, message="RPC -32601: Method not found: cad.inspect_qa_issues"),
        )
        report = run_ipc_doctor(cad, has_module=lambda _: True)  # type: ignore[arg-type]
        self.assertFalse(report.ok)
        self.assertEqual(report.summary_counts["FAIL"], 1)
        text = report.format_report()
        self.assertIn("plugin .bundle cũ", text)
        self.assertIn("Cài Plugin", text)

    def test_non_outdated_qa_error_warns_only(self) -> None:
        cad = _FakeIpcAdapter(
            connected=True,
            qa_result=ActionResult(ok=False, message="Bản vẽ đang bận"),
        )
        report = run_ipc_doctor(cad, has_module=lambda _: True)  # type: ignore[arg-type]
        self.assertTrue(report.ok)
        self.assertEqual(report.summary_counts["WARN"], 1)

    def test_outdated_bundle_exception_detected_as_fail(self) -> None:
        from app.cad_bridge.dotnet_ipc import IpcBridgeError

        class _RaisingIpcAdapter(_FakeIpcAdapter):
            def inspect_qa_issues(self) -> ActionResult:
                raise IpcBridgeError("UNKNOWN_METHOD", "cad.inspect_qa_issues not supported")

        cad = _RaisingIpcAdapter(connected=True)
        report = run_ipc_doctor(cad, has_module=lambda _: True)  # type: ignore[arg-type]
        self.assertFalse(report.ok)
        self.assertEqual(report.summary_counts["FAIL"], 1)
        self.assertIn("plugin .bundle cũ", report.format_report())


if __name__ == "__main__":
    unittest.main()
