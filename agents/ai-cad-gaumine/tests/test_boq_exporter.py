"""Unit tests for multi-sheet BOQ Excel exporter and unitless (INSUNITS=0) guard."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook

from app.cad_bridge import MockCadAdapter
from app.cad_bridge.dotnet_ipc import UnitUnknownError
from app.project import RoomMeasurement, export_boq_xlsx


class TestBoqExporter(unittest.TestCase):
    def _sample_rooms(self) -> list[RoomMeasurement]:
        return [
            RoomMeasurement(
                name="Phòng khách",
                length_mm=5000.0,
                width_mm=4000.0,
                height_mm=3000.0,
                note="Sàn gỗ",
            ),
            RoomMeasurement(
                name="Phòng ngủ 1",
                length_mm=4000.0,
                width_mm=3500.0,
                height_mm=3000.0,
                note="Cửa sổ lớn",
            ),
        ]

    def test_blocks_when_explicit_unit_status_is_unknown(self) -> None:
        cad = MockCadAdapter()
        cad.connect()
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "blocked.xlsx"
            res = export_boq_xlsx(
                cad,
                self._sample_rooms(),
                out_path,
                project_name="Test Project",
                unit_status="UNKNOWN",
            )
            self.assertFalse(res.ok)
            self.assertIn("INSUNITS=0 (Unitless)", res.message)
            self.assertFalse(out_path.exists())

    def test_blocks_when_drawing_state_unit_status_is_unknown(self) -> None:
        cad = MockCadAdapter(unit_status="UNKNOWN")
        cad.connect()
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "blocked_state.xlsx"
            res = export_boq_xlsx(
                cad,
                self._sample_rooms(),
                out_path,
                project_name="Test Project",
            )
            self.assertFalse(res.ok)
            self.assertIn("INSUNITS=0 (Unitless)", res.message)
            self.assertFalse(out_path.exists())

    def test_blocks_when_sum_lengths_raises_unit_unknown_error(self) -> None:
        cad = MockCadAdapter()
        cad.connect()
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "blocked_exc.xlsx"
            with patch.object(cad, "sum_lengths_by_layer", side_effect=UnitUnknownError(0)):
                res = export_boq_xlsx(cad, self._sample_rooms(), out_path)
            self.assertFalse(res.ok)
            self.assertIn("INSUNITS=0 (Unitless)", res.message)
            self.assertFalse(out_path.exists())

    def test_exports_three_sheets_with_rooms_blocks_and_lengths(self) -> None:
        cad = MockCadAdapter()
        cad.connect()
        cad.add_polyline([(0.0, 0.0), (2500.0, 0.0), (2500.0, 1500.0)], closed=False, layer="A-FURN")

        rooms = self._sample_rooms()
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "exports" / "can_ho_a1_BOQ.xlsx"
            res = export_boq_xlsx(
                cad,
                rooms,
                out_path,
                project_name="Căn hộ A1",
                unit_status="KNOWN",
            )
            self.assertTrue(res.ok, res.message)
            self.assertTrue(out_path.is_file())

            wb = load_workbook(out_path, data_only=True)
            try:
                self.assertEqual(
                    wb.sheetnames,
                    ["Tong_Hop_Phong", "Block_Thiet_Bi", "Chieu_Dai_Layer"],
                )

                ws_rooms = wb["Tong_Hop_Phong"]
                room_rows = list(ws_rooms.iter_rows(values_only=True))
                self.assertEqual(room_rows[2][1], "Tên phòng")
                self.assertEqual(room_rows[3][1], "Phòng khách")
                self.assertEqual(room_rows[3][5], 20.0)
                self.assertEqual(room_rows[4][1], "Phòng ngủ 1")
                self.assertEqual(room_rows[4][5], 14.0)
                self.assertEqual(room_rows[5][1], "TỔNG CỘNG")
                self.assertEqual(room_rows[5][5], 34.0)

                ws_blocks = wb["Block_Thiet_Bi"]
                block_rows = list(ws_blocks.iter_rows(values_only=True))
                block_map = {r[1]: r[2] for r in block_rows[2:-1]}
                self.assertEqual(block_map.get("CUA_GO_900"), 2)
                self.assertEqual(block_map.get("TU_AO_2400"), 1)
                self.assertEqual(block_rows[-1][1], "TỔNG CỘNG")
                self.assertEqual(block_rows[-1][2], 3)

                ws_layers = wb["Chieu_Dai_Layer"]
                layer_rows = list(ws_layers.iter_rows(values_only=True))
                layer_map = {r[1]: (r[2], r[3], r[4]) for r in layer_rows[2:-1]}
                self.assertEqual(layer_map.get("A-WALL"), (1, 4000.0, 4.0))
                self.assertEqual(layer_map.get("A-FURN"), (1, 4000.0, 4.0))
                self.assertEqual(layer_rows[-1][1], "TỔNG CỘNG")
                self.assertEqual(layer_rows[-1][2], 2)
                self.assertEqual(layer_rows[-1][3], 8000.0)
                self.assertEqual(layer_rows[-1][4], 8.0)
            finally:
                wb.close()

    def test_returns_actionable_error_when_file_is_locked(self) -> None:
        cad = MockCadAdapter()
        cad.connect()
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "locked.xlsx"
            with patch("openpyxl.workbook.workbook.Workbook.save", side_effect=PermissionError("locked")):
                res = export_boq_xlsx(cad, self._sample_rooms(), out_path)
            self.assertFalse(res.ok)
            self.assertIn("Excel", res.message)


if __name__ == "__main__":
    unittest.main()
