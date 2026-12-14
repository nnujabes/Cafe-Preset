"""C1 배치 후보 a·b·c 만들기.

5cm 격자 위에서 가구를 하나씩 놓는다.
- 벽·기둥·카운터·쇼케이스와 겹치지 않음, 입구 앞·카운터 앞·다른 문 앞은 비움
- 가구 사이 통로 AISLE(0.9m) 이상
- 하나 놓을 때마다 "입구에서 모든 자리까지 통로로 갈 수 있는지" 확인 (못 가면 그 자리는 버림)
- v1.9: 카운터 뒤가 넓으면 주방 벽(partition.py)을 먼저 정하고 그 뒤는 비움. 스타일마다 간격·밀도·순서가 다름 (spec.STYLE_LAYOUT)
"""
import copy
import math
import os
import sys
from collections import OrderedDict
from threading import RLock

import numpy as np
import shapely
from shapely.ops import nearest_points
from scipy import ndimage
from shapely.geometry import LineString, Polygon, box

import dividers as DV
import partition as PT
import strategy as ST
import rules as R
import counter_place as CP
import zones as Z
from rules import CHAIR_PULL, MAIN_AISLE, TURN_D, DOOR_SIDE, FACE_MIN as _FM  # noqa: F401 (12.10 rules.py)
from spec import (AISLE, ALIGN_BONUS, AREA_PER_SEAT, BAR_TOP_H, CELL, DEFAULT_MODEL, DOOR_FRONT, FIXED, LEGACY_STYLE, PENDANT_DROP,
                  RECOMMEND_STYLES, REACH, SEATS, SIZE, SPEAKER_AREA, SPEAKER_CEILING, SPEAKER_POWER_W,
                  SPEAKER_WALL, STYLE_LAYOUT, STYLE_LETTER, TOP, BENCH_D, BENCH_SET_D, BENCH_PITCH, SMALL_AREA, SMALL_PATTERN,
                  QUEUE_DEPTH, LOW_H, LOW_W, seat_target)

LAYER = ("rug", "pendant_light")  # 다른 가구와 겹쳐도 됨
ROW_TYPES = ("table_2", "table_4", "bar_table", "sofa", "armchair", "seat_single")  # 줄 맞춤 대상
_ROUTE_CACHE=OrderedDict()
_ROUTE_LOCK=RLock()
_ROUTE_CACHE_LIMIT=64


class LayoutInfeasible(ValueError):
    """현재 고정 조건·탐색 범위에서 필수 규칙을 지키는 배치를 찾지 못함."""


# ---------------------------------------------------------------- 격자
CLUSTER_W = 0.1     # 구역 묶기: 같은 종류에서 1 m 멀어질 때 더하는 벌점 (m 단위 점수)
CLUSTER_CAP = 6.0   # 이 거리 넘으면 같은 벌점
TURN_COST = 2.0     # 주 통로 ell: 한 번 꺾을 때 더하는 길이 (m)
HOLE_FAR = 1.8      # 빈 곳 채우기: 가구·벽에서 이만큼 넘게 떨어진 바닥
BENCH_P = 0.9  # 벽 벤치 한 사람 폭 = 상판 간격 (상판 0.6 + 사이 0.3)
BAR_SHARE = 0.35  # 바(나란히 앉는 자리)는 좌석의 이만큼까지 — 나머지는 마주 보는 자리 (12.09 혁준)
FACE_MIN = 0.6  # 마주 보는 자리 최소 비율 (audit)
ROW_GAP = 0.6  # 같은 줄 이웃 테이블 세트 사이 (지나가지 않는 쪽)
BENCH_SHARE = 0.4  # 벽 벤치 한 줄이 가져갈 좌석 몫 (사례: 벤치 줄 + 가운데 테이블이 함께)
PICKUP_SIDE = R.PICKUP_SIDE  # 카운터 양끝 옆 픽업·셀프바 여유 (m)
SPREAD_EXTRA = 60  # try_place 가 앞 자리 다음에 방 전체에서 더 볼 자리 수


def queue_poly(cnt, depth=QUEUE_DEPTH):
    """카운터 앞 주문·픽업 대기 (12.09 혁준 조사: 1.5–2 m). 카운터 정면 = rot_z 기준 (−sin, cos)."""
    r = math.radians(cnt.get("rot_z") or 0)
    fx, fy = -math.sin(r), math.cos(r)
    tx, ty = fy, -fx
    (x, y), (w, d) = cnt["center"][:2], cnt["size"][:2]
    w = w + 2 * PICKUP_SIDE  # 12.09 동선: 주문 → 옆으로 비켜 픽업·셀프바 (카운터 끝 옆까지 비움)
    a = [(x + fx * d / 2 + tx * s * w / 2, y + fy * d / 2 + ty * s * w / 2) for s in (-1, 1)]
    return shapely.Polygon(a + [(px + fx * depth, py + fy * depth) for px, py in a[::-1]])


class Grid:
    def __init__(self, space, geoms, extra=()):
        self.room = Z.room_poly(space)
        self.room_cover = self.room.buffer(1e-6)
        x0, y0, x1, y1 = self.room.bounds
        x0, y0, x1, y1 = x0 - 2 * CELL, y0 - 2 * CELL, x1 + 2 * CELL, y1 + 2 * CELL  # 바깥 테두리 = 벽
        self.x0, self.y0 = x0, y0
        self.nx, self.ny = math.ceil((x1 - x0) / CELL), math.ceil((y1 - y0) / CELL)
        xs = x0 + (np.arange(self.nx) + 0.5) * CELL
        ys = y0 + (np.arange(self.ny) + 0.5) * CELL
        self.X, self.Y = np.meshgrid(xs, ys)  # (ny, nx)
        self.inside = shapely.contains_xy(self.room, self.X, self.Y)
        solid = [Z.column_poly(c) for c in space["columns"]] + [Z.obj_poly(o) for o in space["objects"] if o["type"] in FIXED]
        self.solid = self.raster(solid + list(extra))  # 기둥·고정 물체·점유 지도의 모르는 물체
        keep = geoms["entrance"] + geoms["counter"] + [queue_poly(o) for o in space["objects"] if o["type"] == "counter"]
        if (space.get('kitchen') or {}).get('entry_approach'):
            # 비워 둘 바닥이다. 실제 벽으로 막으면 손님 통로까지 끊긴다.
            keep.append(Polygon(space['kitchen']['entry_approach']))
            # 12.14: 구역 선은 가벽 중심선 → 벽 바깥 절반에도 가구를 두지 않음 (통로 폭 계산에는 넣지 않음)
            keep += [LineString([w['p1'], w['p2']]).buffer(w['thickness'] / 2 + 0.01, cap_style='square') for w in space['kitchen']['screens']]
            for show in (o for o in space['objects'] if o['type'] == 'showcase'):  # 12.14: 쇼케이스 앞에 서서 고르는 자리
                room, (x, y), (w, d) = Z.room_poly(space), show['center'][:2], show['size'][:2]
                counter = next((o for o in space['objects'] if o['type'] == 'counter'), show)
                side, t = Z.front_sign(counter, room), math.radians(show.get('rot_z') or 0)
                if abs(((show.get('rot_z') or 0) - (counter.get('rot_z') or 0)) % 360 - 180) < 1:
                    side = -side
                off = side * (d + R.SHOWCASE_FRONT) / 2
                keep.append(Z.obj_poly({'center': [x - math.sin(t) * off, y + math.cos(t) * off],
                                        'size': [w, R.SHOWCASE_FRONT], 'rot_z': show.get('rot_z') or 0}))
        walls = {w["id"]: w for w in space["walls"]}
        for o in space["openings"]:  # 주 출입구가 아닌 문 앞
            if o.get("type") == "door" and not o.get("is_entrance"):
                keep.append(Z.wall_band(walls[o["wall"]], DOOR_FRONT, o["offset"] - o["w"] / 2 - DOOR_SIDE, o["offset"] + o["w"] / 2 + DOOR_SIDE))
        self.keep = self.raster(keep)
        self.entrance = self.raster(geoms["entrance"]) & self.inside
        self.hard = ~self.inside | self.solid | self.keep
        self.struct = np.zeros(self.X.shape, bool)  # 칸막이 (벽처럼 등을 댈 수 있음, dividers.py)
        self.wall_dist = ndimage.distance_transform_edt(self.inside) * CELL  # 방 경계·칸막이까지 (칸 중심 기준)

    def raster(self, geoms):
        """도형 → 칸 (12.09: 도형 둘레 상자 안만 봄, 전체 격자를 매번 보던 것이 배치 시간의 40%)."""
        m = np.zeros(self.X.shape, bool)
        for g in geoms:
            gb = g.buffer(CELL * 0.5)
            bx0, by0, bx1, by1 = gb.bounds
            i0, i1 = max(0, int((bx0 - self.x0) / CELL) - 1), min(self.nx, int((bx1 - self.x0) / CELL) + 2)
            j0, j1 = max(0, int((by0 - self.y0) / CELL) - 1), min(self.ny, int((by1 - self.y0) / CELL) + 2)
            if i0 >= i1 or j0 >= j1:
                continue
            m[j0:j1, i0:i1] |= shapely.contains_xy(gb, self.X[j0:j1, i0:i1], self.Y[j0:j1, i0:i1])
        return m

    def ij(self, x, y):
        return int((y - self.y0) / CELL), int((x - self.x0) / CELL)

    def xy(self, j, i):
        return float(self.x0 + (i + 0.5) * CELL), float(self.y0 + (j + 0.5) * CELL)


def grow(mask, hw, hd, cval):
    """mask 를 가로 ±hw, 세로 ±hd (m) 만큼 넓힘 → 이 안에 중심을 두면 겹침."""
    kx, ky = math.ceil(hw / CELL), math.ceil(hd / CELL)
    return ndimage.maximum_filter(mask.astype(np.uint8), size=(2 * ky + 1, 2 * kx + 1), mode="constant", cval=cval) > 0


def grow_geo(mask, hw, hd, barrier):
    """grow 와 같지만 벽·칸막이(barrier)를 넘지 않음 (12.09: 칸막이 너머 가구와의 간격 때문에 반대편이 비던 것).
    가로로 hw, 세로로 hd 만큼 차례로 넓힘."""
    kx, ky = math.ceil(hw / CELL), math.ceil(hd / CELL)
    free = ~barrier
    out = mask.copy()
    if kx:
        out = ndimage.binary_dilation(out, structure=np.array([[1, 1, 1]], bool), iterations=kx, mask=free | mask)
    if ky:
        out = ndimage.binary_dilation(out, structure=np.array([[1], [1], [1]], bool), iterations=ky, mask=free | mask)
    return out


# ---------------------------------------------------------------- 좌석
def seat_points(f):
    """가구 하나의 좌석 위치 (가구 사양표: 테이블 세트는 의자 포함 박스)."""
    t, (x, y, _), (w, d, _) = f["type"], f["center"], f["size"]
    if t == "table_2" and f.get("seats") == 1:  # 벤치 앞 상판: 맞은편 의자 하나 (벤치 쪽은 벤치 좌석)
        local = [(w / 2 - 0.25, 0)]
    elif t == "table_2":
        local = [(-(w / 2 - 0.25), 0), (w / 2 - 0.25, 0)]
    elif t == "table_4":
        local = [(sx * w / 4, sy * (d / 2 - 0.25)) for sy in (-1, 1) for sx in (-1, 1)]
    elif t == "sofa":  # 소파·벽 벤치 칸: seats 만큼 고르게 (없으면 0.6 m 마다)
        k = f.get("seats") or max(2, int(w / 0.6 + 1e-6))
        local = [((i + 0.5) * w / k - w / 2, 0) for i in range(k)]
    elif t in SEATS:
        local = [(0, 0)]
    else:
        return []
    a = math.radians(f.get("rot_z") or 0)
    c, s = math.cos(a), math.sin(a)
    return [(round(x + c * u - s * v, 3), round(y + s * u + c * v, 3)) for u, v in local]


def area_type(f, zone):
    """좌석 구역 유형 (ID 명세 1.7). 임시 규칙: 창가 → window_area, 4인 → group, 소파·암체어 → quiet,
    입구·카운터 앞 → takeout, 나머지 → work."""
    if zone == "window":
        return "window_area"
    if f["type"] == "table_4":
        return "group"
    if f["type"] in ("sofa", "armchair"):
        return "quiet"
    if zone in ("entrance", "counter"):
        return "takeout"
    return "work"


# ---------------------------------------------------------------- 배치
def spread(cands, tries, extra=SPREAD_EXTRA):
    """점수 좋은 자리 tries 개 + 나머지에서 고르게 extra 개 (12.09: 앞쪽 자리가 다 막히면 방 다른 곳도 봄)."""
    head, rest = cands[:tries], cands[tries:]
    if len(rest) > extra:
        step = len(rest) / extra
        rest = [rest[int(i * step)] for i in range(extra)]
    return head + rest


class Planner:
    def __init__(self, space, geoms, style_letter, obstacles=(), gap=AISLE):
        self.space, self.g, self.letter = space, Grid(space, geoms, obstacles), style_letter
        self.gap = max(gap, AISLE)  # 통로 최소 0.9는 모든 스타일 공통
        self.furn = np.zeros(self.g.X.shape, bool)
        # 사람이 선 주문 대기 구역은 좌석으로 가는 길로 사용할 수 없음.
        self.queue = self.g.raster([queue_poly(o) for o in space["objects"] if o["type"] == "counter"])
        self.items = []   # 놓은 가구 (JSON 형태)
        self.seats = []   # (x, y)
        self.counter = {}
        self.region = None  # 놓을 수 있는 곳을 더 좁힘 (빈 곳 채우기)
        self.cluster_w = CLUSTER_W
        self.cap = {}  # 종류별 최대 개수 (스타일: 라운지 암체어는 한 구역만)
        self.stagger = False  # 가운데 줄 엇갈림 (곡선 느낌)
        self.flow = (0.0, 0.0)  # 입구 → 카운터 방향 (reserve_main)
        self.inner_pts = set()  # 통로 확인에서 빼는 자리 (벽 벤치)
        self.bench_share = BENCH_SHARE  # 벽 벤치 좌석 몫 (스타일 bench_share)
        for o in space["objects"]:  # 지운 번호는 다시 안 씀 → 기존 최대 번호 다음부터
            t, n = o["id"].rsplit("_", 1)
            if n.isdigit():
                self.counter[t] = max(self.counter.get(t, 0), int(n) + 1)

    def new_id(self, t):
        n = self.counter.get(t, 0)
        self.counter[t] = n + 1
        return f"{t}_{n}"

    def reserve_turn(self):
        """손님 길 옆에 회전 원 한 곳을 먼저 비움. 실제 사용 가능 여부는 완성 후 다시 잼."""
        g = self.g
        free = g.inside & ~g.solid & ~self.queue & ~self.furn
        clear = ndimage.distance_transform_edt(free) * CELL - CELL / 2
        walk = free & (clear >= AISLE / 2 - 1e-9)
        labels, _ = ndimage.label(walk)
        start = np.unique(labels[walk & g.entrance])
        connected = np.isin(labels, start[start > 0])
        eligible = connected & ~g.keep & (clear >= TURN_D / 2 + CELL)
        if not eligible.any():
            return None
        path = getattr(self, 'main_path', g.entrance)
        near_path = ndimage.distance_transform_edt(~path) * CELL
        near_entry = ndimage.distance_transform_edt(~g.entrance) * CELL
        priority = near_path + .05 * near_entry
        priority[~eligible] = np.inf
        j, i = np.unravel_index(np.argmin(priority), priority.shape)
        x, y = g.xy(j, i)
        circle = (g.X - x) ** 2 + (g.Y - y) ** 2 <= (TURN_D / 2 + CELL) ** 2
        g.keep |= circle
        g.hard = ~g.inside | g.solid | g.keep
        return x, y

    def make(self, t, x, y, rot, size=None):
        w, d, h = size or SIZE[t]
        H = self.space["room"]["ceiling_h"]
        z = H - PENDANT_DROP - h / 2 if t == "pendant_light" else h / 2
        f = {"id": self.new_id(t), "type": t, "model": DEFAULT_MODEL[self.letter].get(t),
             "center": [round(x, 3), round(y, 3), round(z, 3)], "size": [round(w, 3), round(d, 3), h],
             "rot_z": rot, "seats": SEATS.get(t, 0), "color": None}
        if t in TOP:
            f["top_size"], f["top_h"] = list(TOP[t][0]), TOP[t][1]
        if t == "bar_table":
            f["top_size"], f["top_h"] = [round(w, 3), round(d, 3)], BAR_TOP_H
        return f

    # ---- 통로 확인
    def _blocked(self, furn, r):
        """통로 반경 r 로 못 서는 칸 = 막힌 칸을 r + 칸 반만큼 넓힌 것 (distance_transform_edt 식과 같음).
        12.09: 같은 furn·r 이면 저장해 두고 씀 (배치 시간 줄이기)."""
        key = (id(furn), round(r, 6))
        c = getattr(self, "_blk_cache", None)
        if c and c[0] == key and c[1] is furn:
            return c[2]
        free = self.g.inside & ~self.g.solid & ~furn
        blk = ~(ndimage.distance_transform_edt(free) * CELL - CELL / 2 >= r - 1e-9)
        self._blk_cache = (key, furn, blk)
        return blk

    @staticmethod
    def _disk(r):
        k = int(math.ceil((r + CELL / 2) / CELL)) + 1
        jj, ii = np.mgrid[-k:k + 1, -k:k + 1]
        return np.hypot(jj, ii) * CELL < r + CELL / 2 - 1e-9, k

    def reachable(self, seats, furn, r, add=None):
        """add: furn 에 더해 볼 작은 칸 (accept). 저장한 furn 의 막힌 칸에 add 부분만 넓혀 더함."""
        g = self.g
        if self.inner_pts:  # 벽 벤치 자리는 빼고 (상판 사이로 들어가 앉음)
            seats = [q for q in seats if (round(q[0], 3), round(q[1], 3)) not in self.inner_pts]
        blk = self._blocked(furn, r)
        if add is not None and add.any():
            k = int(math.ceil((r + CELL / 2) / CELL)) + 1
            js, is_ = np.nonzero(add)
            j0, j1 = max(0, js.min() - k), min(add.shape[0], js.max() + k + 1)
            i0, i1 = max(0, is_.min() - k), min(add.shape[1], is_.max() + k + 1)
            blk = blk.copy()
            blk[j0:j1, i0:i1] |= ndimage.distance_transform_edt(~add[j0:j1, i0:i1]) * CELL < r + CELL / 2 - 1e-9
        walk = ~blk
        lab, _ = ndimage.label(walk)
        start = np.unique(lab[walk & g.entrance])
        start = start[start > 0]
        if len(start) == 0:
            return False
        ok = np.isin(lab, start)
        k = math.ceil(REACH / CELL)
        disk = getattr(self, '_approach_disk', None)
        if disk is None:
            off = np.arange(-k, k + 1) * CELL
            disk = off[:, None] ** 2 + off[None, :] ** 2 <= REACH ** 2 + 1e-9
            self._approach_disk = disk
        for x, y in seats:
            j, i = g.ij(x, y)
            j0, j1 = max(0, j - k), min(g.ny, j + k + 1)
            i0, i1 = max(0, i - k), min(g.nx, i + k + 1)
            if j0 >= j1 or i0 >= i1:
                return False
            # 사각 창의 모서리는 REACH보다 최대 √2배 멀었음. 실제 거리로 판정.
            near = disk[j0 - j + k:j1 - j + k, i0 - i + k:i1 - i + k]
            if not (ok[j0:j1, i0:i1] & near).any():
                return False
        return True

    def footprint_aisle(self):
        """가구 실제 모양으로 잰 좌석 통로 (12.09: 묶음 상자로 재면 audit 다시 잼과 어긋남)."""
        keep = self.furn
        mv = [f for f in self.items if f["type"] not in ("counter", "showcase", "pendant_light", "rug")]
        self.furn = self.g.raster([Z.obj_poly(f) for f in mv]) if mv else keep
        try:
            return self.min_aisle()
        finally:
            self.furn = keep

    def min_aisle(self):
        """벽 벤치 자리(inner_pts)는 빼고 잼: 상판 사이로 들어가 앉음, 맞은편 의자가 통로에 닿으면 됨 (12.09)."""
        if not self.seats:
            return None
        lo, hi = 0.0, 1.5
        if not self.reachable(self.seats, self.furn, 0.05):
            return 0.0
        for _ in range(12):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if self.reachable(self.seats, self.furn, mid) else (lo, mid)
        return round(math.floor((2 * lo + CELL) / 0.05 + 1e-6) * 0.05, 2)  # 칸 크기만큼 보정

    def reserve_staff(self):
        """입구에서 주방 출입 앞까지 직원 길도 손님 가구보다 먼저 비운다."""
        points=(self.space.get('kitchen') or {}).get('entry_approach')
        if not points:return
        target=Polygon(points).centroid
        saved_solid=self.g.solid
        saved_path=getattr(self,'main_path',None)
        bodies=[Z.obj_poly(f) for f in self.items if f['type'] not in LAYER]
        self.g.solid=saved_solid | self.g.raster(bodies)
        try:
            self.reserve_main((target.x,target.y),width=R.STAFF_ENTRY)
        finally:
            self.g.solid=saved_solid
            if saved_path is not None:self.main_path=saved_path
            elif hasattr(self,'main_path'):del self.main_path
            self.g.hard=~self.g.inside | self.g.solid | self.g.keep

    # ---- 주 통로 (12.08 혁준: 가장 중요)
    def reserve_main(self, target, width=1.2, route="short"):
        """같은 실제 벽·장비·입구·목표의 길만 재사용한다. 배치/스타일 결과는 캐시하지 않는다."""
        g=self.g
        key=(CELL,g.x0,g.y0,g.inside.shape,np.packbits(g.inside).tobytes(),
             np.packbits(g.solid).tobytes(),np.packbits(g.entrance).tobytes(),
             tuple(target),width,route,AISLE,TURN_COST)
        with _ROUTE_LOCK:
            entry=_ROUTE_CACHE.get(key)
            if entry is not None:_ROUTE_CACHE.move_to_end(key)
        if entry is not None:
            result,band,flow=entry
            self.main_path=band.copy();g.keep|=band
            g.hard=~g.inside | g.solid | g.keep
            if flow is not None:self.flow=flow
            return result
        result=self._compute_reserve_main(target,width,route)
        if result is not None:
            band=self.main_path.copy();band.setflags(write=False)
            with _ROUTE_LOCK:
                _ROUTE_CACHE[key]=(result,band,getattr(self,'flow',None))
                _ROUTE_CACHE.move_to_end(key)
                while len(_ROUTE_CACHE)>_ROUTE_CACHE_LIMIT:_ROUTE_CACHE.popitem(last=False)
        return result

    def _compute_reserve_main(self, target, width=1.2, route="short"):
        """입구 → 카운터 앞(target)까지 폭 width 의 길을 가구보다 먼저 비워 둠 (keep 에 넣음).
        폭 width 로 못 지나가면 갈 수 있는 가장 넓은 폭으로. 반환: 비운 폭(m) 또는 None.
        route: short = 가장 짧은 길 (8방향), ell = 꺾는 횟수가 적은 곧은 길 (4방향, 한 번 꺾을 때 TURN_COST m),
        hug = 벽 가까이로 도는 길. 12.09: 길이 방 가운데를 비스듬히 가르면 양쪽에 가구가 못 들어가서 안으로 비교."""
        ej, ei = np.nonzero(self.g.entrance)
        if len(ej):  # 12.09 동선: 입구 → 카운터 방향 (가운데 줄 방향을 여기에 맞춤)
            ex, ey = self.g.xy(int(ej.mean()), int(ei.mean()))
            self.flow = (target[0] - ex, target[1] - ey)
        if route == "short":
            return self._main_bfs(target, width)
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import dijkstra
        g = self.g
        free = g.inside & ~g.solid
        clear = ndimage.distance_transform_edt(free) * CELL
        tj, ti = g.ij(*target)
        for w in (width, 1.0, AISLE):
            ok = clear >= w / 2 - 1e-9
            ok |= g.entrance & free
            if not ok[tj, ti]:
                ok[tj, ti] = free[tj, ti]
            js, is_ = np.nonzero(ok)
            n = len(js)
            idx = -np.ones(ok.shape, int)
            idx[js, is_] = np.arange(n)
            hug = 2.0 if route == "hug" else 0.0
            cost = 1.0 + hug * np.maximum(clear - w / 2, 0.0)
            dirs = ((0, 1), (1, 0), (0, -1), (-1, 0))
            rows, cols, vals = [], [], []
            for d, (dj, di) in enumerate(dirs):  # 같은 방향으로 한 칸 (노드 = 칸 × 방향)
                j1, i1 = js + dj, is_ + di
                m = (j1 >= 0) & (j1 < ok.shape[0]) & (i1 >= 0) & (i1 < ok.shape[1])
                m[m] = ok[j1[m], i1[m]]
                a, b = np.nonzero(m)[0], idx[j1[m], i1[m]]
                rows.append(a * 4 + d)
                cols.append(b * 4 + d)
                vals.append((cost[js[a], is_[a]] + cost[j1[m], i1[m]]) / 2)
            turn = TURN_COST / CELL
            for d1 in range(4):  # 제자리에서 직각으로 꺾기
                for d2 in ((d1 + 1) % 4, (d1 + 3) % 4):
                    rows.append(np.arange(n) * 4 + d1)
                    cols.append(np.arange(n) * 4 + d2)
                    vals.append(np.full(n, turn))
            G = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(4 * n, 4 * n)).tocsr()
            src = idx[g.entrance & ok]
            t = idx[tj, ti]
            if len(src) == 0 or t < 0:
                continue
            src4 = (src[:, None] * 4 + np.arange(4)[None, :]).ravel()
            dist, pred, _ = dijkstra(G, indices=src4, min_only=True, return_predecessors=True)
            ends = t * 4 + np.arange(4)
            e = ends[np.argmin(dist[ends])]
            if not np.isfinite(dist[e]):
                continue
            path = np.zeros(ok.shape, bool)
            while e >= 0:
                c = e // 4
                path[js[c], is_[c]] = True
                e = pred[e]
            k = math.ceil((w / 2) / CELL) + 1  # 12.09: 검사(reachable)는 반 칸 더 넓게 보므로 한 칸 여유
            yy, xx = np.ogrid[-k:k + 1, -k:k + 1]
            band = ndimage.binary_dilation(path, structure=(xx * xx + yy * yy) <= k * k) & g.inside
            g.keep |= band
            g.hard = ~g.inside | g.solid | g.keep
            self.main_path = band
            return w
        return None

    def _main_bfs(self, target, width):
        """가장 짧은 길 (8방향 BFS, 칸 비용 같음 → 축 따라 곧게)."""
        from collections import deque
        g = self.g
        free = g.inside & ~g.solid
        clear = ndimage.distance_transform_edt(free) * CELL
        tj, ti = g.ij(*target)
        for w in (width, 1.0, AISLE):
            ok = clear >= w / 2 - 1e-9
            ok |= g.entrance & free
            if not ok[tj, ti]:
                ok[tj, ti] = free[tj, ti]
            prev = -np.ones(ok.shape + (2,), int)
            seen = np.zeros(ok.shape, bool)
            q = deque()
            for j, i in zip(*np.nonzero(g.entrance & ok)):
                seen[j, i] = True
                q.append((j, i))
            found = False
            while q:
                j, i = q.popleft()
                if (j, i) == (tj, ti):
                    found = True
                    break
                for dj, di in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                    nj, ni = j + dj, i + di
                    if 0 <= nj < ok.shape[0] and 0 <= ni < ok.shape[1] and ok[nj, ni] and not seen[nj, ni]:
                        seen[nj, ni] = True
                        prev[nj, ni] = (j, i)
                        q.append((nj, ni))
            if not found:
                continue
            path = np.zeros(ok.shape, bool)
            j, i = tj, ti
            while j >= 0:
                path[j, i] = True
                j, i = prev[j, i]
            k = math.ceil((w / 2) / CELL) + 1  # 12.09: 검사(reachable)는 반 칸 더 넓게 보므로 한 칸 여유
            yy, xx = np.ogrid[-k:k + 1, -k:k + 1]
            band = ndimage.binary_dilation(path, structure=(xx * xx + yy * yy) <= k * k) & g.inside
            g.keep |= band
            g.hard = ~g.inside | g.solid | g.keep
            self.main_path = band
            return w
        return None

    # ---- 자리 찾기
    def candidates(self, fw, fd, gap, wall=False, region=None, kind=None):
        """놓을 수 있는 중심 칸 목록을 점수 순서로."""
        g = self.g
        ok = ~grow(g.hard, fw / 2, fd / 2, 1) & ~grow_geo(self.furn, fw / 2 + gap, fd / 2 + gap, g.struct)
        if region is not None:
            ok &= region
        if self.region is not None:  # 빈 곳 채우기 때만
            ok &= self.region
        if wall:  # 벽에 붙임: 짧은 변 쪽 거리 = 경계까지 거리
            ok &= g.wall_dist - min(fw, fd) / 2 < CELL * 2 + 1e-6
        js, is_ = np.nonzero(ok)
        if len(js) == 0:
            return []
        busy = ~g.inside | g.solid | self.furn
        near = (ndimage.distance_transform_edt(~busy) * CELL)[js, is_]
        score = near - 0.001 * g.Y[js, is_]  # 가까이 붙여 촘촘하게, 같으면 안쪽(뒤)부터
        rows = [f["center"] for f in self.items if f["type"] in ROW_TYPES]
        if rows:  # 줄 맞춤: 놓은 테이블과 x 또는 y가 같은 자리 (같은 줄·같은 열)
            X, Y = g.X[js, is_], g.Y[js, is_]
            al = np.zeros(len(js), bool)
            for cx, cy, _ in rows:
                al |= (np.abs(X - cx) < CELL * 0.6) | (np.abs(Y - cy) < CELL * 0.6)
            score = score - ALIGN_BONUS * al
        same = [f["center"] for f in self.items if kind and f["type"] == kind]
        if same:  # 12.09 구역 묶기: 같은 종류 가까이 (전문 매장 사진: 소파석·테이블석·바석이 구역으로 모임)
            X, Y = g.X[js, is_], g.Y[js, is_]
            dmin = np.min([np.hypot(X - cx, Y - cy) for cx, cy, _ in same], axis=0)
            score = score + self.cluster_w * np.minimum(dmin, CLUSTER_CAP)
        order = np.argsort(score)
        return [(int(js[o]), int(is_[o])) for o in order]

    def try_place(self, t, wall=False, gap=None, tries=40):
        gap = self.gap if gap is None else gap
        w, d, _ = SIZE[t]
        opts = []
        for rot, (fw, fd) in ((0, (w, d)), (90, (d, w))):
            if wall and fw < fd:  # 벽에 붙일 땐 긴 변이 벽을 따라
                continue
            for c in spread(self.candidates(fw, fd, gap, wall, kind=t), tries):
                opts.append((c, rot, fw, fd))
        if wall:
            more = []
            for rot, (fw, fd) in ((0, (w, d)), (90, (d, w))):
                if fw >= fd:
                    continue
                for c in spread(self.candidates(fw, fd, gap, wall, kind=t), tries):
                    more.append((c, rot, fw, fd))
            opts += more
        for (j, i), rot, fw, fd in opts:
            x, y = self.g.xy(j, i)
            f = self.make(t, x, y, rot)
            if self.accept(f, fw, fd):
                return f
            self.counter[t] -= 1  # 번호 되돌림
        return None

    def _pull_mask(self, f, extra=()):
        # 테이블 의자 인출 영역은 다른 가구와 무관하다. 충돌 판정은 매번 새로 한다.
        if extra or f['type'] not in ('table_2','table_4'):
            return self._compute_pull_mask(f,extra)
        key=(f['type'],tuple(f['center'][:2]),tuple(f['size'][:2]),f.get('rot_z',0),f.get('seats'),CHAIR_PULL)
        cache=getattr(self,'_pull_cache',None)
        if cache is None:self._pull_cache=cache=OrderedDict()
        if key in cache:
            cache.move_to_end(key);return cache[key]
        result=self._compute_pull_mask(f,extra)
        if result is not None:result.setflags(write=False)
        cache[key]=result
        while len(cache)>128:cache.popitem(last=False)
        return result

    def _compute_pull_mask(self, f, extra=()):
        """의자 뒤 여유. 축에 나란한 가구와 사선 가구에 같은 기준 적용."""
        pulls = []
        for obj in (f, *extra):
            if obj['type'] not in ('table_2', 'table_4', 'seat_single', 'bar_stool'):
                continue
            w, d, h = obj['size']
            cx, cy, z = obj['center']
            angle = math.radians(obj.get('rot_z') or 0)
            if obj['type'] in ('seat_single', 'bar_stool'):
                tops = [q for q in (*self.items, f, *extra) if q['type'] in ('table_2', 'table_4', 'bar_table')
                        and (q['type'] != 'bar_table' or
                             (q['size'][2] >= .8 if obj['type'] == 'bar_stool' else q['size'][2] < .85))]
                if tops:
                    top = min(tops, key=lambda q: Z.obj_poly(q).distance(shapely.Point(cx, cy)))
                    tx, ty = top['center'][:2]
                    if obj['type'] == 'bar_stool':
                        pt = nearest_points(Z.obj_poly(top), shapely.Point(cx, cy))[0]
                        tx, ty = pt.x, pt.y
                    angle = math.atan2(-(tx - cx), ty - cy)
                # 의자 본체+뒤로 빼는 부분을 하나의 방향 있는 사각형으로 보존.
                cx += math.sin(angle) * CHAIR_PULL / 2
                cy -= math.cos(angle) * CHAIR_PULL / 2
                d += CHAIR_PULL
            elif obj['type'] == 'table_2':
                one = obj.get('seats') == 1
                pull = CHAIR_PULL + (CELL if one else 0)
                w += pull * (1 if one else 2)
                if one:
                    cx += math.cos(angle) * pull / 2
                    cy += math.sin(angle) * pull / 2
            else:
                # 4인 의자는 상판 중심을 향해 비스듬히 놓임. 모서리의 뒤 여유도 계산.
                cw, cd, ch = SIZE['seat_single']
                for px, py in seat_points(obj):
                    dx, dy = px - cx, py - cy
                    length = math.hypot(dx, dy)
                    if not length:
                        continue
                    back_x, back_y = dx / length, dy / length
                    chair = {'center': [px + back_x * CHAIR_PULL / 2,
                                        py + back_y * CHAIR_PULL / 2, ch / 2],
                             'size': [cw, cd + CHAIR_PULL, ch],
                             'rot_z': math.degrees(math.atan2(back_x, -back_y))}
                    swept = Z.obj_poly(chair)
                    if not self.g.room_cover.covers(swept):
                        return None
                    pulls.append(swept.difference(Z.obj_poly(obj)))
                continue
            envelope = Z.obj_poly({**obj, 'size': [w, d, h], 'center': [cx, cy, z],
                                  'rot_z': math.degrees(angle)})
            if not self.g.room_cover.covers(envelope):
                return None
            pulls.append(envelope.difference(Z.obj_poly(obj)))
        return self.g.raster(pulls) if pulls else np.zeros_like(self.furn)

    def accept(self, f, fw, fd, extra=(), center=None, inner=()):
        """inner: 통로 확인을 빼는 가구 (벽 벤치: 상판 사이로 들어가 앉음, 맞은편 의자가 통로에 닿으면 됨)."""
        x, y = center or (f["center"][0], f["center"][1])  # 묶음(바 테이블 + 스툴)은 묶음 중심
        poly = box(x - fw / 2, y - fd / 2, x + fw / 2, y + fd / 2)
        if not self.g.room_cover.contains(poly):
            return False
        m = self.g.raster([poly])
        if (m & (self.g.hard | self.furn)).any():
            return False
        # 테이블 세트 치수는 앉은 의자까지. 뒤로 빼는 여유는 별도로 비움.
        pulled = self._pull_mask(f, extra)
        if pulled is None or (pulled & (self.g.hard | self.furn)).any():
            return False
        m |= pulled
        furn = self.furn | m
        ids = {id(e) for e in inner}
        for e in inner:
            self.inner_pts.update(seat_points(e))
        check = [p for e in [f, *extra] if id(e) not in ids for p in seat_points(e)]
        seats = self.seats + [p for e in [f, *extra] for p in seat_points(e)]
        cached = getattr(self, '_customer_furn_cache', None)
        if cached is None or cached[0] is not self.furn:
            cached = (self.furn, self.furn | self.queue)
            self._customer_furn_cache = cached
        if not self.reachable(self.seats + check, cached[1], AISLE / 2, add=m & ~self.furn):
            for e in inner:
                self.inner_pts.difference_update(seat_points(e))
            return False
        self.furn = furn
        self.items.append(f)
        self.seats = seats
        for e in extra:
            self.items.append(e)
        return True

    def try_bench(self, most=8):
        """벽 붙박이 벤치 + 앞 2인 상판 줄 (12.09 사례: Luma·Sipply·Mitte·Osom·OOP — 긴 벽을 따라 가장 흔함).
        상판 하나 = 벤치 1명 + 맞은편 의자 1명이 마주 봄. 검사 규칙(validate_space)에 맞게
        벤치 칸 = sofa(2석, 폭 2 × BENCH_P) 앞에 상판(의자 없는 bar_table 0.6, 높이 0.75) 2개 + 맞은편 seat_single 2개.
        most = 칸 수 상한. 유리·문 벽, 안쪽 이웃 벽은 피함. 긴 벽부터, 칸 수는 많은 것부터."""
        walls = sorted(self.space["walls"], key=lambda w: -Z.wall_axes(w)[2])
        glass = {o["wall"] for o in self.space["openings"] if o.get("type") in ("glass_front", "door")}
        cw, cd, _ = SIZE["seat_single"]
        top = 0.6
        seg = 2 * BENCH_P
        depth = BENCH_D + 0.05 + top + 0.05 + cd
        for wl in walls:
            if wl["id"] in glass or wl.get("neighbor") == "inner":
                continue
            u, n, Lw = Z.wall_axes(wl)
            if abs(u[0]) > 1e-6 and abs(u[1]) > 1e-6:
                continue
            horiz = abs(u[0]) > 0.5
            band = self.g.raster([Z.wall_band(wl, depth / 2 + 0.08)]) & ~self.g.raster([Z.wall_band(wl, depth / 2 - 0.08)])
            for k in range(min(5, most, int(Lw / seg)), 0, -1):
                length = k * seg
                fw, fd = (length, depth) if horiz else (depth, length)
                for j, i in self.candidates(fw, fd, self.gap, region=band)[:20]:
                    cx, cy = self.g.xy(j, i)
                    wx, wy = cx - n[0] * depth / 2, cy - n[1] * depth / 2  # 벽 위 점
                    rb = round(math.degrees(math.atan2(-n[0], n[1]))) % 360  # 정면 = 방 안쪽
                    rc = round(math.degrees(math.atan2(n[0], -n[1]))) % 360  # 의자 정면 = 벽 쪽 (벤치 사람과 마주 봄)
                    grp, sofas = [], []
                    for s_ in range(k):
                        off = (s_ + 0.5) * seg - length / 2
                        ox, oy = wx + u[0] * off, wy + u[1] * off
                        b = self.make("sofa", ox + n[0] * BENCH_D / 2, oy + n[1] * BENCH_D / 2, rb, size=(seg - 0.02, BENCH_D, 0.85))
                        grp.append(b)
                        sofas.append(b)
                        for h in (-0.5, 0.5):  # 벤치 두 자리 앞에 하나씩
                            px, py = ox + u[0] * h * BENCH_P, oy + u[1] * h * BENCH_P
                            dt = BENCH_D + 0.05 + top / 2
                            t = self.make("bar_table", px + n[0] * dt, py + n[1] * dt, rb, size=(top, top, 0.75))
                            t["top_size"], t["top_h"] = [top, top], 0.75
                            dc = depth - cd / 2
                            grp += [t, self.make("seat_single", px + n[0] * dc, py + n[1] * dc, rc)]
                    if self.accept(grp[0], fw, fd, extra=grp[1:], center=(cx, cy), inner=sofas):
                        self.n_bench = getattr(self, "n_bench", 0) + 1
                        return grp
                    self.counter["sofa"] -= k
                    self.counter["bar_table"] -= 2 * k
                    self.counter["seat_single"] -= 2 * k
        return None

    def try_communal(self):
        """공용 테이블: 4인 세트 둘을 긴 변으로 붙인 8인 (12.09, 실제 매장: 긴 공용 테이블이 4인 세트보다 흔함)."""
        w, d, _ = SIZE["table_4"]
        for rot, (fw, fd) in ((0, (2 * w, d)), (90, (d, 2 * w))):
            for j, i in spread(self.candidates(fw, fd, self.gap, kind="table_4"), 40):
                x, y = self.g.xy(j, i)
                ux, uy = (w / 2 + 0.002, 0) if rot == 0 else (0, w / 2 + 0.002)  # 반올림 겹침 막기 (12.09)
                a = self.make("table_4", x - ux, y - uy, rot)
                b = self.make("table_4", x + ux, y + uy, rot)
                if self.accept(a, fw, fd, extra=[b], center=(x, y)):
                    return [a, b]
                self.counter["table_4"] -= 2
        return None

    def far_first(self, cands, n=40):
        """입구·카운터에서 먼 자리부터 (12.09 동선: 라운지·소파는 조용한 안쪽, 드나드는 길에서 떨어짐)."""
        if not cands:
            return []
        g = self.g
        pts = np.argwhere(g.keep)
        if len(pts) == 0:
            return cands[:n]
        cj, ci = pts.mean(axis=0)
        js = np.array([c[0] for c in cands]); is_ = np.array([c[1] for c in cands])
        order = np.argsort(-np.hypot(js - cj, is_ - ci))
        return [cands[k] for k in order[:n]]

    def low_table(self, x, y, rot, w, d):
        """소파·암체어 앞 낮은 탁자 (12.09: 테이블 없는 자리를 두지 않음). 형식은 의자 없는 bar_table, 높이 LOW_H."""
        t = self.make("bar_table", x, y, rot, size=(w, d, LOW_H))
        t["top_h"] = LOW_H
        return t

    def try_lounge(self):
        """라운지: 암체어 둘이 낮은 탁자를 사이에 두고 마주 봄 (실제 도면: OOP Coffee 안쪽 라운지)."""
        aw, ad, _ = SIZE["armchair"]
        tw = LOW_W
        L = 2 * aw + tw + 0.1
        off = aw / 2 + tw / 2 + 0.05
        for rot in (0, 90):
            fw, fd = (L, ad) if rot == 0 else (ad, L)
            ux, uy = (1, 0) if rot == 0 else (0, 1)
            for j, i in self.far_first(self.candidates(fw, fd, self.gap, kind="armchair")):
                x, y = self.g.xy(j, i)
                a = self.make("armchair", x - ux * off, y - uy * off, (rot - 90) % 360)
                t = self.low_table(x, y, rot, tw, tw)
                c = self.make("armchair", x + ux * off, y + uy * off, (rot + 90) % 360)
                if self.accept(a, fw, fd, extra=[t, c], center=(x, y)):
                    return [a, t, c]
                self.counter["armchair"] -= 2
                self.counter["bar_table"] -= 1
        return None

    def try_sofa_set(self):
        """소파 세트: 벽에 등을 댄 소파 + 앞 낮은 탁자 (유리·문 벽 아님, 긴 벽부터)."""
        sw, sd, _ = SIZE["sofa"]
        td = 0.5
        depth = sd + 0.35 + td
        walls = sorted(self.space["walls"], key=lambda w: -Z.wall_axes(w)[2])
        glass = {o["wall"] for o in self.space["openings"] if o.get("type") in ("glass_front", "door")}
        for wl in walls:
            if wl["id"] in glass or wl.get("neighbor") == "inner":
                continue
            u, n, Lw = Z.wall_axes(wl)
            if abs(u[0]) > 1e-6 and abs(u[1]) > 1e-6:
                continue
            horiz = abs(u[0]) > 0.5
            # 묶음 중심이 이 벽에서 depth/2 (등이 벽에 닿음). 옆 벽에 붙은 칸이 '벽 가까움'으로 잡히지 않게
            band = self.g.raster([Z.wall_band(wl, depth / 2 + 0.08)]) & ~self.g.raster([Z.wall_band(wl, depth / 2 - 0.08)])
            fw, fd = (sw, depth) if horiz else (depth, sw)
            for j, i in self.far_first(self.candidates(fw, fd, self.gap, region=band, kind="sofa"), 30):
                cx, cy = self.g.xy(j, i)
                rs = round(math.degrees(math.atan2(-n[0], n[1]))) % 360  # 정면 = 방 안쪽
                sofa = self.make("sofa", cx - n[0] * (depth / 2 - sd / 2), cy - n[1] * (depth / 2 - sd / 2), rs)
                t = self.low_table(cx + n[0] * (depth / 2 - td / 2), cy + n[1] * (depth / 2 - td / 2), rs, 0.9, td)
                if self.accept(sofa, fw, fd, extra=[t], center=(cx, cy)):
                    return [sofa, t]
                self.counter["sofa"] -= 1
                self.counter["bar_table"] -= 1
        return None

    def try_bar(self):
        """유리 전면 벽에 바 테이블 + 바 스툴 (축과 나란한 벽만)."""
        walls = {w["id"]: w for w in self.space["walls"]}
        glass = sorted({o["wall"] for o in self.space["openings"] if o.get("type") == "glass_front"})
        for wid in glass:
            wl = walls[wid]
            u, n, L = Z.wall_axes(wl)
            if abs(u[0]) > 1e-6 and abs(u[1]) > 1e-6:
                got = self.try_bar_slanted(wl)  # 12.09: 비스듬한 유리벽(모퉁이 매장)도 창가 바
                if got:
                    return got
                continue
            horiz = abs(u[0]) > 0.5
            band = self.g.raster([Z.wall_band(wl, 1.2)])
            for length in (3.0, 2.4, 1.8, 1.2):
                depth = 0.5 + 0.45  # 바 테이블 0.5 + 스툴 줄 0.45
                fw, fd = (length, depth) if horiz else (depth, length)
                for j, i in self.candidates(fw, fd, AISLE, wall=True, region=band)[:30]:
                    cx, cy = self.g.xy(j, i)
                    # 바 테이블은 벽 쪽, 스툴은 안쪽
                    tx, ty = cx - n[0] * (depth / 2 - 0.25), cy - n[1] * (depth / 2 - 0.25)
                    rot = 0 if horiz else 90
                    bt = self.make("bar_table", tx, ty, rot, size=(length, 0.5, 1.05))
                    k = int(length / 0.6)
                    stools = []
                    for s in range(k):
                        off = (s + 0.5) * length / k - length / 2
                        if horiz:
                            sx, sy = tx + off, ty + n[1] * 0.48
                        else:
                            sx, sy = tx + n[0] * 0.48, ty + off
                        stools.append(self.make("bar_stool", sx, sy, 0))
                    if self.accept(bt, fw, fd, extra=stools, center=(cx, cy)):
                        return [bt] + stools
                    self.counter["bar_table"] -= 1
                    self.counter["bar_stool"] -= k
        return None


    def try_bar_slanted(self, wl):
        """비스듬한 벽을 따라 바 테이블 + 스툴 (벽과 나란히 돌림). 격자 후보 대신 벽을 따라 0.3 m 씩 밀며 봄."""
        g = self.g
        u, n, L = Z.wall_axes(wl)
        rot = round(math.degrees(math.atan2(u[1], u[0])), 1)
        x0, y0 = wl["p1"]
        depth = 0.5 + 0.45
        near = ndimage.distance_transform_edt(~self.furn) * CELL
        for length in (3.0, 2.4, 1.8, 1.2):
            k = int(length / 0.6)
            s = length / 2 + 0.2
            while s <= L - length / 2 - 0.2 + 1e-9:
                tx, ty = x0 + u[0] * s + n[0] * (0.25 + 0.03), y0 + u[1] * s + n[1] * (0.25 + 0.03)
                cx, cy = tx + n[0] * (depth / 2 - 0.25), ty + n[1] * (depth / 2 - 0.25)
                poly = Polygon([(cx + u[0] * a + n[0] * b, cy + u[1] * a + n[1] * b)
                                for a, b in ((-length / 2, -depth / 2), (length / 2, -depth / 2), (length / 2, depth / 2), (-length / 2, depth / 2))])
                s += 0.3
                if not g.room.buffer(1e-6).contains(poly):
                    continue
                m = g.raster([poly])
                if (m & g.hard).any() or (near[m] < AISLE).any():
                    continue
                bt = self.make("bar_table", tx, ty, rot, size=(length, 0.5, 1.05))
                stools = []
                for q in range(k):
                    off = (q + 0.5) * length / k - length / 2
                    stools.append(self.make("bar_stool", tx + u[0] * off + n[0] * 0.48, ty + u[1] * off + n[1] * 0.48, rot))
                if self.accept_mask(bt, m, extra=stools):
                    return [bt] + stools
                self.counter["bar_table"] -= 1
                self.counter["bar_stool"] -= k
        return None

    def accept_mask(self, f, m, extra=()):
        """돌린 가구: 차지하는 칸(m)으로 통로만 확인하고 놓음."""
        if (m & (self.g.hard | self.furn)).any():
            return False
        pulled = self._pull_mask(f, extra)
        if pulled is None or (pulled & (self.g.hard | self.furn)).any():
            return False
        m |= pulled
        furn = self.furn | m
        seats = self.seats + seat_points(f) + [p for e in extra for p in seat_points(e)]
        if not self.reachable(seats, furn | self.queue, AISLE / 2):
            return False
        self.furn = furn
        self.items.append(f)
        self.seats = seats
        self.items += list(extra)
        return True


PATTERNS = {  # 후보 a: 머무는 방식별 (12.09: 혼자 놓인 의자·암체어 없음, 모든 자리에 탁자)
    "long_work": ["bar", "bar", "table_2w", "table_2"],
    "meeting": ["communal", "table_4", "table_2w"],
    "date": ["table_2w", "sofa_set", "table_2"],
    "takeout": ["bar", "bar", "table_2w"],
    "dessert": ["table_2", "lounge", "table_2w"],
    None: ["bar", "table_2w", "communal", "table_2"],
}
PATTERN_B = ["bar", "bar", "communal", "table_2w", "table_2"]
PATTERN_C = ["sofa_set", "lounge", "table_2w", "table_2"]
KIND = {"bar": None, "table_2w": ("table_2", True), "table_2": ("table_2", False), "table_4": ("table_4", False),
        "sofa_w": ("sofa", True), "armchair": ("armchair", False), "seat_single_w": ("seat_single", True)}
KIND_SEATS = {"communal": 8, "bench": 4, "bar": 3, "table_2w": 2, "table_2": 2, "table_4": 4, "sofa_w": 2, "armchair": 1,
              "seat_single_w": 1, "lounge": 2, "sofa_set": 2}
ROWS = ("table_2", "table_4")  # 가운데는 곧은 줄로 (fill_rows)


def kind_count(p, kind):
    if kind == "bench":
        return getattr(p, "n_bench", 0)
    t = {"communal": "table_4", "lounge": "armchair", "sofa_set": "sofa"}.get(kind) or (KIND[kind][0] if KIND.get(kind) else kind)
    n = sum(1 for f in p.items if f["type"] == t)
    return n // 2 if kind in ("communal", "lounge") else n


def fill_rows(p, t, target):
    """좌석이 남으면 줄 간격을 넓혀 매장 전체에 고르게 펼침 (한쪽에 몰리고 안쪽이 비지 않게)."""
    if len(p.seats) >= target:
        return 0
    cap = getattr(p, 'policy', {}).get('table4_cap')
    if t in ('table_4', 'communal') and cap is not None:
        left = cap - sum(f['type'] == 'table_4' for f in p.items)
        if left < (2 if t == 'communal' else 1):
            return 0
        target = min(target, len(p.seats) + left * 4)
    snap = (p.furn.copy(), list(p.items), list(p.seats), dict(p.counter))
    best = None
    for sc in (1.0, 1.3, 1.75):  # 12.09: 5단계 → 3단계 (공간 하나 120 s 안)
        p.furn, p.items, p.seats, p.counter = snap[0].copy(), list(snap[1]), list(snap[2]), dict(snap[3])
        n = _fill_rows(p, t, target, sc)
        got = len(p.seats)
        if best is None or got >= min(target, best[0]):  # 목표를 채우는 가장 넓은 간격
            if best is None or got >= target or got > best[0]:
                best = (got, (p.furn.copy(), list(p.items), list(p.seats), dict(p.counter)), n)
        if got < target and best[0] >= target:
            break
    p.furn, p.items, p.seats, p.counter = best[1]
    return best[2]


def _fill_rows(p, t, target, sc=1.0):
    """12.09 실제 도면 (OOP Coffee·El Moro·Be.Re): 가운데 테이블은 벽과 나란한 곧은 줄, 같은 간격.
    p.stagger 면 줄마다 반 칸 엇갈림 (곡선·부드러운 느낌, 화이트). 4가지(방향 2 × 회전 2)를 해 보고 좌석이 많은 것."""
    if len(p.seats) >= target:
        return 0
    g = p.g
    comm = t == "communal"  # 공용 테이블 = 4인 세트 둘을 긴 변으로 붙임
    w4 = SIZE["table_4"][0]
    w, d = (2 * w4, SIZE["table_4"][1]) if comm else SIZE[t][:2]
    x0, y0, x1, y1 = g.room.bounds
    snap = (p.furn.copy(), list(p.items), list(p.seats), dict(p.counter))
    best = None
    for rot in (0, 90):
        fw, fd = (w, d) if rot == 0 else (d, w)
        chair_x = (t == "table_2") == (rot == 0)
        # 벽·문·예약 통로에 의자 뒤 여유가 들어가는 칸은 비싼 경로 계산 전에 제외.
        clear_w = fw + (2 * CHAIR_PULL if chair_x else 0)
        clear_d = fd + (0 if chair_x else 2 * CHAIR_PULL)
        ok = ~grow(g.hard, clear_w / 2, clear_d / 2, 1) & ~grow_geo(p.furn, fw / 2 + p.gap, fd / 2 + p.gap, g.struct) & g.inside
        if p.region is not None:
            ok &= p.region
        if not ok.any():
            continue
        for row_x in (True, False):  # 줄이 x 방향 (촘촘) / y 방향
            # 같은 줄 이웃 세트 사이: 의자 등–등 0.6 m, 상판 옆–옆 0.6 m (Robson 외 2011: 15–30 cm는 불편, 60 cm부터 괜찮음)
            tight_x = (fw + ROW_GAP) * sc
            tight_y = (fd + ROW_GAP) * sc
            px, py = (tight_x, fd + p.gap * sc) if row_x else (fw + p.gap * sc, tight_y)
            p.furn, p.items, p.seats, p.counter = snap[0].copy(), list(snap[1]), list(snap[2]), dict(snap[3])
            js, is_ = np.nonzero(ok)
            X, Y = g.X[js, is_], g.Y[js, is_]
            n = 0
            # 줄 좌표: 첫 줄은 놓을 수 있는 가장 앞 (row_x: y 최소)
            v0, v1 = (Y.min(), Y.max()) if row_x else (X.min(), X.max())
            k = 0
            v = v0
            while v <= v1 + 1e-6 and len(p.seats) < target:
                line = np.abs((Y if row_x else X) - v) < CELL * 0.51
                if line.any():
                    us = np.sort((X if row_x else Y)[line])
                    step = px if row_x else py
                    run = us[-1] - us[0]
                    u = us[0] + (run - math.floor(run / step + 1e-9) * step) / 2  # 줄을 가운데로
                    if p.stagger and k % 2:
                        u += step / 2 if u + step / 2 <= us[0] + run - math.floor(run / step) * step + step / 2 else -step / 2
                        u = max(u, us[0])
                    placed_row = 0
                    while u <= us[-1] + 1e-6 and len(p.seats) < target:
                        x, y = (u, v) if row_x else (v, u)
                        j, i = g.ij(x, y)
                        if 0 <= j < ok.shape[0] and 0 <= i < ok.shape[1] and ok[j, i]:
                            if comm:
                                ux, uy = (w4 / 2 + 0.002, 0) if rot == 0 else (0, w4 / 2 + 0.002)  # 반올림 겹침 막기 (12.09)
                                f = p.make("table_4", x - ux, y - uy, rot)
                                f2 = p.make("table_4", x + ux, y + uy, rot)
                                okk = p.accept(f, fw, fd, extra=[f2], center=(x, y))
                                if not okk:
                                    p.counter["table_4"] -= 2
                            else:
                                f = p.make(t, x, y, rot)
                                okk = p.accept(f, fw, fd)
                                if not okk:
                                    p.counter[t] -= 1
                            if okk:
                                n += 1
                                placed_row += 1
                                u += step
                                continue
                        # 실패한 줄을 10 cm마다 전부 재검사하면 불가 공간에서 탐색이 폭증.
                        # 줄 배치는 최대 30 cm씩 탐색하고, 남은 자리는 정밀 try_place가 보완.
                        u += max(CELL * 2, min(.3, step / 6))
                    k += 1
                    v += (py if row_x else px) if placed_row else max(CELL * 2, min(.3, (py if row_x else px) / 6))
                else:
                    v += max(CELL * 2, min(.3, (py if row_x else px) / 6))
            fx, fy = getattr(p, "flow", (0.0, 0.0))
            along = (abs(fx) >= abs(fy)) == row_x if (fx or fy) else ((x1 - x0) >= (y1 - y0)) == row_x
            score = (len(p.seats) + 2 * along, along)  # 12.09 동선: 줄 사이 통로가 입구→카운터 흐름과 나란하면 좌석 2개 값
            if best is None or score > best[0]:
                best = (score, (p.furn.copy(), list(p.items), list(p.seats), dict(p.counter)), n)
    if best is None:
        p.furn, p.items, p.seats, p.counter = snap
        return 0
    p.furn, p.items, p.seats, p.counter = best[1]
    return best[2]


def fill(p, pattern, target):
    """패턴 순서대로: 벽·창 가구(바, 소파 세트, 벽 2인)와 공용 테이블·라운지는 하나씩,
    가운데 테이블(table_2·table_4)은 처음 나올 때 곧은 줄로 한 번에 (fill_rows). 혼자 놓는 의자는 없음 (12.09)."""
    # 12.09 실제 도면 순서: 창가 바·소파 세트·공용 테이블·라운지 → 가운데 곧은 줄 → 남으면 벽 2인
    special = [k for k in pattern if k not in ROWS and k != "table_2w"]
    rows = [k for k in pattern if k in ROWS]
    pattern = list(dict.fromkeys(special)) + list(dict.fromkeys(rows)) + ["table_2w"]
    for kind in list(dict.fromkeys(special)):
        if kind == "communal":  # 공용 테이블도 줄 맞춤 (가운데, 여러 개면 한 줄로)
            fill_rows(p, "communal", min(target, len(p.seats) + 8 * p.cap.get("communal", 1)))
            continue
        while len(p.seats) < target:
            if KIND_SEATS[kind] > target - len(p.seats) + 1:
                break
            used = sum(1 for f in p.items if f["type"] == "seat_single") * 2  # 벤치 자리 = 맞은편 의자 × 2
            room = min(math.ceil((target - len(p.seats)) / 4), int((p.bench_share * target - used) / 4))  # 벤치는 전체 좌석의 40%까지
            if kind == "bench" and room < 1:
                break
            if kind == "bar" and sum(1 for f in p.items if f["type"] == "bar_stool") + 3 > BAR_SHARE * target:
                break  # 12.09 혁준: 마주 보는 자리가 있어야 함 → 바는 좌석의 BAR_SHARE까지
            got = {"bar": p.try_bar, "bench": lambda: p.try_bench(room), "communal": p.try_communal, "lounge": p.try_lounge,
                   "sofa_set": p.try_sofa_set}[kind]() if kind in ("bar", "bench", "communal", "lounge", "sofa_set")                 else p.try_place(*KIND[kind])
            if not got or (kind in p.cap and kind_count(p, kind) >= p.cap[kind]):
                break
    for kind in dict.fromkeys(rows):
        if kind == 'table_2':
            policy = getattr(p, 'policy', {})
            share = policy.get('table4_share', 0)
            desired = round(target * share / 4) if share else (1 if policy.get('table4_cap') == 2 and target >= 12 else 0)
            existing = sum(f['type'] == 'table_4' for f in p.items)
            if desired > existing and not policy.get('wall_only'):
                fill_rows(p, 'table_4', min(target, len(p.seats) + (desired - existing) * 4))
        fill_rows(p, KIND[kind][0], target)
    alive = ["table_2w", "table_2"]
    pattern = ["table_2w", "table_2"]
    if getattr(p, 'policy', {}).get('wall_only'):
        alive = pattern = ['table_2w']
    k, idle = 0, 0
    while alive and len(p.seats) < target and idle <= len(pattern) + len(alive):
        kind = pattern[k % len(pattern)] if k < 4 * len(pattern) else alive[k % len(alive)]
        k += 1
        if kind not in alive:
            idle += 1
            continue
        left = target - len(p.seats)
        if KIND_SEATS[kind] > left + 1:  # 1석 넘침까지는 괜찮음
            if "table_2w" in alive and kind != "table_2w":
                kind = "table_2w"
            else:
                idle += 1
                continue
        idle = 0
        if kind == "bar":
            done = p.try_bar()
        elif kind == "bench":
            done = p.try_bench(max(1, min(math.ceil((target - len(p.seats)) / 4), int(p.bench_share * target / 4))))
        elif kind == "communal":
            done = p.try_communal()
        elif kind == "lounge":
            done = p.try_lounge()
        elif kind == "sofa_set":
            done = p.try_sofa_set()
        elif kind in ROWS:
            done = fill_rows(p, KIND[kind][0], target) > 0
            if kind in alive:
                alive.remove(kind)  # 줄은 한 번에
        else:
            t, wall = KIND[kind]
            done = p.try_place(t, wall=wall)
        if not done and kind in alive:
            alive.remove(kind)
        if done and kind in p.cap and kind in alive and kind_count(p, kind) >= p.cap[kind]:
            alive.remove(kind)


def decorate(p, plants, pendants):
    for _ in range(plants):
        if not p.try_place("plant", wall=True, gap=0.3, tries=20):
            break
    if pendants:
        for f in [f for f in p.items if f["type"] in ("table_2", "table_4", "bar_table")]:
            pl = p.make("pendant_light", f["center"][0], f["center"][1], 0)
            p.items.append(pl)


def speakers(space):
    """기존 스피커는 그대로(높이는 규칙대로), 없으면 임시로 30㎡당 천장형 1대 (자동 배치는 음향 몫)."""
    H = space["room"]["ceiling_h"]
    exposed = space["surfaces"].get("ceiling") == "ceiling_exposed"
    hc = H - 0.3 if exposed else H
    out, new = [], []
    for fx in space.get("fixtures", []):
        if fx["type"] != "speaker":
            continue
        ceiling = fx["pos"][2] >= H - 0.6
        z = hc if ceiling else min(2.5, H - 0.3)
        out.append({"id": fx["id"], "model": SPEAKER_CEILING if ceiling else SPEAKER_WALL, "mount": "ceiling" if ceiling else "wall",
                    "pos": [fx["pos"][0], fx["pos"][1], round(z, 3)], "power_w": SPEAKER_POWER_W, "gain_db": 0})
    if not out:
        room = Z.room_poly(space)
        n = max(1, round(room.area / SPEAKER_AREA))
        x0, y0, x1, y1 = room.bounds
        cols = max(1, round(math.sqrt(n * (x1 - x0) / (y1 - y0))))
        rows = math.ceil(n / cols)
        k = 0
        for r in range(rows):
            for c in range(cols):
                pt = (x0 + (c + 0.5) * (x1 - x0) / cols, y0 + (r + 0.5) * (y1 - y0) / rows)
                if k < n and room.contains(shapely.geometry.Point(pt)):
                    sid = f"speaker_{k}"
                    out.append({"id": sid, "model": SPEAKER_CEILING, "mount": "ceiling", "pos": [round(pt[0], 2), round(pt[1], 2), round(hc, 3)],
                                "power_w": SPEAKER_POWER_W, "gain_db": 0})
                    new.append(sid)
                    k += 1
    return out, new


def g_area(p):
    return p.g.inside.sum() * CELL * CELL


def fill_holes(p, pattern, target, far=HOLE_FAR):
    """12.09: 스타일 간격으로 다 놓은 뒤에도 좌석이 모자라고 가구에서 far m 넘게 떨어진 빈 바닥이 있으면,
    그 빈 곳에만 통로 0.9 m 간격으로 테이블을 더 놓음 (방 모양이 달라도 휑한 곳이 남지 않게)."""
    # 12.09: 목표를 채웠어도 휑한 바닥이 남으면 목표 1.25배까지 더 (평당 상한은 아래에서)
    py = float(g_area(p)) / 3.3058
    limit = min(int(target * 1.25), int((0.9 if py <= 12 else 1.5) * py))
    if len(p.seats) >= limit:
        return 0
    g = p.g
    busy = ~g.inside | g.solid | p.furn
    hole = (ndimage.distance_transform_edt(~busy) * CELL > far) & g.inside & ~g.keep
    if not hole.any():
        return 0
    before = len(p.seats)
    gap0, p.gap, p.region = p.gap, AISLE, hole
    kinds = [k for k in pattern if k in ("table_2w", "table_2", "table_4")] or ["table_2"]
    fill(p, list(dict.fromkeys(kinds)), limit)
    p.gap, p.region = gap0, None
    return len(p.seats) - before


def plant_holes(p, far=1.2, most=6):
    """12.09: 좌석을 다 놓고도 가구에서 far m 넘게 떨어진 빈 바닥이 남으면 큰 화분으로 채움 (플랜테리어, 혁준 조사:
    30평 이상은 파티션·플랜테리어로 구역). 가장 휑한 곳부터, 통로는 막지 않음 (accept)."""
    g = p.g
    n = 0
    for _ in range(most * 3):
        if n >= most:
            break
        busy = ~g.inside | g.solid | p.furn
        dist = ndimage.distance_transform_edt(~busy) * CELL
        dist[~g.inside | g.keep] = 0
        near = (g.wall_dist <= 0.8) | (ndimage.distance_transform_edt(~(g.solid | g.struct)) * CELL <= 0.8)
        dist[~near] = 0  # 12.09: 바닥 한가운데 화분 하나는 어색함 → 벽·기둥·칸막이 옆만
        j, i = np.unravel_index(np.argmax(dist), dist.shape)
        if dist[j, i] <= far:
            break
        x, y = g.xy(j, i)
        f = p.make("plant", x, y, 0)
        w, d, _ = SIZE["plant"]
        if p.accept(f, w, d):
            n += 1
        else:
            p.counter["plant"] -= 1
            g.keep[max(0, j - 2):j + 3, max(0, i - 2):i + 3] = True  # 못 놓는 자리는 다시 안 봄
    return n


def candidate(space, zones_list, geoms, cid, style, pattern, target, plants=0, pendants=False, obstacles=(), gap=AISLE,
              partitions=(), dividers=True, route="short", holes=True, cluster=None):
    letter = STYLE_LETTER[style]
    p = Planner(space, geoms, letter, obstacles, gap)
    p.policy = ST.policy(space)
    pattern = ST.pattern_for(pattern, space, style)
    if cluster is not None:
        p.cluster_w = cluster
    p.cap = dict(STYLE_LAYOUT.get(style, {}).get("cap", {}))
    p.stagger = STYLE_LAYOUT.get(style, {}).get("stagger", False)
    p.bench_share = STYLE_LAYOUT.get(style, {}).get("bench_share", BENCH_SHARE)
    if dividers:
        DV.add(p, space, style, geoms)  # 구역 나누기 칸막이 먼저
    if geoms.get("counter"):  # 주 통로 1.2 m 를 가구보다 먼저 비움
        c = geoms["counter"][0].centroid
        p.main_w = p.reserve_main((c.x, c.y), route=route)
        p.route = route
    p.reserve_staff()
    if target >= 6:
        p.turn_center = p.reserve_turn()
    fill(p, pattern, target)
    if holes:
        fill_holes(p, pattern, target)
        plant_holes(p)
    decorate(p, plants, pendants)
    fixed = []
    for o in space["objects"]:
        if o["type"] in FIXED:
            fixed.append({k: o[k] for k in ("id", "type", "model", "center", "size", "rot_z")} | {"seats": 0, "color": o.get("color")})
    removed = [o["id"] for o in space["objects"] if o["type"] not in FIXED]
    furniture = fixed + p.items
    seats = []
    for f in p.items:
        for pt in seat_points(f):
            zone = Z.zone_of(pt, zones_list)
            seats.append({"id": f"s_{len(seats) + 1:02d}", "pos": [pt[0], pt[1]], "zone": zone,
                          "area_type": area_type(f, zone), "furniture": f["id"], "seat_type": f["type"]})
    spk, new_spk = speakers(space)
    return {
        "candidate_id": cid, "store_id": space["meta"]["store_id"], "base_version": space["meta"]["version"], "revision": 1,
        "style": style, "furniture": furniture, "seats": seats, "speakers": spk,
        "changed_objects": [f["id"] for f in p.items] + new_spk, "removed_objects": removed,
        "metrics": {"seats": len(seats), "min_aisle_m": p.footprint_aisle()},
        **({"partitions": [dict(w) for w in partitions]} if partitions else {}),
    }, p


def finalize_generated(space, cand, target, obstacles=(), partitions=()):
    """완성 후 필수 실패면 객석 칸막이 없이 다시 생성한다. 기존 저장 편집에는 쓰지 않는다."""
    import audit
    import safety
    import metrics
    notes=[]

    def checked(value):
        value, repaired=safety.repair(space,value)
        value['metrics'].update(metrics.measure(space,value))
        bad,_=audit.audit_cand(space,space,value,0,True)
        mandatory=[b for b in bad if b[0] in audit.MUST_CHECKS]
        if not [b for b in mandatory if b[0]!='좌석 없음']:
            import ax_bridge
            count_before=len(value['seats'])
            while len(value['seats'])<target:
                delta=min(2,target-len(value['seats']))
                _,trial,result=ax_bridge.apply_checked(space,value,[{'op':'set_seats','delta':delta}])
                if not result['applied'] or len(trial['seats'])<=len(value['seats']):break
                errors,_=audit.audit_cand(space,space,trial,0,True)
                if any(name in audit.MUST_CHECKS for name,_ in errors):break
                value=trial
            if len(value['seats'])>count_before:
                value['revision']=1
                repaired.append(f"생성 후 안전한 빈자리 추가 탐색: {count_before}→{len(value['seats'])}석")
                value['metrics'].update(metrics.measure(space,value))
                bad,_=audit.audit_cand(space,space,value,0,True)
                mandatory=[b for b in bad if b[0] in audit.MUST_CHECKS]
        return value,repaired,mandatory

    cand,repaired,bad=checked(cand);notes+=repaired
    if not bad:return cand,notes
    # 고정 시설은 그대로 두고 통로를 막는 좌석 세트 하나를 빼서 완성 검사를 다시 본다.
    repairable={'홀 접근','주문 중 통로','직원 출입','의자 빼기','좌석 통로','주 통로',
                '테이블 없는 자리','휠체어·유모차','주방 장비 배치'}
    if all(name in repairable for name,_ in bad):
        import modify
        state=modify.State(space,cand);seen=set();valid=[]
        for item in state.p.items:
            if item['id'] in seen:continue
            ids={f['id'] for f in state.group(item)};seen|=ids
            trial=safety.without(cand,ids)
            errors,_=audit.audit_cand(space,space,trial,0,True)
            if not any(name in audit.MUST_CHECKS for name,_ in errors):valid.append(trial)
        if valid:
            trial=max(valid,key=lambda value:len(value['seats']))
            trial,repaired,errors=checked(trial)
            if not errors:
                notes.append(f"완성 통로 재검사로 좌석 세트 조정: {len(cand['seats'])}→{len(trial['seats'])}석")
                return trial,notes+repaired
    rule=STYLE_LAYOUT[cand['style']]
    geoms=Z.zone_geoms(space)
    for factor in (1.0,.75,.5):
        for route in ('short','hug','ell'):
            retry,_=candidate(space,space['zones'],geoms,cand['candidate_id'],cand['style'],
                rule['pattern'],max(2,round(target*factor)),obstacles=obstacles,
                gap=rule['gap'],partitions=partitions,dividers=False,route=route)
            if cand.get('mods'):
                import modify
                _,retry,_=modify.apply(space,retry,[{'op':'set_style','mods':cand['mods']}])
            retry,repaired,errors=checked(retry)
            if not errors:
                notes.append('완성 후보 필수 실패 → 객석 칸막이 없이 동선·좌석 목표를 바꿔 재생성')
                return retry,notes+repaired
    return cand,notes


def _optimise_style_job(payload):
    import optimize
    space,geoms,cid,style,lead,target,obstacles,parts,area=payload
    cand,info=optimize.best(space,geoms,cid,style,lead,target,obstacles,parts,area)
    return cid,style,target,cand,info


def empty_video_store(space):
    """영상으로 찍은 매장은 빈 공실로 보고 추천: 현장 카운터·쇼케이스를 빼고 C1이 새로 정함 (12.14 혁준).

    사용자가 남긴 물체와 C1이 이미 제안한 물체는 그대로. 다른 가구는 후보의 removed_objects 로 빠짐."""
    if space["meta"].get("source") != "video":
        return space, None
    out = [o["id"] for o in space["objects"] if o["type"] in FIXED and o.get("source") != "user"
           and o.get("placement_source") not in ("user", "generated")]
    space["objects"] = [o for o in space["objects"] if o["id"] not in out]
    return space, f"영상 매장은 빈 공실로 보고 새로 제안: 기존 {', '.join(out)} 제외 (원본 보존)" if out else None


def single_counter(space):
    """영상에서 카운터가 여러 개로 잡히면 가장 확실한 하나(확신도, 길이 순)만 새 제안에 씀."""
    counters = [o for o in space["objects"] if o["type"] == "counter"]
    if len(counters) < 2:
        return space, None
    keep = max(counters, key=lambda o: (o.get("conf") or 0, max(o["size"][:2])))
    extra = [o["id"] for o in counters if o is not keep]
    space["objects"] = [o for o in space["objects"] if o["id"] not in extra]
    return space, f"카운터가 {len(counters)}개로 인식돼 {keep['id']}만 사용, {', '.join(extra)}는 이번 새 제안에서 제외 (원본 보존)"


def make_candidates(space, req, obstacles=()):
    """공간 JSON + 요구사항 JSON (+ 점유 지도의 모르는 물체 도형) → (zones 를 채운 공간 JSON, [후보 a, b, c], 메모).

    스타일 추천(recommend): 후보 a·b·c = 세 스타일. 스타일마다 여러 안(가구 순서·칸막이·간격·좌석 수)을 만들어
    공간에 맞는 점수가 가장 높은 안을 고름 (optimize.py). 머무는 방식(stay) 가구는 모든 안에서 앞에.
    스타일 하나: a = 기본, b = 촘촘(좌석 많이, 통로 0.9), c = 여유(좌석 적게, 소파·암체어 위주).
    주방 벽은 세 후보 모두 같음 (partitions)."""
    space = Z.face_walls_inward(space)
    registered = (space.get("building") or {}).get("area_registered_m2")  # 건축물대장 전용면적이 있으면 그 값이 기준
    store_area = registered or space["room"]["area_m2"]
    if store_area < R.MIN_STORE_AREA:
        raise LayoutInfeasible(f"{'건축물대장 전용면적이' if registered else '방 넓이가'} {store_area:.1f} ㎡라 배치를 추천하지 않아요. "
                               f"주방과 손님 통로를 지키며 앉을 자리를 놓으려면 {R.MIN_STORE_AREA:.0f} ㎡ 이상이어야 해요.")
    space, vnote = empty_video_store(space)
    space, dnote = single_counter(space)
    # 옮길 수 있는 기존 가구는 새 배치에서 빠지므로(removed_objects) 주방·통로를 정하는 동안 빼 둠
    movable = [o for o in space["objects"] if o["type"] not in FIXED]
    space["objects"] = [o for o in space["objects"] if o["type"] in FIXED]
    space, cnote = CP.ensure(space)  # 12.09: 빈 상가면 카운터부터 정함
    if not space.get('kitchen'):
        import kitchen_space
        try:
            space, kitchen_note = kitchen_space.prepare(space)
            if cnote and cnote.startswith('카운터 자리 없음'):
                cnote='좁은 매장용 카운터를 별도 주방과 함께 새로 제안'
            cnote = (cnote + ' · ' if cnote else '') + kitchen_note
        except ValueError as exc:
            inner = [w["id"] for w in space["walls"] if w.get("neighbor") == "inner"]
            hint = f" 방 안 벽으로 잡힌 {', '.join(inner)}이(가) 실제로 있는 벽인지도 확인해 주세요." if inner else ""
            raise LayoutInfeasible(str(exc) + hint) from exc
    geoms = Z.zone_geoms(space)
    space["zones"] = Z.zones_json(geoms)
    pet = "pet" in ((req.get("purpose") or {}).get("extras") or [])
    parts, blocked, notes = PT.plan(space, pet=pet)
    import metrics as M
    if M.staff_access(space, {'furniture': space['objects'], 'partitions': parts}) is False:
        raise LayoutInfeasible('현재 고정 카운터·장비 상태에서 직원 출입 통로 0.9 m를 확보하지 못했습니다. '
                               '카운터 양끝과 뒤쪽 작업 공간을 확인해 주세요.')
    area_l = (space.get("building") or {}).get("area_registered_m2") or space["room"]["area_m2"]
    if area_l >= R.EVAC_AREA:  # 12.10 법령 알림 (숫자 판정은 병수 법령 숫자 #97 받은 뒤)
        notes.append(f"영업장 {area_l:.0f} ㎡: 100 ㎡ 이상이면 피난통로 등 안전시설 확인 (식품위생법 시행규칙 별표14 8.나.1)라), 1층·주출입구가 땅에 닿으면 예외 있음)")
    if area_l >= R.ACCESS_AREA:
        notes.append(f"영업장 {area_l:.0f} ㎡: 50 ㎡ 이상 카페는 주출입구 접근로·턱 없애기·출입문 폭 의무 (장애인등편의법 시행령 별표2 3호나목)")
    notes = ["매장 판정: " + ST.classify(space)["note"]] + list(notes)  # 12.10 세부 규칙표
    notes = [n for n in (cnote, vnote, dnote) if n] + list(notes)
    import equipment as EQ
    equipment, _ = EQ.place(space, {'partitions': parts})
    import equipment_check
    equipment_errors = equipment_check.validate(space,equipment,{'furniture':space['objects']})
    if equipment_errors:
        raise LayoutInfeasible('주방 장비 배치를 확인해 주세요: '+'; '.join(equipment_errors[:3]))
    space["objects"] = space["objects"] + movable
    # 뷰어에서 나중에 그리는 장비도 배치 전에 실제 장애물로 반영.
    equipment_bodies = EQ.bodies(equipment)  # 12.11: 열린 장비 줄 앞 직원 통로도 좌석 금지
    obstacles = list(obstacles) + blocked + PT.inner_walls(space) + equipment_bodies
    area = (space.get("building") or {}).get("area_registered_m2") or space["room"]["area_m2"]
    want = req.get("seats") or seat_target(area)  # 12.09: 평수별 평당 좌석 (실제 카페 평면 기준)
    explicit_seats = req.get('seats') is not None
    stay = (req.get("purpose") or {}).get("stay")
    style = req.get("style") or "recommend"
    style = LEGACY_STYLE.get(style, style)
    lead = PATTERNS.get(stay, [])[:2] if stay else []  # 머무는 방식 가구를 먼저
    takeout = 0.6 if stay == "takeout" and not explicit_seats else 1.0
    import metrics as M
    def finish(candidates):
        # 초기 요구사항의 mods도 수정 명령과 같은 실행기로 적용.
        if req.get('mods'):
            import modify
            for i, cand in enumerate(candidates):
                _, candidates[i], result = modify.apply(space, cand, [{'op': 'set_style', 'mods': req['mods']}])
                candidates[i]['revision'] = 1  # 초기 요구사항까지 반영한 첫 후보
                notes.extend(f"후보 {cand['candidate_id']}: {n}" for n in result['notices'])
        import safety
        for i, cand in enumerate(candidates):
            candidates[i], repaired = finalize_generated(space,cand,want,obstacles,parts)
            notes.extend(repaired)
            import audit
            failures,_=audit.audit_cand(space,space,candidates[i],0,True)
            mandatory=[message for name,message in failures if name in audit.MUST_CHECKS]
            if mandatory:
                if not candidates[i]['seats']:
                    import kitchen_space
                    mandatory.append(kitchen_space.seating_review_note(space))
                raise LayoutInfeasible(f"후보 {cand['candidate_id']}는 재생성 후에도 필수 검사를 통과하지 못했습니다: "
                                       + ' · '.join(mandatory[:3])
                                       + (' · '+mandatory[-1] if not candidates[i]['seats'] and len(mandatory)>3 else ''))
            if safety.Inspector(space, candidates[i]).measure(candidates[i])['penalty']:
                raise LayoutInfeasible(f"현재 탐색에서 후보 {cand['candidate_id']}의 손님 통로·의자 여유·회전 공간을 "
                                       "함께 지키는 배치를 찾지 못했습니다. 좌석 목표나 고정 조건 검토가 필요합니다.")
        for cand in candidates:
            cand['metrics'].update(M.measure(space, cand))
            aisle = cand['metrics'].get('min_aisle_m')
            if aisle is not None and aisle < AISLE - 1e-6:
                notes.append(f"확인 필요: 후보 {cand['candidate_id']} 좌석 통로 {aisle:.2f} m. "
                             f"필수 {AISLE} m를 확보하지 못해 배치 검토 필요")
            if M.staff_access(space, cand) is False:
                notes.append(f"확인 필요: 후보 {cand['candidate_id']}는 직원 출입 0.9 m가 확보되지 않음. "
                             "고정 카운터·장비 위치 또는 좌석 배치를 검토해야 하며 필수 규칙 통과안이 아님")
            main = cand['metrics'].get('main_aisle_m')
            if main is not None and main < MAIN_AISLE - 1e-6:
                notes.append(f"확인 필요: 후보 {cand['candidate_id']} 주 통로 {main:.2f} m. "
                             f"필수 {MAIN_AISLE} m를 확보하지 못해 고정 조건·배치 검토 필요")
        return candidates
    if style == "recommend":  # 12.08: 스타일마다 여러 안을 만들어 점수로 고름 (optimize.py)
        import optimize as OPT
        from concurrent.futures import ThreadPoolExecutor,ProcessPoolExecutor
        out = []
        payloads=[]
        for cid,st in zip('abc',RECOMMEND_STYLES):
            L = STYLE_LAYOUT[st]
            target = want if explicit_seats else round(want * L["density"] * takeout)
            payloads.append((space,geoms,cid,st,lead,target,obstacles,parts,area))
        workers=max(1,min(3,int(os.environ.get('CAFE_C1_WORKERS','3'))))
        if workers>1:
            # Windows의 stdin/대화형 실행은 자식 프로세스가 다시 읽을 파일이 없다.
            main_file=getattr(sys.modules.get('__main__'),'__file__',None)
            interactive=not main_file or str(main_file).startswith('<')
            executor=ThreadPoolExecutor if interactive or os.environ.get('CAFE_C1_EXECUTOR')=='thread' else ProcessPoolExecutor
            with executor(max_workers=workers) as pool:results=list(pool.map(_optimise_style_job,payloads))
        else:results=[_optimise_style_job(payload) for payload in payloads]
        for cid,st,target,cand,info in results:
            notes.append(f"후보 {cid} ({st}): 안 {info['tried']}개 중 '{info['name']}' 점수 {info['score']:.2f} "
                         f"(좌석 {cand['metrics']['seats']}/{target}, 주 통로 {'카운터 없음' if info['main_ok'] is None else '1.2m 이상' if info['main_ok'] else '좁음'}, 창가 {info['window']}석)")
            design = info.get('composition')
            if design:
                notes.append(f"연출 {cid}: 정렬 {design['alignment']:.0%}, 반복 간격 {design['rhythm']:.0%}, "
                             f"주문 위치 시선 {'확보' if design['order_visibility'] == 1 else '검토 필요'} "
                             "(후보 비교용 휴리스틱, 안전 검사와 별개)")
            out.append(cand)
        return space, finish(out), notes
    else:
        L = STYLE_LAYOUT[style]
        plan = [("a", style, lead + L["pattern"], want if explicit_seats else round(want * L["density"] * takeout), L["gap"]),
                ("b", style, PATTERN_B, round(want * takeout), AISLE),
                ("c", style, PATTERN_C, want if explicit_seats else round(want * L["density"] * 0.8 * takeout), L["gap"] + 0.1)]
    out = []
    for cid, st, pattern, target, gap in plan:
        cand, p = candidate(space, space["zones"], geoms, cid, st, pattern, target, 0, False, obstacles, gap, parts)
        if cand["metrics"]["seats"] < target:
            notes.append(f"후보 {cid}: 목표 {target}석 중 {cand['metrics']['seats']}석만 놓음 (자리 부족)")
        out.append(cand)
    return space, finish(out), notes
