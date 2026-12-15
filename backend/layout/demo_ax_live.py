"""run8a → 뷰어 chat API → C1 → 장면 저장 실제 연결 시험. T2 원본 대신 시연 사본 사용."""
import argparse
import json
import pathlib
import time
import urllib.request

import audit as A


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', type=pathlib.Path, required=True)
    args = ap.parse_args()
    original = json.loads(pathlib.Path('D:/cafe-preset/assets/c1view/state/T2_a.json').read_text(encoding='utf-8'))
    sid = 'demo_1210'
    scene_id = sid + '_a'
    A.C1V.save(sid, original['spec'], original['space'], original['cand'], ['실제 A.X 연결 시연 사본'])
    tables = [f for f in original['cand']['furniture'] if f['type'] == 'table_2']
    target = next((f['id'] for f in tables if f['id'] == 'table_2_3'), tables[0]['id'])
    cases = [
        ('바닥을 원목으로 바꿔 줘', None),
        ('벽을 벽돌로 바꿔 줘', None),
        ('천장을 목재로 바꿔 줘', None),
        ('선택한 테이블 왼쪽으로 조금 옮겨 줘', target),
        ('선택한 테이블 오른쪽으로 조금 옮겨 줘', target),
        ('더 밝게 해 줘', None),
        ('창가에 화분 하나 추가해 줘', None),
        ('선택한 화분 치워 줘', 'NEW_PLANT'),
        ('스타일을 모던으로 바꿔 줘', None),
        ('선택한 테이블을 월넛 테이블로 바꿔 줘', target),
    ]
    records, new_plant = [], None
    args.out.parent.mkdir(parents=True, exist_ok=True)
    for text, selected in cases:
        if selected == 'NEW_PLANT':
            selected = new_plant
        start = time.time()
        body = json.dumps({'scene': scene_id, 'text': text, 'selected': selected}).encode('utf-8')
        req = urllib.request.Request('http://127.0.0.1:8765/api/c1/chat', data=body, headers={'Content-Type': 'application/json'})
        record = {'text': text, 'selected': selected}
        try:
            with urllib.request.urlopen(req, timeout=150) as response:
                result = json.load(response)
            record['response'] = result
            for op in result.get('result', {}).get('applied', []):
                if op['op'] == 'add' and op.get('type') == 'plant':
                    new_plant = next(iter(op.get('new_ids', [])), None)
            st = json.loads((A.C1V.STATE / (scene_id + '.json')).read_text(encoding='utf-8'))
            V = A.VS
            V.errs.clear()
            V.shape_check(st['space'], scene_id, V.schema('space.schema.json'))
            V.check_space(st['space'], scene_id)
            V.shape_check(st['cand'], scene_id, V.schema('candidate.schema.json'))
            V.check_candidate(st['cand'], st['space'], scene_id)
            record['validation_errors'] = list(V.errs)
            record['finish_overrides'] = json.loads((A.C1V.OUT / (scene_id + '.json')).read_text(encoding='utf-8')).get('finish_overrides')
        except Exception as e:
            record['error'] = repr(e)
            if getattr(e, 'read', None):
                record['error_body'] = e.read().decode('utf-8', errors='replace')
        record['seconds'] = round(time.time() - start, 2)
        records.append(record)
        args.out.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'text': text, 'seconds': record['seconds'],
                          'intent': record.get('response', {}).get('intent'),
                          'changed': record.get('response', {}).get('changed'),
                          'error': record.get('error'), 'validation_errors': record.get('validation_errors')},
                         ensure_ascii=False), flush=True)
    print('시연 주소: http://127.0.0.1:8765/viewer/?scene=c1:demo_1210_a&style=modern')


if __name__ == '__main__':
    main()
