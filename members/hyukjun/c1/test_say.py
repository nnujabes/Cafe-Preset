"""가구 말 알아듣기: 하지 말라는 말은 명령이 아님 (12.14 해찬 #115). 외장 SSD 없이 실행."""
import unittest

import say

CAND = {"furniture": [{"id": "table_2_0", "type": "table_2"}, {"id": "table_2_1", "type": "table_2"}, {"id": "plant_0", "type": "plant"}]}


class SayTest(unittest.TestCase):
    def said(self, text, selected="table_2_0"):
        return say.parse(text, selected, CAND)

    def test_dont_is_not_a_command(self):
        for text in ("이거 없애지 마", "돌리지 마세요", "전체 배치 바꾸지 마", "이거 옮기지 말고 둬", "안 옮겨도 돼", "화분은 빼지 말아 줘",
                     "바닥은 바꾸지 마", "추가하지 않아도 돼", "벽에 붙이지 마"):
            got = self.said(text)
            self.assertEqual(got and got["kind"], "ask", text)
            self.assertIn("그대로", got["question"])

    def test_requests_still_work(self):
        for text, op in (("이거 없애 줘", "remove"), ("90도 돌려 줘", "rotate"), ("오른쪽으로 1m 옮겨 줘", "move"), ("화분 하나 추가해 줘", "add")):
            self.assertEqual([o["op"] for o in self.said(text)["ops"]], [op], text)
        self.assertEqual(self.said("전체 배치를 바꿔 줘")["kind"], "relayout")

    def test_not_too_dark_goes_to_ax(self):
        for text in ("너무 어둡지 않게 해 줘", "답답하지 않은 색으로 바꿔 줘"):
            self.assertIsNone(self.said(text), text)


if __name__ == "__main__":
    unittest.main()
