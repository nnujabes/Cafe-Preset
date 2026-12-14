"""중소형 104㎡ 공간의 3스타일 생성 시간과 실제 검사 결과를 기록한다."""
import os
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
import argparse
import cProfile
import io
import json
from pathlib import Path
import pstats
import time
import audit
import layout
import synth_to_space
import test_spaces as TS

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--profile',action='store_true')
    args=parser.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    raw=TS.spec('performance_104m2',94104,[[0,0],[13,0],[13,8],[0,8]],
        [TS.glass('wall_0',7,10),TS.door('wall_0',1.2,1.2)],[])
    space=synth_to_space.convert(raw)
    profile=cProfile.Profile();start=time.perf_counter()
    print('Benchmark started: 104m2, three styles',flush=True)
    if args.profile:profile.enable()
    space,candidates,notes=layout.make_candidates(space,{'style':'recommend','purpose':{},'seats':None})
    if args.profile:profile.disable()
    result={'seconds':round(time.perf_counter()-start,3),'profile_enabled':args.profile,
            'workers':int(os.environ.get('CAFE_C1_WORKERS','1')),'candidates':[]}
    for cand in candidates:
        bad,_=audit.audit_cand(raw,space,cand,0,True)
        result['candidates'].append({'style':cand['style'],'seats':len(cand['seats']),
            'mandatory':[b for b in bad if b[0] in audit.MUST_CHECKS]})
    if args.profile:
        report=io.StringIO();pstats.Stats(profile,stream=report).sort_stats('cumulative').print_stats(25)
        (args.out/'profile.txt').write_text(report.getvalue(),encoding='utf-8')
    (args.out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=1),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False),flush=True)
    return int(any(c['mandatory'] for c in result['candidates']))

if __name__=='__main__':raise SystemExit(main())
