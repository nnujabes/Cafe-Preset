"""생성 후보의 최종 동선 재검사와 가구 세트 단위 축소.

점수가 높은 안도 필수 동선을 어길 수 있어 완성한 실제 가구로 다시 검사한다.
고정 물체는 옮기지 않으며, 기존 audit의 독립 검사 도형을 가져다 쓰지 않는다.
"""
import copy

import numpy as np
from scipy import ndimage

import equipment as EQ
import layout
import partition as PT
import rules as R
import strategy as ST
import zones as Z


class Inspector:
    def __init__(self, space, cand):
        geoms = Z.zone_geoms(space)
        _, blocked, _ = PT.plan(space)
        equipment, _ = EQ.place(space, cand)
        bodies = [Z.obj_poly(e) for e in equipment if e['region'] not in ('on_counter', 'under_counter')
                  and e['kind'] != 'wall_shelf']
        self.p = layout.Planner(space, geoms, 'w', blocked + PT.inner_walls(space) + bodies)
        self.target = geoms['counter'][0].centroid if geoms.get('counter') else None

    def measure(self, cand):
        p, g = self.p, self.p.g
        fs = [f for f in cand['furniture'] if f['type'] not in (*layout.FIXED, 'rug', 'pendant_light')]
        p.items = fs
        masks = {f['id']: g.raster([Z.obj_poly(f)]) for f in fs}
        counts = np.zeros_like(p.furn, dtype=np.int16)
        for mask in masks.values():
            counts += mask
        body = counts > 0
        pulls = np.zeros_like(body)
        invalid = []
        for f in fs:
            other = counts > masks[f['id']].astype(np.int16)
            if np.count_nonzero(masks[f['id']] & (g.solid | other)) * layout.CELL ** 2 > R.OVERLAP_MIN:
                invalid.append(f['id'])
            extra = p._pull_mask(f)
            if extra is None:
                if f['id'] not in invalid:
                    invalid.append(f['id'])
                continue
            if f['id'] not in invalid and np.count_nonzero(extra & (g.solid | other)) * layout.CELL ** 2 > R.OVERLAP_MIN:
                invalid.append(f['id'])
            pulls |= extra
        occupied = body | pulls
        blocked = p._blocked(occupied | p.queue, (R.AISLE + layout.CELL) / 2)
        walk = ~blocked
        labels, _ = ndimage.label(walk)
        start = np.unique(labels[walk & g.entrance])
        reachable = np.isin(labels, start[start > 0])
        distance = ndimage.distance_transform_edt(~reachable) * layout.CELL if reachable.any() else np.full(body.shape, np.inf)
        bench = {f['id'] for f in fs if f['type'] == 'sofa' and f['size'][1] <= .6}
        unreachable = []
        for q in cand['seats']:
            if q['furniture'] in bench:
                continue
            j, i = g.ij(*q['pos'])
            if not (0 <= j < g.ny and 0 <= i < g.nx) or distance[j, i] > layout.REACH + 1e-9:
                unreachable.append(q['id'])
        main = self.target is None or p.reachable([(self.target.x, self.target.y)], occupied, R.MAIN_AISLE / 2)
        turn = True
        if len(cand['seats']) >= 6:
            clear = ndimage.distance_transform_edt(g.inside & ~g.solid & ~occupied & ~p.queue) * layout.CELL - layout.CELL / 2
            tables = [Z.obj_poly(f) for f in fs if f['type'] in ('table_2', 'table_4') or
                      (f['type'] == 'bar_table' and .6 <= f['size'][2] < .85)]
            turn = False
            if tables:
                near = ndimage.distance_transform_edt(~g.raster(tables)) * layout.CELL
                turn = bool((reachable & ~g.keep & (clear >= R.TURN_D / 2 + 1e-9) &
                             (near <= R.TURN_NEAR + R.TURN_D / 2)).any())
        return {'penalty': 100 * len(invalid) + len(unreachable) + 20 * (not main) + 3 * (not turn),
                'invalid': invalid, 'unreachable': unreachable, 'main': bool(main), 'turn': turn}


def without(cand, ids):
    out = copy.deepcopy(cand)
    # 생성 가구를 처음 제안하기 전에 제외하므로 원본 removed_objects는 늘리지 않음.
    centers = {tuple(f['center'][:2]) for f in out['furniture'] if f['id'] in ids}
    ids = set(ids) | {f['id'] for f in out['furniture'] if f['type'] == 'pendant_light' and tuple(f['center'][:2]) in centers}
    out['furniture'] = [f for f in out['furniture'] if f['id'] not in ids]
    out['seats'] = [q for q in out['seats'] if q['furniture'] not in ids]
    out['changed_objects'] = [i for i in out.get('changed_objects', []) if i not in ids]
    out['metrics']['seats'] = len(out['seats'])
    return out


def from_planner(base, p):
    out = copy.deepcopy(base)
    out['furniture'] = [f for f in base['furniture'] if f['type'] in layout.FIXED] + list(p.items)
    out['seats'] = []
    for f in p.items:
        for point in layout.seat_points(f):
            zone = Z.zone_of(point, p.space['zones'])
            out['seats'].append({'id': f"s_{len(out['seats']) + 1:02d}", 'pos': list(point),
                'zone': zone, 'area_type': layout.area_type(f, zone), 'furniture': f['id'], 'seat_type': f['type']})
    out['changed_objects'] = list(dict.fromkeys(out.get('changed_objects', []) + [f['id'] for f in p.items]))
    out['metrics']['seats'] = len(out['seats'])
    return out


def refill(space, cand, inspector, target):
    """줄인 자리를 재배치. 줄 배치와 분산 탐색 각각 최종 검사 60회·종류별 20회."""
    import modify
    state = modify.State(space, cand)
    p = state.p
    for f in p.items:
        extra = p._pull_mask(f)
        if extra is not None:
            p.furn |= extra
    if target >= 6:
        p.reserve_turn()
    p.policy = ST.policy(space)
    style = layout.STYLE_LAYOUT[cand['style']]
    p.cap = dict(style.get('cap', {}))
    p.bench_share = style.get('bench_share', .4)
    pattern = ST.pattern_for(style['pattern'], space, cand['style'])
    original_accept, original_mask = p.accept, p.accept_mask
    attempts = 0
    kinds = {}

    def guard(fn, *args, **kwargs):
        nonlocal attempts
        kind = args[0]['type']
        if attempts >= 60 or kinds.get(kind, 0) >= 20:
            return False
        saved = (p.furn, list(p.items), list(p.seats), set(p.inner_pts))
        if not fn(*args, **kwargs):
            return False
        attempts += 1
        kinds[kind] = kinds.get(kind, 0) + 1
        proposed = from_planner(cand, p)
        if not inspector.measure(proposed)['penalty']:
            return True
        p.furn, p.items, p.seats, p.inner_pts = saved
        return False

    p.accept = lambda *a, **kw: guard(original_accept, *a, **kw)
    p.accept_mask = lambda *a, **kw: guard(original_mask, *a, **kw)
    layout.fill(p, pattern, target)
    # 줄의 앞쪽이 막혀 예산을 소진한 경우, 방 전체에서 고르게 뽑은 자리도 비교.
    attempts = 0
    kinds.clear()
    while len(p.seats) + 2 <= target and attempts < 60:
        cap = p.policy.get('table4_cap')
        desired = round(target * p.policy.get('table4_share', 0) / 4)
        if cap is not None:
            desired = min(desired or (1 if target >= 12 else 0), cap)
        existing = sum(f['type'] == 'table_4' for f in p.items)
        got = None
        if desired > existing and not p.policy.get('wall_only') and len(p.seats) + 4 <= target:
            got = p.try_place('table_4', tries=8)
        if not got:
            got = p.try_place('table_2', tries=8)
        if not got:
            break
    out = from_planner(cand, p)
    if inspector.measure(out)['penalty']:
        return cand
    return out


def repair(space, candidate):
    import modify
    cand = copy.deepcopy(candidate)
    inspector = Inspector(space, cand)
    before = inspector.measure(cand)
    if not before['penalty']:
        return cand, []
    fixed_only = without(cand, {f['id'] for f in cand['furniture'] if f['type'] not in layout.FIXED})
    if not inspector.measure(fixed_only)['main']:
        return cand, [f"확인 필요: 후보 {cand['candidate_id']}는 고정 조건만으로 주 통로 확보 불가"]
    state = modify.State(space, cand)
    groups = []
    used = set()
    for f in state.p.items:
        if f['id'] in used or f['type'] in ('rug', 'pendant_light'):
            continue
        ids = {o['id'] for o in state.group(f)}
        # 서로 겹치는 세트는 하나로 묶어 상판·의자 일부만 남지 않게 함.
        overlap = [g for g in groups if g & ids]
        for g in overlap:
            ids |= g
            groups.remove(g)
        groups.append(ids)
        used |= ids
    current = before
    removed = 0
    while current['penalty'] and groups:
        choices = []
        for ids in groups:
            trial = without(cand, ids)
            result = inspector.measure(trial)
            choices.append((result['penalty'], -len(trial['seats']), ids, trial, result))
        best = min(choices, key=lambda row: row[:2])
        if best[0] > current['penalty']:
            break
        _, _, ids, cand, current = best
        groups.remove(ids)
        removed += 1
    if not current['penalty'] and len(cand['seats']) < len(candidate['seats']):
        cand = refill(space, cand, inspector, len(candidate['seats']))
        current = inspector.measure(cand)
    p = inspector.p
    p.items = [f for f in cand['furniture'] if f['type'] not in layout.FIXED]
    p.furn = p.g.raster([Z.obj_poly(f) for f in p.items if f['type'] not in ('rug', 'pendant_light')])
    p.seats = [tuple(q['pos']) for q in cand['seats']]
    p.inner_pts = {tuple(q['pos']) for q in cand['seats'] if any(f['id'] == q['furniture'] and
                   f['type'] == 'sofa' and f['size'][1] <= .6 for f in p.items)}
    cand['metrics']['min_aisle_m'] = p.min_aisle()
    note = (f"안전 재조정: 후보 {cand['candidate_id']} {len(candidate['seats'])}석 → {len(cand['seats'])}석, "
            f"가구 세트 {removed}묶음 제외. " + ('손님 동선·의자 여유 검사 통과, 직원 출입 별도' if not current['penalty'] else '남은 필수 조건 확인 필요'))
    return cand, [note]
