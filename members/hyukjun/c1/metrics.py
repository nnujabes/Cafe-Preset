"""C1 후보의 실제 통로·입구·회전 공간 값. 점검(audit)의 도형 계산과 별개."""
import math
import numpy as np
from scipy import ndimage
from shapely.geometry import Polygon, LineString

import layout
import equipment as EQ
import partition as PT
import rules as R
import zones as Z


def staff_access(space, cand, equipment_override=None):
    """작업 구역 예약과 별개로 실제 물체·장비만 놓고 직원 진입 여부를 잼.

    좌석 REACH 완화를 쓰지 않음: 직원은 카운터 뒤 통로 중심까지 실제로 들어가야 함.
    """
    cnt = next((o for o in space['objects'] if o['type'] == 'counter'), None)
    if not cnt:
        return None
    walls = list(PT.inner_walls(space))
    for wall in (space.get('kitchen') or {}).get('screens', []):
        walls.append(LineString([wall['p1'], wall['p2']]).buffer(wall['thickness']/2, cap_style=2))
    g = layout.Grid(space, Z.zone_geoms(space), walls)
    bodies = [Z.obj_poly(f) for f in cand['furniture']
              if f['type'] not in ('counter', 'showcase', 'rug', 'pendant_light', 'pet_gate')]
    equipment = equipment_override
    if equipment is None:
        equipment, _ = EQ.place(space, cand)
    bodies += [Z.obj_poly(e) for e in equipment if e['region'] not in ('on_counter', 'under_counter')
               and e['kind'] != 'wall_shelf']
    free = g.inside & ~g.solid & ~g.raster(bodies)
    walk = free & (ndimage.distance_transform_edt(free) * layout.CELL - layout.CELL / 2
                   >= R.STAFF_ENTRY / 2 - 1e-9)
    labels, _ = ndimage.label(walk)
    start = np.unique(labels[g.entrance & walk])
    connected = np.isin(labels, start[start > 0])
    if space.get('kitchen'):
        for item in equipment:
            if item['kind'] in ('water_station', 'waste_bin'):
                continue
            angle = math.radians(item['rot_z'])
            off = max(item['size'][1], cnt['size'][1]) / 2 + R.STAFF_ENTRY / 2
            y, x = g.ij(item['center'][0] - math.sin(angle)*off,
                        item['center'][1] + math.cos(angle)*off)
            if not (0 <= y < g.ny and 0 <= x < g.nx) or not connected[max(0,y-1):y+2,max(0,x-1):x+2].any():
                return False
        serving_front=PT.counter_frame(cnt,Z.room_poly(space))[2]
        for show in (o for o in space['objects'] if o['type']=='showcase'):
            off=show['size'][1]/2+R.STAFF_ENTRY/2
            j,i=g.ij(show['center'][0]-serving_front[0]*off,show['center'][1]-serving_front[1]*off)
            if not (0<=j<g.ny and 0<=i<g.nx) or not connected[max(0,j-1):j+2,max(0,i-1):i+2].any():
                return False
    center, _, front, _, depth = PT.counter_frame(cnt, Z.room_poly(space))
    off = depth / 2 + R.BARISTA_AISLE / 2
    j, i = g.ij(center[0] - front[0] * off, center[1] - front[1] * off)
    if not (0 <= j < g.ny and 0 <= i < g.nx):
        return False
    return bool(connected[max(0, j - 1):j + 2, max(0, i - 1):i + 2].any())


def measure(space, cand):
    geoms = Z.zone_geoms(space)
    _, blocked, _ = PT.plan(space)
    p = layout.Planner(space, geoms, 'w', list(blocked) + PT.inner_walls(space))
    g = p.g
    furniture = [f for f in cand['furniture'] if f['type'] not in ('counter', 'showcase', 'rug', 'pendant_light')]
    p.furn = g.raster([Z.obj_poly(f) for f in furniture])
    equipment, _ = EQ.place(space, cand)
    equipment_bodies = [Z.obj_poly(e) for e in equipment
                        if e['region'] not in ('on_counter', 'under_counter') and e['kind'] != 'wall_shelf']
    g.solid |= g.raster(equipment_bodies)
    # 최대 3 m까지 5 cm 단위로 실제 통과 폭을 잼. 예약한 폭을 그대로 쓰지 않음.
    main = None
    if geoms.get('counter'):
        c = geoms['counter'][0].centroid
        lo, hi = 0, 60
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if p.reachable([(c.x, c.y)], p.furn, mid * layout.CELL / 2):
                lo = mid
            else:
                hi = mid - 1
        main = round(lo * layout.CELL, 2)
    entrance = Z.entrance_door(space)
    clear = None
    if entrance:
        wall = next(w for w in space['walls'] if w['id'] == entrance['wall'])
        (ux, uy), (nx, ny), _ = Z.wall_axes(wall)
        x = wall['p1'][0] + ux * entrance['offset']
        y = wall['p1'][1] + uy * entrance['offset']
        bodies = [Z.obj_poly(o) for o in space['objects'] if o['type'] in layout.FIXED]
        bodies += [Z.column_poly(c) for c in space['columns']] + [Z.obj_poly(f) for f in furniture]
        bodies += equipment_bodies
        clear = 0.0
        half = entrance['w'] / 2 + R.ENTRANCE_SIDE
        for step in range(1, 61):
            depth = step * layout.CELL
            rect = Polygon([(x - ux * half, y - uy * half), (x + ux * half, y + uy * half),
                            (x + ux * half + nx * depth, y + uy * half + ny * depth),
                            (x - ux * half + nx * depth, y - uy * half + ny * depth)])
            if not g.room.buffer(1e-6).covers(rect) or any(rect.intersection(b).area > R.OVERLAP_MIN for b in bodies):
                break
            clear = round(depth, 2)
    queue = g.raster([layout.queue_poly(o) for o in space['objects'] if o['type'] == 'counter'])
    occupied = p.furn | queue
    walking = ~p._blocked(occupied, R.AISLE / 2)
    labels, _ = ndimage.label(walking)
    starts = np.unique(labels[walking & g.entrance])
    connected = np.isin(labels, starts[starts > 0])
    radius = ndimage.distance_transform_edt(g.inside & ~g.solid & ~occupied) * layout.CELL - layout.CELL / 2
    centers = connected & ~g.keep & (radius >= R.TURN_D / 2)
    tables = [Z.obj_poly(f) for f in furniture if f['type'] in ('table_2', 'table_4') or
              (f['type'] == 'bar_table' and 0.6 <= f['size'][2] < 0.85)]
    turn = False
    if tables:
        near = ndimage.distance_transform_edt(~g.raster(tables)) * layout.CELL
        turn = bool((centers & (near <= R.TURN_NEAR + R.TURN_D / 2)).any())
    return {'main_aisle_m': main, 'entrance_clear_m': clear, 'wheelchair_turn': bool(turn)}
