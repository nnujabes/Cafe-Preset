"""Publish a new demo after kitchen migration, preserving existing user states."""
import os
for k in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[k] = '1'
import json
import pathlib
import argparse

import audit
import metrics
import run_c1
import safety


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--separate', action='store_true', help='직원 전용 별도 주방으로 새 장면 발행')
    separate = ap.parse_args().separate
    sid = 'T2_kitchen_priority1211' if separate else 'T2_kitchen1211'
    source = pathlib.Path('D:/cafe-preset/c1_audit/rules_1211_final/candidates')
    out = pathlib.Path('D:/cafe-preset/c1_audit/kitchen_priority_1211' if separate else 'D:/cafe-preset/c1_audit/kitchen_1211')
    out.mkdir(parents=True, exist_ok=True)
    records = []
    for cid in 'abc':
        st = json.loads((source / f'T2_{cid}.json').read_text(encoding='utf-8'))
        assert st['space']['surfaces'].get('floor_source') != 'user', 'Use a clean source, not an edited scene'
        if separate:
            import kitchen_space
            st['space'], kitchen_note = kitchen_space.prepare(st['space'])
            st['notes'].append(kitchen_note)
            st['cand']['partitions'] = st['space']['kitchen']['screens']
            for item in st['cand']['furniture']:
                if item['type'] == 'counter':
                    proposed = next(o for o in st['space']['objects'] if o['id'] == item['id'])
                    item['center'] = list(proposed['center'])
                    item['rot_z'] = proposed['rot_z']
        cand, notes = safety.repair(st['space'], st['cand'])
        cand['metrics'].update(metrics.measure(st['space'], cand))
        schema_errors = []
        for value, name in ((st['space'], 'space'), (cand, 'candidate')):
            audit.VS.errs.clear()
            audit.VS.shape_check(value, name, audit.VS.schema(name + '.schema.json'))
            schema_errors.extend(audit.VS.errs)
        problems, _ = audit.audit_cand(st['spec'], st['space'], cand, 0, True)
        mandatory = [p for p in problems if p[0] in audit.MUST_CHECKS]
        row = {'candidate': cid, 'style': cand['style'], 'seats': len(cand['seats']),
               'schema': schema_errors, 'mandatory': mandatory, 'goals': problems,
               'notes': notes, 'browser_visual_checked': False}
        records.append(row)
        (out / 'result.json').write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding='utf-8')
        print(json.dumps(row, ensure_ascii=False), flush=True)
        if mandatory or schema_errors:
            raise ValueError('Do not publish unsafe scene: ' + cid)
        scene, eq_notes = audit.C1V.save(sid, st['spec'], st['space'], cand, st['notes'] + notes)
        row['equipment_notes'] = eq_notes
        row['equipment_kinds'] = [e['kind'] for e in scene['equipment']]
        (out / f'T2_{cid}.json').write_text(json.dumps({**st, 'cand': cand}, ensure_ascii=False, indent=1), encoding='utf-8')
        run_c1.draw(out / f'{sid}_{cid}.png', st['space'], cand)
    (out / 'result.json').write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
