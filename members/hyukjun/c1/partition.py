"""주방 가벽 (공간 스키마 v1.9 배치 후보 partitions[]).

카운터 뒤(바리스타 쪽)가 넓으면 C1이 새 벽을 세우자고 제안한다.
- 세우는 조건: 사장님 입력 kitchen_partition 이 yes(이미 있음)가 아니고,
  카운터 뒷면 → 벽 ≥ 바리스타 통로 0.9 + 벽 0.12 + 주방 1.5 m
- yes 면 영상에서 잡힌 방 안 벽(walls[].neighbor = inner)을 그대로 쓰고 새로 세우지 않음.
  안쪽 벽이 안 잡혔으면 세우지 않고 메모만 (점검 "확인 필요")
- 벽은 카운터 뒤 0.9 m 에서 카운터 길이 방향으로. 옆 벽이 가까우면(1.5 m 안) 벽까지 잇고,
  멀면 카운터 끝 + 1.0 m 에서 꺾어 뒤 벽까지 (주방을 막음). 문 0.9×2.1 m 하나, 카운터 끝 뒤
- 가벽 뒤 주방과 카운터 뒤 바리스타 자리는 손님 가구를 두지 않음 (blocked)
"""
import math

from shapely.geometry import LineString, Point, Polygon

import zones as Z
from spec import BARISTA_AISLE, KITCHEN_MIN, PART_DOOR, PART_MATERIAL, PART_T, PART_TO_WALL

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


def plan(space):
    """→ (partitions, blocked 도형 목록, 메모 목록)."""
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
        need = BARISTA_AISLE + PART_T + KITCHEN_MIN
        if kp == "yes" or gap < need:
            # 새 벽 없음: 카운터 뒤 바리스타 자리만 막음
            blocked.append(quad(-L / 2 - 0.3, L / 2 + 0.3, back - gap - EPS, back))
            if kp == "yes" and not has_inner:
                notes.append(f"{o['id']}: 주방 구획이 있다고 했지만 영상에서 안쪽 벽을 못 찾음 → 확인 필요")
            elif kp != "yes":
                notes.append(f"{o['id']}: 카운터 뒤 {gap:.2f} m < {need:.2f} m → 가벽 없음")
            continue
        ly = back - BARISTA_AISLE - PART_T / 2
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
        notes.append(f"{o['id']}: 카운터 뒤 {gap:.2f} m → 주방 가벽 {main_len:.2f} m (주방 깊이 {gap - BARISTA_AISLE - PART_T:.2f} m)")
    out = []
    for i, p in enumerate(parts):
        out.append({"id": f"new_wall_{i}", "kind": p["kind"],
                    "p1": [round(v, 3) for v in p["p1"]], "p2": [round(v, 3) for v in p["p2"]],
                    "h": p["h"], "thickness": p["thickness"], "material": p["material"], "door": p["door"]})
    blocked = [g for g in blocked if not g.is_empty]
    return out, blocked, notes


def inner_walls(space):
    """영상에서 잡힌 방 안 벽(neighbor = inner) → 막힌 도형 (C1 격자에서 벽처럼)."""
    return [LineString([w["p1"], w["p2"]]).buffer(max(w["thickness"], 0.1) / 2, cap_style="flat")
            for w in space["walls"] if w.get("neighbor") == "inner"]
