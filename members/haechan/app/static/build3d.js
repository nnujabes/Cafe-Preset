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
      if (time - last < 33) return;
      const dt = Math.min(0.1, (time - last) / 1000);
      last = time;
      now += (goal - now) * Math.min(1, dt * 1.5);
      if (!still) spin += dt * 0.16;
      draw(time / 1000);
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
      const at = ([x, y, z]) => {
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
      const order = walls.map((w) => ({ w, depth: turn((w.a[0] + w.b[0]) / 2, (w.a[1] + w.b[1]) / 2)[1] })).sort((p, q) => p.depth - q.depth);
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
      room: setRoom, // 실제 방 모양을 알게 되면 (3D 보기를 못 쓰는 PC)
      start() {
        if (running) return;
        running = true;
        last = performance.now();
        requestAnimationFrame(frame);
      },
      stop() { running = false; },
      reset() { goal = now = 0; setRoom(ROOM); },
    };
  }

  window.Build3d = { create };
})();
