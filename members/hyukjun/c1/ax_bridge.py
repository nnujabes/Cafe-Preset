"""병수 A.X의 안전장치 뒤 JSON → C1. 모델 추론·앱 화면은 담당하지 않음."""
import copy
import json
import math
import pathlib

import ax_context
import layout
import modify

IDS = json.loads((pathlib.Path(__file__).resolve().parents[3] / 'docs/id_spec/cafepreset_id_spec.json').read_text(encoding='utf-8'))
REQ_KEYS = ('purpose', 'style', 'mods', 'seats', 'roasting', 'area_types', 'music_importance', 'budget_krw', 'missing')
OP_FIELDS = {'move': ('target', 'dx', 'dy'), 'add': ('type', 'count', 'near'),
             'remove': ('target',), 'resize': ('target', 'scale'), 'replace': ('target', 'with'),
             'set_seats': ('delta',), 'set_color': ('target', 'value'),
             'set_material': ('target', 'value'), 'set_light': ('level',),
             'set_zone_target': ('zone', 'level')}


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
    for op in value['ops']:
        if not isinstance(op, dict) or op.get('op') not in IDS['ops']:
            raise ValueError('명세 밖 수정 명령')
        kind = op['op']
        required = OP_FIELDS.get(kind, ())
        if any(k not in op for k in required):
            raise ValueError(f'{kind} 필드 누락: {required}')
        if kind == 'set_style' and not (op.get('value') or op.get('mods')):
            raise ValueError('set_style에는 value 또는 mods 필요')
        if kind == 'set_seats' and not (type(op['delta']) is int or op['delta'] in ('+', '-')):
            raise ValueError('set_seats.delta 오류')
        for k in ('dx', 'dy', 'scale'):
            if k in op and (type(op[k]) not in (int, float) or not math.isfinite(op[k])):
                raise ValueError(f'{kind}.{k} 숫자 오류')
    return value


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
    new_space, candidate, result = modify.apply(space, cand, value['ops'])
    return {'intent': intent, 'space': new_space, 'candidate': candidate,
            'exec_result': result, 'context': context(new_space, candidate),
            'changed': bool(result['applied'])}
