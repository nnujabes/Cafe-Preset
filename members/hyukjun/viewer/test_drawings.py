"""C6 도면: 네 형식·축척·치수·쇼케이스·문·수정 반영 (12.14). 외장 SSD 없이 실행."""
import copy
import io
import pathlib
import sys
import unittest
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "c1")]
import counter_place as CP  # noqa: E402
import drawings as D  # noqa: E402
import kitchen_space as K  # noqa: E402
from test_real_input import flip, rect  # noqa: E402


def sample(w=10.6, d=7.55, flipped=()):
    space, _ = K.prepare(CP.ensure(rect(w, d))[0])
    cand = {"candidate_id": "a", "style": "white_minimal", "seats": [{}, {}], "partitions": [],
            "furniture": copy.deepcopy(space["objects"]) + [
                {"id": "table_4_0", "type": "table_4", "center": [w - 2, 3, .375], "size": [1.2, 1.8, .75], "rot_z": 0, "top_size": [1.2, .8]}]}
    return (flip(space, flipped) if flipped else space), cand


def dims(plan):
    return [i[3] for i in plan.items if i[0] == "text" and i[1] == "DIM"]


class DrawingTests(unittest.TestCase):
    def test_all_formats_and_zip(self):
        out = D.make(*sample(), "시험", ("pdf", "png", "svg", "dxf", "zip"))
        self.assertTrue(out["pdf"].startswith(b"%PDF"))
        self.assertTrue(out["png"].startswith(b"\x89PNG"))
        self.assertIn(b"<svg", out["svg"][:2000])
        names = zipfile.ZipFile(io.BytesIO(out["zip"])).namelist()
        self.assertEqual(sorted(n.rsplit(".", 1)[1] for n in names), ["dxf", "pdf", "png", "svg"])
        with self.assertRaisesRegex(ValueError, "형식"):
            D.make(*sample(), "시험", ("jpg",))

    def test_dxf_is_full_size_with_korean_text(self):
        text = D.make(*sample(), "시험", ("dxf",))["dxf"].decode("cp949")
        lines = text.split("\r\n")
        self.assertEqual(lines[-2], "EOF")
        self.assertEqual(len(lines[:-1]) % 2, 0)  # 코드·값 짝
        pairs = list(zip(lines[::2], lines[1::2]))
        for code, _ in pairs:
            int(code)
        self.assertIn(("10", "10600.000"), pairs)
        self.assertIn(("1", "쇼케이스"), pairs)
        self.assertNotIn("?", text)

    def test_dimensions_match_the_room(self):
        for flipped in ((), ("wall_0",)):  # 벽 방향이 뒤집힌 영상 매장도 같은 도면
            plan, objects, units, _ = D.build(D.Z.face_walls_inward(sample(flipped=flipped)[0]), sample()[1])
            self.assertEqual(plan.scale, 50)
            got = dims(plan)
            for want in ("10,600", "7,550", "900", "3,000", "1,200"):  # 매장, 문, 카운터, 쇼케이스
                self.assertIn(want, got)
            self.assertIn("showcase", {o["type"] for o in objects})
            self.assertIn("유리문 냉장고", {u[1] for u in units})

    def test_scale_fits_the_sheet(self):
        for w, d in ((6., 6.), (5., 14.), (12., 9.)):
            space, cand = sample(w, d)
            plan, _, _, origin = D.build(space, cand)
            for x, y in space["room"]["polygon"]:
                px, py = origin[0] + x / plan.mm, origin[1] + y / plan.mm
                self.assertTrue(D.AREA[0] + D.DIM2 < px < D.AREA[2] - D.DIM2 and D.AREA[1] + D.DIM2 < py < D.AREA[3] - D.DIM2)

    def test_door_inside_a_glass_front_gives_ordered_dimensions(self):
        space, cand = sample()
        space["openings"].append({"id": "glass_0", "type": "glass_front", "wall": "wall_0", "offset": 7., "w": 5., "h": 2.4, "sill": 0., "conf": 1.})
        plan = D.build(space, cand)[0]
        chain = [i for i in plan.items if i[0] == "text" and i[1] == "DIM" and i[2][1] < -D.WALL_T]
        row = [float(i[3].replace(",", "")) for i in chain if i[3] != "10,600"]
        self.assertAlmostEqual(sum(row), 10600, delta=3)  # 구간 치수를 더하면 벽 길이

    def test_edited_layout_changes_the_drawing(self):
        space, cand = sample()
        before = D.build(space, cand)[0].items
        cand["furniture"][-1]["center"][1] += 1
        self.assertNotEqual(D.build(space, cand)[0].items, before)

    def test_joined_screens_stay_behind_the_counter_front(self):
        space, cand = sample()
        plan, _, _, _ = D.build(space, cand)
        counter = next(o for o in space["objects"] if o["type"] == "counter")
        _, _, c, _, f, _, depth, _ = K.frame(space)
        self.assertEqual(c[0], counter["center"][0])
        screens = [i for i in plan.items if i[1] in ("SCREEN", "KITCHEN")]
        self.assertGreater(len(screens), 1)
        for x, y in (q for i in screens for q in i[2]):
            self.assertLessEqual((x - c[0]) * f[0] + (y - c[1]) * f[1], depth / 2 + 1e-6)


if __name__ == "__main__":
    unittest.main()
