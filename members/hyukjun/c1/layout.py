"""C1 배치 후보 a·b·c 만들기.

5cm 격자 위에서 가구를 하나씩 놓는다.
- 벽·기둥·카운터·쇼케이스와 겹치지 않음, 입구 앞·카운터 앞·다른 문 앞은 비움
- 가구 사이 통로 AISLE(0.9m) 이상
- 하나 놓을 때마다 "입구에서 모든 자리까지 통로로 갈 수 있는지" 확인 (못 가면 그 자리는 버림)
- v1.9: 카운터 뒤가 넓으면 주방 벽(partition.py)을 먼저 정하고 그 뒤는 비움. 스타일마다 간격·밀도·순서가 다름 (spec.STYLE_LAYOUT)
"""
import copy
import math

import numpy as np
import shapely
from scipy import ndimage
from shapely.geometry import Polygon, box

import dividers as DV
import partition as PT
import zones as Z
from spec import (AISLE, ALIGN_BONUS, AREA_PER_SEAT, BAR_TOP_H, CELL, DEFAULT_MODEL, DOOR_FRONT, FIXED, LEGACY_STYLE, PENDANT_DROP,
                  RECOMMEND_STYLES, REACH, SEATS, SIZE, SPEAKER_AREA, SPEAKER_CEILING, SPEAKER_POWER_W,
                  SPEAKER_WALL, STYLE_LAYOUT, STYLE_LETTER, TOP, BENCH_D, BENCH_SET_D, BENCH_PITCH, SMALL_AREA, SMALL_PATTERN,
                  QUEUE_DEPTH, seat_target)

LAYER = ("rug", "pendant_light")  # 다른 가구와 겹쳐도 됨
ROW_TYPES = ("table_2", "table_4", "bar_table", "sofa", "armchair", "seat_single")  # 줄 맞춤 대상


# ---------------------------------------------------------------- 격자
CLUSTER_W = 0.1     # 구역 묶기: 같은 종류에서 1 m 멀어질 때 더하는 벌점 (m 단위 점수)
CLUSTER_CAP = 6.0   # 이 거리 넘으면 같은 벌점
TURN_COST = 2.0     # 주 통로 ell: 한 번 꺾을 때 더하는 길이 (m)
HOLE_FAR = 1.8      # 빈 곳 채우기: 가구·벽에서 이만큼 넘게 떨어진 바닥
SPREAD_EXTRA = 60  # try_place 가 앞 자리 다음에 방 전체에서 더 볼 자리 수


def queue_poly(cnt, depth=QUEUE_DEPTH):
    """카운터 앞 주문·픽업 대기 (12.09 혁준 조사: 1.5–2 m). 카운터 정면 = rot_z 기준 (−sin, cos)."""
    r = math.radians(cnt.get("rot_z") or 0)
    fx, fy = -math.sin(r), math.cos(r)
    tx, ty = fy, -fx
    (x, y), (w, d) = cnt["center"][:2], cnt["size"][:2]
    a = [(x + fx * d / 2 + tx * s * w / 2, y + fy * d / 2 + ty * s * w / 2) for s in (-1, 1)]
    return shapely.Polygon(a + [(px + fx * depth, py + fy * depth) for px, py in a[::-1]])


class Grid:
    def __init__(self, space, geoms, extra=()):
        self.room = Z.room_poly(space)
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
        walls = {w["id"]: w for w in space["walls"]}
        for o in space["openings"]:  # 주 출입구가 아닌 문 앞
            if o.get("type") == "door" and not o.get("is_entrance"):
                keep.append(Z.wall_band(walls[o["wall"]], DOOR_FRONT, o["offset"] - o["w"] / 2 - 0.1, o["offset"] + o["w"] / 2 + 0.1))
        self.keep = self.raster(keep)
        self.entrance = self.raster(geoms["entrance"]) & self.inside
        self.hard = ~self.inside | self.solid | self.keep
        self.struct = np.zeros(self.X.shape, bool)  # 칸막이 (벽처럼 등을 댈 수 있음, dividers.py)
        self.wall_dist = ndimage.distance_transform_edt(self.inside) * CELL  # 방 경계·칸막이까지 (칸 중심 기준)

    def raster(self, geoms):
        m = np.zeros(self.X.shape, bool)
        for g in geoms:
            m |= shapely.contains_xy(g.buffer(CELL * 0.5), self.X, self.Y)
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
    elif t == "sofa":  # 긴 소파 = 벽 벤치: 0.6 m 마다 한 자리
        k = max(2, int(w / 0.6 + 1e-6))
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
        self.items = []   # 놓은 가구 (JSON 형태)
        self.seats = []   # (x, y)
        self.counter = {}
        self.region = None  # 놓을 수 있는 곳을 더 좁힘 (빈 곳 채우기)
        self.cluster_w = CLUSTER_W
        self.cap = {}  # 종류별 최대 개수 (스타일: 라운지 암체어는 한 구역만)
        for o in space["objects"]:  # 지운 번호는 다시 안 씀 → 기존 최대 번호 다음부터
            t, n = o["id"].rsplit("_", 1)
            if n.isdigit():
                self.counter[t] = max(self.counter.get(t, 0), int(n) + 1)

    def new_id(self, t):
        n = self.counter.get(t, 0)
        self.counter[t] = n + 1
        return f"{t}_{n}"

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
    def reachable(self, seats, furn, r):
        g = self.g
        free = g.inside & ~g.solid & ~furn
        walk = ndimage.distance_transform_edt(free) * CELL - CELL / 2 >= r - 1e-9
        lab, _ = ndimage.label(walk)
        start = np.unique(lab[walk & g.entrance])
        start = start[start > 0]
        if len(start) == 0:
            return False
        ok = np.isin(lab, start)
        k = math.ceil(REACH / CELL)
        for x, y in seats:
            j, i = g.ij(x, y)
            win = ok[max(0, j - k):j + k + 1, max(0, i - k):i + k + 1]
            if not win.any():
                return False
        return True

    def min_aisle(self):
        if not self.seats:
            return None
        lo, hi = 0.0, 1.5
        if not self.reachable(self.seats, self.furn, 0.05):
            return 0.0
        for _ in range(12):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if self.reachable(self.seats, self.furn, mid) else (lo, mid)
        return round(math.floor((2 * lo + CELL) / 0.05 + 1e-6) * 0.05, 2)  # 칸 크기만큼 보정

    # ---- 주 통로 (12.08 혁준: 가장 중요)
    def reserve_main(self, target, width=1.2, route="short"):
        """입구 → 카운터 앞(target)까지 폭 width 의 길을 가구보다 먼저 비워 둠 (keep 에 넣음).
        폭 width 로 못 지나가면 갈 수 있는 가장 넓은 폭으로. 반환: 비운 폭(m) 또는 None.
        route: short = 가장 짧은 길 (8방향), ell = 꺾는 횟수가 적은 곧은 길 (4방향, 한 번 꺾을 때 TURN_COST m),
        hug = 벽 가까이로 도는 길. 12.09: 길이 방 가운데를 비스듬히 가르면 양쪽에 가구가 못 들어가서 안으로 비교."""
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

    def accept(self, f, fw, fd, extra=(), center=None):
        x, y = center or (f["center"][0], f["center"][1])  # 묶음(바 테이블 + 스툴)은 묶음 중심
        poly = box(x - fw / 2, y - fd / 2, x + fw / 2, y + fd / 2)
        if not self.g.room.buffer(1e-6).contains(poly):
            return False
        m = self.g.raster([poly])
        furn = self.furn | m
        seats = self.seats + seat_points(f) + [p for e in extra for p in seat_points(e)]
        if not self.reachable(seats, furn, AISLE / 2):
            return False
        self.furn = furn
        self.items.append(f)
        self.seats = seats
        for e in extra:
            self.items.append(e)
        return True

    def try_bench(self):
        """유리 아닌 벽에 붙박이 벤치(sofa, 긴 것) + 앞에 상판 줄 (table_2, seats 1 = 맞은편 의자 하나).
        카운터 벽·입구 벽은 피함. 긴 벽부터."""
        walls = sorted(self.space["walls"], key=lambda w: -Z.wall_axes(w)[2])
        glass = {o["wall"] for o in self.space["openings"] if o.get("type") in ("glass_front", "door")}
        depth = BENCH_D + BENCH_SET_D
        for wl in walls:
            if wl["id"] in glass or wl.get("neighbor") == "inner":
                continue
            u, n, Lw = Z.wall_axes(wl)
            if abs(u[0]) > 1e-6 and abs(u[1]) > 1e-6:
                continue
            horiz = abs(u[0]) > 0.5
            band = self.g.raster([Z.wall_band(wl, depth + 0.1)])
            for k in (4, 3, 2):
                length = k * BENCH_PITCH
                fw, fd = (length, depth) if horiz else (depth, length)
                for j, i in self.candidates(fw, fd, self.gap, wall=True, region=band)[:30]:
                    cx, cy = self.g.xy(j, i)
                    bx, by = cx - n[0] * (depth / 2 - BENCH_D / 2), cy - n[1] * (depth / 2 - BENCH_D / 2)
                    rb = round(math.degrees(math.atan2(-n[0], n[1]))) % 360  # 정면 = 방 안쪽
                    bench = self.make("sofa", bx, by, rb, size=(length, BENCH_D, 0.85))
                    bench["seats"] = 2 * k
                    rt = round(math.degrees(math.atan2(n[1], n[0]))) % 360  # 상판 세트 -x = 벤치 쪽
                    tx0, ty0 = cx + n[0] * (depth / 2 - BENCH_SET_D / 2), cy + n[1] * (depth / 2 - BENCH_SET_D / 2)
                    tops = []
                    for s in range(k):
                        off = (s + 0.5) * BENCH_PITCH - length / 2
                        t = self.make("table_2", tx0 + u[0] * off, ty0 + u[1] * off, rt, size=(BENCH_SET_D, 0.7, 0.8))
                        t["seats"], t["top_size"] = 1, [0.6, 0.6]
                        tops.append(t)
                    if self.accept(bench, fw, fd, extra=tops, center=(cx, cy)):
                        return [bench] + tops
                    self.counter["sofa"] -= 1
                    self.counter["table_2"] -= k
        return None

    def try_communal(self):
        """공용 테이블: 4인 세트 둘을 긴 변으로 붙인 8인 (12.09, 실제 매장: 긴 공용 테이블이 4인 세트보다 흔함)."""
        w, d, _ = SIZE["table_4"]
        for rot, (fw, fd) in ((0, (2 * w, d)), (90, (d, 2 * w))):
            for j, i in spread(self.candidates(fw, fd, self.gap, kind="table_4"), 40):
                x, y = self.g.xy(j, i)
                ux, uy = (w / 2, 0) if rot == 0 else (0, w / 2)
                a = self.make("table_4", x - ux, y - uy, rot)
                b = self.make("table_4", x + ux, y + uy, rot)
                if self.accept(a, fw, fd, extra=[b], center=(x, y)):
                    return [a, b]
                self.counter["table_4"] -= 2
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
        furn = self.furn | m
        seats = self.seats + seat_points(f) + [p for e in extra for p in seat_points(e)]
        if not self.reachable(seats, furn, AISLE / 2):
            return False
        self.furn = furn
        self.items.append(f)
        self.seats = seats
        self.items += list(extra)
        return True


PATTERNS = {  # 후보 a: 머무는 방식별
    "long_work": ["bar", "bar", "table_2w", "table_2w", "table_2"],
    "meeting": ["communal", "table_4", "table_2w"],
    "date": ["table_2w", "sofa_w", "table_2"],
    "takeout": ["bar", "bar", "seat_single_w"],
    "dessert": ["table_2", "armchair", "table_2w"],
    None: ["bar", "table_2w", "communal", "table_2"],
}
PATTERN_B = ["bar", "bar", "communal", "table_2w", "table_2", "table_2"]
PATTERN_C = ["sofa_w", "armchair", "armchair", "table_2w", "sofa_w", "table_2"]
KIND = {"bar": None, "table_2w": ("table_2", True), "table_2": ("table_2", False), "table_4": ("table_4", False),
        "sofa_w": ("sofa", True), "armchair": ("armchair", False), "seat_single_w": ("seat_single", True)}
KIND_SEATS = {"communal": 8, "bench": 4, "bar": 3, "table_2w": 2, "table_2": 2, "table_4": 4, "sofa_w": 2, "armchair": 1, "seat_single_w": 1}


def fill(p, pattern, target):
    """패턴을 돌려 가며 놓기. 남은 좌석보다 큰 종류는 건너뜀, 더 못 놓는 종류는 뺌.
    한 바퀴 동안 아무것도 시도하지 못하면(남은 좌석보다 큰 종류만 남음) 멈춤."""
    alive = list(dict.fromkeys(pattern + ["table_2w"]))  # 12.08: 남는 구석에 1인 의자를 흩뿌리지 않음 (패턴에 있을 때만)
    k, idle = 0, 0
    while alive and len(p.seats) < target and idle <= len(pattern) + len(alive):
        kind = pattern[k % len(pattern)] if k < 4 * len(pattern) else alive[k % len(alive)]
        k += 1
        if kind not in alive:
            idle += 1
            continue
        left = target - len(p.seats)
        if KIND_SEATS[kind] > left + (1 if kind == "bar" else 0) and kind != "seat_single_w":
            if left <= 1 and "seat_single_w" in alive:
                kind = "seat_single_w"
            elif left <= 2 and "table_2w" in alive and kind != "table_2w":
                kind = "table_2w"
            else:
                idle += 1
                continue
        idle = 0
        if kind == "bar":
            done = p.try_bar()
        elif kind == "bench":
            done = p.try_bench()
        elif kind == "communal":
            done = p.try_communal()
        else:
            t, wall = KIND[kind]
            done = p.try_place(t, wall=wall)
        if not done and kind in alive:
            alive.remove(kind)
        if done and kind in p.cap and kind in alive:
            t = KIND[kind][0] if KIND.get(kind) else kind
            per = 2 if kind == "communal" else 1  # 공용 테이블 = 4인 세트 2개
            if sum(1 for f in p.items if f["type"] == ("table_4" if kind == "communal" else t)) >= p.cap[kind] * per:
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


def fill_holes(p, pattern, target, far=HOLE_FAR):
    """12.09: 스타일 간격으로 다 놓은 뒤에도 좌석이 모자라고 가구에서 far m 넘게 떨어진 빈 바닥이 있으면,
    그 빈 곳에만 통로 0.9 m 간격으로 테이블을 더 놓음 (방 모양이 달라도 휑한 곳이 남지 않게)."""
    if len(p.seats) >= target:
        return 0
    g = p.g
    busy = ~g.inside | g.solid | p.furn
    hole = (ndimage.distance_transform_edt(~busy) * CELL > far) & g.inside & ~g.keep
    if not hole.any():
        return 0
    before = len(p.seats)
    gap0, p.gap, p.region = p.gap, AISLE, hole
    kinds = [k for k in pattern if k in ("table_2w", "table_2", "table_4", "sofa_w", "armchair")] or ["table_2"]
    fill(p, list(dict.fromkeys(kinds)), target)
    p.gap, p.region = gap0, None
    return len(p.seats) - before


def plant_holes(p, far=2.0, most=8):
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
    if cluster is not None:
        p.cluster_w = cluster
    p.cap = dict(STYLE_LAYOUT.get(style, {}).get("cap", {}))
    if dividers:
        DV.add(p, space, style, geoms)  # 구역 나누기 칸막이 먼저
    if geoms.get("counter"):  # 주 통로 1.2 m 를 가구보다 먼저 비움
        c = geoms["counter"][0].centroid
        p.main_w = p.reserve_main((c.x, c.y), route=route)
        p.route = route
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
        "metrics": {"seats": len(seats), "min_aisle_m": p.min_aisle()},
        **({"partitions": [dict(w) for w in partitions]} if partitions else {}),
    }, p


def make_candidates(space, req, obstacles=()):
    """공간 JSON + 요구사항 JSON (+ 점유 지도의 모르는 물체 도형) → (zones 를 채운 공간 JSON, [후보 a, b, c], 메모).

    스타일 추천(recommend): 후보 a·b·c = 세 스타일. 스타일마다 여러 안(가구 순서·칸막이·간격·좌석 수)을 만들어
    공간에 맞는 점수가 가장 높은 안을 고름 (optimize.py). 머무는 방식(stay) 가구는 모든 안에서 앞에.
    스타일 하나: a = 기본, b = 촘촘(좌석 많이, 통로 0.9), c = 여유(좌석 적게, 소파·암체어 위주).
    주방 벽은 세 후보 모두 같음 (partitions)."""
    space = copy.deepcopy(space)
    geoms = Z.zone_geoms(space)
    space["zones"] = Z.zones_json(geoms)
    parts, blocked, notes = PT.plan(space)
    obstacles = list(obstacles) + blocked + PT.inner_walls(space)
    area = (space.get("building") or {}).get("area_registered_m2") or space["room"]["area_m2"]
    want = req.get("seats") or seat_target(area)  # 12.09: 평수별 평당 좌석 (실제 카페 평면 기준)
    stay = (req.get("purpose") or {}).get("stay")
    style = req.get("style") or "recommend"
    style = LEGACY_STYLE.get(style, style)
    lead = PATTERNS.get(stay, [])[:2] if stay else []  # 머무는 방식 가구를 먼저
    takeout = 0.6 if stay == "takeout" else 1.0
    if style == "recommend":  # 12.08: 스타일마다 여러 안을 만들어 점수로 고름 (optimize.py)
        import optimize as OPT
        out = []
        for cid, st in zip("abc", RECOMMEND_STYLES):
            L = STYLE_LAYOUT[st]
            target = round(want * L["density"] * takeout)
            cand, info = OPT.best(space, geoms, cid, st, lead, target, obstacles, parts, area)
            notes.append(f"후보 {cid} ({st}): 안 {info['tried']}개 중 '{info['name']}' 점수 {info['score']:.2f} "
                         f"(좌석 {cand['metrics']['seats']}/{target}, 주 통로 {'카운터 없음' if info['main_ok'] is None else '1.2m 이상' if info['main_ok'] else '좁음'}, 창가 {info['window']}석)")
            out.append(cand)
        return space, out, notes
    else:
        L = STYLE_LAYOUT[style]
        plan = [("a", style, lead + L["pattern"], round(want * L["density"] * takeout), L["gap"]),
                ("b", style, PATTERN_B, round(want * takeout), AISLE),
                ("c", style, PATTERN_C, round(want * L["density"] * 0.8 * takeout), L["gap"] + 0.1)]
    out = []
    for cid, st, pattern, target, gap in plan:
        cand, p = candidate(space, space["zones"], geoms, cid, st, pattern, target, 0, False, obstacles, gap, parts)
        if cand["metrics"]["seats"] < target:
            notes.append(f"후보 {cid}: 목표 {target}석 중 {cand['metrics']['seats']}석만 놓음 (자리 부족)")
        out.append(cand)
    return space, out, notes
