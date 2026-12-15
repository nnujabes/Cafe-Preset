"""왼쪽 목록에서 제품을 골라 추가 (12.14)."""
import math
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

    def swap(self, kind, model):
        space, cand = fixture()
        op = {"op": "add", "type": kind, "count": 1, "model": model, "instead": "table_2_0"}
        done = ax_bridge.apply(space, cand, {"intent": "modify", "ops": [op]})
        return cand, done["candidate"]["furniture"], done["exec_result"]

    def test_swap_to_another_kind_stays_near(self):
        cand, after, result = self.swap("sofa", "sofa_velvet_m")
        old = next(f for f in cand["furniture"] if f["id"] == "table_2_0")
        new = next(f for f in after if f["model"] == "sofa_velvet_m")
        self.assertNotIn("table_2_0", [f["id"] for f in after])
        self.assertLessEqual(math.dist(old["center"][:2], new["center"][:2]), 0.65)
        self.assertEqual(len(after), len(cand["furniture"]))
        self.assertFalse(result["failed"])

    def test_swap_that_does_not_fit_keeps_the_old_one(self):
        space, cand = fixture()
        st = modify.State(space, cand)
        old = st.find("table_2_0")
        st.touch = lambda pieces: ("overlap_object", None)
        self.assertEqual(st.swap_in(old, "sofa"), ("overlap_object", None))
        self.assertIn("table_2_0", [f["id"] for f in st.p.items])


if __name__ == "__main__":
    unittest.main()
