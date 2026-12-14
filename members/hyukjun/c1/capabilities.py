"""A.X·앱에 줄 변경 가능 범위. 명세와 현재 SSD 에셋을 함께 확인."""
import json
import pathlib
from functools import lru_cache

ROOT = pathlib.Path(__file__).resolve().parents[3]
ASSETS = ROOT / 'members/hyukjun/assets'
DATA = pathlib.Path('D:/cafe-preset/assets')


@lru_cache(maxsize=1)
def catalog():
    ids = json.loads((ROOT / 'docs/id_spec/cafepreset_id_spec.json').read_text(encoding='utf-8'))
    materials = json.loads((ASSETS / 'materials_map.json').read_text(encoding='utf-8'))
    allowed, missing = {}, []
    for surface, choices in ids['surface_materials'].items():
        allowed[surface] = []
        for key, name in choices.items():
            if key == 'wall_glass':
                continue  # ID 명세: 벽 전체를 유리로 바꾸는 변경은 제외
            entry = materials.get(key) or {}
            textures = [t for t in entry.get('textures', []) if not t.startswith('CP_')]
            absent = [f'{t}/{t}_1K-JPG_{suffix}.jpg' for t in textures
                      for suffix in ('Color', 'NormalGL', 'Roughness')
                      if not (DATA / 'textures' / t / f'{t}_1K-JPG_{suffix}.jpg').is_file()]
            if textures and not absent:
                allowed[surface].append({'id': key, 'name': name})
            else:
                missing.append({'id': key, 'files': absent, 'reason': '질감 파일 확인 필요'})
    models = [key for key in ids['models'] if (DATA / 'models/v3' / f'{key}.glb').is_file()]
    replace_types = ['seat_single', 'armchair', 'sofa', 'table_2', 'table_4', 'bar_stool', 'bar_table', 'shelf']
    editable_types = replace_types + ['plant', 'partition', 'rug', 'curtain']
    replace_models = [key for key in models if any(key.startswith(t + '_') for t in replace_types)]
    resize_types = [key for key, value in ids['furniture_types'].items() if value.get('resizable')]
    return {'materials': allowed, 'models': models, 'replace_models': replace_models,
            'replace_types': replace_types, 'add_types': editable_types, 'remove_types': editable_types,
            'move_types': editable_types, 'resize_types': resize_types,
            'resize_scales': ids['resize'], 'colors': list(ids['colors']), 'color_names': ids['colors'],
            'ops': list(ids['ops']), 'ops_3d': [x for x in ids['ops'] if x != 'set_zone_target'],
            'audio_ops': ['set_zone_target'], 'move_step_m': 0.3, 'missing_assets': missing,
            'restrictions': ['기존 유리창·문은 보존', '벽 전체를 유리로 바꾸기 제외',
                             '카운터·쇼케이스·장비는 고정', '벽 벤치 직접 모델 교체는 시연 범위 제외',
                             '펜던트 6모델은 스타일 연동, 직접 교체·추가 시연 제외',
                             '가구 하나 이동·돌리기·추가는 통로를 막아도 반영하고 알림, 벽·기둥·다른 가구와 겹치면 거절', '좌석 수·분위기·전체 배치는 통로·문 앞 규칙을 지킴']}


PLANTS = json.loads((ASSETS / 'plant_models.json').read_text(encoding='utf-8'))['models']
PRODUCT_TYPES = ['table_2', 'table_4', 'seat_single', 'armchair', 'sofa', 'plant', 'shelf']  # 앱에서 골라 추가하는 것


@lru_cache(maxsize=1)
def products():
    """종류마다 실제로 가진 제품 (세 스타일 모두). 파일이 있는 것만."""
    ids = json.loads((ROOT / 'docs/id_spec/cafepreset_id_spec.json').read_text(encoding='utf-8'))
    letters = ids['style_letter']
    out = {t: [] for t in PRODUCT_TYPES}
    for model in catalog()['replace_models']:
        kind = next((t for t in PRODUCT_TYPES if model.startswith(t + '_')), None)
        if kind:
            material, letter = model[len(kind) + 1:].rsplit('_', 1)
            out[kind].append({'model': model, 'file': f'v3/{model}', 'name': ids['material_ko'][material], 'style': letters[letter]})
    for model, plant in PLANTS.items():
        if (DATA / 'models' / f"{plant['file']}.glb").is_file():
            out['plant'].append({'model': model, **plant, 'style': letters[model[-1]]})
    return out


def check_output(output, candidate=None):
    if output.get('intent') != 'modify':
        return
    available = catalog()
    for op in output['ops']:
        if op['op'] == 'add' and op.get('type') not in available['add_types']:
            raise ValueError('현재 추가 가능한 가구·소품 목록에서 골라 주세요.')
        if op['op'] == 'replace':
            if op.get('with') not in available['replace_models']:
                raise ValueError('현재 교체 가능한 가구 모델 목록에서 골라 주세요.')
            selected = next((f for f in (candidate or {}).get('furniture', []) if f['id'] == op.get('target')), None)
            if selected and not op['with'].startswith(selected['type'] + '_'):
                raise ValueError('선택한 가구와 같은 종류의 모델을 골라 주세요.')
            if selected and selected['type'] == 'sofa' and selected['size'][1] <= .6:
                raise ValueError('벽 벤치 모델 교체는 현재 시연 목록에서 제외돼요.')
        if op['op'] == 'set_material':
            if op.get('target') == 'wall' and op.get('value') == 'wall_glass':
                continue  # 기존 C1의 material_not_allowed 문장으로 안내
            allowed = {x['id'] for x in available['materials'].get(op.get('target'), [])}
            if op.get('value') not in allowed:
                raise ValueError('현재 가진 재질 목록에서 골라 주세요.')


if __name__ == '__main__':
    print(json.dumps(catalog(), ensure_ascii=False, indent=2))
