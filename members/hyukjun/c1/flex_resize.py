"""Bounded table enlargement: move neighboring sets, then remove minimal sets.

Never mutates the caller while searching. The selected table is preserved.
"""
import copy
import itertools
import time

import layout
import safety
import zones as Z


def propose(st, cand, target, size):
    import modify
    import metrics
    started=time.process_time()
    deadline=time.monotonic()+15
    source = copy.deepcopy(st.p.items)
    fixed = [f for f in cand['furniture'] if f['type'] in layout.FIXED]
    old_top = copy.deepcopy(target.get('top_size'))
    enlarged = Z.obj_poly({**target, 'size': size})
    groups, used = [], {target['id']}
    for f in sorted(st.p.items, key=lambda f: enlarged.distance(Z.obj_poly(f))):
        if f['id'] in used or f['type'] not in ('table_2', 'table_4', 'sofa', 'armchair', 'bar_table'):
            continue
        if enlarged.distance(Z.obj_poly(f)) > 1.5:
            continue
        group = st.group(f)
        ids = {g['id'] for g in group}
        if target['id'] in ids:
            continue
        used |= ids
        groups.append(ids)
        if len(groups) == 5:
            break

    def attempt(moves, removed):
        if time.monotonic()>=deadline or time.process_time()-started>=8:return None
        items = [copy.deepcopy(f) for f in source if f['id'] not in removed]
        for f in items:
            if f['id'] in moves:
                dx, dy = moves[f['id']]
                f['center'][0] = round(f['center'][0] + dx, 3)
                f['center'][1] = round(f['center'][1] + dy, 3)
            if f['id'] == target['id']:
                f['size'] = list(size)
                if old_top:
                    f['top_size'] = [round(old_top[i] * size[i] / target['size'][i], 3) for i in (0, 1)]
        # 경로 탐색을 다시 만들기 전에 벽·고정물·문·주문 줄 침범을 싸게 거른다.
        for f in items:
            if f['id']!=target['id'] and f['id'] not in moves:continue
            poly=Z.obj_poly(f)
            if not st.p.g.room_cover.contains(poly):return None
            mask=st.p.g.raster([poly])
            if (mask & (st.base[0] | st.primary_keep)).any():return None
        proposal = {**cand, 'furniture': fixed + items}
        trial = modify.State(st.space, proposal)
        for f in trial.p.items:
            if f['id'] == target['id'] or f['id'] in moves:
                if trial.check(f):
                    return None
        proposal['seats'] = [{'id': f's_{i:02}', 'pos': list(pt), 'furniture': f['id']}
                            for i, (f, pt) in enumerate((f, pt) for f in items for pt in layout.seat_points(f))]
        if safety.Inspector(st.space, proposal).measure(proposal)['penalty']:
            return None
        if st.space.get('kitchen') and metrics.staff_access(st.space,proposal) is not True:
            return None
        # The normal resize branch applies the requested size/top once.
        selected = next(f for f in items if f['id'] == target['id'])
        selected['size'] = list(target['size'])
        if old_top:
            selected['top_size'] = old_top
        return {'items': items, 'moved': sorted(moves), 'removed': sorted(removed)}

    offsets = [(dx, dy) for step in (.3, .6, .9) for dx, dy in
               ((step, 0), (-step, 0), (0, step), (0, -step))]
    # Moves preserve seat count and are preferred over deleting another set.
    for group in groups:
        if time.process_time()-started>3:break
        for offset in offsets:
            if time.process_time()-started>3:break
            result = attempt({key: offset for key in group}, set())
            if result:
                return result
    # 통로 예약선·벽 가까운 탁자도, 선택한 세트 자체를 조금 옮겨 확대할 수 있다.
    # 다른 가구를 줄이기 전에 좌석 수를 유지하는 안을 먼저 비교한다.
    selected_group={f['id'] for f in st.group(target)}
    for step in (.15,.3,.6):
        for offset in ((step,0),(-step,0),(0,step),(0,-step)):
            result=attempt({key:offset for key in selected_group},set())
            if result:return result
    # Only seating sets may be removed; fixed equipment and other furniture stay.
    for n in (1, 2):
        combinations = list(itertools.combinations(groups, n))
        combinations.sort(key=lambda gs: sum(f.get('seats', 0) for f in source
                                             if f['id'] in set().union(*gs)))
        for gs in combinations:
            result = attempt({}, set().union(*gs))
            if result:
                return result
    return None
