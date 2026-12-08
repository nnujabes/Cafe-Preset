// 스타일별 붙박이 (12.08 혁준: 참고 사진 47장에서 스타일을 만드는 건 카운터·조명·마감).
// - 카운터: 화이트 미니멀 = 둥근 흰 미장 + 밝은 돌 상판 + 발밑 간접등,
//           빈티지 인더스트리얼 = 원목 판 + 검정 철 프레임 + 두꺼운 원목 상판 + 발 받침 파이프,
//           모던 = 둥근 스테인리스 + 짙은 대리석 상판 + 상판 아래 간접등
// - 천장 조명: 화이트 미니멀 = 줄 LED + 벽 위 간접등, 모던 = 검정 트랙 + 스폿 + 벽 위 간접등, 빈티지 = 없음(에디슨 펜던트·덕트)
// - 음료 냉장고: 빨간 콜라 냉장고 대신 스타일 색 유리문 냉장고
// 좌표는 spec (z 위). 카운터 rot 0 = 정면(손님 쪽) +y.
import * as THREE from 'three';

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
export async function buildCounter(o, styleKey, { furn, wall, warm }) {
  const g = new THREE.Group();
  const L = o.size[0], D = o.size[1], H = o.size[2];
  if (styleKey === 'white_minimal') {
    const top = await furn('marble', 0xf3efe8);
    g.add(prism(stadium(L - 0.1, D - 0.1), 0, 0.1, new THREE.MeshStandardMaterial({ color: 0xd9d4cc, roughness: 0.9 })));
    g.add(prism(stadium(L - 0.06, D - 0.06), 0.095, 0.105, LED(warm, 2.5)));  // 발밑 간접등
    g.add(prism(stadium(L - 0.02, D - 0.02), 0.1, H - 0.035, wall));
    g.add(prism(stadium(L, D), H - 0.035, H, top));
  } else if (styleKey === 'modern') {
    const steel = await furn('steel');
    const top = await furn('marble', 0x34302c);
    g.add(prism(stadium(L - 0.1, D - 0.1), 0, 0.08, new THREE.MeshStandardMaterial({ color: 0x141414, roughness: 0.6 })));
    g.add(prism(stadium(L - 0.02, D - 0.02), 0.08, H - 0.05, steel));
    g.add(prism(stadium(L + 0.02, D + 0.02), H - 0.06, H - 0.05, LED(warm, 3)));  // 상판 아래 간접등
    g.add(prism(stadium(L + 0.04, D + 0.04), H - 0.04, H, top));
  } else if (styleKey === 'vintage_industrial') {
    const wood = await furn('wood', 0x8a5a36);
    const slabWood = await furn('walnut');
    const iron = new THREE.MeshStandardMaterial({ color: 0x1b1a18, roughness: 0.45, metalness: 0.8 });
    const bd = D - 0.06;
    g.add(slab(L - 0.04, bd, 0, 0.12, iron, 0, -0.03));                 // 걸레받이 철판
    g.add(slab(L - 0.04, bd, 0.12, H - 0.06, wood, 0, -0.03));          // 원목 판
    const n = Math.max(2, Math.round(L / 0.9));
    for (let i = 0; i <= n; i++) g.add(slab(0.05, 0.02, 0.12, H - 0.06, iron, -L / 2 + 0.045 + (i * (L - 0.09)) / n, bd / 2 - 0.02));  // 세로 철 프레임
    g.add(slab(L - 0.04, 0.02, H - 0.1, H - 0.06, iron, 0, bd / 2 - 0.02));  // 위 띠
    g.add(slab(L + 0.08, D + 0.06, H - 0.06, H, slabWood, 0, 0.02));     // 두꺼운 원목 상판 (앞으로 나옴)
    const rail = new THREE.Mesh(new THREE.CylinderGeometry(0.022, 0.022, L - 0.2, 16), await furn('brass'));
    rail.rotation.z = Math.PI / 2;
    rail.position.set(0, 0.2, -(D / 2 + 0.12));
    g.add(rail);                                                          // 발 받침 파이프
    for (const sx of [-1, 1]) g.add(slab(0.03, 0.16, 0.17, 0.23, iron, sx * (L / 2 - 0.2), D / 2 + 0.05));
  } else return null;
  g.position.copy(P(o.center[0], o.center[1], 0));
  g.rotation.y = THREE.MathUtils.degToRad(o.rot_z);
  g.traverse((m) => { if (m.isMesh) m.userData.counter = true; });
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

// 구역 나누기 칸막이 (C1 가구 종류 partition, dividers.py). 길이에 맞춰 만듦
// 화이트 미니멀 = 둥근 모서리 흰 미장 반벽, 빈티지 = 검정 철 프레임 화분 상자 + 식물, 모던 = 월넛 세로 루버
export async function buildDivider(o, styleKey, { furn, wall }) {
  const g = new THREE.Group();
  const L = o.size[0], T = Math.max(o.size[1], 0.1), H = o.size[2];
  if (styleKey === 'white_minimal') {
    const s = new THREE.Shape(), r = Math.min(0.12, H / 3);
    s.moveTo(-L / 2, 0); s.lineTo(L / 2, 0); s.lineTo(L / 2, H - r);
    s.absarc(L / 2 - r, H - r, r, 0, Math.PI / 2, false);
    s.lineTo(-L / 2 + r, H);
    s.absarc(-L / 2 + r, H - r, r, Math.PI / 2, Math.PI, false);
    const geo = new THREE.ExtrudeGeometry(s, { depth: T + 0.04, bevelEnabled: false, curveSegments: 12 });
    geo.translate(0, 0, -(T + 0.04) / 2);
    const m = new THREE.Mesh(geo, wall);
    m.castShadow = m.receiveShadow = true;
    g.add(m);
  } else if (styleKey === 'vintage_industrial') {
    const iron = new THREE.MeshStandardMaterial({ color: 0x1b1a18, roughness: 0.45, metalness: 0.8 });
    const wood = await furn('wood', 0x7a4e2e);
    const D = 0.4, boxH = 0.55;
    g.add(slab(L, D, 0, boxH, wood));                                   // 나무 화분 상자
    for (const z of [0.02, boxH - 0.02]) for (const sy of [-1, 1]) g.add(slab(L + 0.02, 0.03, z - 0.02, z + 0.02, iron, 0, sy * D / 2));
    const n = Math.max(2, Math.round(L / 0.8));
    for (let i = 0; i <= n; i++) {
      const x = -L / 2 + (i * L) / n;
      g.add(slab(0.03, 0.03, 0, H + 0.6, iron, x, 0));                    // 철 기둥 (위로 열린 프레임)
    }
    g.add(slab(L, 0.03, H + 0.57, H + 0.6, iron, 0, 0));
    const leaf = [0x3f5f2f, 0x4d7038, 0x365229].map((c) => new THREE.MeshStandardMaterial({ color: c, roughness: 0.8 }));
    let k = 0;
    for (let x = -L / 2 + 0.15; x < L / 2 - 0.1; x += 0.22) {          // 식물 덩어리
      for (const dy of [-0.08, 0.08]) {
        const b = new THREE.Mesh(new THREE.IcosahedronGeometry(0.13 + 0.04 * ((k * 7) % 3) / 2, 1), leaf[k++ % 3]);
        b.position.set(x + dy * 0.5, boxH + 0.1 + 0.05 * (k % 2), -dy);
        b.scale.set(1, 1.25, 1);
        b.castShadow = true;
        g.add(b);
      }
    }
  } else if (styleKey === 'modern') {
    const walnut = await furn('walnut');
    const black = new THREE.MeshStandardMaterial({ color: 0x151515, roughness: 0.5, metalness: 0.4 });
    g.add(slab(L, 0.06, 0, 0.04, black));
    g.add(slab(L, 0.06, H - 0.03, H, black));
    const n = Math.floor(L / 0.07);
    for (let i = 0; i < n; i++) g.add(slab(0.03, 0.05, 0.04, H - 0.03, walnut, -L / 2 + 0.035 + (i * (L - 0.07)) / Math.max(1, n - 1), 0));
  } else return null;
  g.position.copy(P(o.center[0], o.center[1], 0));
  g.rotation.y = THREE.MathUtils.degToRad(o.rot_z);
  return g;
}
