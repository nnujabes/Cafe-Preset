// C5 3D 보기 시험 페이지. 합성 정답 spec(z 위) → three.js(y 위): (x, y, z) → (x, z, -y)
// 값(스타일·색·조명)은 assets/style_presets.json, 마감 질감은 assets/materials_map.json 에서만 읽음
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { buildBackOfHouse } from './backhouse.js';
import { buildEquipment } from './equip3d.js';
import { placeKit } from './decor.js';
import { buildBench, buildCeilingLights, buildCounter, buildDivider, buildEnamelPendant, buildFridge } from './style3d.js';
import { applyFinishOverrides, mergeFinish, applyLightingSteps } from './finish-overrides.mjs';
import { shapeName, ductRuns, showCeilingDucts } from './plan-shape.mjs';
import { counterScreens, joinedShowcases, integratedUnits, isSinkUpperPart } from './integrated-kitchen.mjs';

const A = '/assets';
const SPEC_DIR = '/final/render/v2/spec';
const SCENES = [
  ...[['a', '화이트'], ['b', '빈티지'], ['c', '모던']].map(([c, name]) =>
    ({id: `c1:T2_coffee_kitchen1211_${c}`, name: `별도 주방 · ${name}`})),
  ...[['a', '화이트 20석'], ['b', '빈티지 20석'], ['c', '모던 22석']].map(([c, name]) =>
    ({id: `c1:T2_kitchen1211_${c}`, name: `주방 보완 · ${name}`})),
  { id: 'synth_01096', name: '유리 전면 · 카운터 (synth_01096)' },
  { id: 'synth_01111', name: '직사각형 · 카운터 없음 (synth_01111)' },
  { id: 'synth_01069', name: 'ㄱ자 (synth_01069)' },
  // C1 배치 후보 (c1_view.py): 주방 벽 + 스타일별 배치, 소품 없음 (추천 화면)
  ...['synth_01096', 'synth_01069', 'synth_01111'].flatMap((id) => ['a', 'b', 'c'].map((c) => ({ id: `c1:${id}_${c}`, name: `C1 ${id.slice(6)} 후보 ${c}` }))),
  // 배치 최적화 시험 공간 (c1/test_spaces.py → c1_view.py T1 … T5)
  ...[['T1', '좁고 긴'], ['T2', '넓고 얕은'], ['T3', 'ㄱ자'], ['T4', '기둥 4개'], ['T5', '사다리꼴']].flatMap(([id, n]) => ['a', 'b', 'c'].map((c) => ({ id: `c1:${id}_${c}`, name: `시험 ${id} ${n} 후보 ${c}` }))),
];
const STYLE_KEYS = ['spec', 'white_minimal', 'vintage_industrial', 'modern'];
const STYLE_NAME = { spec: '합성 정답', white_minimal: '화이트 미니멀', vintage_industrial: '빈티지 인더스트리얼', modern: '모던' };
const EYE = 1.5;
// 12.14 그림자가 보이게: 사방에서 오는 빛을 줄인 만큼 위에서 비추는 빛(그림자를 냄)으로 옮기는 비율
const SOFT = { env: 0.75, hemi: 0.7, ceiling: 0.5, pendant: 0.7 };
const TEXTILE = new Set(['fabric', 'linen', 'velvet']);
const MOD_KEYS = ['brighter', 'cozier', 'premium', 'minimal', 'natural', 'quieter', 'livelier'];
let MODEL_MATS = {};  // 종류 → 스타일 글자 → 쓸 수 있는 재질 (style_presets.json model_materials)

const $ = (id) => document.getElementById(id);
const P = (x, y, z = 0) => new THREE.Vector3(x, z, -y);
const status = (t) => { $('status').textContent = t; };

// ---------- 렌더러 ----------
const canvas = $('c3');
// 12.10 가벼운 보기(기본): 그래픽 카드 고성능 쪽, 화면 배율 1, 움직일 때만 그림, 점조명 수 줄임, AO·그림자 끔
// 고화질(캡처·M6): ?hq=1 또는 ?m6=…
const _q = new URLSearchParams(location.search);
const LITE = !(_q.get('hq') || _q.get('m6'));
const LIGHT_MAX = LITE ? 3 : 8;  // 펜던트 점조명 최대 개수
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(LITE ? 1 : Math.min(window.devicePixelRatio, 1.5));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;

const scene = new THREE.Scene();
scene.background = new THREE.Color(0xdfe6ea);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;

const camera = new THREE.PerspectiveCamera(48, 1, 0.05, 300);  // 세로 48° ≈ 폰 카메라
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;

const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
const gtao = new GTAOPass(scene, camera, 1, 1);
gtao.updateGtaoMaterial({ radius: 0.5, distanceExponent: 1, thickness: 1, scale: 1 });
composer.addPass(gtao);
composer.addPass(new OutputPass());

function resize() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  renderer.setSize(w, h, false);
  composer.setSize(w, h);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  window.__redraw?.();
}
window.addEventListener('resize', resize);

// ---------- 불러오기 ----------
const draco = new DRACOLoader().setDecoderPath('https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/libs/draco/gltf/');
const gltfLoader = new GLTFLoader().setDRACOLoader(draco);
const texLoader = new THREE.TextureLoader();
const cache = new Map();
const once = (key, fn) => { if (!cache.has(key)) cache.set(key, fn()); return cache.get(key); };
const getJSON = (url) => once(url, () => fetch(url).then((r) => { if (!r.ok) throw new Error(url); return r.json(); }));

function tex(url, srgb, repeat = 1) {
  return once(`tex:${url}:${repeat}`, () => {
    const t = texLoader.load(url);
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.repeat.set(repeat, repeat);
    t.anisotropy = 8;
    if (srgb) t.colorSpace = THREE.SRGBColorSpace;
    return t;
  });
}

function loadModel(name) {
  return once(`glb:${name}`, () => gltfLoader.loadAsync(`${A}/models/${name}.glb`).then((g) => {
    const root = g.scene;
    root.traverse((o) => {
      if (!o.isMesh) return;
      o.castShadow = true; o.receiveShadow = true;
      // 12.10 가벼운 보기: 투과 유리(transmission)는 장면 전체를 한 번 더 그려 3배 느려짐 (Intel 내장 32 → 9 ms) → 반투명으로
      if (LITE) [].concat(o.material).forEach((m) => {
        if (m.transmission > 0) { m.transmission = 0; m.transparent = true; m.opacity = Math.min(m.opacity, 0.3); m.depthWrite = false; }
      });
    });
    const size = new THREE.Box3().setFromObject(root).getSize(new THREE.Vector3());
    return { root, size };
  }));
}

// 가구 재질 (assets/materials/<이름>/, 12.09부터 gen/tex 보정본 23종 + 예전 것)
function furnMaterial(name, tint) {
  return once(`fm:${name}:${tint ?? ''}`, async () => {
    if (name === 'glass') {
      return new THREE.MeshPhysicalMaterial({ color: 0xf4fbfb, roughness: 0.05, metalness: 0, transparent: true, opacity: 0.25 });
    }
    const meta = await getJSON(`${A}/materials/${name}/material.json`);
    const has = (m) => meta.maps.includes(m);
    const d = `${A}/materials/${name}`;
    const m = new THREE.MeshStandardMaterial({
      map: tex(`${d}/color.jpg`, true),
      normalMap: has('normal') ? tex(`${d}/normal.jpg`) : null,
      roughnessMap: has('roughness') ? tex(`${d}/roughness.jpg`) : null,
      metalnessMap: has('metalness') ? tex(`${d}/metalness.jpg`) : null,
      metalness: has('metalness') ? 1 : 0,
      roughness: 1,
    });
    // 12.09: brass 질감에 이미 색이 있음 (gen/tex 보정본) → 색을 다시 곱하지 않음
    if (tint) m.color.set(tint);
    return m;
  });
}

// 마감 재질 (바닥·벽·천장). UV는 m 단위로 만들고 repeat = 1 / 한 장 크기
async function finishMaterial(id, colorHex, seed, smooth, want, brighten, forceTint = false) {
  const map = await getJSON(`${A}/materials_map.json`);
  const key = map.aliases[id] || id;
  const ent = map[key];
  if (!ent || ent.glass) return new THREE.MeshStandardMaterial({ color: colorHex || 0xdddddd, roughness: 0.8 });
  const pool = ent.textures.filter((t) => !t.startsWith('CP_'));  // 12.09: CP_ 스타일 질감은 이름으로만 (합성 장면 seed 고르기는 예전 그대로)
  const f = want && ent.textures.includes(want) ? want : pool[seed % pool.length];
  const base = `${A}/textures/${f}/${f}_1K-JPG`;
  const rep = 1 / ent.tile_m;
  const m = new THREE.MeshStandardMaterial({
    map: tex(`${base}_Color.jpg`, true, rep),
    normalMap: tex(`${base}_NormalGL.jpg`, false, rep),
    roughnessMap: smooth ? null : tex(`${base}_Roughness.jpg`, false, rep),
    roughness: smooth ? smooth : 1,
  });
  if ((ent.tint || forceTint) && colorHex) m.color.set(colorHex);
  if (brighten) m.color.set(colorHex || 0xffffff).multiplyScalar(brighten);  // 어두운 질감을 밝게 (스타일 finish.brighten)
  m.userData.tex = f;
  return m;
}

// ---------- 색·빛 ----------
function kelvin(k) {  // Tanner Helland 근사
  const t = k / 100;
  let r, g, b;
  r = t <= 66 ? 255 : 329.698727446 * Math.pow(t - 60, -0.1332047592);
  g = t <= 66 ? 99.4708025861 * Math.log(t) - 161.1195681661 : 288.1221695283 * Math.pow(t - 60, -0.0755148492);
  b = t >= 66 ? 255 : t <= 19 ? 0 : 138.5177312231 * Math.log(t - 10) - 305.0447927307;
  const c = (v) => Math.min(255, Math.max(0, v)) / 255;
  return new THREE.Color().setRGB(c(r), c(g), c(b), THREE.SRGBColorSpace);
}
const srgb = (rgb) => new THREE.Color().setRGB(rgb[0], rgb[1], rgb[2], THREE.SRGBColorSpace);

// ---------- 평면 계산 ----------
function signedArea(poly) {
  let s = 0;
  for (let i = 0; i < poly.length; i++) { const [x1, y1] = poly[i], [x2, y2] = poly[(i + 1) % poly.length]; s += x1 * y2 - x2 * y1; }
  return s / 2;
}
function inside(poly, x, y) {
  let c = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c;
  }
  return c;
}
function wallFrame(spec, w) {
  const [x1, y1] = w.p1, [x2, y2] = w.p2;
  const L = Math.hypot(x2 - x1, y2 - y1);
  const dx = (x2 - x1) / L, dy = (y2 - y1) / L;
  const ccw = signedArea(spec.room.polygon) > 0;
  const out = ccw ? [dy, -dx] : [-dy, dx];  // 바깥쪽
  return { x1, y1, L, dx, dy, out };
}
function openingsOf(spec, wid) {
  return spec.openings.filter((o) => o.wall === wid).map((o) => ({ ...o, a: o.offset - o.w / 2, b: o.offset + o.w / 2, lo: o.sill, hi: o.sill + o.h }));
}

// ---------- 장면 만들기 ----------
let world = null;
let current = { spec: null, style: 'white_minimal' };

function box(len, h, t, mat, uvBase) {
  const g = new THREE.BoxGeometry(len, h, t);
  if (uvBase) {  // m 단위 UV (벽면 방향)
    const p = g.attributes.position, uv = g.attributes.uv;
    for (let i = 0; i < p.count; i++) uv.setXY(i, p.getX(i) + uvBase[0], p.getY(i) + uvBase[1]);
  }
  const m = new THREE.Mesh(g, mat);
  m.castShadow = true; m.receiveShadow = true;
  return m;
}

function placeOnWall(mesh, f, along, z, normalOff) {
  const x = f.x1 + f.dx * along + f.out[0] * normalOff;
  const y = f.y1 + f.dy * along + f.out[1] * normalOff;
  mesh.position.copy(P(x, y, z));
  mesh.rotation.y = Math.atan2(f.dy, f.dx);
}

function buildShell(spec, mats, group) {
  const poly = spec.room.polygon;
  const H = spec.room.h;
  const shape = new THREE.Shape(poly.map(([x, y]) => new THREE.Vector2(x, y)));
  const fg = new THREE.ShapeGeometry(shape);
  fg.rotateX(-Math.PI / 2);
  const floor = new THREE.Mesh(fg, mats.floor);
  floor.receiveShadow = true;
  group.add(floor);
  const ceil = new THREE.Mesh(fg, mats.ceiling);
  ceil.material.side = THREE.BackSide;
  ceil.position.y = H;
  group.add(ceil);

  const frameMat = new THREE.MeshStandardMaterial({ color: 0x2b2b2b, roughness: 0.5, metalness: 0.6 });
  const glassMat = new THREE.MeshPhysicalMaterial({ color: 0xeaf4f6, roughness: 0.03, metalness: 0, transparent: true, opacity: 0.12, depthWrite: false });
  const doorMat = new THREE.MeshStandardMaterial({ color: 0x8a6a4a, roughness: 0.6 });

  for (const w of spec.walls) {
    const f = wallFrame(spec, w);
    const t = w.thickness, Hw = w.h;
    const ops = openingsOf(spec, w.id);
    const cuts = [...new Set([0, f.L, ...ops.flatMap((o) => [Math.max(0, o.a), Math.min(f.L, o.b)])])].sort((a, b) => a - b);
    for (let i = 0; i < cuts.length - 1; i++) {
      const s0 = cuts[i], s1 = cuts[i + 1];
      if (s1 - s0 < 1e-4) continue;
      const mid = (s0 + s1) / 2;
      const cov = ops.filter((o) => o.a < mid && mid < o.b);
      const spans = cov.length ? [[0, Math.min(...cov.map((o) => o.lo))], [Math.max(...cov.map((o) => o.hi)), Hw]] : [[0, Hw]];
      for (const [z0, z1] of spans) {
        if (z1 - z0 < 1e-3) continue;
        const m = box(s1 - s0, z1 - z0, t, mats.walls?.[w.id] || mats.wall, [mid, (z0 + z1) / 2]);
        placeOnWall(m, f, mid, (z0 + z1) / 2, t / 2);
        group.add(m);
      }
    }
    // 유리·문
    for (const o of ops) {
      const a = Math.max(0, o.a), b = Math.min(f.L, o.b), len = b - a, mid = (a + b) / 2, zc = (o.lo + o.hi) / 2;
      const isDoor = o.type === 'door';
      const glazed = !isDoor || o.glazed;
      const pane = box(len - 0.06, o.hi - o.lo - 0.06, 0.012, glazed ? glassMat : doorMat);
      pane.castShadow = !glazed;
      placeOnWall(pane, f, mid, zc, isDoor ? 0.06 : t / 2);
      group.add(pane);
      const fw = 0.05;
      for (const [l, h, al, z] of [[len, fw, mid, o.hi - fw / 2], [len, fw, mid, o.lo + fw / 2], [fw, o.hi - o.lo, a + fw / 2, zc], [fw, o.hi - o.lo, b - fw / 2, zc]]) {
        if (o.lo < 0.01 && z < fw) continue;  // 문 아래 틀 없음
        const fr = box(l, h, 0.06, frameMat);
        placeOnWall(fr, f, al, z, isDoor ? 0.06 : t / 2);
        group.add(fr);
      }
    }
  }
  // 기둥
  for (const c of spec.columns) {
    const m = c.round
      ? new THREE.Mesh(new THREE.CylinderGeometry(c.size[0] / 2, c.size[0] / 2, c.h, 24), mats.column)
      : box(c.size[0], c.h, c.size[1], mats.column, [0, c.h / 2]);
    m.position.copy(P(c.center[0], c.center[1], c.h / 2));
    m.castShadow = m.receiveShadow = true;
    group.add(m);
  }
  // 노출 천장: 덕트 2줄
  if (showCeilingDucts(spec,mats.exposed)) {
    const xs = poly.map((p) => p[0]);
    const [x0, x1] = [Math.min(...xs), Math.max(...xs)];
    const duct = new THREE.MeshStandardMaterial({ color: 0x9aa0a4, metalness: 0.9, roughness: 0.35 });
    for (const k of [0.3, 0.7]) {
      const x = x0 + (x1 - x0) * k;
      for (const [a, b] of ductRuns(poly, x)) {  // 12.14: 꺾인 매장에서 밖으로 안 나가게 안쪽 구간만
        const d = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.16, b - a, 20), duct);
        d.rotation.x = Math.PI / 2;
        d.position.copy(P(x, (a + b) / 2, H - 0.35));
        d.castShadow = !LITE;
        group.add(d);
      }
    }
  }
  // 바깥 길바닥
  const street = new THREE.Mesh(new THREE.PlaneGeometry(200, 200), new THREE.MeshStandardMaterial({ color: 0x9c9a96, roughness: 1 }));
  street.rotation.x = -Math.PI / 2;
  street.position.y = -0.02;
  street.receiveShadow = true;
  group.add(street);
}

// 종류·모양
function kindOf(o) {
  const m = o.model;
  if (o.type === 'chair') return m.includes('stool') ? 'bar_stool' : 'seat_single';
  if (o.type === 'table') return m.includes('bar') ? 'bar_table' : m.includes('rect') ? 'table_4' : 'table_2';
  if (o.type === 'storage') return 'shelf';
  return o.type;  // sofa, counter, showcase
}
function shapeOf(o, kind, styleKey, preset) {
  if (o.model === 'table_round_1') return 'B';
  if (styleKey !== 'spec') return (preset.models[kind] || `${kind}_A`).slice(-1);
  return /wood|leather|cabinet/.test(o.model) && !o.model.includes('bench') ? 'B' : 'A';
}
const FIXED = new Set(['counter', 'showcase', 'plant']);

async function placeModel(name, center, size, rotDeg, override, group) {
  const { root, size: ns } = await loadModel(name);
  const obj = root.clone(true);
  obj.scale.set(size[0] / ns.x, size[2] / ns.y, size[1] / ns.z);
  obj.rotation.y = THREE.MathUtils.degToRad(rotDeg) + Math.PI;  // 모델 정면 = +z, spec 정면(rot 0) = +y
  obj.position.copy(P(center[0], center[1], center[2] - size[2] / 2));
  if (override) obj.traverse((m) => { if (m.isMesh) { const r = override(m.material.name); if (r) m.material = r; } });
  group.add(obj);
  return obj;
}

// 제품 목록에 쓸 작은 그림 (12.14). 파일로 저장하지 않고 모델에서 바로 그림
let shop = null;
function thumb(name) {
  return once(`thumb:${name}`, async () => {
    const { root } = await loadModel(name);
    if (!shop) {
      const r = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
      r.setSize(176, 144, false);
      r.toneMapping = THREE.ACESFilmicToneMapping;
      const s = new THREE.Scene();
      s.environment = new THREE.PMREMGenerator(r).fromScene(new RoomEnvironment(), 0.04).texture;
      const sun = new THREE.DirectionalLight(0xffffff, 1.6);
      sun.position.set(2, 4, 3);
      s.add(sun);
      shop = { r, s, cam: new THREE.PerspectiveCamera(28, 176 / 144, 0.01, 50) };
    }
    const obj = root.clone(true), box = new THREE.Box3().setFromObject(obj), ball = box.getBoundingSphere(new THREE.Sphere());
    shop.cam.position.copy(ball.center).add(new THREE.Vector3(0.6, 0.45, 1).normalize().multiplyScalar(ball.radius * 4));
    shop.cam.lookAt(ball.center);
    shop.s.add(obj);
    shop.r.render(shop.s, shop.cam);
    shop.s.remove(obj);
    return shop.r.domElement.toDataURL();
  });
}

// 가구가 바닥에 닿은 자리의 부드러운 그림자 (12.14). 조명이 많은 곳에서도 떠 보이지 않게. 가구와 같이 움직임
function floorShade(o) {
  const mat = once('floorShade', () => {
    const N = 64, px = new Uint8Array(N * N * 4);
    const fade = (i) => THREE.MathUtils.smoothstep(Math.min(i + 0.5, N - i - 0.5) / N, 0, 0.36);  // 가운데는 진하고 가장자리로 갈수록 옅게
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) px[(y * N + x) * 4 + 3] = 255 * fade(x) * fade(y);
    const t = new THREE.DataTexture(px, N, N);
    t.magFilter = t.minFilter = THREE.LinearFilter;
    t.needsUpdate = true;
    return new THREE.MeshBasicMaterial({ color: 0x000000, map: t, transparent: true, opacity: 0.86, depthWrite: false });
  });
  const m = new THREE.Mesh(new THREE.PlaneGeometry(o.size[0] * 1.68 + 0.16, o.size[1] * 1.68 + 0.16), mat);
  m.rotation.set(-Math.PI / 2, 0, THREE.MathUtils.degToRad(o.rot_z || 0));
  m.position.copy(P(o.center[0], o.center[1], 0.006));
  m.raycast = () => {};
  m.userData.shade = true;
  return m;
}

// 제 크기 그대로 놓기 (원점 = 바닥 가운데). sx: 가로만 늘릴 배율
async function placeNative(name, x, y, z0, rotDeg, group, sx = 1, sy = 1, sd = 1) {
  const { root } = await loadModel(name);
  const obj = root.clone(true);
  obj.scale.set(sx, sy, sd);
  obj.rotation.y = THREE.MathUtils.degToRad(rotDeg) + Math.PI;
  obj.position.copy(P(x, y, z0));
  group.add(obj);
  return obj;
}
async function sizeOf(name) {
  const { size } = await loadModel(name);
  return { w: size.x, d: size.z, h: size.y };
}
// 키트 모델: 탁자·선반은 정답 크기에 맞추고, 앉는 것은 제 크기 (소파는 길이만)
const FIT_SPEC = new Set(['table_2', 'table_4', 'bar_table', 'shelf']);

async function build(spec, styleKey, mods = []) {
  const presets = await getJSON(`${A}/style_presets.json`);
  const preset = presets.styles[styleKey];
  MODEL_MATS = presets.model_materials;
  const M = mods.map((k) => presets.mods[k]).filter(Boolean);  // 적힌 순서대로 적용
  const H = spec.room.h;
  const group = new THREE.Group();

  // 마감
  let finish;
  if (styleKey === 'spec') {
    finish = {
      floor: { material: spec.materials.floor, color: srgb(spec.colors.floor) },
      wall: { material: spec.materials.wall, color: srgb(spec.colors.wall) },
      ceiling: { material: spec.materials.ceiling, color: srgb(spec.colors.ceiling) },
    };
  } else {
    const col = (c) => (c ? presets.colors[c] : null);
    finish = Object.fromEntries(['floor', 'wall', 'ceiling'].map((k) => [k, { ...preset.finish[k], color: col(preset.finish[k].color) }]));
  }
  finish = applyFinishOverrides(finish, spec.finish_overrides, presets.colors);
  // mods: 마감 색 밝게 (한 단계 = 흰색 쪽으로 30%)
  const step = M.reduce((a, m) => a + (m.finish_color_step || 0), 0);
  for (const k of ['floor', 'wall', 'ceiling']) {
    if (step && finish[k].color && !finish[k].userColor) finish[k].color = new THREE.Color(finish[k].color).lerp(new THREE.Color(0xffffff), Math.min(0.9, 0.3 * step));
  }
  const smooth = (f) => (f.material === 'floor_epoxy' || f.look === 'smooth' ? presets.floor_concrete_looks.smooth.roughness : 0);
  const mats = {
    floor: await finishMaterial(finish.floor.material, finish.floor.color, spec.seed, smooth(finish.floor), finish.floor.texture, finish.floor.brighten, finish.floor.userColor),
    wall: await finishMaterial(finish.wall.material, finish.wall.color, spec.seed, 0, finish.wall.texture, 0, finish.wall.userColor),
    ceiling: await finishMaterial(finish.ceiling.material, finish.ceiling.color, spec.seed, 0, finish.ceiling.texture, 0, finish.ceiling.userColor),
    column: await finishMaterial('wall_paint', finish.wall.color || 0xeeeeee, 0, 0),
    exposed: finish.ceiling.material === 'ceiling_exposed',
  };
  mats.walls = {};
  for (const [id, change] of Object.entries(spec.finish_overrides?.walls || {})) {
    const f = mergeFinish(finish.wall, change, presets.colors);
    // 벽마다 다른 재질이어도 전역 스타일이 덮어쓰지 않음.
    if (finish.wall.userColor && !change.color) { f.color = finish.wall.color; f.userColor = true; }
    mats.walls[id] = await finishMaterial(f.material, f.color, spec.seed, 0, f.texture, 0, f.userColor);
  }
  const letter = preset?.letter;
  buildShell(spec, mats, group);
  const steel = await furnMaterial('steel');
  const bohMats = {
    wall: mats.wall, steel, glass: await furnMaterial('glass'),
    black: new THREE.MeshStandardMaterial({ color: 0x1e1e1e, roughness: 0.4, metalness: 0.3 }),
    white: new THREE.MeshStandardMaterial({ color: 0xf2f0eb, roughness: 0.3 }),
    door: new THREE.MeshStandardMaterial({ color: 0x8a6a4a, roughness: 0.6 }),
    cabinet: await furnMaterial(preset ? ({ white: 'oak', metal: 'metal', steel: 'steel' }[preset.counter.body] || 'oak') : 'oak',
      preset?.counter.body === 'white' ? presets.colors.white : null),
    top: await furnMaterial(preset ? preset.counter.top : 'birch'),
    joinedScreens: Boolean(preset && spec.kitchen),
  };
  const kit = preset?.kit;
  // 스타일 붙박이 (style3d.js): 카운터·냉장고·천장 조명
  const warm0 = kelvin(preset?.light.kelvin ?? 3500);
  const s3 = { furn: furnMaterial, wall: mats.wall, warm: warm0 };
  const placeBH = async (path, x, y, z0, rot, parent, sx) => {
    if (preset && path === kit?.equipment.fridge) { const f = await buildFridge(styleKey, x, y, z0, rot, s3); parent.add(f); return f; }
    return placeNative(path, x, y, z0, rot, parent, sx);
  };
  const bh = await buildBackOfHouse(spec, group, bohMats, box, kit, placeBH, inside);
  for (const e of spec.equipment || []) {  // 바·주방 장비 (c1/equipment.py)
    const hostCounter=e.region==='under_counter' ? spec.objects.find(o=>o.type==='counter' &&
      integratedUnits(o,[e]).length) : null;
    if (e.asset_model) {
      const parent = bh?.decor || group;
      try {
        if(e.region==='under_counter') {
          const {root}=await loadModel(e.asset_model);
          const appliance=root.clone(true);
          const native=e.asset_body_size || e.size;
          if(hostCounter && ['bar_sink','hand_sink'].includes(e.kind)) {
            const top=hostCounter.center[2]+hostCounter.size[2]/2;
            const lift=(top-e.size[2])/(e.size[2]/native[2]);
            appliance.traverse(mesh=>{
              if(mesh.isMesh && isSinkUpperPart(mesh.name))mesh.position.y+=lift;
            });
          }
          appliance.scale.set(e.size[0]/native[0],e.size[2]/native[2],e.size[1]/native[1]);
          appliance.rotation.y=THREE.MathUtils.degToRad(e.rot_z)+Math.PI;
          appliance.position.copy(P(e.center[0],e.center[1],e.center[2]-e.size[2]/2));
          appliance.userData.equipment={kind:e.kind,assetModel:e.asset_model,fullModel:true};
          parent.add(appliance);
        } else if (e.region === 'on_counter') {
          // These library files include a work cabinet. Keep only the appliance
          // when C1 places it on the existing counter.
          const { root } = await loadModel(e.asset_model);
          const appliance = root.clone(true);
          const keep = e.kind === 'water_station' ? /^(water_dispenser|hot_water_tank|spout)/ : /^(blender_motor|blender_jar|jar_lid)/;
          const drop = [];
          appliance.traverse(o => { if (o.isMesh && !keep.test(o.name)) drop.push(o); });
          drop.forEach(o => o.removeFromParent());
          const bounds = new THREE.Box3().setFromObject(appliance);
          const dims = bounds.getSize(new THREE.Vector3());
          if (bounds.isEmpty() || Math.min(dims.x, dims.y, dims.z) <= 0) throw new Error('appliance bounds');
          const wrapper = new THREE.Group();
          appliance.position.sub(new THREE.Vector3((bounds.min.x + bounds.max.x) / 2, bounds.min.y, (bounds.min.z + bounds.max.z) / 2));
          wrapper.add(appliance);
          wrapper.scale.set(e.size[0] / dims.x, e.size[2] / dims.y, e.size[1] / dims.z);
          wrapper.rotation.y = THREE.MathUtils.degToRad(e.rot_z) + Math.PI;
          wrapper.position.copy(P(e.center[0], e.center[1], e.center[2] - e.size[2] / 2));
          parent.add(wrapper);
        } else if (e.asset_body_size) {
          const [w, d, h] = e.asset_body_size;
          await placeNative(e.asset_model, e.center[0], e.center[1], e.kind === 'wall_shelf' ? e.center[2] : 0,
            e.rot_z, parent, e.size[0] / w, e.size[2] / h, e.size[1] / d);
        } else {
          await placeModel(e.asset_model, e.center, e.size, e.rot_z, null, parent);
        }
        continue;
      } catch (error) {
        console.warn('Equipment GLB fallback:', e.kind, error);
      }
    }
    if (e.kind === 'drink_fridge') {  // 12.09: 음료 냉장고도 C1 자리 (문 검사 받음), 모양은 키트
      if (kit?.equipment.fridge) { await placeBH(kit.equipment.fridge, e.center[0], e.center[1], 0, e.rot_z, bh?.decor || group); continue; }
    }
    const parentDepth = e.region === 'under_counter'
      ? ((spec.equipment || []).find(q => q.kind === 'prep_table' && q !== e &&
          Math.hypot(q.center[0] - e.center[0], q.center[1] - e.center[1]) < 0.05)?.size[1]
          ?? spec.objects.find(q => q.type === 'counter')?.size[1] ?? e.size[1])
      : null;
    const sinkTop = e.region === 'under_counter' && ['bar_sink', 'hand_sink'].includes(e.kind)
      ? spec.objects.filter(q => q.type === 'counter').map(q => q.center[2] + q.size[2] / 2)[0] ?? null : null;
    const m = buildEquipment(e, parentDepth, sinkTop, true);
    if (m) (bh?.decor || group).add(m);
  }
  const extras = bh.extras;

  // 가구
  // 가구 색: mods가 고른 색 > 스타일 두 번째 색
  const prefColor = M.map((m) => m.furniture_colors_prefer?.[0]).filter(Boolean).pop();
  const tint = preset ? presets.colors[prefColor || preset.furniture_colors[1]] : null;
  const prefMats = M.flatMap((m) => m.materials_prefer || []);
  const oneModel = M.some((m) => m.one_model_per_type);
  const pickMat = (kind, dflt) => {  // mods가 고른 재질 중 이 스타일 모델 ID에 있는 것
    if (oneModel || !prefMats.length) return dflt;
    const ok = MODEL_MATS[kind]?.[letter] || [];
    return prefMats.find((x) => ok.includes(x)) || dflt;
  };
  let n = 0;
  const rootG = group;
  const jobs = spec.objects.map(async (o) => {
    // 12.10: 물체마다 묶음 — 3D에서 골라 옮기기 (userData.c1 = C1 후보 가구 id, 의자·상판은 세트 id "of")
    const group = new THREE.Group();
    group.userData.c1 = o.of || o.id;
    group.userData.oid = o.id;
    rootG.add(group);
    const kind = kindOf(o);
    if (LITE && !['rug', 'curtain', 'partition'].includes(kind)) group.add(floorShade(o));
    if (o.asset_model && kind === 'plant') {  // 고른 화분: 모양이 늘어나지 않게 같은 비율로
      const sz = await sizeOf(o.asset_model), u = Math.min(1.2 * o.size[0] / sz.w, 1.2 * o.size[1] / sz.d, o.size[2] / sz.h);
      await placeNative(o.asset_model, o.center[0], o.center[1], 0, o.rot_z, group, u, u, u);
      n++;
      return;
    }
    if (o.asset_model) {
      await placeModel(o.asset_model, o.center, o.size, o.rot_z, null, group);
      n++;
      return;
    }
    if (kind === 'plant' && kit?.plants?.length) {
      await placeModel(kit.plants[0], o.center, o.size, o.rot_z, null, group);
      n++;
      return;
    }
    if (kind === 'rug' || kind === 'curtain') {
      const material = new THREE.MeshStandardMaterial({ color: kind === 'rug' ? 0xc8bca8 : 0xe0d8ca, roughness: 1 });
      const mesh = box(o.size[0], kind === 'rug' ? 0.012 : o.size[2], o.size[1], material);
      mesh.position.copy(P(o.center[0], o.center[1], kind === 'rug' ? 0.008 : o.center[2]));
      mesh.rotation.y = THREE.MathUtils.degToRad(o.rot_z);
      group.add(mesh); n++; return;
    }
    if (kind === 'bench' && kit?.bench) {  // 12.09: 벤치 한 칸(1.2 m) 모델을 길이만큼 이어 붙임
      const sz = await sizeOf(kit.bench), L = o.size[0], cnt = Math.max(1, Math.round(L / sz.w));
      const a = THREE.MathUtils.degToRad(o.rot_z || 0), seg = L / cnt;
      for (let i = 0; i < cnt; i++) {
        const u = -L / 2 + seg * (i + 0.5);
        await placeNative(kit.bench, o.center[0] + Math.cos(a) * u, o.center[1] + Math.sin(a) * u, 0, o.rot_z || 0, group, seg / sz.w);
      }
      n++;
      return;
    }
    if (kind === 'bench') {  // C1 벽 붙박이 벤치
      group.add(await buildBench(o, preset ? styleKey : 'modern', s3));
      n++;
      return;
    }
    if (kind === 'partition') {  // C1 구역 칸막이
      const d = preset ? await buildDivider(o, styleKey, s3) : null;
      group.add(d || box(o.size[0], o.size[2], 0.1, mats.wall));
      if (!d) group.children.at(-1).position.copy(P(o.center[0], o.center[1], o.size[2] / 2)), group.children.at(-1).rotation.y = THREE.MathUtils.degToRad(o.rot_z);
      n++;
      return;
    }
    if (kind === 'counter' && preset) {
      const c = await buildCounter(o, styleKey, {...s3,integrated:integratedUnits(o,spec.equipment || []),
        screens:spec.kitchen?.counter_id===o.id ? counterScreens(o,spec.partitions || spec.kitchen.screens,spec.kitchen.polygon,joinedShowcases(o,spec.objects)) : null});
      if (c) { group.add(c); n++; return; }
    }
    // 12.09: 상판 모양(c1_view TOP_MODEL, spec.SHAPE)과 낮은 탁자는 키트의 해당 모델로
    const small = o.size[0] <= 0.8 && o.size[1] <= 0.8;
    const kp = kit && (kind === 'showcase' ? kit.equipment.cake_display
      : o.model === 'table_coffee_1' ? kit.coffee
      : o.model === 'table_communal' ? kit.communal || kit.furniture.table_4?.[0]
      : o.model === 'table_round_1' ? kit.table_2_round || kit.furniture.table_2?.[0]
      : o.model === 'table_rect_1' && small ? kit.table_2_square || kit.furniture.table_2?.[0]
      : kit.furniture[kind]?.[0]);
    if (kp && /^v[23]\//.test(kp) || kind === 'showcase' && kp) {
      if (FIT_SPEC.has(kind)) await placeModel(kp, o.center, o.size, o.rot_z, null, group);
      else {
        const sz = await sizeOf(kp);
        // 12.10 새 v3 가구(혁준 제공 65종): 소파·암체어가 C1 자리보다 깊음 → 소파는 길이 맞추고 깊이는 자리 +10%까지,
        // 나머지 앉는 것은 자리보다 15% 넘게 크면 같은 비율로 줄임
        const fw = o.size[0] / sz.w, fd = o.size[1] / sz.d;
        const owner = kind === 'showcase' && spec.kitchen && spec.objects.find((c) => c.id === spec.kitchen.counter_id);
        if (owner && joinedShowcases(owner, [o]).length) {  // 카운터와 일체형: 유리 진열장만 쓰고 아래 몸통은 style3d가 카운터와 같은 앞판으로 그림
          const obj = await placeNative(kp, o.center[0], o.center[1], 0, o.rot_z, group, fw, 1, fd);
          obj.traverse((m) => { if (/^(base|grille|foot)/.test(m.name)) m.visible = false; });
        } else if (kind === 'sofa' || kind === 'showcase') await placeNative(kp, o.center[0], o.center[1], 0, o.rot_z, group, fw, 1, Math.min(1, 1.1 * fd));
        else {
          const u = Math.min(1, 1.15 * fw, 1.15 * fd);
          await placeNative(kp, o.center[0], o.center[1], 0, o.rot_z, group, u, u, u);
        }
      }
      n++;
      return;
    }
    const shape = shapeOf(o, kind, styleKey, preset);
    const name = kp && !FIXED.has(kind) ? kp : FIXED.has(kind) ? kind : `${kind}_${shape}`;
    let override = null;
    if (preset && preset.default_model[kind]) {
      const id = preset.default_model[kind];  // 예: seat_single_wood_n
      const matName = pickMat(kind, id.slice(kind.length + 1, -(letter.length + 1)));
      const body = await furnMaterial(matName, TEXTILE.has(matName) ? tint : null);
      override = (mn) => (mn === 'body' ? body : null);
    }
    await placeModel(name, o.center, o.size, o.rot_z, override, group);
    n++;
  });

  // 펜던트: 테이블 위 (박스 윗면 = 천장 - 0.6)
  const pendantKind = preset ? preset.default_model.pendant_light : 'pendant_light_metal_i';
  const pShape = preset ? preset.models.pendant_light.slice(-1) : 'A';
  const pMat = preset ? pickMat('pendant_light', pendantKind.split('_').slice(2, -1).join('_')) : 'metal';
  const pBody = await furnMaterial(pMat);
  let lightCfg = { ...(preset ? preset.light : { kelvin: spec.lights.kelvin, ambient: 0.8, sun: 0.8, pendant: 0.6 }) };
  for (const m of M) {
    const l = m.light || {};
    if (l.kelvin) lightCfg.kelvin = l.kelvin;
    if (l.kelvin_add) lightCfg.kelvin += l.kelvin_add;
    if (l.ambient_mul) { lightCfg.ambient *= l.ambient_mul; lightCfg.sun *= l.ambient_mul; }
    if (l.pendant_mul) lightCfg.pendant *= l.pendant_mul;
  }
  lightCfg = applyLightingSteps(lightCfg, spec.c1_lighting);
  const warm = kelvin(lightCfg.kelvin);
  const emis = new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: warm, emissiveIntensity: 4 });
  const tables = spec.objects.filter((o) => o.type === 'table');
  const cord = new THREE.MeshStandardMaterial({ color: 0x1a1a1a });
  let pl = 0;
  const pSize = kit ? await sizeOf(kit.pendant) : null;
  // 12.14 혁준: 조금 높임. 아래 끝이 1.65 m(테이블 위 90 cm, 눈높이 1.5 m 위)보다 낮지 않게. 천장 위로 나가는 전선은 hang()이 자름
  const PENDANT_LOW = Math.min(1.65, H - 0.6);
  const hangZ = (sz, z) => Math.max(sz.h > 0.8 ? H - sz.h : z, Math.min(PENDANT_LOW, sz.h > 0.8 ? H : H - sz.h));  // 12.10: 새 v3 펜던트는 전선까지 모델에 있음 (높이 1.2–1.3 m)
  const ceilingCut = [new THREE.Plane(new THREE.Vector3(0, -1, 0), H)];
  const hang = (p) => p.traverse((m) => {
    if (!m.isMesh) return;
    m.castShadow = false;
    renderer.localClippingEnabled = true;
    const cut = (x) => { const y = x.clone(); y.clippingPlanes = ceilingCut; return y; };
    m.material = Array.isArray(m.material) ? m.material.map(cut) : cut(m.material);
  });
  for (const t of tables) {
    const top = H - 0.6;
    if (kit?.pendants) {  // 자리별 펜던트 (빈티지: 테이블 법랑 돔, 바 테이블 전구 3개)
      const isBar = /bar/.test(t.model || '');
      if (isBar && kit.pendants.bar) {
        const bs = await sizeOf(kit.pendants.bar);
        const a = THREE.MathUtils.degToRad(t.rot_z || 0), L = t.size[0];
        for (const u of [-L / 3, 0, L / 3]) {
          const x = t.center[0] + Math.cos(a) * u, y = t.center[1] + Math.sin(a) * u, z0 = hangZ(bs, top - 0.25 - bs.h);
          const p = await placeNative(kit.pendants.bar, x, y, z0, 0, group);
          hang(p);
          const c = new THREE.Mesh(new THREE.CylinderGeometry(0.004, 0.004, Math.max(0.01, H - z0 - bs.h), 6), cord);
          c.visible = bs.h <= 0.8;
          c.position.copy(P(x, y, (H + z0 + bs.h) / 2));
          group.add(c);
        }
      } else if (kit.pendants.table && kit.pendants.table !== 'enamel') {  // 12.09: 모델 펜던트
        const ts = await sizeOf(kit.pendants.table), z0 = hangZ(ts, top - ts.h);
        const p = await placeNative(kit.pendants.table, t.center[0], t.center[1], z0, 0, group);
        hang(p);
        const c = new THREE.Mesh(new THREE.CylinderGeometry(0.004, 0.004, H - top, 6), cord);
        c.position.copy(P(t.center[0], t.center[1], (H + top) / 2));
        c.visible = ts.h <= 0.8;
        group.add(c);
      } else if (kit.pendants.table === 'enamel') {
        const e = buildEnamelPendant(warm);
        e.position.copy(P(t.center[0], t.center[1], top));
        group.add(e);
        const c = new THREE.Mesh(new THREE.CylinderGeometry(0.004, 0.004, H - top, 6), cord);
        c.position.copy(P(t.center[0], t.center[1], (H + top) / 2));
        group.add(c);
      }
      if (pl < LIGHT_MAX) {
        const L = new THREE.PointLight(warm, (LITE ? 10 * SOFT.pendant : 6) * lightCfg.pendant, 6, 2);
        L.position.copy(P(t.center[0], t.center[1], top - 0.3));
        group.add(L);
        pl++;
      }
      continue;
    }
    if (kit) {  // 키트 펜던트: 제 크기, 아래 끝 = 천장 - 0.6 - 높이
      const z0 = hangZ(pSize, top - pSize.h);
      const p = await placeNative(kit.pendant, t.center[0], t.center[1], z0, 0, group);
      hang(p);
      const c = new THREE.Mesh(new THREE.CylinderGeometry(0.004, 0.004, H - top, 6), cord);
      c.position.copy(P(t.center[0], t.center[1], (H + top) / 2));
      c.visible = pSize.h <= 0.8;
      group.add(c);
      if (pl < LIGHT_MAX) {
        const L = new THREE.PointLight(warm, (LITE ? 10 * SOFT.pendant : 6) * lightCfg.pendant, 6, 2);
        L.position.copy(P(t.center[0], t.center[1], z0 - 0.1));
        group.add(L);
        pl++;
      }
      continue;
    }
    const p = await placeModel(`pendant_light_${pShape}`, [t.center[0], t.center[1], top - 0.2], [0.35, 0.35, 0.4], 0,
      (mn) => (mn === 'body' ? pBody : mn === 'emissive' ? emis : null), group);
    p.traverse((m) => { if (m.isMesh) m.castShadow = false; });
    const c = new THREE.Mesh(new THREE.CylinderGeometry(0.004, 0.004, 0.6, 6), cord);
    c.position.copy(P(t.center[0], t.center[1], H - 0.3));
    group.add(c);
    if (pl < LIGHT_MAX) {
      const L = new THREE.PointLight(warm, (LITE ? 10 * SOFT.pendant : 6) * lightCfg.pendant, 6, 2);
      L.position.copy(P(t.center[0], t.center[1], top - 0.45));
      group.add(L);
      pl++;
    }
  }

  if (kit?.pendants?.accent) {  // 포인트 펜던트: 카운터 위 2개
    const ac = await sizeOf(kit.pendants.accent);
    for (const c0 of spec.objects.filter((o) => o.type === 'counter')) {
      const a = THREE.MathUtils.degToRad(c0.rot_z || 0);
      for (const u of [-c0.size[0] / 4, c0.size[0] / 4]) {
        const x = c0.center[0] + Math.cos(a) * u, y = c0.center[1] + Math.sin(a) * u, z0 = hangZ(ac, H - 0.9 - ac.h);
        const p = await placeNative(kit.pendants.accent, x, y, z0, 0, group);
        hang(p);
        const cc = new THREE.Mesh(new THREE.CylinderGeometry(0.004, 0.004, 0.9, 6), cord);
        cc.visible = ac.h <= 0.8;
        cc.position.copy(P(x, y, H - 0.45));
        group.add(cc);
      }
    }
  }
  if (preset) group.add(buildCeilingLights(spec, styleKey, warm, inside));

  // 꾸밈: 벽 앞 선반·벽 선반·액자·벽등·식물·소품 (decor.js)
  const poly = spec.room.polygon;
  // C1 추천 화면은 소품 없이 (12.08 혁준: 공간 분리·가구 배치·마감·조명 먼저, 소품은 고른 뒤). ?decor=1 이면 넣음
  if (!spec.c1 || new URLSearchParams(location.search).get('decor') === '1')
    extras.push(...await placeKit(spec, kit, M, bh.blocked, bh.decor, placeNative, sizeOf));
  await Promise.all(jobs);
  // C1에서 직접 고른 가구 색은 스타일 기본색보다 우선. 공유 GLB 재질은 복사 후 바꿈.
  const objectColors = new Map(spec.objects.filter(o => o.color).map(o => [o.id, presets.colors[o.color]]));
  for (const child of rootG.children) {
    const color = objectColors.get(child.userData.oid);
    if (!color) continue;
    child.traverse(mesh => {
      if (!mesh.isMesh) return;
      const tint = material => { const copy = material.clone(); copy.color?.set(color); return copy; };
      mesh.material = Array.isArray(mesh.material) ? mesh.material.map(tint) : tint(mesh.material);
    });
  }

  // 빛
  scene.environmentIntensity = 0.45 * lightCfg.ambient * (LITE ? SOFT.env : 1);
  const hemi = new THREE.HemisphereLight(0xffffff, 0x8a7f74, 0.6 * lightCfg.ambient * (LITE ? SOFT.hemi : 1));
  group.add(hemi);
  const streetWall = spec.walls.find((w) => w.neighbor === 'street') || spec.walls[0];
  const f = wallFrame(spec, streetWall);
  const xs = poly.map((p) => p[0]), ys = poly.map((p) => p[1]);
  const ctr = [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2];
  const span = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys));
  const sun = new THREE.DirectionalLight(styleKey === 'spec' && spec.lights.sky !== 'day' ? 0xffc890 : 0xfff3e0, 3.0 * lightCfg.sun);
  sun.position.copy(P(ctr[0] + f.out[0] * 12 + 4, ctr[1] + f.out[1] * 12, 9));
  sun.target.position.copy(P(ctr[0], ctr[1], 0));
  sun.castShadow = true;
  sun.shadow.mapSize.set(LITE ? 1024 : 2048, LITE ? 1024 : 2048);
  sun.shadow.bias = -0.0004;
  sun.shadow.normalBias = 0.02;
  const sc = sun.shadow.camera;
  sc.left = sc.bottom = -span * 0.75; sc.right = sc.top = span * 0.75; sc.near = 1; sc.far = 60;
  group.add(sun, sun.target);
  if (LITE) {  // 12.14 혁준: 그림자. 낮은 해는 벽에 다 가리므로 빛의 일부를 위에서 비추는 빛으로 옮겨 그 빛만 그림자를 냄
    const onFloor = sun.intensity * 9 / Math.hypot(sun.position.x - sun.target.position.x, 9, sun.position.z - sun.target.position.z);
    const top = new THREE.DirectionalLight(0xfff3e0, 0.9 * onFloor + 0.8 * lightCfg.ambient + 0.9);
    top.position.copy(P(ctr[0] + 2.5, ctr[1] - 3.5, 16));
    top.target.position.copy(sun.target.position);
    top.castShadow = true;
    top.shadow.mapSize.set(2048, 2048);
    top.shadow.bias = -0.0004; top.shadow.normalBias = 0.02; top.shadow.radius = 5;
    Object.assign(top.shadow.camera, { left: -span * 0.75, bottom: -span * 0.75, right: span * 0.75, top: span * 0.75, near: 1, far: 40 });
    sun.castShadow = false;
    sun.intensity *= 0.25;
    group.add(top, top.target);
  }
  // 천장 다운라이트: 2.5m 격자, 빛은 6개까지
  const dl = new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: warm, emissiveIntensity: 2.5 });
  const disc = new THREE.CircleGeometry(0.07, 16);
  disc.rotateX(Math.PI / 2);
  const spots = [];
  for (let x = Math.min(...xs) + 1.25; x < Math.max(...xs); x += 2.5)
    for (let y = Math.min(...ys) + 1.25; y < Math.max(...ys); y += 2.5) if (inside(poly, x, y)) spots.push([x, y]);
  spots.forEach(([x, y], i) => {
    const d = new THREE.Mesh(disc, dl);
    d.position.copy(P(x, y, H - 0.005));
    group.add(d);
    if (i % Math.max(1, Math.ceil(spots.length / (LITE ? 3 : 6))) === 0) {
      const L = new THREE.PointLight(warm, (LITE ? 16 * SOFT.ceiling : 10) * lightCfg.ambient, LITE ? 12 : 9, 2);
      L.position.copy(P(x, y, H - 0.3));
      group.add(L);
    }
  });

  return { group, ctr, span, n, finish, mats, lightCfg, tint, mods, extras };
}

// ---------- 카메라·뷰 ----------
let walk = null;  // {x, y, yaw}
// 지금 보는 자리 그대로 되돌리기 (앱이 장면을 다시 읽은 뒤 씀). 눈높이에서는 확대 범위·걷기 상태까지 같아야 제자리
const viewState = () => ({ pos: camera.position.clone(), target: controls.target.clone(), walk: walk && { ...walk } });
function setView(v) {
  if (v.walk) goTo(v.walk.x, v.walk.y, v.walk.yaw); else overview();
  camera.position.copy(v.pos);
  controls.target.copy(v.target);
  controls.update();
  drawPlan();
  window.__redraw?.();
}
function overview() {
  const s = current.spec, H = s.room.h;
  const { ctr, span } = world;
  walk = null;
  controls.minDistance = 1; controls.maxDistance = 60; controls.enableZoom = true;
  camera.position.copy(P(ctr[0] + span * 0.35, ctr[1] - span * 0.75, H + span * 0.9));
  controls.target.copy(P(ctr[0], ctr[1], 0.5));
  controls.update();
  drawPlan();
  window.__redraw?.();
}
function goTo(x, y, yaw) {  // yaw: spec 각도 (rad, +x 기준 반시계)
  walk = { x, y, yaw };
  controls.minDistance = 0.01; controls.maxDistance = 0.3; controls.enableZoom = false;
  camera.position.copy(P(x, y, EYE));
  controls.target.copy(P(x + Math.cos(yaw) * 0.1, y + Math.sin(yaw) * 0.1, EYE - 0.01));
  controls.update();
  drawPlan();
  window.__redraw?.();
}
// 12.09: 카운터를 보는 눈높이 자리. 정면 2.2 m가 가구(음료 냉장고 등)에 막히면 각도·거리를 바꿔 빈 시선을 찾음
const ray = new THREE.Raycaster();
function clearSpot(spec, c, [fx, fy]) {
  const meshes = [];
  scene.traverse((o) => { if (o.isMesh && o.visible) meshes.push(o); });
  const tgt = P(c[0], c[1], 1.1);
  for (const d of [2.2, 3.0, 3.8]) {
    for (const a of [0, 25, -25, 45, -45]) {
      const r = THREE.MathUtils.degToRad(a);
      const dx = fx * Math.cos(r) - fy * Math.sin(r), dy = fx * Math.sin(r) + fy * Math.cos(r);
      const x = c[0] + dx * d, y = c[1] + dy * d;
      if (!inside(spec.room.polygon, x, y)) continue;
      const eye = P(x, y, EYE), dir = tgt.clone().sub(eye), len = dir.length();
      ray.set(eye, dir.normalize()); ray.far = len;
      const hit = ray.intersectObjects(meshes, false)[0];
      if (!hit || hit.distance > len - 0.7) return [x, y];  // 처음 닿는 것이 카운터 근처면 트임
    }
  }
  return null;
}
function openAhead(x, y, dx, dy) {  // 눈높이에서 앞으로 처음 닿는 것까지 거리 (m)
  const meshes = [];
  scene.traverse((o) => { if (o.isMesh && o.visible) meshes.push(o); });
  const eye = P(x, y, EYE), dir = P(x + dx, y + dy, EYE).sub(eye).normalize();
  ray.set(eye, dir); ray.far = 30;
  // 가운데 줄기(화면 가운데 1/3)가 얼마나 멀리 트였나. 양옆은 1 m 안에 막힐 때만 셈 (칸막이가 옆으로 지나가는 건 괜찮음)
  let near = 30;
  for (const k of [-0.25, -0.12, 0, 0.12, 0.25]) {
    const d = dir.clone().applyAxisAngle(new THREE.Vector3(0, 1, 0), k);
    ray.set(eye, d);
    const h = ray.intersectObjects(meshes, false)[0];
    if (h && (Math.abs(k) < 0.2 || h.distance < 1)) near = Math.min(near, h.distance);
  }
  return near;
}
function viewsOf(spec) {
  const v = [{ name: '전체 (위에서)', go: overview }];
  const ent = spec.openings.find((o) => o.is_entrance);
  if (ent) {
    const w = spec.walls.find((x) => x.id === ent.wall), f = wallFrame(spec, w);
    const x = f.x1 + f.dx * ent.offset - f.out[0] * 1.0, y = f.y1 + f.dy * ent.offset - f.out[1] * 1.0;
    v.push({ name: '입구에서', go: () => {
      // 12.09: 입구 바로 앞이 막히면(카운터 옆 냉장고·벽 끝 등) 옆·안쪽으로 옮겨 트인 자리
      const ix = -f.out[0], iy = -f.out[1];
      let best = [x, y], far = -1;
      for (const [s, d] of [[0, 0], [0.8, 0], [-0.8, 0], [1.6, 0], [-1.6, 0], [2.4, 0], [-2.4, 0], [0, 1], [0.8, 1], [-0.8, 1], [1.6, 1], [-1.6, 1]]) {
        const px = x + f.dx * s + ix * d, py = y + f.dy * s + iy * d;
        if (![[0, 0], [0.5, 0], [-0.5, 0], [0, 0.5], [0, -0.5]].every(([a, b]) => inside(spec.room.polygon, px + a, py + b))) continue;  // 벽에서 0.5 m 안쪽만
        const o = openAhead(px, py, ix, iy);
        if (o > far + 0.3) { best = [px, py]; far = o; }  // 가장 멀리 트인 자리 (비슷하면 입구 가까운 쪽)
        if (o > 6) break;
      }
      goTo(best[0], best[1], Math.atan2(iy, ix));
    } });
  }
  const cnt = spec.objects.find((o) => o.type === 'counter');
  if (cnt) {
    const r = THREE.MathUtils.degToRad(cnt.rot_z);
    const fx = -Math.sin(r), fy = Math.cos(r);  // 카운터 정면 방향
    const x = cnt.center[0] + fx * 2.2, y = cnt.center[1] + fy * 2.2;
    if (inside(spec.room.polygon, x, y)) v.push({ name: '카운터 앞', go: () => {
      const [px, py] = clearSpot(spec, cnt.center, [fx, fy]) || [x, y];
      goTo(px, py, Math.atan2(cnt.center[1] - py, cnt.center[0] - px));
    } });
    const units=integratedUnits(cnt,spec.equipment||[]);
    if(units.length && spec.kitchen?.polygon) {
      const angle=(units[0].rot_z||0)*Math.PI/180;
      const x=cnt.center[0]-Math.sin(angle)*.95,y=cnt.center[1]+Math.cos(angle)*.95;
      if(inside(spec.kitchen.polygon,x,y))v.push({name:'주방 직원 쪽',go:()=>
        goTo(x,y,Math.atan2(cnt.center[1]-y,cnt.center[0]-x))});
    }
  }
  const { ctr } = world;
  if (inside(spec.room.polygon, ctr[0], ctr[1])) v.push({ name: '가운데에서 안쪽', go: () => goTo(ctr[0], ctr[1], Math.PI / 2) });
  const ys = spec.room.polygon.map((p) => p[1]);
  const far = Math.max(...ys) - 1.2;
  const fx = spec.room.polygon.filter((p) => p[1] > far - 1).map((p) => p[0]);
  const xf = fx.length ? (Math.min(...fx) + Math.max(...fx)) / 2 : ctr[0];
  if (inside(spec.room.polygon, xf, far)) v.push({ name: '안쪽에서 입구 보기', go: () => goTo(xf, far, -Math.PI / 2) });
  return v;
}

// ---------- 평면도 ----------
const plan = $('plan');
const pctx = plan.getContext('2d');
let pt = null;  // spec → canvas
function drawPlan() {
  const s = current.spec;
  if (!s) return;
  const poly = s.room.polygon;
  const xs = poly.map((p) => p[0]), ys = poly.map((p) => p[1]);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const W = plan.width, Hc = plan.height, m = 48;
  const k = Math.min((W - 2 * m) / (x1 - x0), (Hc - 2 * m) / (y1 - y0));
  const ox = (W - k * (x1 - x0)) / 2, oy = (Hc - k * (y1 - y0)) / 2;
  pt = { k, f: (x, y) => [ox + (x - x0) * k, Hc - oy - (y - y0) * k], inv: (cx, cy) => [(cx - ox) / k + x0, (Hc - oy - cy) / k + y0] };
  const c = pctx;
  c.clearRect(0, 0, W, Hc);
  c.fillStyle = '#f4efe8';
  c.beginPath(); poly.forEach(([x, y], i) => (i ? c.lineTo(...pt.f(x, y)) : c.moveTo(...pt.f(x, y)))); c.closePath(); c.fill();
  // 벽
  c.lineCap = 'butt';
  for (const w of s.walls) {
    const f = wallFrame(s, w);
    c.strokeStyle = '#2a2622'; c.lineWidth = Math.max(3, w.thickness * k);
    c.beginPath(); c.moveTo(...pt.f(...w.p1)); c.lineTo(...pt.f(...w.p2)); c.stroke();
    for (const o of openingsOf(s, w.id)) {
      const A1 = [f.x1 + f.dx * o.a, f.y1 + f.dy * o.a], B1 = [f.x1 + f.dx * o.b, f.y1 + f.dy * o.b];
      c.strokeStyle = '#ffffff'; c.lineWidth = Math.max(3, w.thickness * k) + 1;
      c.beginPath(); c.moveTo(...pt.f(...A1)); c.lineTo(...pt.f(...B1)); c.stroke();
      c.strokeStyle = o.type === 'door' ? (o.is_entrance ? '#9c7a54' : '#8a8178') : '#7fb2c4';
      c.lineWidth = 2;
      c.beginPath(); c.moveTo(...pt.f(...A1)); c.lineTo(...pt.f(...B1)); c.stroke();
      if (o.type === 'door') {  // 문 열리는 호
        const r = o.w * k, [hx, hy] = pt.f(...A1);
        const ang = Math.atan2(-f.dy, f.dx), inn = Math.atan2(f.out[1], -f.out[0]);
        c.lineWidth = 1; c.beginPath(); c.arc(hx, hy, r, Math.min(ang, inn), Math.max(ang, inn)); c.stroke();
      }
    }
  }
  // 기둥
  c.fillStyle = '#8a8178';
  for (const col of s.columns) {
    const [cx, cy] = pt.f(...col.center);
    c.fillRect(cx - (col.size[0] * k) / 2, cy - (col.size[1] * k) / 2, col.size[0] * k, col.size[1] * k);
  }
  // 가구
  for (const o of s.objects) {
    const [cx, cy] = pt.f(o.center[0], o.center[1]);
    c.save(); c.translate(cx, cy); c.rotate(-THREE.MathUtils.degToRad(o.rot_z));
    c.fillStyle = { counter: '#c9b79f', showcase: '#b9d2dc', sofa: '#d8c3b0', storage: '#cfc6bb' }[o.type] || (o.type === 'table' ? '#e3d6c6' : '#ffffff');
    c.strokeStyle = '#6b6157'; c.lineWidth = 1;
    const w = o.size[0] * k, d = o.size[1] * k;
    if (o.model === 'table_round_1') { c.beginPath(); c.arc(0, 0, w / 2, 0, 7); c.fill(); c.stroke(); } else { c.fillRect(-w / 2, -d / 2, w, d); c.strokeRect(-w / 2, -d / 2, w, d); }
    c.restore();
  }
  // 카운터 뒤 꾸밈 (가벽·장비)
  for (const e of world?.extras || []) {
    if (!e.pts) continue;
    c.beginPath(); e.pts.forEach((q, i) => (i ? c.lineTo(...pt.f(...q)) : c.moveTo(...pt.f(...q)))); c.closePath();
    c.fillStyle = e.color; c.fill();
  }
  // 치수
  c.fillStyle = '#2a2622'; c.font = '22px Malgun Gothic, sans-serif'; c.textAlign = 'center';
  const [ax, ay] = pt.f((x0 + x1) / 2, y0); c.fillText(`${(x1 - x0).toFixed(2)} m`, ax, ay + 42);
  c.save(); const [bx, by] = pt.f(x1, (y0 + y1) / 2); c.translate(bx + 30, by); c.rotate(-Math.PI / 2); c.fillText(`${(y1 - y0).toFixed(2)} m`, 0, 0); c.restore();
  c.fillStyle = '#8a8178'; c.font = '18px Malgun Gothic, sans-serif'; c.fillText('주 출입구 벽 (y=0)', ax, ay + 20);
  // 카메라
  const cp = camera.position;
  const sx = cp.x, sy = -cp.z;
  const dir = new THREE.Vector3(); camera.getWorldDirection(dir);
  const [qx, qy] = pt.f(sx, sy);
  if (qx > 0 && qx < W && qy > 0 && qy < Hc) {
    const yaw = Math.atan2(-dir.z, dir.x);
    c.fillStyle = 'rgba(156,122,84,.25)';
    c.beginPath(); c.moveTo(qx, qy); c.arc(qx, qy, 40, -yaw - 0.55, -yaw + 0.55); c.closePath(); c.fill();
    c.fillStyle = '#9c7a54'; c.beginPath(); c.arc(qx, qy, 6, 0, 7); c.fill();
  }
}
plan.addEventListener('click', (e) => {
  if (!pt) return;
  const r = plan.getBoundingClientRect();
  const [x, y] = pt.inv(((e.clientX - r.left) / r.width) * plan.width, ((e.clientY - r.top) / r.height) * plan.height);
  if (!inside(current.spec.room.polygon, x, y)) return;
  const dir = new THREE.Vector3(); camera.getWorldDirection(dir);
  const yaw = walk ? Math.atan2(-dir.z, dir.x) : Math.atan2(world.ctr[1] - y, world.ctr[0] - x);
  goTo(x, y, yaw);
  [...$('views').children].forEach((li) => li.classList.remove('on'));
});

// ---------- 화면 ----------
function renderInfo(spec, b) {
  const room = spec.room;
  const area = Math.abs(signedArea(room.polygon));
  const rows = [
    ['평면', shapeName(room.polygon)],
    ['크기', `${room.w} × ${room.d} m, 천장 ${room.h} m`],
    ['면적', `${area.toFixed(1)} ㎡`],
    ['바닥 · 벽 · 천장', `${b.finish.floor.material.replace('floor_', '')} · ${b.finish.wall.material.replace('wall_', '')} · ${b.finish.ceiling.material.replace('ceiling_', '')}`],
    ['가구', `${spec.objects.length}개`],
    ['조명', `${b.lightCfg.kelvin}K · 환경 ${b.lightCfg.ambient.toFixed(2)} · 펜던트 ${b.lightCfg.pendant.toFixed(2)}`],
  ];
  $('info').innerHTML = '<div class="label">현장 정보</div>' + rows.map(([a, v]) => `<div class="row"><span>${a}</span><span>${v}</span></div>`).join('');
  const omissions = (spec.c1?.notes || []).flatMap(note => String(note).split(' · '))
    .filter(note => note.includes('쇼케이스') && note.includes('제외'));
  for (const note of [...new Set(omissions)]) {
    const message = document.createElement('div');
    message.className = 'sub';
    message.textContent = '배치 안내: ' + note;
    $('info').appendChild(message);
  }
}

async function load(id, styleKey, mods = current.mods || []) {
  status('불러오는 중…');
  const t0 = performance.now();
  // 12.11: C1 장면은 스타일마다 따로 저장된 상태 (서버 c1_store). 합성 정답 보기만 원본 파일
  const sceneURL = id.startsWith('c1:') ? (STYLE_KEYS.includes(styleKey) && styleKey !== 'spec'
    ? `/api/c1/view?scene=${encodeURIComponent(id.slice(3))}&style=${styleKey}` : `${A}/c1view/${id.slice(3)}.json`) : `${SPEC_DIR}/${id}.json`;
  const response = await fetch(sceneURL, { cache: 'no-store' });
  if (!response.ok) throw new Error(sceneURL);
  const spec = await response.json();
  const effectiveMods = [...new Set([...(spec.c1_mods || []), ...mods])];
  const keepView = current.spec && current.id === id ? (walk ? { ...walk } : 'over') : null;
  current = { spec, style: styleKey, mods, id };
  const b = await build(spec, styleKey, styleKey === 'spec' ? [] : effectiveMods);
  if (world) {
    scene.remove(world.group);
    world.group.traverse((o) => { if (o.geometry && !o.geometry.userData.shared) o.geometry.dispose?.(); });
  }
  world = b;
  scene.add(b.group);
  applyToggles();
  renderInfo(spec, b);
  if ($('drawing')) {  // 지금 배치 그대로의 평면도 (C1 장면만, 서버 drawings.py)
    const c1 = id.startsWith('c1:') && styleKey !== 'spec';
    $('drawing').style.display = c1 ? 'flex' : 'none';
    const url = (f) => `/api/c1/drawings?scene=${encodeURIComponent(id.slice(3))}&style=${styleKey}&format=${f}`;
    if (c1) { $('drawing-pdf').href = url('pdf'); $('drawing-zip').href = url('zip'); }
  }
  const views = viewsOf(spec);
  $('views').innerHTML = '';
  views.forEach((v, i) => {
    const li = document.createElement('li');
    li.innerHTML = `<b>${String(i + 1).padStart(2, '0')}</b>${v.name}`;
    li.onclick = () => { [...$('views').children].forEach((x) => x.classList.remove('on')); li.classList.add('on'); v.go(); };
    $('views').appendChild(li);
  });
  if (keepView && keepView !== 'over') goTo(keepView.x, keepView.y, keepView.yaw);
  else if (keepView === 'over') drawPlan();
  else { overview(); $('views').children[0].classList.add('on'); }
  let tris = 0;
  b.group.traverse((o) => { if (o.isMesh) tris += (o.geometry.index ? o.geometry.index.count : o.geometry.attributes.position.count) / 3; });
  window.__ready = true;
  if (typeof chatRender === 'function') { chatRender(); renderUndo(spec.c1 || {}); }
  lastTarget = null;
  const again = sel && (spec.objects || []).some((o) => (o.of || o.id) === sel.id) ? sel.id : null;  // 되돌리기 뒤에도 같은 가구, 다른 장면이면 풀기
  select(again);
  window.__redrawFor?.(90);  // 질감이 늦게 들어와도 보이게 잠깐 계속 그림
  document.title = 'READY';
  status(`${STYLE_NAME[styleKey]}${b.mods.length ? ' + ' + b.mods.join(', ') : ''} · ${b.lightCfg.kelvin}K · 가구 ${b.n}개 · 삼각형 ${Math.round(tris / 1000)}k · ${((performance.now() - t0) / 1000).toFixed(1)}초`);
}

function applyToggles() {
  gtao.enabled = $('ao').checked;
  renderer.shadowMap.enabled = $('shadow').checked;
  scene.traverse((o) => { if (o.material) [].concat(o.material).forEach((m) => (m.needsUpdate = true)); });
  window.__redraw?.();
}
if (LITE) {  // 그림자는 가구가 움직일 때만 다시 계산 (화면만 돌릴 때는 그대로 씀)
  $('ao').checked = false;
  renderer.shadowMap.autoUpdate = false;
}
$('ao').onchange = applyToggles;
$('shadow').onchange = applyToggles;

// 시작
SCENES.forEach((s) => { const o = document.createElement('option'); o.value = s.id; o.textContent = s.name; $('scene').appendChild(o); });
STYLE_KEYS.forEach((k) => {
  const b = document.createElement('button');
  b.textContent = STYLE_NAME[k]; b.dataset.k = k;
  b.onclick = () => { [...$('styles').children].forEach((x) => x.classList.toggle('on', x === b)); load($('scene').value, k); };
  $('styles').appendChild(b);
});
MOD_KEYS.forEach((k) => {
  const l = document.createElement('label');
  l.className = 'chk';
  l.innerHTML = `<input type="checkbox" value="${k}"> ${k}`;
  l.querySelector('input').onchange = () => load($('scene').value, current.style, [...$('mods').querySelectorAll('input:checked')].map((x) => x.value));
  $('mods').appendChild(l);
});
const params = new URLSearchParams(location.search);
const startMods = (params.get('mods') || '').split(',').filter(Boolean);
startMods.forEach((k) => { const i = $('mods').querySelector(`input[value="${k}"]`); if (i) i.checked = true; });
if (params.get('ao') === '0') $('ao').checked = false;
const startScene = params.get('scene') || SCENES[0].id;
if (![...$('scene').options].some(o => o.value === startScene)) {
  const option = document.createElement('option'); option.value = startScene; option.textContent = '시연 장면'; $('scene').appendChild(option);
}
const C1_STYLE = { a: 'white_minimal', b: 'vintage_industrial', c: 'modern' };  // 추천: 후보 a·b·c = 세 스타일
const startStyle = params.get('style') || (startScene.startsWith('c1:') ? C1_STYLE[startScene.slice(-1)] : 'white_minimal');
$('scene').value = startScene;
[...$('styles').children].forEach((x) => x.classList.toggle('on', x.dataset.k === startStyle));
$('scene').onchange = () => load($('scene').value, current.style);
resize();
load(startScene, startStyle, startMods).then(async () => {
  const v = Number(params.get('view') || 0);
  if (v > 1) setTimeout(() => $('views').children[v - 1]?.click(), 15000);  // 12.09: 가구 모델이 다 뜬 뒤에 시점 고름 (막힘 검사가 가구를 보게)
  if (params.get('cam')) {  // 확인용 카메라: cam=x,y,z,tx,ty,tz (spec 좌표, z 위)
    const [x, y, z, tx, ty, tz] = params.get('cam').split(',').map(Number);
    camera.position.set(x, z, -y);
    controls.target.set(tx, tz, -ty);
    controls.update();
  }
  if (params.get('m6')) {  // M6 조건 이미지 (m6.js)
    const { runM6 } = await import('./m6.js');
    const li = $('views').children[Math.max(0, v - 1)];
    await runM6({ renderer, composer, scene, camera, controls, world, spec: current.spec, styleKey: current.style,
      viewName: li ? li.textContent.slice(2) : 'overview', size: Number(params.get('m6')) || 768 });
  }
}).catch((e) => { console.error(e); status('오류: ' + e.message); });

let frames = 0, last = performance.now();

let dirty = 3;  // 다시 그릴 프레임 수 (가벼운 보기: 움직일 때만)
window.__redraw = (e) => { dirty = Math.max(dirty, 2); if (!e) renderer.shadowMap.needsUpdate = true; };
window.__redrawFor = (n) => { dirty = Math.max(dirty, n); renderer.shadowMap.needsUpdate = true; };
controls.addEventListener('change', window.__redraw);
renderer.setAnimationLoop(() => {
  const moved = controls.update();
  if (LITE && !moved && dirty <= 0) return;
  dirty--;
  composer.render();
  placeTools();
  frames++;
  const now = performance.now();
  if (now - last > 1000) {
    $('hud').textContent = `${STYLE_NAME[current.style]} · ${frames} fps` + (walk ? ' · 눈높이 1.5m' : '');
    frames = 0; last = now;
    if (walk || true) drawPlan();
  }
});
window.__viewer = { THREE, scene, camera, controls, goTo, overview, load, renderer, composer, gtao, select, view: viewState, setView, thumb };


// ---------------------------------------------------------------- 12.10 3D에서 골라 옮기기 (C1 수정 시제품)
// 가구 클릭은 선택만 한다. 돌리기·하나 더·없애기는 가구 위에 뜨는 버튼, 이동은 채팅(앱에서는 끌기)으로 요청한다.
// 화면 끌기는 OrbitControls의 둘러보기이며 가구 좌표를 수정하지 않는다.
const pickRay = new THREE.Raycaster();
const pickNdc = new THREE.Vector2();
let sel = null;      // {id, groups, box}
let pickStart = null;
const NAME_KO = { table_2: '2인 테이블', table_4: '4인 테이블', sofa: '소파·벤치', armchair: '암체어', bar_table: '바 테이블', bar_stool: '바 스툴',
  seat_single: '의자', plant: '화분', shelf: '선반', counter: '카운터', showcase: '쇼케이스', rug: '러그', curtain: '커튼', partition: '칸막이' };
const sceneId = () => ($('scene').value || '').replace(/^c1:/, '');
function hitSet(e) {
  const r = canvas.getBoundingClientRect();
  pickNdc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  pickRay.setFromCamera(pickNdc, camera);
  if (!world) return null;
  const hits = pickRay.intersectObject(world.group, true);
  for (const h of hits) {
    let o = h.object;
    while (o && !o.userData.c1) o = o.parent;
    if (o) return { id: o.userData.c1, point: h.point };
  }
  return null;
}
function groupsOf(id) {
  const out = [];
  world.group.traverse((o) => { if (o.userData.c1 === id) out.push(o); });
  return out;
}
function select(id) {
  if (sel?.box) scene.remove(sel.box);
  sel = null;
  toolMsg = '';
  if (!id) { window.__redraw?.(); renderSel(); renderTools(); return; }
  const groups = groupsOf(id);
  const bb = new THREE.Box3();
  groups.forEach((g) => g.children.forEach((c) => { if (!c.userData.shade) bb.expandByObject(c); }));
  const box = new THREE.Box3Helper(bb, 0xff7a00);
  scene.add(box);
  sel = { id, groups, box };
  window.__redraw?.();
  renderSel();
  renderTools();
}
// 12.14 혁준: 가구는 눌러서 고르고, 옮기기·돌리기·없애기·추가하기는 대화창에 말로. 고른 가구는 대화창 위에 보여 줌
const FIXED_KIND = new Set(['counter', 'showcase']);
const baseKind = (id) => id.replace(/_\d+$/, '');
function renderSel() {
  const el = $('chat-sel');
  if (!el) return;
  const id = sel?.id, kind = id && baseKind(id);
  // 앱(해찬 plan.html)이 이 칸을 보고 3D에서 고른 가구를 앎. 모양(.row의 마지막 span = 이름 · ID)을 바꾸지 않기
  $('sel').innerHTML = id ? `<div class="row"><span>고른 가구</span><span><b>${NAME_KO[kind] || esc(kind)}</b> · ${esc(id)}</span></div>` : '';
  el.innerHTML = !id ? '<span class="sub">3D에서 가구를 누르고 말씀하세요.</span>'
    : `<span>고른 가구 <b>${NAME_KO[kind] || esc(kind)}</b> <span class="sub">${esc(id)}</span></span>
       <button type="button" id="sel-off" aria-label="고르기 풀기">✕</button>
       ${FIXED_KIND.has(kind) ? '<div class="sub">주방과 이어져 있어 옮기거나 없앨 수 없어요.</div>' : ''}`;
  if ($('sel-off')) $('sel-off').onclick = () => { lastTarget = null; select(null); };
  $('chat-text').placeholder = id && !FIXED_KIND.has(kind) ? '예: 오른쪽으로 1m 옮겨 줘 · 90도 돌려 줘 · 없애 줘' : '예: 2인 테이블 2개 추가해 줘';
}
// 12.14 혁준: 고른 가구 바로 위에 뜨는 버튼 (돌리기·하나 더·없애기). 옮기기는 앱에서 끌어서, 여기서는 대화창에 말로.
// 앱처럼 다른 화면의 틀 안이면 그 화면이 window.__toolOp(op)를 넣어 준 때만 보이고, 누르면 그쪽이 처리함
let toolMsg = '';
const FRAMED = window.parent !== window;
function renderTools() {
  const el = $('tools');
  if (!el) return;
  const kind = sel && baseKind(sel.id);
  el.hidden = !sel || !String($('scene').value).startsWith('c1:') || FIXED_KIND.has(kind) || !STYLE_KEYS.includes(current.style) || current.style === 'spec'
    || (FRAMED && !window.__toolOp);
  if (el.hidden) return;
  const more = ADD_MORE.has(kind);
  el.innerHTML = `<div class="name">${esc(window.__toolName?.(sel.id) || NAME_KO[kind] || kind)}</div><div class="keys">
      <button data-do="turn">↻ 90도</button>
      ${window.__toolOp ? '<button data-do="swap">바꾸기</button>' : ''}
      ${more ? '<button data-do="more">＋ 하나 더</button>' : ''}
      <button data-do="gone" class="del">없애기</button></div>
    ${toolMsg ? `<div class="say">${esc(toolMsg)}</div>` : ''}`;
  const id = sel.id, name = NAME_KO[kind] || kind;
  el.querySelectorAll('[data-do]').forEach((b) => (b.onclick = () => toolOp({
    turn: { op: 'rotate', target: id, deg: -90 }, gone: { op: 'remove', target: id },
    swap: { op: 'swap', target: id },
    more: { op: 'add', type: kind, count: 1, near: id } }[b.dataset.do], `${name} ${b.textContent.trim()}`)));
  placeTools();
}
const ADD_MORE = new Set(['table_2', 'table_4', 'seat_single', 'armchair', 'sofa', 'plant', 'shelf']);
function placeTools() {
  const el = $('tools');
  if (!el || el.hidden || !sel) return;
  const b = sel.box.box, p = new THREE.Vector3((b.min.x + b.max.x) / 2, b.max.y, (b.min.z + b.max.z) / 2).project(camera);
  const W = canvas.clientWidth, H = canvas.clientHeight, w = el.offsetWidth, h = el.offsetHeight;
  el.style.visibility = p.z > 1 ? 'hidden' : 'visible';  // 가구가 등 뒤에 있을 때
  let x = Math.min(Math.max((p.x + 1) / 2 * W - w / 2, 8), W - w - 8);
  let y = Math.min(Math.max((1 - p.y) / 2 * H - h - 10, 40), H - h - 8);
  const c = $('chat');
  if (c.offsetWidth && x + w > c.offsetLeft - 8 && y + h > c.offsetTop - 8) {  // 대화창에 가리지 않게
    if (c.offsetTop - h - 8 >= 40) y = c.offsetTop - h - 8; else x = Math.max(8, c.offsetLeft - w - 8);
  }
  el.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px)`;
}
async function toolOp(op, label) {
  if (window.__toolOp) { window.__toolOp(op, label); return; }
  if ($('chat-send').disabled) return;
  busyChat(true);
  let d;
  try {
    d = await postC1('/api/c1/apply', { scene: sceneId(), style: current.style, label, ax_output: { intent: 'modify', ops: [op] } });
  } catch (e) { d = { error: String(e) }; }
  busyChat(false);
  const why = [d.error, ...(d.dropped || []).map((x) => x.message), ...(d.result?.failed || []).map((x) => x.message)].filter(Boolean);
  toolMsg = d.changed ? (d.result?.notices || []).join(' ') : (why.join(' ') || '바꿀 수 없어요.');
  if (d.changed) {
    const added = (d.result?.applied || []).flatMap((a) => a.new_ids || []).pop();
    await load(current.id, current.style, current.mods);
    const keep = op.op === 'remove' ? null : added || op.target;
    const msg = toolMsg;
    select(keep);
    toolMsg = msg;
    lastTarget = keep;
    const [a, b] = d.seats || [0, 0];
    chatAdd('sys', `${(d.applied_text || []).map(esc).join(', ')}${a !== b ? ` (좌석 ${a} → ${b})` : ''}`);
    renderUndo(d);
  }
  renderTools();
}
// 대화창 박스(막혔을 때의 대안)를 누르면 그 명령을 그대로 반영
async function sendOps(ops, label) {
  if ($('chat-send').disabled) return;
  chatAdd('user', esc(label));
  busyChat(true);
  let d;
  try { d = await postC1('/api/c1/apply', { scene: sceneId(), style: current.style, label, ax_output: { intent: 'modify', ops } }); }
  catch (e) { d = { error: String(e) }; }
  busyChat(false);
  await showReply(d, ops[0].target);
}
canvas.addEventListener('pointerdown', (e) => {
  pickStart = e.button === 0 && String($('scene').value).startsWith('c1:')
    ? {x:e.clientX,y:e.clientY,pointer:e.pointerId,id:hitSet(e)?.id} : null;
});
canvas.addEventListener('pointerup', (e) => {
  const start=pickStart;pickStart=null;
  if (!start || start.pointer!==e.pointerId || Math.hypot(e.clientX-start.x,e.clientY-start.y)>5) return;
  const hit=hitSet(e);
  if(start.id && hit?.id===start.id)select(hit.id);
});
canvas.addEventListener('pointercancel', () => {pickStart=null;});
window.addEventListener('keydown', (e) => { if (e.key === 'Escape') select(null); });

// 법령 검색 칸 (시제품: 조문 조각 낱말 검색, 병수 M5 API 연결 전)
async function lawSearch() {
  const q = $('lawq').value.trim();
  if (!q) return;
  const r = await fetch('/api/law?q=' + encodeURIComponent(q)).then((x) => x.json()).catch(() => ({ hits: [] }));
  $('lawres').innerHTML = (r.hits || []).map((h) => `<div class="law"><b>${h.law} ${h.where}</b><br>${h.title}<br><span class="sub">${h.summary || ''}</span></div>`).join('') || '<div class="sub">찾은 조문 없음</div>';
}
if ($('lawgo')) { $('lawgo').onclick = lawSearch; $('lawq').onkeydown = (e) => { if (e.key === 'Enter') lawSearch(); }; }
renderSel();

// 12.11 채팅창: 요청·응답을 대화로 계속 보여 줌. 실제로 바뀐 것이 있을 때만 "바꿨어요".
// 대화는 (장면, 스타일)마다 따로, 새로고침해도 남게 브라우저에 저장. A.X 맥락은 서버가 스타일 상태와 같이 저장
let lastTarget = null;  // 직전에 바꾼 가구 (선택이 없을 때 이어 받음)
const chatKey = () => `c1chat:${sceneId()}:${current.style}`;
function chatLog() { try { return JSON.parse(localStorage.getItem(chatKey()) || '[]'); } catch { return []; } }
function chatRender() {
  const box = $('chat-log');
  if (!box) return;
  box.innerHTML = chatLog().map((m) => `<div class="msg-${m.who}">${m.html}</div>`).join('') ||
    '<div class="msg-sys">가구를 누르고: "오른쪽으로 1m 옮겨 줘", "90도 돌려 줘", "이거 없애 줘", "이 옆에 의자 하나 추가해 줘"<br>전체: "2인 테이블 2개 추가해 줘", "전체 배치 바꿔 줘", "바닥을 원목으로", "좌석 4개 늘려 줘"</div>';
  box.scrollTop = box.scrollHeight;
  box.querySelectorAll('[data-opt]').forEach((b) => (b.onclick = () => { $('chat-text').value = b.dataset.opt; $('chat-form').requestSubmit(); }));
  box.querySelectorAll('[data-ops]').forEach((b) => (b.onclick = () => sendOps(JSON.parse(b.dataset.ops), b.textContent)));
}
function chatAdd(who, html) {
  const log = chatLog();
  log.push({ who, html });
  localStorage.setItem(chatKey(), JSON.stringify(log.slice(-80)));
  chatRender();
}
const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
function renderUndo(d) {
  if (!$('chat-undo')) return;
  $('chat-undo').disabled = !d?.undo; $('chat-redo').disabled = !d?.redo;
  $('chat-undo').title = d?.undo_label ? `되돌리기: ${d.undo_label}` : '';
  $('chat-redo').title = d?.redo_label ? `다시 실행: ${d.redo_label}` : '';
}
function replyHtml(d) {
  const parts = [];
  if (d.error) parts.push(`<b>못 바꿨어요.</b> ${esc(d.error)}`);
  else if (d.response) {  // 되묻기·안내·거절: 배치 그대로
    const q = d.response.question || d.response.reason || d.response.text || '';
    parts.push(esc(q));
    const boxes = (d.response.options || []).slice(0, 8).map((o) => `<button class="opt" data-opt="${esc(String(o).replace(/\(.*\)$/, ''))}">${esc(o)}</button>`);
    if (boxes.length) parts.push(`<div class="boxes">${boxes.join('')}</div>`);
  } else if (d.changed) {
    parts.push('<b>바꿨어요.</b>');
    (d.applied_text || []).forEach((t) => parts.push('· ' + esc(t)));
    const [a, b] = d.seats || [0, 0];
    parts.push(`좌석 ${a} → ${b}` + (b !== a ? ` (${b > a ? '+' : ''}${b - a})` : ''));
  } else if (d.switch_style) parts.push(`<b>${esc(STYLE_NAME[d.switch_style])}</b>로 넘어왔어요. 이 스타일에서 수정한 상태가 그대로 나와요.`);
  else parts.push('<b>배치는 그대로예요.</b>');
  (d.dropped || []).forEach((x) => parts.push(`<span class="bad">못 한 것: ${esc(x.message)}</span>`));
  (d.result?.failed || []).forEach((x) => parts.push(`<span class="bad">${esc(x.message)}</span>`));
  (d.result?.notices || []).forEach((x) => parts.push(`<span class="note">${esc(x)}</span>`));
  if (d.boxes?.length) parts.push(`<div class="boxes">${d.boxes.map((b) => `<button class="opt" data-ops="${esc(JSON.stringify(b.ops))}">${esc(b.label)}</button>`).join('')}</div>`);
  return parts.join('<br>');
}
function setStyleButton(style) {
  [...$('styles').children].forEach((b) => b.classList.toggle('on', b.dataset.k === style));
  const url = new URL(location.href); url.searchParams.set('style', style); history.replaceState(null, '', url);
}
async function postC1(path, body) {
  const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  return r.json();
}
function busyChat(on) {
  $('chat-busy').hidden = !on; $('chat-send').disabled = on;
  $('tools').querySelectorAll('button').forEach((b) => (b.disabled = on));
}
// 응답 → 3D 다시 그리기 · 고른 가구 이어 가기 · 대화에 남기기
async function showReply(d, selected) {
  const fromStyle = current.style;
  if (d.style && d.style !== fromStyle) {  // 스타일 이름을 말한 경우: 그 스타일 상태로 넘어감 (다른 스타일은 그대로)
    setStyleButton(d.style);
    await load(current.id, d.style, current.mods);
  } else if (d.changed) {
    await load(current.id, current.style, current.mods);
  }
  if (d.changed) {
    const ids = new Set((current.spec.objects || []).map((o) => o.of || o.id));
    const done = d.result?.applied || [];
    const added = done.flatMap((a) => a.new_ids || []).pop();  // 추가한 가구를 골라 두어 바로 옮길 수 있게
    const t = added || done.map((a) => a.target).filter((x) => x && !['floor', 'wall', 'ceiling'].includes(x)).pop();
    if (t) lastTarget = ids.has(t) ? t : null;
    if (lastTarget && !ids.has(lastTarget)) lastTarget = null;
    const keep = added || selected;
    select(keep && ids.has(keep) ? keep : null);
  }
  const how = d.ax_ms ? `A.X ${(d.ax_ms / 1000).toFixed(1)}초` : d.ax_down ? 'A.X가 꺼져 있어 바로 처리했어요' : '';
  chatAdd('ax', replyHtml(d) + (how ? ` <span class="sub">${how}</span>` : ''));
  renderUndo(d);
}
if ($('chat-form')) $('chat-form').onsubmit = async (e) => {
  e.preventDefault();
  const input = $('chat-text');
  const text = input.value.trim();
  if (!text || $('chat-send').disabled) return;
  if (!current.id?.startsWith('c1:') || !STYLE_KEYS.includes(current.style) || current.style === 'spec') {
    chatAdd('sys', 'C1 배치 장면과 세 스타일 중 하나를 먼저 골라 주세요.'); return;
  }
  const selected = sel?.id || lastTarget;
  chatAdd('user', esc(text) + (selected ? ` <span class="sub">[${esc(selected)}]</span>` : ''));
  input.value = '';
  busyChat(true);
  let d;
  try { d = await postC1('/api/c1/chat', { scene: sceneId(), style: current.style, selected, text }); }
  catch (err) { d = { error: String(err) }; }
  busyChat(false);
  await showReply(d, selected);
  input.focus();
};
async function undoRedo(redo) {
  const d = await postC1(redo ? '/api/c1/redo' : '/api/c1/undo', { scene: sceneId(), style: current.style });
  if (d.changed) {
    await load(current.id, current.style, current.mods);
    chatAdd('sys', `${redo ? '다시 실행' : '되돌림'}: ${esc(d.label || '')} (좌석 ${d.seats})`);
  }
  renderUndo(d);
}
if ($('chat-undo')) { $('chat-undo').onclick = () => undoRedo(false); $('chat-redo').onclick = () => undoRedo(true); }
if ($('chat-toggle')) $('chat-toggle').onclick = () => $('chat').classList.toggle('closed');
