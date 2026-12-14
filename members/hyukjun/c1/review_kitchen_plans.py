"""C1으로 만든 5개 평면을 간단한 배치 검토 그림으로 저장한다 (3D 없음)."""
import os
for key in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[key] = '1'
import argparse
import copy
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import Polygon
import audit
import counter_place
import equipment as EQ
import kitchen_space as K
import layout
import metrics
import partition as PT
import safety
import synth_to_space
import test_spaces as TS
import zones as Z

FONT = 'C:/Windows/Fonts/malgun.ttf'


def font(size):
    return ImageFont.truetype(FONT, size)


def cases():
    source = TS.spaces()
    # 중소형 범위 안에서 모양·장애물을 바꾼다. 장비 치수는 축소하지 않는다.
    rectangle = TS.spec('review2', 90102, [[0, 0], [12, 0], [12, 6.5], [0, 6.5]],
                        [TS.glass('wall_0', 5.5, 10), TS.door('wall_0', 11, 1.2)],
                        [TS.counter(10.65, 3.8, 90, 2.4)])
    ell = TS.spec('review3', 90103, [[0,0],[12,0],[12,7],[6,7],[6,12],[0,12]],
                  [TS.glass('wall_0',6,10), TS.door('wall_0',1.5,1.2)],
                  [TS.counter(3,8.85,180,2.6)])
    columns = TS.spec('review4', 90104, [[0,0],[10,0],[10,10],[0,10]],
                      [TS.glass('wall_0',5,7),TS.door('wall_0',5,1.4)],
                      [TS.counter(6.5,8.65,180,2.6)],
                      [TS.col(0,3,3),TS.col(1,7,3),TS.col(2,3,6.5),TS.col(3,7,6.5)])
    return [('01','좁고 긴 매장',source['T1'],'white_minimal'),
            ('02','넓고 얕은 매장',rectangle,'white_minimal'),
            ('03','ㄱ자 매장',ell,'vintage_industrial'),
            ('04','기둥이 많은 매장',columns,'modern'),
            ('05','사다리꼴 매장',source['T5'],'vintage_industrial')]


def generate(sp, style):
    original = synth_to_space.convert(sp)
    space, _ = counter_place.ensure(copy.deepcopy(original))
    try:
        space, note = K.prepare(space)
    except ValueError as exc:
        return original, None, {'status':'주방 확보 불가', 'reason':str(exc), 'mandatory':[], 'seats':0, 'tables':0}
    geoms = Z.zone_geoms(space)
    space['zones'] = Z.zones_json(geoms)
    parts, blocked, _ = PT.plan(space)
    units, _ = EQ.place(space, {'partitions':parts})
    spec = layout.STYLE_LAYOUT[style]
    # 주방을 예약한 뒤 남은 공간에 C1 스타일 패턴을 적용한다. 개수는 결과로 보고한다.
    goal = round(layout.seat_target(space['room']['area_m2']) * spec['density'])
    cand, _ = layout.candidate(space, space['zones'], geoms, 'a', style, spec['pattern'], goal,
                                obstacles=blocked + PT.inner_walls(space) + EQ.bodies(units),
                                gap=spec['gap'], partitions=parts)
    cand, repair_notes = layout.finalize_generated(space,cand,goal,
        obstacles=blocked + PT.inner_walls(space) + EQ.bodies(units),partitions=parts)
    cand['metrics'].update(metrics.measure(space,cand))
    failures, _ = audit.audit_cand(sp,space,cand,0,True)
    mandatory = [p for p in failures if p[0] in audit.MUST_CHECKS]
    schema = []
    for name,value in [('space',space),('candidate',cand)]:
        audit.VS.errs.clear()
        audit.VS.shape_check(value,name,audit.VS.schema(name+'.schema.json'))
        schema.extend(audit.VS.errs)
    if not metrics.staff_access(space,cand):
        mandatory.append(('직원 출입','각 장비 접근 실패'))
    mandatory.extend(('형식',e) for e in schema)
    mandatory.extend(('주방 필수 장비',e) for e in K.check_inventory(units))
    tables = sum(f['type'] in ('table_2','table_4','bar_table') for f in cand['furniture'])
    status=('좌석 없음 · 포장형 검토 필요' if not cand['seats'] else
            'C1 필수 검사 통과' if not mandatory else '검토 필요')
    if not cand['seats']:
        note += ' · '+K.seating_review_note(space)
    return space,cand, {'status':status, 'reason':note,
                       'mandatory':mandatory, 'advisory':failures, 'notes':repair_notes,
                       'seats':len(cand['seats']), 'tables':tables,
                       'kitchen_m2':round(Polygon(space['kitchen']['polygon']).area,1)}


def draw(path, number, title, space, cand, result):
    im = Image.new('RGB',(1400,1000),'#faf9f6')
    d = ImageDraw.Draw(im)
    d.text((45,24),f'{number}  {title}',font=font(31),fill='#282c2b')
    area=space['room']['area_m2']
    d.text((45,70),f'{area:.1f}㎡  ·  주방·카운터 먼저 → 테이블 배치 → 최종 개수',font=font(20),fill='#666')
    x0,y0,x1,y1=Z.room_poly(space).bounds
    scale=min(830/(x1-x0),720/(y1-y0))
    ox=45+(870-(x1-x0)*scale)/2
    oy=140+(720-(y1-y0)*scale)/2
    def at(p):return (ox+(p[0]-x0)*scale,oy+(y1-p[1])*scale)
    def poly(points,fill,outline='#555',width=1):
        d.polygon([at(p) for p in points],fill=fill)
        d.line([at(p) for p in list(points)+[points[0]]],fill=outline,width=width)
    poly(space['room']['polygon'],'#ffffff','#303837',4)
    kitchen=space.get('kitchen')
    if kitchen:
        poly(kitchen['polygon'],'#e7eee8','#8ea797',2)
        center=Polygon(kitchen['polygon']).centroid
        px,py=at((center.x,center.y))
        d.text((px-30,py), '주방',font=font(19),fill='#405d47')
    for column in space['columns']:
        poly(list(Z.column_poly(column).exterior.coords)[:-1],'#4d5358')
    furniture=cand['furniture'] if cand else space['objects']
    for item in furniture:
        kind=item['type']
        if kind in ('plant','pendant_light','rug','curtain'):continue
        if kind in ('table_2','table_4'):
            tw,td=item.get('top_size') or ([.7,.7] if kind=='table_2' else [1.2,.8])
            shape=dict(item,size=[tw,td,.75])
            poly(list(Z.obj_poly(shape).exterior.coords)[:-1],'#ead8b7','#967c52',2)
            for x,y in layout.seat_points(item):
                a,b=at((x,y)); r=max(3,.15*scale)
                d.ellipse((a-r,b-r,a+r,b+r),fill='#c5ae87',outline='#967c52')
        else:
            fill='#99816d' if kind=='counter' else '#d2d0ca'
            poly(list(Z.obj_poly(item).exterior.coords)[:-1],fill,'#5b625c',2)
            if kind=='counter' and (kitchen or {}).get('equipment_side') != 'counter':
                px,py=at(item['center']);d.text((px-28,py-9),'카운터',font=font(15),fill='white')
    for wall in (kitchen or {}).get('screens',[]):
        d.line([at(wall['p1']),at(wall['p2'])],fill='#344f41',width=max(4,int(wall['thickness']*scale)))
    if kitchen:
        units,_=EQ.place(space,cand or {})
        labels = {'table_fridge':1,'ice_maker':2,'prep_table':3,'bar_sink':4,'hand_sink':5}
        for unit in units:
            if unit['kind'] not in labels:continue
            fill='#9cc3d4' if unit['kind']=='table_fridge' else '#c0d7df'
            poly(list(Z.obj_poly(unit).exterior.coords)[:-1],fill,'#4f7282',2)
            px,py=at(unit['center']);d.text((px-4,py-8),str(labels[unit['kind']]),font=font(14),fill='#193e51')
        if kitchen.get('equipment_side') == 'counter':
            counter = next(o for o in space['objects'] if o['type']=='counter')
            px,py=at(counter['center'])
            d.line([(px+18,py),(710,py)],fill='#967c52',width=2)
            d.text((725,py-18),'세로 카운터\n(하부 장비 통합)',font=font(20),fill='#705b43')
        d.line([at(p) for p in kitchen['entry']],fill='#ed8f36',width=6)
    walls={w['id']:w for w in space['walls']}
    for opening in space['openings']:
        w=walls[opening['wall']];u,_,_=Z.wall_axes(w)
        pts=[(w['p1'][0]+u[0]*(opening['offset']+sign*opening['w']/2),
              w['p1'][1]+u[1]*(opening['offset']+sign*opening['w']/2)) for sign in (-1,1)]
        d.line([at(p) for p in pts],fill='#db6e32' if opening['type']=='door' else '#8bbbd2',width=6)
        if opening.get('is_entrance'):
            px,py=at([(pts[0][0]+pts[1][0])/2,(pts[0][1]+pts[1][1])/2])
            d.text((px-20,py+8),'입구',font=font(17),fill='#a84821')
    d.rounded_rectangle((960,130,1360,865),radius=16,fill='#fff',outline='#ddd')
    good=result['status']=='C1 필수 검사 통과'
    d.text((985,155),result['status'],font=font(23),fill='#276247' if good else '#a5472e')
    if kitchen:
        lines=['① 주방·카운터',f"주방 구역 {result['kitchen_m2']}㎡",'뒤 작업 통로 목표 1.2m','직원 출입구 1.1m','가벽은 카운터 끝에 연결','',
               '필수 장비 위치', '1 냉장고   2 제빙기','3 작업대·수납   4 세척 싱크','5 손 씻는 개수대','정수·온수: 카운터 위','폐기물 용기: 작업대 아래','',
               '② 테이블 배치','손님 통로·의자 여유 검사','', '③ 최종 개수',f"테이블 {result['tables']}개 / 좌석 {result['seats']}석"]
        if kitchen.get('equipment_side') == 'counter':
            lines[4] = '세로 카운터에 장비 통합'
    else:
        lines=['① 주방·카운터','현재 규칙으로 주방 확보 실패','', '필수 장비와 작업 통로를','넣으면 폭이 부족합니다.','', '② 테이블 배치','주방이 정해지지 않아 보류','', '③ 최종 개수','테이블·좌석 수는 확정 안 함','', '개선할 부분','좁은 매장용 ㄱ자 작업대와','주방 출입 방식 추가 필요']
    yy=207
    for text in lines:
        d.text((985,yy),text,font=font(18),fill='#48524e'); yy+=30
    d.text((45,913),'초록: 주방·가벽   갈색: 카운터   베이지: 테이블·좌석   파랑: 주방 장비   주황: 출입구',font=font(18),fill='#555')
    d.text((45,954),'3D 제작 전 배치 검토안 · 실제 C1 생성 결과 · 최적해·시공 적합성을 보증하는 도면은 아님',font=font(17),fill='#777')
    im.save(path)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--only', nargs='+', help='예: --only 01 (나머지 평면을 다시 만들지 않음)')
    a=ap.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    records=[]
    for number,title,sp,style in cases():
        if a.only and number not in a.only:continue
        space,cand,result=generate(sp,style)
        row={'number':number,'title':title,'style':style,**result}
        (a.out/f'{number}.json').write_text(json.dumps({'spec':sp,'space':space,'cand':cand,'result':row},ensure_ascii=False,indent=1),encoding='utf-8')
        draw(a.out/f'{number}.png',number,title,space,cand,result)
        records.append(row)
        (a.out/'result.json').write_text(json.dumps(records,ensure_ascii=False,indent=1),encoding='utf-8')
        print(json.dumps(row,ensure_ascii=False),flush=True)
    thumb=Image.new('RGB',(1400,1500),'#eee')
    for i,row in enumerate(records):
        im=Image.open(a.out/f"{row['number']}.png");im.thumbnail((700,500));thumb.paste(im,((i%2)*700,(i//2)*500))
    thumb.save(a.out/'overview.png')


if __name__=='__main__':main()
