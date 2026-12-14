"""병수 A.X의 안전장치 뒤 JSON → C1. 모델 추론·앱 화면은 담당하지 않음."""
import copy
import json
import math
import pathlib

import ax_context
import layout
import modify
import rules as R
import zones as Z

IDS = json.loads((pathlib.Path(__file__).resolve().parents[3] / 'docs/id_spec/cafepreset_id_spec.json').read_text(encoding='utf-8'))
REQ_KEYS = ('purpose', 'style', 'mods', 'seats', 'roasting', 'area_types', 'music_importance', 'budget_krw', 'missing')
OP_FIELDS = {'move': ('target', 'dx', 'dy'), 'add': ('type', 'count'),
             'remove': ('target',), 'resize': ('target', 'scale'), 'replace': ('target', 'with'),
             'set_seats': ('delta',), 'set_color': ('target', 'value'),
             'set_material': ('target', 'value'), 'set_light': ('level',),
             'set_zone_target': ('zone', 'level'), 'rotate': ('target', 'deg')}
C1_OPS = ('rotate',)  # 12.14 공간 스키마 v1.19. A.X(ID 명세)에는 아직 없어 say.py 가 만듦
FREE_OPS = ('move', 'rotate', 'add', 'resize')  # 사장님이 가구 하나를 직접 바꾸는 명령: 통로를 막아도 하고 알림 (12.14 혁준)


def normalize(output):
    """안내 출력을 요구사항으로 바꿔 실행하지 않음. 명세 밖 값은 명확히 거절."""
    value = json.loads(output) if isinstance(output, str) else copy.deepcopy(output)
    if not isinstance(value, dict):
        raise ValueError('A.X 출력은 JSON 객체여야 함')
    intent = value.get('intent')
    if intent in ('clarify', 'reject', 'answer'):
        needed = {'clarify': ('field', 'question', 'options'), 'reject': ('reason',), 'answer': ('topic', 'text')}[intent]
        if any(k not in value for k in needed):
            raise ValueError(f'{intent} 필드 누락')
        return value
    if intent == 'requirements':
        if set(value) - set(REQ_KEYS) - {'intent'}:
            raise ValueError('명세 밖 요구사항 필드')
        req = {k: copy.deepcopy(value[k]) for k in REQ_KEYS if k in value}
        purpose = req.get('purpose')
        if not isinstance(purpose, dict):
            raise ValueError('purpose 객체 없음')
        for key, allowed in IDS['requirement_values'].items():
            if not key.startswith('purpose.'):
                continue
            field = key.split('.')[1]
            v = purpose.get(field)
            if field in ('menu', 'peak', 'extras') and v is not None and not isinstance(v, list):
                raise ValueError(f'{key}는 배열이어야 함')
            values = v if isinstance(v, list) else [v]
            if any(x is not None and (not isinstance(x, str) or x not in allowed) for x in values):
                raise ValueError(f'명세 밖 {key}: {v}')
        if req.get('style') is not None and (not isinstance(req['style'], str) or req['style'] not in IDS['styles']):
            raise ValueError('명세 밖 style')
        if not isinstance(req.get('mods', []), list) or any(not isinstance(m, str) or m not in IDS['mods'] for m in req.get('mods', [])):
            raise ValueError('명세 밖 mods')
        n = req.get('seats')
        if n is not None and (type(n) is not int or n <= 0):
            raise ValueError('seats는 양의 정수 또는 null')
        return {'intent': intent, **req}
    if intent != 'modify' or not isinstance(value.get('ops'), list) or not value['ops']:
        raise ValueError('A.X intent 또는 ops 오류')
    # 12.11: 명령 하나가 틀려도 전체를 버리지 않음. 명령별 판단은 split_ops (되는 것만 반영, 안 되는 것은 이유와 함께 뺌)
    return value


OP_EXTRA = {'set_style': ('value', 'mods'), 'add': ('near', 'model', 'instead')}
LEVELS = {'set_light': ('brighter', 'dimmer', 'warmer', 'cooler'), 'set_zone_target': ('quieter', 'louder')}


def _num(v):
    return type(v) in (int, float) and math.isfinite(v)


def check_op(op, cand=None):
    """명령 하나 → (반영할 명령 또는 None, 뺀 이유 문장 또는 None, 알림 목록). 명세·가진 에셋 범위 안만 통과."""
    import capabilities
    cat = capabilities.catalog()
    if not isinstance(op, dict) or op.get('op') not in (*IDS['ops'], *C1_OPS):
        return None, '이 요청은 아직 지원하지 않아요.', []
    kind = op['op']
    notes=[]
    if kind=='add' and 'count' not in op:
        op={**op,'count':1}
        notes.append('추가 개수가 없어 기본 1개로 반영했어요.')
    if kind=='add' and 'near' not in op:
        notes.append('위치를 말씀하지 않아 빈자리를 찾아 놓았어요. 놓인 가구를 눌러 옮길 수 있어요.')
    required = OP_FIELDS.get(kind, ())
    if any(k not in op for k in required):
        return None, '무엇을 어떻게 바꿀지 정보가 부족해서 하지 않았어요.', []
    keep = {'op': kind, **{k: op[k] for k in (*required, *OP_EXTRA.get(kind, ())) if k in op}}
    if kind == 'add' and 'near' not in op:
        keep.pop('near', None)
    extra = [k for k in op if k not in keep and k != 'op']
    if extra:  # 예: resize의 shape (명세에 없는 필드) → 빼고 나머지만 반영
        notes.append(f"'{', '.join(extra)}'는 바꿀 수 없는 항목이라 빼고 반영했어요.")
    if kind == 'add' and keep.get('near') is None:
        keep.pop('near', None)
    names = cat['color_names']
    ids = {x['id'] for x in (cand or {}).get('furniture', [])}
    tg = keep.get('target')
    if cand and 'furniture' in cand and kind in ('move', 'rotate', 'remove', 'resize', 'replace') and tg not in ids:
        return None, '말씀하신 가구를 찾지 못했어요. 3D에서 가구를 눌러 고른 뒤 말씀해 주세요.', notes
    if cand and 'furniture' in cand and kind == 'set_color' and tg not in ('floor', 'wall', 'ceiling') and tg not in ids:
        return None, '말씀하신 가구를 찾지 못했어요. 3D에서 가구를 눌러 고른 뒤 말씀해 주세요.', notes
    if kind == 'set_style':
        if keep.get('value') and keep['value'] not in IDS['styles']:
            keep.pop('value')
            notes.append('없는 스타일 이름이라 스타일은 그대로 두었어요.')
        mods = keep.get('mods')
        if mods is not None:
            if not isinstance(mods, list):
                mods = []
            light = [m for m in mods if m in LEVELS['set_light']]
            bad = [m for m in mods if m not in IDS['mods'] and m not in light]
            keep['mods'] = [m for m in mods if m in IDS['mods']]
            if bad:
                notes.append(f"지원하지 않는 분위기({', '.join(map(str, bad))})는 뺐어요.")
            if light:  # 예: mods:["warmer"] → 조명 단계 명령 (A.X 실제 출력 12.11)
                keep['_light'] = light
            if not keep['mods'] and 'value' in keep:
                keep.pop('mods')
        if not keep.get('value') and not keep.get('mods') and not keep.get('_light'):
            return None, '바꿀 스타일이나 분위기를 알아듣지 못했어요.', notes
    elif kind == 'set_seats':
        d = keep['delta']
        if not (type(d) is int and d != 0 or d in ('+', '-')):
            return None, '좌석을 몇 개 바꿀지 알아듣지 못했어요.', notes
    elif kind == 'move':
        if not (_num(keep['dx']) and _num(keep['dy'])):
            return None, '옮길 거리를 알아듣지 못했어요.', notes
    elif kind == 'rotate':
        if not _num(keep['deg']) or not keep['deg'] % 360:
            return None, '얼마나 돌릴지 알아듣지 못했어요.', notes
    elif kind == 'resize':
        if not _num(keep['scale']):
            return None, '크기를 얼마나 바꿀지 알아듣지 못했어요.', notes
    elif kind in ('set_light', 'set_zone_target'):
        if keep['level'] not in LEVELS[kind]:
            return None, '조명·음악을 어떻게 바꿀지 알아듣지 못했어요.', notes
        if kind == 'set_zone_target' and keep['zone'] not in IDS['area_types']:
            return None, '말씀하신 구역을 찾지 못했어요.', notes
    elif kind == 'set_color':
        if keep['value'] not in names:
            return None, f"가진 색 목록에 없는 색이에요. 고를 수 있는 색: {', '.join(names.values())}", notes
    elif kind == 'set_material':
        tg, v = keep['target'], keep['value']
        if tg not in IDS['surface_materials']:
            # 12.11: A.X는 "이 테이블 원목으로"를 set_material(target=가구, value=재질)로 냄.
            # 가구 재질은 ID 명세에서 재질별 모델이라 replace(같은 종류·그 재질 모델)로 바꿔 반영
            furn = [x for x in (cand or {}).get('furniture', []) if x['id'] == tg] or \
                   [x for x in (cand or {}).get('furniture', []) if x['type'] == tg]
            if len(furn) != 1:
                if furn:
                    return None, '어느 가구인지 3D에서 눌러 고른 뒤 말씀해 주세요.', notes
                if tg in IDS['furniture_types']:
                    return None, '지금 배치에 그 가구가 없어요.', notes
                return None, '바닥·벽·천장 재질만 바꿀 수 있어요.', notes
            f = furn[0]
            if f['type'] not in cat['replace_types']:
                return None, '그 가구는 재질을 바꿀 수 없어요.', notes
            mat = str(v).split('_')[-1] if str(v).startswith(f['type']) else str(v)
            got = resolve_model(f"{f['type']}_{mat}_x", f['type'], (cand or {}).get('style'))
            if not got[0]:
                return None, got[1], notes
            notes.append(got[1])
            return check_op({'op': 'replace', 'target': f['id'], 'with': got[0]}, cand)[0], None, notes
        ok = {x['id'] for x in cat['materials'].get(tg, [])}
        if v not in ok and not (tg == 'wall' and v == 'wall_glass'):  # 벽 유리는 C1 문장으로 안내
            names_ = '·'.join(x['name'] for x in cat['materials'].get(tg, []))
            return None, f'가진 재질 목록에 없어요. 고를 수 있는 재질: {names_}', notes
    elif kind == 'add':
        if keep['type'] not in cat['add_types']:
            return None, '그 가구는 지금 추가할 수 있는 목록에 없어요.', notes
        if keep.get('near') is not None and keep['near'] not in IDS['near'] and keep['near'] not in ids:
            keep.pop('near')
            notes.append('말씀하신 위치를 몰라서 빈자리에 놓았어요.')
        c = keep.get('count', 1)
        if type(c) is not int or c < 1:
            return None, '추가 개수는 1 이상의 정수로 말씀해 주세요.', notes
    elif kind == 'replace':
        w = LEGACY_MODELS.get(keep['with'], keep['with'])
        f = next((x for x in (cand or {}).get('furniture', []) if x['id'] == keep['target']), None)
        if not isinstance(w, str):
            return None, '바꿀 모델을 알아듣지 못했어요.', notes
        if w not in cat['replace_models']:
            # 12.11: A.X가 "종류_재질_스타일" 규칙으로 없는 ID를 만든 경우 (예: 화이트에 없는 가죽 소파)
            # → 같은 종류·같은 재질의 다른 스타일 모델로 맞춤. ID 명세 models 안에서만 고름
            got = resolve_model(w, f['type'] if f else None, (cand or {}).get('style'))
            if not got[0]:
                return None, got[1], notes
            w = got[0]
            notes.append(got[1])
        keep['with'] = w
        if f and not w.startswith(f['type'] + '_'):
            return None, '고른 가구와 같은 종류의 모델로만 바꿀 수 있어요.', notes
        if f and f['type'] == 'sofa' and f['size'][1] <= .6:
            return None, '벽 벤치는 모델을 바꿀 수 없어요.', notes
    return keep, None, notes


MAT_KO = IDS.get('material_ko', {})
STYLE_LETTER = {v: k for k, v in IDS.get('style_letter', {}).items()}  # 명세는 글자 → 스타일
SAME_MAT = {'steel': 'metal', 'metal': 'steel'}  # 둘 다 '철제'. 다른 재질로 바꿀 때는 알림


def resolve_model(want, ftype=None, style=None):
    """없는 모델 ID → (가진 모델 ID 또는 None, 안내 문장)."""
    import capabilities
    have = capabilities.catalog()['replace_models']
    ftype = ftype or next((t for t in sorted(capabilities.catalog()['replace_types'], key=len, reverse=True)
                           if want.startswith(t + '_')), None)
    if not ftype:
        return None, '고른 가구와 같은 종류의 모델로만 바꿀 수 있어요.'
    # 종류 이름이 틀려도(예: table_glass_w) 재질 = 끝에서 두 번째 조각
    mat = want[len(ftype) + 1:].rsplit('_', 1)[0] if want.startswith(ftype + '_') else (want.split('_')[-2] if want.count('_') >= 2 else '')
    same_type = [m for m in have if m.startswith(ftype + '_')]
    used = mat
    hits = [m for m in same_type if m[len(ftype) + 1:].rsplit('_', 1)[0] == mat]
    if not hits and mat in SAME_MAT:
        used = SAME_MAT[mat]
        hits = [m for m in same_type if m[len(ftype) + 1:].rsplit('_', 1)[0] == used]
    if hits:
        letter = STYLE_LETTER.get(style)
        pick = next((m for m in hits if m.endswith('_' + str(letter))), hits[0])
        msg = f"{MAT_KO.get(used, used)} 모델로 바꿨어요" + (" (같은 철제)" if used != mat else "")
        return pick, msg + ('.' if pick.endswith('_' + str(letter)) else ' — 다른 스타일의 모델을 가져왔어요.')
    mats = sorted({MAT_KO.get(m[len(ftype) + 1:].rsplit('_', 1)[0], m) for m in same_type})
    return None, f"그 재질 모델이 없어요. 고를 수 있는 재질: {', '.join(mats)}"


LEGACY_MODELS = (IDS.get('legacy_ids') or {}).get('models', {}) if isinstance(IDS.get('legacy_ids'), dict) else {}


def _failed(op, reason, message):
    """modify._fail 과 같은 모양: 명령 필드 + op + reason + message."""
    op = op if isinstance(op, dict) else {'op': str(op)}
    return {**{k: v for k, v in op.items() if k != 'op'}, 'op': str(op.get('op')), 'reason': reason, 'message': message}


def split_ops(ops, cand=None):
    kept, dropped, notes = [], [], []
    for op in ops:
        k, why, n = check_op(op, cand)
        notes += n
        if k is None:
            dropped.append(_failed(op, 'unsupported', why))
            continue
        light = k.pop('_light', None)
        if k['op'] != 'set_style' or k.get('value') or k.get('mods'):
            kept.append(k)
        for lv in light or []:
            kept.append({'op': 'set_light', 'level': lv})
            notes.append('분위기 대신 조명 색·밝기로 반영했어요.')
    return kept, dropped, notes


LAYOUT_OPS = ('move', 'rotate', 'add', 'remove', 'resize', 'set_seats', 'replace')


def _door_front(insp, cand, space):
    """주 출입구나 다른 문 바로 앞에 있는 가구."""
    g = insp.p.g
    walls = {w['id']: w for w in space['walls']}
    front = g.entrance | g.raster([Z.wall_band(walls[o['wall']], R.DOOR_FRONT, o['offset'] - o['w'] / 2, o['offset'] + o['w'] / 2)
                                   for o in space['openings'] if o.get('type') == 'door' and not o.get('is_entrance') and o['wall'] in walls])
    return {f['id'] for f in cand['furniture'] if f['type'] not in (*layout.FIXED, *modify.LAYER) and
            (g.raster([modify._box(f)]) & front).any()}


def free_notice(insp, before, after, cand0, cand1, staff, space):
    """직접 옮긴 뒤 새로 막힌 것 → 알림 한 줄 (없으면 None). 막아도 명령은 반영함."""
    out = []
    if _door_front(insp, cand1, space) - _door_front(insp, cand0, space):
        out.append('출입문 앞을 막고 있어요')
    if before['main'] and not after['main']:
        out.append('입구에서 카운터까지 가는 길이 1.2 m보다 좁아졌어요')
    n = len(set(after['unreachable']) - set(before['unreachable']))
    if n and len(after['unreachable']) > len(before['unreachable']):
        out.append(f"걸어가기 어려운 자리가 {len(after['unreachable'])}석 있어요")
    if len(after['invalid']) > len(before['invalid']):
        out.append('의자를 뒤로 뺄 자리가 부족한 곳이 있어요')
    if staff:
        out.append('직원이 주방에 드나드는 길이 좁아졌어요')
    return '말씀하신 대로 두었어요. 다만 ' + ', '.join(out) + '.' if out else None


def apply_checked(space, cand, ops):
    """명령을 하나씩 반영하고, 그때마다 실제 가구로 손님 동선·의자 여유를 다시 잼 (safety.Inspector).
    12.14 혁준: 직접 옮기기·돌리기·추가·크기(FREE_OPS)는 통로를 막아도 반영하고 알림만. 나머지는
    전보다 나빠지면 그 명령만 되돌림. 분위기(mods)는 모양은 남기고 더한 가구만 뺌."""
    import safety
    import equipment
    import equipment_check
    insp = safety.Inspector(space, cand)
    seen = insp.measure(cand)
    pen = seen['penalty']
    geometry = set(equipment_check.validate(space,equipment.place(space,cand)[0],cand))
    v0, r0 = space['meta']['version'], cand.get('revision', 1)
    seats0, aisle0 = cand['metrics']['seats'], cand['metrics']['min_aisle_m']
    total = {'status': 'ok', 'candidate_id': cand['candidate_id'], 'base_version': cand['base_version'],
             'applied': [], 'failed': [], 'alternatives': [], 'notices': []}
    cur_s, cur_c = space, cand
    for op in ops:
        s2, c2, r = modify.apply(cur_s, cur_c, [op])
        if r['applied'] and (op['op'] in LAYOUT_OPS or (op['op'] == 'set_style' and op.get('mods'))):
            now = insp.measure(c2)
            p2 = now['penalty']
            g2 = set(equipment_check.validate(s2,equipment.place(s2,c2)[0],c2))
            if op['op'] in FREE_OPS:
                note = free_notice(insp, seen, now, cur_c, c2, bool(g2-geometry), s2)
                if note:
                    r['notices'].append(note)
                pen, geometry = p2, g2  # 이제부터는 이 상태가 기준
            if (p2 > pen or g2-geometry) and op['op'] == 'set_style':
                s2, c2, r = modify.apply(cur_s, cur_c, [op], mods_furniture=False)
                now = insp.measure(c2)
                p2 = now['penalty']
                g2 = set(equipment_check.validate(s2,equipment.place(s2,c2)[0],c2))
                r['notices'].append('분위기는 바꿨지만, 통로가 좁아져서 가구는 더하지 않았어요.')
            if p2 > pen or g2-geometry:
                total['failed'].append(_failed(op, 'aisle_too_narrow', modify._msg('aisle_too_narrow')))
                continue
            pen, seen = p2, now
            geometry = g2
        for k in ('applied', 'failed', 'alternatives', 'notices'):
            total[k] += r[k]
        cur_s, cur_c = s2, c2
    changed = bool(total['applied'])
    if changed:
        cur_c['revision'] = r0 + 1
        if cur_s['meta']['version'] != v0:
            cur_s['meta']['version'] = v0 + 1
            cur_c['base_version'] = v0 + 1
    total['new_version'] = cur_s['meta']['version']
    total['new_revision'] = cur_c.get('revision', 1)
    total['changed'] = {'seats': [seats0, cur_c['metrics']['seats']], 'min_aisle_m': [aisle0, cur_c['metrics']['min_aisle_m']]}
    total['status'] = 'failed' if not changed else ('partial' if total['failed'] else 'ok')
    return cur_s, cur_c, total


def context(space, cand, selected=None):
    """매 턴 현재 후보로 목록 재작성. 삭제·추가 뒤 낡은 target을 넘기지 않음."""
    objects = ax_context.objects(space, cand)
    if selected is not None and selected not in dict(objects):
        selected = None
    return {'style': cand['style'], 'seats': cand['metrics']['seats'],
            'objects': objects, 'selected': selected, 'window_line': ax_context.window_line(space)}


def system_prompt(client, space, cand=None, selected=None):
    """현재 병수 AXClient의 실제 함수 인자와 맞춤. 모델 서버 호출은 하지 않음."""
    if cand is None:
        return client.sys_requirements(ax_context.space_line(space))
    c = context(space, cand, selected)
    # window_line은 별도 정보. 현 sys_modify가 받지 않는 인자로 넘기지 않음.
    return client.sys_modify(style=c['style'], seats=c['seats'], objects=c['objects'], selected=c['selected']) + '\n분위기를 따뜻하게/포근하게/아늑하게 요청하면 set_style의 mods:["cozier"]로 처리한다. 스타일 value는 넣지 않는다. 조명만 따뜻하게는 set_light level warmer. 재질·분위기 수정은 현재 스타일을 유지한다.'


def pending(req):
    """현재 배치에 아직 효과가 없는 값. 받았다고 구현된 것으로 표시하지 않음."""
    purpose = req.get('purpose') or {}
    out = [f'purpose.{k}' for k in ('customer', 'menu', 'peak', 'price') if purpose.get(k)]
    out += [f'purpose.extras.{x}' for x in (purpose.get('extras') or []) if x != 'pet']
    if 'pet' in (purpose.get('extras') or []):
        out += ['purpose.extras.pet.spacing', 'purpose.extras.pet.leash_anchor']
    out += [k for k in ('roasting', 'area_types', 'music_importance', 'budget_krw') if req.get(k)]
    return out


def apply(space, cand, output):
    """→ intent별 결과. clarify·reject·answer는 배치 함수를 호출하지 않음."""
    value = normalize(output)
    intent = value['intent']
    if intent in ('clarify', 'reject', 'answer'):
        return {'intent': intent, 'response': value, 'space': space, 'candidate': cand, 'changed': False}
    if intent == 'requirements':
        new_space, candidates, notes = layout.make_candidates(space, value)
        return {'intent': intent, 'requirements': value, 'space': new_space, 'candidates': candidates,
                'notes': notes, 'pending_fields': pending(value), 'changed': True}
    if cand is None:
        raise ValueError('수정할 후보 없음')
    kept, dropped, notes = split_ops(value['ops'], cand)
    if kept:
        new_space, candidate, result = apply_checked(space, cand, kept)
    else:
        new_space, candidate = space, cand
        result = {'status': 'failed', 'candidate_id': cand.get('candidate_id'), 'applied': [], 'failed': [],
                  'alternatives': [], 'notices': [], 'changed': {}}
    result['notices'] = notes + result['notices']  # 뺀 명령은 실행 결과(failed, 명세 사유만)가 아니라 dropped 로 따로
    return {'intent': intent, 'space': new_space, 'candidate': candidate,
            'exec_result': result, 'dropped': dropped, 'context': context(new_space, candidate),
            'changed': bool(result['applied'])}
