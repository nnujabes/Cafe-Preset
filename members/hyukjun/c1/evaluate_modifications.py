"""Saved layout regression: independent audit before and after each real edit.

Does not publish or repair candidates. Run from repository root.
"""
import os
for key in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[key] = '1'
import argparse
import copy
import json
import pathlib
import time

import audit as A
import ax_bridge as B
import capabilities as C


def inspect(state, cand, space):
    errors = []
    for value, name in ((space, 'space'), (cand, 'candidate')):
        A.VS.errs.clear()
        A.VS.shape_check(value, name, A.VS.schema(name + '.schema.json'))
        errors.extend(A.VS.errs)
    issues, _ = A.audit_cand(state['spec'], space, cand, 0, True)
    return {'schema_errors': errors, 'mandatory': [list(x) for x in issues if x[0] in A.MUST_CHECKS],
            'goals': [list(x) for x in issues if x[0] not in A.MUST_CHECKS]}


def run(path):
    state = json.loads(path.read_text(encoding='utf-8'))
    space, cand = copy.deepcopy(state['space']), copy.deepcopy(state['cand'])
    base = inspect(state, cand, space)
    rows = []
    turns = [('warm', [{'op': 'set_style', 'mods': ['cozier']}]),
             ('floor_wood', [{'op': 'set_material', 'target': 'floor', 'value': 'floor_wood'}]),
             ('wall_brick', [{'op': 'set_material', 'target': 'wall', 'value': 'wall_brick'}]),
             ('modern', [{'op': 'set_style', 'value': 'modern'}]),
             ('vintage', [{'op': 'set_style', 'value': 'vintage_industrial'}]),
             ('table_model', None), ('table_smaller', None), ('table_larger', None),
             ('move_left', None), ('add_plant', [{'op': 'add', 'type': 'plant', 'count': 1, 'near': 'window'}]),
             ('remove_plant', None), ('seats_plus', [{'op': 'set_seats', 'delta': '+'}]),
             ('seats_minus', [{'op': 'set_seats', 'delta': '-'}])]
    for label, ops in turns:
        table = next((f for f in cand['furniture'] if f['type'] in ('table_2', 'table_4')), None)
        if label == 'table_model':
            models = [m for m in C.catalog()['replace_models'] if table and m.startswith(table['type'] + '_') and m != table['model']]
            ops = [{'op': 'replace', 'target': table['id'], 'with': models[0]}] if models else None
        elif label in ('table_smaller', 'table_larger', 'move_left') and table:
            ops = [{'op': 'move', 'target': table['id'], 'dx': -.3, 'dy': 0}] if label == 'move_left' else [
                {'op': 'resize', 'target': table['id'], 'scale': .8 if label == 'table_smaller' else 1.2}]
        elif label == 'remove_plant':
            plant = next((f for f in cand['furniture'] if f['type'] == 'plant'), None)
            ops = [{'op': 'remove', 'target': plant['id']}] if plant else None
        if not ops:
            rows.append({'turn': label, 'skipped': 'no target/model'})
            continue
        before = inspect(state, cand, space)
        start = time.monotonic()
        try:
            output = {'intent': 'modify', 'ops': ops}
            C.check_output(output, cand)
            result = B.apply(space, cand, output)
            space, cand = result['space'], result['candidate']
            after = inspect(state, cand, space)
            scene, equipment_notes = A.C1V.view_of(state['spec'], path.stem, space, cand, [])
            propagation = []
            if label == 'warm':
                propagation.append(scene['c1_mods'] == ['cozier'])
            if label in ('floor_wood', 'wall_brick'):
                target = 'floor' if label == 'floor_wood' else 'wall'
                propagation.append(scene['finish_overrides'].get(target, {}).get('material') == label)
            if label == 'table_model' and result['changed']:
                propagation.append(any(o.get('asset_model') == 'v3/' + ops[0]['with'] for o in scene['objects']))
            rows.append({'turn': label, 'ops': ops, 'seconds': round(time.monotonic()-start, 2),
                         'changed': result['changed'], 'execution': result['exec_result'],
                         'before': before, 'after': after, 'propagation': propagation,
                         'style': cand['style'], 'seats': cand['metrics']['seats'],
                         'equipment': [e['kind'] for e in scene['equipment']], 'equipment_notes': equipment_notes})
        except Exception as exc:
            rows.append({'turn': label, 'error': type(exc).__name__ + ': ' + str(exc)})
    return {'scene': path.stem, 'baseline': base, 'turns': rows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', default='D:/cafe-preset/c1_audit/rules_1211_final/candidates')
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    records = []
    for path in sorted(pathlib.Path(args.source).glob('*.json')):
        result = run(path)
        records.append(result)
        out.write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding='utf-8')
        print(path.stem, 'turns', len(result['turns']), flush=True)


if __name__ == '__main__':
    main()
