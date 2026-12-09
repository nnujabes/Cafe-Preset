"""빈 상가에 카운터 자리 정하기 (12.09 혁준: 어떤 공간이 와도 3스타일 배치).

사장님 영상은 빈 상가라 카운터가 없음. 카운터가 없으면 C1이 먼저 놓음.
기준 (실제 카페 평면·plans/20261209_배치_평가.md):
- 입구 벽이 아닌 벽, 입구에서 보이는 곳 (주문하러 들어와 바로 찾게)
- 입구에서 먼 쪽 (들어와 좌석 사이를 지나 주문 → 앉음, 입구 앞이 막히지 않게)
- 유리창 앞 1.8 m(창가 자리)는 되도록 손님 몫으로 남김
- 벽에서 바리스타 통로 1.0 m 띄움, 카운터 앞 주문 줄 1.5 m
- 문 앞 0.9 m (어느 벽이든)·같은 벽의 창은 막지 않음, 기둥과 안 겹침
- 한쪽 끝은 모서리에 붙여 손님 자리를 한 덩어리로, 다른 끝은 0.9 m 이상 열어 바리스타 출입
- 폭: 35 ㎡ 아래 1.8 m, 70 ㎡ 아래 2.4 m, 그 위 3.0 m (기준 공간 T1–T5·E 공간과 같음)
"""
import math

from shapely.geometry import LineString, Point, Polygon

import zones as Z

DEPTH, HEIGHT = 0.7, 1.0
BACK = 1.0      # 바리스타 통로
QUEUE = 1.5     # 주문 줄
END_OPEN = 0.9  # 바리스타 출입
STEP = 0.1
DOOR_FRONT = 0.9  # 문 앞 비움 (피난·배송, audit "다른 문 앞"과 같음)


def width_for(area):
    return 1.8 if area < 35 else 2.4 if area < 70 else 3.0


def _rect(cx, cy, ux, uy, nx, ny, w, d):
    hw, hd = w / 2, d / 2
    return Polygon([(cx + sx * hw * ux + sy * hd * nx, cy + sx * hw * uy + sy * hd * ny)
                    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))])


def propose(space):
    """카운터 물체 하나 (dict) 또는 None (놓을 곳 없음)."""
    room = Z.room_poly(space)
    area = space["room"].get("area_m2") or room.area
    W = width_for(area)
    ent = Z.entrance_door(space)
    walls = {w["id"]: w for w in space["walls"]}
    if ent:
        ew = walls[ent["wall"]]
        (ux, uy), (nx, ny), _ = Z.wall_axes(ew)
        ex, ey = ew["p1"][0] + ux * ent["offset"] + nx * 0.5, ew["p1"][1] + uy * ent["offset"] + ny * 0.5
    else:
        c = room.centroid
        ex, ey = c.x, c.y
    cols = [Z.obj_poly({"center": c["center"], "size": c["size"], "rot_z": c.get("rot_z", 0)}).buffer(0.1)
            for c in space.get("columns", [])]
    # 12.09 혁준 "계산대가 문을 가리면?": 모든 벽의 문 앞 (문 폭 + 양옆 0.3 m) × 0.9 m 는 카운터·바리스타 통로·주문 줄 모두 비움
    door_fronts = []
    for o in space["openings"]:
        if o.get("type") != "door":
            continue
        dw = walls[o["wall"]]
        (dux, duy), (dnx, dny), _ = Z.wall_axes(dw)
        ox, oy = dw["p1"][0] + dux * o["offset"], dw["p1"][1] + duy * o["offset"]
        door_fronts.append(_rect(ox + dnx * DOOR_FRONT / 2, oy + dny * DOOR_FRONT / 2, dux, duy, dnx, dny, o["w"] + 0.6, DOOR_FRONT))
    # 유리창 앞 1.8 m = 창가 자리 (손님 몫, 카운터가 차지하면 점수 깎음)
    glaze = []
    for o in space["openings"]:
        if o.get("type") in ("glass_front", "window"):
            gw = walls[o["wall"]]
            (gux, guy), (gnx, gny), _ = Z.wall_axes(gw)
            ox, oy = gw["p1"][0] + gux * o["offset"], gw["p1"][1] + guy * o["offset"]
            glaze.append(_rect(ox + gnx * 0.9, oy + gny * 0.9, gux, guy, gnx, gny, o["w"], 1.8))
    best = None
    for w in space["walls"]:
        if ent and w["id"] == ent["wall"]:
            continue
        (ux, uy), (nx, ny), L = Z.wall_axes(w)
        if L < W + END_OPEN:
            continue
        # 이 벽의 문·창 구간 (앞 0.3 m 여유)
        busy = [(o["offset"] - o["w"] / 2 - 0.3, o["offset"] + o["w"] / 2 + 0.3) for o in space["openings"] if o["wall"] == w["id"]]
        t = W / 2
        while t <= L - W / 2 + 1e-6:
            a, b = t - W / 2, t + W / 2
            if any(a < q1 and b > q0 for q0, q1 in busy):
                t += STEP
                continue
            gl, gr = a, L - b  # 양 끝 남는 길이
            if max(gl, gr) < END_OPEN:
                t += STEP
                continue
            px, py = w["p1"][0] + ux * t, w["p1"][1] + uy * t
            off = BACK + DEPTH / 2
            cx, cy = px + nx * off, py + ny * off
            dep = BACK + DEPTH + QUEUE  # 벽 → 바리스타 통로 → 카운터 → 주문 줄
            body = _rect(px + nx * (dep / 2 + 0.01), py + ny * (dep / 2 + 0.01), ux, uy, nx, ny, W, dep)
            if (not room.buffer(1e-3).contains(body) or any(body.intersects(c) for c in cols)
                    or any(body.intersection(q).area > 1e-3 for q in door_fronts)):
                t += STEP
                continue
            fx, fy = cx + nx * (DEPTH / 2 + 0.5), cy + ny * (DEPTH / 2 + 0.5)
            if not room.buffer(1e-3).contains(LineString([(ex, ey), (fx, fy)])):  # 입구에서 보임
                t += STEP
                continue
            dist = math.dist((ex, ey), (fx, fy))
            corner = 1.0 if min(gl, gr) < 0.3 else 0.6 if min(gl, gr) < 0.6 else 0.0  # 모서리에 붙임
            win = sum(body.intersection(q).area for q in glaze) / max(body.area, 1e-6)
            score = dist + corner - 3.0 * win
            if best is None or score > best[0]:
                rot = math.degrees(math.atan2(-nx, ny)) % 360
                best = (score, {"id": "counter_0", "type": "counter", "model": None, "center": [round(cx, 3), round(cy, 3), HEIGHT / 2],
                                "size": [W, DEPTH, HEIGHT], "rot_z": round(rot, 1)})
            t += STEP
    return best[1] if best else None


def ensure(space):
    """카운터가 없으면 정해서 space["objects"] 에 더함 (바꾼 space 를 돌려줌). 메모 문자열도."""
    if any(o["type"] == "counter" for o in space.get("objects", [])):
        return space, None
    c = propose(space)
    if c is None:
        return space, "카운터 자리 없음 (벽이 짧거나 문·창이 많음)"
    space.setdefault("objects", []).append(c)
    return space, f"카운터 제안: 폭 {c['size'][0]} m, 중심 ({c['center'][0]:.1f}, {c['center'][1]:.1f}), 방향 {c['rot_z']}°"
