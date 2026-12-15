"""카운터·쇼케이스·주방의 위치 관계를 완성 JSON으로 검사한다."""
import math
from shapely.geometry import LineString, Point, Polygon
import zones as Z


def validate(space):
    kitchen=space.get('kitchen')
    if not kitchen:return []
    errors=[];room=Z.room_poly(space);zone=Polygon(kitchen['polygon'])
    counter=next((o for o in space['objects'] if o['id']==kitchen['counter_id']),None)
    if counter is None:return ['주방 기준 카운터 없음']
    if not room.buffer(.005).covers(zone):errors.append('주방 경계가 매장 밖으로 나감')
    if not zone.buffer(.005).covers(Z.obj_poly(counter)):
        errors.append('주방 경계와 기준 카운터 위치가 맞지 않음')
    if zone.boundary.intersection(room.exterior.buffer(.08)).length < .5:
        errors.append('주방이 벽에 연결되지 않음')
    angle=math.radians(counter['rot_z']);normal=(-math.sin(angle),math.cos(angle))
    sign=Z.front_sign(counter,room);front=(normal[0]*sign,normal[1]*sign)
    cx,cy=counter['center'][:2]
    rear=min((x-cx)*front[0]+(y-cy)*front[1] for x,y in kitchen['polygon'])
    p=(cx+front[0]*(rear+.002),cy+front[1]*(rear+.002))
    import partition
    gap=partition.ray(room,p,(-front[0],-front[1]))
    if gap>.20:errors.append(f'주방 뒤에 사용하지 못하는 틈 {gap:.2f} m')
    walls={w['id']:w for w in space['walls']}
    for opening in space['openings']:
        if opening['type']=='glass_front':
            band=Z.wall_band(walls[opening['wall']],1.0,opening['offset']-opening['w']/2,opening['offset']+opening['w']/2)
            if zone.intersection(band).area>.02:errors.append('주방이 유리 전면 1 m 구역을 차지함')
    for show in space['objects']:
        if show['type']!='showcase':continue
        parallel=abs(math.sin(math.radians(show['rot_z']-counter['rot_z'])))<.01
        if Z.obj_poly(show).distance(Z.obj_poly(counter))>.08 or not parallel:
            errors.append(show['id']+': 쇼케이스가 카운터 줄에서 떨어짐')
    return errors
