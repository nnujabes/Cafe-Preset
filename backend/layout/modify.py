"""C1 수정 명령 실행 (공간 스키마 4장, ID 명세 1.10 수정 명령 11종, api.md 4.2 modify).

A.X(병수)가 사장님 말을 ops로 바꿔 보내면, 앱이 지금 보는 후보에 ops를 차례로 적용하고 실행 결과 JSON을 냄.
명령 해석·대화는 하지 않음 (A.X 몫). 여기는 "되나 안 되나"와 실제 배치만.

apply(space, cand, ops) → (새 공간 JSON, 새 후보, 실행 결과)
- 후보 가구는 그대로 두고 그 위에서 바꿈 (다시 배치하지 않음). 놓을 때 규칙은 layout.Planner 와 같음
  (방 안, 기둥·고정 물체·다른 가구와 안 겹침, 입구·카운터 앞 비움, 입구에서 모든 자리까지 통로 0.9)
- 12.14 혁준: 사장님이 가구 하나를 직접 옮기기·돌리기·추가·크기 조절할 때는 통로를 막아도 됨 (touch 로 실제로 겹치는지만 봄,
  막힌 것은 ax_bridge.apply_checked 가 알림). 좌석 수·분위기·전체 배치처럼 C1이 자리를 정하는 것은 통로 규칙을 그대로 지킴
- 하나라도 바뀌면 후보 revision +1. set_material·set_light·바닥/벽/천장 set_color는 공간 version +1 (후보 base_version도)
- 문구는 ID 명세 json에서 읽음 (failure_reasons, 구역 음악 안내)

쓰기: python modify.py <공간.json> <후보.json> <ops.json> --out <폴더>
"""
import argparse
import copy
import json
import math
import pathlib
import time

import numpy as np
from shapely.affinity import rotate as turn_xy
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

import layout
import partition as PT
import rules as R
import zones as Z
from spec import AISLE, DEFAULT_MODEL, FIXED, LEGACY_STYLE, SIZE, STYLE_LETTER, TOP

ROOT = pathlib.Path(__file__).resolve().parents[2]
IDS = json.loads((ROOT / "docs" / "id_spec" / "cafepreset_id_spec.json").read_text(encoding="utf-8"))
MSG = IDS["failure_reasons"]
import capabilities  # noqa: E402

MODELS = set(IDS["models"])
FT = IDS["furniture_types"]
SCALES, TABLE_SCALES = IDS["resize"]["scales"], IDS["resize"]["table_scales"]
LAYER = ("rug", "pendant_light")
MODEL_TYPES = ("table_2", "table_4", "seat_single", "armchair", "sofa", "bar_table", "bar_stool", "plant", "shelf", "partition")
SEAT_DEFAULT = 2      # set_seats "+"/"-"
GAIN_STEP, GAIN_MIN, GAIN_MAX = 3, -12, 6
LIGHT_MIN, LIGHT_MAX = -2, 2


def _msg(reason, idx=0):
    m = MSG[reason]
    if isinstance(m, dict):  # out_of_range: 조명 / 구역 음악 / 테이블 크기
        return None
    return m


def _same(kind):
    """same_model 문장: (모델)·(스타일) 중 하나만 (ID 명세 v2.2: replace = 모델, set_style = 스타일)."""
    m = MSG["same_model"]
    i, j = m.find("(모델)"), m.find("(스타일)")
    if i < 0 or j < 0:
        return m
    return (m[i + 4:j] if kind == "model" else m[j + 5:]).strip()


def _fixed(st, tg):
    """고정 물체 거절 문장: 물체별 (ID 명세 v1.9·v2.2 reject_sentences.fixed_object, 장비 = equipment)."""
    rs = (IDS.get("reject_sentences") or {}).get("fixed_object") or {}
    o = st.find(tg) if tg else None
    t = (o or {}).get("type") or (tg or "").rsplit("_", 1)[0]
    if t not in rs and tg and not o and any(e.get("id") == tg for e in st.space.get("equipment", [])):
        t = "equipment"
    return rs.get(t) or (rs.get("column") if (tg or "").startswith("column") else None) or MSG["fixed_object"]


def _oor(kind, idx):
    return MSG["out_of_range"][kind][idx]


def _box(f, center=None, size=None):
    x, y = center or f["center"][:2]
    w, d = (size or f["size"])[:2]
    if round(f.get("rot_z") or 0) % 180 == 90:
        w, d = d, w
    if round(f.get("rot_z") or 0) % 90:  # 기운 가구: 회전한 박스
        return Z.obj_poly({**f, "center": [x, y, 0], "size": [*(size or f["size"])[:2], 1]})
    return box(x - w / 2, y - d / 2, x + w / 2, y + d / 2)


def _bench(f):
    """벽 벤치 = 깊이 0.6 m 이하 sofa (스타일 정의표 4장)."""
    return f["type"] == "sofa" and f["size"][1] <= 0.6 + 1e-6


class State:
    """후보를 Planner 격자 위에 다시 올림."""

    def __init__(self, space, cand):
        self.space = space
        self.revision = cand.get('revision', 1)
        self.seed = cand
        self.seat_reserve = copy.deepcopy(cand.get('seat_reserve', []))
        self.geoms = Z.zone_geoms(space)
        _, blocked, _ = PT.plan(space)
        self.obstacles = blocked + PT.inner_walls(space)
        letter = STYLE_LETTER.get(cand["style"], "w")
        self.p = layout.Planner(space, self.geoms, letter, self.obstacles, AISLE)
        primary_keep = self.p.g.keep.copy()
        self.primary_keep = primary_keep.copy()
        self.p.items = [f for f in cand["furniture"] if f["type"] not in FIXED]
        if self.geoms.get("counter"):  # 추가·이동도 주 통로 1.2 m 를 막지 않게
            c = self.geoms["counter"][0].centroid
            self.p.reserve_main((c.x, c.y), route=self._route(c))
        self.p.reserve_staff()
        for f in self.p.items:
            t, n = f["id"].rsplit("_", 1)
            if n.isdigit():
                self.p.counter[t] = max(self.p.counter.get(t, 0), int(n) + 1)
        if self.p.items:  # 12.09: 다시 찾은 주 통로가 원래 놓인 가구와 겹치면 그 칸은 비움 칸에서 뺌 (제자리도 실패하던 것)
            occ = self.p.g.raster([_box(f) for f in self.p.items if f["type"] not in LAYER])
            self.p.g.keep &= ~occ
            self.p.g.keep |= primary_keep  # 문·주문·직원 출입 앞은 새 주 통로와 구분해 보존
        self.base = (self.p.g.solid.copy(), self.p.g.struct.copy())  # 칸막이 빼고 (칸막이는 rebuild 때마다 다시 올림)
        self.rebuild()

    def _route(self, c):
        """후보를 만들 때 쓴 주 통로 모양 (12.09: 짧은·곧은·벽 쪽). 놓인 가구와 가장 덜 겹치는 길로 다시 찾음."""
        occ = self.p.g.raster([_box(f) for f in self.p.items if f["type"] not in LAYER]) if self.p.items else None
        if occ is None:
            return "short"
        best = None
        for r in ("short", "ell", "hug"):
            q = layout.Planner(self.space, self.geoms, self.p.letter, self.obstacles, AISLE)
            q.reserve_main((c.x, c.y), route=r)
            hit = int((getattr(q, "main_path", np.zeros(occ.shape, bool)) & occ).sum())
            if best is None or hit < best[0]:
                best = (hit, r)
            if hit == 0:
                break
        return best[1]

    def rebuild(self):
        p = self.p
        self._stuck = None
        p.furn = np.zeros(p.g.X.shape, bool)
        p.seats = []
        p.g.solid, p.g.struct = self.base[0].copy(), self.base[1].copy()
        self.parts = {}
        for f in p.items:
            if f["type"] in LAYER:
                continue
            if f["type"] == "partition":  # 칸막이는 벽처럼 (옮기거나 빼면 다음 rebuild 에서 반영)
                m = p.g.raster([_box(f)])
                self.parts[f["id"]] = m
                p.g.solid |= m
                p.g.struct |= m
                continue
            p.furn |= p.g.raster([_box(f)])
            p.seats += layout.seat_points(f)
        p.inner_pts = {(round(q[0], 3), round(q[1], 3)) for f in p.items if _bench(f) for q in layout.seat_points(f)}  # 벽 벤치 자리는 통로 확인에서 뺌 (Planner 와 같게)
        p.g.hard = ~p.g.inside | p.g.solid | p.g.keep  # 12.09: 칸막이를 올린 뒤 못 놓는 칸도 다시 (안 하면 새 가구가 칸막이에 겹침)

    def check(self, f, center=None, size=None, ignore=()):
        """f 를 center·size 로 두면 되는지 → None(됨) 또는 실패 사유."""
        p, g = self.p, self.p.g
        poly = _box(f, center, size)
        if not g.room.buffer(1e-6).contains(poly):
            return "overlap_wall"
        m = g.raster([poly])
        cols = g.raster([Z.column_poly(c) for c in self.space["columns"]]) if self.space["columns"] else None
        if cols is not None and (m & cols).any():
            return "blocked_by_column"
        solid = g.solid
        if f["type"] == "partition":  # 자기 자리는 빼고 봄
            solid = self.base[0].copy()
            for pid, pm in self.parts.items():
                if pid != f["id"]:
                    solid |= pm
        if (m & solid).any():
            return "overlap_object"
        if (m & g.entrance).any() or (m & g.keep).any():
            return "entrance_blocked"
        others = np.zeros(g.X.shape, bool)
        seats = []
        for o in p.items:
            if o is f or o["id"] in ignore or o["type"] in LAYER or o["type"] == "partition":
                continue
            others |= g.raster([_box(o)])
            seats += layout.seat_points(o)
        if (m & others).any():
            return "overlap_object"
        moved = {**f, "center": [*(center or f["center"][:2]), f["center"][2]], "size": list(size or f["size"])}
        if f['type'] not in LAYER:
            pulled = p._pull_mask(moved)
            if pulled is None:
                return 'overlap_wall'
            if cols is not None and (pulled & cols).any():
                return 'blocked_by_column'
            if (pulled & (solid | others)).any():
                return 'overlap_object'
            if (pulled & g.keep).any():
                return 'entrance_blocked'
            occupancy = others | m | pulled | p.queue
            for o in p.items:
                if o is f or o['id'] in ignore or o['type'] in LAYER:
                    continue
                reserve = p._pull_mask(o)
                if reserve is not None:
                    occupancy |= reserve
            mine = [] if _bench(f) else layout.seat_points(moved)
            if not p.reachable(seats + mine, occupancy, AISLE / 2):
                stuck = self.stuck()  # 사장님이 이미 막아 둔 자리는 빼고 봄 (그 뒤의 다른 수정까지 막히지 않게)
                if not stuck or not p.reachable([q for q in seats if q not in stuck] + mine, occupancy, AISLE / 2):
                    return 'aisle_too_narrow'
        return None

    def _walls(self):
        """실제로 부딪히는 것 (통로·비움 칸은 빼고): 카운터·쇼케이스·장비·가벽·방 안 벽. → (이름, 도형) 목록"""
        if getattr(self, "_hard_shapes", None) is None:
            import equipment as EQ
            fixed = {o["id"]: o for o in [*self.space["objects"], *self.seed["furniture"]] if o["type"] in FIXED}
            out = [Z.obj_poly(o) for o in fixed.values()] + list(PT.inner_walls(self.space))
            out += [Z.obj_poly(e) for e in EQ.place(self.space, self.seed)[0] if e.get("region") != "on_counter"]
            kitchen = self.space.get("kitchen") or {}
            out += [LineString([w["p1"], w["p2"]]).buffer(w["thickness"] / 2, cap_style=2) for w in kitchen.get("screens", [])]
            self._hard_shapes = unary_union(out)
            self._kitchen = Polygon(kitchen["polygon"]) if kitchen.get("polygon") else None
        return self._hard_shapes

    def touch(self, pieces):
        """pieces(새 자리의 가구들)가 실제로 벽·기둥·물건과 겹치는지만 봄 → None 또는 (사유, 문장 또는 None).
        통로·문 앞·의자 빼는 여유는 보지 않음 (12.14 혁준: 직접 옮기는 것은 사장님이 조정)."""
        ids = {f["id"] for f in pieces}
        hard = self._walls()
        for f in pieces:
            poly = _box(f)
            if not self.p.g.room.buffer(0.011).contains(poly):
                return "overlap_wall", None
            if any(poly.intersection(Z.column_poly(c)).area > 1e-4 for c in self.space["columns"]):
                return "blocked_by_column", None
            if f["type"] in LAYER:
                continue
            if self._kitchen is not None and poly.intersection(self._kitchen).area > R.OVERLAP_MIN:
                return "overlap_object", "주방 안이라 손님 가구를 둘 수 없어요."
            if poly.intersection(hard).area > R.OVERLAP_MIN:
                return "overlap_object", None
            for o in self.p.items:
                if o["id"] not in ids and o["type"] not in LAYER and poly.intersection(_box(o)).area > R.OVERLAP_MIN:
                    return "overlap_object", None
        return None

    def shifted(self, f, dx, dy):
        out = [copy.deepcopy(g) for g in self.group(f)]
        for g in out:
            g["center"][0], g["center"][1] = round(g["center"][0] + dx, 3), round(g["center"][1] + dy, 3)
        return out

    def turned(self, f, deg):
        """세트를 그 자리에서 deg 만큼 (위에서 봐 반시계 +) 돌림. 벽·가구에 닿으면 0.6 m 안에서 가장 가까운 빈자리로 비켜 놓음.
        → (가구들, 비켜난 거리) 또는 (사유, 문장)"""
        group = self.group(f)
        x0, y0, x1, y1 = unary_union([_box(g) for g in group]).bounds
        px, py = ((x0 + x1) / 2, (y0 + y1) / 2) if len(group) > 1 else f["center"][:2]
        out = [copy.deepcopy(g) for g in group]
        for g in out:
            q = turn_xy(Point(*g["center"][:2]), deg, origin=(px, py))
            g["center"][0], g["center"][1] = round(q.x, 3), round(q.y, 3)
            g["rot_z"] = round(((g.get("rot_z") or 0) + deg) % 360, 1)
        first = self.touch(out)
        if not first:
            return out, 0.0
        steps = [i * 0.05 for i in range(-12, 13)]
        for d, vx, vy in sorted((math.hypot(a, b), a, b) for a in steps for b in steps if 0 < math.hypot(a, b) <= 0.6):
            moved = copy.deepcopy(out)
            for g in moved:
                g["center"][0], g["center"][1] = round(g["center"][0] + vx, 3), round(g["center"][1] + vy, 3)
            if not self.touch(moved):
                return moved, d
        return first

    def swap_in(self, old, t):
        """old 하나를 빼고 그 자리에 t 를 놓음 (12.14 "바꾸기"). 안 맞으면 0.6 m 안에서 비켜서. 안 되면 되돌리고 사유."""
        p = self.p
        p.items.remove(old)
        p.counter[t] = max(p.counter.get(t, 0), self.revision * 1000)
        steps = [i * 0.1 for i in range(-6, 7)]
        near = sorted((math.hypot(a, b), a, b) for a in steps for b in steps if math.hypot(a, b) <= 0.6)
        first, turn = None, float(old.get("rot_z") or 0)
        for _, dx, dy in near:
            for rot in (turn, (turn + 90) % 360):
                f = p.make(t, old["center"][0] + dx, old["center"][1] + dy, rot)
                why = self.touch([f])
                if not why:
                    p.items.append(f)
                    self.rebuild()
                    return f
                p.counter[t] -= 1
                first = first or why
        p.items.append(old)
        self.rebuild()
        return first

    def put(self, pieces):
        new = {g["id"]: g for g in pieces}
        for g in self.p.items:
            if g["id"] in new:
                g["center"], g["rot_z"] = new[g["id"]]["center"], new[g["id"]].get("rot_z", 0)
        self.rebuild()

    def place_free(self, t, beside=None, doors=False):
        """통로를 막더라도 실제로 겹치지 않는 자리 (규칙을 지키는 자리가 없을 때, 또는 고른 가구 바로 옆을 말했을 때).
        문 앞은 다른 자리가 하나도 없을 때만 (doors=True, 알림이 같이 나감). 남은 자리 중 기존 규칙을 가장 덜 어기는 곳."""
        import safety
        p = self.p
        w, d, _ = SIZE[t]
        p.counter[t] = max(p.counter.get(t, 0), self.revision * 1000)
        near = self.find(beside) if beside else None
        near_poly = unary_union([_box(g) for g in self.group(near)]) if near else None
        hard = self._walls()
        avoid = np.zeros_like(p.g.entrance) if doors else p.g.entrance | self.primary_keep  # 주 출입구와 다른 문 앞, 쇼케이스 앞
        closed = unary_union([hard, *[Z.column_poly(c) for c in self.space["columns"]], *([self._kitchen] if self._kitchen is not None else [])])
        solids = unary_union([closed, *[_box(o) for o in p.items if o["type"] not in LAYER]])
        x0, y0, x1, y1 = p.g.room.bounds
        rows = []
        for rot, fw, fd in ((0, w, d), (90, d, w)):
            for x in np.arange(x0 + fw / 2 + 0.05, x1 - fw / 2, 0.15):
                for y in np.arange(y0 + fd / 2 + 0.05, y1 - fd / 2, 0.15):
                    poly = box(x - fw / 2, y - fd / 2, x + fw / 2, y + fd / 2)
                    if not p.g.room.contains(poly) or (p.g.raster([poly]) & avoid).any():
                        continue
                    gap = solids.distance(poly)
                    if gap < (0.1 if t != "seat_single" else 1e-6):
                        continue
                    away = near_poly.distance(poly) if near else -min(gap, 0.6)
                    if near and (poly.intersects(near_poly) or away > 1.5):
                        continue
                    same = near is None or round((near.get("rot_z") or 0) - rot) % 180 == 0
                    rows.append((round(abs(away - (0.05 if t == "seat_single" else 0.3)) if near else away, 2), not same, round(float(x), 3), round(float(y), 3), rot))
        rows.sort()
        base = safety.from_planner(self.seed, p)
        inspector, best = safety.Inspector(self.space, base), None
        tried = 0
        for away, _, x, y, rot in rows[:400]:
            if t == "seat_single" and near:  # 의자는 고른 가구를 바라보게
                dx, dy = near["center"][0] - x, near["center"][1] - y
                rot = (round(math.degrees(math.atan2(-dx, dy)) / 90) * 90) % 360
            f = p.make(t, x, y, rot)
            p.counter[t] -= 1
            if self.touch([f]):
                continue
            tried += 1
            bad = inspector.measure({**base, "furniture": base["furniture"] + [f],
                                     "seats": base["seats"] + [{"id": f"n{i}", "pos": q, "furniture": f["id"]} for i, q in enumerate(layout.seat_points(f))]})["penalty"]
            if best is None or bad < best[0]:
                best = (bad, f)
            if bad == 0 or tried >= 12:
                break
        if not best:
            return "no_space" if doors else self.place_free(t, beside, True)
        p.counter[t] += 1
        p.items.append(best[1])
        self.rebuild()
        return best[1]

    def stuck(self):
        """지금 배치에서 이미 걸어갈 수 없는 자리."""
        if self._stuck is None:
            p = self.p
            occ = p.furn | p.queue
            for o in p.items:
                pull = None if o["type"] in LAYER else p._pull_mask(o)
                if pull is not None:
                    occ |= pull
            self._stuck = [q for q in p.seats if not p.reachable([q], occ, AISLE / 2)]
        return self._stuck

    def find(self, fid):
        for f in self.p.items:
            if f["id"] == fid:
                return f
        return None

    SET_TYPES = ("sofa", "armchair", "bar_table", "seat_single", "bar_stool")

    def group(self, f):
        """같이 움직이는 한 세트 (12.09): 바 테이블+스툴, 라운지(암체어+낮은 탁자), 소파 세트, 벽 벤치+앞 상판+맞은편 의자.
        table_2·table_4 는 의자를 포함한 박스라 혼자. 세트 종류끼리 0.12 m 안에 붙은 것을 이어서 모음."""
        if f["type"] == "table_4":  # 긴 공용 테이블 = 붙은 4인 두 개 (12.09)
            fp = _box(f)
            return [f] + [o for o in self.p.items if o is not f and o["type"] == "table_4" and fp.distance(_box(o)) < 0.05]
        if f["type"] not in self.SET_TYPES:
            return [f]
        pool = [o for o in self.p.items if o["type"] in self.SET_TYPES]
        poly = {o["id"]: _box(o) for o in pool}
        out, todo = [f], [f]
        while todo:
            cur = todo.pop()
            for o in pool:
                low = min(cur["size"][2], o["size"][2]) <= 0.5 and "bar_table" in (cur["type"], o["type"])  # 낮은 탁자는 소파·암체어와 0.45 m 까지
                if o not in out and poly[cur["id"]].distance(poly[o["id"]]) < (0.45 if low else 0.12):
                    out.append(o)
                    todo.append(o)
        return out

    def _try(self, moves):
        """moves: [(가구, dx, dy)] 를 잠깐 옮겨 놓고 모두 규칙 검사 → 사유 또는 None (자리는 되돌림)."""
        old = [(f, f["center"][0], f["center"][1]) for f, _, _ in moves]
        for f, vx, vy in moves:
            f["center"][0], f["center"][1] = f["center"][0] + vx, f["center"][1] + vy
        sets = {}
        for f, _, _ in moves:
            sets[f["id"]] = {g["id"] for g in self.group(f)}
        why = None
        for f, _, _ in moves:
            why = self.check(f, (f["center"][0], f["center"][1]), ignore=sets[f["id"]])
            if why:
                break
        for f, x, y in old:
            f["center"][0], f["center"][1] = x, y
        return why

    def move_plan(self, f, dx, dy):
        """12.14 혁준: 고른 세트만 움직임 (옆 가구를 밀지 않음). 통로는 막아도 되고, 실제로 겹칠 때만 못 옮김.
        → 막은 (사유, 문장) 또는 None"""
        return self.touch(self.shifted(f, dx, dy))

    def shorter_move(self, f, dx, dy):
        """같은 방향으로 갈 수 있는 가장 먼 거리 (0.05 m 씩, 0.1 m 이상) → (dx, dy) 또는 None. 대안으로만 보여 줌."""
        L = math.hypot(dx, dy)
        for i in range(int(round(L / 0.05)) - 1, 1, -1):
            t = i * 0.05 / L
            if not self.move_plan(f, dx * t, dy * t):
                return round(dx * t, 3), round(dy * t, 3)
        return None

    def is_fixed(self, target):
        if target.startswith(("counter", "showcase", "column")):
            return True
        if any(e.get("id") == target for e in self.space.get("equipment", [])):  # 주방·바 장비 (ID 명세 v2.2 equipment)
            return True
        return any(o["id"] == target and o["type"] in FIXED for o in self.space["objects"])

    SPACED = ('table_2', 'table_4', 'sofa')  # 새로 더할 때 옆 가구와 R.SET_GAP 을 띄우는 좌석 세트

    def restore_seat(self, maximum):
        """방금 비운 좌석 세트를 현재 조건으로 재검사한다. 과거 배치를 강제하지 않는다."""
        for index in range(len(self.seat_reserve)-1,-1,-1):
            old = self.seat_reserve[index]
            count = len(layout.seat_points(old))
            if not 0 < count <= maximum:
                continue
            f = copy.deepcopy(old)
            kind = f['type']
            self.p.counter[kind] = max(self.p.counter.get(kind,0),self.revision*1000)
            f['id'] = self.p.new_id(kind)
            if f.get('model_source') != 'user':
                f['model'] = DEFAULT_MODEL[STYLE_LETTER[self.seed['style']]].get(kind, f.get('model'))
            if kind not in ('table_2','table_4'):
                tops=[o for o in self.p.items if o['type'] in ('table_2','table_4','bar_table')]
                if not any(_box(f).distance(_box(t)) <= .6 for t in tops):
                    continue
            furniture=[o for o in self.seed['furniture'] if o['type'] in FIXED]+self.p.items+[f]
            trial_cand={**self.seed,'furniture':furniture,
                'seats':[{'id':f's_{i}_{j}','pos':pt,'furniture':o['id']}
                         for i,o in enumerate(furniture) for j,pt in enumerate(layout.seat_points(o))]}
            trial=State(self.space,trial_cand)
            if trial.check(f) is not None:
                continue
            import safety
            if safety.Inspector(self.space,trial_cand).measure(trial_cand)['penalty']:
                continue
            # apply() keeps a reference to this Planner; preserve its identity.
            self.p.__dict__.update(trial.p.__dict__)
            self.base,self.parts=trial.base,trial.parts
            self.seat_reserve.pop(index)
            return f
        return None

    def fill_existing_lounge(self):
        """좌석 증가: 기존 낮은 탁자의 빈 암체어 자리부터 확인한다."""
        p = self.p
        aw, ad, _ = SIZE['armchair']
        for table in list(p.items):
            if table['type'] != 'bar_table' or table['size'][2] >= .85:
                continue
            tw, td = table['size'][:2]
            if abs(tw-td) > .1:
                continue  # 긴 소파 탁자와 바 테이블에는 임의로 암체어를 붙이지 않음
            angle = math.radians(table['rot_z'])
            offset = aw/2 + tw/2 + .05
            for side in (-1, 1):
                x = table['center'][0] + side*math.cos(angle)*offset
                y = table['center'][1] + side*math.sin(angle)*offset
                # 새 좌석이 과거 삭제한 좌석의 이름을 재사용하지 않게 한다.
                p.counter['armchair'] = max(p.counter.get('armchair',0), self.revision*1000)
                f = p.make('armchair', x, y, (table['rot_z']+side*90)%360)
                if self.check(f) is None and p.accept(f,aw,ad):
                    return f
                p.counter['armchair'] -= 1
        return None

    def place(self, t, near=None, wall=False):
        """안전한 빈자리를 끝까지 비교한다. 첫 후보가 실패해도 다음 후보로 간다."""
        import safety
        import metrics
        p = self.p
        region = None
        if near:
            gs = self.geoms.get(near) or []
            if not gs:
                return "out_of_zone"
            region = p.g.raster(gs)
        w, d, _ = SIZE[t]
        fixed = [f for f in self.seed['furniture'] if f['type'] in FIXED]

        def candidate(extra=()):
            furniture = fixed + p.items + list(extra)
            return {**self.seed, 'furniture': furniture,
                    'seats': [{'id': f's_{i}_{j}', 'pos': pt, 'furniture': f['id']}
                              for i, f in enumerate(furniture) for j, pt in enumerate(layout.seat_points(f))]}

        inspector = safety.Inspector(self.space, candidate())
        penalty = inspector.measure(candidate())['penalty']
        staff_before = metrics.staff_access(self.space, candidate())
        deadline = time.monotonic() + 8.0
        p.counter[t] = max(p.counter.get(t, 0), self.revision * 1000)
        options=[]
        for gap in (p.gap,0.0):
            saved_hard=p.g.hard
            if gap==0:
                p.g.hard=~p.g.inside | p.g.solid | self.primary_keep
            try:
                for rot, (fw, fd) in ((0, (w, d)), (90, (d, w))):
                    options.extend((j,i,rot,fw,fd,gap==0) for j,i in
                        layout.spread(p.candidates(fw,fd,gap,wall,region),30,extra=160))
            finally:p.g.hard=saved_hard
        # 점수순 표본이 놓치는 벽 가까운 자리도 25 cm 격자로 확인한다.
        # 전체 탐색 시간은 같은 8초 예산을 공유한다.
        options.extend((j,i,rot,w if rot==0 else d,d if rot==0 else w,True)
            for j in range(0,p.g.ny,5) for i in range(0,p.g.nx,5)
            if p.g.inside[j,i] and not p.g.solid[j,i] and not self.primary_keep[j,i]
            for rot in (0,90))
        others = [o for o in p.items if o['type'] not in LAYER and o['type'] != 'partition']
        visited=set()
        for j,i,rot,fw,fd,reroute in options:
            if (j,i,rot,reroute) in visited:continue
            visited.add((j,i,rot,reroute))
            if time.monotonic()>=deadline:return 'no_space'
            x,y=p.g.xy(j,i);f=p.make(t,x,y,rot);trial=candidate([f])
            saved_keep,saved_hard=p.g.keep,p.g.hard
            if reroute:
                # 이전에 그어 둔 길 한 줄은 바꿀 수 있다. 문·주문 줄은 계속 비운다.
                # 실제 주 통로 1.2·좌석/직원 통로 0.9·의자 여유는 아래에서 다시 잰다.
                p.g.keep=self.primary_keep
                p.g.hard=~p.g.inside | p.g.solid | p.g.keep
            try:
                valid = t not in self.SPACED or all(_box(f).distance(_box(o)) >= R.SET_GAP - 1e-6 for o in others)
                if valid:
                    valid = self.check(f) is None
                if valid:
                    valid = inspector.measure(trial)['penalty'] <= penalty
                if valid:
                    staff_after = metrics.staff_access(self.space, trial)
                    # 별도 주방이 생기기 전의 저장 장면은 기존 실패를 새 실패로 세지 않는다.
                    # 새 주방 안은 기존 상태와 관계없이 실제 직원 접근을 통과해야 한다.
                    valid = staff_after is not False or (staff_before is False and not self.space.get('kitchen'))
                if valid and p.accept(f, fw, fd):
                    return f
            finally:p.g.keep,p.g.hard=saved_keep,saved_hard
            p.counter[t]-=1
        if near:  # 그 구역은 안 되지만 다른 곳은 되는지 → out_of_zone
            for rot, (fw, fd) in ((0, (w, d)), (90, (d, w))):
                if p.candidates(fw, fd, p.gap, wall)[:1]:
                    return "out_of_zone"
        return "no_space"


MODS = json.loads((pathlib.Path(__file__).resolve().parents[1] / "assets" / "style_presets.json").read_text(encoding="utf-8"))["mods"]


def _apply_mods(st, mods, res, changed_ids, removed_ids):
    """12.10 스타일 정의표 5장 "가구 수 (C1)" 열. 색·재질·조명은 3D가 후보 mods로 읽음.
    더하는 가구는 모두 Planner 규칙(통로·문 앞·주문 줄)을 지킴. 자리가 있는 가구는 탁자와 함께(라운지·소파 세트·바 묶음)."""
    p, eff = st.p, []

    def add_one(t, near=None, wall=False):
        f = st.place(t, near, wall=wall)
        if isinstance(f, str) and near:
            f = st.place(t, None, wall=wall)
        if isinstance(f, str):
            return []
        changed_ids.add(f["id"])
        return [f["id"]]

    def add_set(*tries):
        for fn in tries:
            got = fn()
            if got:
                for f in got:
                    changed_ids.add(f["id"])
                return [f["id"] for f in got]
        return []

    def drop(t, keep):
        out = [f for f in p.items if f["type"] == t][keep:]
        for f in out:
            p.items.remove(f)
            removed_ids.add(f["id"])
        return [f["id"] for f in out]

    for m in mods:
        spec = MODS.get(m) or {}
        added, removed, miss = [], [], 0
        adds = spec.get("add") or {}
        for t, n in adds.items():
            if t == "bar_stool" or (t == "armchair" and "sofa" in adds):  # 스툴은 바 묶음에, 소파·암체어가 같이 오면 세트 하나
                continue
            for _ in range(n):
                if t in ("sofa", "armchair"):  # 혼자 놓인 자리 없음 (12.09): 탁자와 세트로
                    got = add_set(p.try_sofa_set, p.try_lounge)
                elif t == "bar_table":
                    got = add_set(p.try_bar)
                else:
                    got = add_one(t, "window" if t == "curtain" else None, wall=t in ("plant", "shelf", "curtain"))
                added += got
                miss += not got
                st.rebuild()
        for t, how in (spec.get("remove") or {}).items():
            if t in SIZE:
                removed += drop(t, 1 if how == "all_but_1" else 0)
        if spec.get("aisle_add_m"):
            res["notices"].append(f"{spec.get('name', m)}: 통로를 더 넓히려면 새로 배치해야 해서 이번에는 색·재질만 바꿨어요.")
        if miss:
            res["notices"].append(f"{spec.get('name', m)}: 자리가 부족해서 가구 {miss}개는 더하지 못했어요.")
        if added or removed:
            eff.append({"mod": m, **({"added": added} if added else {}), **({"removed": removed} if removed else {})})
    return eff


def _fail(res, op, reason, msg=None, **kw):
    res["failed"].append({**{k: v for k, v in op.items() if k != "op"}, "op": op["op"], **kw, "reason": reason,
                          "message": msg or _msg(reason)})


def apply(space, cand, ops, mods_furniture=True):
    space, cand = copy.deepcopy(space), copy.deepcopy(cand)
    st = State(space, cand)
    p = st.p
    res = {"status": "ok", "candidate_id": cand["candidate_id"], "base_version": cand["base_version"],
           "new_version": space["meta"]["version"], "applied": [], "failed": [], "alternatives": [], "changed": {}, "notices": []}
    seats0, aisle0 = cand["metrics"]["seats"], cand["metrics"]["min_aisle_m"]
    space_changed, cand_changed = False, False
    changed_ids, removed_ids = set(cand.get("changed_objects", [])), set(cand.get("removed_objects", []))

    for op in ops:
        k = op.get("op")
        tg = op.get("target")
        if k in ("move", "rotate", "remove", "resize", "replace") and tg and st.is_fixed(tg):
            _fail(res, op, "fixed_object", _fixed(st, tg))
            continue

        if k == "move":
            f = st.find(tg)
            if not f:
                _fail(res, op, "no_space")
                continue
            dx, dy = float(op.get("dx", 0)), float(op.get("dy", 0))
            why = st.move_plan(f, dx, dy)
            if why:
                _fail(res, op, *why)
                options = [st.shorter_move(f, dx, dy)]
                options += [v for v in ((-dx, -dy), (-dy, dx), (dy, -dx)) if not st.move_plan(f, *v)]  # 12.09: 반대쪽·옆
                for bx, by in [v for v in options if v][:2]:
                    res["alternatives"].append({"ops": [{"op": "move", "target": tg, "dx": bx + 0.0, "dy": by + 0.0}], "effect": {"seats": 0}})
                continue
            moved = st.shifted(f, dx, dy)
            changed_ids.update(g["id"] for g in moved)
            st.put(moved)
            res["applied"].append({"op": "move", "target": tg, "dx": dx, "dy": dy})
            cand_changed = True

        elif k == "rotate":  # 12.14 (공간 스키마 v1.19): deg 는 위에서 봐 반시계 +
            f = st.find(tg)
            if not f:
                _fail(res, op, "no_space")
                continue
            deg = float(op.get("deg", 90))
            got, extra = st.turned(f, deg)
            if isinstance(got, str):
                _fail(res, op, got, extra or "돌리면 벽이나 다른 가구에 닿아요. 넓은 쪽으로 옮긴 뒤 돌려 주세요.")
                continue
            changed_ids.update(g["id"] for g in got)
            st.put(got)
            res["applied"].append({"op": "rotate", "target": tg, "deg": deg})
            if extra:
                res["notices"].append(f"벽이나 옆 가구에 닿지 않게 {extra:.1f} m 비켜서 돌렸어요.")
            cand_changed = True

        elif k == "remove":
            f = st.find(tg)
            if not f:
                _fail(res, op, "no_space")
                continue
            for g in st.group(f):
                p.items.remove(g)
                removed_ids.add(g["id"])
                changed_ids.discard(g["id"])
            st.rebuild()
            res["applied"].append({"op": "remove", "target": tg})
            cand_changed = True

        elif k == "resize":
            f = st.find(tg)
            sc = op.get("scale")
            if not f:
                _fail(res, op, "no_space")
                continue
            if not FT.get(f["type"], {}).get("resizable"):
                _fail(res, op, "not_resizable")
                continue
            if f["type"] in ("table_2", "table_4") and sc not in TABLE_SCALES:
                _fail(res, op, "out_of_range", _oor("테이블 크기", 0))
                continue
            if sc not in SCALES:
                _fail(res, op, "out_of_range", _oor("테이블 크기", 0))
                continue
            size = [round(f["size"][0] * sc, 3), round(f["size"][1] * sc, 3), f["size"][2]]
            why = st.check(f, size=size)
            if why in ('overlap_object', 'aisle_too_narrow', 'entrance_blocked', 'overlap_wall') and sc > 1 and f['type'] in ('table_2', 'table_4'):
                import flex_resize
                plan = flex_resize.propose(st, cand, f, size)
                if plan:
                    p.items = plan['items']
                    changed_ids.update(plan['moved'])
                    f = st.find(tg)
                    why = None
                    res['notices'].append('탁자를 키우려고 고른 탁자 세트를 조금 옮겼어요.')
            if why:
                hit = st.touch([{**f, "size": size}])  # 통로만 좁아지는 것이면 사장님 뜻대로
                if hit:
                    _fail(res, op, *hit)
                    continue
            f["size"] = size
            if f.get("top_size"):
                f["top_size"] = [round(f["top_size"][0] * sc, 3), round(f["top_size"][1] * sc, 3)]
            changed_ids.add(f["id"])
            st.rebuild()
            res["applied"].append({"op": "resize", "target": tg, "scale": sc})
            cand_changed = True

        elif k == "replace":
            f = st.find(tg)
            new = LEGACY_IDS.get(op.get("with"), op.get("with"))
            if not f or new not in MODELS:
                _fail(res, op, "no_space")
                continue
            if f.get("model") == new:
                _fail(res, op, "same_model", _same("model"))
                continue
            f["model"] = new
            f["model_source"] = "user"
            changed_ids.add(f["id"])
            res["applied"].append({"op": "replace", "target": tg, "with": new})
            cand_changed = True

        elif k == "add":
            t, n, near = op.get("type"), int(op.get("count") or 1), op.get("near")
            if t not in SIZE:
                _fail(res, op, "no_space")
                continue
            model = op.get("model")  # 제품을 골라 추가 (12.14)
            if model and (not model.startswith(t + "_") or model not in MODELS | set(capabilities.PLANTS)):
                _fail(res, op, "no_space", "그 제품은 지금 목록에 없어요.")
                continue
            if op.get("instead"):  # 고른 가구를 다른 종류로 바꾸기: 빼고 그 자리에
                old = next((g for g in p.items if g["id"] == op["instead"]), None)
                got = st.swap_in(old, t) if old else ("no_space", None)
                if isinstance(got, tuple):
                    _fail(res, op, got[0], "이 자리에는 그 가구가 안 들어가요. 넓은 쪽으로 옮긴 뒤 바꿔 주세요.")
                    continue
                if model:
                    got["model"], got["model_source"] = model, "user"
                removed_ids.add(old["id"])
                changed_ids.discard(old["id"])
                changed_ids.add(got["id"])
                res["applied"] += [{"op": "remove", "target": old["id"]}, {"op": "add", "type": t, "new_ids": [got["id"]]}]
                cand_changed = True
                continue
            new_ids, why, free = [], None, False
            beside = near if near and st.find(near) else None  # 고른 가구 옆 (12.14)
            for _ in range(n):
                f = "no_space"
                if not free and not beside:
                    f = st.place(t, near, wall=t in ("sofa", "shelf", "plant"))
                if f == "no_space" and t in MODEL_TYPES:  # 통로를 지키는 자리가 없으면 겹치지 않는 자리에
                    free = True
                    f = st.place_free(t, beside)
                if isinstance(f, str):
                    why = f
                    break
                if model:
                    f["model"], f["model_source"] = model, "user"
                new_ids.append(f["id"])
                changed_ids.add(f["id"])
            if new_ids:
                res["applied"].append({"op": "add", "type": t, "new_ids": new_ids})
                cand_changed = True
            if why:
                _fail(res, op, why, count=n - len(new_ids))
                if why == "out_of_zone":  # 대안: 다른 곳에
                    res["alternatives"].append({"ops": [{"op": "add", "type": t, "count": n - len(new_ids), "near": "inner"}],
                                                "effect": {"seats": layout.SEATS.get(t, 0) * (n - len(new_ids))}})

        elif k == "set_seats":
            dl = op.get("delta", "+")
            want = SEAT_DEFAULT if dl == "+" else -SEAT_DEFAULT if dl == "-" else int(dl)
            before = len(p.seats)
            if want > 0:
                new_ids = []
                while len(p.seats) - before < want:
                    left = want - (len(p.seats) - before)
                    f = st.restore_seat(left)
                    if not isinstance(f,dict):
                        f = st.fill_existing_lounge()
                    if not isinstance(f,dict):
                        if left < 2:
                            break  # 남은 요청이 1석일 때 2인 세트를 넣어 요청량을 넘기지 않음
                        f = st.place("table_2")  # 기존 탁자에 자리가 없으면 탁자 포함 세트를 추가
                    if not isinstance(f, dict):
                        f = st.place("table_2", wall=True)
                    if not isinstance(f, dict):
                        break
                    new_ids.append(f["id"])
                    changed_ids.add(f["id"])
                got = len(p.seats) - before
                if got == 0 and want >= 2:  # 12.14: 줄 선 테이블이 홀을 막고 있으면 하나를 조금 옮긴 뒤 다시 찾음
                    import flex_seats
                    plan = flex_seats.open_hall(st, cand)
                    if plan:
                        old_items = p.items
                        p.items = plan['items']
                        st.rebuild()
                        while len(p.seats) - before + 2 <= want:
                            f = st.place("table_2")
                            if not isinstance(f, dict):
                                break
                            changed_ids.add(f["id"])
                        got = len(p.seats) - before
                        if got:
                            changed_ids.update(plan['moved'])
                            res['notices'].append(f"안쪽 자리로 가는 길을 열려고 {', '.join(plan['moved'])}을(를) 조금 옮겼어요.")
                        else:
                            p.items = old_items
                            st.rebuild()
            else:
                ent = st.geoms["entrance"][0].centroid if st.geoms.get("entrance") else None
                order = sorted([f for f in p.items if layout.seat_points(f)],
                               key=lambda f: -(math.dist(f["center"][:2], (ent.x, ent.y)) if ent else f["center"][1]))
                need = -want
                for f in order:  # 안쪽부터, 남은 수보다 큰 가구는 건너뜀
                    s = len(layout.seat_points(f))
                    if s <= need:
                        st.seat_reserve.append(copy.deepcopy(f))
                        p.items.remove(f)
                        removed_ids.add(f["id"])
                        need -= s
                    if need <= 0:
                        break
                st.rebuild()
                got = len(p.seats) - before
            if got == 0:
                direction = '늘릴' if want > 0 else '줄일'
                message = f'현재 배치에서 {abs(want)}석만 {direction} 구성을 찾지 못했어요.'
                reason = 'no_space'
                if abs(want) == 1:
                    alternate = {'op':'set_seats','delta':2 if want > 0 else -2}
                    probe = copy.deepcopy(cand)
                    probe['furniture']=[o for o in cand['furniture'] if o['type'] in FIXED]+copy.deepcopy(p.items)
                    probe['metrics']['seats']=len(p.seats)
                    probe['seat_reserve']=copy.deepcopy(st.seat_reserve)
                    ps,pc,pr=apply(space,probe,[alternate],mods_furniture=mods_furniture)
                    import safety
                    import metrics
                    if (pr['applied'] and pr['applied'][0].get('delta')==alternate['delta']
                            and not safety.Inspector(ps,pc).measure(pc)['penalty']
                            and metrics.staff_access(ps,pc) is not False):
                        reason='out_of_range'
                        action='늘리는' if want > 0 else '줄이는'
                        message=f'현재 좌석 구성에서는 1석만 바꾸기 어려워요. 2석씩 {action} 안을 선택할 수 있어요.'
                        res['alternatives'].append({'ops':[alternate],'effect':{'seats':alternate['delta']}})
                _fail(res, op, reason, message)
                continue
            res["applied"].append({"op": "set_seats", "delta": got})
            if abs(got) < abs(want):
                res["notices"].append(f"자리가 부족해서 {abs(got)}석만 {'늘렸어요' if want > 0 else '줄였어요'}.")
            cand_changed = True

        elif k == "set_style":
            val = op.get("value")
            val = LEGACY_STYLE.get(val, val)
            if val:
                if val == cand["style"]:
                    _fail(res, op, "same_model", _same("style"))
                    continue
                letter = STYLE_LETTER[val]
                cand["style"] = val
                for f in p.items:
                    m = DEFAULT_MODEL[letter].get(f["type"])
                    if m:
                        f["model"], f["color"] = m, None
                        f.pop("model_source", None)
                        changed_ids.add(f["id"])

            if "mods" in op:
                cand["mods"] = list(dict.fromkeys(op["mods"]))
            elif val:
                cand["mods"] = []
            eff = _apply_mods(st, op.get("mods") or [], res, changed_ids, removed_ids) if mods_furniture else None
            res["applied"].append({"op": "set_style", **({"value": val} if val else {}), **({"mods": op["mods"]} if op.get("mods") else {}),
                                   **({"mods_effects": eff} if eff else {})})
            st.rebuild()
            cand_changed = True

        elif k == "set_color":
            if tg in ("floor", "wall", "ceiling"):
                space["surfaces"][f"{tg}_color"] = op["value"]
                space["surfaces"][f"{tg}_color_source"] = "user"
                space_changed = True
            else:
                f = st.find(tg)
                if not f:
                    _fail(res, op, *(("fixed_object", _fixed(st, tg)) if tg and st.is_fixed(tg) else ("no_space",)))
                    continue
                f["color"] = op["value"]
                changed_ids.add(f["id"])
                cand_changed = True
            res["applied"].append({"op": "set_color", "target": tg, "value": op["value"]})

        elif k == "set_material":
            v = op.get("value")
            if tg == "wall":
                if v == "wall_glass":
                    _fail(res, op, "material_not_allowed")
                    continue
                for w in space["walls"]:
                    if w.get("material") != "wall_glass":
                        w["material"] = v
                        w["material_source"] = "user"
            else:
                space["surfaces"][tg] = v
                space["surfaces"][f"{tg}_source"] = "user"
            space_changed = True
            res["applied"].append({"op": "set_material", "target": tg, "value": v})

        elif k == "set_light":
            lv = op.get("level")
            key, step, idx = {"brighter": ("brightness", 1, 0), "dimmer": ("brightness", -1, 1),
                              "warmer": ("warmth", 1, 2), "cooler": ("warmth", -1, 3)}[lv]
            li = space.setdefault("lighting", {"brightness": 0, "warmth": 0})
            if not LIGHT_MIN <= li[key] + step <= LIGHT_MAX:
                _fail(res, op, "out_of_range", _oor("조명", idx))
                continue
            li[key] += step
            space_changed = True
            res["applied"].append({"op": "set_light", "level": lv, key: [li[key] - step, li[key]]})

        elif k == "set_zone_target":
            zone, lv = op.get("zone"), op.get("level")
            seats = [q for q in cand["seats"] if q.get("area_type") == zone]
            if not cand.get("speakers"):
                _fail(res, op, "no_speaker")
                continue
            if not seats:
                _fail(res, op, "no_zone_seats")
                continue
            cx = sum(q["pos"][0] for q in seats) / len(seats)
            cy = sum(q["pos"][1] for q in seats) / len(seats)
            spk = min(cand["speakers"], key=lambda s: math.dist(s["pos"][:2], (cx, cy)))
            d = -GAIN_STEP if lv == "quieter" else GAIN_STEP
            g0 = spk.get("gain_db", 0)
            if not GAIN_MIN <= g0 + d <= GAIN_MAX:
                _fail(res, op, "out_of_range", _oor("구역 음악", 0 if lv == "quieter" else 1))
                continue
            spk["gain_db"] = g0 + d
            res["applied"].append({"op": "set_zone_target", "zone": zone, "level": lv, "speaker_id": spk["id"], "gain_db": [g0, g0 + d]})
            res["notices"].append("다른 자리 음악도 함께 작아져요." if lv == "quieter" else "다른 자리 음악도 함께 커져요.")
            cand_changed = True
        else:
            continue

    # 후보 다시 쓰기
    if space_changed:
        space["meta"]["version"] += 1
        cand["base_version"] = space["meta"]["version"]
        cand_changed = True
    if cand_changed:
        if st.seat_reserve or 'seat_reserve' in cand:
            cand['seat_reserve'] = st.seat_reserve[-30:]
        fixed = [f for f in cand["furniture"] if f["type"] in FIXED]
        cand["furniture"] = fixed + p.items
        seats = []
        for f in p.items:
            for pt in layout.seat_points(f):
                zone = Z.zone_of(pt, space["zones"])
                seats.append({"id": f"s_{len(seats) + 1:02d}", "pos": [pt[0], pt[1]], "zone": zone,
                              "area_type": layout.area_type(f, zone), "furniture": f["id"], "seat_type": f["type"]})
        cand["seats"] = seats
        cand["metrics"] = {"seats": len(seats), "min_aisle_m": p.min_aisle()}
        import metrics as M
        cand["metrics"].update(M.measure(space, cand))
        cand["changed_objects"] = sorted(changed_ids & {f["id"] for f in p.items})
        cand["removed_objects"] = sorted(removed_ids & {o["id"] for o in space["objects"]})  # 공간 JSON에 있던 물체만
        cand["revision"] = cand.get("revision", 1) + 1
    res["new_version"] = space["meta"]["version"]
    res["new_revision"] = cand.get("revision", 1)
    res["changed"] = {"seats": [seats0, cand["metrics"]["seats"]], "min_aisle_m": [aisle0, cand["metrics"]["min_aisle_m"]]}
    res["status"] = "failed" if not res["applied"] else ("partial" if res["failed"] else "ok")
    return space, cand, res


LEGACY_IDS = IDS.get("legacy_ids", {}).get("models", {}) if isinstance(IDS.get("legacy_ids"), dict) else {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("space")
    ap.add_argument("cand")
    ap.add_argument("ops")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rd = lambda q: json.loads(pathlib.Path(q).read_text(encoding="utf-8"))
    ops = rd(a.ops)
    ops = ops.get("ops", ops) if isinstance(ops, dict) else ops
    sp, c, r = apply(rd(a.space), rd(a.cand), ops)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for n, v in (("space.json", sp), (f"candidate_{c['candidate_id']}.json", c), (f"exec_result_{c['candidate_id']}.json", r)):
        (out / n).write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")
    print(r["status"], "적용", len(r["applied"]), "실패", len(r["failed"]), "좌석", r["changed"]["seats"], "revision", r["new_revision"])


if __name__ == "__main__":
    main()
