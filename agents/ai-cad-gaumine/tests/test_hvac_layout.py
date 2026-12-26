"""Unit tests for 1-to-1 split AC layout engine."""

from __future__ import annotations

import unittest

from app.cad_bridge.mock_adapter import MockCadAdapter
from app.hvac_designer import AcUnitSpec, draw_split_ac_1_to_1


class TestHvacLayout(unittest.TestCase):
    def test_draw_split_ac_1_to_1_creates_layers_blocks_and_pipes(self) -> None:
        cad = MockCadAdapter()
        cad.connect()

        spec = AcUnitSpec(unit_code="AC01", model_name="Daikin FTKB25", btu=9000)
        res = draw_split_ac_1_to_1(
            cad=cad,
            spec=spec,
            indoor_pos=(1000.0, 2000.0),
            outdoor_pos=(5000.0, 4000.0),
            drain_pos=(1000.0, 500.0),
        )
        self.assertTrue(res.ok)
        self.assertEqual(res.indoor_block, "DL_DAIKIN_FTKB25_9000BTU_AC01")
        self.assertEqual(res.outdoor_block, "DN_DAIKIN_FTKB25_9000BTU_AC01")
        # Gas pipe: |5000-1000| + |4000-2000| = 6000 mm = 6.0 m
        self.assertEqual(res.gas_pipe_length_m, 6.0)
        # Drain pipe: |500-2000| = 1500 mm = 1.5 m
        self.assertEqual(res.drain_pipe_length_m, 1.5)

        state = cad.get_drawing_state()
        layer_names = {l.name for l in state.layers}
        self.assertTrue(
            {"ME-AC-INDOOR", "ME-AC-OUTDOOR", "ME-AC-PIPE-GAS", "ME-AC-PIPE-DRAIN"}
            <= layer_names
        )

        blocks = {b.name: b.count for b in cad.count_blocks("AC01")}
        self.assertEqual(blocks["DL_DAIKIN_FTKB25_9000BTU_AC01"], 1)
        self.assertEqual(blocks["DN_DAIKIN_FTKB25_9000BTU_AC01"], 1)

    def test_catalog_sync_and_custom_dimensions(self) -> None:
        from app.hvac_designer import find_model_spec, get_models_for_btu

        models_9k = get_models_for_btu(9000)
        self.assertTrue(all(m.btu == 9000 for m in models_9k))
        self.assertEqual(models_9k[0].model_name, "DAIKIN_FTKB25YVMV")

        spec_18k = find_model_spec("DAIKIN_FTKB50YVMV", 18000)
        self.assertEqual(spec_18k.indoor_size, (990.0, 275.0))
        self.assertEqual(spec_18k.copper_pipe, "Ø6.35/Ø12.7")


if __name__ == "__main__":
    unittest.main()
