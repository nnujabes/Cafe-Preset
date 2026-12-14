"""왼쪽 목록에서 제품을 골라 추가 (12.14)."""
import unittest

import ax_bridge
import capabilities
import modify
from replay_ax_samples import fixture


class ProductsTest(unittest.TestCase):
    def test_every_type_has_all_styles(self):
        for kind, rows in capabilities.products().items():
            self.assertEqual({r["style"] for r in rows}, {"white_minimal", "vintage_industrial", "modern"}, kind)
            for r in rows:
                self.assertTrue((capabilities.DATA / "models" / f"{r['file']}.glb").is_file(), r)
                self.assertTrue(r["model"].startswith(kind + "_"))

    def test_add_chosen_product(self):
        space, cand = fixture()
        for kind, model in (("plant", "plant_monstera_m"), ("seat_single", "seat_single_metal_i")):
            _, new, result = modify.apply(space, cand, [{"op": "add", "type": kind, "count": 1, "near": None, "model": model}])
            made = next(f for f in new["furniture"] if f["id"] == result["applied"][0]["new_ids"][0])
            self.assertEqual((made["model"], made["model_source"]), (model, "user"))
        _, new, result = modify.apply(space, cand, [{"op": "add", "type": "plant", "count": 1, "near": None, "model": "sofa_linen_w"}])
        self.assertEqual(new["furniture"], cand["furniture"])
        self.assertTrue(result["failed"])

    def test_bridge_keeps_the_product_without_a_warning(self):
        space, cand = fixture()
        done = ax_bridge.apply(space, cand, {"intent": "modify", "ops": [{"op": "add", "type": "sofa", "count": 1, "near": None, "model": "sofa_velvet_m"}]})
        self.assertIn("sofa_velvet_m", [f["model"] for f in done["candidate"]["furniture"]])
        self.assertFalse([n for n in done["exec_result"]["notices"] if "model" in n])


if __name__ == "__main__":
    unittest.main()
