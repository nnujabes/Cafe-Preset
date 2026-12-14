"""탁자 확대: 그 자리에서 안 되면 고른 탁자 세트만 조금 옮겨 봄 (12.14 혁준: 주변 가구는 옮기거나 빼지 않음).

찾는 동안 원본 상태는 바꾸지 않음.
"""
import copy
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
    def attempt(moves):
        if time.monotonic()>=deadline or time.process_time()-started>=8:return None
        items = copy.deepcopy(source)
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
        return {'items': items, 'moved': sorted(moves)}

    selected_group={f['id'] for f in st.group(target)}
    for step in (.15,.3,.6):
        for offset in ((step,0),(-step,0),(0,step),(0,-step)):
            result=attempt({key:offset for key in selected_group})
            if result:return result
    return None
