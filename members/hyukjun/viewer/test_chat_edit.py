"""가구를 누르고 채팅으로 바꾸기 (12.14 혁준). 원본 장면은 임시 폴더에 복사해서 씀. A.X 서버는 부르지 않음.
- 직접 옮기기·돌리기·추가: 통로를 막아도 반영하고 알림, 실제로 겹치면 거절
- 전체 배치 바꾸기: 통로·문 앞 규칙을 모두 지킴"""
import json
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "c1"), str(HERE.parents[1] / "yappang/ax/client")]
import c1_store  # noqa: E402
import c1_view  # noqa: E402
import modify  # noqa: E402
import relayout  # noqa: E402
import say  # noqa: E402
import serve  # noqa: E402
import zones as Z  # noqa: E402
from ax_client import AXClient  # noqa: E402

SCENE, W = "S104_v2_a", "white_minimal"
SRC = pathlib.Path(f"D:/cafe-preset/assets/c1view/state/{SCENE}.json")


class ChatEditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        (self.tmp / "state").mkdir()
        shutil.copy(SRC, self.tmp / "state" / SRC.name)
        self.keep = (c1_view.STATE, c1_view.OUT)
        c1_view.STATE, c1_view.OUT = self.tmp / "state", self.tmp
        self.ask = patch.object(AXClient, "ask", side_effect=OSError("꺼짐")).start()

    def tearDown(self):
        patch.stopall()
        c1_view.STATE, c1_view.OUT = self.keep
        shutil.rmtree(self.tmp, ignore_errors=True)

    def cand(self):
        return c1_store.get(SCENE, W)["cand"]

    def get(self, fid):
        return next((f for f in self.cand()["furniture"] if f["id"] == fid), None)

    def table(self):
        return next(f["id"] for f in self.cand()["furniture"] if f["type"] == "table_2")

    def talk(self, text, selected=None):
        return serve.api_chat({"scene": SCENE, "style": W, "selected": selected, "text": text})

    def no_overlap(self):
        fs = [f for f in self.cand()["furniture"] if f["type"] not in ("rug", "pendant_light")]
        for i, a in enumerate(fs):
            for b in fs[i + 1:]:
                self.assertLessEqual(Z.obj_poly(a).intersection(Z.obj_poly(b)).area, 0.021, (a["id"], b["id"]))

    def test_selected_furniture_turns_without_ax(self):
        t = self.table()
        before = self.get(t)["rot_z"]
        r = self.talk("이거 90도 돌려줘", t)
        self.assertTrue(r["changed"], r)
        self.assertEqual((self.get(t)["rot_z"] - before) % 360, 270)  # 시계 방향
        self.ask.assert_not_called()
        self.no_overlap()
        self.assertTrue(self.talk("되돌려 줘")["undone"])
        self.assertEqual(self.get(t)["rot_z"], before)

    def test_blocking_the_aisle_is_allowed_with_a_notice(self):
        st = c1_store.get(SCENE, W)
        door = modify.State(st["space"], st["cand"]).geoms["entrance"][0].centroid
        t = self.table()
        f = self.get(t)
        op = {"op": "move", "target": t, "dx": round(door.x - f["center"][0], 2), "dy": round(door.y + .5 - f["center"][1], 2)}
        r = serve._apply_styled(SCENE, W, [op], [], "문 앞으로")
        self.assertTrue(r["changed"], r)
        self.assertTrue(any("출입문 앞" in n for n in r["result"]["notices"]), r["result"]["notices"])
        self.no_overlap()
        # 막아 둔 뒤에도 다른 수정은 됨
        self.assertTrue(self.talk("2인 테이블 1개 추가해 줘")["changed"])
        self.assertTrue(serve._apply_styled(SCENE, W, [{"op": "set_seats", "delta": -2}], [], "줄이기")["changed"])

    def test_real_overlap_is_refused_with_boxes(self):
        t = self.table()
        before = self.get(t)["center"]
        r = self.talk("왼쪽으로 30m 옮겨줘", t)
        self.assertFalse(r["changed"])
        self.assertEqual(self.get(t)["center"], before)
        self.assertTrue(r["result"]["failed"][0]["message"])
        if r["boxes"]:
            again = serve.api_apply({"scene": SCENE, "style": W, "ax_output": {"intent": "modify", "ops": r["boxes"][0]["ops"]}})
            self.assertTrue(again["changed"], again)

    def test_customer_furniture_does_not_go_into_the_kitchen(self):
        st = c1_store.get(SCENE, W)
        k = st["space"]["kitchen"]["polygon"]
        x, y = sum(p[0] for p in k) / len(k), sum(p[1] for p in k) / len(k)
        f = self.get(self.table())
        r = serve._apply_styled(SCENE, W, [{"op": "move", "target": f["id"], "dx": x - f["center"][0], "dy": y - f["center"][1]}], [], "주방")
        self.assertFalse(r["changed"])

    def test_add_two_tables_and_a_chair_beside(self):
        n = len(self.cand()["furniture"])
        r = self.talk("2인 테이블 2개 추가해줘")
        self.assertEqual(len(self.cand()["furniture"]), n + 2)
        self.assertEqual(r["seats"][1], r["seats"][0] + 4)
        t = self.table()
        r = self.talk("이 옆에 의자 하나 추가해 줘", t)
        chair = self.get(r["result"]["applied"][0]["new_ids"][0])
        self.assertLess(Z.obj_poly(chair).distance(Z.obj_poly(self.get(t))), 0.6)
        self.no_overlap()

    def test_keeps_adding_even_when_the_aisle_fills_up(self):
        n = len(self.cand()["furniture"])
        r = self.talk("2인 테이블 8개 추가해줘")
        self.assertGreaterEqual(len(self.cand()["furniture"]), n + 6, r)
        self.no_overlap()
        st = c1_store.get(SCENE, W)
        g = modify.State(st["space"], st["cand"]).p.g
        for i in r["result"]["applied"][0]["new_ids"]:  # C1이 고르는 자리는 문 앞을 피함
            self.assertFalse((g.raster([modify._box(self.get(i))]) & g.entrance).any())

    def test_unclear_words_ask_with_boxes_that_work(self):
        r = self.talk("가구 2개 추가해줘")
        self.assertFalse(r["changed"])
        self.assertGreaterEqual(len(r["response"]["options"]), 6)
        self.assertTrue(self.talk(r["response"]["options"][0])["changed"])
        t = self.table()
        for option in self.talk("이거 옮겨줘", t)["response"]["options"]:
            got = say.parse(option, t, self.cand())
            self.assertEqual((got["kind"], got["ops"][0]["op"]), ("ops", "move"), option)

    def test_relayout_keeps_every_rule_and_the_kitchen(self):
        st = c1_store.get(SCENE, W)
        self.talk("2인 테이블 3개 추가해줘")  # 통로를 막아 둔 상태에서도 새 배치는 규칙을 지킴
        old = self.cand()
        r = self.talk("전체적인 배치를 바꿔줘")
        self.assertTrue(r["changed"], r)
        now = c1_store.get(SCENE, W)
        self.assertGreaterEqual(relayout.moved_share(now["cand"], old), relayout.MOVED_MIN)
        self.assertTrue(relayout.passes(now["space"], now["cand"]))
        self.assertEqual(now["space"]["kitchen"], st["space"]["kitchen"])
        self.assertEqual([f for f in now["cand"]["furniture"] if f["type"] in ("counter", "showcase")],
                         [f for f in old["furniture"] if f["type"] in ("counter", "showcase")])
        first = now["cand"]
        r = self.talk("전체 배치 다시 해줘")
        if r["changed"]:
            self.assertGreaterEqual(relayout.moved_share(self.cand(), first), relayout.MOVED_MIN)
        else:
            self.assertEqual(self.cand(), first)

    def test_this_means_the_selected_one_even_if_ax_says_another(self):
        patch.stopall()
        ids = [f["id"] for f in self.cand()["furniture"] if f["type"] == "table_2"]
        answer = {"final": {"intent": "modify", "ops": [{"op": "set_color", "target": ids[1], "value": "black"}]}, "raw": "", "changed": False, "ms": 5}
        with patch.object(AXClient, "ask", return_value=answer) as ask:
            r = self.talk("이거 검은색으로 바꿔줘", ids[0])
        ask.assert_called_once()
        self.assertEqual(r["ax_ms"], 5)
        self.assertEqual(self.get(ids[0])["color"], "black")
        self.assertNotEqual(self.get(ids[1]).get("color"), "black")

    def test_remove_only_the_selected_one(self):
        ids = [f["id"] for f in self.cand()["furniture"]]
        t = self.table()
        self.talk("이거 없애줘", t)
        self.assertEqual([f["id"] for f in self.cand()["furniture"]], [i for i in ids if i != t])
        self.ask.assert_not_called()


class SayTests(unittest.TestCase):
    CAND = {"furniture": [{"id": "table_2_0", "type": "table_2"}, {"id": "table_2_1", "type": "table_2"}, {"id": "sofa_0", "type": "sofa"}]}

    def ops(self, text, selected="table_2_0"):
        r = say.parse(text, selected, self.CAND)
        return r and r.get("ops")

    def test_distances_and_directions(self):
        m = lambda dx, dy, t="table_2_0": [{"op": "move", "target": t, "dx": dx, "dy": dy}]
        self.assertEqual(self.ops("이거 오른쪽으로 1미터 옮겨줘"), m(1, 0))
        self.assertEqual(self.ops("입구 쪽으로 1.5m 옮겨줘"), m(0, -1.5))
        self.assertEqual(self.ops("오른쪽으로 1m 안쪽으로 50cm 옮겨줘"), m(1, .5))
        self.assertEqual(self.ops("소파 왼쪽으로 조금"), m(-.3, 0, "sofa_0"))  # 하나뿐인 가구는 이름으로도

    def test_other_requests_go_to_ax(self):
        for t in ("바닥을 원목으로 바꿔 줘", "분위기를 조금 더 아늑하게", "좌석 4개 늘려 줘", "조명 조금 밝게", "쇼케이스 없애줘",
                  "카운터 오른쪽으로 옮겨줘", "전체 스타일을 모던으로 바꿔줘", "테이블 크게 해줘"):
            self.assertIsNone(say.parse(t, "table_2_0", self.CAND), t)

    def test_turn_back_is_undo_not_rotation(self):
        for t in ("되돌려 줘", "방금 거 취소해줘", "이거 원래대로 돌려놔"):
            self.assertEqual(say.parse(t, "table_2_0", self.CAND), {"kind": "undo"}, t)


if __name__ == "__main__":
    unittest.main()
