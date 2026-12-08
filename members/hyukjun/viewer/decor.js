// 스타일 키트 꾸밈 (보기 전용 decor 레이어, C1 점유·통로 검사에 넣지 않음).
// 빈 벽 앞: 책장·선반·수납장 (kit.wall_floor), 벽에 거는 것: 벽 선반·액자·벽등, 모서리: 식물,
// 선반·수납장 위: 화병·책 (kit.on_top). 개수는 kit.counts, mods(minimal·natural)가 바꿈.
// 좌표는 spec (z 위). rot 0 = 정면 +y.

const CLEAR = 0.45;   // 가구와 띄울 거리
const ENTRY = 1.2;    // 출입문 앞은 비움

function pip(poly, x, y) {
  let c = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c;
  }
  return c;
}
function objHit(o, x, y, pad) {  // 돌아간 직사각형 안인지
  const r = (o.rot_z * Math.PI) / 180, c = Math.cos(r), s = Math.sin(r);
  const dx = x - o.center[0], dy = y - o.center[1];
  const lx = dx * c + dy * s, ly = -dx * s + dy * c;
  return Math.abs(lx) <= o.size[0] / 2 + pad && Math.abs(ly) <= o.size[1] / 2 + pad;
}
const area = (poly) => poly.reduce((a, [x1, y1], i) => { const [x2, y2] = poly[(i + 1) % poly.length]; return a + x1 * y2 - x2 * y1; }, 0) / 2;

// 벽마다 비어 있는 구간 [a, b] (벽 따라 거리), 바닥에 둘 것(floor) / 벽에 걸 것(mount)
function freeRuns(spec, blocked, placedRects, depth, mount) {
  const poly = spec.room.polygon, ccw = area(poly) > 0;
  const runs = [];
  for (const w of spec.walls) {
    const [x1, y1] = w.p1, [x2, y2] = w.p2;
    const L = Math.hypot(x2 - x1, y2 - y1);
    const dx = (x2 - x1) / L, dy = (y2 - y1) / L;
    const n = ccw ? [-dy, dx] : [dy, -dx];  // 안쪽
    const ops = spec.openings.filter((o) => o.wall === w.id);
    const ok = [];
    for (let t = 0.3; t <= L - 0.3; t += 0.1) {
      const px = x1 + dx * t, py = y1 + dy * t;
      const qx = px + n[0] * (depth / 2 + 0.05), qy = py + n[1] * (depth / 2 + 0.05);
      let free = pip(poly, qx, qy);
      for (const o of ops) {
        const a = o.offset - o.w / 2, b = o.offset + o.w / 2;
        const isDoor = o.type.includes('door') || o.type === 'glass_front';
        const pad = isDoor ? ENTRY : 0.15;
        if (t > a - pad && t < b + pad && (isDoor || !mount || o.sill + o.h > 1.2)) free = false;
      }
      if (free && !mount) {
        for (const o of spec.objects) if (objHit(o, qx, qy, CLEAR)) { free = false; break; }
      }
      if (free) for (const b of blocked) if (pip(b, qx, qy)) { free = false; break; }
      if (free) for (const r of placedRects) if (r.wall === w.id && r.mount === mount && t > r.a - 0.15 && t < r.b + 0.15) { free = false; break; }
      ok.push(free ? t : null);
    }
    let start = null, last = null;
    for (const t of [...ok, null]) {
      if (t !== null) { if (start === null) start = t; last = t; } else if (start !== null) { runs.push({ wall: w.id, a: start, b: last, x1, y1, dx, dy, n, L }); start = null; }
    }
  }
  return runs.sort((p, q) => (q.b - q.a) - (p.b - p.a));
}

// 벽 구간 가운데에 하나 놓기. 반환: 놓은 자리
function slot(runs, width) {
  for (const r of runs) {
    if (r.b - r.a < width) continue;
    const t = (r.a + r.b) / 2;
    // 구간을 나눠 다음 것을 다른 곳에
    const used = { wall: r.wall, a: t - width / 2, b: t + width / 2 };
    const i = runs.indexOf(r);
    runs.splice(i, 1, { ...r, b: used.a - 0.3 }, { ...r, a: used.b + 0.3 });
    const rot = (Math.atan2(-r.n[0], r.n[1]) * 180) / Math.PI;  // 정면이 안쪽을 보게
    return { ...used, t, px: r.x1 + r.dx * t, py: r.y1 + r.dy * t, n: r.n, rot };
  }
  return null;
}

// size(path) → {w, d, h} m. place(path, x, y, z0, rot, parent)
export async function placeKit(spec, kit, mods, blocked, decor, place, size) {
  const extras = [];
  if (!kit) return extras;
  const cnt = { ...kit.counts };
  for (const m of mods) {
    if (m.add?.plant) cnt.plants += m.add.plant;
    if (m.remove?.plant === 'all_but_1') cnt.plants = Math.min(cnt.plants, 1);
    if (m.remove?.decor === 'all_but_plant') { cnt.frames = 0; cnt.wall_mount = 0; cnt.wall_lamp = 0; }
    if (m.remove?.shelf === 'all_but_1') cnt.wall_floor = Math.min(cnt.wall_floor, 1);
  }
  const placed = [];
  const tops = [];  // 위에 소품을 올릴 수 있는 것 {x, y, z, rot}
  const jobs = [];

  // 1) 벽 앞 가구 (책장·선반·수납장·바 카트)
  for (let i = 0; i < cnt.wall_floor && kit.wall_floor.length; i++) {
    const path = kit.wall_floor[i % kit.wall_floor.length];
    const s = await size(path);
    const runs = freeRuns(spec, blocked, placed, s.d, false);
    const at = slot(runs, s.w);
    if (!at) break;
    const off = s.d / 2 + 0.03;
    const x = at.px + at.n[0] * off, y = at.py + at.n[1] * off;
    placed.push({ ...at, mount: false });
    if (s.h >= 1.2) placed.push({ ...at, mount: true });  // 키 큰 것 위에는 걸지 않음
    jobs.push(place(path, x, y, 0, at.rot, decor));
    if (s.h < 1.3) tops.push({ x, y, z: s.h, rot: at.rot, w: s.w });
    extras.push({ pts: rect(x, y, s.w, s.d, at.rot), color: '#b9a58c', kind: 'decor' });
  }
  // 2) 벽에 거는 것: 벽 선반(1.25 m) · 액자(1.5 m) · 벽등(1.9 m)
  const hang = async (path, z0, gapW) => {
    const s = await size(path);
    const runs = freeRuns(spec, blocked, placed, 0.3, true);
    const at = slot(runs, s.w + gapW);
    if (!at) return false;
    placed.push({ ...at, mount: true });
    const off = s.d / 2 + 0.01;
    jobs.push(place(path, at.px + at.n[0] * off, at.py + at.n[1] * off, z0, at.rot, decor));
    return true;
  };
  for (let i = 0; i < cnt.wall_mount && kit.wall_mount.length; i++) if (!(await hang(kit.wall_mount[i % kit.wall_mount.length], 1.25, 0.4))) break;
  for (let i = 0; i < cnt.frames && kit.frames.length; i++) if (!(await hang(kit.frames[i % kit.frames.length], 1.45, 0.6))) break;
  if (kit.wall_lamp) for (let i = 0; i < cnt.wall_lamp; i++) if (!(await hang(kit.wall_lamp, 1.9, 1.2))) break;

  // 3) 식물: 비어 있는 모서리부터, 모자라면 벽 앞
  const poly = spec.room.polygon;
  const cx = poly.reduce((a, p) => a + p[0], 0) / poly.length, cy = poly.reduce((a, p) => a + p[1], 0) / poly.length;
  let np = 0;
  for (const [x, y] of poly) {
    if (np >= cnt.plants) break;
    const v = Math.hypot(cx - x, cy - y);
    const px = x + ((cx - x) / v) * 0.55, py = y + ((cy - y) / v) * 0.55;
    if (!pip(poly, px, py)) continue;
    if (spec.objects.some((o) => objHit(o, px, py, 0.35))) continue;
    if (blocked.some((b) => pip(b, px, py))) continue;
    if (spec.openings.some((o) => nearOpening(spec, o, px, py))) continue;
    jobs.push(place(kit.plants[np % kit.plants.length], px, py, 0, 0, decor));
    extras.push({ pts: rect(px, py, 0.5, 0.5, 0), color: '#7f9a6a', kind: 'plant' });
    np++;
  }
  for (; np < cnt.plants; np++) {
    const runs = freeRuns(spec, blocked, placed, 0.6, false);
    const at = slot(runs, 0.7);
    if (!at) break;
    placed.push({ ...at, mount: false });
    const x = at.px + at.n[0] * 0.4, y = at.py + at.n[1] * 0.4;
    jobs.push(place(kit.plants[np % kit.plants.length], x, y, 0, 0, decor));
    extras.push({ pts: rect(x, y, 0.5, 0.5, 0), color: '#7f9a6a', kind: 'plant' });
  }
  // 4) 낮은 선반·수납장 위 소품
  tops.forEach((t, i) => {
    const r = (t.rot * Math.PI) / 180, s = [Math.cos(r), Math.sin(r)];
    for (let k = 0; k < 2; k++) {
      const off = (k === 0 ? -0.25 : 0.25) * t.w;
      jobs.push(place(kit.on_top[(i * 2 + k) % kit.on_top.length], t.x + s[0] * off, t.y + s[1] * off, t.z, t.rot, decor));
    }
  });
  // 5) 입간판 (있으면): 출입문 안쪽 옆
  if (kit.floor_sign) {
    const door = spec.openings.find((o) => o.type.includes('door')) || spec.openings.find((o) => o.type === 'glass_front');
    const w = door && spec.walls.find((q) => q.id === door.wall);
    if (w) {
      const [x1, y1] = w.p1, [x2, y2] = w.p2, L = Math.hypot(x2 - x1, y2 - y1);
      const dx = (x2 - x1) / L, dy = (y2 - y1) / L, n = area(poly) > 0 ? [-dy, dx] : [dy, -dx];
      for (const t of [door.offset + door.w / 2 + 0.5, door.offset - door.w / 2 - 0.5, door.offset + 0.9]) {
        const x = x1 + dx * t + n[0] * 0.9, y = y1 + dy * t + n[1] * 0.9;
        if (!pip(poly, x, y) || spec.objects.some((o) => objHit(o, x, y, 0.3))) continue;
        jobs.push(place(kit.floor_sign, x, y, 0, (Math.atan2(-n[0], n[1]) * 180) / Math.PI + 25, decor));
        break;
      }
    }
  }
  await Promise.all(jobs);
  return extras;
}

function nearOpening(spec, o, x, y) {
  const w = spec.walls.find((q) => q.id === o.wall);
  if (!w || !(o.type.includes('door') || o.type === 'glass_front')) return false;
  const [x1, y1] = w.p1, [x2, y2] = w.p2, L = Math.hypot(x2 - x1, y2 - y1);
  const dx = (x2 - x1) / L, dy = (y2 - y1) / L;
  const t = (x - x1) * dx + (y - y1) * dy;
  const d = Math.abs((x - x1) * dy - (y - y1) * dx);
  return d < ENTRY && t > o.offset - o.w / 2 - 0.6 && t < o.offset + o.w / 2 + 0.6 && o.type !== 'glass_front';
}

function rect(x, y, w, d, rot) {
  const r = (rot * Math.PI) / 180, c = Math.cos(r), s = Math.sin(r);
  return [[-w / 2, -d / 2], [w / 2, -d / 2], [w / 2, d / 2], [-w / 2, d / 2]].map(([a, b]) => [x + a * c - b * s, y + a * s + b * c]);
}
