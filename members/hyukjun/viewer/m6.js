// M6(분위기 이미지, 해찬) 조건 이미지: 같은 카메라로 사진 · 깊이 · 윤곽선 3장 (정사각 768px).
// 쓰기: ?scene=..&style=..&view=N&m6=768  → 다 그리면 <script id="m6out" type="application/json">에
//   {camera, photo, depth, edge} (PNG dataURL) 를 넣고 제목을 M6DONE 으로 바꿈. m6_capture.py가 꺼내 저장.
// 깊이: 카메라에서 거리(m)를 24비트로 그린 뒤 m6_capture.py가 1/거리(가까울수록 밝게)로 펴서 8비트로 저장.
// 윤곽선: 흰 바탕 검은 선. 면 사이 각도 30° 넘는 모서리 (벽·가구·문·창틀).
import * as THREE from 'three';

const DEPTH_VS = `varying float vDist;
void main() { vec4 mv = modelViewMatrix * vec4(position, 1.0); vDist = length(mv.xyz); gl_Position = projectionMatrix * mv; }`;
const DEPTH_FS = `uniform float uNear; uniform float uFar; varying float vDist;
void main() {  // 거리/uFar 를 RGB 24비트로 (m6_capture.py가 풀어서 8비트 깊이 맵으로)
  float t = clamp(vDist / uFar, 0.0, 0.99999);
  vec3 e = fract(t * vec3(1.0, 255.0, 65025.0));
  e -= e.yzz * vec3(1.0 / 255.0, 1.0 / 255.0, 0.0);
  gl_FragColor = vec4(e, 1.0);
}`;

export async function runM6({ renderer, composer, scene, camera, controls, world, spec, styleKey, viewName, size }) {
  renderer.setAnimationLoop(null);
  renderer.setPixelRatio(1);
  renderer.setSize(size, size, false);
  composer.setPixelRatio?.(1);
  composer.setSize(size, size);
  camera.aspect = 1;
  camera.updateProjectionMatrix();
  controls.update();
  await new Promise((r) => setTimeout(r, 6000));  // 질감 다 받을 때까지
  const grab = () => renderer.domElement.toDataURL('image/png');

  // 1) 사진
  composer.render();
  const photo = grab();

  // 2) 깊이: 방 꼭짓점(바닥·천장) 중 가장 먼 곳까지
  const cp = camera.position;
  let far = 0;
  for (const [x, y] of spec.room.polygon) for (const z of [0, spec.room.h]) far = Math.max(far, cp.distanceTo(new THREE.Vector3(x, z, -y)));
  const near = 0.3;
  const depthMat = new THREE.ShaderMaterial({ vertexShader: DEPTH_VS, fragmentShader: DEPTH_FS, uniforms: { uNear: { value: near }, uFar: { value: far } }, side: THREE.DoubleSide });
  const bg = scene.background, env = scene.environment, tm = renderer.toneMapping;
  renderer.toneMapping = THREE.NoToneMapping;
  renderer.shadowMap.enabled = false;
  scene.environment = null;
  scene.background = new THREE.Color(0xffffff);  // 배경 = 가장 멂
  scene.overrideMaterial = depthMat;
  renderer.render(scene, camera);
  const depth = grab();

  // 3) 윤곽선: 면은 흰색(뒤 선 가림), 모서리는 검은 선
  scene.overrideMaterial = null;
  scene.background = new THREE.Color(0xffffff);
  const white = new THREE.MeshBasicMaterial({ color: 0xffffff, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1, side: THREE.DoubleSide });
  const lineMat = new THREE.LineBasicMaterial({ color: 0x000000 });
  const meshes = [];
  world.group.traverse((o) => { if (o.isMesh && o.visible) meshes.push(o); });
  for (const m of meshes) {
    m.material = white;
    const e = new THREE.LineSegments(new THREE.EdgesGeometry(m.geometry, 30), lineMat);
    m.add(e);
  }
  world.group.traverse((o) => { if (o.isLight) o.visible = false; });
  renderer.render(scene, camera);
  const edge = grab();
  renderer.toneMapping = tm;
  scene.background = bg;
  scene.environment = env;

  const dir = new THREE.Vector3();
  camera.getWorldDirection(dir);
  const t = controls.target;
  const out = {
    camera: {
      scene: spec.store_id || null, style: styleKey, view: viewName, size_px: size,
      fov_v_deg: camera.fov, aspect: 1, near_m: camera.near, far_m: camera.far,
      // spec 좌표 (z 위, m): three (x, y, z) → spec (x, -z, y)
      position: [cp.x, -cp.z, cp.y].map((v) => +v.toFixed(4)),
      target: [t.x, -t.z, t.y].map((v) => +v.toFixed(4)),
      forward: [dir.x, -dir.z, dir.y].map((v) => +v.toFixed(5)),
      up: [0, 0, 1],
      three: { position: cp.toArray(), target: t.toArray(), quaternion: camera.quaternion.toArray(), projection: camera.projectionMatrix.toArray() },
      depth: { kind: 'inverse_distance', encode_far_m: +far.toFixed(3) },
      edge: { kind: 'mesh_edges', threshold_deg: 30, bg: 'white', line: 'black' },
    },
    photo, depth, edge,
  };
  const s = document.createElement('script');
  s.id = 'm6out';
  s.type = 'application/json';
  s.textContent = JSON.stringify(out);
  document.body.appendChild(s);
  document.title = 'M6DONE';
}
