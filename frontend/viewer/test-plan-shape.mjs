// node test-plan-shape.mjs : 모양 이름, 천장 배관이 매장 밖으로 안 나가는지
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { shapeName, ductRuns, showCeilingDucts } from './plan-shape.mjs';

assert.equal(showCeilingDucts({objects:[]},true),false);
assert.equal(showCeilingDucts({objects:[{type:'counter'}]},true),false);
assert.equal(showCeilingDucts({objects:[{type:'table_2'}]},true),true);
assert.equal(showCeilingDucts({kitchen:{},objects:[]},true),true);
assert.equal(showCeilingDucts({objects:[{type:'table_2'}]},false),false);
assert.equal(showCeilingDucts({vacant:true,kitchen:{},objects:[]},true),false);

const specs = {};
for (const f of ['holdout_10', 'unseen_12']) {
  for (const r of JSON.parse(fs.readFileSync(new URL(`../../backend/layout/fixtures/kitchen_${f}.json`, import.meta.url), 'utf8'))) specs[r.id] = r.spec.room.polygon;
}
const want = { h04: '직사각형', h05: 'ㄷ자', h06: '계단형', h09: '사다리꼴', n07: 'ㄱ자', n08: 'ㄱ자', n11: '사다리꼴' };
for (const [id, name] of Object.entries(want)) {
  assert.equal(shapeName(specs[id]), name, id);
  assert.equal(shapeName([...specs[id]].reverse()), name, id + ' 반대 방향');
}
assert.equal(shapeName([[0, 0], [8, 0], [10, 6], [2, 6]]), '평행사변형');
assert.equal(shapeName([[0, 0], [5, 0], [10, 0], [10, 6], [0, 6]]), '직사각형');
assert.equal(shapeName([[0, 0], [9, 0], [9, 3], [6, 3], [6, 8], [3, 8], [3, 3], [0, 3]]), 'T자');

const inside = (poly, x, y) => {
  let c = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [a, b] = poly[i], [p, q] = poly[j];
    if ((b > y) !== (q > y) && x < ((p - a) * (y - b)) / (q - b) + a) c = !c;
  }
  return c;
};
for (const [id, poly] of Object.entries(specs)) {
  const xs = poly.map((p) => p[0]), x0 = Math.min(...xs), W = Math.max(...xs) - x0;
  let n = 0;
  for (const k of [0.3, 0.7]) {
    const x = x0 + W * k;
    for (const [a, b] of ductRuns(poly, x)) {
      n++;
      for (let y = a; y <= b; y += 0.05) for (const dx of [-0.25, 0, 0.25]) assert.ok(inside(poly, x + dx, y), `${id} x=${x + dx} y=${y}`);
    }
  }
  assert.ok(n > 0, id + ' 배관 없음');
}
assert.deepEqual(ductRuns(specs.h04, 4.2).map((r) => r.map((v) => +v.toFixed(3))), [[0.2, 4.8]]);  // 직사각형은 예전과 같음
console.log(`통과: 모양 이름, 배관 ${Object.keys(specs).length}개 평면`);
