#!/usr/bin/env python3
"""건축물대장 함수 (12.07, 병수). 주소 → 공간 JSON v1.7의 building 값.
building = {"address", "use", "floor", "area_registered_m2", "violation"}  (space_json_v1.7, 모르면 null → 점검은 "확인 필요")
- 주소 검색: 도로명주소 검색 API (business.juso.go.kr/addrlink/addrLinkApi.do), 키 .env JUSO_API_KEY
- 건축물대장: 국토교통부_건축HUB_건축물대장정보 서비스 (apis.data.go.kr/1613000/BldRgstHubService), 키 .env BLD_API_KEY
  표제부(getBrTitleInfo): 동 목록, 일반/집합 구분, 주용도·층수
  집합건축물: 전유부(getBrExposInfo) 호 목록 → 전유공용면적(getBrExposPubuseAreaInfo)의 "전유" 면적 = 전용면적
  일반건축물: 호별 대장이 없음 → 층별개요(getBrFlrOulnInfo)의 그 층 면적 (층 전체 면적이라 매장이 층 일부면 다름, notes에 적음)
- violation: 이 API에 위반건축물 항목이 없어 항상 null (12.07 결정, notes에 이유)
- 실패해도 예외를 내지 않고 값은 null, 이유는 notes. 같은 요청은 data/bld/cache 에 저장해 다시 부르지 않음 (git 제외)
- 12.07 수정 (상가동 202호가 12개 동 합계로 나온 문제): getBrExposInfo는 dongNm 조건을 무시하므로 호 목록은 동별로 걸러 쓰고,
  면적 조회(getBrExposPubuseAreaInfo)에는 표제부에서 고른 동 이름을 꼭 넣음 (호 목록 호출이 실패해도). 돌아온 행도 그 동·호만 남겨 더함.
  집합건축물에 주건축물 동이 여럿인데 동을 안 정했으면 표제부·면적을 고르지 않고 동 목록만 돌려줌 (합산·대표 동 고르기 금지).
  주소 끝의 "상가동 202호"처럼 숫자 없는 동 이름도 표제부 동 목록에 있을 때만 동으로 봄. 주소 검색이 0건이면 건물 이름을 떼고 도로명+번지로 다시 검색.
  공용 면적은 detail["expos"]에만 있고 building에는 전유 면적만 씀 (공간 스키마 v1.7 필드 그대로).
사용: from building import lookup; r = lookup("서울특별시 마포구 양화로 188", ho="101호")  →  r["building"], r["notes"], r["candidates"]
명령 창: python building.py "주소" [--dong 동] [--ho 호] [--floor 층(지하는 -1)]"""
import hashlib, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.."))
CACHE = os.path.join(ROOT, "data", "bld", "cache")
JUSO_URL = "https://business.juso.go.kr/addrlink/addrLinkApi.do"
BLD_URL = "https://apis.data.go.kr/1613000/BldRgstHubService/"
CAFE = re.compile(r"휴게음식점|일반음식점|제과점|근린생활시설")  # 일반건축물 한 층에 용도가 여럿일 때 고르는 기준
NOT_SHOP = re.compile(r"주차|관리실|방재실|기계실|전기|발전기|계단|화장실|창고")  # 용도가 근린생활시설이어도 매장이 아닌 곳
MAX_PAGES = 100  # 한 호출에서 받는 쪽 수 안전 상한 (50개씩 = 5,000행). 큰 단지는 1,000행이 넘음 (예: 1,204행 단지)
VIOLATION_NOTE = "위반건축물 여부는 건축물대장 API에서 제공하지 않음 → null"

def load_env(path=os.path.join(ROOT, ".env")):
    env = {}
    if os.path.exists(path):
        for l in open(path, encoding="utf-8-sig"):
            k, _, v = l.strip().partition("=")
            if k and not k.startswith("#"): env[k.strip()] = v.strip()
    return env

def _blank(v):
    return v is None or (isinstance(v, str) and not v.strip())
def _s(v):
    return None if _blank(v) else str(v).strip()
def _norm_ho(v):  # "101호", "제101호", "B101" → "101" / "B101"
    v = _s(v)
    return None if v is None else re.sub(r"^제|호$", "", v.replace(" ", ""))
def _norm_dong(v):
    v = _s(v)
    return None if v is None else re.sub(r"^제|동$", "", v.replace(" ", ""))

def split_detail(address):
    """주소 끝의 동·호·층을 떼어 냄. "… 양화로 188 2층 201호" → ("… 양화로 188", {"floor": 2, "ho": "201"})
    읍면동 이름(동교동 등)과 헷갈리지 않게 동은 '숫자/영문 + 동' 이면서 뒤에 호가 올 때만 봄"""
    a = address.strip(); d = {}
    m = re.search(r"\s(제?\s*[A-Za-z]?\d+[A-Za-z]?)\s*호\s*$", a)
    if m: d["ho"] = _norm_ho(m.group(1)); a = a[:m.start()].rstrip(" ,")
    m = re.search(r"\s(지하|B)?\s*(\d+)\s*층\s*$", a)
    if m: d["floor"] = -int(m.group(2)) if m.group(1) else int(m.group(2)); a = a[:m.start()].rstrip(" ,")
    if "ho" in d:
        m = re.search(r"\s(제?\s*[A-Za-z0-9]+)\s*동\s*$", a)
        if m and re.search(r"\d|[A-Za-z]", m.group(1)): d["dong"] = _norm_dong(m.group(1)); a = a[:m.start()].rstrip(" ,")
    return a, d

def _juso_ok(b):  # 주소 검색 정상 응답: results.common.errorCode == "0" (아니면 캐시에 저장하지 않음)
    try: return b["results"]["common"]["errorCode"] == "0"
    except (KeyError, TypeError): return False
def _bld_ok(b):  # 건축물대장 정상 응답: response.header.resultCode가 "00" 또는 "0"
    try: return b["response"]["header"]["resultCode"] in ("00", "0")
    except (KeyError, TypeError): return False

class Client:
    def __init__(self, env=None, cache_dir=CACHE, opener=None, sleeps=(2, 5, 10)):  # 12.07: 실패하면 2초→5초→10초 쉬고 다시 (처음 1번 + 재시도 3번 = 모두 4번). 빈 응답·JSON 아닌 응답·HTTP 오류 모두 재시도
        self.env = env if env is not None else load_env(); self.cache_dir = cache_dir; self.sleeps = tuple(sleeps); self.tries = len(self.sleeps) + 1
        self.opener = opener or (lambda url: urllib.request.urlopen(url, timeout=30).read().decode("utf-8", "replace"))
    def _get(self, url, params, secret, ok=None):
        """ok(body)가 참인 응답만 캐시에 저장. 거짓이면 저장하지 않고 body를 그대로 돌려줘 부른 쪽이 오류를 처리 (12.08 리뷰 반영). ok가 없으면 예전처럼 모두 저장"""
        key = hashlib.sha1((url + json.dumps(params, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()[:20]
        cf = os.path.join(self.cache_dir, key + ".json") if self.cache_dir else None
        if cf and os.path.exists(cf):
            with open(cf, encoding="utf-8") as fh: old = json.load(fh)
            if ok is None or ok(old): return old  # 예전에 오류 응답이 저장돼 있으면 쓰지 않고 다시 부름
        q = dict(params); q.update(secret)
        err = None
        for t in range(self.tries):
            txt = ""
            try:
                txt = self.opener(url + "?" + urllib.parse.urlencode(q))
                body = json.loads(txt)
                if cf and (ok is None or ok(body)):
                    os.makedirs(self.cache_dir, exist_ok=True)
                    with open(cf, "w", encoding="utf-8") as fh: json.dump(body, fh, ensure_ascii=False)
                return body
            except urllib.error.HTTPError as e: err = f"HTTP {e.code}"
            except json.JSONDecodeError:  # 12.07: JSON이 아닌 응답(오류 문구 등)은 앞부분을 남김 (키 값은 가림)
                for v in secret.values(): txt = txt.replace(v, "<KEY>")
                err = "JSONDecodeError, 응답 앞부분 " + repr(txt[:80])
            except Exception as e: err = type(e).__name__
            if t < len(self.sleeps): time.sleep(self.sleeps[t])
        raise RuntimeError(f"{url.split('/')[-1]} 호출 실패 ({err}, {self.tries}번)")
    def juso(self, keyword, n=10):
        k = self.env.get("JUSO_API_KEY")
        if not k: raise RuntimeError(".env에 JUSO_API_KEY 없음")
        body = self._get(JUSO_URL, {"currentPage": 1, "countPerPage": n, "keyword": keyword, "resultType": "json"}, {"confmKey": k}, ok=_juso_ok)
        j = (body.get("results") or {}) if isinstance(body, dict) else {}; c = j.get("common") or {}
        if c.get("errorCode") != "0": raise RuntimeError(f"주소 검색 오류 {c.get('errorCode')} {c.get('errorMessage')}")
        return j.get("juso") or []
    def bld(self, op, lot, extra=None, rows=50, max_pages=None, info=None):
        """totalCount만큼 끝까지 받음 (안전 상한 MAX_PAGES쪽). info(dict)를 주면 {"total": 전체, "got": 받은 수}를 채움 → 받은 수 < 전체면 일부만 받은 것"""
        max_pages = max_pages or MAX_PAGES
        k = self.env.get("BLD_API_KEY")
        if not k: raise RuntimeError(".env에 BLD_API_KEY 없음")
        out = []; total = 0
        for page in range(1, max_pages + 1):
            p = {**lot, **(extra or {}), "numOfRows": rows, "pageNo": page, "_type": "json"}
            try: body = self._get(BLD_URL + op, p, {"serviceKey": k}, ok=_bld_ok)
            except RuntimeError as e:
                if page > 1: raise RuntimeError(f"{e} [{page}쪽]")  # 앞쪽은 받고 중간 쪽이 실패한 경우 표시
                raise
            r = body.get("response") if isinstance(body, dict) else None
            if not isinstance(r, dict) or not isinstance(r.get("header"), dict): raise RuntimeError(f"{op} 오류 응답 형식 {str(body)[:80]}")
            if r["header"].get("resultCode") not in ("00", "0"): raise RuntimeError(f"{op} 오류 {r['header']}")
            it = (r["body"].get("items") or {}); it = it.get("item", []) if isinstance(it, dict) else []
            it = it if isinstance(it, list) else [it]; out += it; total = int(r["body"].get("totalCount") or 0)
            if len(out) >= total or not it: break
        if info is not None: info.update(total=max(total, len(out)), got=len(out))
        return out

def lot_of(j):
    """주소 검색 결과 → 건축물대장 지번 값"""
    return {"sigunguCd": j["admCd"][:5], "bjdongCd": j["admCd"][5:], "platGbCd": str(j.get("mtYn", "0")),
            "bun": str(j["lnbrMnnm"]).zfill(4), "ji": str(j["lnbrSlno"]).zfill(4)}

def _floor_of(row):
    """대장 행의 층 → 정수 (지하는 음수). flrGbCdNm 지하/지상, flrNo"""
    try: n = int(float(row.get("flrNo")))
    except (TypeError, ValueError): return None
    g = (row.get("flrGbCdNm") or "")
    if "지하" in g: return -abs(n)
    if "지상" in g or not g.strip(): return n
    return None  # 옥탑 등은 층 번호로 보지 않음 (12.07 실측: 옥탑 1층이 1층에 섞임)

def lookup(address, dong=None, ho=None, floor=None, client=None, pick=0):
    """주소(+동·호·층) → {"building": {...}, "notes": [...], "candidates": {...}, "detail": {...}}
    pick: 주소 검색 결과가 여럿일 때 쓸 번호 (화면에서 고름)"""
    c = client or Client(); notes = []; cand = {"addresses": [], "dongs": [], "units": []}; det = {}
    base, d = split_detail(address)
    ho_raw = re.sub(r"^제\s*|\s*호$", "", _s(ho) or "") or None  # 공백은 그대로 ("강남역 2구역")
    dong = _norm_dong(dong) or d.get("dong"); ho = _norm_ho(ho) or d.get("ho"); floor = floor if floor is not None else d.get("floor")
    b = {"address": address.strip() or None, "use": None, "floor": floor, "area_registered_m2": None, "violation": None}
    out = lambda: {"building": b, "notes": notes + [VIOLATION_NOTE], "candidates": cand, "detail": det}
    guess = None; keys = [base]  # 12.07: 호가 있고 동을 안 정했으면 끝의 "상가동" 같은 이름을 동 후보로 보고, 검색어에서는 뺀 것을 먼저 씀
    if ho and not dong:
        m = re.search(r"\s([가-힣A-Za-z0-9]+동)\s*$", base)
        if m: guess = _norm_dong(m.group(1)); keys = [base[:m.start()].rstrip(" ,"), base]
    m = re.match(r"^(.*?[로길]\s*\d+(?:-\d+)?)(?=\s|$)", keys[0])  # 건물 이름이 붙어 0건이면 도로명+번지만 다시 검색
    if m and m.group(1) not in keys: keys.append(m.group(1))
    js = []
    try:
        for i, k in enumerate(keys):
            js = c.juso(k)
            if js:
                if i and k != base: notes.append(f"주소 검색 결과가 없어 '{k}'로 다시 검색함")
                break
    except Exception as e: notes.append(str(e)); return out()
    cand["addresses"] = [{"roadAddr": x.get("roadAddr"), "jibunAddr": x.get("jibunAddr"), "bdNm": x.get("bdNm")} for x in js]
    if not js: notes.append("주소 검색 결과 없음"); return out()
    if len(js) > 1: notes.append(f"주소 검색 결과 {len(js)}건 중 {pick + 1}번째를 씀")
    j = js[min(pick, len(js) - 1)]; lot = lot_of(j); det["juso"] = {k: j.get(k) for k in ("roadAddr", "jibunAddr", "bdNm", "admCd", "mtYn", "lnbrMnnm", "lnbrSlno")}; det["lot"] = lot
    b["address"] = " ".join(x for x in [j.get("roadAddr"), (dong + "동") if dong else None, (str(abs(floor)) + "층" if floor and floor > 0 else f"지하{abs(floor)}층" if floor else None), (ho + "호" if re.search(r"\d$", ho) else ho) if ho else None] if x)
    try: titles = c.bld("getBrTitleInfo", lot)
    except Exception as e: notes.append(str(e)); return out()
    if not titles: notes.append("표제부 없음"); return out()
    cand["dongs"] = [{"dongNm": _s(t.get("dongNm")), "use": _s(t.get("mainPurpsCdNm")), "kind": _s(t.get("regstrGbCdNm")), "grnd": t.get("grndFlrCnt"), "ugrnd": t.get("ugrndFlrCnt")} for t in titles]
    if not dong and guess and any(_norm_dong(x.get("dongNm")) == guess for x in titles):  # 주소 끝의 동 이름이 표제부 동 목록에 있을 때만 동으로 봄
        dong = guess; b["address"] = b["address"].replace(j.get("roadAddr"), f"{j.get('roadAddr')} {dong}동", 1)
    t = None
    if dong:
        t = next((x for x in titles if _norm_dong(x.get("dongNm")) == dong), None)
        if t is None: notes.append(f"표제부에 '{dong}동'이 없음 → 동 이름을 다시 확인 (동 목록은 candidates.dongs)"); return out()  # 12.07: 없는 동이면 주건축물로 대신하지 않음
    else:
        mains = [x for x in titles if str(x.get("mainAtchGbCd", "0")) == "0"] or titles
        if len(mains) > 1 and any(_s(x.get("regstrGbCdNm")) == "집합" for x in mains):  # 12.07: 집합건축물에 동이 여럿이면 고르지 않음
            notes.append(f"집합건축물에 동이 {len(mains)}개 → 동을 정하지 않아 용도·면적을 정하지 않음 (동 목록은 candidates.dongs)"); return out()
        if len(titles) > 1: notes.append(f"한 지번에 건물 {len(titles)}동 → 주건축물(연면적이 가장 큰 동)을 씀")
        t = max(mains, key=lambda x: float(x.get("totArea") or 0))
    tdong = _s(t.get("dongNm")); det["title"] = {k: t.get(k) for k in ("bldNm", "dongNm", "regstrGbCdNm", "mainPurpsCdNm", "etcPurps", "grndFlrCnt", "ugrndFlrCnt", "totArea", "useAprDay")}
    b["use"] = _s(t.get("mainPurpsCdNm"))
    kind = _s(t.get("regstrGbCdNm")) or ""
    if kind == "집합":
        tn = _norm_dong(tdong)
        if not ho:  # 호수를 모를 때만 호 목록을 받음 (후보 보여 주기). getBrExposInfo는 dongNm 조건을 무시하고 단지 전체를 순서 없이 줌 → 동은 걸러 씀
            inf = {}
            try: units = c.bld("getBrExposInfo", lot, info=inf)
            except Exception as e: notes.append(str(e)); units = []
            if inf and inf["got"] < inf["total"]: notes.append(f"호실 목록 일부만 받음 ({inf['got']}/{inf['total']})")
            units = [u for u in units if not tn or _norm_dong(u.get("dongNm")) == tn]
            cand["units"] = sorted({(_s(u.get("dongNm")) or "", _s(u.get("hoNm")) or "", _floor_of(u)) for u in units}, key=lambda x: (x[2] if x[2] is not None else 999, x[1]))
            cand["units"] = [{"dongNm": a or None, "hoNm": h or None, "floor": f} for a, h, f in cand["units"]]
            notes.append(f"집합건축물인데 호수를 몰라 전용면적을 정하지 않음 (호실 {len(units)}개)"); return out()
        # 호수를 알면 호 목록 없이 표제부에서 고른 동·호로 전유공용면적을 바로 부름 (큰 단지는 호 목록이 1,000행을 넘어 호실이 빠졌음, 12.08)
        rows = []
        try:
            for nm in dict.fromkeys(x for x in (ho_raw, ho) if x):  # 원문 호 이름(공백 포함) 먼저, 없으면 공백 뺀 이름
                f = {"hoNm": nm}
                if tdong: f["dongNm"] = tdong
                rows = [r for r in c.bld("getBrExposPubuseAreaInfo", lot, f) if (not tn or _norm_dong(r.get("dongNm")) == tn) and _norm_ho(r.get("hoNm")) == ho]  # 다른 동·호가 섞여 와도 이 동·호만 남김
                if rows: break
        except Exception as e: notes.append(str(e)); return out()
        if not rows: notes.append(f"전유공용면적에 '{ho}호'가 없음" + (f" ({tdong})" if tdong else "")); return out()
        if not tn and len({_norm_dong(r.get("dongNm")) for r in rows}) > 1:  # 동을 모르는데 같은 호가 여러 동에 있음 → 합산·대표 동 고르기 금지
            notes.append(f"'{ho}호'가 여러 동에 있음 → 동을 정하지 않아 면적을 정하지 않음 (동: {', '.join(sorted({_s(r.get('dongNm')) or '' for r in rows}))})"); return out()
        own = [r for r in rows if "전유" in (r.get("exposPubuseGbCdNm") or "")]
        det["expos"] = [{k: r.get(k) for k in ("dongNm", "hoNm", "flrGbCdNm", "flrNo", "exposPubuseGbCdNm", "mainPurpsCdNm", "etcPurps", "area")} for r in rows]
        if not own: notes.append("전유공용면적에 전유 면적이 없음"); return out()
        area = sum(float(r.get("area") or 0) for r in own)
        b["area_registered_m2"] = round(area, 2) if area > 0 else None
        fl = {_floor_of(r) for r in own} - {None}
        if b["floor"] is None and len(fl) == 1: b["floor"] = fl.pop()
        b["use"] = _s(own[0].get("mainPurpsCdNm")) or b["use"]
    else:
        try: flrs = c.bld("getBrFlrOulnInfo", lot, {"dongNm": tdong} if tdong else {})
        except Exception as e: notes.append(str(e)); return out()
        det["floors"] = [{k: r.get(k) for k in ("dongNm", "flrGbCdNm", "flrNo", "mainPurpsCdNm", "etcPurps", "area")} for r in flrs]
        if floor is None:
            notes.append("일반건축물인데 층을 몰라 면적을 정하지 않음"); return out()
        rows = [r for r in flrs if _floor_of(r) == floor and str(r.get("mainAtchGbCd", "0")) == "0"] or [r for r in flrs if _floor_of(r) == floor]
        if not rows: notes.append(f"층별개요에 {floor}층이 없음"); return out()
        cafe = [r for r in rows if CAFE.search((r.get("mainPurpsCdNm") or "") + " " + (r.get("etcPurps") or "")) and not NOT_SHOP.search((r.get("mainPurpsCdNm") or "") + " " + (r.get("etcPurps") or ""))]
        if cafe and len(cafe) < len(rows):  # 한 층에 용도가 여럿이면 카페에 맞는 용도(음식점·근린생활시설)만
            notes.append(f"{floor}층 용도 {len(rows)}개 중 음식점·근린생활시설 {len(cafe)}개 면적만 씀"); rows = cafe
        area = sum(float(r.get("area") or 0) for r in rows)
        b["area_registered_m2"] = round(area, 2) if area > 0 else None
        b["use"] = _s(rows[0].get("mainPurpsCdNm")) or b["use"]
        notes.append("일반건축물: 호별 대장이 없어 층별개요 면적을 씀 (매장이 그 일부면 실제보다 큼)")
    return out()

if __name__ == "__main__":
    import argparse
    if hasattr(sys.stdout, "reconfigure"): sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(); ap.add_argument("address"); ap.add_argument("--dong"); ap.add_argument("--ho"); ap.add_argument("--floor", type=int); ap.add_argument("--pick", type=int, default=0)
    ap.add_argument("--no-cache", action="store_true"); a = ap.parse_args()
    r = lookup(a.address, a.dong, a.ho, a.floor, client=Client(cache_dir=None if a.no_cache else CACHE), pick=a.pick)
    print(json.dumps(r, ensure_ascii=False, indent=1))
