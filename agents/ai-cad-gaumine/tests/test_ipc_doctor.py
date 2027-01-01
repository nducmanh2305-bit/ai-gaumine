"""Unit tests for read-only IPC Doctor diagnostics."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from app.cad_bridge import MockCadAdapter, run_ipc_doctor
from app.cad_bridge.base import DrawingState, QaIssuesSummary
from app.cad_bridge.dotnet_ipc import DotNetIpcCadAdapter, IpcBridgeError


class _FakeTransport:
    def open(self, pipe_name: str, timeout: float) -> None:
        pass

    def close(self) -> None:
        pass

    def send_and_receive(self, payload_line: bytes, timeout: float) -> bytes:
        return b"{}"


class _FakeConnectedIpcAdapter(MockCadAdapter):
    def __init__(self, *, bridge_level: str = "L0", fail_qa: Exception | None = None, fail_ping: Exception | None = None) -> None:
        super().__init__()
        self.connect()
        self._bridge_level = bridge_level
        self._fail_qa = fail_qa
        self._fail_ping = fail_ping

    @property
    def bridge_level(self) -> str:
        return self._bridge_level

    def ping(self) -> dict[str, object]:
        if self._fail_ping is not None:
            raise self._fail_ping
        return {"bridge_level": self._bridge_level, "read_only": self._bridge_level == "L0"}

    def get_drawing_state(self) -> DrawingState:
        state = super().get_drawing_state()
        state.unit_status = "KNOWN"
        return state

    def inspect_qa_issues(self) -> QaIssuesSummary:
        if self._fail_qa is not None:
            raise self._fail_qa
        return QaIssuesSummary()


class TestIpcDoctor(unittest.TestCase):
    def test_connected_all_packages_present_ok(self) -> None:
        cad = _FakeConnectedIpcAdapter(bridge_level="L1")
        with patch("app.cad_bridge.ipc_doctor.importlib.util.find_spec", return_value=object()):
            res = run_ipc_doctor(cad)

        self.assertTrue(res.ok, res.message)
        self.assertEqual(res.data["missing_packages"], [])
        self.assertTrue(res.data["connected"])
        self.assertEqual(res.data["bridge_level"], "L1")
        self.assertTrue(res.data["qa_probe_ok"])
        self.assertFalse(res.data["bundle_stale"])
        self.assertIn("[IPC Doctor] OK", res.message)
        self.assertIn("inspect_qa_issues: OK", res.message)

    def test_disconnected_mock_and_dotnet_ipc(self) -> None:
        mock_cad = MockCadAdapter()
        mock_cad.disconnect()
        with patch("app.cad_bridge.ipc_doctor.importlib.util.find_spec", return_value=object()):
            res_mock = run_ipc_doctor(mock_cad)
        self.assertFalse(res_mock.ok)
        self.assertFalse(res_mock.data["connected"])
        self.assertIn("Chưa kết nối AutoCAD", res_mock.message)

        ipc_cad = DotNetIpcCadAdapter(pipe_name="test-pipe", transport=_FakeTransport())
        with patch("app.cad_bridge.ipc_doctor.importlib.util.find_spec", return_value=object()):
            res_ipc = run_ipc_doctor(ipc_cad)
        self.assertFalse(res_ipc.ok)
        self.assertFalse(res_ipc.data["connected"])
        self.assertIn("Cài Plugin", res_ipc.message)

    def test_missing_packages_simulation_hints_installer(self) -> None:
        cad = _FakeConnectedIpcAdapter()

        def fake_find_spec(name: str) -> object | None:
            if name in {"customtkinter", "openpyxl"}:
                return None
            return object()

        with patch("app.cad_bridge.ipc_doctor.importlib.util.find_spec", side_effect=fake_find_spec):
            res = run_ipc_doctor(cad)

        self.assertFalse(res.ok)
        self.assertEqual(res.data["missing_packages"], ["customtkinter", "openpyxl"])
        self.assertIn("CAI_DAT_VA_TAO_ICON.bat", res.message)

    def test_stale_bundle_probe_handling(self) -> None:
        cad = _FakeConnectedIpcAdapter(
            bridge_level="L0",
            fail_qa=IpcBridgeError("METHOD_NOT_FOUND", "Method cad.inspect_qa_issues not found"),
        )
        with patch("app.cad_bridge.ipc_doctor.importlib.util.find_spec", return_value=object()):
            res = run_ipc_doctor(cad)

        self.assertFalse(res.ok)
        self.assertTrue(res.data["bundle_stale"])
        self.assertFalse(res.data["qa_probe_ok"])
        self.assertIn("Cài Plugin", res.message)
        self.assertIn("cad.inspect_qa_issues", res.message)

    def test_unknown_units_warns_units_command(self) -> None:
        cad = _FakeConnectedIpcAdapter()
        with (
            patch("app.cad_bridge.ipc_doctor.importlib.util.find_spec", return_value=object()),
            patch.object(
                cad,
                "get_drawing_state",
                return_value=DrawingState(connected=True, drawing_name="Test.dwg", unit_status="UNKNOWN"),
            ),
        ):
            res = run_ipc_doctor(cad)

        self.assertFalse(res.ok)
        self.assertEqual(res.data["unit_status"], "UNKNOWN")
        self.assertIn("UNITS", res.message)


if __name__ == "__main__":
    unittest.main()
