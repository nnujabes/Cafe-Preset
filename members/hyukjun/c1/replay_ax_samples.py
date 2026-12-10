"""저장된 A.X 출력 → 실제 C1 실행·형식 검사. 모델 추론·렌더 없이 CPU만 사용."""
import argparse
import json
import pathlib
import time
import traceback
from multiprocessing import Pool

import audit as A
import ax_bridge as B
import layout
import synth_to_space
import test_spaces as TS
import zones as Z

SAMPLES = pathlib.Path(__file__).resolve().parents[2] / 'yappang/ax/c1_link'


def fixture():
    """병수 예시의 target ID와 24석을 실제 좌표에 놓은 넓은 기준 공간."""
    spec = TS.spec('AX_contract', 1, [[0, 0], [20, 0], [20, 18], [0, 18]],
                   [TS.door('wall_0', 18, 1.4), TS.glass('wall_0', 8, 14)],
                   [TS.counter(10, 16.1, 180, 3)])
    space = synth_to_space.convert(spec)
    geoms = Z.zone_geoms(space)
    space['zones'] = Z.zones_json(geoms)
    p = layout.Planner(space, geoms, 'w')
    items = [p.make('table_2', x, y, 0) for x, y in
             [(2, 3), (6, 3), (10, 5), (16, 3), (2, 7), (6, 7), (10, 9)]]
    items += [p.make('table_4', 6, 11, 0), p.make('table_4', 12, 12, 0),
              p.make('sofa', 17, 11, 180), p.make('bar_table', 17, 12.4, 0, (1.2, 0.6, 0.45)),
              p.make('plant', 18, 5, 0), p.make('partition', 2, 11, 0, (1.8, 0.1, 1.4))]
    seats = []
    for f in items:
        for xy in layout.seat_points(f):
            zone = Z.zone_of(xy, space['zones'])
            seats.append({'id': f's_{len(seats) + 1:02}', 'pos': list(xy), 'furniture': f['id'],
                          'zone': zone, 'area_type': layout.area_type(f, zone), 'seat_type': f['type']})
    fixed = [{**{k: o[k] for k in ('id', 'type', 'model', 'center', 'size', 'rot_z')},
              'seats': 0, 'color': None} for o in space['objects']]
    cand = {'candidate_id': 'a', 'store_id': space['meta']['store_id'], 'base_version': space['meta']['version'],
            'revision': 1, 'style': 'white_minimal', 'furniture': fixed + items, 'seats': seats,
            'speakers': [], 'changed_objects': [f['id'] for f in items], 'removed_objects': [],
            'metrics': {'seats': len(seats), 'min_aisle_m': None}}
    return space, cand


def validate(space, cand, name):
    V = A.VS
    V.errs.clear()
    V.shape_check(space, name, V.schema('space.schema.json'))
    V.check_space(space, name)
    V.shape_check(cand, name, V.schema('candidate.schema.json'))
    V.check_candidate(cand, space, name)
    return list(V.errs)


def run_group(rows):
    space, cand = fixture()
    records = []
    for row in rows:
        t = time.time()
        rec = {'id': row['id'], 'intent': row['ax_output']['intent'], 'user': row['user'],
               'model_correct': row['correct']}
        try:
            try:
                B.normalize(row['ax_output'])
            except ValueError as e:
                rec.update(status='guarded', error=str(e))
                records.append(rec)
                continue
            if rec['intent'] == 'requirements':
                # 요구사항은 서비스 대상 크기인 실제 T2(97.5㎡)에 적용.
                state = json.loads(pathlib.Path('D:/cafe-preset/assets/c1view/state/T2_a.json').read_text(encoding='utf-8'))
                result = B.apply(state['space'], None, row['ax_output'])
                errors = []
                metrics = []
                for c in result['candidates']:
                    errors.extend(validate(result['space'], c, row['id']))
                    metrics.append(c['metrics'])
                rec.update(status='invalid' if errors else 'ok', errors=errors,
                           metrics=metrics, pending_fields=result['pending_fields'])
            else:
                result = B.apply(space, cand, row['ax_output'])
                space, cand = result['space'], result['candidate']
                errors = validate(space, cand, row['id'])
                rec.update(status='invalid' if errors else 'ok', errors=errors)
                if rec['intent'] == 'modify':
                    V = A.VS
                    V.errs.clear()
                    V.shape_check(result['exec_result'], row['id'], V.schema('exec_result.schema.json'))
                    rec['errors'].extend(V.errs)
                    if V.errs:
                        rec['status'] = 'invalid'
                    rec['exec_result'] = result['exec_result']
                else:
                    rec['changed'] = result['changed']
        except Exception:
            rec.update(status='exception', error=traceback.format_exc())
        rec['seconds'] = round(time.time() - t, 2)
        records.append(rec)
    return records


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--jobs', type=int, default=4)
    ap.add_argument('--only', choices=['modify', 'requirements'])
    ap.add_argument('--out', type=pathlib.Path, required=True)
    args = ap.parse_args()
    groups = {}
    for path in sorted(SAMPLES.glob('ax_*_samples.jsonl')):
        if args.only and args.only not in path.name:
            continue
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.strip():
                row = json.loads(line)
                groups.setdefault(row['id'].split('_t')[0], []).append(row)
    errors = validate(*fixture(), 'baseline')
    if errors:
        raise ValueError(f'시험 기준 배치 오류: {errors}')
    records = []
    args.out.parent.mkdir(parents=True, exist_ok=True)
    partial = args.out.with_suffix('.jsonl')
    partial.write_text('', encoding='utf-8')
    with Pool(args.jobs) as pool:
        for group in pool.imap_unordered(run_group, groups.values()):
            records.extend(group)
            with partial.open('a', encoding='utf-8') as f:
                for record in group:
                    f.write(json.dumps(record, ensure_ascii=False) + '\n')
            print(json.dumps([{'id': r['id'], 'status': r['status'], 'seconds': r.get('seconds')} for r in group], ensure_ascii=False), flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(sorted(records, key=lambda r: r['id']), ensure_ascii=False, indent=2), encoding='utf-8')
    bad = [r for r in records if r['status'] not in ('ok', 'guarded')]
    print(f'완료 {len(records)}개, 연결·형식 오류 {len(bad)}개, 명세 밖 차단 {sum(r["status"] == "guarded" for r in records)}개')
    return bool(bad)


if __name__ == '__main__':
    raise SystemExit(main())
