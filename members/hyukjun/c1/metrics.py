"""C1 후보의 실제 통로·입구·회전 공간 값. 점검(audit)의 도형 계산과 별개."""
import numpy as np
from scipy import ndimage
from shapely.geometry import Polygon

import layout
import equipment as EQ
import partition as PT
import rules as R
import zones as Z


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
