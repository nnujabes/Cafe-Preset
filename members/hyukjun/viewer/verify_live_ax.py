"""실제 A.X 멀티턴 확인. 상태는 임시 폴더만 쓰고 원본 장면은 수정하지 않는다."""
import os
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import time
import c1_store
import c1_view
import serve

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True);args=ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    path=Path(__file__).resolve().parents[1]/'c1/fixtures/kitchen_verified/03.json'
    original=hashlib.sha256(path.read_bytes()).hexdigest()
    row=json.loads(path.read_text(encoding='utf8'))
    with tempfile.TemporaryDirectory(prefix='cafe_live_ax_') as temporary:
        root=Path(temporary);(root/'state').mkdir()
        c1_view.STATE,c1_view.OUT=root/'state',root
        scene='live_resume_a'
        base={'sid':'live_resume','spec':row['spec'],'space':row['space'],'cand':row['cand'],'notes':[]}
        (root/'state'/f'{scene}.json').write_text(json.dumps(base,ensure_ascii=False),encoding='utf8')
        records=[];style='vintage_industrial'
        start=c1_store.get(scene,style)
        signature=lambda st:json.dumps({'space':st['space'],'cand':st['cand']},sort_keys=True,ensure_ascii=False)
        baseline=signature(start)
        turns=['따뜻한 분위기로 만들어줘','바닥을 타일로 바꿔줘','좌석 두 개 줄여줘',
               '좌석 두 개 늘려줘','소파 하나 추가해줘']
        for text in turns:
            before=c1_store.get(scene,style);clock=time.monotonic()
            result=serve.api_chat({'scene':scene,'style':style,'text':text})
            after=c1_store.get(scene,style)
            records.append({'text':text,'seconds':round(time.monotonic()-clock,2),
                            'result':result,'style':after['cand']['style'],
                            'seats':[len(before['cand']['seats']),len(after['cand']['seats'])],
                            'surface':after['space'].get('surfaces'),
                            'ax_turn':after['ax_history'][-2:]})
            (args.out/'turns.json').write_text(json.dumps(records,ensure_ascii=False,indent=1),encoding='utf8')
            print(json.dumps({'text':text,'changed':result.get('changed'),'intent':result.get('intent')},ensure_ascii=False),flush=True)
        while c1_store.counts(scene,style)['undo']:c1_store.undo(scene,style)
        summary={'real_ax_inference':True,'turns':len(records),'applied':sum(bool(r['result'].get('changed')) for r in records),
                 'source_unchanged':original==hashlib.sha256(path.read_bytes()).hexdigest(),
                 'undo_restored':signature(c1_store.get(scene,style))==baseline}
        (args.out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=1),encoding='utf8')
        print(json.dumps(summary,ensure_ascii=False),flush=True)

if __name__=='__main__':main()
