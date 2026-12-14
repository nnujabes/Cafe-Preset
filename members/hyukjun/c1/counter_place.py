"""빈 상가에 카운터 자리 정하기 (12.09 혁준: 어떤 공간이 와도 3스타일 배치).

사장님 영상은 빈 상가라 카운터가 없음. 카운터가 없으면 C1이 먼저 놓음.
기준 (실제 카페 평면·plans/20261209_배치_평가.md):
- 입구 벽이 아닌 벽, 입구에서 보이는 곳 (주문하러 들어와 바로 찾게)
- 입구에서 먼 쪽 (들어와 좌석 사이를 지나 주문 → 앉음, 입구 앞이 막히지 않게)
- 유리창 앞 1.8 m(창가 자리)는 되도록 손님 몫으로 남김
- 벽에서 바리스타 통로 0.9 m + 열린 백바 0.65 m 띄움 (창고·주방 벽 없음, 12.09 혁준), 카운터 앞 주문 줄 1.5 m
- 케이크 쇼케이스: 카운터의 열린 끝에 틈 없이 붙임 (앞뒤 폭 같음, 앞 0.9 m 비움), 그 너머에 바리스타 출입 0.9 m가 남을 때만.
  여기서 자리가 없어도 주방을 정한 뒤 kitchen_space 가 다시 붙여 봄 (12.14)
- 문 앞 0.9 m (어느 벽이든)·같은 벽의 창은 막지 않음, 기둥과 안 겹침
- 한쪽 끝은 모서리에 붙여 손님 자리를 한 덩어리로, 다른 끝은 0.9 m 이상 열어 바리스타 출입
- 폭: 10평 이하 1.8 m, 20평 이하 2.4 m, 그 위 3.0 m (세부 규칙표 평수 구간, strategy.py)
"""
import math

from shapely.geometry import LineString, Point, Polygon

import zones as Z
import strategy as ST
from spec import BACKBAR_D, BARISTA_AISLE, CELL

DEPTH, HEIGHT = 0.7, 1.0
BACK = BARISTA_AISLE + BACKBAR_D + 2 * CELL  # 격자 경계 오차까지 포함해 실제 통로 0.9 m 확보
SHOW_W, SHOW_D, SHOW_H = 1.2, DEPTH, 1.2  # 케이크 쇼케이스. 앞뒤 폭은 카운터와 같게 (12.14 혁준: 일체형)
SHOW_W_SMALL = 0.9  # 1.2 m 가 안 들어가는 소형 매장
SHOW_FRONT = 0.9
from rules import QUEUE_DEPTH as QUEUE  # 주문 줄 (rules.py)
from rules import AISLE, STAFF_ENTRY
END_OPEN = STAFF_ENTRY + 2 * CELL  # 실제 출입 폭을 남기는 배치 여유
STEP = 0.1
from rules import DOOR_FRONT, DOOR_SIDE, ENTRANCE_DEPTH, ENTRANCE_SIDE  # 문 앞 비움 (rules.py)


def width_for(area):
    # 12.10 세부 규칙표 평수 구간 (S ≤ 10평 1.8 / M ≤ 20평 2.4 / L 2.4–3.0 → 3.0). 예전 35·70 ㎡ 와 거의 같음
    py = area / 3.3058
    return 1.8 if py <= 10 else 2.4 if py <= 20 else 3.0


def _rect(cx, cy, ux, uy, nx, ny, w, d):
    hw, hd = w / 2, d / 2
    return Polygon([(cx + sx * hw * ux + sy * hd * nx, cy + sx * hw * uy + sy * hd * ny)
                    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))])


def propose(space):
    """카운터 물체 하나 (dict) 또는 None (놓을 곳 없음)."""
    room = Z.room_poly(space)
    area = (space.get("building") or {}).get("area_registered_m2") or space["room"].get("area_m2") or room.area  # 평수 판정과 같은 값
    policy = ST.policy(space)
    W = policy['counter_m']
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
        depth = ENTRANCE_DEPTH if o.get('is_entrance') else DOOR_FRONT
        side = ENTRANCE_SIDE if o.get('is_entrance') else DOOR_SIDE
        door_fronts.append(_rect(ox + dnx * depth / 2, oy + dny * depth / 2, dux, duy, dnx, dny, o["w"] + 2 * side, depth))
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
            bar = _rect(px + nx * (BACK / 2 + 0.01), py + ny * (BACK / 2 + 0.01), ux, uy, nx, ny, W + 0.6, BACK)  # 백바는 양끝 0.3 m 더
            if (not room.buffer(1e-3).contains(body) or any(body.intersects(c) for c in cols)
                    or any(body.intersection(q).area > 1e-3 or bar.intersection(q).area > 1e-3 for q in door_fronts)):
                t += STEP
                continue
            fx, fy = cx + nx * (DEPTH / 2 + 0.5), cy + ny * (DEPTH / 2 + 0.5)
            if not room.buffer(1e-3).contains(LineString([(ex, ey), (fx, fy)])):  # 입구에서 보임
                t += STEP
                continue
            dist = math.dist((ex, ey), (fx, fy))
            corner = 1.0 if min(gl, gr) < 0.3 else 0.6 if min(gl, gr) < 0.6 else 0.0  # 모서리에 붙임
            win = sum(body.intersection(q).area for q in glaze) / max(body.area, 1e-6)
            rot = math.degrees(math.atan2(-nx, ny)) % 360
            # 케이크 쇼케이스: 열린 끝 쪽에 붙이고, 그 너머 바리스타 출입 END_OPEN 이 남아야 함
            show = None
            sgn = 1 if gr >= gl else -1
            if max(gl, gr) - SHOW_W >= END_OPEN:
                ts = t + sgn * (W / 2 + SHOW_W / 2)
                sx, sy = w["p1"][0] + ux * ts, w["p1"][1] + uy * ts
                sdep = BACK + SHOW_D + SHOW_FRONT
                sb = _rect(sx + nx * (sdep / 2 + 0.01), sy + ny * (sdep / 2 + 0.01), ux, uy, nx, ny, SHOW_W, sdep)
                if (room.buffer(1e-3).contains(sb) and not any(sb.intersects(c) for c in cols)
                        and not any(sb.intersection(q).area > 1e-3 for q in door_fronts)):
                    soff = BACK + SHOW_D / 2
                    show = {"id": "showcase_0", "type": "showcase", "model": None,
                            "center": [round(sx + nx * soff, 3), round(sy + ny * soff, 3), SHOW_H / 2],
                            "size": [SHOW_W, SHOW_D, SHOW_H], "rot_z": round(rot, 1)}
            score = dist + corner - 3.0 * win + (0.3 if show else 0.0)
            if policy['wall_only']:
                # 좁고 긴 매장: 긴 벽 + 입구에서 앞쪽 1/3을 우선. 기존 물체는 옮기지 않음.
                bx0, by0, bx1, by1 = room.bounds
                long_ = max(bx1 - bx0, by1 - by0)
                short = min(bx1 - bx0, by1 - by0)
                bypass = short >= BACK + DEPTH + QUEUE + AISLE
                # 폭이 부족하면 앞쪽 바가 손님 공간을 둘로 끊음. 긴 벽 안쪽에 둬 홀을 앞에 모음.
                score = (-abs(dist - long_ / 3) if bypass else dist) + corner - 3.0 * win
                if L < long_ * 0.8:
                    score -= long_
            if best is None or score > best[0]:
                best = (score, {"id": "counter_0", "type": "counter", "model": None, "center": [round(cx, 3), round(cy, 3), HEIGHT / 2],
                                "size": [W, DEPTH, HEIGHT], "rot_z": round(rot, 1)}, show)
            t += STEP
    return (best[1], best[2]) if best else (None, None)


def ensure(space):
    """카운터가 없으면 정해서 space["objects"] 에 더함 (바꾼 space 를 돌려줌). 메모 문자열도."""
    if any(o["type"] == "counter" for o in space.get("objects", [])):
        return space, None
    c, show = propose(space)
    if c is None:
        return space, "카운터 자리 없음 (벽이 짧거나 문·창이 많음)"
    for proposed in (c, show):
        if proposed is not None:
            proposed.setdefault('color', None)
            # A proposed object is not a low-confidence VL observation.
            proposed.setdefault('conf', 1.0)
            proposed['placement_source'] = 'generated'
    space.setdefault("objects", []).append(c)
    if show and not any(o["type"] == "showcase" for o in space["objects"]):
        space["objects"].append(show)
    return space, (f"카운터 제안: 폭 {c['size'][0]} m, 중심 ({c['center'][0]:.1f}, {c['center'][1]:.1f}), 방향 {c['rot_z']}°"
                   + (", 케이크 쇼케이스 옆에" if show else ", 쇼케이스 자리 없음 (카운터 위 케이크)"))
