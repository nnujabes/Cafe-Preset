"""검토한 5평면 × 3스타일에 명세 ops 연속 적용. 실제 A.X 추론과 구분한다.

사용자 상태는 임시 폴더로 복사한다. 실패 명령 롤백·필수 통로·스타일 분리·undo/redo를 확인한다.
"""
import os
for key in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[key]='1'
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/'c1')]
import audit
import capabilities
import c1_store
import c1_view
import equipment
import equipment_check
import kitchen_space
import metrics
import serve
import ax_bridge
from spec import STYLE_LETTER


def signature(state):
    return json.dumps({'space':state['space'],'cand':state['cand']},sort_keys=True,ensure_ascii=False)


def fingerprints():
    paths=[HERE/'replay_kitchen_edits.py',HERE.parent/'c1/modify.py',HERE.parent/'c1/ax_bridge.py',
           HERE.parent/'c1/equipment_check.py',HERE.parents[2]/'docs/schemas/space/schemas/candidate.schema.json']
    paths += [HERE.parent/'c1'/name for name in
              ('audit.py','layout.py','rules.py','dividers.py','metrics.py','kitchen_space.py','equipment.py')]
    return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--source',type=Path,default=Path('D:/cafe-preset/c1_review/kitchen_priority_5plans_v2_1211'))
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--only', nargs='+', help='예: --only 01')
    args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    records=[];failures=[];negative_cases=[];source_hashes=fingerprints()
    completed_roundtrips=0
    with tempfile.TemporaryDirectory(prefix='cafe_ops_') as temporary:
        root=Path(temporary);(root/'state').mkdir()
        c1_view.STATE,c1_view.OUT=root/'state',root
        for number in ('01','02','03','04','05'):
            if args.only and number not in args.only:continue
            row=json.loads((args.source/(number+'.json')).read_text(encoding='utf-8'))
            scene='review_'+number+'_a'
            base={'sid':'review_'+number,'spec':row['spec'],'space':row['space'],'cand':row['cand'],'notes':[]}
            path=c1_view.STATE/(scene+'.json');path.write_text(json.dumps(base,ensure_ascii=False),encoding='utf-8')
            original_hash=hashlib.sha256(path.read_bytes()).hexdigest()
            for style in c1_store.STYLES:c1_store.get(scene,style)
            for style in c1_store.STYLES:
                baseline=copy.deepcopy(c1_store.get(scene,style));base_sig=signature(baseline)
                others={s:signature(c1_store.get(scene,s)) for s in c1_store.STYLES if s!=style}
                table=next(f for f in baseline['cand']['furniture'] if f['type']=='table_2')
                models=[m for m in capabilities.catalog()['replace_models'] if m.startswith('table_2_') and m!=table['model']]
                turns=[('바닥 재질',{'op':'set_material','target':'floor','value':'floor_tile'}),
                       ('벽 색',{'op':'set_color','target':'wall','value':'sage_green'}),
                       ('조명',{'op':'set_light','level':'warmer'}),
                       ('분위기',{'op':'set_style','mods':['cozier']}),
                       ('좌석 감소',{'op':'set_seats','delta':'-'}),
                       ('좌석 증가',{'op':'set_seats','delta':'+'}),
                       ('가구 재질 모델',{'op':'replace','target':table['id'],'with':models[0]}),
                       ('화분 추가',{'op':'add','type':'plant','count':1,'near':'window'}),
                       ('테이블 이동',{'op':'move','target':table['id'],'dx':.3,'dy':0}),
                       ('테이블 크기',{'op':'resize','target':table['id'],'scale':1.2})]
                seats_before_decrease = None
                for label,op in turns:
                    before=c1_store.get(scene,style);before_sig=signature(before)
                    op=dict(op);expectation='applied';probes=[]
                    if label in ('가구 재질 모델','테이블 이동','테이블 크기'):
                        live=[f for f in before['cand']['furniture'] if f['type']=='table_2']
                        if not live:raise AssertionError((number,style,'시험할 실제 테이블 없음'))
                        op['target']=live[0]['id']
                        if label=='가구 재질 모델':
                            choices=[m for m in capabilities.catalog()['replace_models']
                                if m.startswith('table_2_') and m!=live[0]['model']]
                            choices.sort(key=lambda m:not m.endswith('_'+STYLE_LETTER[style]))
                            op['with']=choices[0]
                        else:
                            possible=[]
                            for f in live:
                                options=([{'op':'move','target':f['id'],'dx':x,'dy':y}
                                    for x,y in ((.3,0),(-.3,0),(0,.3),(0,-.3))] if label=='테이블 이동'
                                    else [{'op':'resize','target':f['id'],'scale':1.2}])
                                for candidate_op in options:
                                    trial=ax_bridge.apply(before['space'],before['cand'],{'intent':'modify','ops':[candidate_op]})
                                    probes.append({'op':candidate_op,'changed':trial['changed']})
                                    if trial['changed']:
                                        possible.append(candidate_op);break
                                if possible:break
                            if possible:op=possible[0]
                            else:expectation='coverage_gap_no_feasible_case'
                    if label=='좌석 감소':seats_before_decrease=len(before['cand']['seats'])
                    result=serve.api_apply({'scene':scene,'style':style,'label':label,
                        'ax_output':{'intent':'modify','ops':[op]}})
                    after=c1_store.get(scene,style)
                    bad,_=audit.audit_cand(row['spec'],after['space'],after['cand'],0,True)
                    mandatory=[b for b in bad if b[0] in audit.MUST_CHECKS]
                    units=equipment.place(after['space'],after['cand'])[0]
                    equipment_errors=equipment_check.validate(after['space'],units,after['cand'])
                    audit.VS.errs.clear()
                    for name,value in [('space',after['space']),('candidate',after['cand'])]:
                        audit.VS.shape_check(value,name,audit.VS.schema(name+'.schema.json'))
                    checks={'style':after['cand']['style']==style,'geometry':not mandatory,'schema':not audit.VS.errs,
                            'staff':metrics.staff_access(after['space'],after['cand']) is True,
                            'equipment':not kitchen_space.check_inventory(units) and not equipment_errors,
                            'isolation':all(signature(c1_store.get(scene,s))==v for s,v in others.items()),
                            'rollback':result['changed'] or signature(after)==before_sig,
                            'base':hashlib.sha256(path.read_bytes()).hexdigest()==original_hash}
                    if expectation=='applied':
                        checks['applied']=bool(result['changed'])
                    if label=='좌석 증가':
                        checks['restored_seats']=len(after['cand']['seats'])==seats_before_decrease
                        checks['exact_delta']=len(after['cand']['seats'])-len(before['cand']['seats'])==2
                        if checks['restored_seats']:completed_roundtrips+=1
                    outcome=('applied' if result['changed'] else
                        'coverage_gap' if expectation.startswith('coverage_gap') else 'unexpected_rejection')
                    item={'space':number,'style':style,'turn':label,'op':op,'changed':result['changed'],
                          'expectation':expectation,'outcome':outcome,'probes':probes,
                          'seats':result['seats'],'equipment_errors':equipment_errors,
                          'checks':checks,'mandatory':mandatory,'failed':result['result'].get('failed',[]),
                          'dropped':result.get('dropped',[]),'notices':result['result'].get('notices',[])}
                    records.append(item)
                    if not all(checks.values()):failures.append(item)
                    (args.out/'result.json').write_text(json.dumps({'turns':records,'failures':failures},ensure_ascii=False,indent=1),encoding='utf-8')
                    print(json.dumps({'space':number,'style':style,'turn':label,'changed':result['changed'],
                                      'outcome':outcome,'ok':all(checks.values())},ensure_ascii=False),flush=True)
                fixed=next(f for f in c1_store.get(scene,style)['cand']['furniture'] if f['type']=='counter')
                for op in [{'op':'remove','target':'table_2_99999999'},
                           {'op':'remove','target':fixed['id']},
                           {'op':'set_material','target':'wall','value':'wall_glass'}]:
                    before=c1_store.get(scene,style);sig=signature(before)
                    result=serve.api_apply({'scene':scene,'style':style,'ax_output':{'intent':'modify','ops':[op]}})
                    ok=(not result['changed'] and signature(c1_store.get(scene,style))==sig
                        and bool(result['result'].get('failed') or result.get('dropped')))
                    negative={'space':number,'style':style,'op':op,'expected_rejection':True,'ok':ok}
                    negative_cases.append(negative)
                    if not ok:failures.append(negative)
                while c1_store.counts(scene,style)['undo']:c1_store.undo(scene,style)
                if signature(c1_store.get(scene,style))!=base_sig:raise AssertionError((number,style,'undo'))
                if c1_store.redo(scene,style) is None:raise AssertionError((number,style,'redo'))
                c1_store.undo(scene,style)
                if signature(c1_store.get(scene,style))!=base_sig:raise AssertionError((number,style,'undo after redo'))
        source_unchanged=source_hashes==fingerprints()
        summary={'turn_count':len(records),'changed':sum(r['changed'] for r in records),
                 'unchanged':sum(not r['changed'] for r in records),'check_failures':len(failures),
                 'functional_rejections':sum(r['outcome']=='unexpected_rejection' for r in records),
                 'coverage_gaps':sum(r['outcome']=='coverage_gap' for r in records),
                 'restored_roundtrips':completed_roundtrips,'negative_cases':len(negative_cases),
                 'negative_failures':sum(not r['ok'] for r in negative_cases),
                 'source_unchanged':source_unchanged,'source_hashes':source_hashes,
                 'undo_redo_scenarios':len(records)//10,'real_ax_inference':False}
        (args.out/'result.json').write_text(json.dumps({'turns':records,'negative_cases':negative_cases,
            'failures':failures},ensure_ascii=False,indent=1),encoding='utf-8')
        (args.out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=1),encoding='utf-8')
        print(json.dumps(summary,ensure_ascii=False),flush=True)
        if failures or not source_unchanged:raise SystemExit(1)


if __name__=='__main__':main()
