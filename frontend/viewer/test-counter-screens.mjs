import assert from 'node:assert/strict';
import {counterScreens,joinedShowcases} from './integrated-kitchen.mjs';

// S104와 같은 모양: 카운터 3 m, 양옆 앞 가벽, 막힌 옆, 출입구 옆 두 조각. 어느 방향으로 돌려도 같아야 한다.
const L=1.5,D=.35,T=.08,F=D+T/2;
const local=[[[-2.26,F],[-L,F]],[[L,F],[2.6,F]],[[-2.26,F],[-2.26,-2.3]],[[2.6,F],[2.6,-.47]],[[2.6,-2.3],[2.6,-1.57]]];
const zone=[[-2.26,F],[2.6,F],[2.6,-2.3],[-2.26,-2.3]];
for(const deg of [0,90,270,33])for(const sign of [1,-1]) {
  const r=deg*Math.PI/180,center=[4,5];
  const at=([x,y])=>[center[0]+(x*Math.cos(r)-y*Math.sin(r))*sign,center[1]+(x*Math.sin(r)+y*Math.cos(r))*sign];
  const counter={center:[...center,.5],size:[2*L,2*D,1],rot_z:deg};
  const walls=local.map(([a,b])=>({kind:'kitchen',h:1,thickness:T,p1:at(a),p2:at(b)}));
  const run=counterScreens(counter,walls,zone.map(at));
  assert.equal(run.side,sign);assert.equal(run.joined,true);assert.equal(run.panels.length,5);
  const front=run.panels.filter(p=>p.kind==='front');
  assert.equal(front.length,2);
  for(const p of front)for(const q of [p.a,p.b])assert.ok(Math.abs(q[1]-sign*D)<1e-9,'앞면이 카운터와 같은 면');
  const xs=front.flatMap(p=>[p.a[0],p.b[0]]);
  for(const x of [-L,L])assert.ok(xs.some(v=>Math.abs(v-x)<1e-9),'카운터 끝과 틈 없음');
  assert.ok(Math.abs(Math.max(...xs)-Math.min(...xs)-(4.86+T))<1e-9,'모서리까지 이어짐');
  // 직원 출입구 구간(-1.57 – -.47)은 비어 있어야 한다.
  const entry=run.panels.filter(p=>p.kind==='side' && Math.abs(p.a[0]-sign*(2.6+T/2))<1e-9);
  assert.equal(entry.length,2);
  for(const p of entry) {
    const ys=[p.a[1]*sign,p.b[1]*sign];
    assert.ok(Math.min(...ys)>=-.4701||Math.max(...ys)<=-1.5699,'출입구를 막지 않음');
  }
}
assert.deepEqual(counterScreens({center:[0,0,.5],size:[3,.7,1],rot_z:0},[],zone).panels,[]);
const full={kind:'kitchen',h:2.7,thickness:.12,p1:[0,-2],p2:[3,-2]};
assert.deepEqual(counterScreens({center:[0,0,.5],size:[3,.7,1],rot_z:0},[full],zone).panels,[],'천장까지 선 벽은 그대로');
// 쇼케이스: 카운터 끝에 틈 없이 붙고 앞뒤 폭이 같을 때만 한 덩어리로 (12.14)
for(const deg of [0,90,270])for(const sign of [1,-1]) {
  const r=deg*Math.PI/180,counter={center:[4,5,.5],size:[2*L,2*D,1],rot_z:deg};
  const show=(x,d)=>({type:'showcase',center:[4+sign*x*Math.cos(r),5+sign*x*Math.sin(r),.6],size:[.9,d,1.2],rot_z:deg});
  const ok=show(L+.45,2*D);
  assert.equal(joinedShowcases(counter,[ok]).length,1);
  assert.equal(joinedShowcases(counter,[show(L+.47,.6),show(L+.6,2*D),show(L+.45,.6)]).length,0,'옛 장면·떨어진 것은 따로');
  const run=counterScreens(counter,[],[[3,4],[5,4],[5,6]],[ok]);
  assert.equal(run.joined,true);
  const xs=[run.panels[0].a[0],run.panels[0].b[0]].map(x=>x*sign);
  assert.ok(Math.abs(Math.min(...xs)-L)<1e-9 && Math.abs(Math.max(...xs)-L-.9)<1e-9,'카운터 끝에서 시작');
}
console.log('카운터 일체형 가벽: 회전 8방향·앞면·모서리·출입구 통과');
