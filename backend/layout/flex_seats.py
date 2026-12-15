"""좌석을 늘릴 자리가 없을 때, 홀을 가로막은 기존 세트 하나를 조금 옮겨 길을 연다.

한 줄로 선 테이블은 칸막이처럼 안쪽 홀을 막을 수 있다 (12.14 옛 05 평면: 접근 35% → 0.3 m 이동 뒤 98%).
찾는 동안 원래 후보는 바꾸지 않는다. 통로·의자 여유·직원 접근 기준은 낮추지 않는다.
"""
import copy
import time

import layout
import metrics
import rules as R
import safety

TIME_LIMIT = 8.0  # 초
SETS = ('table_2', 'table_4', 'sofa', 'armchair', 'bar_table')


def candidate(cand, furniture):
    return {**cand, 'furniture': furniture,
            'seats': [{'id': f's_{i}_{j}', 'pos': list(pt), 'furniture': f['id']}
                      for i, f in enumerate(furniture) for j, pt in enumerate(layout.seat_points(f))]}


def open_hall(st, cand):
    """→ {'items', 'moved'} 또는 None. 이미 홀이 열려 있으면 None."""
    import audit
    import modify
    source = copy.deepcopy(st.p.items)
    fixed = [f for f in cand['furniture'] if f['type'] in layout.FIXED]

    def access(furniture):
        return audit.measure(st.space, candidate(cand, furniture))['hall_access_ratio']

    before = access(fixed + source)
    if before >= R.HALL_REACH_MIN:
        return None
    groups, used = [], set()
    # 사용자가 모델을 직접 고른 가구는 마지막에만 옮긴다.
    for f in sorted(st.p.items, key=lambda f: f.get('model_source') == 'user'):
        if f['id'] in used or f['type'] not in SETS:
            continue
        ids = {g['id'] for g in st.group(f)}
        used |= ids
        groups.append(ids)
    deadline = time.monotonic() + TIME_LIMIT
    for step in (.3, .6):  # 적게 옮기는 안부터
        for ids in groups:
            for dx, dy in ((0, -step), (0, step), (-step, 0), (step, 0)):
                if time.monotonic() >= deadline:
                    return None
                items = copy.deepcopy(source)
                for f in items:
                    if f['id'] in ids:
                        f['center'][0] = round(f['center'][0] + dx, 3)
                        f['center'][1] = round(f['center'][1] + dy, 3)
                trial_cand = candidate(cand, fixed + items)
                trial = modify.State(st.space, trial_cand)
                if any(trial.check(f) for f in trial.p.items if f['id'] in ids):
                    continue
                if safety.Inspector(st.space, trial_cand).measure(trial_cand)['penalty']:
                    continue
                if st.space.get('kitchen') and metrics.staff_access(st.space, trial_cand) is False:
                    continue
                if access(fixed + items) >= R.HALL_REACH_MIN:
                    return {'items': items, 'moved': sorted(ids)}
    return None
