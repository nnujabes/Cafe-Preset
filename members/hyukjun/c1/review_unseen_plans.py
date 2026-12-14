"""저장된 새 평면 묶음을 C1으로 생성하고 독립 검사·2D 검토 그림을 남긴다."""
import os
for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[name]='1'
import argparse
import json
from pathlib import Path
from PIL import Image
import audit
import review_kitchen_plans as review


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--fixtures',type=Path,default=Path(__file__).parent/'fixtures/kitchen_unseen_12.json')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    results=[]
    for case in json.loads(args.fixtures.read_text(encoding='utf-8')):
        space,cand,result=review.generate(case['spec'],case['style'])
        if cand:
            bad,measured=audit.audit_cand(case['spec'],space,cand,0,True)
            result['hall_access_ratio']=measured['hall_access_ratio']
            result['mandatory']=[v for v in bad if v[0] in audit.MUST_CHECKS]
        record={**case,'space':space,'cand':cand,'result':result}
        (args.out/(case['id']+'.json')).write_text(json.dumps(record,ensure_ascii=False,indent=1),encoding='utf-8')
        review.draw(args.out/(case['id']+'.png'),case['id'],case.get('title',case['id']),space,cand,result)
        results.append({'id':case['id'],**result})
        print(json.dumps(results[-1],ensure_ascii=False),flush=True)
    sheet=Image.new('RGB',(2100,1500),'#faf9f6')
    for i,row in enumerate(results):
        picture=Image.open(args.out/(row['id']+'.png'));picture.thumbnail((525,500))
        sheet.paste(picture,((i%4)*525,(i//4)*500))
    sheet.save(args.out/'sheet.png')
    summary={'cases':len(results),'passed':sum(not r['mandatory'] and r['status']=='C1 필수 검사 통과' for r in results),'results':results}
    (args.out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=1),encoding='utf-8')
    return 0 if summary['passed']==summary['cases'] else 1

if __name__=='__main__':raise SystemExit(main())
