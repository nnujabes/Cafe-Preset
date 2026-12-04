"""위치 구역 계산 (공간 스키마 2장 "위치 구역 계산 기준"). 방이 ㄱ자여도 되게 다각형으로 처리."""
import math

import shapely
from shapely.affinity import rotate
from shapely.geometry import Point, Polygon, box

from spec import (COLUMN_RING, COUNTER_FRONT, ENTRANCE_DEPTH, ENTRANCE_SIDE, WINDOW_DEPTH_GLASS,
                  WINDOW_DEPTH_WINDOW, ZONE_ORDER)


def room_poly(space):
    return Polygon(space["room"]["polygon"])


def wall_axes(wall):
    """벽 방향 u, 방 안쪽 법선 n (방 윤곽이 시계 반대라 왼쪽이 안쪽), 길이."""
    (x1, y1), (x2, y2) = wall["p1"], wall["p2"]
    L = math.hypot(x2 - x1, y2 - y1)
    u = ((x2 - x1) / L, (y2 - y1) / L)
    return u, (-u[1], u[0]), L


def wall_band(wall, depth, s0=None, s1=None):
    """벽 p1 에서 s0~s1 (m) 구간을 안쪽으로 depth 만큼 민 사각형."""
    u, n, L = wall_axes(wall)
    s0 = 0.0 if s0 is None else max(0.0, s0)
    s1 = L if s1 is None else min(L, s1)
    x, y = wall["p1"]
    a = (x + u[0] * s0, y + u[1] * s0)
    b = (x + u[0] * s1, y + u[1] * s1)
    return Polygon([a, b, (b[0] + n[0] * depth, b[1] + n[1] * depth), (a[0] + n[0] * depth, a[1] + n[1] * depth)])


def obj_poly(o):
    """가구·고정 물체 바닥 사각형 (center, size, rot_z 도, 시계 반대 +)."""
    x, y = o["center"][0], o["center"][1]
    w, d = o["size"][0], o["size"][1]
    return rotate(box(x - w / 2, y - d / 2, x + w / 2, y + d / 2), o.get("rot_z") or 0, origin=(x, y))


def column_poly(c):
    x, y = c["center"]
    w, d = c["size"]
    return box(x - w / 2, y - d / 2, x + w / 2, y + d / 2)


def counter_front(o, room):
    """카운터 긴 변 두 개 중 방 경계에서 먼 쪽이 앞면 → 앞면에서 COUNTER_FRONT 만큼 띠."""
    x, y = o["center"][0], o["center"][1]
    w, d = o["size"][0], o["size"][1]
    t = math.radians(o.get("rot_z") or 0)
    ny = (-math.sin(t), math.cos(t))  # 상자 local y 방향 (d 쪽)
    best = None
    for s in (1, -1):
        mid = Point(x + ny[0] * s * d / 2, y + ny[1] * s * d / 2)
        dist = room.exterior.distance(mid)
        if best is None or dist > best[0]:
            best = (dist, s)
    s = best[1]
    # 상자 기준 앞면 띠: s>0 이면 y ∈ [d/2, d/2+1], s<0 이면 y ∈ [−d/2−1, −d/2]
    local = box(-w / 2, d / 2, w / 2, d / 2 + COUNTER_FRONT) if s > 0 else box(-w / 2, -d / 2 - COUNTER_FRONT, w / 2, -d / 2)
    return shapely.affinity.translate(rotate(local, o.get("rot_z") or 0, origin=(0, 0)), x, y)


def entrance_door(space):
    return next((o for o in space["openings"] if o.get("type") == "door" and o.get("is_entrance")), None)


def zone_geoms(space):
    """구역 이름 → shapely 도형 목록 (방과 겹친 부분만)."""
    room = room_poly(space)
    walls = {w["id"]: w for w in space["walls"]}
    out = {k: [] for k in ZONE_ORDER}

    def add(name, g):
        g = g.intersection(room)
        for p in getattr(g, "geoms", [g]):
            if isinstance(p, Polygon) and p.area > 1e-4:
                out[name].append(p)

    glass = {o["wall"] for o in space["openings"] if o.get("type") == "glass_front"}
    if glass:
        for wid in glass:
            add("window", wall_band(walls[wid], WINDOW_DEPTH_GLASS))
    else:
        for wid in {o["wall"] for o in space["openings"] if o.get("type") == "window"}:
            add("window", wall_band(walls[wid], WINDOW_DEPTH_WINDOW))
    door = entrance_door(space)
    if door:
        half = door["w"] / 2 + ENTRANCE_SIDE
        add("entrance", wall_band(walls[door["wall"]], ENTRANCE_DEPTH, door["offset"] - half, door["offset"] + half))
    for o in space["objects"]:
        if o["type"] == "counter":
            add("counter", counter_front(o, room))
    for c in space["columns"]:
        add("column_side", column_poly(c).buffer(COLUMN_RING, join_style="mitre"))
    add("inner", room)
    return out


def zones_json(geoms):
    """공간 JSON zones[]: 우선순위 순서로, 같은 이름이 여러 번 나와도 됨."""
    zs = []
    for name in ZONE_ORDER:
        for g in geoms[name]:
            g = shapely.geometry.polygon.orient(g, 1.0)
            pts = [[round(x, 3), round(y, 3)] for x, y in list(g.exterior.coords)[:-1]]
            zs.append({"id": name, "polygon": pts})
    return zs


def in_poly(pt, p):
    """validate_space.py 와 같은 판정 (경계 위도 안)."""
    x, y = pt
    c = False
    for i in range(len(p)):
        (x1, y1), (x2, y2) = p[i], p[(i + 1) % len(p)]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    on_edge = any(abs(math.dist(p[i], pt) + math.dist(pt, p[(i + 1) % len(p)]) - math.dist(p[i], p[(i + 1) % len(p)])) < 1e-6
                  for i in range(len(p)))
    return c or on_edge


def zone_of(pt, zones):
    """우선순위 entrance > counter > column_side > window > inner."""
    for name in ZONE_ORDER:
        for z in zones:
            if z["id"] == name and in_poly(pt, z["polygon"]):
                return name
    return None
