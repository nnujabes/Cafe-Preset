"""장비 종류 수와 별개로 실제 몸통·주방·카운터·작업 접근을 검사한다."""
import math
from shapely.geometry import LineString, Polygon
import zones as Z
import rules as R


def validate(space, items, candidate=None):
    kitchen=space.get('kitchen')
    if not kitchen:return []  # 이 검사는 별도 주방 스키마에 적용
    errors=[]
    required={'table_fridge','ice_maker','prep_table','bar_sink','hand_sink','water_station','waste_bin'}
    errors.extend('필수 장비 누락: '+name for name in sorted(required-{e.get('kind') for e in items}))
    room=Z.room_poly(space);zone=Polygon(kitchen['polygon'])
    counter=next((o for o in space['objects'] if o['id']==kitchen['counter_id']),None)
    if counter is None:return ['주방 기준 카운터가 없음']
    counter_shape=Z.obj_poly(counter)
    counter_top=counter['center'][2]+counter['size'][2]/2
    walls=[(LineString([w['p1'],w['p2']]).buffer(w['thickness']/2,cap_style=2),w['h'])
           for w in kitchen['screens']]
    columns=[Z.column_poly(c) for c in space['columns']]
    fixed=[Z.obj_poly(o) for o in space['objects'] if o['type']=='showcase']
    bodies=[]
    for index,e in enumerate(items):
        name=e.get('kind',str(index))
        try:
            if not all(math.isfinite(x) for x in [*e['center'],*e['size'],e['rot_z']]):raise ValueError()
            if len(e['center'])!=3 or len(e['size'])!=3 or min(e['size'])<=0:raise ValueError()
            shape=Z.obj_poly(e);low=e['center'][2]-e['size'][2]/2;high=low+e['size'][2]
        except (ValueError,TypeError,KeyError,IndexError):
            errors.append(name+': 장비 치수·좌표가 잘못됨');continue
        bodies.append((e,shape,low,high))
        if low < -.01 or high > space['room']['ceiling_h']+.01:errors.append(name+': 높이가 실내 범위를 벗어남')
        if not room.buffer(.001).covers(shape):errors.append(name+': 매장 밖으로 나감')
        if not zone.buffer(.001).covers(shape):errors.append(name+': 주방 밖으로 나감')
        if any(shape.intersection(p).area>.005 for p in columns+fixed):errors.append(name+': 기둥·고정 물체와 겹침')
        if any(low<h-.001 and high>0 and shape.intersection(p).area>.005 for p,h in walls):errors.append(name+': 가벽과 겹침')
        if e['region']=='on_counter':
            if not counter_shape.buffer(.001).covers(shape) or low<counter_top-.01:
                errors.append(name+': 상판 범위를 벗어나거나 카운터 몸통에 들어감')
            if any(q['region']=='under_counter' and q['kind'] in ('bar_sink','hand_sink') and shape.intersection(Z.obj_poly(q)).area>.005
                   for q in items):
                errors.append(name+': 개수대 위를 막음')
        elif e['region']=='under_counter':
            parents=[counter]+[q for q in items if q['kind']=='prep_table' and q is not e]
            if not any(Z.obj_poly(q).buffer(.001).covers(shape) and high<=q['center'][2]+q['size'][2]/2+.01
                       for q in parents):
                errors.append(name+': 카운터·작업대 아래에 들어가지 않음')
        elif e['region']=='kitchen':
            if shape.intersection(counter_shape).area>.005:errors.append(name+': 카운터 몸통과 겹침')
        else:errors.append(name+': 별도 주방의 배치 구역이 잘못됨')
    for i,(a,pa,la,ha) in enumerate(bodies):
        for b,pb,lb,hb in bodies[i+1:]:
            if min(ha,hb)-max(la,lb)<=.01 or pa.intersection(pb).area<=.005:continue
            pair={a['kind'],b['kind']}
            if pair=={'waste_bin','prep_table'}:
                child,pc,hc=(a,pa,ha) if a['kind']=='waste_bin' else (b,pb,hb)
                parent,pp,hp=(b,pb,hb) if a['kind']=='waste_bin' else (a,pa,ha)
                if child['region']=='under_counter' and pp.buffer(.001).covers(pc) and hc<=hp+.01:continue
            errors.append(a['kind']+' / '+b['kind']+': 장비 몸통이 서로 겹침')
    if LineString(kitchen['entry']).length<R.STAFF_ENTRY-.001:errors.append('직원 출입구 폭 부족')
    if not errors:
        import metrics
        if metrics.staff_access(space,candidate or {'furniture':space['objects']},equipment_override=items) is False:
            errors.append('직원 출입구에서 각 장비 작업 위치까지 접근 불가')
    return errors
