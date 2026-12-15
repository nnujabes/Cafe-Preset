// 매장이 만들어지는 그림 (진행 화면 오른쪽). 점이 찍히고 → 선이 생기고 → 벽이 섬.
// 실제 복원 데이터가 아니라 진행률에 맞춰 그리는 그림. 실제 3D 가 나오면 그 자리를 viewer 가 대신함
(function () {
  const ROOM = {
    poly: [[0, 0], [7, 0], [7, 5], [0, 5]],
    h: 2.7,
    holes: [[0, 0.62, 0.76, 0, 2.1], [1, 0.2, 0.8, 0.7, 2.2]], // [벽 번호, 시작, 끝(0~1), 아래, 위 m]
  };
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;

  function create(canvas) {
    const ctx = canvas.getContext("2d");
    let room, walls, dots, center, size;
    let goal = 0; // 진행률 0~1
    let now = 0;
    let running = false;
    let last = 0;
    let spin = 0.6;
    // orbit: 3D 보기(viewer)의 첫 카메라와 같은 자리·같은 렌즈로 그림 (나올 3D 와 위치·모양이 맞게).
    // { fov, pull(가로/세로 비 → 뒤로 물러나는 배수), speed(초당 rad) 또는 perFrame(화면 한 장당 rad) }
    // 각도는 viewer 카메라를 세로축(THREE Y)으로 돌리는 방향: + 면 위에서 볼 때 반시계
    let orbit = null;
    let turned = 0; // orbit 일 때 지금까지 돈 각도 (THREE 세로축 기준 rad)

    function setRoom(next) {
      room = next;
      const xs = room.poly.map((p) => p[0]);
      const ys = room.poly.map((p) => p[1]);
      center = [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2];
      size = Math.hypot(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys));
      const loop = room.poly.map((p, i) => [p, room.poly[(i + 1) % room.poly.length]]);
      const total = loop.reduce((sum, [a, b]) => sum + Math.hypot(b[0] - a[0], b[1] - a[1]), 0);
      let from = 0;
      walls = loop.map(([a, b]) => {
        const len = Math.hypot(b[0] - a[0], b[1] - a[1]);
        const wall = { a, b, len, from: from / total, to: (from + len) / total };
        from += len;
        return wall;
      });
      // 점은 벽을 따라 한 바퀴 도는 차례(at 0~1)로 나타남: 영상을 찍은 순서처럼
      let seed = 7;
      const rand = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
      dots = [];
      walls.forEach((w, n) => {
        for (let i = 0; i < w.len * 62; i++) {
          const t = rand();
          const floor = rand() < 0.4;
          const x = w.a[0] + (w.b[0] - w.a[0]) * t;
          const y = w.a[1] + (w.b[1] - w.a[1]) * t;
          const z = rand() * room.h;
          if (!floor && (room.holes || []).some((o) => o[0] === n && t > o[1] && t < o[2] && z > o[3] && z < o[4])) continue;
          const k = floor ? Math.sqrt(rand()) : 1;
          dots.push({
            p: [center[0] + (x - center[0]) * k, center[1] + (y - center[1]) * k, floor ? 0 : z],
            off: [rand() - 0.5, rand() - 0.5, rand() - 0.5],
            at: w.from + (w.to - w.from) * t + (rand() - 0.5) * 0.05,
            floor,
          });
        }
      });
    }

    function frame(time) {
      if (!running) return;
      requestAnimationFrame(frame);
      if (orbit && orbit.perFrame && !still) turned += orbit.perFrame; // 화면 한 장마다 (OrbitControls autoRotate 와 같은 방식)
      if (time - last < 33) return;
      const dt = Math.min(0.1, (time - last) / 1000);
      last = time;
      now += (goal - now) * Math.min(1, dt * 1.5);
      if (!still) {
        spin += dt * 0.16;
        if (orbit && orbit.speed) turned += dt * orbit.speed;
      }
      draw(time / 1000);
    }

    // viewer 의 overview() 카메라: 방 가운데에서 (+0.35, -0.75, 높이+0.9) × 방 크기 자리, 바닥 0.5m 를 봄
    function orbitCamera(w, h) {
      const xs = room.poly.map((p) => p[0]), ys = room.poly.map((p) => p[1]);
      const ctr = [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2];
      const span = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys));
      const target = [ctr[0], ctr[1], 0.5];
      const k = orbit.pull ? orbit.pull(w / h) : 1;
      let off = [span * 0.35 * k, -span * 0.75 * k, (room.h + span * 0.9 - 0.5) * k];
      // THREE 에서 세로축(Y)으로 turned 만큼 돎 = 평면(x, y)에서 같은 각도로 반시계 (P(x,y,z) = (x, z, -y))
      const [c, s] = [Math.cos(turned), Math.sin(turned)];
      off = [off[0] * c - off[1] * s, off[0] * s + off[1] * c, off[2]];
      const eye = [target[0] + off[0], target[1] + off[1], target[2] + off[2]];
      const norm = (v) => { const l = Math.hypot(...v) || 1; return v.map((x) => x / l); };
      const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
      const f = norm(off.map((x) => -x));
      const r = norm(cross(f, [0, 0, 1]));
      const u = cross(r, f);
      const focal = h / 2 / Math.tan((orbit.fov * Math.PI) / 360);
      const view = ([x, y, z]) => {
        const d = [x - eye[0], y - eye[1], z - eye[2]];
        return [d[0] * r[0] + d[1] * r[1] + d[2] * r[2], d[0] * u[0] + d[1] * u[1] + d[2] * u[2], d[0] * f[0] + d[1] * f[1] + d[2] * f[2]];
      };
      const at = (p) => { const [a, b, z] = view(p); return [w / 2 + (a / z) * focal, h / 2 - (b / z) * focal]; };
      const mid = view([...target]).at(2);
      return { at, depth: (x, y) => mid - view([x, y, room.h / 2])[2] }; // 아래 draw 와 같게 depth < 0 이 뒤(먼 쪽)
    }

    function draw(sec) {
      const box = canvas.getBoundingClientRect();
      const ratio = Math.min(2, devicePixelRatio || 1);
      if (!box.width) return;
      if (canvas.width !== Math.round(box.width * ratio) || canvas.height !== Math.round(box.height * ratio)) {
        canvas.width = Math.round(box.width * ratio);
        canvas.height = Math.round(box.height * ratio);
      }
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.clearRect(0, 0, box.width, box.height);
      const scale = Math.min(box.width / (size * 1.12), box.height / (size * 0.62 + room.h));
      const [c, s] = [Math.cos(spin), Math.sin(spin)];
      const turn = (x, y) => [(x - center[0]) * c - (y - center[1]) * s, (x - center[0]) * s + (y - center[1]) * c];
      const cam = orbit ? orbitCamera(box.width, box.height) : null;
      const at = cam ? cam.at : ([x, y, z]) => {
        const [u, v] = turn(x, y);
        return [box.width / 2 + u * scale, box.height / 2 + (v * 0.52 - (z - room.h / 2) * 0.82) * scale];
      };
      const path = (pts) => {
        ctx.beginPath();
        pts.forEach((p, i) => ctx[i ? "lineTo" : "moveTo"](...at(p)));
      };
      const scan = Math.min(1, now / 0.6); // 점
      const line = Math.max(0, Math.min(1, (now - 0.5) / 0.3)); // 선
      const face = Math.max(0, Math.min(1, (now - 0.75) / 0.25)); // 면

      path(room.poly.map((p) => [...p, 0]));
      ctx.closePath();
      ctx.fillStyle = `rgba(224, 164, 88, ${0.1 + 0.22 * face})`;
      ctx.fill();
      ctx.setLineDash(line ? [] : [5, 6]);
      ctx.strokeStyle = "rgba(122, 90, 66, 0.45)";
      ctx.lineWidth = 1.5;
      ctx.stroke();
      ctx.setLineDash([]);

      // 벽: 뒤쪽(화면 위)부터 그림. 앞쪽 벽은 안이 보이게 옅게
      const depthOf = cam ? cam.depth : (x, y) => turn(x, y)[1];
      const order = walls.map((w) => ({ w, depth: depthOf((w.a[0] + w.b[0]) / 2, (w.a[1] + w.b[1]) / 2) })).sort((p, q) => p.depth - q.depth);
      order.forEach(({ w, depth }) => {
        const grown = Math.max(0, Math.min(1, (line - w.from * 0.6) / 0.4));
        if (!grown) return;
        const b = [w.a[0] + (w.b[0] - w.a[0]) * grown, w.a[1] + (w.b[1] - w.a[1]) * grown];
        path([[...w.a, 0], [...b, 0], [...b, room.h], [...w.a, room.h]]);
        ctx.closePath();
        if (face) {
          ctx.fillStyle = depth < 0 ? `rgba(241, 231, 216, ${0.85 * face})` : `rgba(184, 92, 56, ${0.07 * face})`;
          ctx.fill();
        }
        ctx.strokeStyle = `rgba(113, 61, 39, ${depth < 0 ? 0.85 : 0.45})`;
        ctx.lineWidth = 2;
        ctx.stroke();
        if (face) {
          (room.holes || []).filter((o) => walls[o[0]] === w).forEach((o) => {
            const on = (t, z) => [w.a[0] + (w.b[0] - w.a[0]) * t, w.a[1] + (w.b[1] - w.a[1]) * t, z];
            path([on(o[1], o[3]), on(o[2], o[3]), on(o[2], o[4]), on(o[1], o[4])]);
            ctx.closePath();
            ctx.strokeStyle = `rgba(95, 112, 82, ${0.9 * face})`;
            ctx.stroke();
          });
        }
      });

      dots.forEach((d) => {
        if (d.at > scan) return;
        const fresh = scan < 1 ? Math.max(0, 1 - (scan - d.at) / 0.12) : 0; // 방금 찍힌 점
        const loose = 0.16 * (1 - Math.min(1, now / 0.7)) + fresh * 0.3;
        const [x, y] = at([d.p[0] + d.off[0] * loose, d.p[1] + d.off[1] * loose, d.p[2] + d.off[2] * loose]);
        ctx.globalAlpha = (1 - 0.75 * face) * (0.55 + 0.45 * fresh);
        ctx.fillStyle = fresh > 0.2 ? "#e0a458" : d.floor ? "#a8876b" : "#b85c38";
        const r = fresh > 0.2 ? 3 : 2;
        ctx.fillRect(x, y, r, r);
      });
      ctx.globalAlpha = 1;

      // 찍으며 도는 사람 자리: 점이 다 찍힐 때까지
      if (scan < 1) {
        const where = now < 0.01 ? (sec * 0.05) % 1 : scan;
        const w = walls.find((x) => where <= x.to) || walls[walls.length - 1];
        const t = (where - w.from) / (w.to - w.from || 1);
        const edge = [w.a[0] + (w.b[0] - w.a[0]) * t, w.a[1] + (w.b[1] - w.a[1]) * t];
        const me = [center[0] + (edge[0] - center[0]) * 0.45, center[1] + (edge[1] - center[1]) * 0.45, 1.4];
        ctx.beginPath();
        ctx.moveTo(...at(me));
        ctx.lineTo(...at([...edge, 0.2]));
        ctx.lineTo(...at([...edge, room.h - 0.2]));
        ctx.closePath();
        ctx.fillStyle = "rgba(224, 164, 88, 0.35)";
        ctx.fill();
        ctx.beginPath();
        ctx.arc(...at(me), 7, 0, 7);
        ctx.fillStyle = "#b85c38";
        ctx.fill();
      }
    }

    setRoom(ROOM);
    return {
      set(value) { goal = value; },
      // 실제 방 모양을 알게 되면. 바로 다시 그림 (곧 stop 해도 새 모양이 남게)
      room(next) { setRoom(next); draw(performance.now() / 1000); },
      start() {
        if (running) return;
        running = true;
        last = performance.now();
        requestAnimationFrame(frame);
      },
      stop() { running = false; },
      reset() { goal = now = 0; turned = 0; setRoom(ROOM); },
      orbit(opts) { orbit = opts; turned = 0; }, // viewer 카메라와 맞춰 그리기 (위 orbitCamera)
      turned: () => turned, // 3D 로 넘길 때 viewer 카메라도 이만큼 돌림
    };
  }

  // viewer 장면(spec)의 방 모양 → 그림의 방 (문 자리 포함). 홈·진행 화면이 같이 씀
  function roomOf(spec) {
    const poly = spec.room.polygon;
    const holes = [];
    (spec.openings || []).forEach((o) => {
      const w = (spec.walls || []).find((x) => x.id === o.wall);
      if (!w) return;
      const same = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]) < 0.05;
      poly.forEach((a, i) => {
        const b = poly[(i + 1) % poly.length];
        const len = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
        let t0 = (o.offset - o.w / 2) / len, t1 = (o.offset + o.w / 2) / len;
        if (same(a, w.p2) && same(b, w.p1)) [t0, t1] = [1 - t1, 1 - t0];
        else if (!(same(a, w.p1) && same(b, w.p2))) return;
        holes.push([i, Math.max(0, t0), Math.min(1, t1), o.sill || 0, o.h || 2.1]);
      });
    });
    return { poly, h: spec.room.h, holes };
  }

  window.Build3d = { create, roomOf };
})();
