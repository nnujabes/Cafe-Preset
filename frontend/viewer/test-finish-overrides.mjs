import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { applyFinishOverrides, mergeFinish, applyLightingSteps } from './finish-overrides.mjs';

const presets = JSON.parse(readFileSync(new URL('../../backend/assets/style_presets.json', import.meta.url), 'utf8'));
const input = readFileSync(0, 'utf8').trim();
if (input) {
  const scene = JSON.parse(input);
  for (const preset of Object.values(presets.styles)) {
    const finish = applyFinishOverrides(preset.finish, scene.finish_overrides, presets.colors);
    assert.equal(finish.floor.material, 'floor_wood');
    assert.equal(finish.ceiling.material, 'ceiling_wood');
    assert.equal(finish.wall.material, 'wall_brick');
    assert.equal(finish.wall.color, presets.colors.sage_green);
    assert.equal(finish.floor.texture, undefined);
    for (const change of Object.values(scene.finish_overrides.walls)) {
      const wall = mergeFinish(finish.wall, change, presets.colors);
      assert.equal(wall.material, 'wall_brick');
    }
  }
}
const base = { material: 'floor_tile', texture: 'style-only-tile', brighten: 2, look: 'smooth', color: '#ffffff' };
const changed = mergeFinish(base, { material: 'floor_wood' });
assert.equal(changed.material, 'floor_wood');
assert.equal(changed.texture, undefined);
assert.equal(changed.brighten, undefined);
assert.equal(changed.look, undefined);
assert.equal(base.texture, 'style-only-tile');
const lighting = applyLightingSteps({ ambient: 1, sun: 1, pendant: 1, kelvin: 4000 }, { brightness: 1, warmth: 1 });
assert.equal(lighting.ambient, 1.3);
assert.equal(lighting.kelvin, 3500);
console.log('사용자 마감 우선·스타일 질감 제거·조명 변경 검사 통과');
