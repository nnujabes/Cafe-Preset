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
    def test_clause_by_answer(self):  # 조문 요지는 항목·답변별 고정, 영업 신고·화면 전용은 없음
        def ids(**answers):
            sp = copy.deepcopy(S); sp["user_input"].update(answers.get("u", {})); sp["building"].update(answers.get("b", {}))
            return {i["id"]: (i["clause"] or {}).get("chunk_id") for i in C.run(sp, [A])["items"]}
        a = ids(u={"toilet": "in_unit", "kitchen_partition": "yes", "water_supply": "other"}, b={"use": "제2종근린생활시설"})
        self.assertEqual((a["toilet"], a["kitchen_partition"], a["water_supply"], a["building_use"]),
                         ("fsr_b14_8_ga_4_na", "fsr_b14_8_ga_2_ga", "fsr_b14_8_ga_3_na", "bd_b1_4_a"))
        b = ids(u={"toilet": "shared", "kitchen_partition": None, "water_supply": "public"}, b={"use": None})
        self.assertEqual((b["toilet"], b["kitchen_partition"], b["water_supply"], b["building_use"]),
                         ("fsr_b14_8_ga_4_ga", "fsr_b14_8_ga_2_da", "fsr_b14_8_ga_3_ga", "bd_b1_3_na"))
        self.assertEqual(b["accessibility"], "acc_b2_3_na_cafe")
        for k in ("business_report", "multi_use_facility", "utilities", "egress_route", "neighbor_noise"): self.assertIsNone(b[k])
    def test_clause_text(self):  # 요지는 "~다"로 끝나고 금지 표현이 없음
        for c in C.CLAUSES["clauses"].values():
            self.assertTrue(c["summary"].endswith("다")); self.assertFalse(any(w in c["summary"] for w in C.FORBIDDEN))

if __name__ == "__main__": unittest.main()
