"""배치 최적화 전문가 점검 (12.09 혁준: 어떤 공간이 와도 문제가 없나).

공간 = 시험 공간 T1–T5 + 극단 공간 E1–E12 + 무작위 공간 R00– + 합성 상가 일부.
공간마다 추천 3안(화이트·빈티지·모던)을 만들고 아래를 검사. 걸린 안은 평면 그림을 남김.

| 검사 | 기준 | 근거 |
|---|---|---|
| 형식 | validate_space.py 통과 (겹침·벽 밖·좌석 수) | 팀 규칙 |
| 멈춤 | 예외 없이 끝남, 공간 하나 120 s 안 | 서비스 |
| 주 통로 | 입구 → 카운터 앞 1.2 m | 카페 주 통로 107–122 cm |
| 좌석 통로 | 모든 좌석까지 0.9 m (min_aisle) | 보조 통로 91 cm, 휠체어 915 mm |
| 입구 앞 | 문 앞 1.5 m × (문 폭 + 양옆 0.3 m)에 가구 없음 | 들어오자마자 막히지 않게, 피난 |
| 다른 문 앞 | 0.9 m × (문 폭 + 양옆 0.2 m) 비움 | 피난·배송 |
| 카운터 문 가림 | 카운터·뒤 바리스타 쪽·쇼케이스·백바 장비가 어느 문 앞(입구 1.5 m, 다른 문 0.9 m)도 덮지 않음 | 혁준 12.09, 피난·배송 |
| 주문 줄 | 카운터 앞 1.5 m × (카운터 폭 − 0.6 m)에 좌석 가구가 0.1 ㎡ 넘게 안 들어옴 | 주문·픽업 대기 |
| 카운터 안쪽 | 카운터 뒤 0.9 m에 좌석 없음. 작업 공간(카운터 뒷면에서 1.55 m, 같은 줄 쇼케이스까지 + 양끝 0.9 m)에 테이블·의자 없음 | 직원 작업 동선, 혁준 12.10 |
| 좌석 채움 | 목표의 60% 이상 | 매출 |
| 너무 빽빽 | 평당 좌석이 12평 이하 0.9, 그 위 1.5 아래 | 실제 카페 평면 10곳 (plans/20261209_실제카페_평면_좌석.md) |
| 빈 땅 | 가구·고정 물체에서 2 m 넘게 떨어진 바닥(입구·카운터 앞 빼고)이 6% 아래 | 휑해 보이지 않게 |
| 창가 | 유리·창이 있으면 창가 좌석 1석 이상 | 창가가 가장 인기 |
| 마주 보는 자리 | 좌석의 60% 이상이 탁자를 사이에 두고 사람과 마주 봄 (바·소파 세트는 나란히) | 혁준 12.09, 카페 손님은 2인이 가장 많음 |
| 휠체어·유모차 | 테이블 옆 1.0 m 안에 지름 1.5 m 빈 바닥이 한 곳 이상 (의자 하나 빼면 다가감) | 실무 기준 (12.09) |
| 테이블 없는 자리 | 1인 의자·암체어·소파에서 0.6 m 안에 탁자(2인·4인·바·낮은 탁자) | 실제 카페 도면: 모든 자리에 탁자 (12.09) |
| 객석 칸막이 | 칸막이 1.5 m 미만, 한 자리를 칸막이로 두 면 이상(0.3 m 안, 60° 넘게 다른 방향) 막지 않음 | 식품위생법 시행규칙 별표14 8.나.1)나) (12.10) |
| 스타일 차이 | 세 안의 좌석 가구 구성이 서로 다름 | 추천 3안이 확실히 달라 보여야 함 |
| 스타일 특징 | 33 ㎡ 이상이면 화이트 = 벽 벤치나 2인 6석 이상, 빈티지 = 바나 공용 테이블, 모던 = 라운지·소파 세트 | 사례 도면 (plans/20261209_배치_평가.md) |
| 의자 방향 | 3D로 바꾼 장면에서 모든 의자·암체어가 가장 가까운 상판 쪽 (45° 안) | 혁준 12.09 |
| 값 어긋남 | 배치기가 적은 통로 폭이 다시 잰 값보다 넓지 않음, 좌석 수 같음 | 검사의 검사 |

검사는 배치기 안의 값을 쓰지 않고 후보·공간 JSON만 보고 다시 잼.
검사의 검사: python audit.py --selftest T2,T5 → 정상 후보에 문제를 하나씩 넣어 그 검사가 잡는지

쓰기: python audit.py [--rand N] [--synth N] [--jobs K]  → D:/cafe-preset/c1_audit/ (보고.md, 걸린 안 그림)
"""
import os

# 각 점검 프로세스 안에서 BLAS 스레드가 다시 늘어 메모리를 소진하지 않게 함.
for _name in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[_name] = '1'

import argparse
import copy
import json
import math
import pathlib
import random
import sys
import time
import traceback
from collections import deque
from contextlib import nullcontext
from multiprocessing import Pool

from shapely.geometry import Point, Polygon, LineString, box
from shapely import affinity

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "docs/schemas/space/tools"))
import rules as R
import layout  # noqa: E402
import optimize as O  # noqa: E402
import run_c1  # noqa: E402
import synth_to_space  # noqa: E402
import equipment as EQ  # noqa: E402
import zones as Z  # noqa: E402
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # 3D 보기 Python 도 같은 폴더
import c1_view as C1V  # noqa: E402
import check_facing as CF  # noqa: E402
import test_spaces as TS  # noqa: E402
import validate_space as VS  # noqa: E402

OUT = pathlib.Path("D:/cafe-preset/c1_audit")
READ_ONLY = False
SYNTH = pathlib.Path("D:/cafe-preset/final/render/v2/spec")
TSET = pathlib.Path("D:/cafe-preset/c1_testset/v1")  # 고정 시험 세트 (공간 JSON)
SEAT_FURN = ("table_2", "table_4", "sofa", "armchair", "seat_single", "bar_table", "bar_stool", "chair", "bench", "table")
STYLE_NAME = {"a": "화이트", "b": "빈티지", "c": "모던"}
MUST_CHECKS = frozenset(('배치 불가', '멈춤', '형식', '값 어긋남', '주 통로', '좌석 통로', '주문 중 통로',
    '직원 출입', '의자 빼기', '입구 앞', '다른 문 앞', '주문 줄', '카운터 안쪽',
    '카운터 문 가림', '테이블 없는 자리', '좌석 없음', '휠체어·유모차', '의자 방향', '객석 칸막이', '홀 접근', '주방 장비 앞', '주방 필수 장비', '주방 장비 배치', '주방 공간'))


# ---------- 공간 ----------
def S(name, poly, openings, objects, columns=(), street=(0,)):
    return TS.spec(name, 0, poly, openings, objects, columns, street)


def edge_spaces():
    g, d, c, col, w = TS.glass, TS.door, TS.counter, TS.col, TS.window
    out = {}
    out["E01_아주작음_20"] = S("E01", [[0, 0], [4, 0], [4, 5], [0, 5]], [g("wall_0", 1.2, 2.0), d("wall_0", 3.1, 1.0)], [c(2.0, 5 - 1.0 - 0.35, 180, 1.8)])
    out["E02_아주좁음_2.8x12"] = S("E02", [[0, 0], [2.8, 0], [2.8, 12], [0, 12]], [d("wall_0", 1.4, 1.0)], [c(1.4, 12 - 1.0 - 0.35, 180, 1.8)])
    out["E03_아주큼_20x18"] = S("E03", [[0, 0], [20, 0], [20, 18], [0, 18]], [g("wall_0", 10, 18), d("wall_0", 10, 1.8), w("wall_1", 9, 6), w("wall_3", 9, 6, 1)],
                               [c(10, 18 - 1.0 - 0.35, 180, 3.5)], [TS.col(i, x, y) for i, (x, y) in enumerate([(5, 6), (10, 6), (15, 6), (5, 12), (10, 12), (15, 12)])])
    out["E04_아주깊음_6x25"] = S("E04", [[0, 0], [6, 0], [6, 25], [0, 25]], [g("wall_0", 3, 5), d("wall_0", 1.2, 1.2)], [c(3, 25 - 1.0 - 0.35, 180, 2.4)])
    out["E05_입구옆카운터"] = S("E05", [[0, 0], [10, 0], [10, 8], [0, 8]], [g("wall_0", 6, 7), d("wall_0", 1.0, 1.2)], [c(1.35, 3.0, 270, 2.4)])
    out["E06_창없음"] = S("E06", [[0, 0], [8, 0], [8, 9], [0, 9]], [d("wall_0", 4, 1.2)], [c(4, 9 - 1.0 - 0.35, 180, 2.4)])
    out["E07_기둥9개"] = S("E07", [[0, 0], [12, 0], [12, 12], [0, 12]], [g("wall_0", 6, 10), d("wall_0", 6, 1.6)], [c(6, 12 - 1.0 - 0.35, 180, 2.6)],
                          [col(k, 3 + 3 * (k % 3), 3 + 3 * (k // 3), 0.5) for k in range(9)])
    out["E08_ㄷ자"] = S("E08", [[0, 0], [14, 0], [14, 10], [10, 10], [10, 4], [4, 4], [4, 10], [0, 10]],
                       [g("wall_0", 7, 12), d("wall_0", 7, 1.6)], [c(2.0, 10 - 1.0 - 0.35, 180, 2.0)])
    out["E09_사선벽2개"] = S("E09", [[0, 0], [9, 0], [12, 6], [9, 12], [0, 12]],
                         [g("wall_0", 4.5, 8), d("wall_0", 2, 1.2), g("wall_1", 3.3, 5, 1), w("wall_2", 3.3, 3)], [c(1.35, 7, 270, 2.4)], street=(0, 1))
    out["E10_카운터오른쪽벽가운데"] = S("E10", [[0, 0], [9, 0], [9, 14], [0, 14]], [g("wall_0", 4.5, 8), d("wall_0", 4.5, 1.4)], [c(9 - 1.35, 7, 90, 3.0)])
    out["E11_ㄱ자_좁은팔입구"] = S("E11", [[0, 0], [4, 0], [4, 6], [12, 6], [12, 12], [0, 12]],
                              [g("wall_0", 2, 3.6), d("wall_0", 2, 1.2), w("wall_3", 4, 6)], [c(10, 12 - 1.0 - 0.35, 180, 2.4)])
    out["E12_문가장자리_작은방"] = S("E12", [[0, 0], [6, 0], [6, 7], [0, 7]], [g("wall_0", 2.5, 4.4), d("wall_0", 5.3, 1.0)], [c(1.35, 4.5, 270, 2.0)])
    return out


def rand_space(k):
    r = random.Random(1000 + k)
    W, D = round(r.uniform(4, 16), 1), round(r.uniform(5, 18), 1)
    shape = r.choice(["rect", "rect", "L", "trap", "notch"])
    poly = [[0, 0], [W, 0], [W, D], [0, D]]
    if shape == "L":
        cx, cy = round(W * r.uniform(0.4, 0.7), 1), round(D * r.uniform(0.4, 0.7), 1)
        poly = [[0, 0], [W, 0], [W, cy], [cx, cy], [cx, D], [0, D]] if r.random() < 0.5 else [[0, 0], [W, 0], [W, D], [cx, D], [cx, cy], [0, cy]]
    elif shape == "trap":
        poly = [[0, 0], [W, 0], [round(W + r.uniform(1, 4), 1), D], [0, D]]
    elif shape == "notch":  # 뒤 가운데 계단실
        a, b = round(W * 0.35, 1), round(W * 0.65, 1)
        poly = [[0, 0], [W, 0], [W, D], [b, D], [b, D - 2.5], [a, D - 2.5], [a, D], [0, D]]
    P = Polygon(poly)
    dw = r.choice([1.0, 1.2, 1.6])
    dx = round(r.uniform(dw / 2 + 0.3, W - dw / 2 - 0.3), 2)
    ops = [TS.door("wall_0", dx, dw)]
    if r.random() < 0.8:
        gw = round(W * r.uniform(0.4, 0.9), 1)
        ops.append(TS.glass("wall_0", W / 2, gw))
    # 카운터: 뒤 벽 / 왼쪽 벽 / 오른쪽 벽
    for _ in range(30):
        cw = round(r.uniform(1.8, min(3.2, W - 1.0)), 1) if W > 3 else 1.8
        where = r.choice(["back", "left", "right"])
        ymax = max(y for x, y in poly if x <= 0.01) if where == "left" else max(y for x, y in poly if x >= W - 0.01) if where == "right" else None
        if where == "back":
            xs = [x for x, y in poly if y >= D - 0.01]
            cx = round(r.uniform(min(xs) + cw / 2 + 0.2, max(xs) - cw / 2 - 0.2), 2) if max(xs) - min(xs) > cw + 0.5 else (min(xs) + max(xs)) / 2
            cand = TS.counter(cx, D - 1.35, 180, cw)
        elif where == "left":
            cand = TS.counter(1.35, round(r.uniform(2.5, ymax - cw / 2 - 0.3), 2) if ymax > 3.5 else ymax / 2, 270, cw)
        else:
            cand = TS.counter(W - 1.35, round(r.uniform(2.5, ymax - cw / 2 - 0.3), 2) if ymax > 3.5 else ymax / 2, 90, cw)
        fx, fy = -math.sin(math.radians(cand["rot_z"])), math.cos(math.radians(cand["rot_z"]))
        cx, cy = cand["center"][:2]
        if P.buffer(-0.1).contains(foot_poly(cand).buffer(0.6)) or P.contains(Polygon(foot_poly(cand)).buffer(0.05)):
            if P.contains(affinity.translate(foot_poly(cand), fx * 1.2, fy * 1.2)):
                break
    cols = []
    for i in range(r.choice([0, 0, 1, 2, 4])):
        for _ in range(20):
            x, y = round(r.uniform(1.5, W - 1.5), 2), round(r.uniform(2.5, D - 3), 2)
            if P.contains(box(x - 1, y - 1, x + 1, y + 1)) and not foot_poly(cand).buffer(1.2).intersects(box(x - .3, y - .3, x + .3, y + .3)):
                cols.append(TS.col(i, x, y))
                break
    return S(f"R{k:02d}", poly, ops, [cand], cols)


def foot_poly(f):
    return Polygon(VS.foot(f))


# ---------- 검사 ----------
def wall_frame(sp, wid):
    w = next(x for x in sp["walls"] if x["id"] == wid)
    (x1, y1), (x2, y2) = w["p1"], w["p2"]
    L = math.hypot(x2 - x1, y2 - y1)
    dx, dy = (x2 - x1) / L, (y2 - y1) / L
    inn = (-dy, dx)  # 다각형 반시계 → 왼쪽이 안
    if not Polygon(sp["room"]["polygon"]).exterior.is_ccw:
        inn = (dy, -dx)
    return (x1, y1), (dx, dy), inn


def front_rect(sp, op, depth, extra):
    (x1, y1), (dx, dy), (ix, iy) = wall_frame(sp, op["wall"])
    cx, cy = x1 + dx * op["offset"], y1 + dy * op["offset"]
    hw = op["w"] / 2 + extra / 2
    pts = [(cx - dx * hw, cy - dy * hw), (cx + dx * hw, cy + dy * hw)]
    return Polygon(pts + [(pts[1][0] + ix * depth, pts[1][1] + iy * depth), (pts[0][0] + ix * depth, pts[0][1] + iy * depth)])


def counter_rects(cnt):
    r = math.radians(cnt["rot_z"])
    fx, fy = -math.sin(r), math.cos(r)
    w, d = cnt["size"][0], cnt["size"][1]
    x, y = cnt["center"][:2]
    tx, ty = fy, -fx  # 카운터 길이 방향

    def rect(off0, off1, ww):
        a = [(x + fx * off0 + tx * s * ww / 2, y + fy * off0 + ty * s * ww / 2) for s in (-1, 1)]
        return Polygon(a + [(px + fx * (off1 - off0), py + fy * (off1 - off0)) for px, py in a[::-1]])
    # 배치기의 주문·픽업 예약과 같은 범위. 도형은 이곳에서 따로 다시 만든다.
    return rect(d / 2, d / 2 + R.QUEUE_DEPTH, w + 2 * R.PICKUP_SIDE), rect(-d / 2 - 0.05, -d / 2 - 0.9, w)


def work_rect(cnt, shows):
    """카운터 뒤 작업 공간: 카운터 뒷면에서 1.55 m(바리스타 0.9 + 백바 0.65), 길이는 같은 줄 쇼케이스까지 + 양끝 출입 0.9 m."""
    r = math.radians(cnt["rot_z"])
    fx, fy = -math.sin(r), math.cos(r)
    tx, ty = fy, -fx
    w, d = cnt["size"][0], cnt["size"][1]
    x, y = cnt["center"][:2]
    lo, hi = -w / 2, w / 2
    for sc in shows:
        vx, vy = sc["center"][0] - x, sc["center"][1] - y
        if abs(vx * fx + vy * fy) > d:
            continue
        m = vx * tx + vy * ty
        lo, hi = min(lo, m - sc["size"][0] / 2), max(hi, m + sc["size"][0] / 2)
    lo, hi = lo - R.STAFF_ENTRY, hi + R.STAFF_ENTRY
    o0, o1 = -d / 2 - 0.05, -d / 2 - R.WORK_DEPTH
    return Polygon([(x + tx * a + fx * b, y + ty * a + fy * b) for a, b in ((lo, o0), (hi, o0), (hi, o1), (lo, o1))])


def connected_walk(g, occupied, width):
    """점검용 통로: 벽·물체에서 반폭 떨어진 칸 중 입구와 이어진 것만."""
    import numpy as np
    from scipy import ndimage
    free = g.inside & ~occupied
    clearance = ndimage.distance_transform_edt(free) * layout.CELL - layout.CELL / 2
    walk = free & (clearance >= width / 2 - 1e-9)
    labels, _ = ndimage.label(walk)
    starts = np.unique(labels[walk & g.entrance])
    return np.isin(labels, starts[starts > 0])


def main_route(g, reachable, targets):
    """입구→주문 접근점 최단 경로 한 줄만 주 통로 폭으로 넓힘."""
    import numpy as np
    from scipy import ndimage
    route = np.zeros_like(reachable)
    parent = np.full(reachable.size, -1, dtype=np.int64)
    nx = reachable.shape[1]
    todo = deque(int(k) for k in np.flatnonzero(reachable & g.entrance))
    for k in todo:
        parent[k] = k
    end = None
    while todo:
        k = todo.popleft()
        j, i = divmod(k, nx)
        if targets[j, i]:
            end = k
            break
        for jj, ii in ((j - 1, i), (j + 1, i), (j, i - 1), (j, i + 1)):
            if 0 <= jj < reachable.shape[0] and 0 <= ii < nx:
                q = jj * nx + ii
                if reachable[jj, ii] and parent[q] < 0:
                    parent[q] = k
                    todo.append(q)
    if end is None:
        return route
    while True:
        route.flat[end] = True
        if parent[end] == end:
            break
        end = int(parent[end])
    return ndimage.distance_transform_edt(~route) * layout.CELL <= R.MAIN_AISLE / 2


def chair_clearance(cand, room, fixed):
    """3D 의자 바닥 모양을 뒤로 0.3 m 쓸어 벽·다른 물체 침범 검사.

    소파·붙박이 벤치는 움직여 빼는 의자가 아니므로 제외.
    """
    objects = C1V.to_objects(cand, room)
    bodies = [(o, foot_poly(o)) for o in objects if o["type"] not in ("rug", "pendant_light")]
    hits, pulls = [], []
    for obj, body in bodies:
        if obj["type"] != "chair":
            continue
        angle = math.radians(obj.get("rot_z") or 0)
        moved = affinity.translate(body, math.sin(angle) * R.CHAIR_PULL, -math.cos(angle) * R.CHAIR_PULL)
        swept = body.union(moved).convex_hull
        extra = swept.difference(body)
        pulls.append(extra)
        collision = not room.buffer(1e-6).covers(swept)
        collision |= any(extra.intersection(poly).area > R.OVERLAP_MIN for poly in fixed)
        collision |= any(other is not obj and extra.intersection(poly).area > R.OVERLAP_MIN
                         for other, poly in bodies)
        if collision:
            hits.append(obj.get("of") or obj["id"])
    return sorted(set(hits)), pulls


def measure(space, cand):
    """후보 JSON만 보고 다시 계산 (배치기 안의 값을 믿지 않음, 12.09 검증의 검증)."""
    import numpy as np
    from scipy import ndimage
    import partition as PT
    import zones as Z
    geoms = Z.zone_geoms(space)
    _, blocked, _ = PT.plan(space)
    p = layout.Planner(space, geoms, "w", list(blocked) + PT.inner_walls(space))
    movable = [f for f in cand["furniture"] if f["type"] not in ("counter", "showcase", "pendant_light", "rug")]
    p.furn = p.g.raster([foot_poly(f) for f in movable]) if movable else p.furn
    p.seats = [tuple(q["pos"]) for q in cand["seats"]]
    bench = {f["id"] for f in movable if f["type"] == "sofa" and f["size"][1] <= 0.6}  # 벽 벤치 칸 (상판 사이로 앉음)
    p.inner_pts = {tuple(q["pos"]) for q in cand["seats"] if q["furniture"] in bench}
    out = {"main_ok": None, "min_aisle": p.min_aisle()}
    if geoms.get("counter"):
        c = geoms["counter"][0].centroid
        out["main_ok"] = bool(p.reachable([(c.x, c.y)], p.furn, O.MAIN_AISLE / 2))
    g = p.g
    room = Polygon(space["room"]["polygon"])
    cnt = next((o for o in space["objects"] if o["type"] == "counter"), None)
    fixed = [Z.column_poly(c) for c in space["columns"]]
    fixed += [foot_poly(o) for o in space["objects"] if o["type"] in layout.FIXED]
    equipment, _ = EQ.place(space, cand)
    fixed += [LineString([w['p1'], w['p2']]).buffer(w['thickness']/2, cap_style=2)
              for w in (space.get('kitchen') or {}).get('screens', [])]
    fixed += [Z.obj_poly(e) for e in equipment
              if e["region"] not in ("on_counter", "under_counter") and e["kind"] != "wall_shelf"]
    out["chair_pull"], pulls = chair_clearance(cand, room, fixed)
    # 방 밖도 막힌 칸으로 셈. 벽을 넘는 회전 원은 통과하지 않음.
    occupied = g.solid | p.furn | g.raster(fixed + pulls)
    queue = g.raster([counter_rects(cnt)[0]]) if cnt else np.zeros_like(g.inside)
    customer = connected_walk(g, occupied | queue, R.AISLE)
    approach_dist = ndimage.distance_transform_edt(~customer) * layout.CELL if customer.any() else np.full(g.inside.shape, np.inf)
    hall = g.inside & ~g.hard & ~occupied & ~queue
    out['hall_access_ratio'] = float(np.count_nonzero(hall & (approach_dist <= layout.REACH)) / np.count_nonzero(hall)) if hall.any() else 1.0
    out["queue_ok"] = all(
        0 <= (ij := g.ij(*q["pos"]))[0] < g.ny and 0 <= ij[1] < g.nx
        and approach_dist[ij] <= layout.REACH
        for q in cand["seats"] if q["furniture"] not in bench)
    clearance = ndimage.distance_transform_edt(g.inside & ~occupied & ~queue) * layout.CELL - layout.CELL / 2
    dist = ndimage.distance_transform_edt(~occupied) * layout.CELL
    turn = (clearance >= R.TURN_D / 2) & customer & ~g.keep
    tabs = [f for f in movable if f["type"] in ("table_2", "table_4") or (f["type"] == "bar_table" and 0.6 <= f["size"][2] < 0.85)]
    out["turn"] = False
    reserved_turn = np.zeros_like(g.inside)
    if tabs:
        near = ndimage.distance_transform_edt(~p.g.raster([foot_poly(f) for f in tabs])) * layout.CELL
        usable = turn & (near <= R.TURN_NEAR + R.TURN_D / 2)
        out["turn"] = bool(usable.any())
        if out["turn"]:
            # 실제 쓸 원 한 곳만 비움. 가능한 원을 모두 빼면 빈 바닥이 사라짐.
            center = np.zeros_like(g.inside)
            center.flat[int(np.flatnonzero(usable)[0])] = True
            reserved_turn = ndimage.distance_transform_edt(~center) * layout.CELL <= R.TURN_D / 2
    main = connected_walk(g, occupied, R.MAIN_AISLE)
    target = g.raster(geoms.get("counter", []))
    reserved_main = main_route(g, main, target)
    doors = [front_rect(space, op, R.ENTRANCE_DEPTH if op.get("is_entrance") else R.DOOR_FRONT,
                        2 * (R.ENTRANCE_SIDE if op.get("is_entrance") else R.DOOR_SIDE))
             for op in space["openings"] if op["type"] == "door"]
    free = g.inside & ~g.keep & ~g.raster(doors) & ~reserved_main & ~reserved_turn
    out["hole"] = float((free & (dist > R.EMPTY_FAR)).sum()) / max(float(g.inside.sum()), 1)
    out["staff_ok"] = None
    if cnt:
        # 작업 구역 예약 마스크를 쓰지 않고 실제 물체·장비로 직원 통로를 따로 잼.
        staff_occupied = g.raster(fixed + [foot_poly(f) for f in movable if f["type"] != "pet_gate"] + pulls)
        staff_walk = connected_walk(g, staff_occupied, R.STAFF_ENTRY)
        r = math.radians(cnt["rot_z"])
        x, y = cnt["center"][:2]
        off = cnt["size"][1] / 2 + R.BARISTA_AISLE / 2
        j, i = g.ij(x + math.sin(r) * off, y - math.cos(r) * off)
        out["staff_ok"] = bool(0 <= j < g.ny and 0 <= i < g.nx and
                               staff_walk[max(0, j - 1):j + 2, max(0, i - 1):i + 2].any())
        if space.get('kitchen'):
            for item in equipment:
                if item['kind'] in ('water_station', 'waste_bin'):
                    continue
                angle = math.radians(item['rot_z'])
                distance = max(item['size'][1], cnt['size'][1])/2 + R.STAFF_ENTRY/2
                j, i = g.ij(item['center'][0]-math.sin(angle)*distance,
                            item['center'][1]+math.cos(angle)*distance)
                out['staff_ok'] &= bool(0 <= j < g.ny and 0 <= i < g.nx and
                                       staff_walk[max(0,j-1):j+2,max(0,i-1):i+2].any())
            for show in (o for o in space['objects'] if o['type']=='showcase'):
                distance=show['size'][1]/2+R.STAFF_ENTRY/2
                j,i=g.ij(show['center'][0]+math.sin(r)*distance,show['center'][1]-math.cos(r)*distance)
                out['staff_ok'] &= bool(0<=j<g.ny and 0<=i<g.nx and
                    staff_walk[max(0,j-1):j+2,max(0,i-1):i+2].any())
    return out


def kitchen_position_errors(space):
    """생성기의 주방 위치 판정을 재사용하지 않고 완성 JSON으로 다시 잰다."""
    k=space.get('kitchen')
    if not k:return []
    room=Polygon(space['room']['polygon']);zone=Polygon(k['polygon']);errors=[]
    counter=next((o for o in space['objects'] if o['id']==k['counter_id']),None)
    if counter is None:return ['주방 기준 카운터 없음']
    if not room.buffer(.005).covers(zone):errors.append('주방 경계가 매장 밖')
    if not zone.buffer(.005).covers(foot_poly(counter)):errors.append('주방 경계와 카운터가 맞지 않음')
    if zone.boundary.intersection(room.exterior.buffer(.08)).length<.5:
        errors.append('주방이 벽에 연결되지 않음')
    angle=math.radians(counter['rot_z']);nx,ny=-math.sin(angle),math.cos(angle)
    cx,cy=counter['center'][:2]
    values=[(x-cx)*nx+(y-cy)*ny for x,y in k['polygon']]
    sign=1 if (zone.centroid.x-cx)*nx+(zone.centroid.y-cy)*ny>0 else -1
    rear=max(values) if sign>0 else min(values)
    origin=Point(cx+nx*(rear-sign*.002),cy+ny*(rear-sign*.002))
    ray=LineString([(origin.x,origin.y),(origin.x+nx*sign*100,origin.y+ny*sign*100)])
    hits=ray.intersection(room.exterior)
    gap=min((origin.distance(g) for g in getattr(hits,'geoms',[hits]) if not g.is_empty),default=0)
    if gap>.20:errors.append(f'주방 뒤 사용하지 못하는 틈 {gap:.2f} m')
    for op in space['openings']:
        if op['type']=='glass_front' and zone.intersection(front_rect(space,op,1.0,0)).area>.02:
            errors.append('주방이 유리 전면 1 m 구역을 차지함')
    for obj in space['objects']:
        if obj['type']=='showcase' and (foot_poly(obj).distance(foot_poly(counter))>.08
                or abs(math.sin(math.radians(obj['rot_z']-counter['rot_z'])))>.01):
            errors.append(obj['id']+': 쇼케이스가 카운터 줄에서 떨어짐')
    return errors


def audit_cand(sp, space, cand, tg, glazing):
    """후보 하나 검사 → [(검사, 내용)]. 배치기 값 없이 후보·공간 JSON만 씀."""
    bad = []
    if not cand.get('seats'):
        bad.append(('좌석 없음','착석 자리를 확보하지 못함. 포장형 여부와 공간 조건 별도 검토'))
    room = Polygon(space["room"]["polygon"])
    area = space["room"]["area_m2"]
    VS.errs.clear()
    VS.check_candidate(cand, space, cand["candidate_id"])
    bad += [("형식", e) for e in VS.errs[:3]]
    movable = [f for f in cand["furniture"] if f["type"] not in ("counter", "showcase")]
    seatf = [f for f in movable if f.get("seats", 0) > 0 or f["type"] in SEAT_FURN]
    if space.get('kitchen'):
        bad.extend(('주방 공간',message) for message in kitchen_position_errors(space))
        kitchen = Polygon(space['kitchen']['polygon'])
        reserved = kitchen
        if space['kitchen'].get('entry_approach'):
            reserved = reserved.union(Polygon(space['kitchen']['entry_approach']))
        if not room.buffer(.005).covers(kitchen):
            bad.append(('주방 공간', '주방이 매장 밖으로 나감'))
        for furniture in movable:
            if foot_poly(furniture).intersection(reserved).area > .01:
                bad.append(('주방 공간', furniture['id'] + ': 직원 전용 주방·출입 앞에 손님 가구'))
    # Reconstruct the equipment frontage independently; do not trust its aisle polygon.
    import equipment as EQ
    equipment, _ = EQ.place(space, cand)
    if space.get('kitchen'):
        must = {'table_fridge', 'ice_maker', 'bar_sink', 'hand_sink', 'prep_table', 'water_station', 'waste_bin'}
        missing = must - {e['kind'] for e in equipment}
        bad.extend(('주방 필수 장비', kind + ' 누락') for kind in sorted(missing))
        import equipment_check
        bad.extend(('주방 장비 배치',text) for text in equipment_check.validate(space,equipment,cand))
    for e in equipment:
        if e['region'] != 'open_kitchen':
            continue
        angle = math.radians(e['rot_z'])
        off = (e['size'][1] + R.STAFF_ENTRY) / 2
        center = [e['center'][0] - math.sin(angle) * off,
                  e['center'][1] + math.cos(angle) * off, 0]
        front = foot_poly({'center': center, 'size': [e['size'][0], R.STAFF_ENTRY, 1], 'rot_z': e['rot_z']})
        hit = [f['id'] for f in movable if f['type'] not in ('rug', 'pendant_light')
               and foot_poly(f).intersection(front).area > R.OVERLAP_MIN]
        if hit:
            bad.append(('주방 장비 앞', e['kind'] + ': ' + ', '.join(hit[:3])))
    m = measure(space, cand)
    if m['hall_access_ratio'] < R.HALL_REACH_MIN:
        bad.append(('홀 접근', f"빈 홀 접근 {m['hall_access_ratio']:.0%}: 칸막이 유무와 무관하게 동선 재검토"))
    if not m["queue_ok"]:
        bad.append(("주문 중 통로", "줄 선 상태에서 입구→좌석 0.9 m 길 끊김"))
    if m["staff_ok"] is False:
        bad.append(("직원 출입", "입구→카운터 뒤 작업 통로 0.9 m 길 끊김"))
    if m["chair_pull"]:
        bad.append(("의자 빼기", ", ".join(m["chair_pull"][:3])))
    if m["main_ok"] is False:
        bad.append(("주 통로", "입구→카운터 1.2 m 안 됨"))
    if m["min_aisle"] is not None and m["min_aisle"] < R.AISLE - 1e-6:
        bad.append(("좌석 통로", f"가장 좁은 곳 {m['min_aisle']} m"))
    for op in sp["openings"]:
        if op["type"] != "door":
            continue
        ent = op.get("is_entrance")
        r = front_rect(sp, op, R.ENTRANCE_DEPTH if ent else R.DOOR_FRONT, 2 * (R.ENTRANCE_SIDE if ent else R.DOOR_SIDE)).intersection(room)
        hit = [f["id"] for f in movable if f["type"] not in ("pendant_light",) and foot_poly(f).intersection(r).area > 0.02]
        if hit:
            bad.append(("입구 앞" if ent else "다른 문 앞", ", ".join(hit[:3])))
    cnt = next((o for o in space["objects"] if o["type"] == "counter"), None)
    if cnt:  # 12.09 혁준 "계산대가 문을 가리면?": 카운터 + 뒤 바리스타 쪽이 문 앞을 덮으면 걸림
        _, back_ = counter_rects(cnt)
        body_ = foot_poly(cnt).union(back_)
        for op in sp["openings"]:
            if op["type"] == "door" and body_.intersection(front_rect(sp, op, R.DOOR_FRONT, 2 * R.DOOR_SIDE).intersection(room)).area > 0.02:
                bad.append(("카운터 문 가림", op.get("id", "door")))
        # 쇼케이스·바 장비(음료 냉장고 등)도 문 앞을 덮으면 안 됨 (12.09 혁준 "아직도 문을 가리는데")
        try:
            eqs, _ = EQ.place(space, cand)
        except Exception:  # noqa: BLE001
            eqs = []
        others = [Z.obj_poly(e) for e in eqs if e["region"] not in ("on_counter", "under_counter") and e["kind"] != "wall_shelf"]
        others += [foot_poly(o) for o in space["objects"] if o["type"] == "showcase"]
        for op in sp["openings"]:
            if op["type"] == "door":
                fr = front_rect(sp, op, R.ENTRANCE_DEPTH if op.get("is_entrance") else R.DOOR_FRONT, 2 * (R.ENTRANCE_SIDE if op.get("is_entrance") else R.DOOR_SIDE)).intersection(room)
                if any(q.intersection(fr).area > 0.02 for q in others):
                    bad.append(("카운터 문 가림", f"{op.get('id', 'door')} (장비·쇼케이스)"))
    if cnt is not None:
        q, back = counter_rects(cnt)
        hit = [f["id"] for f in seatf if foot_poly(f).intersection(q).area > 0.1]  # 모서리 스침은 괜찮음 (12.09 검사의 검사: 29건 중 대부분 0.03–0.06 ㎡)
        if hit:
            bad.append(("주문 줄", ", ".join(hit[:3])))
        hit = [x["id"] for x in cand["seats"] if back.buffer(0).contains(Point(x["pos"]))]
        work = work_rect(cnt, [o for o in list(space["objects"]) + cand["furniture"] if o["type"] == "showcase"]).intersection(room)
        hit += [f["id"] for f in seatf if foot_poly(f).intersection(work).area > 0.02]  # 12.10 혁준: 작업 공간에 테이블·의자 없음
        hit += [f["id"] for f in movable if f["type"] in ("table_2", "table_4", "bar_table") and f["id"] not in hit and foot_poly(f).intersection(work).area > 0.02]
        if hit:
            bad.append(("카운터 안쪽", f"좌석·테이블 {len(set(hit))}개 {sorted(set(hit))[:3]}"))
    n = len(cand["seats"])
    if tg and n < 0.6 * tg:
        bad.append(("좌석 채움", f"{n}/{tg} = {n / tg:.0%}"))
    py = area / 3.3058
    hi = 0.9 if py <= 12 else 1.5  # 실제 카페 10곳 (12.09): 10평 이하 0.4–0.7, 20–35평 0.9–1.4
    if n and n / py > hi:
        bad.append(("너무 빽빽", f"평당 {n / py:.2f}석 (실제 매장 {hi} 아래)"))
    if m["hole"] > 0.06:
        bad.append(("빈 땅", f"바닥의 {m['hole']:.0%}"))
    win = sum(1 for x in cand["seats"] if x["zone"] == "window")
    if glazing and win == 0 and n >= 6:
        bad.append(("창가", "창가 좌석 0"))
    fid = {f["id"]: f for f in movable}
    def facing(q):
        f = fid.get(q["furniture"])
        if f is None:
            return False
        return f["type"] in ("table_2", "table_4", "seat_single", "armchair") or (f["type"] == "sofa" and f["size"][1] <= 0.6)
    if n >= 6:
        fr = sum(1 for q in cand["seats"] if facing(q)) / n
        if fr < layout.FACE_MIN:
            bad.append(("마주 보는 자리", f"{fr:.0%} (기준 {layout.FACE_MIN:.0%})"))
    # 스타일 특징 (12.09 사례 기준)
    kinds = {}
    for f in movable:
        kinds[f["type"]] = kinds.get(f["type"], 0) + 1
    st = cand.get("style")
    if area >= 33 and n >= 6:
        lack = {"white_minimal": not (any(f["type"] == "sofa" and f["size"][1] <= 0.6 for f in movable) or kinds.get("table_2", 0) >= 3),
                "vintage_industrial": not (kinds.get("bar_stool", 0) or kinds.get("table_4", 0) >= 2),
                "modern": not (kinds.get("armchair", 0) or any(f["type"] == "sofa" and f["size"][1] > 0.6 for f in movable))}.get(st)
        if lack:
            bad.append(("스타일 특징", f"{st} 주 가구 없음"))
    # 의자 방향: 3D 보기와 같은 변환(c1_view.to_objects) 뒤 검사
    try:
        objs = C1V.to_objects(cand, room)
        nf, badf = CF.check_objects(objs)
        if badf:
            bad.append(("의자 방향", f"{len(badf)}/{nf} 어긋남 {badf[:2]}"))
    except Exception as e:  # noqa: BLE001
        bad.append(("의자 방향", f"검사 실패 {e!r}"[:80]))
    tops = [foot_poly(f) for f in movable if f["type"] in ("table_2", "table_4", "bar_table")]
    if m.get("turn") is False and n >= 6:
        bad.append(("휠체어·유모차", "테이블 옆에 지름 1.5 m 빈 곳 없음"))
    lone = [f["id"] for f in movable if f["type"] in ("seat_single", "armchair", "sofa")
            and not any(foot_poly(f).distance(t) <= 0.6 for t in tops)]
    if lone:
        bad.append(("테이블 없는 자리", ", ".join(lone[:3])))
    # 12.10 법령: 객석 칸막이 1.5 m 미만, 한 자리를 두 면 이상 막지 않음 (식품위생법 시행규칙 별표14 8.나.1)나))
    parts = [f for f in cand["furniture"] if f["type"] == "partition"]  # 객석 칸막이만 (주방 벽 partitions 는 따로)
    if parts and m['hall_access_ratio'] < R.HALL_REACH_MIN:
        bad.append(('객석 칸막이', f"빈 홀 접근 {m['hall_access_ratio']:.0%}: 칸막이 길이·출입 틈 검토"))
    tall = [f.get("id", "?") for f in parts if (f.get("size") or [0, 0, 0])[2] >= R.PARTITION_MAX_H - 1e-6]
    if tall:
        bad.append(("객석 칸막이", f"높이 {R.PARTITION_MAX_H} m 이상 {tall[:3]}"))
    pp = [foot_poly(f) for f in parts if "center" in f and "size" in f]
    boxed = []
    for f in seatf:
        fp = foot_poly(f)
        c = fp.centroid
        dirs = []
        for q in pp:
            if q.distance(fp) > 0.3:
                continue
            from shapely.ops import nearest_points
            pt = nearest_points(c, q)[1]
            a = math.degrees(math.atan2(pt.y - c.y, pt.x - c.x))
            if all(abs((a - d + 180) % 360 - 180) > 60 for d in dirs):
                dirs.append(a)
        if len(dirs) > R.PARTITION_SIDES_MAX:
            boxed.append(f["id"])
    if boxed:
        bad.append(("객석 칸막이", f"두 면 이상 막힌 자리 {boxed[:3]}"))
    return bad, m


def mix_of(cand):
    """좌석 구성 (12.09: 손님이 보는 묶음으로 — 벽 벤치, 라운지(암체어·소파 세트), 바, 2인, 4인·공용). 20% 넘는 묶음."""
    F = {f["id"]: f for f in cand["furniture"]}
    kinds = {}
    for q in cand["seats"]:
        f = F.get(q["furniture"])
        if f is None:
            continue
        t = f["type"]
        g = ("bench" if (t == "sofa" and f["size"][1] <= 0.6) or t == "seat_single" else
             "lounge" if t in ("armchair", "sofa") else "bar" if t == "bar_stool" else t)
        kinds[g] = kinds.get(g, 0) + 1
    n = max(len(cand["seats"]), 1)
    return tuple(sorted(k for k, v in kinds.items() if v >= 0.2 * n)), kinds


def check(name, sp):
    t0 = time.time()
    rec = {"name": name, "problems": [], "rows": []}
    try:
        space0 = synth_to_space.convert(copy.deepcopy(sp))
        keep = {}
        orig = O.score

        def sc(cand, p, *a):
            # 보고서에는 폭만 필요함. 모든 비교안의 큰 격자 지도를 붙잡아 두지 않음.
            keep[id(cand)] = getattr(p, "main_w", None)
            return orig(cand, p, *a)
        O.score = sc
        try:
            space, cands, notes = layout.make_candidates(space0, {"style": "recommend", "purpose": {}, "seats": None})
        finally:
            O.score = orig
    except layout.LayoutInfeasible as exc:
        rec['problems'].append(('배치 불가', '-', str(exc)))
        rec['sec'] = round(time.time() - t0)
        return rec
    except Exception:
        rec["problems"].append(("멈춤", "-", traceback.format_exc().strip().splitlines()[-1]))
        rec["sec"] = round(time.time() - t0)
        return rec
    rec["sec"] = round(time.time() - t0)
    # 수정 전후의 같은 후보를 재생성 없이 다시 측정·그림 확인할 수 있게 남김.
    if not READ_ONLY:
        snapshots = OUT / 'candidates'
        snapshots.mkdir(parents=True, exist_ok=True)
        (snapshots / f'{name}.json').write_text(json.dumps(
            {'spec': sp, 'space': space, 'candidates': cands, 'notes': notes},
            ensure_ascii=False, default=str), encoding='utf-8')
    if rec["sec"] > 120:
        rec["problems"].append(("시간", "-", f"{rec['sec']} s"))
    area = space["room"]["area_m2"]
    room = Polygon(space["room"]["polygon"])
    import zones as Z
    geoms = Z.zone_geoms(space)
    glazing = any(o["type"] in ("glass_front", "window") for o in sp["openings"])
    targets = [int(n.split("(좌석 ")[1].split("/")[1].split(",")[0]) for n in notes if n.startswith("후보")]
    mix = []
    for cand, tg in zip(cands, targets):
        cid = cand["candidate_id"]
        main_w = keep.get(id(cand))
        bad, m = audit_cand(sp, space, cand, tg, glazing)
        # 배치기가 스스로 말한 값과 다시 잰 값이 다르면 그것도 문제 (검사의 검사)
        if cand["metrics"]["min_aisle_m"] is not None and m["min_aisle"] is not None and cand["metrics"]["min_aisle_m"] - m["min_aisle"] > 0.051:  # 배치기가 더 넓다고 말할 때만 (좁게 잰 것은 안전)
            bad.append(("값 어긋남", f"min_aisle 배치기 {cand['metrics']['min_aisle_m']} · 다시 잼 {m['min_aisle']}"))
        if cand["metrics"]["seats"] != len(cand["seats"]):
            bad.append(("값 어긋남", f"metrics.seats {cand['metrics']['seats']} ≠ 좌석 {len(cand['seats'])}"))
        mx, kinds = mix_of(cand)
        mix.append(mx)
        n = len(cand["seats"])
        rec["rows"].append({"cid": cid, "seats": n, "target": tg, "aisle": m["min_aisle"], "kinds": kinds, "main_w": main_w})
        for k, v in bad:
            rec["problems"].append((k, f"{cid} {STYLE_NAME[cid]}", v))
        if bad and not READ_ONLY:
            OUT.mkdir(parents=True, exist_ok=True)
            try:
                run_c1.draw(OUT / f"{name}_{cid}.png", space, cand)
            except Exception:
                pass
    if len(set(mix)) < len(mix):
        rec["problems"].append(("스타일 차이", "-", f"주 좌석 구성 같음: {mix}"))
    return rec


def selftest(name="T2"):
    """검사의 검사: 정상 후보에 일부러 문제를 하나씩 넣고, 그 검사가 잡는지 (잡아야 할 것 = 기대 이름)."""
    allsp = TS.spaces() | edge_spaces()
    name = next(k for k in allsp if k.startswith(name))
    sp = allsp[name]
    space, cands, notes = layout.make_candidates(synth_to_space.convert(copy.deepcopy(sp)), {"style": "recommend", "purpose": {}, "seats": None})
    tg = int([n for n in notes if n.startswith("후보")][0].split("(좌석 ")[1].split("/")[1].split(",")[0])
    glazing = any(o["type"] in ("glass_front", "window") for o in sp["openings"])
    base = cands[0]
    b0 = {k for k, _ in audit_cand(sp, space, base, tg, glazing)[0]}
    import zones as Z
    geoms = Z.zone_geoms(space)
    cnt = next(o for o in space["objects"] if o["type"] == "counter")
    ent = next(o for o in sp["openings"] if o.get("is_entrance"))
    (x1, y1), (dx, dy), (ix, iy) = wall_frame(sp, ent["wall"])
    ex, ey = x1 + dx * ent["offset"] + ix * 0.8, y1 + dy * ent["offset"] + iy * 0.8
    r = math.radians(cnt["rot_z"]); fx, fy = -math.sin(r), math.cos(r)
    cx, cy = cnt["center"][:2]
    P = layout.Planner(space, geoms, "w")

    def add(c, t, x, y, rot=0, size=None):
        f = P.make(t, x, y, rot, size)
        f["id"] = f"{t}_{900 + len(c['furniture'])}"
        c["furniture"].append(f)
        for q in layout.seat_points(f):
            c["seats"].append({"id": f"s_{len(c['seats']) + 1:02d}", "pos": list(q), "zone": "inner", "area_type": "inner", "furniture": f["id"], "seat_type": t})
        return f

    def m_dup(c):
        f = next(f for f in c["furniture"] if f["type"] in ("table_2", "table_4"))
        c["furniture"].append(copy.deepcopy(f))
    def m_main(c):
        k = geoms["counter"][0].centroid
        for dxx in (-1.6, 0, 1.6):
            for dyy in (-1.6, 0, 1.6):
                add(c, "table_4", k.x + dxx, k.y + dyy)
    def m_ring(c):
        x, y = c["seats"][0]["pos"]
        for ddx, ddy, rot in ((0, 0.9, 0), (0, -0.9, 0), (0.9, 0, 90), (-0.9, 0, 90)):
            add(c, "sofa", x + ddx, y + ddy, rot, (2.2, 0.3, 0.8))
    def m_door(c):
        add(c, "table_2", ex, ey)
    def m_queue(c):
        add(c, "table_2", cx + fx * (cnt["size"][1] / 2 + 0.6), cy + fy * (cnt["size"][1] / 2 + 0.6))
    def m_behind(c):
        c["seats"].append({"id": "s_99", "pos": [cx - fx * (cnt["size"][1] / 2 + 0.45), cy - fy * (cnt["size"][1] / 2 + 0.45)], "zone": "counter", "area_type": "inner", "furniture": c["furniture"][-1]["id"], "seat_type": "table_2"})
    def m_few(c):
        keep_ids = {f["id"] for f in c["furniture"] if f.get("seats")}
        cut = set(list(keep_ids)[: int(len(keep_ids) * 0.6)])
        c["furniture"] = [f for f in c["furniture"] if f["id"] not in cut]
        c["seats"] = [q for q in c["seats"] if q["furniture"] not in cut]
    def m_dense(c):
        c["seats"] += [dict(c["seats"][0], id=f"s_x{i}") for i in range(int(space["room"]["area_m2"]))]
    def m_empty(c):
        first = next(f for f in c["furniture"] if f.get("seats"))
        c["furniture"] = [f for f in c["furniture"] if f["type"] in ("counter", "showcase") or f is first]
        c["seats"] = [q for q in c["seats"] if q["furniture"] == first["id"]]
    def m_win(c):
        for q in c["seats"]:
            q["zone"] = "inner"
    def m_lone(c):
        x, y = c["seats"][0]["pos"]
        tops = [foot_poly(f) for f in c["furniture"] if f["type"] in ("table_2", "table_4", "bar_table")]
        for dx in (0, 1.5, -1.5, 3, -3):
            for dy in (0, 1.5, -1.5, 3, -3):
                if all(Point(x + dx, y + dy).distance(t) > 1.2 for t in tops):
                    add(c, "armchair", x + dx, y + dy)
                    return
        add(c, "armchair", x, y + 50)
    def m_face(c):
        for q in c["seats"]:
            q["furniture"] = "none"
    def m_metric(c):
        c["metrics"]["min_aisle_m"] = 3.0
    tests = [("형식", m_dup), ("주 통로", m_main), ("좌석 통로", m_ring), ("입구 앞", m_door), ("주문 줄", m_queue),
             ("카운터 안쪽", m_behind), ("좌석 채움", m_few), ("너무 빽빽", m_dense), ("빈 땅", m_empty), ("창가", m_win),
             ("테이블 없는 자리", m_lone), ("마주 보는 자리", m_face)]
    rows = [f"검사의 검사 ({name} 후보 a, 정상일 때 걸린 것: {sorted(b0) or '없음'})", "", "| 넣은 문제 | 잡아야 할 검사 | 잡음 | 새로 걸린 것 |", "|---|---|---|---|"]
    ok_all = True
    for want, fn in tests:
        c = copy.deepcopy(base)
        fn(c)
        got = {k for k, _ in audit_cand(sp, space, c, tg, glazing)[0]}
        hit = want in got and want not in b0
        ok_all &= hit
        rows.append(f"| {fn.__name__[2:]} | {want} | {'O' if hit else 'X'} | {', '.join(sorted(got - b0)) or '-'} |")
    # 값 어긋남·스타일 차이 (check 안에서 쓰는 식 그대로)
    c = copy.deepcopy(base); m_metric(c)
    hit = abs(c["metrics"]["min_aisle_m"] - measure(space, c)["min_aisle"]) > 0.051
    rows.append(f"| metric | 값 어긋남 | {'O' if hit else 'X'} | - |"); ok_all &= hit
    mx = [mix_of(base)[0]] * 3
    hit = len(set(mx)) < len(mx)
    rows.append(f"| same3 | 스타일 차이 | {'O' if hit else 'X'} | - |"); ok_all &= hit
    rows.append("")
    rows.append(f"결과: {'모두 잡음' if ok_all else '못 잡은 검사 있음'}")
    print(chr(10).join(rows))
    return rows


def job(a):
    name, sp = a
    return check(name, sp)


def set_output(path, read_only=False):
    global OUT, READ_ONLY
    OUT = pathlib.Path(path)
    READ_ONLY = read_only


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rand", type=int, default=20)
    ap.add_argument("--synth", type=int, default=12)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--only", default="")
    ap.add_argument("--add", default="", help="합성 상가 id 더하기 (쉼표)")
    ap.add_argument("--selftest", default="")
    ap.add_argument("--out", default=str(OUT), help="이번 점검만 저장할 별도 폴더")
    ap.add_argument('--read-only', action='store_true', help='파일·그림을 쓰지 않고 CPU 검사 결과만 출력')
    a = ap.parse_args()
    set_output(a.out, a.read_only)
    if a.selftest:
        rows = []
        for nm in a.selftest.split(","):
            rows += selftest(nm) + [""]
        if not READ_ONLY:
            OUT.mkdir(parents=True, exist_ok=True)
            (OUT / "검사의검사.md").write_text(chr(10).join(rows), encoding="utf-8")
        return
    sps = {}
    sps.update(TS.spaces())
    sps.update(edge_spaces())
    for k in range(a.rand):
        sps[f"R{k:02d}"] = rand_space(k)
    files = sorted(SYNTH.glob("synth_*.json"))
    for f in random.Random(7).sample(files, min(a.synth, len(files))):
        sps[f.stem] = json.loads(f.read_text(encoding="utf-8"))
    for sid in filter(None, a.add.split(",")):
        sps[sid] = json.loads((SYNTH / f"{sid}.json").read_text(encoding="utf-8"))
    if a.only:
        sps = {k: v for k, v in sps.items() if k.startswith(tuple(a.only.split(",")))}
    # 12.09 고정 시험 세트: 같은 공간으로 매번 비교 (무작위는 씨앗 고정). 공간 JSON 을 남겨 둠
    if not READ_ONLY:
        TSET.mkdir(parents=True, exist_ok=True)
        for k, v in sps.items():
            f = TSET / f"{k}.json"
            if not f.exists():
                f.write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")
        (TSET / "목록.txt").write_text(chr(10).join(sorted(sps)), encoding="utf-8")
    t0 = time.time()
    # 긴 점검이 중단돼도 완료한 공간 결과는 잃지 않음. 전체 보고서는 전부 끝난 뒤 교체.
    if not READ_ONLY:
        OUT.mkdir(parents=True, exist_ok=True)
    progress = OUT / f"진행_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"
    recs = []
    with (nullcontext(None) if READ_ONLY else progress.open("w", encoding="utf-8")) as saved, Pool(a.jobs, initializer=set_output, initargs=(str(OUT), READ_ONLY)) as pool:
        for rec in pool.imap_unordered(job, list(sps.items()), chunksize=1):
            recs.append(rec)
            encoded = json.dumps(rec, ensure_ascii=False, default=str)
            if saved:
                saved.write(encoded + "\n")
                saved.flush()
            else:
                print(encoded, flush=True)
            print(f"[{len(recs)}/{len(sps)}] {rec['name']}: 문제 {len(rec['problems'])}개 ({rec.get('sec', 0)} s)", flush=True)
    order = {name: i for i, name in enumerate(sps)}
    recs.sort(key=lambda rec: order[rec['name']])
    report(recs, time.time() - t0)


def report(recs, sec):
    if not READ_ONLY:
        OUT.mkdir(parents=True, exist_ok=True)
    kinds = {}
    for r in recs:
        for k, who, v in r["problems"]:
            kinds.setdefault(k, []).append((r["name"], who, v))
    n_c = sum(len(r["rows"]) for r in recs)
    mandatory_ok = sum(not any(k in MUST_CHECKS for k, _, _ in r['problems']) for r in recs)
    lines = [f"# C1 배치 전문가 점검 ({time.strftime('%m.%d %H:%M')})", "",
             f"- 공간 {len(recs)}개 × 3안 = {n_c}안, {sec:.0f} s (공간 하나 평균 {sum(r.get('sec', 0) for r in recs) / max(len(recs), 1):.0f} s, 가장 긴 것 {max(r.get('sec', 0) for r in recs)} s)",
             f"- 문제 없는 공간 {sum(1 for r in recs if not r['problems'])}/{len(recs)}", "",
             f"- 세 후보 모두 필수 위반이 없는 공간 {mandatory_ok}/{len(recs)} (좌석 목표·창가·스타일·시간 제외)", "",
             "| 검사 | 걸린 수 | 예 |", "|---|---|---|"]
    order = ["배치 불가", "멈춤", "시간", "형식", "값 어긋남", "주 통로", "좌석 통로", "주문 중 통로", "직원 출입", "의자 빼기", "입구 앞", "다른 문 앞", "주문 줄", "카운터 안쪽", "카운터 문 가림", "좌석 채움", "너무 빽빽", "빈 땅", "창가", "마주 보는 자리", "테이블 없는 자리", "휠체어·유모차", "의자 방향", "객석 칸막이", "스타일 특징", "스타일 차이"]
    for k in order:
        v = kinds.get(k, [])
        ex = "; ".join(f"{a} {b}: {c}" for a, b, c in v[:3])
        lines.append(f"| {k} | {len(v)} | {ex} |")
    lines += ["", "## 공간별", "", "| 공간 | ㎡ | 시간 s | 화이트 | 빈티지 | 모던 | 문제 |", "|---|---|---|---|---|---|---|"]
    for r in recs:
        cells = [f"{x['seats']}/{x['target']}" for x in r["rows"]] or ["-"] * 3
        lines.append(f"| {r['name']} | | {r.get('sec', '')} | " + " | ".join(cells) + f" | {'; '.join(f'{k}({b})' for k, b, _ in r['problems'])} |")
    if not READ_ONLY:
        (OUT / "보고.md").write_text("\n".join(lines), encoding="utf-8")
        (OUT / "보고.json").write_text(json.dumps(recs, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("\n".join(lines if READ_ONLY else lines[:22]))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
