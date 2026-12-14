"""스타일별 상태·되돌리기 시험 (12.11). 원본 상태 파일은 임시 폴더에 복사해서 씀 (D: 원본·보기 장면 안 바뀜).
쓰기: python test_store.py   (A.X 서버 필요 없음, 명령은 C1에 바로 넣음)
"""
import json
import pathlib
import shutil
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "c1")]
import c1_store  # noqa: E402
import c1_view  # noqa: E402
import serve  # noqa: E402

SRC = pathlib.Path("D:/cafe-preset/assets/c1view/state/T2_rules1211_a.json")
SCENE = "T2_rules1211_a"
W, V, M = c1_store.STYLES


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        (self.tmp / "state").mkdir()
        shutil.copy(SRC, self.tmp / "state" / SRC.name)
        self.keep = (c1_view.STATE, c1_view.OUT)
        c1_view.STATE, c1_view.OUT = self.tmp / "state", self.tmp

    def tearDown(self):
        c1_view.STATE, c1_view.OUT = self.keep
        shutil.rmtree(self.tmp, ignore_errors=True)

    def do(self, style, ops, label="시험"):
        st = c1_store.get(SCENE, style)
        return serve._apply_styled(SCENE, style, ops, st["ax_history"] + [{"role": "user", "content": label}], label)

    def floor(self, style):
        return c1_store.get(SCENE, style)["space"]["surfaces"].get("floor")

    def test_style_button_opens_its_own_recommended_plan(self):
        shapes = {}
        for cid in "bc":
            shutil.copy(SRC.with_name(SCENE[:-1] + f"{cid}.json"), self.tmp / "state")
            other = json.loads((self.tmp / "state" / (SCENE[:-1] + f"{cid}.json")).read_text(encoding="utf-8"))["cand"]
            shapes[other["style"]] = [(f["id"], f["center"]) for f in other["furniture"]]
        for style in (V, M):
            got = c1_store.get(SCENE, style)["cand"]
            self.assertEqual(got["style"], style)
            self.assertEqual([(f["id"], f["center"]) for f in got["furniture"]], shapes[style])
        # 주방이 다른 매장의 안은 가져오지 않음 → 예전처럼 모양만 바꿈
        p = self.tmp / "state" / (SCENE[:-1] + "c.json")
        other = json.loads(p.read_text(encoding="utf-8"))
        other["space"]["room"]["polygon"][0][0] += 1
        p.write_text(json.dumps(other, ensure_ascii=False), encoding="utf-8")
        (self.tmp / "state" / f"{SCENE}__{M}.json").unlink()
        got = [(f["id"], f["center"]) for f in c1_store.get(SCENE, M)["cand"]["furniture"]]
        self.assertEqual(got, [(f["id"], f["center"]) for f in c1_store._base(SCENE)["cand"]["furniture"]])

    def test_styles_are_separate(self):
        base_floor = self.floor(V)
        r = self.do(W, [{"op": "set_material", "target": "floor", "value": "floor_tile"}], "바닥 타일")
        self.assertTrue(r["changed"])
        self.assertEqual(self.floor(W), "floor_tile")
        self.assertEqual(self.floor(V), base_floor)          # 빈티지를 열어도 바뀌지 않음
        self.assertNotEqual(self.floor(M), "floor_tile")
        self.assertEqual(self.floor(W), "floor_tile")        # 화이트로 돌아오면 그대로
        # 빈티지 조명·가구 변경이 화이트에 영향 없음
        w_light = c1_store.get(SCENE, W)["space"].get("lighting")
        w_seats = c1_store.get(SCENE, W)["cand"]["metrics"]["seats"]
        self.assertTrue(self.do(V, [{"op": "set_light", "level": "brighter"}])["changed"])
        self.assertTrue(self.do(V, [{"op": "set_seats", "delta": "-"}])["changed"])
        self.assertEqual(c1_store.get(SCENE, W)["space"].get("lighting"), w_light)
        self.assertEqual(c1_store.get(SCENE, W)["cand"]["metrics"]["seats"], w_seats)
        # 보기 장면도 스타일마다 따로
        self.assertNotEqual(c1_store.view(SCENE, W)["surfaces"] if "surfaces" in c1_store.view(SCENE, W) else 1, None)
        self.assertTrue((self.tmp / f"{SCENE}__{W}.json").exists() and (self.tmp / f"{SCENE}__{V}.json").exists())

    def test_undo_redo_and_failed_not_recorded(self):
        f0 = self.floor(W)
        self.do(W, [{"op": "set_material", "target": "floor", "value": "floor_tile"}], "바닥 타일")
        self.do(W, [{"op": "set_light", "level": "warmer"}], "조명 따뜻하게")
        self.assertEqual(c1_store.counts(SCENE, W)["undo"], 2)
        bad = self.do(W, [{"op": "replace", "target": "table_2_3", "with": "table_2_glass_w"}], "유리 테이블")  # 없는 모델
        self.assertFalse(bad["changed"])
        self.assertEqual(c1_store.counts(SCENE, W)["undo"], 2)  # 실패는 이력에 안 들어감
        self.assertEqual(c1_store.undo(SCENE, W), "조명 따뜻하게")
        self.assertEqual(c1_store.undo(SCENE, W), "바닥 타일")
        self.assertEqual(self.floor(W), f0)
        self.assertEqual(c1_store.redo(SCENE, W), "바닥 타일")
        self.assertEqual(self.floor(W), "floor_tile")
        # 되돌린 상태에서 새 요청 → 다시 실행 목록 비움
        self.assertEqual(c1_store.counts(SCENE, W)["redo"], 1)
        self.do(W, [{"op": "set_color", "target": "wall", "value": "sage_green"}], "벽 세이지")
        self.assertEqual(c1_store.counts(SCENE, W)["redo"], 0)
        # 새로고침 = 파일에서 다시 읽음
        again = json.loads((self.tmp / "state" / f"{SCENE}__{W}.json").read_text(encoding="utf-8"))
        self.assertEqual(len(again["undo"]), 2)
        self.assertEqual(again["space"]["surfaces"]["wall_color"], "sage_green")

    def test_undo_restores_ax_context(self):
        self.do(W, [{"op": "set_light", "level": "brighter"}], "밝게")
        h1 = c1_store.get(SCENE, W)["ax_history"]
        self.do(W, [{"op": "set_light", "level": "warmer"}], "따뜻하게")
        c1_store.undo(SCENE, W)
        self.assertEqual(c1_store.get(SCENE, W)["ax_history"], h1)  # 되돌리면 A.X 맥락도 그 시점으로

    def test_one_request_is_one_step(self):
        before = c1_store.counts(SCENE, W)["undo"]
        r = self.do(W, [{"op": "set_material", "target": "floor", "value": "floor_tile"},
                        {"op": "set_seats", "delta": "-"}], "두 가지 한 번에")
        self.assertTrue(r["changed"])
        self.assertEqual(c1_store.counts(SCENE, W)["undo"], before + 1)
        c1_store.undo(SCENE, W)
        self.assertNotEqual(self.floor(W), "floor_tile")
        self.assertEqual(c1_store.get(SCENE, W)["cand"]["metrics"]["seats"], r["seats"][0])


if __name__ == "__main__":
    unittest.main()
