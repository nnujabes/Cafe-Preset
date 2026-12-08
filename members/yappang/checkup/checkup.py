#!/usr/bin/env python3
"""점검 로직 v1 (C3): 공간 JSON + 배치 후보(+ 음향 요약) → 점검 결과 JSON (점검 결과 형식 v0.5)
사용: from checkup import run; result = run(space, candidates=[cand_a, cand_b], acoustic=None)
     python checkup.py space.json [candidate.json ...] > result.json

v1 규칙 (12.07 병수 결정)
1. 부설주차장은 항상 "확인 필요" (지역 조례 안내를 note로)
2. 간판은 항상 "확인 필요" (위치만 표시: 길 쪽 벽의 유리 전면 또는 길 쪽 벽)
3. 숫자 기준(면적·통로 폭·dB 등)은 법령 조문을 확인한 뒤 넣음. v1에서는 숫자로 판정하지 않음
4. risk는 v1에서 쓰지 않음 (일반건축물 면적 등 애매한 것은 모두 check)
5. listing_summary는 점검이 만듦 (건축물대장 값 우선, 없으면 복원 면적)
- 입력이 null·unknown이거나 user_input이 없으면 check (형식 v0.3 4.3)
- 문구는 금지 표현(가능합니다, 불가능합니다, 허가됩니다, 문제없습니다, 위법입니다, 영업이 어렵습니다)을 쓰지 않음"""
import json, os, re, sys

VERSION = "checkup_v0.5"
FORBIDDEN = ("가능합니다", "불가능합니다", "허가됩니다", "문제없습니다", "위법입니다", "영업이 어렵습니다")
CAFE_USE = re.compile(r"근린생활시설|휴게음식점|제과점")
NAME = {"toilet": "화장실 설치", "kitchen_partition": "조리장 구획", "water_supply": "급수 시설", "business_report": "영업 신고",
        "building_use": "건축물 용도", "parking": "부설주차장", "signage": "간판 표시", "accessibility": "장애인 편의시설",
        "multi_use_facility": "다중이용업소", "egress_route": "통로·출입구 동선", "neighbor_noise": "이웃 생활소음", "utilities": "설비(전기·급배수·배기)"}
STATUTE = {"toilet": "[식품위생법 시행규칙 별표14]", "kitchen_partition": "[식품위생법 시행규칙 별표14]", "water_supply": "[식품위생법 시행규칙 별표14]",
           "business_report": "[식품위생법 제37조제4항]", "building_use": "[건축법 시행령 별표1]", "parking": "[주차장법 시행령 별표1]",
           "signage": "[옥외광고물법 제3조]", "accessibility": "[장애인등편의법 시행령 별표2]"}
BUSINESS_REPORT = "카페는 영업 신고를 해야 하는 업종이에요. 신고는 사장님이 관할 구청에 직접 하시면 돼요."
PARKING_NOTE = "주차 기준은 지역 조례마다 달라질 수 있어요."
# 점검 설명에 넣는 조문 요지: 항목·답변별 고정 표 (12.08 병수 결정, 검색은 쓰지 않음)
CLAUSES = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "clauses.json"), encoding="utf-8"))

def _item(iid, status, reason, inputs, note=None, location=None, cand=None, display_only=False):
    return {"id": iid, "name": NAME[iid], "status": status, "status_ax": "확인됨" if status == "ok" else "확인 필요",
            "reason": reason, "note": note, "statute": None if display_only else STATUTE[iid], "inputs_used": inputs,
            "location": location, "clause": None, "candidate_id": cand.get("candidate_id") if cand else None,
            "candidate_revision": cand.get("revision") if cand else None, "display_only": display_only, "highlight": status == "risk"}

def _loc(ids): return {"ids": ids, "pos": None} if ids else None

def clause(item_id, space):
    """항목과 사장님 답에 맞는 조문 {"chunk_id","where","summary"}. 표에 없는 항목(영업 신고 등)은 None"""
    rule = CLAUSES["map"].get(item_id)
    if not rule: return None
    cid = rule["default"]
    if "field" in rule:
        group, key = rule["field"].split(".")
        answer = str((space.get(group) or {}).get(key) or "").replace(" ", "")
        for value, other in rule.get("by_answer", {}).items():
            if answer.startswith(value.replace(" ", "")): cid = other
    c = CLAUSES["clauses"][cid]
    return {"chunk_id": cid, "where": f"{c['law']} {c['where']}", "summary": c["summary"]}

def listing_summary(space):
    """매물 줄: "전용 82.8㎡, 1층, 전면 유리" (건축물대장 면적이 없으면 "면적 약 80㎡"처럼 복원 면적)"""
    b = space.get("building") or {}; parts = []
    a = b.get("area_registered_m2")
    if a: parts.append(f"전용 {a:g}㎡")
    elif (space.get("room") or {}).get("area_m2"): parts.append(f"면적 약 {round(space['room']['area_m2']):d}㎡")
    f = b.get("floor")
    if isinstance(f, int) and f != 0: parts.append(f"{f}층" if f > 0 else f"지하 {-f}층")
    glass = any(o.get("type") == "glass_front" for o in space.get("openings") or [])
    parts.append("전면 유리" if glass else "일반 벽면")
    return ", ".join(parts)

def store_items(space):
    u = space.get("user_input") or {}; b = space.get("building") or {}; out = []
    g = lambda k: u.get(k) if u.get(k) not in (None, "unknown") else None
    t = g("toilet")
    out.append(_item("toilet", "ok" if t in ("in_unit", "shared") else "check",
        {"in_unit": "매장 안에 화장실이 있다고 답하셨어요.", "shared": "건물 공용 화장실을 쓴다고 답하셨어요.",
         "none": "화장실이 없다고 답하셨어요. 쓸 수 있는 화장실을 관할 구청에 확인해 보세요."}.get(t, "화장실 위치를 아직 답하지 않으셨어요."), ["user_input.toilet"]))
    k = g("kitchen_partition")
    out.append(_item("kitchen_partition", "ok" if k == "yes" else "check",
        {"yes": "조리하는 공간이 따로 나뉘어 있다고 답하셨어요.", "planned": "조리하는 공간을 나눌 예정이라고 답하셨어요. 공사 전에 기준을 확인해 보세요.",
         "no": "조리하는 공간이 따로 나뉘어 있지 않다고 답하셨어요."}.get(k, "조리하는 공간이 나뉘어 있는지 아직 답하지 않으셨어요."), ["user_input.kitchen_partition"]))
    w = g("water_supply")
    out.append(_item("water_supply", "ok" if w == "public" else "check",
        {"public": "상수도를 쓴다고 답하셨어요.", "other": "상수도가 아닌 물을 쓴다고 답하셨어요. 수질 검사가 필요한지 확인해 보세요."}.get(w, "물을 어디서 받는지 아직 답하지 않으셨어요."), ["user_input.water_supply"]))
    out.append(_item("business_report", "check", BUSINESS_REPORT, []))
    use = b.get("use")
    if use and CAFE_USE.search(use): out.append(_item("building_use", "ok", f"건축물대장에 '{use}' 용도로 적혀 있어요.", ["building.use"]))
    elif use: out.append(_item("building_use", "check", f"건축물대장에 '{use}' 용도로 적혀 있어요. 카페로 쓰려면 용도를 바꿔야 하는지 확인해 보세요.", ["building.use"]))
    else: out.append(_item("building_use", "check", "건축물대장 용도를 아직 알지 못해요.", ["building.use"]))
    district = u.get("district")
    out.append(_item("parking", "check", "부설주차장은 면적·층과 지역 조례에 따라 달라져서 직접 확인이 필요해요.",
                     ["building.area_registered_m2", "building.floor", "user_input.district"],
                     note=PARKING_NOTE + (f" ({district})" if district else "")))
    ops = space.get("openings") or []; walls = {x["id"]: x for x in space.get("walls") or []}
    street = [o["id"] for o in ops if o.get("type") == "glass_front" and (walls.get(o.get("wall")) or {}).get("neighbor") == "street"] \
             or [x["id"] for x in walls.values() if x.get("neighbor") == "street"]
    out.append(_item("signage", "check", "간판 크기와 다는 위치는 지역 기준에 따라 달라서 직접 확인이 필요해요.", ["walls[].neighbor", "openings[]"], location=_loc(street[:1])))
    ent = [o["id"] for o in ops if o.get("type") == "door" and o.get("is_entrance")]
    s = g("entrance_step")
    out.append(_item("accessibility", "ok" if s == "none" else "check",
        {"none": "출입구에 문턱이나 계단이 없다고 답하셨어요.", "yes": "출입구에 문턱이나 계단이 있다고 답하셨어요."}.get(s, "출입구에 문턱이 있는지 아직 답하지 않으셨어요."),
        ["user_input.entrance_step", "openings[]"], location=_loc(ent)))
    # 화면 전용 (매장 기준)
    sp = [f["id"] for f in space.get("fixtures") or [] if f.get("type") == "sprinkler"]
    out.append(_item("multi_use_facility", "check", "면적과 층에 따라 소방 안전시설 기준이 달라져서 직접 확인이 필요해요.",
                     ["building.area_registered_m2", "building.floor", "fixtures[]"], location=_loc(sp), display_only=True))
    out.append(_item("utilities", "check", "전기 용량·급배수·배기는 공사 전에 업체와 확인해 보세요.", [], display_only=True))
    for i in out:
        if not i["display_only"]: i["clause"] = clause(i["id"], space)
    return out

def candidate_items(space, cand, acoustic=None):
    out = []; m = cand.get("metrics") or {}; aisle = m.get("min_aisle_m")
    r = (f"가장 좁은 통로가 {aisle:g}m예요. 손님이 다니기 편한지 직접 확인해 보세요." if aisle is not None else "통로 폭을 아직 알지 못해요.")
    out.append(_item("egress_route", "check", r, ["openings[]", "metrics.min_aisle_m"], cand=cand, display_only=True))
    above = (space.get("room") or {}).get("above"); nb = [x["id"] for x in space.get("walls") or [] if x.get("neighbor") == "unit"]
    if above == "residential": st, r = "check", "위층이 주거라 음악 소리가 올라가지 않는지 확인해 보세요."
    elif nb: st, r = "check", "옆 매장과 붙은 벽이 있어 음악 소리를 확인해 보세요."
    elif above in ("commercial", "none") and not nb: st, r = "ok", "주거나 옆 매장과 붙은 곳을 찾지 못했어요."
    else: st, r = "check", "위층이 어떤 곳인지 아직 알지 못해요."
    out.append(_item("neighbor_noise", st, r, ["room.above", "walls[].neighbor"] + (["wall_levels"] if acoustic else []), location=_loc(nb), cand=cand, display_only=True))
    return out

def run(space, candidates=(), acoustic=None):
    items = store_items(space)
    for c in candidates: items += candidate_items(space, c, (acoustic or {}).get(c.get("candidate_id")) if isinstance(acoustic, dict) else None)
    res = {"version": VERSION, "base_version": (space.get("meta") or {}).get("version"), "listing_summary": listing_summary(space), "items": items}
    txt = json.dumps(res, ensure_ascii=False)
    assert not any(f in txt for f in FORBIDDEN), "금지 표현"
    return res

if __name__ == "__main__":
    ld = lambda p: json.load(open(p, encoding="utf-8"))
    print(json.dumps(run(ld(sys.argv[1]), [ld(p) for p in sys.argv[2:]]), ensure_ascii=False, indent=1))
