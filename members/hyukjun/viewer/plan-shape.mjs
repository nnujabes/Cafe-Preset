// 매장 윤곽(polygon)으로 계산하는 것: 모양 이름, 천장 배관이 지나갈 수 있는 구간 (12.14)
const EPS = 1e-6;

// 곧은 벽 위의 남는 점을 뺀 윤곽 (시계 반대 방향)
function corners(poly) {
  let a = 0;
  poly.forEach(([x1, y1], i) => { const [x2, y2] = poly[(i + 1) % poly.length]; a += x1 * y2 - x2 * y1; });
  const p = a < 0 ? [...poly].reverse() : poly;
  const n = p.length, out = [];
  for (let i = 0; i < n; i++) {
    const a0 = p[(i + n - 1) % n], b = p[i], c = p[(i + 1) % n];
    const u = [b[0] - a0[0], b[1] - a0[1]], v = [c[0] - b[0], c[1] - b[1]];
    const s = (u[0] * v[1] - u[1] * v[0]) / ((Math.hypot(...u) * Math.hypot(...v)) || 1);
    const d = (u[0] * v[0] + u[1] * v[1]) / ((Math.hypot(...u) * Math.hypot(...v)) || 1);
    if (Math.abs(s) > 0.01) out.push({ p: b, inward: s < 0, right: Math.abs(d) < 0.02 });
  }
  return out;
}

export function shapeName(poly) {
  const c = corners(poly), n = c.length;
  const square = c.every((k) => k.right);
  const bends = c.flatMap((k, i) => (k.inward ? [i] : []));
  if (n === 4 && !bends.length) {
    if (square) return '직사각형';
    const e = c.map((k, i) => { const q = c[(i + 1) % 4].p; return [q[0] - k.p[0], q[1] - k.p[1]]; });
    const par = (u, v) => Math.abs(u[0] * v[1] - u[1] * v[0]) < 0.01 * Math.hypot(...u) * Math.hypot(...v);
    const pairs = [par(e[0], e[2]), par(e[1], e[3])].filter(Boolean).length;
    return pairs === 2 ? '평행사변형' : pairs === 1 ? '사다리꼴' : '비스듬한 사각형';
  }
  if (square && n === 6 && bends.length === 1) return 'ㄱ자';
  if (square && n === 8 && bends.length === 2) {
    const d = Math.min(bends[1] - bends[0], 8 - bends[1] + bends[0]);
    return { 1: 'ㄷ자', 2: '계단형', 3: 'T자', 4: 'Z자' }[d];
  }
  return bends.length ? '꺾인 모양' : '다각형';
}

// 세로줄 x에서 매장 안인 y 구간들
function spansAt(poly, x) {
  const ys = [];
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if ((xi > x) !== (xj > x)) ys.push(yi + ((x - xi) * (yj - yi)) / (xj - xi));
  }
  ys.sort((a, b) => a - b);
  const out = [];
  for (let i = 0; i + 1 < ys.length; i += 2) out.push([ys[i], ys[i + 1]]);
  return out;
}

// 세로 배관(가운데 x, 반지름 r)이 벽에서 gap 이상 떨어져 지나갈 수 있는 y 구간들
export function ductRuns(poly, x, r = 0.16, gap = 0.1, end = 0.2, minLen = 1) {
  const w = r + gap;
  const cuts = [x - w, x, x + w];
  for (const [px] of poly) if (px > x - w && px < x + w) cuts.push(px - EPS, px + EPS);  // 폭 안에 있는 모서리
  let runs = spansAt(poly, cuts[0]);
  for (const c of cuts.slice(1)) {
    const s = spansAt(poly, c);
    runs = runs.flatMap(([a, b]) => s.map(([p, q]) => [Math.max(a, p), Math.min(b, q)])).filter(([a, b]) => b > a);
  }
  return runs.map(([a, b]) => [a + end, b - end]).filter(([a, b]) => b - a >= minLen);
}
// 빈 공실에는 스타일만 골랐다는 이유로 설비 덕트를 만들어 넣지 않는다.
export function showCeilingDucts(spec, exposed) {
  if(!exposed || spec.vacant===true)return false;
  const seating=new Set(['table_2','table_4','sofa','armchair','bar_table','bar_stool','seat_single']);
  return Boolean(spec.kitchen || spec.equipment?.length ||
    (spec.objects||[]).some(o=>seating.has(o.type)));
}

