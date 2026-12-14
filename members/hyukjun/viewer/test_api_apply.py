"""로컬 시제품 API의 A.X 출력 전달·저장 분기 검사. HTTP·모델 서버는 호출하지 않음."""
import copy
import json
import pathlib
import sys
import unittest
from unittest.mock import patch

import shutil
import tempfile

import serve
import c1_store
import c1_view
import layout

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / 'yappang/ax/client'))
from ax_client import AXClient


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.state = json.loads(pathlib.Path('D:/cafe-preset/assets/c1view/state/T2_a.json').read_text(encoding='utf-8'))
        serve.AX_HISTORY.clear()
        # 12.11 채팅은 스타일별 상태 파일에 씀 → 임시 폴더 (D: 원본 보존)
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        (self.tmp / 'state').mkdir()
        shutil.copy('D:/cafe-preset/assets/c1view/state/T2_rules1211_a.json', self.tmp / 'state')
        self.keep = (c1_view.STATE, c1_view.OUT)
        c1_view.STATE, c1_view.OUT = self.tmp / 'state', self.tmp

    def tearDown(self):
        c1_view.STATE, c1_view.OUT = self.keep
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_spoken_warmth_keeps_visible_vintage_style(self):
        # 모델이 임의로 화이트를 넣어도, 스타일 이름을 말하지 않았으면 지금 보는 빈티지 상태에만 분위기 반영
        answer = {'final': {'intent': 'modify', 'ops': [
            {'op': 'set_style', 'value': 'white_minimal', 'mods': ['cozier']}]},
            'raw': '', 'changed': False, 'history': [], 'ms': 123}
        white0 = copy.deepcopy(c1_store.get('T2_rules1211_a', 'white_minimal')['cand'])
        with patch.object(AXClient, 'ask', return_value=answer) as ask:
            out = serve.api_chat({'scene': 'T2_rules1211_a', 'style': 'vintage_industrial', 'text': '따뜻한 분위기로 만들어줘'})
        self.assertIn('style=vintage_industrial', ask.call_args.args[0])
        self.assertEqual(ask.call_args.args[2], '따뜻한 분위기로 만들어줘')
        self.assertEqual(out['style'], 'vintage_industrial')
        self.assertIsNone(out['switch_style'])
        v = c1_store.get('T2_rules1211_a', 'vintage_industrial')['cand']
        self.assertEqual(v['style'], 'vintage_industrial')
        self.assertIn('cozier', v.get('mods', []))
        self.assertEqual(c1_store.get('T2_rules1211_a', 'white_minimal')['cand'], white0)

    def test_apply_saves_actual_changed_space(self):
        base = (c1_view.STATE / 'T2_rules1211_a.json').read_bytes()
        result = serve.api_apply({'scene': 'T2_rules1211_a', 'style': 'white_minimal', 'ax_output': {'intent': 'modify', 'ops': [
            {'op': 'set_material', 'target': 'floor', 'value': 'floor_tile'}]}})
        self.assertTrue(result['changed'])
        st = c1_store.get('T2_rules1211_a', 'white_minimal')
        self.assertEqual(st['space']['surfaces']['floor'], 'floor_tile')
        self.assertEqual(st['space']['surfaces']['floor_source'], 'user')
        self.assertEqual((c1_view.STATE / 'T2_rules1211_a.json').read_bytes(), base)  # 원본은 그대로
        self.assertNotEqual(c1_store.get('T2_rules1211_a', 'modern')['space']['surfaces'].get('floor'), 'floor_tile')

    def test_clarify_does_not_save(self):
        with patch.object(serve, '_state', return_value=(None, self.state)), patch.object(c1_view, 'save') as save:
            result = serve.api_apply({'scene': 'T2_a', 'ax_output': {'intent': 'clarify',
                'target': None, 'field': 'target', 'question': '어떤 가구인가요?', 'options': []}})
            self.assertFalse(result['changed'])
            save.assert_not_called()

    def test_infeasible_requirements_does_not_save_scenes(self):
        state = json.loads(pathlib.Path('D:/cafe-preset/assets/c1view/state/T1_a.json').read_text(encoding='utf-8'))
        # T1 now has a valid vertical-counter proposal. Use a genuinely impossible width.
        import test_spaces as TS
        import synth_to_space
        state['space'] = synth_to_space.convert(TS.spec('impossible', 0,
            [[0,0],[2.5,0],[2.5,10],[0,10]], [TS.door('wall_0',1.25,1.0)],
            [TS.counter(1.25,8.6,180,2.2)]))
        with patch.object(serve, '_state', return_value=(None, state)), patch.object(c1_view, 'save') as save:
            with self.assertRaises(layout.LayoutInfeasible):
                serve.api_apply({'scene': 'T1_a', 'ax_output': {'intent': 'requirements',
                    'style': 'recommend', 'purpose': {}}})
            save.assert_not_called()

    def test_unknown_asset_is_blocked_before_save(self):
        with patch.object(serve, '_state', return_value=(None, self.state)), patch.object(c1_view, 'save') as save:
            out = serve.api_apply({'scene': 'T2_rules1211_a', 'style': 'white_minimal', 'ax_output': {'intent': 'modify', 'ops': [
                {'op': 'replace', 'target': 'table_2_3', 'with': 'not_downloaded_model'}]}})
            save.assert_not_called()
            self.assertEqual(c1_store.counts('T2_rules1211_a', 'white_minimal')['undo'], 0)  # 12.11: 오류 대신 그 명령만 빼고 이유 안내
            self.assertFalse(out['changed'])
            self.assertEqual(out['dropped'][0]['reason'], 'unsupported')

    def test_table_cannot_become_sofa_by_wrong_model_id(self):
        with patch.object(serve, '_state', return_value=(None, self.state)), patch.object(c1_view, 'save') as save:
            out = serve.api_apply({'scene': 'T2_rules1211_a', 'style': 'white_minimal', 'ax_output': {'intent': 'modify', 'ops': [
                {'op': 'replace', 'target': 'table_2_3', 'with': 'sofa_leather_m'}]}})
            save.assert_not_called()
            self.assertEqual(c1_store.counts('T2_rules1211_a', 'white_minimal')['undo'], 0)  # 12.11: 오류 대신 그 명령만 빼고 이유 안내
            self.assertFalse(out['changed'])
            self.assertEqual(out['dropped'][0]['reason'], 'unsupported')

    def test_actual_client_response_is_applied_and_history_retained(self):
        answer = {'final': {'intent': 'modify', 'ops': [{'op': 'set_light', 'level': 'brighter'}]},
                  'raw': '', 'changed': False, 'history': [], 'ms': 123}
        with patch.object(AXClient, 'ask', return_value=answer) as ask:
            result = serve.api_chat({'scene': 'T2_rules1211_a', 'style': 'white_minimal', 'selected': 'table_2_3', 'text': '밝게 해 줘'})
        self.assertTrue(result['changed'])
        self.assertEqual(result['ax_ms'], 123)
        self.assertEqual(result['undo'], 1)
        hist = c1_store.get('T2_rules1211_a', 'white_minimal')['ax_history']
        self.assertEqual(hist[0], {'role': 'user', 'content': '밝게 해 줘'})  # 사용자 원문 그대로
        self.assertIn('선택한 물체: table_2_3', ask.call_args.args[0])

    def test_named_style_switches_state_without_overwriting(self):
        answer = {'final': {'intent': 'modify', 'ops': [{'op': 'set_style', 'value': 'modern'}]},
                  'raw': '', 'changed': False, 'history': [], 'ms': 5}
        white0 = copy.deepcopy(c1_store.get('T2_rules1211_a', 'white_minimal')['cand'])
        with patch.object(AXClient, 'ask', return_value=answer):
            out = serve.api_chat({'scene': 'T2_rules1211_a', 'style': 'white_minimal', 'text': '모던 스타일로 바꿔 줘'})
        self.assertEqual(out['switch_style'], 'modern')
        self.assertFalse(out['changed'])
        self.assertEqual(c1_store.get('T2_rules1211_a', 'white_minimal')['cand'], white0)

    def test_disconnected_model_cannot_fake_success(self):
        with patch.object(c1_store, 'commit') as commit, patch.object(AXClient, 'ask', side_effect=OSError('offline')):
            with self.assertRaises(ConnectionError):
                serve.api_chat({'scene': 'T2_rules1211_a', 'style': 'white_minimal', 'text': '밝게 해 줘'})
            commit.assert_not_called()


if __name__ == '__main__':
    unittest.main()
