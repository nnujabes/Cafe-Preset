"""배치 연출 비교용 휴리스틱. 안전 규칙·법정 치수와 별개이며 0–1 점수.

혁준 layout-criteria / 20261209_배치_평가: 정렬·반복, 입구에서 주문 위치 인지,
빠른 이용과 안쪽 라운지 분리. 점수 가중치는 팀 설계값이며 연구의 보편 최적값이 아님.
개인 영역·좌석 배치 근거: Robson et al. (2011), Consumers' Responses to Table
Spacing in Restaurants, https://ecommons.cornell.edu/handle/1813/71792
"""
import math

import numpy as np
from shapely.geometry import LineString, Polygon

import zones as Z

ALIGN_TOL = .12  # 설계 비교용 정렬 허용 오차, 안전 치수 아님
TOP_TYPES = ('table_2', 'table_4', 'bar_table')


def evaluate(space, cand):
    fs = cand['furniture']
    tops = [f for f in fs if f['type'] in TOP_TYPES]
    xy = np.array([f['center'][:2] for f in tops], dtype=float).reshape((-1, 2))
    alignment = .5
    rhythm = .5
    if len(xy) >= 2:
        delta = np.abs(xy[:, None] - xy[None, :])
        matched = (delta.min(axis=2) <= ALIGN_TOL) & ~np.eye(len(xy), dtype=bool)
        alignment = float(matched.any(axis=1).mean())
        regular = []
        # 같은 줄에서 같은 역할·크기의 상판 간격만 비교. 서로 다른 구역은 섞지 않음.
        for axis in (0, 1):
            seen = set()
            for i, f in enumerate(tops):
                ids = tuple(j for j, g in enumerate(tops)
                            if g['type'] == f['type'] and
                            np.max(np.abs(np.array(g['size'][:2]) - f['size'][:2])) <= .1 and
                            abs(xy[j, axis] - xy[i, axis]) <= ALIGN_TOL)
                if len(ids) < 3 or ids in seen:
                    continue
                seen.add(ids)
                gaps = np.diff(np.sort(xy[list(ids), 1 - axis]))
                gaps = gaps[gaps > ALIGN_TOL]
                if len(gaps) >= 2:
                    regular.append(max(0., 1. - float(gaps.std() / gaps.mean())))
        if regular:
            rhythm = sum(regular) / len(regular)

    room = Polygon(space['room']['polygon'])
    ent = Z.entrance_door(space)
    entry = None
    if ent:
        wall = next(w for w in space['walls'] if w['id'] == ent['wall'])
        (ux, uy), (nx, ny), _ = Z.wall_axes(wall)
        entry = (wall['p1'][0] + ux * ent['offset'] + nx * .3,
                 wall['p1'][1] + uy * ent['offset'] + ny * .3)
    quiet_depth = .5
    order_visibility = .5
    if entry:
        far = max(math.dist(entry, p) for p in space['room']['polygon'])
        lounge = [f for f in fs if f['type'] == 'armchair' or
                  (f['type'] == 'sofa' and f['size'][1] > .6)]
        if lounge:
            quiet_depth = sum(min(1., math.dist(entry, f['center'][:2]) / max(far, 1.))
                              for f in lounge) / len(lounge)
        counters = [f for f in fs if f['type'] == 'counter']
        if counters:
            target = Z.counter_front(counters[0], room).centroid
            sight = LineString([entry, (target.x, target.y)])
            blockers = [Z.obj_poly(f) for f in fs if f['type'] in ('shelf', 'partition', 'curtain')
                        and f['size'][2] >= 1.2]
            order_visibility = float(room.buffer(1e-6).covers(sight) and
                                     not any(sight.intersects(b) for b in blockers))

    # 화이트·빈티지의 반복 질서, 모던의 안쪽 머무름 구역. 필수 동선과 별개인 비교용.
    style = cand.get('style')
    if style == 'modern':
        total = .30 * alignment + .20 * rhythm + .30 * quiet_depth + .20 * order_visibility
    else:
        total = .45 * alignment + .30 * rhythm + .25 * order_visibility
    return {'score': round(total, 6), 'alignment': alignment, 'rhythm': rhythm,
            'quiet_depth': quiet_depth, 'order_visibility': order_visibility}
