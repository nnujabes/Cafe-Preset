"""Compact coffee kitchen: a staff-only room/zone behind the serving counter.

The basic profile does not install a restaurant's full equipment inventory.
Clearance numbers here are project design targets, not legal certification.
"""
import copy
import json
import time
from collections import OrderedDict
from threading import RLock
import math

from shapely.geometry import LineString, Point, Polygon

import zones as Z
import rules as R

ENTRY = 1.1  # 0.9 m 실제 통행 폭과 5 cm 격자 오차를 함께 확보
SCREEN_T = .08
WORK_AISLE = 1.2
BACK_DEPTH = .65
MIN_BACK = WORK_AISLE + BACK_DEPTH + .05
REQUIRED = frozenset(('table_fridge', 'ice_maker', 'prep_table', 'bar_sink',
                      'hand_sink', 'water_station', 'waste_bin'))
# 20평 넘는 별도 주방(profile=coffee_large)에만 더하는 키 큰 유리문 냉장고
TALL_FRIDGE = ('drink_fridge', .75, .65, 1.9)
# A prep counter is also dry storage; no tall stock shelves by default.
UNITS = [('table_fridge', 1.2, .65, .85), ('ice_maker', .6, .65, .85),
         ('prep_table', .6, .65, .85), ('bar_sink', .6, .65, .85),
         ('hand_sink', .45, .65, .85)]
NAMES = {'table_fridge': '하부 우유 냉장고', 'ice_maker': '소형 제빙기',
         'bar_sink': '세척 싱크·피처 린서', 'hand_sink': '손 씻는 개수대',
         'prep_table': '제조 작업대·하부 수납', 'water_station': '정수·온수 장치',
         'waste_bin': '뚜껑 폐기물 용기', 'drink_fridge': '유리문 냉장고 (음료·우유)'}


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


def rear_inset(space, lo, hi, rear):
    """벽 기둥 앞에 장비 줄을 두되 장비와 기둥을 겹치게 하지 않는다."""
    _,_,c,u,f,_,_,_=frame(space)
    inset=.06
    for column in space['columns']:
        points=list(Z.column_poly(column).exterior.coords)
        xs=[(x-c[0])*u[0]+(y-c[1])*u[1] for x,y in points]
        ys=[(x-c[0])*f[0]+(y-c[1])*f[1] for x,y in points]
        if max(xs)>lo and min(xs)<hi and min(ys)<rear+BACK_DEPTH and max(ys)>rear-.02:
            inset=max(inset,max(ys)-rear+.05)
    return inset


def plan(space, equipment_side='rear'):
    import partition as PT
    counter, room, c, u, f, length, depth, at = frame(space)
    back = -depth / 2
    actual_gap = PT.ray(room, at(0, back), (-f[0], -f[1]))
    if actual_gap < WORK_AISLE:
        raise ValueError('카운터 뒤 주방의 직원 통로를 확보할 수 없어요. 카운터 위치를 먼저 검토해야 해요.')
    gap = actual_gap
    # Keep the original fixed counter. Add a short matching service run at one end.
    needed = sum(e[1] for e in UNITS)
    extension = max(0, needed - length)
    walls = {w['id']: w for w in space['walls']}
    doors = [Z.wall_band(walls[o['wall']], R.ENTRANCE_DEPTH if o.get('is_entrance') else R.DOOR_FRONT,
                         o['offset'] - o['w']/2 - .2, o['offset'] + o['w']/2 + .2)
             for o in space['openings'] if o['type'] == 'door']
    attached=[o for o in space['objects'] if o['type']=='showcase'
              and Z.obj_poly(o).distance(Z.obj_poly(counter))<.08
              and abs(math.sin(math.radians(o['rot_z']-counter['rot_z'])))<.01]
    hard = [Z.obj_poly(o) for o in space['objects']
            if o['type'] in ('counter', 'showcase') and o['id'] != counter['id'] and o not in attached]  # 옮길 수 있는 기존 가구는 새 배치에서 빠짐
    hard += PT.inner_walls(space)
    for direction,entry_mode in ((1,'side'),(-1,'side'),(1,'front'),(-1,'front')):
        # 전면 출입은 측면 통로가 특히 비싼 초소형 공간의 대안이다.
        # 넓은 매장은 검증된 측면 출입·주방 벽 배치를 먼저 유지한다.
        if entry_mode=='front' and room.area>35:
            continue
        lo = -length/2 - (extension if direction == -1 else 0)
        hi = length/2 + (extension if direction == 1 else 0)
        service_lo,service_hi=lo,hi
        for show in attached:
            xs=[(x-c[0])*u[0]+(y-c[1])*u[1] for x,y in Z.obj_poly(show).exterior.coords]
            lo=min(lo,min(xs));hi=max(hi,max(xs))
        rear=back-gap+.001
        inset=rear_inset(space,service_lo,service_hi,rear)
        minimum=(max(MIN_BACK,WORK_AISLE+BACK_DEPTH+inset) if equipment_side=='rear'
                 else WORK_AISLE+max(0,inset-.06)+.005)
        if actual_gap<minimum-.005 or actual_gap>minimum+.15:continue
        # Staff enter at the end opposite the extension; the counter itself is a boundary.
        enter_lo = direction == 1
        left, right = lo - (ENTRY if enter_lo else .31), hi + (.31 if enter_lo else ENTRY)
        front_open=None
        if entry_mode=='front':
            left,right=lo-.31,hi+.31
            if direction==1:
                right=max(right,length/2+ENTRY+.05)
                front_open=(right-ENTRY,right)
            else:
                left=min(left,-length/2-ENTRY-.05)
                front_open=(left,left+ENTRY)
            if any(max(front_open[0],min((x-c[0])*u[0]+(y-c[1])*u[1] for x,y in Z.obj_poly(show).exterior.coords))
                    < min(front_open[1],max((x-c[0])*u[0]+(y-c[1])*u[1] for x,y in Z.obj_poly(show).exterior.coords))
                   for show in attached):continue
        front, rear = depth/2 + SCREEN_T/2, back-gap + .001
        polygon = Polygon([at(left, front), at(right, front), at(right, rear), at(left, rear)])
        if not room.buffer(.005).covers(polygon):
            continue
        if any(polygon.intersection(g).area > .02 for g in hard + doors):
            continue
        # No extra opaque screen in front of the existing serving counter.
        # 12.14 혁준: 가벽은 카운터와 일체형 → 높이를 상판에 맞춤 (3D는 같은 앞판·상판으로 이어 그림)
        segments = []
        runs=[(-length/2,length/2)]
        if front_open:runs.append(front_open)
        for show in attached:
            xs=[(x-c[0])*u[0]+(y-c[1])*u[1] for x,y in Z.obj_poly(show).exterior.coords]
            runs.append((min(xs),max(xs)))
        cursor=left
        for a,b in sorted(runs):
            if a>cursor+.05:segments.append((at(cursor,front),at(a,front)))
            cursor=max(cursor,b)
        if right>cursor+.05:segments.append((at(cursor,front),at(right,front)))
        closed = right if enter_lo else left
        entry_x = left if enter_lo else right
        segments.append((at(closed, front), at(closed, rear)))
        if front_open:segments.append((at(entry_x,front),at(entry_x,rear)))
        if actual_gap > gap + .1:
            segments.append((at(left, rear), at(right, rear)))
        # Entry opens into the working aisle, not into the rear appliance bodies.
        entry_a = rear + inset + BACK_DEPTH + .02 if equipment_side == 'rear' else rear
        entry_b = entry_a + ENTRY
        outside = -1 if enter_lo else 1
        approach = (Polygon([at(front_open[0],front),at(front_open[1],front),
                             at(front_open[1],front+1.0),at(front_open[0],front+1.0)]) if front_open else
                    Polygon([at(entry_x, entry_a), at(entry_x, entry_b),
                             at(entry_x + outside*1.0, entry_b), at(entry_x + outside*1.0, entry_a)]))
        if not room.buffer(.005).covers(approach) or any(approach.intersection(g).area > .01 for g in hard+doors):
            continue
        if not front_open:
            segments.extend([(at(entry_x, front), at(entry_x, entry_b)),
                             (at(entry_x, rear), at(entry_x, entry_a))])
        # 짧은 조각을 조용히 없애면 주방에 틈이 난다. 다른 출입 위치를 탐색한다.
        if any(.05 < Point(a).distance(Point(b)) < .3-1e-6 for a,b in segments):
            continue
        screens = [{'id': f'new_wall_{i}', 'kind': 'kitchen', 'p1': a, 'p2': b,
                    'h': round(min(counter['center'][2]+counter['size'][2]/2, space['room']['ceiling_h']), 3), 'thickness': SCREEN_T,
                    'material': 'wall_gypsum', 'door': None}
                   for i, (a, b) in enumerate(segments) if Point(a).distance(Point(b)) > .05]
        return {'counter_id': counter['id'], 'polygon': list(map(list, polygon.exterior.coords))[:-1],
                'entry': ([at(front_open[0],front),at(front_open[1],front)] if front_open else
                          [at(entry_x, entry_a), at(entry_x, entry_b)]),
                'profile': 'coffee_basic', 'staff_count': 1, 'service_span': [service_lo, service_hi],
                'screens': screens, 'equipment_side': equipment_side,
                'entry_approach': list(map(list, approach.exterior.coords))[:-1]}
    raise ValueError('현재 카운터 뒤에 작업·세척·직원 출입을 갖춘 별도 주방을 확보하지 못했어요. 카운터 위치 조정이 필요해요.')


def prepare(space):
    """기본 주방을 정한 뒤, 빠진 쇼케이스를 붙이고 20평 넘는 매장이면 큰 냉장고를 더한다."""
    source = space
    space, note = _prepare(source)
    space, note, show = _add_showcase(source, space, note)
    space, more = _enlarge(space)
    return space, note + show + more


def _add_showcase(source, space, note):
    """쇼케이스가 빠졌으면 정해진 카운터 끝에 붙여 보고, 안 되면 0.9 m 폭으로 카운터 자리까지 다시 찾는다.

    12.14 혁준: 카운터 옆 쇼케이스는 기본. 카운터를 처음 놓을 때 자리가 없었어도 주방을 정하며 옮겨진 뒤에는
    들어가는 매장이 있고(h07), 카운터를 조금 옮겨야 들어가는 매장도 있다(S104)."""
    import counter_place as CP
    has = lambda s: any(o['type'] == 'showcase' for o in s['objects'])
    if has(space) or any(o['type'] == 'showcase' for o in space.get('fixtures', [])):
        return space, note, ''
    show = {'id': 'showcase_0', 'type': 'showcase', 'model': None, 'color': None, 'conf': 1.0,
            'center': [0, 0, CP.SHOW_H/2], 'size': [CP.SHOW_W, CP.SHOW_D, CP.SHOW_H], 'rot_z': 0,
            'placement_source': 'generated'}
    small_store = Z.room_poly(space).area <= 50
    trial, _ = _attach_showcases(space, [show], small=True)
    again = ''
    if not has(trial) and any(o['type'] == 'counter' and o.get('placement_source') == 'generated' for o in source['objects']):
        # 새로 제안한 카운터만 옮긴다. 현장·사용자 카운터는 쇼케이스 때문에 더 옮기지 않음
        base = copy.deepcopy(source)
        base['objects'] = [o for o in base['objects'] if o['type'] != 'showcase'] + [show]
        trial, again = _prepare(base, small=True)
    if not has(trial):
        return space, note, '' if '쇼케이스' in note else ' · 쇼케이스 showcase_0는 출입·장비 여유가 없어 이번 새 제안에서 제외 (카운터 위 케이크)'
    if small_store and not _styles_keep_seats(trial):
        return space, note, ' · 쇼케이스 showcase_0는 앉을 자리가 없어져 이번 새 제안에서 제외 (카운터 위 케이크)'
    return trial, again or _without_omission(note), ' · 케이크 쇼케이스를 카운터 옆에 붙임'


def _without_omission(note):
    """나중에 붙였으면 앞의 '쇼케이스 제외' 안내는 지운다."""
    return ' · '.join(n for n in note.split(' · ') if not ('쇼케이스' in n and '제외' in n))


def _styles_keep_seats(space):
    """소형: 쇼케이스를 둔 채 세 스타일 배치를 실제로 만들어 모두 좌석이 남는지 본다."""
    import equipment as EQ
    import layout
    import partition as PT
    geoms = Z.zone_geoms(space)
    space = {**space, 'zones': Z.zones_json(geoms)}
    parts, blocked, _ = PT.plan(space)
    obstacles = blocked + PT.inner_walls(space) + EQ.bodies(EQ.place(space, {'partitions': parts})[0])
    for style, spec in layout.STYLE_LAYOUT.items():
        goal = max(2, round(layout.seat_target(space['room']['area_m2'])*spec['density']))
        cand, _ = layout.candidate(space, space['zones'], geoms, 'a', style, spec['pattern'], goal,
                                   obstacles=obstacles, gap=spec['gap'], partitions=parts)
        try:
            cand, _ = layout.finalize_generated(space, cand, goal, obstacles=obstacles, partitions=parts)
        except layout.LayoutInfeasible:
            return False
        if not cand['seats']:
            return False
    return True


def _enlarge(space):
    """20평 초과: 주방 출입구 옆 벽에 키 큰 유리문 냉장고를 더한다. 주방 크기·출입구·카운터는 그대로.

    기본 주방과 같은 검사를 통과해야 하고, 못 넣으면 이유를 남긴다."""
    import strategy
    import metrics
    if strategy.classify(space)['size'] not in ('L', 'XL'):
        return space, ''
    if space['kitchen'].get('equipment_side', 'rear') != 'rear':
        return space, ' · 큰 냉장고는 넣지 못함: 폭이 좁아 장비를 카운터 아래에 모은 주방이라 세울 벽이 없음'
    trial = copy.deepcopy(space)
    trial['kitchen']['profile'] = 'coffee_large'
    if not _proposal_clear(trial) or not metrics.staff_access(trial, {'furniture': trial['objects']}):
        return space, ' · 큰 냉장고는 넣지 못함: 직원 통로·기둥·문 여유와 겹침'
    return trial, ' · 유리문 냉장고를 주방 벽에 배치'


def _prepare(space, small=False):
    """주방 우선: 원본은 보존하고, 요청에 따라 카운터를 홀 쪽으로 옮긴 새 제안."""
    if not any(o['type']=='counter' for o in space['objects']):
        return _prepare_single_sided(space, small)
    import partition as PT
    original_counter=next(o for o in space['objects'] if o['type']=='counter')
    original_front=PT.counter_frame(original_counter,Z.room_poly(space))[2]
    showcases=[copy.deepcopy(o) for o in space['objects'] if o['type']=='showcase']
    space=copy.deepcopy(space)
    space['objects']=[o for o in space['objects'] if o['type']!='showcase']
    showcase_fallback=None
    showcase_trials=0
    for turn in (0,90,-90):
        base = copy.deepcopy(space)
        counter = next(o for o in base['objects'] if o['type'] == 'counter')
        counter['rot_z'] = (counter['rot_z'] + turn) % 360
        _, _, _, along, front, _, _, _ = frame(base)
        angle=math.radians(turn)
        expected=(original_front[0]*math.cos(angle)-original_front[1]*math.sin(angle),
                  original_front[0]*math.sin(angle)+original_front[1]*math.cos(angle))
        if sum(a*b for a,b in zip(front,expected)) < .99:
            continue
        projected = [p[0]*along[0]+p[1]*along[1] for p in base['room']['polygon']]
        if max(projected)-min(projected) < sum(e[1] for e in UNITS)+ENTRY+.30:
            continue
        for distance in [0.0]+[sign*n*.1 for n in range(1,31) for sign in (1,-1)]:
            for lateral in [0] + [sign*n*.1 for n in range(1, 31) for sign in (-1, 1)]:
                trial = copy.deepcopy(base)
                trial.pop('kitchen', None)
                counter = next(o for o in trial['objects'] if o['type'] == 'counter')
                counter['center'][0] += front[0]*distance + along[0]*lateral
                counter['center'][1] += front[1]*distance + along[1]*lateral
                if sum(a*b for a,b in zip(frame(trial)[4],front)) < .99:
                    continue
                try:
                    trial['kitchen'] = plan(trial)
                except ValueError:
                    continue
                import metrics
                if not metrics.staff_access(trial, {'furniture': trial['objects']}):
                    continue
                try:
                    trial,show_note=_attach_showcases(trial,showcases,small)
                except ValueError:
                    continue
                if not _proposal_clear(trial):
                    continue
                trial['meta']['schema'] = 'space_json_v1.18 (12.14)'
                proposal=(trial, (f'주방 우선 확보: 카운터 앞뒤 {distance:.1f} m·좌우 {lateral:.1f} m·회전 {turn}° 재계획, '
                                  f'뒤 작업 통로 목표 {WORK_AISLE:.1f} m'+show_note))
                if len([o for o in trial['objects'] if o['type']=='showcase'])<len(showcases):
                    if '착석 공간' in show_note:return proposal
                    showcase_fallback=showcase_fallback or proposal
                    showcase_trials+=1
                    if showcase_trials<16:continue
                    return showcase_fallback
                return proposal
    if showcase_fallback:return showcase_fallback
    fallback=copy.deepcopy(space)
    fallback['objects']+=showcases
    return _prepare_single_sided(fallback, small)


def _proposal_clear(space):
    """손님 가구를 놓기 전에도 주방·주 통로·빈 홀 접근을 확인한다."""
    import metrics
    import safety
    import layout
    import partition
    import dividers
    import kitchen_geometry
    import equipment_check
    base={'furniture':space['objects'],'seats':[],'style':'white_minimal'}
    if kitchen_geometry.validate(space) or equipment_check.validate(space,equipment(space)[0],base):return False
    if not safety.Inspector(space,base).measure(base)['main']:return False
    _,blocked,_=partition.plan(space)
    import equipment as EQ
    p=layout.Planner(space,Z.zone_geoms(space),'w',blocked+partition.inner_walls(space)+EQ.bodies(equipment(space)[0]))
    return dividers._floor_access(p)>=R.HALL_REACH_MIN


def _attach_showcases(space, showcases, small=False):
    """쇼케이스를 옛 자리에 남기지 않고 새 카운터 끝으로 함께 옮긴다."""
    import metrics
    import counter_place as CP
    counter,room,c,u,f,length,depth,at=frame(space)
    notes=[]
    # 소형에서는 쇼케이스 때문에 착석 가능 매장이 0석이 되지 않게 양끝을 비교한다.
    # 주방 필수 장비/통로를 줄이는 대신 선택 시설인 쇼케이스만 새 제안에서 제외한다.
    optional={s['id'] for s in showcases if s.get('placement_source')=='generated'
              and not any(f.get('id')==s['id'] or f.get('type')=='showcase' for f in space.get('fixtures',[]))}
    check_seating=bool(optional) and room.area<=50 and _proposal_clear(space) and _guest_table_possible(space)
    for source in showcases:
        placed=False
        blocked_seating=False
        # 새로 제안하는 쇼케이스는 카운터와 앞뒤 폭이 같다. small 이면 1.2 m 가 안 될 때 0.9 m 도 본다.
        widths=[source['size'][0]]
        if small and widths[0]>CP.SHOW_W_SMALL:widths.append(CP.SHOW_W_SMALL)
        for width,sign in ((w,s) for w in widths for s in (1,-1)):
            show=copy.deepcopy(source)
            show['size'][0]=width
            if source['id'] in optional:show['size'][1]=depth
            show['rot_z']=counter['rot_z']
            show['center'][:2]=at(sign*(length/2+show['size'][0]/2),
                                  (depth-show['size'][1])/2)
            body=Z.obj_poly(show)
            if not room.buffer(.001).covers(body):continue
            if any(body.intersection(Z.column_poly(col)).area>.005 for col in space['columns']):continue
            trial=copy.deepcopy(space);trial['objects'].append(show)
            try:
                trial['kitchen']=plan(trial,space['kitchen'].get('equipment_side','rear'))
            except ValueError:
                continue
            if any(body.intersection(LineString([w['p1'],w['p2']]).buffer(w['thickness']/2)).area>.005
                   for w in trial['kitchen']['screens']):continue
            import equipment_check
            if equipment_check.validate(trial,equipment(trial)[0],{'furniture':trial['objects']}):continue
            if not metrics.staff_access(trial,{'furniture':trial['objects']}):continue
            if source['id'] in optional and not _proposal_clear(trial):continue
            if source['id'] in optional and check_seating and not _guest_table_possible(trial):
                blocked_seating=True
                continue
            space=trial;placed=True;break
        if not placed and source['id'] not in optional:
            raise ValueError(f"현장 쇼케이스 {source['id']}를 보존하면서 주방 출입을 확보하지 못했어요. 위치 검토가 필요해요.")
        notes.append('쇼케이스를 카운터 끝으로 함께 이동' if placed else
                     f"쇼케이스 {source['id']}는 {'착석 공간을 모두 막아' if blocked_seating else '출입·장비 여유가 없어'} 이번 새 제안에서 제외 (원본 보존)")
    return space,(' · '+' · '.join(notes)) if notes else ''


_GUEST_TABLE_CACHE=OrderedDict()
_GUEST_TABLE_LOCK=RLock()

def _guest_table_possible(space):
    # 모든 실제 조건이 같은 주방만 공유한다. 좌표 반올림·스타일별 추정 캐시는 하지 않는다.
    key=json.dumps(space,sort_keys=True,separators=(',',':'),ensure_ascii=False)
    with _GUEST_TABLE_LOCK:
        if key in _GUEST_TABLE_CACHE:
            _GUEST_TABLE_CACHE.move_to_end(key)
            return _GUEST_TABLE_CACHE[key]
    start=time.monotonic()
    result=_find_guest_table(space)
    # 시간 상한에 걸린 실패는 공간 불가로 굳혀 저장하지 않는다.
    if result or time.monotonic()-start<7:
        with _GUEST_TABLE_LOCK:
            _GUEST_TABLE_CACHE[key]=result
            while len(_GUEST_TABLE_CACHE)>128:_GUEST_TABLE_CACHE.popitem(last=False)
    return result

def _find_guest_table(space):
    """고정 주방을 유지한 채 실제 수정 엔진으로 2인석 하나를 놓을 수 있는지 확인."""
    import modify
    import layout
    import safety
    import metrics
    seed={'style':'white_minimal','furniture':space['objects'],'seats':[],'revision':1}
    state=modify.State(space,seed)
    table=state.place('table_2')
    if not isinstance(table,dict):return False
    trial={**seed,'furniture':space['objects']+[table],
           'seats':[{'pos':p,'furniture':table['id']} for p in layout.seat_points(table)]}
    return (safety.Inspector(space,trial).measure(trial)['penalty']==0
            and metrics.staff_access(space,trial) is not False)

def seating_review_note(space):
    if any(o['type']=='showcase' and o.get('placement_source')!='generated' for o in space['objects']):
        return ('현장 쇼케이스는 그대로 보존했어요. 쇼케이스 위치를 조정할 수 있는지 확인한 뒤 '
                '좌석 배치를 다시 검토해 주세요. 임의로 치우지는 않았어요.')
    return '주방·주문 대기·통로를 유지한 착석 자리를 찾지 못했어요. 고정 설비 위치를 검토해 주세요.'


def _prepare_single_sided(space, small=False):
    """좁은 매장: 카운터를 긴 벽과 나란히 두고 하부에 장비를 통합한다."""
    room = Z.room_poly(space)
    original = next((o for o in space['objects'] if o['type'] == 'counter'),None)
    if original is None:
        space=copy.deepcopy(space)
        original={'id':'counter_0','type':'counter','model':None,'color':None,'conf':1.0,
                  'center':[room.centroid.x,room.centroid.y,.5],'size':[sum(e[1] for e in UNITS),.7,1.0],'rot_z':0,
                  'placement_source':'generated'}
        space['objects'].append(original)
    showcases=[copy.deepcopy(o) for o in space['objects'] if o['type']=='showcase']
    space=copy.deepcopy(space);space['objects']=[o for o in space['objects'] if o['type']!='showcase']
    length = max(original['size'][0], sum(e[1] for e in UNITS))
    depth = max(.7, original['size'][1])
    entrance = Z.entrance_door(space)
    entrance_wall = next(w for w in space['walls'] if entrance and w['id'] == entrance['wall']) if entrance else None
    center_entry = LineString([entrance_wall['p1'], entrance_wall['p2']]).interpolate(entrance['offset']) if entrance else room.centroid
    options = []
    showcase_fallback=None
    showcase_trials=0
    for wall in space['walls']:
        if wall.get('neighbor') == 'inner':
            continue
        u, inward, total = Z.wall_axes(wall)
        if total < length + ENTRY + 1.3:
            continue
        for index in range(int(total*4)+1):
            t = index*.25
            for margin in ((.025,.005,.675,.655) if space['columns'] else (.025,.005)):
                offset = WORK_AISLE + margin + depth/2
                center = [wall['p1'][0]+u[0]*t+inward[0]*offset,
                          wall['p1'][1]+u[1]*t+inward[1]*offset]
                options.append((-Point(center).distance(center_entry), wall, center, math.degrees(math.atan2(u[1], u[0]))%360))
    for _, wall, center, angle in sorted(options, key=lambda o: o[0]):
        trial = copy.deepcopy(space)
        trial.pop('kitchen', None)
        counter = next(o for o in trial['objects'] if o['type'] == 'counter')
        counter['center'][:2] = center
        counter['size'][:2] = [length, depth]
        counter['rot_z'] = angle
        if sum(a*b for a,b in zip(frame(trial)[4],Z.wall_axes(wall)[1])) < .99:
            continue
        try:
            trial['kitchen'] = plan(trial, equipment_side='counter')
        except ValueError:
            continue
        import metrics
        if not metrics.staff_access(trial, {'furniture': trial['objects']}):
            continue
        try:
            trial,show_note=_attach_showcases(trial,showcases,small)
        except ValueError:
            continue
        if not _proposal_clear(trial):continue
        trial['meta']['schema'] = 'space_json_v1.18 (12.14)'
        proposal=(trial,'좁은 매장: 긴 벽을 따라 세로 카운터·하부 필수 장비·뒤 직원 작업 통로를 확보'+show_note)
        if len([o for o in trial['objects'] if o['type']=='showcase'])<len(showcases):
            if '착석 공간' in show_note:return proposal
            showcase_fallback=showcase_fallback or proposal
            showcase_trials+=1
            if showcase_trials<16:continue
            return showcase_fallback
        return proposal
    if showcase_fallback:return showcase_fallback
    raise ValueError('필수 장비와 직원 출입을 갖춘 주방을 찾지 못했어요. 카운터·문·기둥 위치를 검토해야 해요.')


def equipment(space):
    kitchen = space['kitchen']
    counter, room, c, u, f, length, depth, at = frame(space)
    lo, hi = kitchen['service_span']
    x = lo
    result = []
    integrated = kitchen.get('equipment_side') == 'counter'
    rot = math.degrees(math.atan2(f[0], -f[1]) if integrated else math.atan2(-f[0], f[1])) % 360
    # Rear boundary is expressed in the counter's local coordinates.
    rear = min((p[0]-c[0])*f[0] + (p[1]-c[1])*f[1] for p in kitchen['polygon'])
    inset=rear_inset(space,lo,hi,rear)
    units = sorted(UNITS, key=lambda e: ['prep_table','ice_maker','table_fridge','bar_sink','hand_sink'].index(e[0])) if integrated else UNITS
    for kind, w, d, h in units:
        mid = x + w/2
        center = at(mid, 0 if integrated else rear + inset + d/2)
        result.append({'kind': kind, 'name': NAMES[kind], 'center': [*center, h/2],
                       'size': [w, d, h], 'rot_z': rot, 'region': 'under_counter' if integrated else 'kitchen'})
        x += w
    if kitchen.get('profile') == 'coffee_large':
        result.append(_tall_fridge(space, result, rear + inset, rot, at, u))
    # Leave the center of the bar for espresso production; utilities use an end.
    # 12.14: 통합 카운터는 hi 쪽 끝이 개수대라, 정수기는 반대쪽 마른 끝(작업대 위)에 둔다.
    center = at(max(-length/2, lo)+.2 if integrated else min(length/2-.25, hi-.25), 0)
    top = counter['center'][2] + counter['size'][2]/2
    result.append({'kind': 'water_station', 'name': NAMES['water_station'],
                   'center': [*center, top+.25], 'size': [.3, .35, .5],
                   'rot_z': rot if integrated else (rot+180)%360, 'region': 'on_counter'})
    prep = next(e for e in result if e['kind'] == 'prep_table')
    center = prep['center'][:2]
    result.append({'kind': 'waste_bin', 'name': NAMES['waste_bin'],
                   'center': [*center, .25], 'size': [.25, .35, .5],
                   'rot_z': rot, 'region': 'under_counter'})
    return result, ['커피 중심 소형 주방: 냉장·제빙·세척·손 씻기·제조/수납·정수/온수·폐기물',
                    ('유리문 냉장고 포함, 냉동고·오븐·식기세척기·블렌더·추가 선반은' if kitchen.get('profile') == 'coffee_large'
                     else '대형 냉장고·냉동고·오븐·식기세척기·블렌더·추가 선반은') + ' 기본 배치에서 제외']


def _tall_fridge(space, row, back, rot, at, u):
    """장비 줄에서 직원 출입구 쪽 끝. 그 벽에 창이 있으면 줄을 밀고 반대쪽 끝에 세운다."""
    kind, w, d, h = TALL_FRIDGE
    origin = at(0, 0)
    def lx(p):
        return (p[0]-origin[0])*u[0] + (p[1]-origin[1])*u[1]
    entry_x = lx(space['kitchen']['entry'][0])
    lo = min(lx(e['center'])-e['size'][0]/2 for e in row)
    hi = max(lx(e['center'])+e['size'][0]/2 for e in row)
    sign = 1 if entry_x > (lo+hi)/2 else -1
    item = {'kind': kind, 'name': NAMES[kind], 'size': [w, d, h], 'rot_z': rot, 'region': 'kitchen'}
    def put(x):
        return {**item, 'center': [*at(x, back+d/2), h/2]}
    near = put(hi+w/2 if sign > 0 else lo-w/2)
    far = put((lo if sign > 0 else hi) + sign*w/2)
    walls = {o['id']: o for o in space['walls']}
    glass = [Z.wall_band(walls[o['wall']], d+.2, o['offset']-o['w']/2, o['offset']+o['w']/2)
             for o in space['openings'] if o['type'] in ('window', 'glass_front')]
    covers = lambda e: any(Z.obj_poly(e).intersection(g).area > .02 for g in glass)
    if covers(near) and not covers(far):
        for e in row:
            e['center'][0] += sign*w*u[0]
            e['center'][1] += sign*w*u[1]
        return far
    return near


def check_inventory(items):
    """필수 장비는 자리 부족을 이유로 조용히 생략하지 않는다."""
    missing = REQUIRED - {item['kind'] for item in items}
    return [f'필수 주방 장비 누락: {NAMES[kind]}' for kind in sorted(missing)]
