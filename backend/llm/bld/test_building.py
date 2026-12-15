#!/usr/bin/env python3
"""building.py 시험 (12.07). 기본은 가짜 응답으로 네트워크 없이 시험, 실제 API 시험은 BLD_LIVE=1 일 때만 (키는 .env, 출력하지 않음).
사용: python test_building.py            (가짜 응답)
      BLD_LIVE=1 python test_building.py (실제 API 포함, 캐시 안 씀)
가짜 응답은 12.07 실측을 따라 만듦: getBrExposInfo는 dongNm 조건을 무시하고 모든 동을 줌, getBrExposPubuseAreaInfo는 dongNm·hoNm이 같은 것만 줌."""
import json, os, sys, unittest, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import building as B

ROAD = "경기도 용인시 수지구 성복2로 174"
JUSO = {"admCd": "4146510600", "mtYn": "0", "lnbrMnnm": "752", "lnbrSlno": "0", "roadAddr": ROAD + " (성복동, 성동마을 수지자이아파트)",
        "jibunAddr": "경기도 용인시 수지구 성복동 752 성동마을 수지자이아파트", "bdNm": "성동마을 수지자이아파트"}
TITLES = [{"dongNm": n, "regstrGbCdNm": "집합", "mainAtchGbCd": "0", "mainPurpsCdNm": u, "grndFlrCnt": 3, "ugrndFlrCnt": 1, "totArea": a}
          for n, u, a in [("108동", "공동주택", 9000), ("109동", "공동주택", 8000), ("상가동", "제1종근린생활시설", 1966.52)]]
# (동, 호, 층, 전유/공용, 용도, 면적)
EXPOS = [("108동", "202", 2, "전유", "아파트", 149.554), ("108동", "202", 0, "공용", "아파트", 42.777),
         ("109동", "202", 2, "전유", "아파트", 84.996), ("109동", "202", 0, "공용", "아파트", 36.219),
         ("상가동", "202", 2, "전유", "학원", 73.92), ("상가동", "202", 0, "공용", "학원", 26.534), ("상가동", "101", 1, "전유", "소매점", 50.0)]

def row(e):
    d, h, f, g, u, a = e
    return {"dongNm": d, "hoNm": h, "flrGbCdNm": "지상" if f else "각층", "flrNo": f, "exposPubuseGbCdNm": g, "mainPurpsCdNm": u, "area": a}

class Fake:
    """urllib 대신 쓰는 가짜 opener. fail: 이 이름의 건축물대장 함수는 JSON이 아닌 응답을 줌. calls: 부른 (함수, 조건) 기록"""
    def __init__(self, fail=(), expos=None, titles=None): self.fail = set(fail); self.calls = []; self.expos = expos or EXPOS; self.titles = titles or TITLES
    def __call__(self, url):
        p = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        if "addrLinkApi" in url:
            kw = p["keyword"]; ok = kw.startswith(ROAD) and set(kw[len(ROAD):].split()) <= {"상가동", "108동"}
            return json.dumps({"results": {"common": {"errorCode": "0"}, "juso": [JUSO] if ok else []}})
        op = url.split("?")[0].split("/")[-1]; self.calls.append((op, {k: p[k] for k in ("dongNm", "hoNm") if k in p}))
        if op in self.fail: return "<html>Service Error</html>"
        if op == "getBrTitleInfo": items = self.titles
        elif op == "getBrExposInfo": items = [row(e) for e in self.expos]  # 동 조건 무시
        elif op == "getBrExposPubuseAreaInfo":
            items = [row(e) for e in self.expos if p.get("dongNm", e[0]) == e[0] and p.get("hoNm", e[1]) == e[1]]
        else: items = []
        n, pg = int(p["numOfRows"]), int(p["pageNo"])
        return json.dumps({"response": {"header": {"resultCode": "00"}, "body": {"totalCount": len(items), "items": {"item": items[(pg - 1) * n: pg * n]}}}})

def look(addr, fake=None, **kw):
    f = fake or Fake()
    return B.lookup(addr, client=B.Client(env={"JUSO_API_KEY": "x", "BLD_API_KEY": "y"}, cache_dir=None, opener=f, sleeps=(0, 0, 0)), **kw), f

class TestFake(unittest.TestCase):
    def test1_sanga_202(self):  # 상가동 202호 = 학원 73.92 (12개 동 합계가 아님)
        r, _ = look(ROAD, dong="상가동", ho="202호"); b = r["building"]
        self.assertEqual((b["area_registered_m2"], b["use"], b["floor"]), (73.92, "학원", 2))
        self.assertEqual({x["dongNm"] for x in r["detail"]["expos"]}, {"상가동"})  # 공용은 detail에만, 다른 동 행 없음
        self.assertEqual(set(b), {"address", "use", "floor", "area_registered_m2", "violation"})  # 공간 스키마 v1.7 필드만

    def test2_108_202(self):
        r, _ = look(ROAD, dong="108동", ho="202호"); b = r["building"]
        self.assertEqual((b["area_registered_m2"], b["use"]), (149.55, "아파트"))  # 면적은 소수 둘째 자리까지 반올림 (기존 동작)

    def test3_no_dong_many_dongs(self):  # 동 없음: 표제부도 면적도 고르지 않고 동 목록만
        r, f = look(ROAD, ho="202호"); b = r["building"]
        self.assertIsNone(b["area_registered_m2"]); self.assertIsNone(b["use"])
        self.assertEqual({d["dongNm"] for d in r["candidates"]["dongs"]}, {"108동", "109동", "상가동"})
        self.assertTrue(any("동을 정하지 않아" in n for n in r["notes"]))
        self.assertNotIn("getBrExposPubuseAreaInfo", [c[0] for c in f.calls])

    def test4_ho_known_skips_unit_list(self):  # 호수를 알면 호 목록(getBrExposInfo)을 부르지 않고 동·호로 바로 조회 (호 목록이 실패해도 상관없음)
        r, f = look(ROAD, Fake(fail={"getBrExposInfo"}), dong="상가동", ho="202호"); b = r["building"]
        self.assertEqual((b["area_registered_m2"], b["use"]), (73.92, "학원"))
        self.assertIn(("getBrExposPubuseAreaInfo", {"dongNm": "상가동", "hoNm": "202"}), f.calls)
        self.assertNotIn("getBrExposInfo", [c[0] for c in f.calls])

    def test4b_unit_list_fails_without_ho(self):  # 호수를 모를 때 호 목록 호출이 실패하면 원인이 notes에 남음
        r, _ = look(ROAD, Fake(fail={"getBrExposInfo"}), dong="상가동")
        self.assertTrue(any("JSONDecodeError" in n and "Service Error" in n for n in r["notes"])); self.assertIsNone(r["building"]["area_registered_m2"])

    def test4c_missing_ho(self):  # 결과가 없을 때만 "없는 호"
        r, _ = look(ROAD, dong="상가동", ho="999호")
        self.assertIsNone(r["building"]["area_registered_m2"]); self.assertTrue(any("'999호'가 없음" in n for n in r["notes"]))

    def test5_name_in_address(self):  # 단지 이름 + 상가동 202호
        r, _ = look(ROAD + " 성동마을수지자이1차 상가동 202호"); b = r["building"]
        self.assertEqual((b["area_registered_m2"], b["use"], b["floor"]), (73.92, "학원", 2))
        self.assertTrue(any("다시 검색" in n for n in r["notes"]))
        self.assertIn("상가동", b["address"])

    def test6_unknown_dong(self):  # 표제부에 없는 동이면 주건축물로 대신하지 않음
        r, _ = look(ROAD, dong="999동", ho="202호")
        self.assertIsNone(r["building"]["area_registered_m2"]); self.assertIsNone(r["building"]["use"])

    def test7_split_detail_unchanged(self):
        self.assertEqual(B.split_detail("서울특별시 마포구 양화로 188 2층 201호"), ("서울특별시 마포구 양화로 188", {"floor": 2, "ho": "201"}))
        self.assertEqual(B.split_detail("서울특별시 마포구 동교동 190-1")[1], {})

def big_complex():
    """1,000행이 넘는 큰 단지 (가짜): 15개 동 × 80호(16층 × 5) 전유 1,200행 + 105동 1201~1204호 공용 4행 = 1,204행, 여러 동이 섞인 순서"""
    import random
    ex = [(f"{n}동", f"{fl}{k:02d}", fl, "전유", "아파트", 84.99) for n in range(101, 116) for fl in range(1, 17) for k in range(1, 6)]
    ex += [("105동", f"12{k:02d}", 0, "공용", "아파트", 30.0) for k in range(1, 5)]
    random.Random(7).shuffle(ex); return ex
BIG_TITLES = [{"dongNm": f"{n}동", "regstrGbCdNm": "집합", "mainAtchGbCd": "0", "mainPurpsCdNm": "공동주택", "grndFlrCnt": 16, "ugrndFlrCnt": 1, "totArea": 9000 + n} for n in range(101, 116)]

class TestBigComplex(unittest.TestCase):
    """1,000행이 넘는 단지 (12.08 버그: bld()가 50개 × 20쪽에서 멈춰 호실이 빠짐)"""
    def test_ho_known(self):  # 105동 1201호 → 호 목록 없이 바로 면적
        ex = big_complex(); self.assertEqual(len(ex), 1204)
        r, f = look(ROAD, Fake(expos=ex, titles=BIG_TITLES), dong="105동", ho="1201호"); b = r["building"]
        self.assertEqual((b["area_registered_m2"], b["use"], b["floor"]), (84.99, "아파트", 12))
        self.assertEqual({x["dongNm"] for x in r["detail"]["expos"]}, {"105동"})
        self.assertNotIn("getBrExposInfo", [c[0] for c in f.calls])
    def test_no_ho_lists_all_units(self):  # 호수 없이 → 105동 80개 호실이 빠짐없이 (25쪽까지 받음)
        ex = big_complex(); r, f = look(ROAD, Fake(expos=ex, titles=BIG_TITLES), dong="105동")
        got = {u["hoNm"] for u in r["candidates"]["units"]}
        self.assertEqual(got, {f"{fl}{k:02d}" for fl in range(1, 17) for k in range(1, 6)})
        self.assertEqual({u["dongNm"] for u in r["candidates"]["units"]}, {"105동"})
        self.assertEqual([c[0] for c in f.calls].count("getBrExposInfo"), 25)  # 1,204행 ÷ 50 = 25쪽 (예전 상한 20쪽이면 빠짐)
        self.assertFalse(any("일부만" in n for n in r["notes"]))
    def test_page_cap_note(self):  # 안전 상한에 걸려 다 못 받으면 notes에 받은 수/전체
        old = B.MAX_PAGES; B.MAX_PAGES = 5
        try: r, _ = look(ROAD, Fake(expos=big_complex(), titles=BIG_TITLES), dong="105동")
        finally: B.MAX_PAGES = old
        self.assertIn("호실 목록 일부만 받음 (250/1204)", r["notes"])

class TestRetry(unittest.TestCase):
    """재시도: 2초→5초→10초 쉬고 모두 4번. 빈 응답도 재시도 (time.sleep은 기록만 하고 실제로 쉬지 않음)"""
    def run_get(self, replies):
        waits = []; seq = iter(replies); calls = []
        def opener(url): calls.append(url); return next(seq)
        real = B.time.sleep; B.time.sleep = waits.append
        try:
            c = B.Client(env={"BLD_API_KEY": "y"}, cache_dir=None, opener=opener)
            try: res = c._get("https://x/op", {"a": 1}, {"serviceKey": "y"})
            except RuntimeError as e: res = e
        finally: B.time.sleep = real
        return res, waits, len(calls)
    def test_default_schedule(self):
        c = B.Client(env={}, cache_dir=None); self.assertEqual((c.sleeps, c.tries), ((2, 5, 10), 4))
    def test_empty_then_ok(self):  # 빈 응답 2번 뒤 성공 → 2초, 5초 쉬고 3번째에 성공
        res, waits, n = self.run_get(["", "", '{"ok": 1}'])
        self.assertEqual((res, waits, n), ({"ok": 1}, [2, 5], 3))
    def test_all_four_fail(self):  # 4번 모두 빈 응답 → 2, 5, 10초 쉬고 실패, 오류에 "4번"
        res, waits, n = self.run_get(["", "", "", ""])
        self.assertIsInstance(res, RuntimeError); self.assertIn("4번", str(res)); self.assertEqual((waits, n), ([2, 5, 10], 4))

class TestNoErrorCache(unittest.TestCase):
    """오류 응답(JSON, 예 E0007)은 캐시 파일로 남기지 않음 (12.08 리뷰 반영). 첫 호출 오류 → 두 번째 호출은 다시 API를 불러 정상"""
    JUSO_ERR = {"results": {"common": {"errorCode": "E0007", "errorMessage": "승인되지 않은 KEY"}}}
    JUSO_OK = {"results": {"common": {"errorCode": "0"}, "juso": [JUSO]}}
    BLD_ERR = {"response": {"header": {"resultCode": "30", "resultMsg": "SERVICE KEY IS NOT REGISTERED ERROR."}}}
    BLD_OK = {"response": {"header": {"resultCode": "00"}, "body": {"totalCount": 1, "items": {"item": [{"dongNm": "상가동"}]}}}}
    def setUp(self):
        import tempfile; self.td = tempfile.TemporaryDirectory(); self.addCleanup(self.td.cleanup); self.calls = 0
    def client(self, replies):
        seq = iter(replies)
        def opener(url): self.calls += 1; return json.dumps(next(seq), ensure_ascii=False)
        return B.Client(env={"JUSO_API_KEY": "x", "BLD_API_KEY": "y"}, cache_dir=self.td.name, opener=opener, sleeps=(0, 0, 0))
    def files(self): return [f for f in os.listdir(self.td.name) if f.endswith(".json")]
    def test_juso(self):
        c = self.client([self.JUSO_ERR, self.JUSO_OK])
        with self.assertRaises(RuntimeError) as e: c.juso("a")
        self.assertIn("E0007", str(e.exception)); self.assertEqual((self.calls, self.files()), (1, []))  # 오류는 저장 안 됨
        self.assertEqual(len(c.juso("a")), 1); self.assertEqual((self.calls, len(self.files())), (2, 1))  # 두 번째는 API를 다시 불러 정상, 이제 저장됨
        c.juso("a"); self.assertEqual(self.calls, 2)  # 세 번째는 캐시
    def test_bld(self):
        c = self.client([self.BLD_ERR, self.BLD_OK])
        with self.assertRaises(RuntimeError) as e: c.bld("getBrTitleInfo", {"bun": "1"})
        self.assertIn("30", str(e.exception)); self.assertEqual((self.calls, self.files()), (1, []))
        self.assertEqual(c.bld("getBrTitleInfo", {"bun": "1"}), [{"dongNm": "상가동"}]); self.assertEqual((self.calls, len(self.files())), (2, 1))
        c.bld("getBrTitleInfo", {"bun": "1"}); self.assertEqual(self.calls, 2)
    def test_old_error_cache_ignored(self):  # 예전 방식으로 저장된 오류 캐시는 쓰지 않고 다시 부름
        c = self.client([self.JUSO_ERR, self.JUSO_OK]); prm = {"currentPage": 1, "countPerPage": 10, "keyword": "a", "resultType": "json"}
        c._get(B.JUSO_URL, prm, {"confmKey": "x"})  # ok 없이 부르면 오류 응답도 저장됨 (예전 동작)
        self.assertEqual(len(self.files()), 1)
        self.assertEqual(len(c.juso("a")), 1); self.assertEqual(self.calls, 2)

@unittest.skipUnless(os.environ.get("BLD_LIVE") == "1", "실제 API 시험은 BLD_LIVE=1 일 때만")
class TestLive(unittest.TestCase):
    def lk(self, *a, **k): return B.lookup(*a, client=B.Client(cache_dir=None), **k)
    def test_gwanak_158_1f(self):
        r = self.lk("서울특별시 관악구 관악로 158 1층"); self.assertEqual(r["building"]["area_registered_m2"], 351.28, r["notes"])
    def test_gangnam_396_2(self):
        r = self.lk("서울특별시 강남구 강남대로 396", ho="강남역 2구역"); self.assertEqual(r["building"]["area_registered_m2"], 1877.6, r["notes"])
    def test_seongbok_sanga_202(self):
        r = self.lk(ROAD, dong="상가동", ho="202호"); b = r["building"]; self.assertEqual((b["area_registered_m2"], b["use"]), (73.92, "학원"), r["notes"])

if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"): sys.stdout.reconfigure(encoding="utf-8")
    unittest.main(verbosity=2)
