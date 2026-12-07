"""점검 로직 v1 시험: python -m unittest test_checkup -v"""
import json, os, unittest, copy
import checkup as C
EX = os.path.join(os.path.dirname(__file__), "..", "..", "..", "docs", "schemas", "space", "examples")
ld = lambda n: json.load(open(os.path.join(EX, n), encoding="utf-8"))
S, A = ld("space_S03.json"), ld("candidate_S03_a.json")
st = lambda r: {(i["id"], i["candidate_id"]): i["status"] for i in r["items"]}

class T(unittest.TestCase):
    def test_example_s03(self):
        r = C.run(S, [A]); s = st(r)
        self.assertEqual(len(r["items"]), 12); self.assertEqual(r["listing_summary"], "전용 82.8㎡, 1층, 전면 유리")
        self.assertEqual((s[("toilet", None)], s[("building_use", None)], s[("accessibility", None)]), ("ok", "ok", "ok"))
        self.assertEqual(s[("neighbor_noise", "a")], "check")
    def test_no_user_input_all_check(self):  # user_input 없음·null → 모두 check (형식 4.3)
        sp = copy.deepcopy(S); sp.pop("user_input"); sp["building"] = {"use": None, "floor": None, "area_registered_m2": None, "violation": None}
        r = C.run(sp); self.assertTrue(all(i["status"] == "check" for i in r["items"]))
        self.assertEqual(r["listing_summary"], "면적 약 83㎡, 전면 유리")
    def test_rules_always_check(self):  # ① 주차 ② 간판 영업 신고는 항상 check, risk는 쓰지 않음 (④)
        r = C.run(S, [A])
        for i in r["items"]:
            if i["id"] in ("parking", "signage", "business_report"): self.assertEqual(i["status"], "check")
            self.assertNotEqual(i["status"], "risk"); self.assertFalse(i["highlight"])
    def test_other_use(self):  # 근린생활시설이 아닌 용도 (예: 학원) → check
        sp = copy.deepcopy(S); sp["building"]["use"] = "학원"; sp["building"]["floor"] = -1
        r = C.run(sp); self.assertEqual(st(r)[("building_use", None)], "check"); self.assertIn("지하 1층", r["listing_summary"])
    def test_candidate_fields(self):
        r = C.run(S, [A, dict(A, candidate_id="b", revision=1)])
        ids = [(i["id"], i["candidate_id"], i["candidate_revision"]) for i in r["items"] if i["candidate_id"]]
        self.assertEqual(ids, [("egress_route", "a", 2), ("neighbor_noise", "a", 2), ("egress_route", "b", 1), ("neighbor_noise", "b", 1)])
    def test_ax_items(self):  # 점검 설명 대상 8개 = display_only false, 근거 조문 있음
        r = C.run(S); ax = [i for i in r["items"] if not i["display_only"]]
        self.assertEqual(len(ax), 8); self.assertTrue(all(i["statute"] for i in ax))

if __name__ == "__main__": unittest.main()
