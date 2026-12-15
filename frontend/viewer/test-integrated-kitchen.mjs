import assert from 'node:assert/strict';
import {integratedUnits,sinkCutouts,isSinkUpperPart,customerSide} from './integrated-kitchen.mjs';

// 세로 카운터에서도 냉장고가 실제 카운터 안에 있는지 계산해야 한다.
const counter={center:[5,4],size:[4,.7,1],rot_z:90};
const sink={kind:'bar_sink',region:'under_counter',center:[5,3],size:[.8,.65,.85],rot_z:90};
const outside={...sink,center:[7,3]};
const waste={...sink,kind:'waste_bin'};
assert.deepEqual(integratedUnits(counter,[sink,outside,waste]),[sink]);
const [hole]=sinkCutouts(counter,[sink]);
assert.ok(Math.abs(hole.center[0]+1)<1e-10);
assert.ok(Math.abs(hole.center[1])<1e-10);
assert.equal(hole.width,.74);
assert.ok(Math.abs(hole.depth-.57)<1e-10);
assert.ok(isSinkUpperPart('basin_bottom'));
assert.ok(isSinkUpperPart('faucet_spout'));
assert.equal(isSinkUpperPart('cabinet_body'),false);
assert.equal(isSinkUpperPart('leg_0'),false);
assert.equal(customerSide(counter,[sink]),-1);
assert.equal(customerSide(counter,[{...sink,rot_z:270}]),1);
console.log('통합 주방: 회전·포함 범위·싱크 구멍·다리 보존 통과');
