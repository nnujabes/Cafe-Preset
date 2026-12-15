// 스타일별 붙박이 (12.08 혁준: 참고 사진 47장에서 스타일을 만드는 건 카운터·조명·마감).
// - 카운터: 화이트 미니멀 = 둥근 흰 미장 + 밝은 돌 상판 + 발밑 간접등,
//           빈티지 인더스트리얼 = 원목 판 + 검정 철 프레임 + 두꺼운 원목 상판 + 발 받침 파이프,
//           모던 = 둥근 스테인리스 + 짙은 대리석 상판 + 상판 아래 간접등
// - 천장 조명: 화이트 미니멀 = 줄 LED + 벽 위 간접등, 모던 = 검정 트랙 + 스폿 + 벽 위 간접등, 빈티지 = 없음(에디슨 펜던트·덕트)
// - 음료 냉장고: 빨간 콜라 냉장고 대신 스타일 색 유리문 냉장고
// 좌표는 spec (z 위). 카운터 rot 0 = 정면(손님 쪽) +y.
import * as THREE from 'three';
import { sinkCutouts, customerSide } from './integrated-kitchen.mjs';

const P = (x, y, z = 0) => new THREE.Vector3(x, z, -y);

function stadium(L, D) {  // 길이 L(x), 깊이 D(y), 양 끝 반원
  const r = Math.min(D / 2, L / 2), s = new THREE.Shape();
  s.moveTo(-L / 2 + r, -D / 2);
  s.lineTo(L / 2 - r, -D / 2);
  s.absarc(L / 2 - r, 0, r, -Math.PI / 2, Math.PI / 2, false);
  s.lineTo(-L / 2 + r, D / 2);
  s.absarc(-L / 2 + r, 0, r, Math.PI / 2, Math.PI * 1.5, false);
  return s;
}
// 높이 z0–z1 기둥 (로컬: x 길이, y 깊이 → three x, -z)
function prism(shape, z0, z1, mat) {
  const g = new THREE.ExtrudeGeometry(shape, { depth: z1 - z0, bevelEnabled: false, curveSegments: 24 });
  g.rotateX(-Math.PI / 2);
  g.translate(0, z0, 0);
  const m = new THREE.Mesh(g, mat);
  m.castShadow = m.receiveShadow = true;
  return m;
}
function slab(w, d, z0, z1, mat, lx = 0, ly = 0) {  // 로컬 상자
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, z1 - z0, d), mat);
  m.position.set(lx, (z0 + z1) / 2, -ly);
  m.castShadow = m.receiveShadow = true;
  return m;
}

const LED = (warm, k = 3) => new THREE.MeshStandardMaterial({ color: 0x000000, emissive: warm, emissiveIntensity: k });

// mats: furn(name, tint) → 재질, wall: 벽 마감 재질, warm: 조명 색
export async function buildCounter(o, styleKey, { furn, wall, warm, integrated = [], screens = null }) {
  const g = new THREE.Group();
  const L = o.size[0], D = o.size[1], H = o.size[2];
  if (screens?.panels.length) {  // 12.14 혁준: 주방 가벽을 카운터와 같은 앞판·상판으로 이음
    const run = await buildScreenRun(screens, styleKey, L, H, { furn, wall, warm, integrated: integrated.length > 0 });
    if (run) g.add(run);
  }
  if(integrated.length) {
    const body=styleKey==='white_minimal' ? wall : await furn(styleKey==='modern'?'steel':'wood');
    const surface=await furn(styleKey==='vintage_industrial'?'walnut':'marble');
    g.add(slab(L,.024,0,H-.04,body,0,customerSide(o,integrated)*(D/2-.012)));
    const shape=new THREE.Shape();
    shape.moveTo(-L/2,-D/2);shape.lineTo(L/2,-D/2);shape.lineTo(L/2,D/2);
    shape.lineTo(-L/2,D/2);shape.closePath();
    for(const cut of sinkCutouts(o,integrated)) {
      const [x,y]=cut.center,w=cut.width/2,d=cut.depth/2;
      const hole=new THREE.Path();hole.moveTo(x-w,y-d);hole.lineTo(x-w,y+d);
      hole.lineTo(x+w,y+d);hole.lineTo(x+w,y-d);hole.closePath();shape.holes.push(hole);
    }
    g.add(prism(shape,H-.04,H,surface));
    g.position.copy(P(o.center[0],o.center[1],0));g.rotation.y=THREE.MathUtils.degToRad(o.rot_z);
    g.userData.integratedCounter=true;
    g.traverse(m=>{if(m.isMesh)m.userData.counter=true;});
    return g;
  }
  // 가벽과 이어진 카운터는 끝을 둥글리지 않고 몸통을 가벽까지 채움
  const inset = screens?.joined ? (e) => rect(L, D - 2 * e) : (e) => stadium(L - 2 * e, D - 2 * e);
  const face = screens?.side ?? 1;
  if (styleKey === 'white_minimal') {
    const top = await furn('marble', 0xf3efe8);
    g.add(prism(inset(0.05), 0, 0.1, new THREE.MeshStandardMaterial({ color: 0xd9d4cc, roughness: 0.9 })));
    g.add(prism(inset(0.03), 0.095, 0.105, LED(warm, 2.5)));  // 발밑 간접등
    g.add(prism(inset(0.01), 0.1, H - 0.035, wall));
    g.add(prism(inset(0), H - 0.035, H, top));
  } else if (styleKey === 'modern') {
    const steel = await furn('steel');
    const top = await furn('marble', 0x34302c);
    g.add(prism(inset(0.05), 0, 0.08, new THREE.MeshStandardMaterial({ color: 0x141414, roughness: 0.6 })));
    g.add(prism(inset(0.01), 0.08, H - 0.05, steel));
    g.add(prism(inset(-0.01), H - 0.06, H - 0.05, LED(warm, 3)));  // 상판 아래 간접등
    g.add(prism(inset(-0.02), H - 0.04, H, top));
  } else if (styleKey === 'vintage_industrial') {
    const wood = await furn('wood', 0x8a5a36);
    const slabWood = await furn('walnut');
    const iron = new THREE.MeshStandardMaterial({ color: 0x1b1a18, roughness: 0.45, metalness: 0.8 });
    const bd = D - 0.06;
    const W = screens?.joined ? L : L - 0.04, TW = screens?.joined ? L : L + 0.08;  // 이어진 끝은 틈 없이
    g.add(slab(W, bd, 0, 0.12, iron, 0, -0.03));                 // 걸레받이 철판
    g.add(slab(W, bd, 0.12, H - 0.06, wood, 0, -0.03));          // 원목 판
    const n = Math.max(2, Math.round(L / 0.9));
    for (let i = 0; i <= n; i++) g.add(slab(0.05, 0.02, 0.12, H - 0.06, iron, -L / 2 + 0.045 + (i * (L - 0.09)) / n, bd / 2 - 0.02));  // 세로 철 프레임
    g.add(slab(W, 0.02, H - 0.1, H - 0.06, iron, 0, bd / 2 - 0.02));  // 위 띠
    g.add(slab(TW, D + 0.06, H - 0.06, H, slabWood, 0, 0.02));     // 두꺼운 원목 상판 (앞으로 나옴)
    // 발 받침은 이어진 앞줄 전체 길이로 (손님 쪽이 -y 이면 로컬 x 가 뒤집힘)
    let e0 = -L / 2, e1 = L / 2;
    const row = (screens?.joined ? screens.panels : []).filter((p) => p.kind !== 'side').map((p) => [p.a[0], p.b[0]].sort((a, b) => a - b));
    for (let i = 0; i < row.length; i++) for (const [a, b] of row) {  // 카운터 → 쇼케이스 → 가벽 순서로 이어진 만큼
      if (Math.abs(a - e1) < 0.03) e1 = b;
      if (Math.abs(b - e0) < 0.03) e0 = a;
    }
    const [r0, r1] = [e0 * face, e1 * face].sort((a, b) => a - b);
    const rail = new THREE.Mesh(new THREE.CylinderGeometry(0.022, 0.022, r1 - r0 - 0.2, 16), await furn('brass'));
    rail.rotation.z = Math.PI / 2;
    rail.position.set((r0 + r1) / 2, 0.2, -(D / 2 + 0.12));
    g.add(rail);                                                          // 발 받침 파이프
    for (const x of [r0 + 0.2, r1 - 0.2]) g.add(slab(0.03, 0.16, 0.17, 0.23, iron, x, D / 2 + 0.05));
  } else return null;
  if (face < 0) g.children.filter((m) => !m.userData.screenRun).forEach((m) => { m.position.z *= -1; m.position.x *= -1; m.rotation.y += Math.PI; });  // 손님 쪽이 -y
  g.position.copy(P(o.center[0], o.center[1], 0));
  g.rotation.y = THREE.MathUtils.degToRad(o.rot_z);
  g.traverse((m) => { if (m.isMesh) m.userData.counter = true; });
  return g;
}

const rect = (L, D) => {
  const s = new THREE.Shape();
  s.moveTo(-L / 2, -D / 2); s.lineTo(L / 2, -D / 2); s.lineTo(L / 2, D / 2); s.lineTo(-L / 2, D / 2); s.closePath();
  return s;
};

// 주방 가벽: 카운터와 같은 걸레받이·앞판·상판 높이와 재질. 앞면은 카운터 앞면과 같은 면 (카운터 로컬 좌표)
async function buildScreenRun({ panels }, styleKey, L, H, { furn, wall, warm, integrated }) {
  const black = new THREE.MeshStandardMaterial({ color: 0x141414, roughness: 0.6 });
  // [앞면에서 들어간 깊이 e, 아래, 위, 재질]. e < 0 = 튀어나옴
  let layers;
  if (integrated) {  // 하부 장비를 넣은 카운터와 같은 앞판·상판
    const body = styleKey === 'white_minimal' ? wall : await furn(styleKey === 'modern' ? 'steel' : 'wood');
    layers = [[0, 0, H - 0.04, body], [0, H - 0.04, H, await furn(styleKey === 'vintage_industrial' ? 'walnut' : 'marble')]];
  } else if (styleKey === 'white_minimal') {
    layers = [[0.05, 0, 0.1, new THREE.MeshStandardMaterial({ color: 0xd9d4cc, roughness: 0.9 })], [0.03, 0.095, 0.105, LED(warm, 2.5)],
      [0.01, 0.1, H - 0.035, wall], [0, H - 0.035, H, await furn('marble', 0xf3efe8)]];
  } else if (styleKey === 'modern') {
    layers = [[0.05, 0, 0.08, black], [0.01, 0.08, H - 0.05, await furn('steel')], [-0.01, H - 0.06, H - 0.05, LED(warm, 3)],
      [-0.02, H - 0.04, H, await furn('marble', 0x34302c)]];
  } else if (styleKey === 'vintage_industrial') {
    const iron = new THREE.MeshStandardMaterial({ color: 0x1b1a18, roughness: 0.45, metalness: 0.8 });
    layers = [[0.06, 0, 0.12, iron], [0.06, 0.12, H - 0.06, await furn('wood', 0x8a5a36)], [0.04, H - 0.1, H - 0.06, iron],
      [-0.05, H - 0.06, H, await furn('walnut')]];
    layers.frame = iron;
  } else return null;
  const g = new THREE.Group();
  for (const { a, b, out, thickness: T, kind, top = H } of panels) {
    const len = Math.hypot(b[0] - a[0], b[1] - a[1]), alongX = Math.abs(out[1]) > 0.5;
    const mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    const put = (e, depth, w, z0, z1, mat, t = 0) => {  // 바깥면에서 e 들어간 곳부터 depth 두께
      const n = -(e + depth / 2), ux = (b[0] - a[0]) / len, uy = (b[1] - a[1]) / len;
      const m = new THREE.Mesh(new THREE.BoxGeometry(w, z1 - z0, depth), mat);
      m.position.set(mid[0] + out[0] * n + ux * t, (z0 + z1) / 2, -(mid[1] + out[1] * n + uy * t));
      m.rotation.y = alongX ? 0 : Math.atan2(b[1] - a[1], b[0] - a[0]);
      m.castShadow = m.receiveShadow = true;
      g.add(m);
    };
    // 앞판이 들어간 만큼 가벽 뒤쪽을 채워 직원 쪽에서도 얇은 판으로 보이지 않게
    for (const [e, z0, z1, mat] of layers) {  // 쇼케이스는 유리 아래(top)까지만, 카운터 상판·띠는 빼고
      if (z0 >= top) continue;
      put(e, Math.max(T - e, 0.03), len, z0, Math.min(z1, top), mat);
    }
    if (layers.frame && len > 0.3) {
      const n = Math.max(1, Math.round(len / 0.9));
      for (let i = 0; i <= n; i++) {
        const t = -len / 2 + 0.03 + (i * (len - 0.06)) / n;
        if (kind === 'front' && Math.abs(mid[0] + ((b[0] - a[0]) / len) * t) < L / 2 + 0.08) continue;  // 카운터 끝 기둥과 겹침
        put(0.04, 0.02, 0.05, 0.12, Math.min(H - 0.06, top), layers.frame, t);
      }
    }
  }
  g.userData.screenRun = true;
  g.name = 'counter-screens';
  return g;
}

// 음료 냉장고 (유리문 2짝, 안쪽 불빛·선반). place 와 같은 인자: x, y, z0, rot
export async function buildFridge(styleKey, x, y, z0, rotDeg, { furn, warm }) {
  const g = new THREE.Group();
  const W = 0.72, D = 0.7, H = 1.95;
  const frame = styleKey === 'white_minimal' ? new THREE.MeshStandardMaterial({ color: 0xf1efea, roughness: 0.35 })
    : styleKey === 'modern' ? await furn('steel') : new THREE.MeshStandardMaterial({ color: 0x1c1b19, roughness: 0.4, metalness: 0.6 });
  g.add(slab(W, D, 0, 0.12, frame, 0, 0));
  g.add(slab(W, D, H - 0.18, H, frame, 0, 0));
  for (const sx of [-1, 1]) g.add(slab(0.04, D, 0.12, H - 0.18, frame, sx * (W / 2 - 0.02), 0));
  g.add(slab(W - 0.08, 0.04, 0.12, H - 0.18, frame, 0, -D / 2 + 0.02));
  const inner = new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: new THREE.Color(0xeaf4ff).lerp(warm, 0.3), emissiveIntensity: 0.6, roughness: 0.6 });
  g.add(slab(W - 0.08, 0.01, 0.12, H - 0.18, inner, 0, -D / 2 + 0.05));
  const shelf = new THREE.MeshStandardMaterial({ color: 0xdedede, roughness: 0.3, metalness: 0.4 });
  const bottle = [0x6e8b5a, 0xc98a3a, 0xe6e1d6, 0x9a3b2e].map((c) => new THREE.MeshStandardMaterial({ color: c, roughness: 0.3 }));
  for (let k = 0; k < 4; k++) {
    const z = 0.2 + k * 0.4;
    g.add(slab(W - 0.08, D - 0.12, z, z + 0.015, shelf, 0, 0));
    for (let i = 0; i < 6; i++) {
      const b = new THREE.Mesh(new THREE.CylinderGeometry(0.032, 0.032, 0.24, 10), bottle[(i + k) % 4]);
      b.position.set(-W / 2 + 0.1 + i * 0.1, z + 0.135, -0.1);
      g.add(b);
    }
  }
  const glass = new THREE.MeshPhysicalMaterial({ color: 0xeef6f6, roughness: 0.05, transparent: true, opacity: 0.18 });
  g.add(slab(W - 0.08, 0.01, 0.12, H - 0.18, glass, 0, D / 2 - 0.01));
  g.add(slab(0.02, 0.012, 0.12, H - 0.18, frame, 0, D / 2 - 0.005));  // 문 사이
  g.position.copy(P(x, y, z0));
  g.rotation.y = THREE.MathUtils.degToRad(rotDeg);
  return g;
}

// 천장 조명 (스타일). 방 윤곽의 긴 방향을 따라 줄
export function buildCeilingLights(spec, styleKey, warm, inside) {
  const g = new THREE.Group();
  if (styleKey !== 'white_minimal' && styleKey !== 'modern') return g;
  const H = spec.room.h, poly = spec.room.polygon;
  const xs = poly.map((p) => p[0]), ys = poly.map((p) => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const alongY = y1 - y0 >= x1 - x0;
  const led = LED(warm, styleKey === 'white_minimal' ? 4 : 3);
  // 벽 위 간접등 (천장과 벽 사이 띠)
  for (let i = 0; i < poly.length; i++) {
    const [ax, ay] = poly[i], [bx, by] = poly[(i + 1) % poly.length];
    const L = Math.hypot(bx - ax, by - ay);
    const cx = (ax + bx) / 2, cy = (ay + by) / 2;
    const inx = -(by - ay) / L, iny = (bx - ax) / L;  // 시계 반대 윤곽 → 왼쪽이 안
    const sgn = inside(poly, cx + inx * 0.2, cy + iny * 0.2) ? 1 : -1;
    const m = new THREE.Mesh(new THREE.BoxGeometry(L - 0.1, 0.025, 0.015), led);
    m.position.copy(P(cx + sgn * inx * 0.04, cy + sgn * iny * 0.04, H - 0.06));
    m.rotation.y = Math.atan2(by - ay, bx - ax);
    g.add(m);
  }
  const step = styleKey === 'white_minimal' ? 2.4 : 2.8;
  const lines = [];
  const [a0, a1, b0, b1] = alongY ? [x0, x1, y0, y1] : [y0, y1, x0, x1];
  for (let c = a0 + step / 2 + ((a1 - a0) % step) / 2; c < a1 - 0.5; c += step) {
    // 이 줄에서 방 안인 구간
    let s = null;
    for (let t = b0 + 0.6; t <= b1 - 0.6 + 1e-6; t += 0.1) {
      const [px, py] = alongY ? [c, t] : [t, c];
      const ok = inside(poly, px, py);
      if (ok && s === null) s = t;
      if ((!ok || t + 0.1 > b1 - 0.6) && s !== null) { lines.push([c, s, ok ? t : t - 0.1]); s = null; }
    }
  }
  const black = new THREE.MeshStandardMaterial({ color: 0x151515, roughness: 0.5, metalness: 0.4 });
  for (const [c, s, e] of lines) {
    const len = e - s, mid = (s + e) / 2;
    const at = (t, z) => (alongY ? P(c, t, z) : P(t, c, z));
    if (styleKey === 'white_minimal') {
      const m = new THREE.Mesh(new THREE.BoxGeometry(alongY ? 0.04 : len, 0.012, alongY ? len : 0.04), led);
      m.position.copy(at(mid, H - 0.006));
      g.add(m);
    } else {
      const rail = new THREE.Mesh(new THREE.BoxGeometry(alongY ? 0.035 : len, 0.035, alongY ? len : 0.035), black);
      rail.position.copy(at(mid, H - 0.02));
      g.add(rail);
      for (let t = s + 0.6; t < e - 0.3; t += 1.2) {
        const can = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.14, 14), black);
        can.position.copy(at(t, H - 0.13));
        can.rotation.x = 0.35;
        g.add(can);
        const lens = new THREE.Mesh(new THREE.CircleGeometry(0.03, 14), LED(warm, 5));
        lens.rotation.x = Math.PI / 2;
        lens.position.copy(at(t, H - 0.205));
        g.add(lens);
      }
    }
  }
  return g;
}

// 구역 나누기 칸막이 (C1 가구 종류 partition, dividers.py). 길이에 맞춰 만듦 (12.08 다시: 식물 덩어리·빈 철틀 뺌)
// 화이트 미니멀 = 양끝 둥근 흰 미장 반벽 + 오크 캡, 빈티지 = 월넛 아래판 + 검은 철 격자 유리(공장 창),
// 모던 = 검은 받침·위 틀 사이 월넛 세로 루버 (바닥–2.2 m)
export async function buildDivider(o, styleKey, { furn, wall }) {
  const g = new THREE.Group();
  const L = o.size[0], H = o.size[2];
  if (styleKey === 'white_minimal') {
    const T = 0.16, oak = await furn('oak');
    g.add(prism(stadium(L, T), 0, H - 0.035, wall));
    g.add(prism(stadium(L + 0.02, T + 0.03), H - 0.035, H, oak));
    g.add(prism(stadium(L - 0.04, T - 0.02), 0, 0.06, new THREE.MeshStandardMaterial({ color: 0xcfc9bf, roughness: 0.9 })));
  } else if (styleKey === 'vintage_industrial') {
    const T = 0.06, base = 0.9;
    const iron = new THREE.MeshStandardMaterial({ color: 0x1c1b19, roughness: 0.5, metalness: 0.75 });
    const walnut = await furn('wood', 0x6b4128);
    const glass = new THREE.MeshPhysicalMaterial({ color: 0xdfe6e2, roughness: 0.08, metalness: 0, transparent: true, opacity: 0.18, depthWrite: false });
    g.add(slab(L, T, 0, 0.08, iron));                                     // 걸레받이
    const nb = Math.max(1, Math.round(L / 0.6));
    for (let i = 0; i < nb; i++) {                                         // 월넛 판 (칸마다 살짝 들어감)
      const w = L / nb, x = -L / 2 + w * (i + 0.5);
      g.add(slab(w - 0.05, T, 0.08, base, walnut, x, 0));
      for (const sy of [-1, 1]) g.add(slab(w - 0.17, 0.012, 0.2, base - 0.12, walnut, x, sy * (T / 2 + 0.004)));
    }
    g.add(slab(L + 0.04, T + 0.06, base, base + 0.04, walnut));            // 선반처럼 넓은 상판
    const nx = Math.max(2, Math.round(L / 0.45)), rows = 3, gz0 = base + 0.04, gz1 = H;
    g.add(slab(L, T, gz0 + 0.004, gz1 - 0.004, glass));
    for (let i = 0; i <= nx; i++) g.add(slab(0.035, T, gz0, gz1, iron, -L / 2 + (i * L) / nx, 0));   // 세로 살
    for (let r = 0; r <= rows; r++) {                                                              // 가로 살
      const z = gz0 + (r * (gz1 - gz0)) / rows;
      g.add(slab(L + 0.035, T, z - 0.0175, z + 0.0175, iron));
    }
    for (const sx of [-1, 1]) g.add(slab(0.05, T + 0.01, 0, H, iron, sx * (L / 2), 0));          // 양끝 기둥
  } else if (styleKey === 'modern') {
    const walnut = await furn('walnut');
    const black = new THREE.MeshStandardMaterial({ color: 0x151515, roughness: 0.5, metalness: 0.4 });
    g.add(slab(L, 0.09, 0, 0.08, black));
    g.add(slab(L, 0.09, H - 0.04, H, black));
    const p = 0.09, n = Math.max(2, Math.floor(L / p));
    for (let i = 0; i < n; i++) {
      const x = -L / 2 + 0.03 + (i * (L - 0.06)) / (n - 1);
      g.add(slab(0.035, 0.07, 0.08, H - 0.04, walnut, x, 0));
    }
  } else return null;
  g.position.copy(P(o.center[0], o.center[1], 0));
  g.rotation.y = THREE.MathUtils.degToRad(o.rot_z);
  return g;
}

// 벽 붙박이 벤치 (C1 긴 sofa → c1_view type bench). rot 0 = 정면 +y, 등받이는 -y(벽) 쪽
// 화이트 미니멀 = 흰 미장 받침 + 아이보리 쿠션, 빈티지 = 원목 벤치 + 철 다리, 모던 = 코냑 가죽 세로 줄 부스
export async function buildBench(o, styleKey, { furn, wall }) {
  const g = new THREE.Group();
  const L = o.size[0], D = o.size[1], SH = 0.45;
  if (styleKey === 'white_minimal') {
    const cush = new THREE.MeshStandardMaterial({ color: 0xece6da, roughness: 0.95 });
    g.add(slab(L, D, 0, SH - 0.08, wall));
    g.add(slab(L - 0.02, D - 0.04, SH - 0.08, SH, cush, 0, 0.01));
    g.add(slab(L - 0.02, 0.12, SH, SH + 0.42, cush, 0, -D / 2 + 0.08));
  } else if (styleKey === 'vintage_industrial') {
    const wood = await furn('walnut');
    const iron = new THREE.MeshStandardMaterial({ color: 0x1b1a18, roughness: 0.45, metalness: 0.8 });
    g.add(slab(L, D - 0.05, SH - 0.05, SH, wood, 0, 0.02));
    const n = Math.max(2, Math.round(L / 1.2) + 1);
    for (let i = 0; i < n; i++) {
      const x = -L / 2 + 0.06 + (i * (L - 0.12)) / (n - 1);
      for (const sy of [-1, 1]) g.add(slab(0.04, 0.04, 0, SH - 0.05, iron, x, sy * (D / 2 - 0.08)));
    }
    g.add(slab(L, 0.04, 0.12, 0.15, iron, 0, 0));
    g.add(slab(L, 0.06, SH + 0.15, SH + 0.45, wood, 0, -D / 2 + 0.04));      // 벽 등판
  } else {
    const leather = await furn('leather', 0x8a4a22);
    const black = new THREE.MeshStandardMaterial({ color: 0x151515, roughness: 0.5, metalness: 0.4 });
    g.add(slab(L, D - 0.04, 0, 0.1, black, 0, 0.02));
    g.add(slab(L, D - 0.04, 0.1, SH, leather, 0, 0.02));
    const n = Math.max(2, Math.round(L / 0.3));
    for (let i = 0; i < n; i++) {                                            // 세로 줄 등받이
      const w = L / n;
      const b = slab(w - 0.015, 0.14, SH, SH + 0.55, leather, -L / 2 + w * (i + 0.5), -D / 2 + 0.07);
      g.add(b);
    }
  }
  g.position.copy(P(o.center[0], o.center[1], 0));
  g.rotation.y = THREE.MathUtils.degToRad(o.rot_z);
  return g;
}

// 법랑 돔 갓 펜던트 (빈티지 인더스트리얼 테이블 위). 원점 = 갓 위 끝, 아래로 매달림. 겉 짙은 초록 법랑, 안 흰색, 에디슨 전구
export function buildEnamelPendant(warm, color = 0x2f4a3a) {
  const g = new THREE.Group();
  const pts = [];
  for (let i = 0; i <= 16; i++) {  // 돔: 반지름 0.04 → 0.19, 높이 0.17
    const t = i / 16;
    pts.push(new THREE.Vector2(0.04 + 0.15 * Math.sin((t * Math.PI) / 2) ** 1.2, -0.17 * t ** 0.8));
  }
  pts.push(new THREE.Vector2(0.192, -0.175));
  const geo = new THREE.LatheGeometry(pts, 40);
  const outer = new THREE.MeshStandardMaterial({ color, roughness: 0.25, metalness: 0.1, side: THREE.FrontSide });
  const inner = new THREE.MeshStandardMaterial({ color: 0xf3f0e8, roughness: 0.4, side: THREE.BackSide, emissive: warm, emissiveIntensity: 0.15 });
  g.add(new THREE.Mesh(geo, outer), new THREE.Mesh(geo, inner));
  const cap = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.04, 0.05, 20), new THREE.MeshStandardMaterial({ color: 0x1b1a18, metalness: 0.7, roughness: 0.4 }));
  cap.position.y = 0.02;
  g.add(cap);
  const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.045, 20, 14), new THREE.MeshStandardMaterial({ color: 0xffe2b0, emissive: warm, emissiveIntensity: 3 }));
  bulb.scale.set(1, 1.3, 1);
  bulb.position.y = -0.12;
  g.add(bulb);
  g.traverse((m) => { if (m.isMesh) m.castShadow = false; });
  return g;
}
