"""verify_saved 결과에서 모든 검사를 통과한 T2 3안만 별도 시연 이름으로 저장.

python publish_verified.py D:/cafe-preset/c1_audit/rules_1211_final --sid T2_rules1211
"""
import argparse
import hashlib
import json
import pathlib
import subprocess
import sys
import zipfile

import audit
import run_c1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('source', type=pathlib.Path)
    ap.add_argument('--sid', default='T2_rules1211')
    a = ap.parse_args()
    if not a.sid or any(ch not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for ch in a.sid):
        raise ValueError('시연 이름은 영문·숫자·밑줄·하이픈만 사용할 수 있습니다.')
    result = json.loads((a.source / 'result.json').read_text(encoding='utf-8'))
    rows = [r for r in result['results'] if r['scene'] in ('T2_a', 'T2_b', 'T2_c')]
    if len(rows) != 3 or any(r['problems'] for r in rows) or not result['summary']['style_distinct'].get('T2'):
        raise ValueError('T2 세 후보와 구성 차이 검사가 모두 통과해야 저장합니다.')
    bundle = a.source / a.sid
    bundle.mkdir(parents=True, exist_ok=True)
    plans = a.source / 'plans'
    plans.mkdir(exist_ok=True)
    hashes = []
    shared = None
    for cid in 'abc':
        st = json.loads((a.source / 'candidates' / f'T2_{cid}.json').read_text(encoding='utf-8'))
        problems, _ = audit.audit_cand(st['spec'], st['space'], st['cand'],
            next(r['target'] for r in rows if r['scene'] == f'T2_{cid}'), True)
        if problems:
            raise ValueError(f'T2_{cid} 재검사 실패: {problems}')
        if shared is not None and shared != st['space']:
            raise ValueError('세 후보의 공통 공간이 다릅니다.')
        shared = st['space']
        scene, _ = audit.C1V.save(a.sid, st['spec'], st['space'], st['cand'], st['notes'])
        values = {f'candidate_{cid}.json': st['cand'], f'scene_{cid}.json': scene}
        if cid == 'a':
            values.update({'space.json': st['space'], 'spec.json': st['spec']})
        for name, value in values.items():
            (bundle / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
        run_c1.draw(plans / f'{a.sid}_{cid}.png', st['space'], st['cand'])
    for p in sorted(bundle.glob('*.json')):
        if p.name != 'manifest.json':
            hashes.append({'file': p.name, 'bytes': p.stat().st_size,
                           'sha256': hashlib.sha256(p.read_bytes()).hexdigest()})
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=pathlib.Path(__file__).resolve().parents[2], text=True).strip()
    manifest = {'commit': commit, 'space': 'T2 synthetic 15 x 6.5 m', 'rows': rows, 'files': hashes,
                'validated': 'independent audit including access, chair pull, schema, goals, style mix',
                'browser_visual_checked': False, 'all_spaces_optimal': False}
    (bundle / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    archive = a.source / f'{a.sid}_demo.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
        for p in bundle.glob('*.json'):
            z.write(p, f'{a.sid}/{p.name}')
    print(json.dumps({'archive': str(archive), 'sid': a.sid,
                      'seats': {r['scene']: r['seats'] for r in rows}}, ensure_ascii=False))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
