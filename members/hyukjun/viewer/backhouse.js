// 카운터 둘레: 가벽(뒤가 넓을 때) + 카페 장비. 배치 정답(SpatialLM)에는 없는 3D 화면용 꾸밈.
// decor 레이어: 보기 화면에서만 쓰는 장식. C1 점유 지도·통로 검사에 넣지 않음 (12.07 PC1과 합의).
// 12.07 혁준: 백바·싱크·스팀피처는 빼고 필수 장비만 (머신·그라인더·포스·케이크 쇼케이스·음료 냉장고).
// 좌표는 spec (z 위), 그리는 건 three (y 위). 장비 모델은 style_presets.json kit.equipment.
import * as THREE from 'three';

const P = (x, y, z = 0) => new THREE.Vector3(x, z, -y);
const AISLE = 0.9, PART_T = 0.12, DOOR_W = 0.9, DOOR_H = 2.1, KITCHEN_MIN = 1.5;

export function rayToPoly(poly, px, py, dx, dy) {
  let best = Infinity;
  for (let i = 0; i < poly.length; i++) {
    const [x1, y1] = poly[i], [x2, y2] = poly[(i + 1) % poly.length];
    const ex = x2 - x1, ey = y2 - y1, den = dx * ey - dy * ex;
    if (Math.abs(den) < 1e-9) continue;
    const t = ((x1 - px) * ey - (y1 - py) * ex) / den;
    const u = ((x1 - px) * dy - (y1 - py) * dx) / den;
    if (t > 1e-6 && u >= -1e-6 && u <= 1 + 1e-6) best = Math.min(best, t);
  }
  return best;
}

// place(path, x, y, z0, rotDeg, parent) → 모델을 제 크기로 놓음 (main.js placeNative)
export async function buildBackOfHouse(spec, group, mats, box, kit, place, inside) {
  const extras = [];  // 평면도용 {pts, color, kind}
  const blocked = [];  // 꾸밈을 두지 않을 곳 (다각형)
  const decor = new THREE.Group();
  decor.name = 'decor';
  decor.userData.decor = true;
  group.add(decor);
  const H = spec.room.h, poly = spec.room.polygon;
  const eq = kit?.equipment;
  const hasShowcase = spec.objects.some((o) => o.type === 'showcase');
  // C1이 정한 가벽 (공간 스키마 v1.9 partitions). 있으면 아래 카운터 뒤 규칙 대신 이것을 그림
  const given = Array.isArray(spec.partitions) ? spec.partitions : null;
  const segDist = (px, py, [ax, ay], [bx, by]) => {
    const vx = bx - ax, vy = by - ay, t = Math.max(0, Math.min(1, ((px - ax) * vx + (py - ay) * vy) / (vx * vx + vy * vy || 1)));
    return Math.hypot(px - ax - t * vx, py - ay - t * vy);
  };
  const nearWall = (pts, d) => (given || []).some((w) => pts.some(([x, y]) => segDist(x, y, w.p1, w.p2) < d));
  for (const w of given || []) {
    const [x1, y1] = w.p1, [x2, y2] = w.p2, L = Math.hypot(x2 - x1, y2 - y1);
    if (L < 0.01) continue;
    const styled = mats.joinedScreens && w.kind === 'kitchen';  // 카운터와 일체로 style3d.js가 그림
    const ux = (x2 - x1) / L, uy = (y2 - y1) / L, r = Math.atan2(uy, ux);
    const seg = (a, b, z0, z1, mat) => {
      if (styled || b - a < 0.01 || z1 - z0 < 0.01) return;
      const m = box(b - a, z1 - z0, w.thickness, mat);
      const t = (a + b) / 2;
      m.position.copy(P(x1 + ux * t, y1 + uy * t, (z0 + z1) / 2));
      m.rotation.y = r;
      decor.add(m);
    };
    const d = w.door;
    if (d) {
      seg(0, d.offset - d.w / 2, 0, w.h, mats.wall);
      seg(d.offset + d.w / 2, L, 0, w.h, mats.wall);
      seg(d.offset - d.w / 2, d.offset + d.w / 2, d.h, w.h, mats.wall);
      seg(d.offset - d.w / 2 + 0.02, d.offset + d.w / 2 - 0.02, 0, d.h - 0.02, mats.door);
    } else seg(0, L, 0, w.h, w.kind === 'pet_gate' ? mats.door : mats.wall);  // 12.10 반려동물 낮은 문 = 문 재질
    const nx = -uy * 0.6, ny = ux * 0.6;
    blocked.push([[x1 - nx, y1 - ny], [x2 - nx, y2 - ny], [x2 + nx, y2 + ny], [x1 + nx, y1 + ny]]);
    extras.push({ pts: [[x1 - nx / 6, y1 - ny / 6], [x2 - nx / 6, y2 - ny / 6], [x2 + nx / 6, y2 + ny / 6], [x1 + nx / 6, y1 + ny / 6]], color: '#2a2622', kind: 'partition' });
  }
  for (const c of spec.objects.filter((o) => o.type === 'counter')) {
    const rot = c.rot_z, r = THREE.MathUtils.degToRad(rot);
    const f = [-Math.sin(r), Math.cos(r)], s = [Math.cos(r), Math.sin(r)];  // 정면(손님 쪽), 길이 방향
    const [cx, cy] = c.center, L = c.size[0], D = c.size[1];
    const top = c.center[2] + c.size[2] / 2;
    const at = (lx, ly) => [cx + s[0] * lx + f[0] * ly, cy + s[1] * lx + f[1] * ly];
    const quad = (lx0, lx1, ly0, ly1) => [[lx0, ly0], [lx1, ly0], [lx1, ly1], [lx0, ly1]].map(([a, b]) => at(a, b));
    const back = -D / 2;  // 카운터 뒷면 (로컬 ly)
    const gap = rayToPoly(poly, cx, cy, -f[0], -f[1]) - D / 2;
    // 상자 놓기: 카운터 로컬 (lx, ly) 가운데, 폭 w(길이 방향)·깊이 d·높이 h, 바닥 z0
    const put = (lx, ly, w, d, h, z0, mat, kind, color) => {
      const m = box(w, h, d, mat);
      const [x, y] = at(lx, ly);
      m.position.copy(P(x, y, z0 + h / 2));
      m.rotation.y = r;
      decor.add(m);
      if (color) extras.push({ pts: quad(lx - w / 2, lx + w / 2, ly - d / 2, ly + d / 2), color, kind });
      return m;
    };
    // 바리스타 쪽(뒤)과 카운터 양 끝은 꾸밈 금지
    blocked.push(quad(-L / 2 - 1.0, L / 2 + 1.0, back - Math.min(gap, AISLE + 0.3), D / 2 + 0.6));
    let partition = !!given;
    // 포스 쪽 = 주방 쪽 끝 (C1 옆 주방). 주방이 카운터 -lx 쪽이면 장비를 거울처럼
    let side0 = 1;
    if (given?.length) {
      const near = given.map((w) => { const mx = (w.p1[0] + w.p2[0]) / 2 - cx, my = (w.p1[1] + w.p2[1]) / 2 - cy; return [Math.hypot(mx, my), mx * s[0] + my * s[1]]; })
        .sort((a, b) => a[0] - b[0])[0];
      side0 = near[1] < 0 ? -1 : 1;
    }
    if (!given && gap >= AISLE + PART_T + KITCHEN_MIN) {  // 뒤가 넓음 → 가벽 세우고 그 뒤를 주방으로
      const pl = back - AISLE - PART_T / 2;
      const len = Math.min(L + 2.0, 2 * Math.min(rayToPoly(poly, ...at(0, pl), s[0], s[1]), rayToPoly(poly, ...at(0, pl), -s[0], -s[1])));
      const dpos = len / 2 - 0.3 - DOOR_W / 2;  // 문: 한쪽 끝
      const segs = [[-len / 2, dpos - DOOR_W / 2, 0, H], [dpos + DOOR_W / 2, len / 2, 0, H], [dpos - DOOR_W / 2, dpos + DOOR_W / 2, DOOR_H, H]];
      for (const [a, b, z0, z1] of segs) if (b - a > 0.01) put((a + b) / 2, pl, b - a, PART_T, z1 - z0, z0, mats.wall, 'partition', '#2a2622');
      put(dpos, pl, DOOR_W - 0.04, 0.04, DOOR_H - 0.02, 0, mats.door, 'door', '#9c7a54');
      blocked.push(quad(-len / 2 - 0.5, len / 2 + 0.5, back - gap - 0.5, pl));  // 주방
      partition = true;
    }
    if (!eq) {
      if (!partition) extras.push({ note: `카운터 뒤 ${gap.toFixed(2)} m → 주방 벽 없음` });
      continue;
    }
    // 카운터 위 (바리스타 쪽을 봄): 머신 · 그라인더 / 반대 끝 포스(손님 쪽)
    const behind = rot + 180;
    const onTop = async (path, lx, ly, rotDeg, kind, color, w, d) => {
      const [x, y] = at(lx, ly);
      await place(path, x, y, top, rotDeg, decor);
      if (color) extras.push({ pts: quad(lx - w / 2, lx + w / 2, ly - d / 2, ly + d / 2), color, kind });
    };
    // 12.14: 카운터에 개수대가 들어간 좁은 매장은 개수대 위를 비움.
    // 마른 쪽 끝부터 정수기(C1) · 포스 · 그라인더 · 머신, 머신 바로 옆이 세척 싱크.
    const wet = (spec.equipment || []).filter((e) => e.region === 'under_counter' && ['bar_sink', 'hand_sink'].includes(e.kind))
      .map((e) => ({ lx: (e.center[0] - cx) * s[0] + (e.center[1] - cy) * s[1], w: e.size[0] }));
    let spots = { machine: side0 * (-L / 2 + 0.55), grinder: side0 * (-L / 2 + 1.1), pos: side0 * (L / 2 - 0.35), cake: side0 * (L / 2 - 0.9) };
    if (wet.length) {
      const wetEnd = wet[0].lx < 0 ? -1 : 1;
      const edge = Math.min(...wet.map((q) => wetEnd * q.lx - q.w / 2));  // 개수대가 시작하는 곳 (젖은 쪽 +)
      spots = { machine: wetEnd * (edge - 0.45), grinder: wetEnd * (edge - 1.0), pos: wetEnd * (edge - 1.4), cake: null };
    }
    const jobs = [
      onTop(eq.espresso, spots.machine, -0.05, behind, 'machine', '#7d8790', 0.75, 0.55),
      onTop(eq.grinder, spots.grinder, -0.1, behind, 'grinder', '#444', 0.25, 0.3),
      onTop(eq.pos, spots.pos, 0.05, behind, 'pos', '#444', 0.4, 0.3),
    ];
    if (spots.cake !== null) jobs.push(onTop('v2/a_cake', spots.cake, 0.1, rot, null, null));
    // 카운터 옆 (손님 쪽을 봄): 케이크 쇼케이스 · 음료 냉장고
    const side = async (path, lx, w, d, kind, color) => {
      const pts = quad(lx - w / 2, lx + w / 2, -d / 2, d / 2);
      if (!pts.every(([x, y]) => inside(poly, x, y)) || nearWall(pts, 0.3)) return;
      const [x, y] = at(lx, 0);
      await place(path, x, y, 0, rot, decor);
      extras.push({ pts, color, kind });
    };
    // 12.09: C1 장면은 쇼케이스·음료 냉장고를 C1이 놓음 (문 앞 검사), 여기서는 더하지 않음
    if (!spec.c1) {
      if (!hasShowcase) jobs.push(side(eq.cake_display, side0 * (L / 2 + 0.65), 1.2, 0.6, 'cake', '#d9c7a8'));
      jobs.push(side(eq.fridge, side0 * (-L / 2 - 0.45), 0.75, 0.75, 'fridge', '#9fb7c2'));
    }
    await Promise.all(jobs);
    if (!partition) extras.push({ note: `카운터 뒤 ${gap.toFixed(2)} m → 주방 벽 없음` });
  }
  return { extras, blocked, decor };
}
