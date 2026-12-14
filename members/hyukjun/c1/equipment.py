"""카페 바·주방 장비 놓기 (12.08 혁준: 정수기·제빙기·냉장고 등 주방 장비를 고려).

- 백바: 카운터 뒤 바리스타 통로 0.9 m 뒤 벽쪽 줄 (깊이 0.65). 머신 쪽 끝부터
  테이블 냉장고(우유, 머신 한 걸음 안) → 제빙기 → 바 싱크 → 정수기·온수기 → 블렌더 순서.
  카운터 뒤가 0.9 + 0.65 m 보다 좁으면 백바 없음: 테이블 냉장고는 카운터 아래(안 보임), 나머지는 주방으로.
- 주방: 가벽 안. 우선순위 순서로 벽을 따라 놓음. 문 앞 0.9 m 는 비우고, 장비 앞 0.8 m 도 비움.
  못 놓은 장비는 메모 (점검: 주방이 좁음).
목록·크기는 spec.EQUIP. 손님 가구 배치(C1 격자)와는 따로 (이미 손님 자리에서 빠진 곳에만 놓음).
결과는 3D 보기용 (viewer/equip3d.js). 배치 후보 스키마에는 아직 없음.
"""
import math
import copy
import json
from functools import lru_cache

from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

import partition as PT
import zones as Z
from spec import BACKBAR_D, BARISTA_AISLE, EQUIP, EQUIP_FRONT, KITCHEN_WALLS
from rules import DOOR_FRONT, DOOR_SIDE, ENTRANCE_DEPTH, ENTRANCE_SIDE, STAFF_ENTRY

STEP = 0.05


def _rect(p0, u, n, w, d):
    """벽 위 점 p0 에서 벽 방향 u 로 w, 안쪽 n 으로 d 인 사각형."""
    a = p0
    b = (p0[0] + u[0] * w, p0[1] + u[1] * w)
    c = (b[0] + n[0] * d, b[1] + n[1] * d)
    e = (a[0] + n[0] * d, a[1] + n[1] * d)
    return Polygon([a, b, c, e])


def _rot(n):
    return round(math.degrees(math.atan2(-n[0], n[1])), 1) % 360


def _item(kind, name, poly, n, w, d, h, region):
    c = poly.centroid
    return {"kind": kind, "name": name, "center": [round(c.x, 3), round(c.y, 3), round(h / 2, 3)],
            "size": [w, d, h], "rot_z": _rot(n), "region": region}


def _edges(poly):
    pts = list(poly.exterior.coords)
    if Polygon(pts).exterior.is_ccw is False:
        pts = pts[::-1]
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        L = math.hypot(x2 - x1, y2 - y1)
        if L < 0.4:
            continue
        u = ((x2 - x1) / L, (y2 - y1) / L)
        yield (x1, y1), u, (-u[1], u[0]), L  # ccw → 왼쪽이 안쪽


def fill_region(region, items, avoid, far_from=None, front=EQUIP_FRONT, wfar=1.0):
    """region(다각형) 벽을 따라 items[(kind, name, w, d, h)] 를 차례로 놓음. avoid = 비울 도형들."""
    placed, used, strips, left = [], list(avoid), [], []
    inner = region.buffer(0.01)
    for kind, name, w, d, h in items:
        best = None
        for p0, u, n, L in _edges(region):
            for k in range(int((L - w) / STEP) + 1):
                s = k * STEP
                q = (p0[0] + u[0] * s, p0[1] + u[1] * s)
                body = _rect(q, u, n, w, d)
                if not inner.contains(body):
                    continue
                fr = _rect((q[0] + n[0] * d, q[1] + n[1] * d), u, n, w, front)
                if any(body.intersects(g) for g in used) or not inner.contains(fr):
                    continue
                # 다른 장비 앞 공간은 40% 까지만 가림 (ㄱ자 모서리)
                if any(body.intersection(g).area > 0.4 * g.area for g in strips):
                    continue
                if any(fr.intersection(g).area > 0.4 * fr.area for g in placed_bodies(placed)):
                    continue
                # 점수: 문에서 멀수록, 이미 놓은 장비·모서리에 붙을수록
                far = body.centroid.distance(far_from) if far_from is not None else 0
                touch = min([body.distance(g) for g in placed_bodies(placed)] + [min(s, L - w - s)])
                sc = wfar * far - 3.0 * touch
                if best is None or sc > best[0]:
                    best = (sc, body, fr, n, u)
        if best is None:
            left.append(name)
            continue
        _, body, fr, n, _u = best
        placed.append(_item(kind, name, body, n, w, d, h, "kitchen"))
        placed[-1]["_body"] = body
        used.append(body)
        strips.append(fr)  # 앞 공간: 다른 장비가 40% 넘게 가리면 안 됨 (모서리 ㄱ자는 됨)
    for p in placed:
        p.pop("_body", None)
    return placed, left


OPEN_PR4_AREA = 80.0   # 이보다 작은 매장은 예비 선반(우선순위 4)은 빼고 놓음
STAFF_AISLE = STAFF_ENTRY


def _staff_route(space, room, solid):
    """Exact polygon clearance gate, independent from the audit's grid calculation."""
    counter = next(o for o in space['objects'] if o['type'] == 'counter')
    c, _, front, _, depth = PT.counter_frame(counter, room)
    target = Point(c[0] - front[0] * (depth / 2 + BARISTA_AISLE / 2),
                   c[1] - front[1] * (depth / 2 + BARISTA_AISLE / 2))
    # Leave a grid-cell margin so a mathematically exact 0.9 m gap is not lost
    # when the separate 5 cm checker rasterizes furniture and walls.
    free = room.difference(unary_union(solid)).buffer(-(STAFF_AISLE + .05) / 2)
    entrance = unary_union(Z.zone_geoms(space).get('entrance', []))
    return any(p.distance(target) <= .051 and p.intersects(entrance)
               for p in getattr(free, 'geoms', [free]) if p.geom_type == 'Polygon')


def open_line(space, room, todo, fronts, existing=()):
    """12.11: 창고 벽 없이, 카운터 작업 구역에서 끊기지 않게 이어서 실내 벽을 따라 장비를 한 줄로 놓음.
    문 앞·유리 전면·고정 물체·작업 구역은 피하고, 장비 앞 STAFF_AISLE 는 비움(좌석 금지: bodies())."""
    _, blocked, _ = PT.plan(space)
    zone = unary_union(blocked) if blocked else None
    if zone is None or zone.is_empty:
        return [], [m[1] for m in todo]
    walls = {w["id"]: w for w in space["walls"]}
    fixed = [Z.obj_poly(o) for o in space["objects"]]
    fixed += [Z.column_poly(c) for c in space.get("columns", [])]
    fixed += [Z.obj_poly(e) for e in existing if e['region'] not in ('on_counter', 'under_counter')
              and e['kind'] != 'wall_shelf']
    hard = list(fixed)
    for op in space["openings"]:  # 유리 전면·창 앞에는 장비를 세우지 않음
        if op.get("type") in ("glass_front", "window") and op["wall"] in walls:
            hard.append(Z.wall_band(walls[op["wall"]], 0.3, op["offset"] - op["w"] / 2, op["offset"] + op["w"] / 2))
    soft = list(fronts)  # 문 앞: 장비 몸통도 통로도 들어가면 안 됨
    inner = room.buffer(0.01)
    placed, bodies, aisles, left = [], [], [], []
    pending = list(todo)
    while pending:
        for kind, name, w, d, h, region, pr in pending:
            best = None
            cluster = [zone] + bodies
            for p0, u, n, L in _edges(room):
                for k in range(int((L - w) / STEP) + 1):
                    s = k * STEP
                    q = (p0[0] + u[0] * s, p0[1] + u[1] * s)
                    body = _rect(q, u, n, w, d)
                    if not inner.contains(body) or min(body.distance(g) for g in cluster) > 0.05:
                        continue  # 작업 구역·앞 장비에 붙어 있어야 함 (가운데 따로 떨어진 창고 금지)
                    if body.intersection(zone).area > 0.08 * w or any(body.intersection(g).area > 0.01 for g in hard + soft + bodies + aisles):
                        continue  # 작업 구역 끝에 10 cm 까지 걸치는 건 됨
                    fr = _rect((q[0] + n[0] * d, q[1] + n[1] * d), u, n, w, STAFF_AISLE)
                    if not inner.contains(fr) or any(fr.intersection(g).area > 0.01 for g in hard + soft + bodies):
                        continue
                    if not _staff_route(space, room, fixed + bodies + [body]):
                        continue
                    # 카운터 가까이부터, 앞 통로를 작업 구역과 같이 쓰는 자리 우선 (모서리에서 통로를 막지 않게)
                    sc = -body.centroid.distance(zone.centroid) + 2.0 * fr.intersection(zone).area / w
                    if aisles and sum(fr.intersection(g).area for g in aisles) <= 1e-6:
                        sc -= 1.5
                    if best is None or sc > best[0]:
                        # Explicit equipment avoids recursive place().
                        import metrics
                        trial = _item(kind, name, body, n, w, d, h, 'open_kitchen')
                        if not metrics.staff_access(space, {'furniture': space['objects']},
                                                    equipment_override=list(existing) + placed + [trial]):
                            continue
                        best = (sc, body, fr, n)
            if best is None:
                continue
            _, body, fr, n = best
            it = _item(kind, name, body, n, w, d, h, "open_kitchen")
            it["aisle"] = [[round(x, 3), round(y, 3)] for x, y in list(fr.exterior.coords)[:-1]]
            placed.append(it)
            bodies.append(body)
            aisles.append(fr)
            pending.remove((kind, name, w, d, h, region, pr))
            break
        else:
            left.extend(item[1] for item in pending)
            break
    return placed, left


def bodies(equipment):
    """배치·검사용 장애물: 바닥에 서는 장비 몸통 + 열린 장비 줄 앞 직원 통로."""
    out = []
    for e in equipment:
        if e["region"] in ("on_counter", "under_counter") or e["kind"] == "wall_shelf":
            continue
        out.append(Z.obj_poly(e))
        if e.get("aisle"):
            out.append(Polygon(e["aisle"]))
    return out


def placed_bodies(placed):
    return [p["_body"] for p in placed if "_body" in p]


def kitchens(space, partitions, counter_pt):
    """가벽으로 막힌 주방 다각형들 (카운터가 없는 쪽 조각)."""
    room = Z.room_poly(space)
    if not partitions:
        return []
    walls = unary_union([LineString([w["p1"], w["p2"]]).buffer(w["thickness"] / 2 + 0.005, cap_style="square") for w in partitions])
    pieces = room.difference(walls)
    pieces = list(getattr(pieces, "geoms", [pieces]))
    out = [g for g in pieces if not g.contains(Point(counter_pt)) and g.area < 0.5 * room.area]
    return out


def doors(partitions):
    out = []
    for w in partitions:
        if not w.get("door"):
            continue
        (x1, y1), (x2, y2) = w["p1"], w["p2"]
        L = math.hypot(x2 - x1, y2 - y1)
        t = w["door"]["offset"] / L
        out.append(Point(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t))
    return out


def place(space, cand):
    """Cache geometry by input, return independent mutable results to callers."""
    key = json.dumps({'space': space, 'parts': cand.get('partitions') or []}, sort_keys=True)
    return copy.deepcopy(_cached_place(key))


@lru_cache(maxsize=64)
def _cached_place(key):
    value = json.loads(key)
    return _place(value['space'], {'partitions': value['parts']})


def _place(space, cand):
    """→ (장비 목록, 메모). 카운터 하나 기준 (여러 개면 첫 카운터)."""
    if space.get('kitchen'):
        import kitchen_space
        return kitchen_space.equipment(space)
    room = Z.room_poly(space)
    notes = []
    counters = [o for o in space["objects"] if o["type"] == "counter"]
    if not counters:
        return [], ["카운터 없음 → 장비 없음"]
    o = counters[0]
    c, u, f, L, D = PT.counter_frame(o, room)
    b = (-f[0], -f[1])
    parts = cand.get("partitions") or []
    kits = kitchens(space, parts, c)
    dpts = doors(parts)
    # 머신 쪽 끝 = 주방 반대쪽 (3D backhouse.js 와 같은 규칙: 포스가 주방 쪽)
    sgn = 1
    if kits:
        k = kits[0].centroid
        sgn = 1 if (k.x - c[0]) * u[0] + (k.y - c[1]) * u[1] >= 0 else -1
    machine_end = -sgn
    out = []
    fronts = []  # 모든 문 앞 (입구 1.5 m, 다른 문 0.9 m)
    walls = {w["id"]: w for w in space["walls"]}
    for op in space["openings"]:
        if op.get("type") == "door":
            side = ENTRANCE_SIDE if op.get('is_entrance') else DOOR_SIDE
            fronts.append(Z.wall_band(walls[op["wall"]], ENTRANCE_DEPTH if op.get("is_entrance") else DOOR_FRONT,
                                     op["offset"] - op["w"] / 2 - side, op["offset"] + op["w"] / 2 + side))
    bar_items = [e for e in EQUIP if e[5] == "bar"]
    kit_items = [e for e in EQUIP if e[5] == "kitchen"]
    if not KITCHEN_WALLS:  # 12.09 혁준: 창고(가벽 방) 없음. 12.11 혁준: 장비를 없애라는 게 아님 → 열린 작업 구역 벽 줄 (open_line)
        bar_items = bar_items + [("drink_fridge", "음료 냉장고 (유리문)", 0.75, 0.65, 1.9, "bar", 2)]
    span = L / 2 + (0.3 if not KITCHEN_WALLS else 0.0)  # 백바는 카운터 양끝 0.3 m 까지

    # 1) 백바: 카운터 뒷면에서 b 방향으로 벽(또는 주방 벽)까지
    back_c = (c[0] + b[0] * D / 2, c[1] + b[1] * D / 2)
    reach = PT.ray(room, back_c, b)
    for w in parts:
        hit = LineString([back_c, (back_c[0] + b[0] * 20, back_c[1] + b[1] * 20)]).intersection(
            LineString([w["p1"], w["p2"]]).buffer(w["thickness"] / 2))
        if not hit.is_empty:
            reach = min(reach, Point(back_c).distance(hit))
    moved = []
    if reach >= BARISTA_AISLE + BACKBAR_D - 1e-6:
        # 백바 줄: 벽에 붙임, 카운터 길이만큼 (머신 끝에서 시작)
        x = -machine_end * (-L / 2)  # 머신 끝 lx
        x = machine_end * L / 2
        lx = x
        x = machine_end * span
        lx = x
        for kind, name, w, d, h, _, pr in bar_items:
            l0 = lx - machine_end * w  # 머신 끝에서 안쪽으로
            if min(lx, l0) < -span - 1e-6 or max(lx, l0) > span + 1e-6:
                moved.append((kind, name, w, d, h, "kitchen", pr + 1))
                continue
            mid = (lx + l0) / 2
            dist = reach - d / 2
            px = c[0] + u[0] * mid + b[0] * (D / 2 + dist)
            py = c[1] + u[1] * mid + b[1] * (D / 2 + dist)
            body = Z.obj_poly({"center": [px, py], "size": [w, d], "rot_z": _rot(f)})
            if any(body.intersection(q).area > 0.02 for q in fronts):  # 12.09: 문 앞이면 건너뜀
                moved.append((kind, name, w, d, h, "kitchen", pr + 1))
                lx = l0
                continue
            out.append({"kind": kind, "name": name, "center": [round(px, 3), round(py, 3), round(h / 2, 3)],
                        "size": [w, d, h], "rot_z": _rot(f), "region": "bar"})
            lx = l0
        # 백바 위 벽 선반 (컵·원두)
        mid = 0.0
        out.append({"kind": "wall_shelf", "name": "벽 선반", "center": [round(c[0] + b[0] * (D / 2 + reach - 0.15), 3),
                    round(c[1] + b[1] * (D / 2 + reach - 0.15), 3), 1.6], "size": [round(min(L, 2.4), 3), 0.3, 0.6],
                    "rot_z": _rot(f), "region": "bar"})
        # 백바에 못 들어간 정수기·블렌더는 카운터 위 (손님 반대쪽 끝)
        top = o["center"][2] + o["size"][2] / 2
        k = 0
        for kind, name, w, d, h, _, pr in [m for m in moved if m[0] in ("water_station", "blender_station")]:
            mid = -machine_end * (L / 2 - 0.25 - k * 0.4)
            px, py = c[0] + u[0] * mid + b[0] * 0.1, c[1] + u[1] * mid + b[1] * 0.1
            out.append({"kind": kind, "name": name + " (카운터 위)", "center": [round(px, 3), round(py, 3), round(top + 0.25, 3)],
                        "size": [0.3 if kind == "water_station" else 0.35, 0.35, 0.5], "rot_z": _rot(b), "region": "on_counter"})
            k += 1
        # 12.10 (#96·#97): 뚜껑 있는 쓰레기통은 카운터 아래 머신 반대쪽 끝 (별표14 8.가.2)다) 폐기물 용기)
        mid = -machine_end * (L / 2 - 0.3)
        out.append({"kind": "waste_bin", "name": "뚜껑 쓰레기통 (카운터 아래)", "center": [round(c[0] + u[0] * mid, 3), round(c[1] + u[1] * mid, 3), 0.35],
                    "size": [0.4, round(D - 0.05, 3), 0.7], "rot_z": _rot(b), "region": "under_counter"})
        left = [m[1] for m in moved if m[0] not in ("water_station", "blender_station")]
        notes.append(f"백바 {len([q for q in out if q['region'] == 'bar']) - 1}개 (카운터 뒤 {reach:.2f} m)"
                     + (f", 못 놓음: {', '.join(left)}" if left else ""))
    else:
        # 백바 자리 없음 → 카운터 아래(바리스타 쪽에서 문을 엶): 머신 끝부터 테이블 냉장고 → 제빙기 → 싱크,
        # 정수기·블렌더는 카운터 위 끝. 카운터 길이가 모자라면 주방으로
        lx, under = machine_end * L / 2, []
        for kind, name, w, d, h, _, pr in bar_items:
            if kind in ("water_station", "blender_station"):
                continue
            l0 = lx - machine_end * w
            if min(lx, l0) < -L / 2 - 1e-6 or max(lx, l0) > L / 2 + 1e-6:
                moved.append((kind, name, w, d, h, "kitchen", pr))
                continue
            mid = (lx + l0) / 2
            px, py = c[0] + u[0] * mid, c[1] + u[1] * mid
            out.append({"kind": kind, "name": name + " (카운터 아래)", "center": [round(px, 3), round(py, 3), round(h / 2, 3)],
                        "size": [w, round(D - 0.05, 3), h], "rot_z": _rot(b), "region": "under_counter"})
            under.append(name)
            lx = l0
        top = o["center"][2] + o["size"][2] / 2
        for k, (kind, name, w) in enumerate((("water_station", "정수기 + 온수기", 0.3), ("blender_station", "블렌더 2대", 0.35))):
            mid = -machine_end * (L / 2 - 0.25 - k * 0.4) if L > 2.0 else None
            if mid is None:
                continue
            px, py = c[0] + u[0] * mid + b[0] * 0.1, c[1] + u[1] * mid + b[1] * 0.1
            out.append({"kind": kind, "name": name + " (카운터 위)", "center": [round(px, 3), round(py, 3), round(top + 0.25, 3)],
                        "size": [w, 0.35, 0.5], "rot_z": _rot(b), "region": "on_counter"})
        notes.append(f"카운터 뒤 {reach:.2f} m → 백바 없음: 카운터 아래 {len(under)}개, 정수기·블렌더는 카운터 위"
                     + (f", 주방으로: {', '.join(m[1] for m in moved)}" if moved else ""))

    # 2) 주방
    if not KITCHEN_WALLS:
        todo = sorted([m for m in moved if m[0] not in ("water_station", "blender_station")] + kit_items,
                      key=lambda e: (0 if e[0] == 'hand_sink' else e[6], -e[2] * e[3]))
        if any(e[0] == "sink_2" for e in todo):  # 2조 싱크가 있으면 바 싱크는 따로 두지 않음
            todo = [m for m in todo if m[0] != "bar_sink"]
        if room.area < OPEN_PR4_AREA:
            todo = [m for m in todo if m[6] < 4]
        got, left = open_line(space, room, todo, fronts, existing=out)
        out += got
        notes.append(f"창고 없음 → 작업 구역에 이어 벽을 따라 장비 {len(got)}개 (앞 {STAFF_AISLE} m 직원 통로)"
                     + (f", 자리 없어 못 놓음: {', '.join(left)}" if left else ""))
        return out, notes
    if not kits:
        if moved or kit_items:
            notes.append("주방 벽 없음 → 주방 장비를 놓지 않음 (C1 메모, 점검은 사장님 답 기준)")
        return out, notes
    if any(e[0] == "sink_2" for e in kit_items):  # 주방에 2조 싱크가 있으면 바 싱크는 따로 두지 않음
        moved = [m for m in moved if m[0] != "bar_sink"]
    todo = sorted(kit_items + moved, key=lambda e: e[6])
    kit = max(kits, key=lambda g: g.area)
    door = dpts[0] if dpts else None
    got, left, sc, tried = best_kitchen(kit, todo, door)
    out += got
    notes.append(f"주방 {kit.area:.1f}㎡: 놓는 순서 {tried}가지 중 동선 점수 {sc:.1f}, 장비 {len(got)}개"
                 + (f", 못 놓음: {', '.join(left)}" if left else ""))
    return out, notes


# ---------------------------------------------------------------- 주방 동선 최적화
# 원칙 (업소용 주방 설계 가이드): 입고 → 보관 → 준비 → 조리 → 세척이 한 방향으로 겹치지 않게.
# 냉장고–싱크–작업대 삼각 동선(너무 멀지도 가깝지도 않게), 세척(싱크·식기세척기)은 퇴식구(문) 쪽,
# 퇴식구 바로 옆 작업대는 피함, 오븐은 냉장고·냉동고 옆에 두지 않음(열). 점수 숫자는 조정 가능.
STAGE = {"fridge_4door": "store", "freezer": "store", "storage_shelf": "store", "work_oven": "prep",
         "sink_2": "wash", "dishwasher": "wash", "ice_maker": "bar", "bar_sink": "wash", "water_station": "bar",
         "blender_station": "bar"}
TRIES = 40


def flow_score(items, door):
    pos = {}
    for it in items:
        pos.setdefault(it["kind"], []).append(Point(it["center"][:2]))
    d = lambda a, b: min(p.distance(q) for p in pos[a] for q in pos[b]) if a in pos and b in pos else None
    s = 0.0
    if door is not None:
        for k in ("sink_2", "dishwasher"):  # 세척은 문 쪽
            if k in pos:
                s -= 0.8 * min(p.distance(door) for p in pos[k])
        if "storage_shelf" in pos:  # 입고 → 창고 선반 가까이
            s -= 0.4 * min(p.distance(door) for p in pos["storage_shelf"])
        if "work_oven" in pos and min(p.distance(door) for p in pos["work_oven"]) < 1.2:
            s -= 2.0  # 퇴식구 옆 작업대
    x = d("sink_2", "dishwasher")
    if x is not None:
        s -= 1.5 * max(0.0, x - 0.65)  # 싱크 옆에 식기세척기
    tri = [d("fridge_4door", "sink_2"), d("sink_2", "work_oven"), d("work_oven", "fridge_4door")]
    if all(t is not None for t in tri):
        per = sum(tri)
        s -= 0.5 * (max(0.0, per - 6.0) + max(0.0, 2.5 - per))  # 삼각 동선 2.5–6 m
    for k in ("fridge_4door", "freezer"):
        x = d("work_oven", k)
        if x is not None and x < 1.0:
            s -= 1.5  # 오븐 옆 냉장고
    return s


def best_kitchen(kit, todo, door):
    import random
    rng = random.Random(0)
    avoid = [door.buffer(0.6)] if door is not None else []  # 문 안쪽 0.6 m 비움
    base = [(k, n, w, d, h) for k, n, w, d, h, _, _ in todo]
    pri = {n: pr for _, n, _, _, _, _, pr in todo}
    orders = [base]
    for _ in range(TRIES - 1):  # 우선순위 묶음 안에서 순서를 섞음 (꼭 필요한 장비가 먼저 자리 잡게)
        groups = {}
        for e in base:
            groups.setdefault(pri[e[1]], []).append(e)
        o = []
        for key in sorted(groups):
            grp = groups[key][:]
            rng.shuffle(grp)
            o += grp
        orders.append(o)
    best = None
    for i, o in enumerate(orders):
        got, left = fill_region(kit, o, avoid, door, wfar=(1.0, 0.3, 0.0)[i % 3])  # 문에서 멀리 / 모서리부터 붙이기
        miss = sum(5.0 if pri[n] == 1 else 1.0 for n in left)
        sc = flow_score(got, door) - miss
        if best is None or sc > best[2]:
            best = (got, left, sc)
    return best[0], best[1], best[2], len(orders)
