"""주방 벽 (공간 스키마 v1.9 배치 후보 partitions[]).

카운터 뒤(바리스타 쪽)가 넓으면 C1이 새 벽을 세우자고 제안한다.
- 세우는 조건: 사장님 입력 kitchen_partition 이 yes(이미 있음)가 아니고,
  카운터 뒷면 → 벽 ≥ 바리스타 통로 0.9 + 백바 0.65 + 벽 0.12 + 주방 1.5 m (12.08 백바 더함)
- yes 면 영상에서 잡힌 방 안 벽(walls[].neighbor = inner)을 그대로 쓰고 새로 세우지 않음.
  안쪽 벽이 안 잡혔으면 세우지 않고 메모만 (점검 "확인 필요")
- 벽은 카운터 뒤 0.9 m(바리스타 통로) + 백바 0.65 m 에서 카운터 길이 방향으로. 옆 벽이 가까우면(1.5 m 안) 벽까지 잇고,
  멀면 카운터 끝 + 1.0 m 에서 꺾어 뒤 벽까지 (주방을 막음). 문 0.9×2.1 m 하나, 카운터 끝 뒤
- 가벽 뒤 주방과 카운터 뒤 바리스타 자리는 손님 가구를 두지 않음 (blocked)
"""
import math

from shapely.geometry import LineString, Point, Polygon

import zones as Z
from rules import STAFF_ENTRY
from spec import (BACKBAR_D, BARISTA_AISLE, FIXED, SIDE_KITCHEN_W_FREE, KITCHEN_MIN, PART_DOOR, PART_MATERIAL, PART_T, PART_TO_WALL, KITCHEN_WALLS, SIDE_KITCHEN_D,
                  SIDE_KITCHEN_W)

EPS = 1e-3


def ray(room, p, d):
    """점 p 에서 방향 d 로 방 경계까지 거리."""
    far = LineString([p, (p[0] + d[0] * 100, p[1] + d[1] * 100)])
    hit = far.intersection(room.exterior)
    pts = [g for g in getattr(hit, "geoms", [hit]) if not g.is_empty]
    ds = [Point(p).distance(g) for g in pts]
    ds = [x for x in ds if x > 1e-6]
    return min(ds) if ds else 0.0


def counter_frame(o, room):
    """카운터 중심, 길이 방향 u, 손님 쪽 f, 길이 L, 깊이 D. 앞면은 zones.counter_front 와 같은 규칙."""
    x, y = o["center"][0], o["center"][1]
    L, D = o["size"][0], o["size"][1]
    t = math.radians(o.get("rot_z") or 0)
    u = (math.cos(t), math.sin(t))
    ny = (-math.sin(t), math.cos(t))
    s = Z.front_sign(o, room)
    return (x, y), u, (ny[0] * s, ny[1] * s), L, D


def plan(space, pet=False):
    """→ (partitions, blocked 도형 목록, 메모 목록)."""
    if space.get('kitchen'):
        kitchen = space['kitchen']
        return kitchen['screens'], [Polygon(kitchen['polygon'])], ['별도 직원 전용 주방·직원 출입 앞: 손님 좌석 배치 제외']
    room = Z.room_poly(space)
    H = space["room"]["ceiling_h"]
    kp = (space.get("user_input") or {}).get("kitchen_partition")
    has_inner = any(w.get("neighbor") == "inner" for w in space["walls"])
    parts, blocked, notes = [], [], []
    for o in space["objects"]:
        if o["type"] != "counter":
            continue
        c, u, f, L, D = counter_frame(o, room)
        b = (-f[0], -f[1])

        def at(lx, ly):
            return (c[0] + u[0] * lx + f[0] * ly, c[1] + u[1] * lx + f[1] * ly)

        def quad(lx0, lx1, ly0, ly1):
            return Polygon([at(lx0, ly0), at(lx1, ly0), at(lx1, ly1), at(lx0, ly1)]).intersection(room)

        back = -D / 2
        gap = ray(room, at(0, back), b)
        need = BARISTA_AISLE + BACKBAR_D + PART_T + KITCHEN_MIN  # 12.08: 바리스타 통로 뒤에 백바
        if kp == "yes":
            blocked.append(quad(-L / 2 - 0.3, L / 2 + 0.3, back - gap - EPS, back))
            if not has_inner:
                notes.append(f"{o['id']}: 주방 구획이 있다고 했지만 영상에서 안쪽 벽을 못 찾음 → 확인 필요")
            continue
        if not KITCHEN_WALLS:  # 12.09: 창고 없음 → 카운터 뒤 바리스타 통로 + 백바만 비움
            # 12.10 혁준: 작업 공간(주방)에 테이블·의자 금지 — 같은 줄 쇼케이스 뒤까지, 양끝 바리스타 출입 0.9 m 도
            lo, hi = -L / 2, L / 2
            for sc in space["objects"]:
                if sc["type"] != "showcase":
                    continue
                v = (sc["center"][0] - c[0], sc["center"][1] - c[1])
                if abs(v[0] * f[0] + v[1] * f[1]) > D:  # 카운터 줄이 아님
                    continue
                m, h = v[0] * u[0] + v[1] * u[1], sc["size"][0] / 2
                lo, hi = min(lo, m - h), max(hi, m + h)
            depth = min(gap, BARISTA_AISLE + BACKBAR_D)
            blocked.append(quad(lo - STAFF_ENTRY, hi + STAFF_ENTRY, back - depth - EPS, back))
            if pet:  # 12.10 반려동물 동반: 작업 구역 양끝에 낮은 문 1.0 m (식품위생법 시행규칙 별표14 8.나.1)아), #97)
                for e, sg in ((lo, -1), (hi, 1)):
                    if not room.contains(Point(at(e + sg * 0.1, back - depth / 2))):
                        continue  # 그 끝은 벽에 붙음
                    g = e + sg * 0.05  # 카운터 끝에서 5 cm 띄움 (겹침 방지)
                    parts.append({"kind": "pet_gate", "p1": at(g, back), "p2": at(g, back - depth), "h": 1.0, "thickness": 0.04,
                                  "material": "wall_wood", "door": None})
                notes.append(f"{o['id']}: 반려동물 동반 → 작업 구역 입구에 낮은 문(1.0 m)")
            notes.append(f"{o['id']}: 창고·주방 벽 없음, 카운터 뒤 {min(gap, BARISTA_AISLE + BACKBAR_D):.2f} m = 바리스타 통로·백바")
            continue
        if gap < need:  # 뒤가 좁음 → 카운터 옆(포스 쪽 끝)에 주방
            side = side_kitchen(space, room, o, at, quad, u, f, L, D, gap, H)
            blocked.append(quad(-L / 2 - 0.3, L / 2 + 0.3, back - gap - EPS, back))
            if side:
                ps, kit, note = side
                parts += ps
                blocked.append(kit)
                notes.append(f"{o['id']}: 카운터 뒤 {gap:.2f} m → 옆 주방 {note}")
            else:
                notes.append(f"{o['id']}: 카운터 뒤 {gap:.2f} m, 옆에도 자리 없음 → 주방 벽 없음 (C1 메모, 점검은 사장님 답 기준)")
            continue
        ly = back - BARISTA_AISLE - BACKBAR_D - PART_T / 2
        mid = at(0, ly)
        ends = []
        for sgn in (1, -1):  # 카운터 길이 방향 양쪽
            reach = ray(room, mid, (u[0] * sgn, u[1] * sgn)) - EPS
            if reach - L / 2 <= PART_TO_WALL:
                ends.append((sgn * reach, False))     # 옆 벽까지
            else:
                ends.append((sgn * (L / 2 + 1.0), True))  # 꺾어서 뒤 벽까지
        (lxb, turn_b), (lxa, turn_a) = ends
        a, bb = at(lxa, ly), at(lxb, ly)
        main_len = lxb - lxa
        dw, dh = PART_DOOR
        door_lx = min(L / 2 - dw / 2 - 0.1, lxb - dw / 2 - 0.2)
        parts.append({"kind": "kitchen", "p1": a, "p2": bb, "h": H, "thickness": PART_T, "material": PART_MATERIAL,
                      "door": {"offset": round(door_lx - lxa, 3), "w": dw, "h": min(dh, H)}})
        for lx, turn in ((lxa, turn_a), (lxb, turn_b)):
            if turn:
                p = at(lx, ly - PART_T / 2)
                depth = ray(room, p, b) - EPS
                parts.append({"kind": "kitchen", "p1": p, "p2": (p[0] + b[0] * depth, p[1] + b[1] * depth), "h": H,
                              "thickness": PART_T, "material": PART_MATERIAL, "door": None})
        # 주방 + 바리스타 자리 + 가벽 자체
        blocked.append(quad(lxa - PART_T, lxb + PART_T, back - gap - EPS, back))
        notes.append(f"{o['id']}: 카운터 뒤 {gap:.2f} m → 백바 + 주방 벽 {main_len:.2f} m (주방 깊이 {gap - BARISTA_AISLE - BACKBAR_D - PART_T:.2f} m)")
    out = []
    for i, p in enumerate(parts):
        out.append({"id": f"new_wall_{i}", "kind": p["kind"],
                    "p1": [round(v, 3) for v in p["p1"]], "p2": [round(v, 3) for v in p["p2"]],
                    "h": p["h"], "thickness": p["thickness"], "material": p["material"], "door": p["door"]})
    # 12.09: 새 벽 자체도 두께 + 5 cm 막음 (주방 도형 모서리를 스치는 가구가 벽과 겹치지 않게)
    blocked += [LineString([w["p1"], w["p2"]]).buffer(w["thickness"] / 2 + 0.05, cap_style="square") for w in out]
    blocked = [g for g in blocked if not g.is_empty]
    return out, blocked, notes


def side_kitchen(space, room, o, at, quad, u, f, L, D, gap, H):
    """카운터 뒤가 좁을 때: 카운터 한쪽 끝 옆, 뒤 벽에 붙여 주방 (폭 1.5–3.2 m, 깊이 1.8 m 이상).
    옆 벽이 3.2 m 안이면 그 모서리를 써서 가벽 2개, 멀면 3.0 m 폭에 가벽 3개 (12.08 장비가 들어가게).
    문: 카운터 뒤 바리스타 자리 쪽 (뒤가 1.0 m 이상), 아니면 앞 가벽의 카운터 쪽 끝.
    두 끝 중 옆 벽이 가까운 쪽(모서리)을 고름 = 포스를 두는 끝 (3D도 이 끝에 포스)."""
    wmin, wmax = SIDE_KITCHEN_W
    dw, dh = PART_DOOR
    ly0 = -D / 2 - gap + EPS                 # 뒤 벽
    ly_f = ly0 + max(SIDE_KITCHEN_D, gap + D)  # 앞 가벽 (카운터 앞면보다 안 나오게 하려면 깊이 = 뒤 + 카운터)
    others = [Z.obj_poly(x) for x in space["objects"] if x["id"] != o["id"] and x["type"] in FIXED]
    others += [Z.column_poly(c) for c in space["columns"]]
    door = Z.entrance_door(space)
    ent = None
    if door:
        w = next(x for x in space["walls"] if x["id"] == door["wall"])
        ent = Z.wall_band(w, 1.5, door["offset"] - door["w"] / 2 - 0.3, door["offset"] + door["w"] / 2 + 0.3)
    best = None
    for sgn in (1, -1):
        xs = sgn * (L / 2 + 0.1)
        p = at(xs, ly0 + 0.05)
        space_side = ray(room, p, (u[0] * sgn, u[1] * sgn)) - EPS
        if space_side < wmin:
            continue
        corner = space_side <= wmax
        width = space_side if corner else SIDE_KITCHEN_W_FREE
        xo = xs + sgn * width
        kit = quad(min(xs, xo), max(xs, xo), ly0 - EPS, ly_f)
        rect = Polygon([at(xs, ly0), at(xo, ly0), at(xo, ly_f), at(xs, ly_f)])
        if rect.difference(room.buffer(0.01)).area > 0.01:
            continue
        if any(kit.intersects(g.buffer(0.05)) for g in others) or (ent is not None and kit.intersects(ent)):
            continue
        cand = (0 if corner else 1, space_side, sgn, xs, xo, corner, kit)
        if best is None or cand[:2] < best[:2]:
            best = cand
    if best is None:
        return None
    _, _, sgn, xs, xo, corner, kit = best
    t = PART_T / 2
    xw = xs + sgn * t                         # 카운터 쪽 가벽 중심
    parts = []
    side = {"kind": "kitchen", "p1": at(xw, ly0), "p2": at(xw, ly_f), "h": H, "thickness": PART_T,
            "material": PART_MATERIAL, "door": None}
    front = {"kind": "kitchen", "p1": at(xs, ly_f - t), "p2": at(xo - (0 if corner else sgn * PART_T), ly_f - t), "h": H,
             "thickness": PART_T, "material": PART_MATERIAL, "door": None}
    if gap >= 1.0:  # 바리스타 자리에서 들어감
        side["door"] = {"offset": round(min(gap / 2, gap - dw / 2 - 0.05) if gap >= dw + 0.1 else dw / 2 + 0.05, 3),
                        "w": dw, "h": min(dh, H)}
    else:
        front["door"] = {"offset": round(dw / 2 + 0.15, 3), "w": dw, "h": min(dh, H)}
    parts += [side, front]
    if not corner:
        xo2 = xo - sgn * t
        parts.append({"kind": "kitchen", "p1": at(xo2, ly0), "p2": at(xo2, ly_f - PART_T), "h": H, "thickness": PART_T,
                      "material": PART_MATERIAL, "door": None})
    note = f"{abs(xo - xs):.2f}×{ly_f - ly0:.2f} m ({'모서리' if corner else '벽 3개'}, 카운터 {'오른' if sgn > 0 else '왼'}쪽 끝)"
    return parts, kit, note


def inner_walls(space):
    """영상에서 잡힌 방 안 벽(neighbor = inner) → 막힌 도형 (C1 격자에서 벽처럼)."""
    return [LineString([w["p1"], w["p2"]]).buffer(max(w["thickness"], 0.1) / 2, cap_style="flat")
            for w in space["walls"] if w.get("neighbor") == "inner"]
