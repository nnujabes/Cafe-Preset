"""점유 지도: 복원 점구름에서 "이름은 몰라도 뭔가 있는 곳"을 찾아 C1 이 피하게 한다 (테슬라 Occupancy 방식을 단순하게).

입력 점구름은 공간 JSON 좌표 (z 위, 바닥 0, 크기 보정 뒤). 알고 있는 것(벽 근처, 기둥, 고정 물체, 공간 JSON objects)은 빼고
남은 점이 몰린 칸 덩어리를 "모르는 물체" 상자로 돌려준다.
"""
import math

import numpy as np
import shapely
from scipy import ndimage

import zones as Z

CELL = 0.05
Z_LOW, Z_HIGH = 0.15, 1.9   # 바닥 잡음·천장 매달린 것 제외
WALL_MARGIN = 0.15          # 벽 점은 빼기
KNOWN_MARGIN = 0.10         # 알고 있는 물체 둘레
MIN_POINTS = 8              # 칸 하나에 이만큼 점이 있어야 "차 있음"
MIN_AREA = 0.06             # 이보다 작은 덩어리는 잡음 (㎡)


def unknown_obstacles(points, space, known_objects=True):
    """points: (N,3) 공간 좌표. → [{"center": [x,y], "size": [w,d], "h": 높이, "area": ㎡, "points": 점 수}]"""
    room = Z.room_poly(space)
    inner = room.buffer(-WALL_MARGIN)
    p = points[(points[:, 2] > Z_LOW) & (points[:, 2] < Z_HIGH)]
    p = p[shapely.contains_xy(inner, p[:, 0], p[:, 1])]
    x0, y0, x1, y1 = room.bounds
    nx, ny = math.ceil((x1 - x0) / CELL), math.ceil((y1 - y0) / CELL)
    cnt, _, _ = np.histogram2d(p[:, 1], p[:, 0], bins=[ny, nx], range=[[y0, y0 + ny * CELL], [x0, x0 + nx * CELL]])
    occ = cnt >= MIN_POINTS
    xs = x0 + (np.arange(nx) + 0.5) * CELL
    ys = y0 + (np.arange(ny) + 0.5) * CELL
    X, Y = np.meshgrid(xs, ys)
    known = [Z.column_poly(c) for c in space["columns"]]
    if known_objects:
        known += [Z.obj_poly(o) for o in space["objects"]]
    for g in known:
        occ &= ~shapely.contains_xy(g.buffer(KNOWN_MARGIN), X, Y)
    occ = ndimage.binary_opening(occ, iterations=1)      # 점 몇 개짜리 잡음 제거
    occ = ndimage.binary_closing(occ, iterations=2)      # 같은 물체 사이 틈 메우기
    lab, n = ndimage.label(occ)
    out = []
    for k in range(1, n + 1):
        m = lab == k
        area = m.sum() * CELL * CELL
        if area < MIN_AREA:
            continue
        js, is_ = np.nonzero(m)
        bx0, bx1 = xs[is_.min()] - CELL / 2, xs[is_.max()] + CELL / 2
        by0, by1 = ys[js.min()] - CELL / 2, ys[js.max()] + CELL / 2
        inbox = p[(p[:, 0] >= bx0) & (p[:, 0] <= bx1) & (p[:, 1] >= by0) & (p[:, 1] <= by1)]
        h = float(np.percentile(inbox[:, 2], 95)) if len(inbox) else Z_HIGH
        out.append({"center": [round((bx0 + bx1) / 2, 3), round((by0 + by1) / 2, 3)], "size": [round(bx1 - bx0, 3), round(by1 - by0, 3)],
                    "h": round(h, 2), "area": round(float(area), 2), "points": int(len(inbox))})
    return out


def obstacle_polys(obs):
    return [shapely.geometry.box(o["center"][0] - o["size"][0] / 2, o["center"][1] - o["size"][1] / 2,
                                 o["center"][0] + o["size"][0] / 2, o["center"][1] + o["size"][1] / 2) for o in obs]
