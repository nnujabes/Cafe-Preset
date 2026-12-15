"""python -m unittest test_area_check (이 폴더에서)"""
import copy, json, pathlib, sys, unittest

HERE = pathlib.Path(__file__).resolve().parent
DOCS = HERE.parents[1] / "docs/schemas/space"
sys.path[:0] = [str(HERE), str(DOCS / "tools")]
import area_check
import validate_space as V


def video_space():
    """예시 S03을 크기 보정 전 영상 공간처럼 바꿈"""
    s = json.loads((DOCS / "examples/space_S03.json").read_text(encoding="utf-8"))
    s["meta"].update(source="video", scale_method="none"); s["meta"].pop("scale_k", None)
    s["building"] = {"use": None, "floor": None, "area_registered_m2": None, "violation": None}
    s["quality"] = {"area_check_ratio": None, "warnings": ["area_unknown"]}
    return s


def problems(s):
    V.errs.clear()
    V.check_space(s, "t")
    return list(V.errs)


class AreaCheck(unittest.TestCase):
    def setUp(self):
        self.s = video_space(); self.a = self.s["room"]["area_m2"]
        self.assertEqual(problems(self.s), [])

    def run_area(self, reg):
        before = copy.deepcopy(self.s)
        out = area_check.apply(self.s, {"use": "제2종근린생활시설", "floor": 1, "area_registered_m2": reg, "violation": False})
        self.assertEqual(self.s, before)            # 받은 것은 그대로
        self.assertEqual(out["room"], before["room"])  # 크기는 안 바꿈
        self.assertEqual(problems(out), [])
        return out

    def test_match(self):
        out = self.run_area(round(self.a / 0.9, 2))
        self.assertAlmostEqual(out["quality"]["area_check_ratio"], 1.0, places=2)
        self.assertEqual(out["quality"]["warnings"], [])

    def test_mismatch_both_sides(self):
        for times in (0.5, 2.0):
            self.assertEqual(self.run_area(self.a * times)["quality"]["warnings"], ["area_mismatch"])

    def test_boundary(self):
        for ratio in (0.6996, 0.7, 1.3, 1.3004):
            self.run_area(self.a / 0.9 / ratio)

    def test_missing(self):
        for b in (None, {}, {"area_registered_m2": None}, {"area_registered_m2": 0}):
            out = area_check.apply(self.s, b)
            self.assertEqual(out["quality"], {"area_check_ratio": None, "warnings": ["area_unknown"]})
            self.assertEqual(problems(out), [])

    def test_again_after_address_change(self):
        out = area_check.apply(self.run_area(self.a * 2), None)
        self.assertEqual(out["quality"]["warnings"], ["area_unknown"]); self.assertNotIn("scale_k", out["meta"])

    def test_validator_catches_missing_check(self):
        self.s["building"]["area_registered_m2"] = self.a; self.s["quality"]["warnings"] = []
        self.assertTrue(problems(self.s))

    def test_synthetic_untouched(self):
        self.s["meta"]["scale_method"] = "synthetic"; self.s["quality"]["warnings"] = []
        out = area_check.apply(self.s, {"area_registered_m2": 10.0})
        self.assertEqual(out["quality"], self.s["quality"])


if __name__ == "__main__":
    unittest.main()
