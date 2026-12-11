"""Compact coffee kitchen: a staff-only room/zone behind the serving counter.

The basic profile does not install a restaurant's full equipment inventory.
Clearance numbers here are project design targets, not legal certification.
"""
import math

from shapely.geometry import LineString, Point, Polygon

import zones as Z
import rules as R

ENTRY = 1.0
SCREEN_H = 1.3
SCREEN_T = .08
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
    if actual_gap < R.STAFF_ENTRY + .05:
        raise ValueError('카운터 뒤 주방의 직원 통로를 확보할 수 없어요. 카운터 위치를 먼저 검토해야 해요.')
    gap = min(actual_gap, 1.2)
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
        front, rear = depth/2 + .06, back-gap + .001
        polygon = Polygon([at(left, front), at(right, front), at(right, rear), at(left, rear)])
        if not room.buffer(.005).covers(polygon):
            continue
        if any(polygon.intersection(g).area > .02 for g in hard + doors):
            continue
        # No extra opaque screen in front of the existing serving counter.
        segments = []
        ext_a, ext_b = (length/2, hi) if direction == 1 else (lo, -length/2)
        if ext_b - ext_a > .05:
            segments.append((at(ext_a, front), at(ext_b, front)))
        closed = right if enter_lo else left
        entry_x = left if enter_lo else right
        segments.append((at(closed, front), at(closed, rear)))
        if actual_gap > gap + .1:
            segments.append((at(left, rear), at(right, rear)))
        # A real 1 m opening in the staff-side end. No solid door panel blocks it.
        segments.append((at(entry_x, front), at(entry_x, rear + ENTRY)))
        screens = [{'id': f'new_wall_{i}', 'kind': 'kitchen', 'p1': a, 'p2': b,
                    'h': min(SCREEN_H, space['room']['ceiling_h']), 'thickness': SCREEN_T,
                    'material': 'wall_gypsum', 'door': None}
                   for i, (a, b) in enumerate(segments) if Point(a).distance(Point(b)) > .05]
        return {'counter_id': counter['id'], 'polygon': list(map(list, polygon.exterior.coords))[:-1],
                'entry': [at(entry_x, rear), at(entry_x, rear+ENTRY)],
                'profile': 'coffee_basic', 'staff_count': 1, 'service_span': [lo, hi],
                'screens': screens}
    raise ValueError('현재 카운터 뒤에 작업·세척·직원 출입을 갖춘 별도 주방을 확보하지 못했어요. 카운터 위치 조정이 필요해요.')


def equipment(space):
    kitchen = space['kitchen']
    counter, room, c, u, f, length, depth, at = frame(space)
    lo, hi = kitchen['service_span']
    x = lo
    result = []
    rot = math.degrees(math.atan2(f[0], -f[1])) % 360  # staff-facing = -f
    for kind, w, d, h in UNITS:
        mid = x + w/2
        inside_counter = mid-w/2 >= -length/2-1e-6 and mid+w/2 <= length/2+1e-6
        center = at(mid, 0)
        result.append({'kind': kind, 'name': NAMES[kind], 'center': [*center, h/2],
                       'size': [w, min(d, depth-.04), h], 'rot_z': rot,
                       'region': 'under_counter' if inside_counter else 'kitchen'})
        x += w
    # Leave the center of the bar for espresso production; utilities use an end.
    center = at(min(length/2-.25, hi-.25), 0)
    top = counter['center'][2] + counter['size'][2]/2
    result.append({'kind': 'water_station', 'name': NAMES['water_station'],
                   'center': [*center, top+.25], 'size': [.3, .35, .5],
                   'rot_z': rot, 'region': 'on_counter'})
    center = at(hi-.3, 0)
    result.append({'kind': 'waste_bin', 'name': NAMES['waste_bin'],
                   'center': [*center, .25], 'size': [.25, .35, .5],
                   'rot_z': rot, 'region': 'under_counter'})
    return result, ['커피 중심 소형 주방: 냉장·제빙·세척·손 씻기·제조/수납·정수/온수·폐기물',
                    '대형 냉장고·냉동고·오븐·식기세척기·블렌더·추가 선반은 기본 배치에서 제외']
