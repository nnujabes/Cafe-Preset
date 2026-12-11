"""저장 후보의 최신 안전 재조정·독립 검사. 기본은 파일을 쓰지 않고 결과만 출력.

python verify_saved.py --stores T1,T2,T3,T4,T5 --jobs 2 [--out D:/...]
"""
import os
for name in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[name] = '1'

import argparse
import copy
import json
import pathlib
import re
import time
from multiprocessing import Pool

import audit
import counter_place
import layout
import metrics
import safety
import synth_to_space

STATE = pathlib.Path('D:/cafe-preset/assets/c1view/state')


def job(args):
    path, output, replan = args
    started = time.monotonic()
    st = json.loads(path.read_text(encoding='utf-8'))
    space = copy.deepcopy(st['space'])
    cand = copy.deepcopy(st['cand'])
    regenerated = False
    counter_notice = None
    if replan and not any(o['type'] == 'counter' for o in st['spec'].get('objects', [])):
        space = synth_to_space.convert(st['spec'])
        space, counter_notice = counter_place.ensure(space)
        space['zones'] = audit.Z.zones_json(audit.Z.zone_geoms(space))
        # 촬영에 원래 없던 C1 제안 카운터만 다시 계획. 원래 고정 물체는 이동하지 않음.
        cand['furniture'] = [f for f in cand['furniture'] if f['type'] not in layout.FIXED]
        for obj in space['objects']:
            if obj['type'] in layout.FIXED:
                cand['furniture'].append({k: obj[k] for k in ('id', 'type', 'model', 'center', 'size', 'rot_z')} |
                                         {'seats': 0, 'color': obj.get('color')})
        cand['base_version'] = space['meta']['version']
        regenerated = True
    before = len(cand['seats'])
    cand, notices = safety.repair(space, cand)
    cand['metrics'].update(metrics.measure(space, cand))
    if counter_notice:
        notices.insert(0, '카운터 재계획: ' + counter_notice)
    target = round(layout.seat_target(space['room']['area_m2']) * layout.STYLE_LAYOUT[cand['style']]['density'])
    target_source = 'area_default'
    for note in st.get('notes', []):
        match = re.search(r'후보 ' + re.escape(cand['candidate_id']) + r'.*?\(좌석 \d+/(\d+)', note)
        if match:
            target = int(match.group(1))
            target_source = 'saved_notes'
            break
    glazing = any(o['type'] in ('glass_front', 'window') for o in st['spec']['openings'])
    problems, _ = audit.audit_cand(st['spec'], space, cand, target, glazing)
    signature, kinds = audit.mix_of(cand)
    result = {'scene': path.stem, 'before': before, 'seats': len(cand['seats']), 'target': target,
              'target_source': target_source, 'problems': problems,
              'mandatory': [p for p in problems if p[0] in audit.MUST_CHECKS],
              'signature': signature, 'kinds': kinds, 'notices': notices,
              'auto_counter_replanned': regenerated, 'seconds': round(time.monotonic() - started, 2)}
    if output:
        out = pathlib.Path(output)
        (out / 'candidates').mkdir(parents=True, exist_ok=True)
        saved = {**st, 'space': space, 'cand': cand, 'notes': list(st.get('notes', [])) + notices}
        (out / 'candidates' / path.name).write_text(json.dumps(saved, ensure_ascii=False), encoding='utf-8')
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--stores', default='T1,T2,T3,T4,T5,synth_01287,synth_01306')
    ap.add_argument('--jobs', type=int, default=2)
    ap.add_argument('--out')
    ap.add_argument('--replan-auto-counter', action='store_true')
    a = ap.parse_args()
    paths = [STATE / f'{sid}_{cid}.json' for sid in a.stores.split(',') for cid in 'abc']
    missing = [str(p) for p in paths if not p.exists()]
    if missing:
        raise FileNotFoundError(', '.join(missing))
    results = []
    with Pool(a.jobs) as pool:
        for row in pool.imap_unordered(job, [(p, a.out, a.replan_auto_counter) for p in paths], chunksize=1):
            results.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
    summary = {'candidates': len(results), 'mandatory_pass': sum(not r['mandatory'] for r in results),
               'all_pass': sum(not r['problems'] for r in results), 'style_distinct': {}}
    for sid in a.stores.split(','):
        rows = [r for r in results if r['scene'].rsplit('_', 1)[0] == sid]
        summary['style_distinct'][sid] = len({tuple(r['signature']) for r in rows}) == 3
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    if a.out:
        (pathlib.Path(a.out) / 'result.json').write_text(json.dumps({'summary': summary, 'results': results},
                    ensure_ascii=False, indent=2), encoding='utf-8')
    return int(summary['mandatory_pass'] != len(results))


if __name__ == '__main__':
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
