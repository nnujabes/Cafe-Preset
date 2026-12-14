"""손님 자리 구역 나누기 (12.08 혁준: 스타일 추천 때 공간 분리를 안 하면 퀄리티가 약함).

C1이 테이블을 놓기 전에 칸막이(가구 종류 partition, ID 명세 1.1)를 먼저 세운다.
- 전용면적 80 ㎡ 미만(소형)이면 세우지 않음 → 창가 바·벽 벤치로 구역 (spec.SMALL_PATTERN)
- 앞뒤 나누기 (모든 스타일): 입구·창가 쪽(포장·잠깐) ↔ 안쪽(머무는 자리) 사이, 방 깊이의 약 40%.
  카운터 쪽으로 1.4 m 통로를 비움. 방 깊이 7 m 미만이면 안 함
- 가운데 등받이 (spine): 방 폭 6 m 이상이고 안쪽이 4 m 이상 길면, 방 가운데 세로로. 양쪽 소파·부스가 등을 댐
- 칸막이는 벽처럼 막힌 곳(통로 검사)이고, 소파·벤치는 칸막이에 등을 붙일 수 있음
- 세운 뒤 입구 → 카운터 앞이 막히면 그 칸막이는 뺌
스타일별 높이·쓰임은 spec.STYLE_DIVIDER, 3D 모양은 viewer/style3d.js buildDivider.
"""
import numpy as np
from scipy import ndimage
from shapely.geometry import box

import zones as Z
import rules as R
from spec import AISLE, CELL, REACH, DIVIDER_MIN_AREA, STYLE_DIVIDER

T = 0.1  # 칸막이 두께
MIN_LEN = 1.5  # 칸막이 최소 길이


def _piece(p, x0, x1, y, h, vertical=False):
    """칸막이 한 조각 (가로: x0–x1 at y / 세로: y0–y1 at x)."""
    L = x1 - x0
    if L < MIN_LEN:  # 짧은 조각은 어색해서 안 둠 (12.08 해찬 리뷰)
        return None
    if vertical:
        return p.make("partition", y, (x0 + x1) / 2, 90, size=(round(L, 3), T, h))
    return p.make("partition", (x0 + x1) / 2, y, 0, size=(round(L, 3), T, h))


def _floor_access(p):
    """주문 줄·주방 예약·가구를 뺀 빈 홀 중 입구에서 접근 가능한 비율."""
    g = p.g
    occupied = p.furn | p.queue
    free = g.inside & ~g.hard & ~occupied
    if not free.any():
        return 1.0
    labels, _ = ndimage.label(~p._blocked(occupied, AISLE / 2))
    roots = np.unique(labels[g.entrance])
    connected = np.isin(labels, roots[roots > 0])
    distance = ndimage.distance_transform_edt(~connected) * CELL if connected.any() else np.full(free.shape, np.inf)
    return float(np.count_nonzero(free & (distance <= REACH)) / np.count_nonzero(free))


def _try(p, f, check_pt):
    """칸막이를 막힌 곳에 넣어 보고, 입구 → 카운터 앞이 이어지면 둠."""
    poly = Z.obj_poly(f)
    if not p.g.room.buffer(1e-6).contains(poly):
        p.counter["partition"] -= 1
        return False
    m = p.g.raster([poly])
    if (m & (p.g.solid | p.furn)).any():
        p.counter["partition"] -= 1
        return False
    before = _floor_access(p)
    old = (p.g.solid.copy(), p.g.hard.copy(), p.g.wall_dist.copy(), p.g.struct.copy())
    p.g.solid |= m
    p.g.struct |= m
    p.g.hard = ~p.g.inside | p.g.solid | p.g.keep
    p.g.wall_dist = ndimage.distance_transform_edt(p.g.inside & ~p.g.struct) * CELL
    access = _floor_access(p)
    if (access < R.HALL_REACH_MIN or before - access > R.DIVIDER_ACCESS_LOSS
            or (check_pt is not None and not p.reachable([check_pt], p.furn, AISLE / 2))):
        p.g.solid, p.g.hard, p.g.wall_dist, p.g.struct = old
        p.counter["partition"] -= 1
        return False
    p.items.append(f)
    return True


def _free_run(p, fixed, lo, hi, vertical):
    """선 위(가로 y=fixed 또는 세로 x=fixed)에서 막히지 않은 가장 긴 구간 [a, b]."""
    ts = np.arange(lo, hi + 1e-9, CELL)
    ok = []
    for t in ts:
        x, y = (fixed, t) if vertical else (t, fixed)
        j, i = p.g.ij(x, y)
        good = 0 <= j < p.g.ny and 0 <= i < p.g.nx and p.g.inside[j, i] and not p.g.hard[j, i]
        ok.append(good)
    best, start = (0, None), None
    for k, g in enumerate(ok + [False]):
        if g and start is None:
            start = k
        if not g and start is not None:
            if k - start > best[0]:
                best = (k - start, (ts[start], ts[k - 1]))
            start = None
    return best[1]


def add(p, space, style, geoms):
    rule = STYLE_DIVIDER.get(style)
    area = (space.get("building") or {}).get("area_registered_m2") or space["room"]["area_m2"]
    if not rule or area < DIVIDER_MIN_AREA:  # 소형 매장은 칸막이 없이 가구로 구역 (SMALL_PATTERN)
        return []
    x0, y0, x1, y1 = p.g.room.bounds
    W, D = x1 - x0, y1 - y0
    cz = geoms.get("counter") or []
    target = None
    if cz:
        c = cz[0].centroid
        target = (c.x, c.y)
    out = []
    yc = None
    # 1) 앞뒤 나누기
    if D >= 7.0:
        yc = round(min(max(0.42 * D, 3.0), D - 4.0) / CELL) * CELL
        run = _free_run(p, yc, x0 + CELL, x1 - CELL, False)
        if run:
            a, b = run
            ox = min(max(target[0] if target else (a + b) / 2, a + 0.7), b - 0.7)  # 통로는 카운터 쪽
            gap = rule["opening"]
            for s0, s1 in ((a, ox - gap / 2), (ox + gap / 2, b)):
                f = _piece(p, s0, s1, yc, rule["h"])
                if f and _try(p, f, target):
                    out.append(f)
    # 2) 가운데 등받이
    if rule.get("spine") and W >= 6.0:
        ys = (yc or y0) + 1.6
        run = _free_run(p, (x0 + x1) / 2, ys, y1 - 2.0, True)
        if run and run[1] - run[0] >= 4.0:
            a, b = run[0] + 0.2, min(run[1], run[0] + 7.0)
            f = _piece(p, a, b, (x0 + x1) / 2, rule["h"], vertical=True)
            if f and _try(p, f, target):
                out.append(f)
    return out
