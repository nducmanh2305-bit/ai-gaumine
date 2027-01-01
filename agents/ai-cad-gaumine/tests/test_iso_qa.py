"""Unit tests for Stage 4 ISO QA checker and customizable HVAC indoor elevation."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.cad_bridge.mock_adapter import MockCadAdapter
from app.hvac_designer import AcUnitSpec, draw_split_ac_1_to_1
from app.project import check_drawing_against_iso, parse_iso_layers


class TestIsoQaAndElevation(unittest.TestCase):
    def test_parse_iso_layers_and_check_drawing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            iso_dir = Path(tmp)
            (iso_dir / "Mau_iso.md").write_text(
                "# QUY CHUẨN ISO\n"
                "## Danh sách Layer & Màu (ACI)\n"
                "- KT-TUONG (màu 7)\n"
                "- ME-AC-OUTDOOR (màu 3)\n"
                "- KT-NOI-THAT (màu 2)\n",
                encoding="utf-8",
            )
            expected = parse_iso_layers(iso_dir)
            self.assertEqual(expected, {"KT-TUONG": 7, "ME-AC-OUTDOOR": 3, "KT-NOI-THAT": 2})

            cad = MockCadAdapter()
            self.assertFalse(check_drawing_against_iso(cad, iso_dir).ok)

            cad.connect()
            cad.ensure_layer("KT-TUONG", color_index=7, set_active=False)
            cad.ensure_layer("ME-AC-OUTDOOR", color_index=1, set_active=False)  # wrong color (1 vs 3)

            res = check_drawing_against_iso(cad, iso_dir)
            self.assertFalse(res.ok)
            self.assertEqual(res.data["matched"], 1)
            self.assertEqual(res.data["missing"], ["KT-NOI-THAT"])
            self.assertEqual(len(res.data["wrong_color"]), 1)

    def test_iso_qa_guidance_message_and_large_diff_count(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            empty_dir = Path(tmp) / "empty"
            empty_dir.mkdir()
            cad = MockCadAdapter()
            cad.connect()

            no_iso = check_drawing_against_iso(cad, empty_dir)
            self.assertFalse(no_iso.ok)
            self.assertNotIn("2. Concept", no_iso.message)
            self.assertNotIn("Nạp ISO công ty", no_iso.message)
            self.assertIn("Cài đặt", no_iso.message)
            self.assertIn("ISO", no_iso.message)

            many_dir = Path(tmp) / "many"
            many_dir.mkdir()
            lines = ["# QUY CHUẨN ISO"] + [f"- LY-{i:02d} (màu 7)" for i in range(1, 29)]
            (many_dir / "Many_iso.md").write_text("\n".join(lines), encoding="utf-8")
            many_res = check_drawing_against_iso(cad, many_dir)
            self.assertFalse(many_res.ok)
            self.assertIn("Thiếu (28):", many_res.message)
            self.assertIn("(+3 layer nữa)", many_res.message)

    def test_hvac_custom_indoor_elevation_tag(self) -> None:
        cad = MockCadAdapter()
        cad.connect()
        spec = AcUnitSpec(
            unit_code="AC02",
            model_name="DAIKIN_FTKB35YVMV",
            btu=12000,
            indoor_elevation_m=2.60,
        )
        res = draw_split_ac_1_to_1(cad, spec, (0.0, 0.0), (2000.0, 0.0), (0.0, -1500.0))
        self.assertTrue(res.ok)
        texts = [e.payload.get("text", "") for e in cad._entities if e.kind == "Text"]
        self.assertTrue(any("| H=+2.60m" in t for t in texts))

    def test_cassette_and_ducted_blocks(self) -> None:
        cad = MockCadAdapter()
        cad.connect()

        cs_res = draw_split_ac_1_to_1(
            cad,
            AcUnitSpec("AC03", "DAIKIN_FTKB50YVMV", 18000, ac_type="cassette"),
            (0.0, 0.0),
            (3000.0, 0.0),
            (0.0, -2000.0),
        )
        self.assertTrue(cs_res.indoor_block.startswith("CS_"))

        og_res = draw_split_ac_1_to_1(
            cad,
            AcUnitSpec("AC04", "DAIKIN_FTKB60YVMV", 24000, ac_type="ducted"),
            (0.0, 3000.0),
            (3000.0, 3000.0),
            (0.0, 1500.0),
        )
        self.assertTrue(og_res.indoor_block.startswith("OG_"))

    def test_missing_iso_hint_points_to_settings_iso(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            iso_dir = Path(tmp)
            cad = MockCadAdapter()
            cad.connect()
            res = check_drawing_against_iso(cad, iso_dir)
            self.assertFalse(res.ok)
            self.assertIn("'Cài đặt' → 'ISO'", res.message)
            self.assertNotIn("Nạp ISO công ty", res.message)

    def test_qa_checks_dim_override_non_bylayer_and_duplicate_blocks_readonly(self) -> None:
        from app.cad_bridge.mock_adapter import _MockEntity

        with tempfile.TemporaryDirectory() as tmp:
            iso_dir = Path(tmp)
            (iso_dir / "Mau_iso.md").write_text(
                "- 0 (màu 7)\n"
                "- A-WALL (màu 1)\n"
                "- A-FURN (màu 3)\n"
                "- A-DIM (màu 2)\n",
                encoding="utf-8",
            )
            cad = MockCadAdapter()
            cad.connect()

            # Clean drawing passes all layer + QA checks
            clean_res = check_drawing_against_iso(cad, iso_dir)
            self.assertTrue(clean_res.ok)
            self.assertEqual(clean_res.data["dim_overrides"]["count"], 0)
            self.assertEqual(clean_res.data["non_bylayer"]["count"], 0)
            self.assertEqual(clean_res.data["duplicate_blocks"]["count"], 0)

            # Inject 1 dim override, 1 non-ByLayer entity, and 2 overlapping blocks
            cad._entities.append(
                _MockEntity(kind="DimAligned", layer="A-DIM", payload={"dimension_text": "3000"})
            )
            cad._entities.append(
                _MockEntity(kind="DimAligned", layer="A-DIM", payload={"dimension_text": "<>"})
            )
            cad._entities.append(
                _MockEntity(kind="Line", layer="A-WALL", payload={"start": (0.0, 0.0), "end": (100.0, 0.0), "color": 1})
            )
            cad._entities.append(
                _MockEntity(kind="BlockReference", layer="A-FURN", payload={"name": "AC01", "position": (100.04, 200.04)})
            )
            cad._entities.append(
                _MockEntity(kind="BlockReference", layer="A-FURN", payload={"name": "AC01", "position": (100.01, 199.98)})
            )
            before_count = len(cad._entities)

            res = check_drawing_against_iso(cad, iso_dir)
            self.assertFalse(res.ok)
            self.assertEqual(len(cad._entities), before_count)  # strictly read-only
            self.assertEqual(res.data["dim_overrides"]["count"], 1)
            self.assertIn("3000", res.data["dim_overrides"]["samples"][0])
            self.assertEqual(res.data["non_bylayer"]["count"], 1)
            self.assertIn("ACI 1", res.data["non_bylayer"]["samples"][0])
            self.assertEqual(res.data["duplicate_blocks"]["count"], 1)
            self.assertIn("AC01 @ (100.0, 200.0) x2", res.data["duplicate_blocks"]["samples"][0])
            self.assertIn("Dim sửa chữ (1)", res.message)
            self.assertIn("Màu không ByLayer (1)", res.message)
            self.assertIn("Block trùng tọa độ (1)", res.message)

    def test_dotnet_ipc_inspect_qa_issues(self) -> None:
        import json
        from app.cad_bridge.dotnet_ipc import DotNetIpcCadAdapter

        class _FakeTransport:
            def __init__(self) -> None:
                self.methods: list[str] = []

            def open(self, pipe_name: str, timeout: float) -> None:
                pass

            def close(self) -> None:
                pass

            def send_and_receive(self, payload_line: bytes, timeout: float) -> bytes:
                req = json.loads(payload_line.decode("utf-8"))
                self.methods.append(req["method"])
                if req["method"] == "cad.ping":
                    result = {
                        "session_id": "s1",
                        "document_id": "d1",
                        "process_id": 123,
                        "acad_version": "2027",
                        "read_only": True,
                        "bridge_level": "L0",
                    }
                else:
                    result = {
                        "session_id": "s1",
                        "document_id": "d1",
                        "dim_override_count": 2,
                        "dim_override_samples": ["A-DIM: '2500'"],
                        "non_bylayer_count": 3,
                        "non_bylayer_samples": ["Line@0 (ACI 1)"],
                        "duplicate_block_count": 1,
                        "duplicate_block_samples": ["AC01 @ (10.0, 20.0) x2"],
                    }
                resp = {
                    "jsonrpc": "2.0",
                    "id": req["id"],
                    "protocol_version": "1.0",
                    "result": result,
                }
                return json.dumps(resp).encode("utf-8")

        transport = _FakeTransport()
        adapter = DotNetIpcCadAdapter(r"\\.\pipe\gaumine-cad-test", transport=transport)
        self.assertTrue(adapter.connect().ok)
        qa = adapter.inspect_qa_issues()
        self.assertEqual(transport.methods[-1], "cad.inspect_qa_issues")
        self.assertEqual(qa.dim_override_count, 2)
        self.assertEqual(qa.non_bylayer_count, 3)
        self.assertEqual(qa.duplicate_block_count, 1)


if __name__ == "__main__":
    unittest.main()
