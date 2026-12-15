"""스타일 추천 최적화 (12.08 혁준: 항상 같은 배치가 아니라 공간에 맞춰 최적화한 3스타일).

스타일마다 여러 안을 만들고 점수가 가장 높은 안을 그 스타일 후보로 씀.
- 안 바꾸는 것: 가구 놓는 순서(어느 가구부터), 칸막이 세움/안 세움, 간격(기본/+0.15 m), 좌석 목표(×0.9/×1.0)
- 점수 (높을수록 좋음, 숫자는 조정 가능 W):
  1. 좌석: 목표에 가까울수록 (모자란 만큼 감점)
  2. 주 통로: 입구 → 카운터 앞 1.2 m 는 배치 전에 비워 둠 (layout.reserve_main). 길 모양(짧은·곧은·벽 쪽)도 안으로 비교
  3. 가장 좁은 통로가 1.0 m 이상이면 가점
  4. 창가 자리: 창가 구역 좌석 비율 (창이 큰 매장일수록 효과가 큼)
  5. 빈 구멍: 가구에서 2.5 m 넘게 떨어진 빈 바닥 비율 감점 (휑해 보임)
  8. 등 뒤: 벽·칸막이를 등진 좌석 비율 (Robson 2002)
  7. 구역 묶기: 좌석 가구의 가장 가까운 이웃이 같은 종류인 비율 (소파석·테이블석·바석이 섞여 흩어지지 않게)
  6. 스타일 맞춤: 화이트 = 여유(좌석당 면적), 빈티지 = 바·벤치 자리 비율, 모던 = 소파·암체어 자리 비율
"""
import itertools

import numpy as np
from scipy import ndimage

import layout
import composition
import zones as Z
from spec import AISLE, CELL, SMALL_AREA, SMALL_PATTERN, STYLE_LAYOUT, TINY_AREA, TINY_PATTERN

from rules import MAIN_AISLE
W = {"seats": 3.0, "main": 2.0, "aisle": 0.4, "window": 1.0, "hole": 2.0, "style": 1.5, "zone": 1.0, "back": 1.0,
     "composition": 1.5}
MAX_VARIANTS = 8
REFINE_TOP = 2   # 2단계에서 주 통로 모양을 바꿔 볼 상위 안 수
ROUTE_NAME = {"short": "", "ell": "곧은 통로", "hug": "벽 쪽 통로"}


def candidate_rank(row):
    aisle = row[1]['metrics'].get('min_aisle_m')
    safe = row[2]['main_ok'] is not False and (aisle is None or aisle >= AISLE - 1e-6)
    return safe, row[0]


def variants(style, lead, area):
    """(이름, 패턴, 칸막이, 간격 더함, 좌석 배율) 목록."""
    L = STYLE_LAYOUT[style]
    small = area < SMALL_AREA
    base = TINY_PATTERN[style] if area < TINY_AREA else SMALL_PATTERN[style] if small else L["pattern"]
    pats = [("기본 순서", base)]
    k = len(base)
    for r in (1, 2):  # 다른 가구부터 시작
        pats.append((f"{base[r % k]} 먼저", base[r:] + base[:r]))
    if style == "vintage_industrial" and "communal" not in base and not small:  # 창가 바·공용 테이블은 빈티지 주 가구
        pats.append(("공용 테이블 더함", ["communal"] + base))
    out = []
    divs = (False,) if small else (True, False)
    for (pn, pat), dv, (gn, gp), dens in itertools.product(pats, divs, (("", 0.0), (" 여유", 0.15)), (1.0, 0.9)):
        name = pn + ("" if small else (" 칸막이" if dv else " 칸막이 없음")) + gn + ("" if dens == 1.0 else " 좌석 −10%")
        out.append((name, lead + pat, dv, gp, dens))
    # 기본안을 먼저 두고, 나머지는 고르게 뽑아 MAX_VARIANTS 개로
    if len(out) > MAX_VARIANTS:
        step = len(out) / MAX_VARIANTS
        out = [out[int(i * step)] for i in range(MAX_VARIANTS)]
    return out


SEAT_TYPES = ("table_2", "table_4", "sofa", "armchair", "seat_single", "bar_table")


def zoning(furniture):
    """구역 묶임 정도 0–1: 좌석 가구마다 가장 가까운 좌석 가구가 같은 종류인 비율 (12.09, 전문 매장 사진 기준)."""
    fs = [f for f in furniture if f["type"] in SEAT_TYPES]
    if len(fs) < 3:
        return 1.0
    P = np.array([f["center"][:2] for f in fs])
    D = np.hypot(P[:, None, 0] - P[None, :, 0], P[:, None, 1] - P[None, :, 1])
    np.fill_diagonal(D, np.inf)
    nn = D.argmin(axis=1)
    return float(np.mean([fs[i]["type"] == fs[j]["type"] for i, j in enumerate(nn)]))


def backed(cand, p):
    """등 뒤가 든든한 좌석 비율 (Robson 2002: 손님은 벽·칸막이를 등지는 자리를 고름, 12.09).
    벤치·소파·암체어 좌석, 또는 벽·칸막이에서 0.8 m 안."""
    seats = cand["seats"]
    if not seats:
        return 0.0
    g = p.g
    dist = ndimage.distance_transform_edt(g.inside & ~g.struct) * CELL
    ok = 0
    for q in seats:
        if q["seat_type"] in ("sofa", "armchair"):
            ok += 1
            continue
        j, i = g.ij(*q["pos"])
        if 0 <= j < dist.shape[0] and 0 <= i < dist.shape[1] and dist[j, i] <= 0.8:
            ok += 1
    return ok / len(seats)


def score(cand, p, space, geoms, style, target, area):
    m = cand["metrics"]
    n = m["seats"]
    s = {}
    s["seats"] = -abs(n - target) / max(target, 1)
    tgt = None
    if geoms.get("counter"):
        c = geoms["counter"][0].centroid
        tgt = (c.x, c.y)
    main_ok = p.reachable([tgt], p.furn, MAIN_AISLE / 2) if tgt else None  # 카운터 없으면 확인 안 함
    s["main"] = 1.0 if main_ok in (True, None) else 0.0
    s["aisle"] = 1.0 if (m["min_aisle_m"] or 0) >= 1.0 else 0.0
    win = sum(1 for q in cand["seats"] if q["zone"] == "window")
    s["window"] = win / max(n, 1)
    g = p.g
    dist = ndimage.distance_transform_edt(~(g.solid | p.furn)) * CELL  # 12.09: audit.py 와 같은 정의 (가구에서 2 m, 입구·카운터 앞 빼고)
    s["hole"] = -float((g.inside & ~g.keep & (dist > 2.0)).sum()) / max(float(g.inside.sum()), 1)
    kinds = {}
    for f in cand["furniture"]:
        kinds[f["type"]] = kinds.get(f["type"], 0) + f.get("seats", 0)
    s["zone"] = zoning(cand["furniture"])
    s["back"] = backed(cand, p)
    s['composition'] = composition.evaluate(space, cand)['score']
    if style == "white_minimal":
        s["style"] = min(1.0, (area / max(n, 1)) / 4.0)                  # 좌석당 4㎡면 만점
    elif style == "vintage_industrial":
        s["style"] = (kinds.get("bar_stool", 0) + kinds.get("sofa", 0)) / max(n, 1)
    else:
        s["style"] = (kinds.get("sofa", 0) + kinds.get("armchair", 0)) / max(n, 1)
    total = sum(W[k] * v for k, v in s.items())
    return total, main_ok, win


def best(space, geoms, cid, style, lead, target, obstacles, parts, area, every=False):
    """1단계: 안 MAX_VARIANTS 개 (주 통로 = 가장 짧은 길). 2단계: 점수 상위 REFINE_TOP 개를 주 통로 모양만 바꿔 다시
    (ell 곧은 길, hug 벽 쪽 길). 12.09: 방 모양(ㄱ자·기둥·사선 벽)에 따라 좋은 길이 달라서."""
    L = STYLE_LAYOUT[style]
    vs = variants(style, lead, area)
    tried = []

    def run(name, pat, dv, gp, dens, route, cluster=None):
        t = max(1, round(target * dens))
        cand, p = layout.candidate(space, space["zones"], geoms, cid, style, pat, t, 0, False, obstacles,
                                   L["gap"] + gp, parts, dividers=dv, route=route, cluster=cluster)
        sc, main_ok, win = score(cand, p, space, geoms, style, target, area)
        rn = ROUTE_NAME[route] + (" 묶기 없음" if cluster == 0 else "")
        tried.append((sc, cand, {"name": name + (f" {rn.strip()}" if rn.strip() else ""), "score": sc, "main_ok": main_ok, "window": win}))

    # 12.09: 폭 5 m 안 되는 좁은 매장은 주 통로를 한쪽 벽에 (가운데 길이면 양쪽 다 벽 벤치가 못 들어감, T1)
    x0, y0, x1, y1 = Z.room_poly(space).bounds
    routes = ("short", "hug") if min(x1 - x0, y1 - y0) < 5.0 and geoms.get("counter") else ("short",)
    for v in vs:
        for r in routes:
            run(*v, r)
    def rank(row):
        # 주 통로·좌석 통로 위반을 좌석·연출 가점으로 상쇄하지 않음.
        return candidate_rank(row)

    first = sorted(range(len(vs)), key=lambda k: rank(tried[k * len(routes)]), reverse=True)[:REFINE_TOP]
    for k in first:
        if geoms.get("counter"):
            for route in ("ell", "hug"):
                run(*vs[k], route)
        run(*vs[k], "short", cluster=0)  # 구역 묶기가 좌석을 너무 깎는 방(기둥 많은 곳 등)이면 묶기 없는 안이 이김
    # 12.09: 좌석이 적은 방은 간격을 넓혀 고르게 펼친 안도 (빈 땅 점수가 고름)
    k = max(range(len(tried)), key=lambda q: rank(tried[q]))
    base = next(v for v in vs if tried[k][2]["name"].startswith(v[0]))
    for extra in (0.3, 0.6):
        n0, pat, dv, gp, dens = base
        run(n0 + f" 간격 +{extra}", pat, dv, gp + extra, dens, "short")
    if every:  # 전체 배치 바꾸기(relayout.py): 좋은 순서대로 모두
        return [(row[1], row[2]) for row in sorted(tried, key=rank, reverse=True)]
    top = max(tried, key=rank)
    top[2]["tried"] = len(tried)
    top[2]['composition'] = composition.evaluate(space, top[1])
    return top[1], top[2]
