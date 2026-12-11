"""Compact coffee kitchen: a staff-only room/zone behind the serving counter.

The basic profile does not install a restaurant's full equipment inventory.
Clearance numbers here are project design targets, not legal certification.
"""
import copy
import math

from shapely.geometry import LineString, Point, Polygon

import zones as Z
import rules as R

ENTRY = 1.1  # 0.9 m 실제 통행 폭과 5 cm 격자 오차를 함께 확보
SCREEN_H = 1.3
SCREEN_T = .08
WORK_AISLE = 1.2
BACK_DEPTH = .65
MIN_BACK = WORK_AISLE + BACK_DEPTH + .05
REQUIRED = frozenset(('table_fridge', 'ice_maker', 'prep_table', 'bar_sink',
                      'hand_sink', 'water_station', 'waste_bin'))
# A prep counter is also dry storage; no tall stock shelves by default.
UNITS = [('table_fridge', 1.2, .65, .85), ('ice_maker', .6, .65, .85),
         ('prep_table', .6, .65, .85), ('bar_sink', .6, .65, .85),
         ('hand_sink', .45, .65, .85)]
NAMES = {'table_fridge': '하부 우유 냉장고', 'ice_maker': '소형 제빙기',
         'bar_sink': '세척 싱크·피처 린서', 'hand_sink': '손 씻는 개수대',
         'prep_table': '제조 작업대·하부 수납', 'water_station': '정수·온수 장치',
         'waste_bin': '뚜껑 폐기물 용기'}


def frame(space):
    import partition as PT
    counter = next((o for o in space['objects'] if o['type'] == 'counter'), None)
    if counter is None:
        raise ValueError('카운터가 없어 주방을 계획하지 못했어요.')
    room = Z.room_poly(space)
    c, u, f, length, depth = PT.counter_frame(counter, room)
    def at(x, y):
        return [c[0] + u[0]*x + f[0]*y, c[1] + u[1]*x + f[1]*y]
    return counter, room, c, u, f, length, depth, at


def plan(space):
    import partition as PT
    counter, room, c, u, f, length, depth, at = frame(space)
    back = -depth / 2
    actual_gap = PT.ray(room, at(0, back), (-f[0], -f[1]))
    if actual_gap < MIN_BACK - .005:
        raise ValueError('카운터 뒤 주방의 직원 통로를 확보할 수 없어요. 카운터 위치를 먼저 검토해야 해요.')
    gap = min(actual_gap, MIN_BACK + .1)
    # Keep the original fixed counter. Add a short matching service run at one end.
    needed = sum(e[1] for e in UNITS)
    extension = max(0, needed - length)
    walls = {w['id']: w for w in space['walls']}
    doors = [Z.wall_band(walls[o['wall']], R.ENTRANCE_DEPTH if o.get('is_entrance') else R.DOOR_FRONT,
                         o['offset'] - o['w']/2 - .2, o['offset'] + o['w']/2 + .2)
             for o in space['openings'] if o['type'] == 'door']
    hard = [Z.obj_poly(o) for o in space['objects'] if o['id'] != counter['id']]
    hard += [Z.column_poly(o) for o in space['columns']]
    hard += PT.inner_walls(space)
    for direction in (1, -1):
        lo = -length/2 - (extension if direction == -1 else 0)
        hi = length/2 + (extension if direction == 1 else 0)
        # Staff enter at the end opposite the extension; the counter itself is a boundary.
        enter_lo = direction == 1
        left, right = lo - (ENTRY if enter_lo else .30), hi + (.30 if enter_lo else ENTRY)
        front, rear = depth/2 + SCREEN_T/2, back-gap + .001
        polygon = Polygon([at(left, front), at(right, front), at(right, rear), at(left, rear)])
        if not room.buffer(.005).covers(polygon):
            continue
        if any(polygon.intersection(g).area > .02 for g in hard + doors):
            continue
        # No extra opaque screen in front of the existing serving counter.
        segments = []
        segments.extend([(at(left, front), at(-length/2, front)),
                         (at(length/2, front), at(right, front))])
        closed = right if enter_lo else left
        entry_x = left if enter_lo else right
        segments.append((at(closed, front), at(closed, rear)))
        if actual_gap > gap + .1:
            segments.append((at(left, rear), at(right, rear)))
        # Entry opens into the working aisle, not into the rear appliance bodies.
        entry_a = rear + BACK_DEPTH + .05
        entry_b = entry_a + ENTRY
        outside = -1 if enter_lo else 1
        approach = Polygon([at(entry_x, entry_a), at(entry_x, entry_b),
                            at(entry_x + outside*1.0, entry_b), at(entry_x + outside*1.0, entry_a)])
        if not room.buffer(.005).covers(approach) or any(approach.intersection(g).area > .01 for g in hard):
            continue
        segments.extend([(at(entry_x, front), at(entry_x, entry_b)),
                         (at(entry_x, rear), at(entry_x, entry_a))])
        screens = [{'id': f'new_wall_{i}', 'kind': 'kitchen', 'p1': a, 'p2': b,
                    'h': min(SCREEN_H, space['room']['ceiling_h']), 'thickness': SCREEN_T,
                    'material': 'wall_gypsum', 'door': None}
                   for i, (a, b) in enumerate(segments) if Point(a).distance(Point(b)) > .05]
        return {'counter_id': counter['id'], 'polygon': list(map(list, polygon.exterior.coords))[:-1],
                'entry': [at(entry_x, entry_a), at(entry_x, entry_b)],
                'profile': 'coffee_basic', 'staff_count': 1, 'service_span': [lo, hi],
                'screens': screens}
    raise ValueError('현재 카운터 뒤에 작업·세척·직원 출입을 갖춘 별도 주방을 확보하지 못했어요. 카운터 위치 조정이 필요해요.')


def prepare(space):
    """주방 우선: 원본은 보존하고, 요청에 따라 카운터를 홀 쪽으로 옮긴 새 제안."""
    frame(space)  # 카운터가 없으면 사용자에게 설명할 ValueError
    for turn in (0, 90, -90):
        base = copy.deepcopy(space)
        counter = next(o for o in base['objects'] if o['type'] == 'counter')
        counter['rot_z'] = (counter['rot_z'] + turn) % 360
        _, _, _, along, front, _, _, _ = frame(base)
        projected = [p[0]*along[0]+p[1]*along[1] for p in base['room']['polygon']]
        if max(projected)-min(projected) < sum(e[1] for e in UNITS)+ENTRY+.30:
            continue
        for step in range(31):
            for lateral in [0] + [sign*n*.1 for n in range(1, 31) for sign in (-1, 1)]:
                trial = copy.deepcopy(base)
                trial.pop('kitchen', None)
                counter = next(o for o in trial['objects'] if o['type'] == 'counter')
                distance = step * .1
                counter['center'][0] += front[0]*distance + along[0]*lateral
                counter['center'][1] += front[1]*distance + along[1]*lateral
                try:
                    trial['kitchen'] = plan(trial)
                except ValueError:
                    continue
                import metrics
                if not metrics.staff_access(trial, {'furniture': trial['objects']}):
                    continue
                trial['meta']['schema'] = 'space_json_v1.13 (12.11)'
                return trial, (f'주방 우선 확보: 카운터 앞뒤 {distance:.1f} m·좌우 {lateral:.1f} m·회전 {turn}° 재계획, '
                               f'뒤 작업 통로 목표 {WORK_AISLE:.1f} m')
    raise ValueError('필수 장비와 직원 출입을 갖춘 주방을 찾지 못했어요. 카운터·문·기둥 위치를 검토해야 해요.')


def equipment(space):
    kitchen = space['kitchen']
    counter, room, c, u, f, length, depth, at = frame(space)
    lo, hi = kitchen['service_span']
    x = lo
    result = []
    rot = math.degrees(math.atan2(-f[0], f[1])) % 360  # rear units face the counter
    # Rear boundary is expressed in the counter's local coordinates.
    rear = min((p[0]-c[0])*f[0] + (p[1]-c[1])*f[1] for p in kitchen['polygon'])
    for kind, w, d, h in UNITS:
        mid = x + w/2
        center = at(mid, rear + .03 + d/2)
        result.append({'kind': kind, 'name': NAMES[kind], 'center': [*center, h/2],
                       'size': [w, d, h], 'rot_z': rot, 'region': 'kitchen'})
        x += w
    # Leave the center of the bar for espresso production; utilities use an end.
    center = at(min(length/2-.25, hi-.25), 0)
    top = counter['center'][2] + counter['size'][2]/2
    result.append({'kind': 'water_station', 'name': NAMES['water_station'],
                   'center': [*center, top+.25], 'size': [.3, .35, .5],
                   'rot_z': (rot+180)%360, 'region': 'on_counter'})
    prep = next(e for e in result if e['kind'] == 'prep_table')
    center = prep['center'][:2]
    result.append({'kind': 'waste_bin', 'name': NAMES['waste_bin'],
                   'center': [*center, .25], 'size': [.25, .35, .5],
                   'rot_z': rot, 'region': 'under_counter'})
    return result, ['커피 중심 소형 주방: 냉장·제빙·세척·손 씻기·제조/수납·정수/온수·폐기물',
                    '대형 냉장고·냉동고·오븐·식기세척기·블렌더·추가 선반은 기본 배치에서 제외']


def check_inventory(items):
    """필수 장비는 자리 부족을 이유로 조용히 생략하지 않는다."""
    missing = REQUIRED - {item['kind'] for item in items}
    return [f'필수 주방 장비 누락: {NAMES[kind]}' for kind in sorted(missing)]
