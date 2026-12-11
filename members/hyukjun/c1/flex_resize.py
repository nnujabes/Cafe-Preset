"""Bounded table enlargement: move neighboring sets, then remove minimal sets.

Never mutates the caller while searching. The selected table is preserved.
"""
import copy
import itertools

import layout
import safety
import zones as Z


def propose(st, cand, target, size):
    import modify
    source = copy.deepcopy(st.p.items)
    fixed = [f for f in cand['furniture'] if f['type'] in layout.FIXED]
    old_top = copy.deepcopy(target.get('top_size'))
    enlarged = Z.obj_poly({**target, 'size': size})
    groups, used = [], {target['id']}
    for f in sorted(st.p.items, key=lambda f: enlarged.distance(Z.obj_poly(f))):
        if f['id'] in used or f['type'] not in ('table_2', 'table_4', 'sofa', 'armchair', 'bar_table'):
            continue
        if enlarged.distance(Z.obj_poly(f)) > 1.5:
            continue
        group = st.group(f)
        ids = {g['id'] for g in group}
        if target['id'] in ids:
            continue
        used |= ids
        groups.append(ids)
        if len(groups) == 5:
            break

    def attempt(moves, removed):
        items = [copy.deepcopy(f) for f in source if f['id'] not in removed]
        for f in items:
            if f['id'] in moves:
                dx, dy = moves[f['id']]
                f['center'][0] = round(f['center'][0] + dx, 3)
                f['center'][1] = round(f['center'][1] + dy, 3)
            if f['id'] == target['id']:
                f['size'] = list(size)
                if old_top:
                    f['top_size'] = [round(old_top[i] * size[i] / target['size'][i], 3) for i in (0, 1)]
        proposal = {**cand, 'furniture': fixed + items}
        trial = modify.State(st.space, proposal)
        for f in trial.p.items:
            if f['id'] == target['id'] or f['id'] in moves:
                if trial.check(f):
                    return None
        proposal['seats'] = [{'id': f's_{i:02}', 'pos': list(pt), 'furniture': f['id']}
                            for i, (f, pt) in enumerate((f, pt) for f in items for pt in layout.seat_points(f))]
        if safety.Inspector(st.space, proposal).measure(proposal)['penalty']:
            return None
        # The normal resize branch applies the requested size/top once.
        selected = next(f for f in items if f['id'] == target['id'])
        selected['size'] = list(target['size'])
        if old_top:
            selected['top_size'] = old_top
        return {'items': items, 'moved': sorted(moves), 'removed': sorted(removed)}

    offsets = [(dx, dy) for step in (.3, .6, .9) for dx, dy in
               ((step, 0), (-step, 0), (0, step), (0, -step))]
    # Moves preserve seat count and are preferred over deleting another set.
    for group in groups:
        for offset in offsets:
            result = attempt({key: offset for key in group}, set())
            if result:
                return result
    # Only seating sets may be removed; fixed equipment and other furniture stay.
    for n in (1, 2):
        combinations = list(itertools.combinations(groups, n))
        combinations.sort(key=lambda gs: sum(f.get('seats', 0) for f in source
                                             if f['id'] in set().union(*gs)))
        for gs in combinations:
            result = attempt({}, set().union(*gs))
            if result:
                return result
    return None
