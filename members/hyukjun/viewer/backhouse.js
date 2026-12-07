// 카운터 뒤 꾸밈: 백바·카페 장비·가벽(주방 문). 배치 정답(SpatialLM)에는 없는 3D 화면용 꾸밈.
// decor 레이어: 보기 화면에서만 쓰는 장식. C1 점유 지도·통로 검사에 넣지 않음 (12.07 PC1과 합의).
// 장비는 임시 상자 (모델 받으면 바꿈). 좌표는 spec (z 위), 그리는 건 three (y 위).
import * as THREE from 'three';

const P = (x, y, z = 0) => new THREE.Vector3(x, z, -y);
const AISLE = 0.9, BACKBAR_D = 0.6, PART_T = 0.12, DOOR_W = 0.9, DOOR_H = 2.1;

function rayToPoly(poly, px, py, dx, dy) {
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

export function buildBackOfHouse(spec, group, mats, box) {
  const extras = [];  // 평면도용 {pts, color, kind}
  const decor = new THREE.Group();
  decor.name = 'decor';
  decor.userData.decor = true;
  group.add(decor);
  const H = spec.room.h, poly = spec.room.polygon;
  const steel = mats.steel, black = mats.black, glass = mats.glass, white = mats.white;
  for (const c of spec.objects.filter((o) => o.type === 'counter')) {
    const r = THREE.MathUtils.degToRad(c.rot_z);
    const f = [-Math.sin(r), Math.cos(r)], s = [Math.cos(r), Math.sin(r)];  // 정면(손님 쪽), 길이 방향
    const [cx, cy] = c.center, L = c.size[0], D = c.size[1];
    const at = (lx, ly) => [cx + s[0] * lx + f[0] * ly, cy + s[1] * lx + f[1] * ly];
    const back = -D / 2;  // 카운터 뒷면 (로컬 ly)
    const gap = rayToPoly(poly, cx, cy, -f[0], -f[1]) - D / 2;
    // 놓기: 카운터 로컬 (lx, ly) 가운데, 폭 w(길이 방향)·깊이 d·높이 h, 바닥 z0
    const put = (lx, ly, w, d, h, z0, mat, kind, color) => {
      const m = box(w, h, d, mat);
      const [x, y] = at(lx, ly);
      m.position.copy(P(x, y, z0 + h / 2));
      m.rotation.y = r;
      decor.add(m);
      if (color) {
        const q = [[-w / 2, -d / 2], [w / 2, -d / 2], [w / 2, d / 2], [-w / 2, d / 2]].map(([a, b]) => at(lx + a, ly + b));
        extras.push({ pts: q, color, kind });
      }
      return m;
    };
    let barLy;  // 백바 가운데 (로컬 ly)
    let partition = false;
    if (gap >= AISLE + BACKBAR_D + 1.2) {  // 뒤가 넓음 → 가벽 세우고 그 뒤를 주방으로
      const pl = back - AISLE - BACKBAR_D - PART_T / 2;
      const len = Math.min(L + 2.0, 2 * Math.min(rayToPoly(poly, ...at(0, pl), s[0], s[1]), rayToPoly(poly, ...at(0, pl), -s[0], -s[1])));
      const dpos = len / 2 - 0.3 - DOOR_W / 2;  // 문: 한쪽 끝
      const segs = [[-len / 2, dpos - DOOR_W / 2, 0, H], [dpos + DOOR_W / 2, len / 2, 0, H], [dpos - DOOR_W / 2, dpos + DOOR_W / 2, DOOR_H, H]];
      for (const [a, b, z0, z1] of segs) if (b - a > 0.01) put((a + b) / 2, pl, b - a, PART_T, z1 - z0, z0, mats.wall, 'partition', '#2a2622');
      put(dpos, pl, DOOR_W - 0.04, 0.04, DOOR_H - 0.02, 0, mats.door, 'door', '#9c7a54');
      barLy = pl + PART_T / 2 + BACKBAR_D / 2;
      partition = true;
    } else if (gap >= 0.6 + BACKBAR_D) {  // 벽에 붙여 백바
      barLy = back - gap + BACKBAR_D / 2;
    }
    if (barLy !== undefined) {
      const bl = Math.max(1.2, L - 0.2);
      put(0, barLy, bl, BACKBAR_D, 0.9, 0, mats.cabinet, 'backbar', '#cbbfae');
      put(0, barLy, bl + 0.04, BACKBAR_D + 0.02, 0.04, 0.9, mats.top, null, null);
      // 장비: 에스프레소 머신, 그라인더 2, 온수기
      put(-bl / 2 + 0.55, barLy, 0.75, 0.55, 0.48, 0.94, steel, 'machine', '#7d8790');
      put(-bl / 2 + 0.55, barLy + 0.18, 0.6, 0.08, 0.06, 1.12, black, null, null);  // 그룹헤드 줄
      put(-bl / 2 + 1.1, barLy, 0.2, 0.35, 0.6, 0.94, black, 'grinder', '#444');
      put(-bl / 2 + 1.35, barLy, 0.2, 0.35, 0.6, 0.94, black, 'grinder', '#444');
      if (bl > 2.2) put(bl / 2 - 0.35, barLy, 0.35, 0.4, 0.5, 0.94, steel, 'boiler', '#7d8790');
      // 벽 선반 + 메뉴판 (백바 위)
      put(0, barLy - BACKBAR_D / 2 + 0.15, bl, 0.3, 0.03, 1.55, mats.top, null, null);
      put(0, barLy - BACKBAR_D / 2 + 0.03, Math.min(1.8, bl), 0.03, 0.7, 1.85, black, null, null);
      // 직립 냉장고 (백바 끝), 제빙기 (반대 끝 아래 자리)
      const end = bl / 2 + 0.4;
      put(end, barLy - BACKBAR_D / 2 + 0.375, 0.7, 0.75, 1.95, 0, steel, 'fridge', '#9fb7c2');
      put(end, barLy - BACKBAR_D / 2 + 0.75 + 0.005, 0.6, 0.01, 1.4, 0.4, glass, null, null);  // 유리문
      put(-bl / 2 - 0.35, barLy, 0.6, 0.6, 0.85, 0, steel, 'ice', '#9fb7c2');
    }
    // 카운터 위: 포스, 컵 쌓음
    put(L / 2 - 0.35, 0, 0.35, 0.3, 0.35, c.center[2] + c.size[2] / 2, black, 'pos', '#444');
    put(-L / 2 + 0.3, -0.1, 0.25, 0.25, 0.3, c.center[2] + c.size[2] / 2, white, null, null);
    if (!partition) extras.push({ note: `카운터 뒤 ${gap.toFixed(2)} m → 가벽 없음` });
  }
  return extras;
}
