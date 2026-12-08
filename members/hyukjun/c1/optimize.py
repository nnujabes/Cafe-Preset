"""스타일 추천 최적화 (12.08 혁준: 항상 같은 배치가 아니라 공간에 맞춰 최적화한 3스타일).

스타일마다 여러 안을 만들고 점수가 가장 높은 안을 그 스타일 후보로 씀.
- 안 바꾸는 것: 가구 놓는 순서(어느 가구부터), 칸막이 세움/안 세움, 간격(기본/+0.15 m), 좌석 목표(×0.9/×1.0)
- 점수 (높을수록 좋음, 숫자는 조정 가능 W):
  1. 좌석: 목표에 가까울수록 (모자란 만큼 감점)
  2. 주 통로: 입구 → 카운터 앞 1.2 m 는 배치 전에 비워 둠 (layout.reserve_main). 점수는 확인용
  3. 가장 좁은 통로가 1.0 m 이상이면 가점
  4. 창가 자리: 창가 구역 좌석 비율 (창이 큰 매장일수록 효과가 큼)
  5. 빈 구멍: 가구에서 2.5 m 넘게 떨어진 빈 바닥 비율 감점 (휑해 보임)
  6. 스타일 맞춤: 화이트 = 여유(좌석당 면적), 빈티지 = 바·벤치 자리 비율, 모던 = 소파·암체어 자리 비율
"""
import itertools

import numpy as np
from scipy import ndimage

import layout
import zones as Z
from spec import AISLE, CELL, SMALL_AREA, SMALL_PATTERN, STYLE_LAYOUT

MAIN_AISLE = 1.2
W = {"seats": 4.0, "main": 2.0, "aisle": 0.4, "window": 1.0, "hole": 2.0, "style": 1.5}
MAX_VARIANTS = 8


def variants(style, lead, area):
    """(이름, 패턴, 칸막이, 간격 더함, 좌석 배율) 목록."""
    L = STYLE_LAYOUT[style]
    small = area < SMALL_AREA
    base = SMALL_PATTERN[style] if small else L["pattern"]
    pats = [("기본 순서", base)]
    k = len(base)
    for r in (1, 2):  # 다른 가구부터 시작
        pats.append((f"{base[r % k]} 먼저", base[r:] + base[:r]))
    if "bar" not in base:
        pats.append(("창가 바 더함", ["bar"] + base))
    if "bench" not in base and small:
        pats.append(("벽 벤치 더함", ["bench"] + base))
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
    busy = ~g.inside | g.solid | p.furn
    dist = ndimage.distance_transform_edt(~busy) * CELL
    s["hole"] = -float((g.inside & (dist > 2.5)).sum()) / max(float(g.inside.sum()), 1)
    kinds = {}
    for f in cand["furniture"]:
        kinds[f["type"]] = kinds.get(f["type"], 0) + f.get("seats", 0)
    if style == "white_minimal":
        s["style"] = min(1.0, (area / max(n, 1)) / 4.0)                  # 좌석당 4㎡면 만점
    elif style == "vintage_industrial":
        s["style"] = (kinds.get("bar_stool", 0) + kinds.get("sofa", 0)) / max(n, 1)
    else:
        s["style"] = (kinds.get("sofa", 0) + kinds.get("armchair", 0)) / max(n, 1)
    total = sum(W[k] * v for k, v in s.items())
    return total, main_ok, win


def best(space, geoms, cid, style, lead, target, obstacles, parts, area):
    L = STYLE_LAYOUT[style]
    top = None
    vs = variants(style, lead, area)
    for name, pat, dv, gp, dens in vs:
        t = max(1, round(target * dens))
        cand, p = layout.candidate(space, space["zones"], geoms, cid, style, pat, t, 0, False, obstacles,
                                   L["gap"] + gp, parts, dividers=dv)
        sc, main_ok, win = score(cand, p, space, geoms, style, target, area)
        if top is None or sc > top[0]:
            top = (sc, cand, {"name": name, "score": sc, "main_ok": main_ok, "window": win})
    top[2]["tried"] = len(vs)
    return top[1], top[2]
