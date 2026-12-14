"""창가 쪽 이동 (12.11): python -m unittest test_postcheck_window  (모델 서버 없이)"""
import json, pathlib, unittest
from postcheck import PostCheck
from ax_client import AXClient

SPEC = pathlib.Path(__file__).resolve().parents[4] / "docs/id_spec/cafepreset_id_spec.json"
OBJS = [("counter_0", "카운터"), ("table_2_0", "2인 테이블, 안쪽"), ("sofa_0", "소파, 카운터 앞")]
SYS = AXClient.sys_modify("modern", 24, OBJS, "table_2_0")
MOVE = lambda dx, dy: json.dumps({"intent": "modify", "ops": [{"op": "move", "target": "table_2_0", "dx": dx, "dy": dy}]})


class WindowTest(unittest.TestCase):
    pc = PostCheck(str(SPEC))

    def ops(self, answer, user, window):
        out, notes = self.pc.fix(SYS, answer, [], user=user, window=window)
        return json.loads(out)["ops"][0], notes

    def test_dir(self):
        cases = {"창: 오른쪽 벽": (1, 0), "창: 왼쪽 벽": (-1, 0), "창: 앞 벽(입구 벽)": (0, -1), "창: 뒤 벽": (0, 1),
                 "창: 없음": None, None: None, "창: 앞(입구 벽) 6.0m, 오른쪽 3.0m": (0, -1),
                 "창: 앞(입구 벽) 2.0m, 오른쪽 8.0m": (1, 0), "창: 안쪽 끝 4.0m": (0, 1)}
        for w, d in cases.items():
            self.assertEqual(PostCheck.window_dir(w), d, w)

    def test_move_to_window(self):
        o, _ = self.ops(MOVE(0, 0.3), "창가 쪽으로 옮겨 줘", "창: 오른쪽 벽")
        self.assertEqual((o["dx"], o["dy"]), (0.3, 0))
        o, _ = self.ops(MOVE(0, 0.3), "2인 테이블 창가로 옮겨 줘", "창: 앞 벽(입구 벽)")
        self.assertEqual((o["dx"], o["dy"]), (0, -0.3))
        o, _ = self.ops(MOVE(0, 0.5), "창가 쪽으로 50cm 옮겨 줘", "창: 왼쪽 벽")  # 거리는 모델 값
        self.assertEqual((o["dx"], o["dy"]), (-0.5, 0))
        o, _ = self.ops(MOVE(0, 0), "창문 가까이 놔 줘", "창: 뒤 벽")  # 0이면 기본 거리
        self.assertEqual((o["dx"], o["dy"]), (0, 0.3))

    def test_not_changed(self):
        for user, window in (("창가 테이블 안쪽으로 옮겨 줘", "창: 오른쪽 벽"), ("오른쪽으로 옮겨 줘", "창: 왼쪽 벽"),
                             ("창가 쪽으로 옮겨 줘", None), ("창가 쪽으로 옮겨 줘", "창: 없음"),
                             ("창가로부터 조금 떨어뜨려 줘", "창: 오른쪽 벽")):
            o, notes = self.ops(MOVE(0, 0.3), user, window)
            self.assertEqual((o["dx"], o["dy"]), (0, 0.3), user)
            self.assertFalse([n for n in notes if "창가" in n], user)

    def test_not_move(self):  # 이동이 아닌 답은 그대로
        ans = json.dumps({"intent": "modify", "ops": [{"op": "set_color", "target": "table_2_0", "value": "white"}]})
        out, notes = self.pc.fix(SYS, ans, [], user="창가 쪽으로 옮겨 줘", window="창: 오른쪽 벽")
        self.assertEqual(json.loads(out), json.loads(ans))


if __name__ == "__main__":
    unittest.main()
