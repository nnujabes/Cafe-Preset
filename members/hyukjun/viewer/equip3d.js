// 카페 바·주방 장비 3D (c1/equipment.py 가 놓은 것). 스테인리스 업소용 장비를 코드로 그림.
// 좌표는 spec (z 위), rot 0 = 정면 +y. region: bar(백바) · kitchen(주방) · under_counter(카운터 아래, 바리스타 쪽 앞판만) · on_counter
import * as THREE from 'three';

const P = (x, y, z = 0) => new THREE.Vector3(x, z, -y);
const M = {};
function mats() {
  if (M.ss) return M;
  M.ss = new THREE.MeshStandardMaterial({ color: 0xc9ccce, metalness: 0.85, roughness: 0.32 });
  M.ssDark = new THREE.MeshStandardMaterial({ color: 0x9a9ea2, metalness: 0.8, roughness: 0.4 });
  M.black = new THREE.MeshStandardMaterial({ color: 0x1c1c1c, roughness: 0.5, metalness: 0.3 });
  M.white = new THREE.MeshStandardMaterial({ color: 0xf1f1ee, roughness: 0.5 });
  M.glass = new THREE.MeshPhysicalMaterial({ color: 0xbfd2d8, roughness: 0.05, transparent: true, opacity: 0.35, depthWrite: false });
  M.handle = new THREE.MeshStandardMaterial({ color: 0xe5e5e5, metalness: 0.9, roughness: 0.2 });
  M.water = new THREE.MeshStandardMaterial({ color: 0x8fb4c8, metalness: 0.2, roughness: 0.05 });
  M.box = new THREE.MeshStandardMaterial({ color: 0xb8956a, roughness: 0.9 });
  M.wood = new THREE.MeshStandardMaterial({ color: 0x8a6440, roughness: 0.7 });
  M.cup = new THREE.MeshStandardMaterial({ color: 0xf5f3ee, roughness: 0.4 });
  M.led = new THREE.MeshStandardMaterial({ color: 0x111111, emissive: 0x3fa0ff, emissiveIntensity: 1.2 });
  return M;
}
// 로컬 상자: 폭 w(x), 깊이 d(정면 +y → three -z), 높이 z0–z1, 중심 (lx, ly)
function bx(w, d, z0, z1, mat, lx = 0, ly = 0) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, z1 - z0, d), mat);
  m.position.set(lx, (z0 + z1) / 2, -ly);
  m.castShadow = m.receiveShadow = true;
  return m;
}
function cyl(r, h, z0, mat, lx = 0, ly = 0, seg = 20) {
  const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, seg), mat);
  m.position.set(lx, z0 + h / 2, -ly);
  m.castShadow = true;
  return m;
}
const handleBar = (w, z, ly, lx = 0) => bx(w, 0.025, z - 0.012, z + 0.012, mats().handle, lx, ly + 0.02);

// 아래 문짝 줄 (테이블 냉장고·작업대): n 칸, 문 사이 홈
function doors(g, w, d, h, n, glass = false) {
  const m = mats(), dw = w / n;
  for (let i = 0; i < n; i++) {
    const lx = -w / 2 + dw * (i + 0.5);
    g.add(bx(dw - 0.012, 0.015, 0.1, h - 0.06, glass ? m.glass : m.ss, lx, d / 2));
    g.add(handleBar(dw * 0.6, h - 0.12, d / 2, lx));
  }
}
function legs(g, w, d) {
  const m = mats();
  for (const sx of [-1, 1]) for (const sy of [-1, 1]) g.add(cyl(0.02, 0.1, 0, m.ssDark, sx * (w / 2 - 0.05), sy * (d / 2 - 0.05), 10));
}
function top(g, w, d, h) {
  g.add(bx(w, d, h - 0.03, h, mats().ss));
}

const BUILD = {
  prep_table(g, w, d, h) {
    const m = mats(); legs(g, w, d);
    g.add(bx(w, d, 0.12, h - 0.04, m.ssDark));
    g.add(bx(w, d, h - 0.04, h, m.ss));
    for (const sx of [-1, 1]) g.add(bx(w / 2 - 0.015, 0.02, 0.15, h - 0.07, m.ss,
      sx * w / 4, d / 2));
  },
  table_fridge(g, w, d, h) { const m = mats(); g.add(bx(w, d - 0.02, 0.1, h - 0.03, m.ss, 0, -0.01)); top(g, w, d, h); legs(g, w, d); doors(g, w, d, h, Math.max(2, Math.round(w / 0.6))); },
  ice_maker(g, w, d, h) {
    const m = mats(); g.add(bx(w, d - 0.02, 0.1, h, m.ss, 0, -0.01)); legs(g, w, d);
    g.add(bx(w - 0.08, 0.02, 0.45, h - 0.08, m.ssDark, 0, d / 2)); g.add(handleBar(w * 0.5, h - 0.14, d / 2 + 0.01));
    g.add(bx(w - 0.1, 0.01, 0.14, 0.4, m.black, 0, d / 2 + 0.005)); // 아래 통풍구
    g.add(bx(0.05, 0.01, h - 0.06, h - 0.03, m.led, w / 2 - 0.08, d / 2 + 0.01));
  },
  bar_sink(g, w, d, h) {
    const m = mats(); g.add(bx(w, d - 0.02, 0.1, h - 0.03, m.ss, 0, -0.01)); legs(g, w, d); doors(g, w, d, h, 1);
    g.add(bx(w, d, h - 0.03, h, m.ss)); g.add(bx(w * 0.7, d * 0.6, h - 0.025, h - 0.004, m.black)); // 볼 (어두운 구멍)
    g.add(cyl(0.012, 0.3, h, m.handle, 0, -d / 2 + 0.06, 10)); g.add(bx(0.025, 0.2, h + 0.28, h + 0.3, m.handle, 0, -d / 2 + 0.15));
  },
  hand_sink(g, w, d, h) {  // 12.10: 손 씻는 개수대 (작은 볼 + 비누 + 종이 타월)
    const m = mats(); g.add(bx(w, d - 0.02, 0.1, h - 0.03, m.ss, 0, -0.01)); legs(g, w, d); doors(g, w, d, h, 1);
    g.add(bx(w, d, h - 0.03, h, m.ss)); g.add(bx(w * 0.6, d * 0.45, h - 0.025, h - 0.004, m.black, 0, -0.03));
    g.add(cyl(0.01, 0.22, h, m.handle, 0, -d / 2 + 0.06, 10)); g.add(bx(0.02, 0.14, h + 0.2, h + 0.22, m.handle, 0, -d / 2 + 0.11));
    g.add(bx(0.07, 0.07, h, h + 0.16, m.white, w / 2 - 0.08, -d / 2 + 0.08));   // 비누
    g.add(bx(0.26, 0.1, h + 0.35, h + 0.6, m.white, 0, -d / 2 + 0.05));          // 종이 타월함
  },
  waste_bin(g, w, d, h) {  // 12.10: 뚜껑 있는 쓰레기통
    const m = mats(); g.add(bx(w, Math.min(d, 0.4), 0, h - 0.04, m.ssDark)); g.add(bx(w + 0.02, Math.min(d, 0.4) + 0.02, h - 0.04, h, m.black));
  },
  water_station(g, w, d, h) {
    const m = mats();
    const base = h > 0.7;  // 백바 작업대 위 / 카운터 위
    const z0 = base ? h : 0;
    if (base) { g.add(bx(w, d - 0.02, 0.1, h - 0.03, m.ss, 0, -0.01)); top(g, w, d, h); legs(g, w, d); doors(g, w, d, h, 1); }
    g.add(bx(0.26, 0.38, z0, z0 + 0.48, m.white, -0.0, -0.02));
    g.add(bx(0.2, 0.02, z0 + 0.2, z0 + 0.4, m.black, 0, 0.17)); g.add(bx(0.04, 0.03, z0 + 0.33, z0 + 0.36, m.handle, 0, 0.19));
    g.add(bx(0.18, 0.12, z0, z0 + 0.02, m.ssDark, 0, 0.14));
  },
  blender_station(g, w, d, h) {
    const m = mats();
    const base = h > 0.7, z0 = base ? h : 0;
    if (base) { g.add(bx(w, d - 0.02, 0.1, h - 0.03, m.ss, 0, -0.01)); top(g, w, d, h); legs(g, w, d); doors(g, w, d, h, 1); }
    for (const lx of [-0.12, 0.12]) {
      g.add(bx(0.17, 0.2, z0, z0 + 0.18, m.black, lx, 0));
      const jar = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.055, 0.22, 16), m.glass);
      jar.position.set(lx, z0 + 0.29, 0); g.add(jar);
      g.add(cyl(0.075, 0.03, z0 + 0.4, m.black, lx, 0, 16));
    }
  },
  fridge_4door(g, w, d, h) {
    const m = mats(); g.add(bx(w, d - 0.02, 0.1, h, m.ss, 0, -0.01)); legs(g, w, d);
    for (const [lx, z0, z1] of [[-w / 4, 0.12, h / 2 - 0.01], [w / 4, 0.12, h / 2 - 0.01], [-w / 4, h / 2 + 0.01, h - 0.12], [w / 4, h / 2 + 0.01, h - 0.12]]) {
      g.add(bx(w / 2 - 0.015, 0.02, z0, z1, m.ss, lx, d / 2));
      g.add(bx(0.025, 0.03, z0 + 0.1, z1 - 0.1, m.handle, lx + (lx < 0 ? w / 4 - 0.06 : -w / 4 + 0.06), d / 2 + 0.025));
    }
    g.add(bx(w, 0.02, h - 0.1, h - 0.02, m.black, 0, d / 2)); g.add(bx(0.12, 0.01, h - 0.08, h - 0.04, m.led, 0, d / 2 + 0.012));
  },
  freezer(g, w, d, h) { BUILD.fridge_4door(g, w, d, h); },
  // 12.11: 음료 냉장고 (유리문 1도어, 병 진열) — 모양이 없어 3D에 안 보이던 것
  drink_fridge(g, w, d, h) {
    const m = mats(); legs(g, w, d);
    g.add(bx(w, d - 0.02, 0.1, 0.16, m.black, 0, -0.01)); g.add(bx(w, d - 0.02, h - 0.14, h, m.black, 0, -0.01));
    for (const sx of [-1, 1]) g.add(bx(0.03, d - 0.02, 0.1, h, m.black, sx * (w / 2 - 0.015), -0.01));
    g.add(bx(w - 0.06, 0.02, 0.16, h - 0.14, m.white, 0, -d / 2 + 0.03)); // 안쪽 뒷면
    const colors = [0x6b8f3a, 0xc9a227, 0xa8392b, 0xe8e2d0];
    for (let z = 0.3; z < h - 0.3; z += 0.36) {
      g.add(bx(w - 0.08, d - 0.12, z - 0.012, z, m.ssDark, 0, -0.02));  // 선반
      for (let i = 0, x = -w / 2 + 0.09; x < w / 2 - 0.06; x += 0.085, i++)
        g.add(cyl(0.032, 0.22, z, new THREE.MeshStandardMaterial({ color: colors[i % 4], roughness: 0.3 }), x, 0.02, 10));
    }
    g.add(bx(w - 0.06, 0.015, 0.16, h - 0.14, m.glass, 0, d / 2 - 0.01)); // 유리문
    g.add(bx(0.025, 0.03, 0.6, h - 0.5, m.handle, w / 2 - 0.08, d / 2 + 0.015));
    g.add(bx(w - 0.2, 0.01, h - 0.11, h - 0.04, m.led, 0, d / 2 + 0.003));
  },
  sink_2(g, w, d, h) {
    const m = mats(); legs(g, w, d);
    g.add(bx(w, d, h - 0.03, h, m.ss)); g.add(bx(w, 0.03, h, h + 0.15, m.ss, 0, -d / 2 + 0.015)); // 뒷막이
    for (const lx of [-w / 4, w / 4]) {
      g.add(bx(w / 2 - 0.1, d - 0.15, h - 0.28, h - 0.003, m.black, lx, 0.02));
      g.add(cyl(0.014, 0.35, h, m.handle, lx, -d / 2 + 0.07, 10)); g.add(bx(0.025, 0.22, h + 0.33, h + 0.35, m.handle, lx, -d / 2 + 0.17));
    }
    g.add(bx(w - 0.04, d - 0.04, 0.15, 0.18, m.ss)); // 아래 선반
    for (const sx of [-1, 1]) g.add(bx(0.04, 0.04, 0, h - 0.28, m.ss, sx * (w / 2 - 0.03), 0));
  },
  dishwasher(g, w, d, h) {
    const m = mats(); g.add(bx(w, d - 0.02, 0.1, h, m.ss, 0, -0.01)); legs(g, w, d);
    g.add(bx(w - 0.04, 0.02, 0.14, h - 0.15, m.ssDark, 0, d / 2)); g.add(handleBar(w * 0.7, h - 0.2, d / 2));
    g.add(bx(w - 0.04, 0.02, h - 0.13, h - 0.03, m.black, 0, d / 2)); g.add(bx(0.06, 0.01, h - 0.1, h - 0.06, m.led, w / 2 - 0.1, d / 2 + 0.012));
  },
  work_oven(g, w, d, h) {
    const m = mats(); legs(g, w, d); top(g, w, d, h);
    g.add(bx(w - 0.04, d - 0.04, 0.15, 0.18, m.ss)); for (const sx of [-1, 1]) for (const sy of [-1, 1]) g.add(bx(0.04, 0.04, 0, h - 0.03, m.ss, sx * (w / 2 - 0.03), sy * (d / 2 - 0.03)));
    // 오븐 (작업대 위, 한쪽)
    const ow = 0.6, oz = h;
    g.add(bx(ow, 0.6, oz, oz + 0.55, m.ss, -w / 2 + ow / 2 + 0.02, -0.03));
    g.add(bx(ow - 0.16, 0.02, oz + 0.1, oz + 0.45, m.black, -w / 2 + ow / 2 - 0.04, 0.28));
    g.add(bx(ow - 0.22, 0.01, oz + 0.14, oz + 0.41, m.glass, -w / 2 + ow / 2 - 0.04, 0.295));
    g.add(bx(0.1, 0.02, oz + 0.1, oz + 0.45, m.black, -w / 2 + ow - 0.04, 0.28));
    g.add(bx(0.06, 0.01, oz + 0.38, oz + 0.42, m.led, -w / 2 + ow - 0.04, 0.295));
    // 도마·통
    g.add(bx(0.35, 0.25, h, h + 0.02, m.wood, w / 2 - 0.22, 0.05));
  },
  storage_shelf(g, w, d, h) {
    const m = mats();
    for (const sx of [-1, 1]) for (const sy of [-1, 1]) g.add(bx(0.025, 0.025, 0, h, m.ss, sx * (w / 2 - 0.0125), sy * (d / 2 - 0.0125)));
    const levels = [0.15, 0.6, 1.05, 1.5, h - 0.02];
    levels.forEach((z, i) => {
      g.add(bx(w, d, z - 0.015, z, m.ssDark));
      if (i === levels.length - 1) return;
      const gap = levels[i + 1] - z;
      let x = -w / 2 + 0.05, k = i * 7;
      while (x < w / 2 - 0.25) {  // 박스·원두 봉지·컵 줄
        const bw = 0.22 + 0.08 * ((k * 3) % 3), bh = Math.min(gap - 0.06, 0.18 + 0.1 * ((k * 5) % 3));
        if (i === 2) { for (let c = 0; c < 3; c++) g.add(cyl(0.045, 0.3, z, m.cup, x + 0.05 + c * 0.1, 0, 12)); x += 0.32; }
        else { g.add(bx(bw, d - 0.08, z, z + bh, m.box, x + bw / 2, 0)); x += bw + 0.03; }
        k++;
      }
    });
  },
  wall_shelf(g, w, d, h) {  // 백바 위 벽 선반 2단 + 컵
    const m = mats();
    for (const z of [0, 0.4]) {
      g.add(bx(w, d, z - 0.02, z, m.wood));
      for (let x = -w / 2 + 0.08; x < w / 2 - 0.05; x += 0.11) g.add(cyl(0.04, z === 0 ? 0.1 : 0.12, z, m.cup, x, 0, 12));
    }
    for (const sx of [-1, 1]) g.add(bx(0.02, d, -0.15, 0.4, m.black, sx * (w / 2 - 0.15), 0));
  },
};

// 카운터에 넣은 개수대: 상판에 볼·수전, 앞판은 문짝만 (정면 = 바리스타 쪽)
function counterSink(g, w, d, top, hand) {
  const m = mats(), bw = w * (hand ? 0.6 : 0.75), bd = d * (hand ? 0.4 : 0.5), ly = d * 0.1, back = ly - bd / 2 - 0.05;
  g.add(bx(bw + 0.04, bd + 0.04, top, top + 0.004, m.ss, 0, ly));
  g.add(bx(bw, bd, top + 0.004, top + 0.007, m.black, 0, ly));
  g.add(cyl(0.012, 0.26, top, m.handle, 0, back, 10)); g.add(bx(0.022, 0.18, top + 0.24, top + 0.26, m.handle, 0, back + 0.08));
  if (hand) g.add(bx(0.06, 0.06, top, top + 0.15, m.white, bw / 2, back));  // 비누
}

export function buildEquipment(e, parentDepth = null, parentTop = null, fullBody = false) {
  const f = BUILD[e.kind];
  if (!f) return null;
  const g = new THREE.Group();
  const [w, d, h] = e.size;
  if (e.region === 'under_counter' && fullBody) {
    const height=parentTop!==null && ['bar_sink','hand_sink'].includes(e.kind) ? parentTop : h;
    f(g,w,d,height);
  } else if (e.region === 'under_counter') {
    // 카운터 몸통 안: 바리스타 쪽(정면) 앞판만 살짝 보이게
    const inner = new THREE.Group();
    const sink = parentTop !== null && ['bar_sink', 'hand_sink'].includes(e.kind);
    if (sink) {
      const m = mats(); inner.add(bx(w, 0.02, 0.1, h - 0.03, m.ss, 0, -0.01)); legs(inner, w, 0.04); doors(inner, w, 0.04, h, 1);
      counterSink(g, w, parentDepth ?? d, parentTop, e.kind === 'hand_sink');
    } else f(inner, w, 0.04, h);
    // 장비 깊이가 아니라 실제 카운터/작업대의 바깥 면보다 1 cm 앞으로.
    inner.position.set(0, 0, -(Math.max(d, parentDepth ?? d) / 2 + 0.01));
    g.add(inner);
  } else f(g, w, d, h);
  const zBase = e.kind === 'wall_shelf' ? e.center[2] : e.region === 'on_counter' ? e.center[2] - h / 2 : 0;
  g.position.copy(P(e.center[0], e.center[1], zBase));
  g.rotation.y = THREE.MathUtils.degToRad(e.rot_z || 0);
  return g;
}
