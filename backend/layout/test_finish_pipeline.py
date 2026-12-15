"""A.X ops → C1 공간 → 3D 장면 → JS 마감 선택까지 실제 값으로 검사."""
import json
import pathlib
import subprocess
import unittest

import audit as A
import ax_bridge as B
from replay_ax_samples import fixture

STATE = pathlib.Path('D:/cafe-preset/assets/c1view/state/T2_a.json')


class FinishTests(unittest.TestCase):
    def test_atmosphere_persists_across_turns(self):
        space, cand = fixture()
        result = B.apply(space, cand, {'intent': 'modify', 'ops': [
            {'op': 'set_style', 'mods': ['brighter']}]})
        self.assertEqual(result['candidate']['mods'], ['brighter'])
        result = B.apply(result['space'], result['candidate'], {'intent': 'modify', 'ops': [
            {'op': 'set_material', 'target': 'floor', 'value': 'floor_wood'}]})
        scene, _ = A.C1V.view_of(json.loads(STATE.read_text(encoding='utf-8'))['spec'], 'T2', result['space'], result['candidate'], [])
        self.assertEqual(scene['c1_mods'], ['brighter'])
        self.assertEqual(scene['finish_overrides']['floor']['material'], 'floor_wood')
        A.VS.errs.clear()
        A.VS.shape_check(result['candidate'], 'cand', A.VS.schema('candidate.schema.json'))
        self.assertEqual(A.VS.errs, [])

    def test_added_plant_is_in_view_and_removed_plant_is_gone(self):
        space, cand = fixture()
        result = B.apply(space, cand, {'intent': 'modify', 'ops': [
            {'op': 'add', 'type': 'plant', 'count': 1, 'near': 'window'}]})
        self.assertFalse(result['exec_result']['failed'])
        target = result['exec_result']['applied'][0]['new_ids'][0]
        state = json.loads(STATE.read_text(encoding='utf-8'))
        # 도형은 fixture 공간 기준, 보기용 원본 형식은 저장 장면을 사용.
        scene, _ = A.C1V.view_of(state['spec'], 'test', result['space'], result['candidate'], [])
        self.assertTrue(any(o['id'] == target and o['type'] == 'plant' for o in scene['objects']))
        result = B.apply(result['space'], result['candidate'], {'intent': 'modify', 'ops': [
            {'op': 'remove', 'target': target}]})
        scene, _ = A.C1V.view_of(state['spec'], 'test', result['space'], result['candidate'], [])
        self.assertFalse(any(o['id'] == target for o in scene['objects']))

    def test_model_replace_reaches_view_and_style_can_reset_it(self):
        state = json.loads(STATE.read_text(encoding='utf-8'))
        original = next(f for f in state['cand']['furniture'] if f['type'] == 'table_2')
        target = original['id']
        model = 'table_2_oak_w' if original['model'] == 'table_2_marble_w' else 'table_2_marble_w'
        result = B.apply(state['space'], state['cand'], {'intent': 'modify', 'ops': [
            {'op': 'replace', 'target': target, 'with': model}]})
        self.assertFalse(result['exec_result']['failed'])
        scene, _ = A.C1V.view_of(state['spec'], 'T2', result['space'], result['candidate'], [])
        self.assertTrue(any(o.get('asset_model') == f'v3/{model}' for o in scene['objects'] if o.get('of') == target))
        result = B.apply(result['space'], result['candidate'], {'intent': 'modify', 'ops': [
            {'op': 'set_style', 'value': 'modern'}]})
        scene, _ = A.C1V.view_of(state['spec'], 'T2', result['space'], result['candidate'], [])
        self.assertFalse(any(o.get('asset_model') for o in scene['objects']))

    def test_ops_reach_3d_and_survive_style_change(self):
        state = json.loads(STATE.read_text(encoding='utf-8'))
        output = {'intent': 'modify', 'ops': [
            {'op': 'set_material', 'target': 'floor', 'value': 'floor_wood'},
            {'op': 'set_material', 'target': 'wall', 'value': 'wall_brick'},
            {'op': 'set_material', 'target': 'ceiling', 'value': 'ceiling_wood'},
            {'op': 'set_color', 'target': 'wall', 'value': 'sage_green'},
            {'op': 'set_light', 'level': 'brighter'},
        ]}
        result = B.apply(state['space'], state['cand'], output)
        self.assertFalse(result['exec_result']['failed'])
        result = B.apply(result['space'], result['candidate'],
                         {'intent': 'modify', 'ops': [{'op': 'set_style', 'value': 'modern'}]})
        self.assertFalse(result['exec_result']['failed'])
        space, cand = result['space'], result['candidate']
        V = A.VS
        V.errs.clear()
        V.shape_check(space, 'space', V.schema('space.schema.json'))
        V.check_space(space, 'space')
        V.shape_check(cand, 'cand', V.schema('candidate.schema.json'))
        V.check_candidate(cand, space, 'cand')
        self.assertEqual(V.errs, [])
        self.assertEqual(space['surfaces']['floor_source'], 'user')
        scene, _ = A.C1V.view_of(state['spec'], 'T2', space, cand, [])
        self.assertEqual(scene['finish_overrides']['floor']['material'], 'floor_wood')
        self.assertEqual(scene['c1_lighting']['brightness'], 1)
        js = pathlib.Path(__file__).resolve().parents[2] / 'frontend/viewer/test-finish-overrides.mjs'
        proc = subprocess.run(['node', str(js)], input=json.dumps(scene), text=True,
                              encoding='utf-8', capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        print(proc.stdout.strip())


if __name__ == '__main__':
    unittest.main()
