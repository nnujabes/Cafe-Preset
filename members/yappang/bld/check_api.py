#!/usr/bin/env python3
"""주소 검색 API + 건축물대장 API 시험 호출 (12.07). 키 값은 출력하지 않음.
사용 (저장소 아무 곳에서): python members/yappang/bld/check_api.py ["주소"]
키는 저장소 맨 위 .env 의 JUSO_API_KEY, BLD_API_KEY 를 읽음 (git 제외)."""
import json, os, sys, urllib.request, urllib.parse, urllib.error
if hasattr(sys.stdout, "reconfigure"): sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.."))
E = {}
for l in open(os.path.join(ROOT, ".env"), encoding="utf-8-sig"):
    k, _, v = l.strip().partition("=")
    if k and not k.startswith("#"): E[k.strip()] = v.strip()
for k in ("JUSO_API_KEY", "BLD_API_KEY"): print(k, "읽음" if E.get(k) else "없음")
ADDR = sys.argv[1] if len(sys.argv) > 1 else "서울특별시 중구 세종대로 110"
def get(url, params):
    with urllib.request.urlopen(url + "?" + urllib.parse.urlencode(params), timeout=20) as r:
        return r.status, r.read().decode("utf-8", "replace")
hide = lambda s: s.replace(E.get("BLD_API_KEY", "@@"), "***").replace(E.get("JUSO_API_KEY", "@@"), "***")
print("\n[1] 주소 검색:", ADDR)
try:
    st, body = get("https://business.juso.go.kr/addrlink/addrLinkApi.do", {"confmKey": E["JUSO_API_KEY"], "currentPage": 1, "countPerPage": 3, "keyword": ADDR, "resultType": "json"})
except Exception as e: sys.exit(f"주소 API 호출 실패: {type(e).__name__} {hide(str(e))}")
j = json.loads(body); c = j["results"]["common"]
print("HTTP", st, "| 코드", c["errorCode"], c["errorMessage"], "| 건수", c["totalCount"])
js = j["results"]["juso"] or []
if not js: sys.exit("주소 결과 없음")
z = js[0]
for k in ["roadAddr", "jibunAddr", "bdNm", "admCd", "mtYn", "lnbrMnnm", "lnbrSlno", "udrtYn", "bdMgtSn"]: print(f"  {k}: {z.get(k)}")
p = {"serviceKey": E["BLD_API_KEY"], "sigunguCd": z["admCd"][:5], "bjdongCd": z["admCd"][5:], "platGbCd": z["mtYn"],
     "bun": str(z["lnbrMnnm"]).zfill(4), "ji": str(z["lnbrSlno"]).zfill(4), "numOfRows": 10, "pageNo": 1, "_type": "json"}
print("\n[2] 건축물대장 표제부:", {k: v for k, v in p.items() if k != "serviceKey"})
try:
    st, body = get("https://apis.data.go.kr/1613000/BldRgstHubService/getBrTitleInfo", p)
except urllib.error.HTTPError as e: sys.exit(f"대장 API HTTP 오류 {e.code}: {hide(e.read()[:300].decode('utf-8','replace'))}")
except Exception as e: sys.exit(f"대장 API 호출 실패: {type(e).__name__} {hide(str(e))}")
print("HTTP", st)
try: b = json.loads(body)["response"]
except Exception: sys.exit("JSON이 아닌 응답(앞 300자): " + hide(body[:300]))
print("결과", b["header"], "| 건수", b["body"].get("totalCount"))
items = b["body"].get("items") or {}; it = items.get("item", []) if isinstance(items, dict) else []
for x in (it if isinstance(it, list) else [it])[:3]:
    print("  ", {k: x.get(k) for k in ["bldNm", "dongNm", "mainPurpsCdNm", "etcPurps", "grndFlrCnt", "ugrndFlrCnt", "totArea", "useAprDay", "platPlc"]})
print("\n시험 끝 (키 값은 출력하지 않음)")
