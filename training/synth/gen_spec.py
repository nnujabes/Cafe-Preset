"""합성 상가 설계도 만들기: seed → spec JSON (모든 정답의 기준)

좌표: y=0 = 주 출입구 벽(도로 쪽), +y 안쪽, +x 입구에서 본 오른쪽, z 위, 단위 m
벽은 방 안쪽 면 기준 (x∈[0,W], y∈[0,D]), 두께는 바깥쪽으로.

사용: python gen_spec.py <seed> <출력.json>
"""
import json
import math
import sys

import numpy as np

FPS = 15


def pick(rng, items, probs):
    return items[rng.choice(len(items), p=np.array(probs) / sum(probs))]


def overlap(a, b, pad=0.0):
    """축 정렬 사각형 (x0, y0, x1, y1) 겹침"""
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def rect(cx, cy, w, d, rot):
    if rot % 180 == 90:
        w, d = d, w
    return (cx - w / 2, cy - d / 2, cx + w / 2, cy + d / 2)


# v1.2 --real-mats: 해찬 실사 사진 라벨 분포(12.03, train+valid)에 맞춘 재질 비율. 벽의 유리는 유리 전면으로 따로 다룸
REAL_MAT_WEIGHTS = {
    "floor": [81, 121, 87, 88, 55],    # decotile, tile, wood, epoxy, concrete
    "wall": [194, 87, 85, 61, 23],     # paint, gypsum, brick, wood, tile
    "ceiling": [23, 131, 61, 67],      # exposed, gypsum, tex, wood
}
USE_REAL_MATS = False
# v2.1 --partitions (12.07): 방 안에 따로 선 가벽 1~2개 (카메라가 양쪽 면·끝을 다 보게 경로 안쪽에만). 정답 라벨에 Wall로 들어감
USE_PARTITIONS = False


def make_spec(seed):
    rng = np.random.default_rng(seed)
    split = "train" if seed < 10000 else ("val" if seed < 20000 else "test")
    W = float(np.round(rng.uniform(4, 12 if split == "test" else 10), 2))
    D = float(np.round(rng.uniform(6, 20), 2))
    H = float(np.round(rng.uniform(2.7, 4.0), 2))
    T = 0.2  # 벽 두께

    mats = {
        "floor": pick(rng, ["floor_decotile", "floor_tile", "floor_wood", "floor_epoxy", "floor_concrete"],
                      REAL_MAT_WEIGHTS["floor"] if USE_REAL_MATS else [30, 25, 20, 15, 10]),
        "wall": pick(rng, ["wall_paint", "wall_gypsum", "wall_brick", "wall_wood", "wall_tile"],
                     REAL_MAT_WEIGHTS["wall"] if USE_REAL_MATS else [45, 15, 15, 10, 10]),
        "ceiling": pick(rng, ["ceiling_exposed", "ceiling_gypsum", "ceiling_tex", "ceiling_wood"],
                        REAL_MAT_WEIGHTS["ceiling"] if USE_REAL_MATS else [30, 35, 25, 10]),
    }
    palette = [[0.92, 0.91, 0.88], [0.85, 0.80, 0.72], [0.62, 0.64, 0.66], [0.25, 0.28, 0.30], [0.55, 0.62, 0.55], [0.80, 0.70, 0.60]]
    colors = {k: palette[rng.integers(len(palette))] for k in ("wall", "floor", "ceiling")}

    walls = [
        {"id": "wall_0", "p1": [0, 0], "p2": [W, 0], "h": H, "thickness": T, "neighbor": "street"},
        {"id": "wall_1", "p1": [W, 0], "p2": [W, D], "h": H, "thickness": T, "neighbor": "unit"},
        {"id": "wall_2", "p1": [W, D], "p2": [0, D], "h": H, "thickness": T, "neighbor": "unit"},
        {"id": "wall_3", "p1": [0, D], "p2": [0, 0], "h": H, "thickness": T, "neighbor": "unit"},
    ]
    openings = []

    # 유리 전면 (도로 쪽 벽 폭의 50~100%) + 그 안의 입구 문
    gw = float(np.round(W * rng.uniform(0.5, 1.0) - 0.2, 2))
    gw = max(gw, 1.6)
    gx = float(np.round(rng.uniform(gw / 2 + 0.1, W - gw / 2 - 0.1), 2)) if W - gw > 0.2 else W / 2
    gh = float(np.round(min(rng.uniform(2.2, 3.0), H - 0.15), 2))
    gsill = float(np.round(rng.uniform(0.0, 0.3), 2))
    openings.append({"id": "glass_front_0", "type": "glass_front", "wall": "wall_0", "offset": gx, "w": gw, "h": gh - gsill, "sill": gsill})
    dw = float(np.round(rng.uniform(0.9, 1.8), 2))
    double = bool(rng.random() < 0.3 and dw >= 1.4)
    dx = float(np.round(rng.uniform(gx - gw / 2 + dw / 2 + 0.1, gx + gw / 2 - dw / 2 - 0.1), 2)) if gw > dw + 0.3 else gx
    dh = float(np.round(min(rng.uniform(2.1, 2.4), gh - 0.05), 2))
    openings.append({"id": "door_0", "type": "door", "wall": "wall_0", "offset": dx, "w": dw, "h": dh, "sill": 0.0,
                     "is_entrance": True, "glazed": True, "double": double})

    # 안쪽 문 0~2개 (안쪽 벽·옆벽), 창 0~2개 (옆벽 30%)
    def wall_len(wid):
        w = next(x for x in walls if x["id"] == wid)
        return math.dist(w["p1"], w["p2"])

    used = {"wall_1": [], "wall_2": [], "wall_3": []}

    def free_slot(wid, w, margin=0.6):
        L = wall_len(wid)
        for _ in range(30):
            c = float(np.round(rng.uniform(w / 2 + margin, L - w / 2 - margin), 2)) if L > w + 2 * margin else None
            if c is None:
                return None
            if all(abs(c - c2) > (w + w2) / 2 + 0.4 for c2, w2 in used[wid]):
                used[wid].append((c, w))
                return c
        return None

    n_in = int(rng.choice([0, 1, 2], p=[0.3, 0.5, 0.2]))
    for i in range(n_in):
        wid = pick(rng, ["wall_2", "wall_1", "wall_3"], [60, 20, 20])
        w = float(np.round(rng.uniform(0.8, 0.9), 2))
        c = free_slot(wid, w)
        if c is not None:
            openings.append({"id": f"door_{len([o for o in openings if o['type'] == 'door'])}", "type": "door", "wall": wid,
                             "offset": c, "w": w, "h": 2.1, "sill": 0.0, "is_entrance": False, "glazed": False, "double": False})
    if rng.random() < 0.3:
        for i in range(int(rng.integers(1, 3))):
            wid = pick(rng, ["wall_1", "wall_3"], [50, 50])
            w = float(np.round(rng.uniform(1.0, 2.0), 2))
            c = free_slot(wid, w)
            if c is not None:
                hh = float(np.round(rng.uniform(1.0, 1.5), 2))
                openings.append({"id": f"window_{len([o for o in openings if o['type'] == 'window'])}", "type": "window",
                                 "wall": wid, "offset": c, "w": w, "h": min(hh, H - 1.2), "sill": 0.9})

    furnished = bool(rng.random() < 0.5)
    has_counter = furnished or rng.random() < 0.5

    # 카메라 경로 간격(벽에서): 기본 1.2~1.5m. 카운터가 있는 벽은 카운터 앞으로
    base_off = float(np.round(rng.uniform(1.2, 1.5), 2))
    offs = {"wall_0": base_off, "wall_1": base_off, "wall_2": base_off, "wall_3": base_off}
    objects = []
    counters = []
    cnt = {}

    def add(typ, model, cx, cy, size, rot, z0=0.0):
        n = cnt.get(typ, 0)
        cnt[typ] = n + 1
        objects.append({"id": f"{typ}_{n}", "type": typ, "model": model, "center": [round(cx, 3), round(cy, 3), round(z0 + size[2] / 2, 3)],
                        "size": [round(s, 3) for s in size], "rot_z": rot})
        return objects[-1]

    if has_counter:
        side = pick(rng, ["wall_2", "wall_1", "wall_3"], [60, 20, 20])
        L = wall_len(side)
        clen = float(np.round(min(rng.uniform(2.0, 5.0), L - 2.0), 2))
        gap = 1.0  # 카운터 뒤 작업 공간
        model = pick(rng, ["counter_wood_1", "counter_stone_1"], [50, 50])
        show = rng.random() < 0.6 and L - clen > 3.4
        # v1.1: 옆벽 카운터·쇼케이스는 앞벽(입구)에서 2m 이상 (입구 앞을 막지 않게)
        lo, hi = clen / 2 + 0.6, L - clen / 2 - (1.9 if show else 0.6)
        if side == "wall_1":
            lo = clen / 2 + 2.0
        elif side == "wall_3":
            hi = L - clen / 2 - (1.3 if show else 0.0) - 2.0
        if clen >= 1.5 and lo <= hi:
            c = float(np.round(rng.uniform(lo, hi), 2))
            if side == "wall_2":
                cx, cy, rot = W - c, D - gap - 0.35, 180
            elif side == "wall_1":
                cx, cy, rot = W - gap - 0.35, c, 90
            else:
                cx, cy, rot = gap + 0.35, D - c, 270
            o = add("counter", model, cx, cy, [clen, 0.7, 1.0], rot)
            counters.append(rect(cx, cy, clen, 0.7, rot))
            if show:
                s = c + clen / 2 + 0.7
                if side == "wall_2":
                    sx, sy = W - s, cy
                elif side == "wall_1":
                    sx, sy = cx, s
                else:
                    sx, sy = cx, D - s
                add("showcase", "showcase_glass_1", sx, sy, [1.2, 0.7, 1.3], rot)
                counters.append(rect(sx, sy, 1.2, 0.7, rot))
            offs[side] = gap + 0.7 + 0.7

    # 기둥: 카메라 경로 안쪽에만 (경로와 겹치지 않게)
    columns = []
    inner = (offs["wall_3"] + 0.6, offs["wall_0"] + 0.6, W - offs["wall_1"] - 0.6, D - offs["wall_2"] - 0.6)
    ncol = int(rng.choice([0, 1, 2, 3], p=[0.4, 0.35, 0.2, 0.05]))
    for i in range(ncol):
        s = float(np.round(rng.uniform(0.4, 0.8), 2))
        for _ in range(30):
            if inner[2] - inner[0] < s or inner[3] - inner[1] < s:
                break
            cx = float(np.round(rng.uniform(inner[0] + s / 2, inner[2] - s / 2), 2))
            cy = float(np.round(rng.uniform(inner[1] + s / 2, inner[3] - s / 2), 2))
            r = rect(cx, cy, s, s, 0)
            if all(not overlap(r, rect(c["center"][0], c["center"][1], c["size"][0], c["size"][1], 0), 1.5) for c in columns) \
                    and all(not overlap(r, cr, 0.9) for cr in counters):
                columns.append({"id": f"column_{len(columns)}", "center": [cx, cy], "size": [s, s], "h": H,
                                "round": bool(rng.random() < 0.2)})
                break

    blocked = [rect(c["center"][0], c["center"][1], c["size"][0], c["size"][1], 0) for c in columns] + counters
    door_clear = (dx - dw / 2 - 0.3, 0, dx + dw / 2 + 0.3, 1.2)

    def free(r, pad=0.45):
        return all(not overlap(r, b, pad) for b in blocked) and not overlap(r, door_clear, 0.0)

    if furnished:
        chair_m = pick(rng, ["chair_wood_1", "chair_metal_1"], [50, 50])
        # 창가 바 테이블 (40%): 유리 전면 안쪽, 문 앞 제외
        if rng.random() < 0.4:
            for x0, x1 in [(gx - gw / 2 + 0.1, dx - dw / 2 - 0.4), (dx + dw / 2 + 0.4, gx + gw / 2 - 0.1)]:
                L = x1 - x0
                if L >= 1.6:
                    n = int(L // 1.6)
                    for k in range(n):
                        cx = x0 + 0.8 + k * 1.6
                        r = rect(cx, 0.25, 1.6, 0.45, 0)
                        if free(r, 0.0):
                            add("table", "table_bar_1", cx, 0.25, [1.6, 0.45, 1.05], 0)
                            blocked.append(r)
                            for sx in (cx - 0.4, cx + 0.4):
                                add("chair", "chair_stool_1", sx, 0.7, [0.4, 0.4, 0.75], 0)
        # 옆벽 벤치 (50%)
        if rng.random() < 0.5:
            wid = pick(rng, ["wall_1", "wall_3"], [50, 50])
            L = D - offs["wall_0"] - offs["wall_2"] - 1.0
            blen = float(np.round(min(2.0 * int(rng.integers(1, 3)), L), 2))
            if blen >= 1.5:
                cy = offs["wall_0"] + 0.5 + blen / 2
                cx, rot = (W - 0.25, 90) if wid == "wall_1" else (0.25, 270)
                r = rect(cx, cy, blen, 0.5, rot)
                ok = all(not (o["wall"] == wid and abs((o["offset"] if wid == "wall_1" else D - o["offset"]) - cy) < (blen + o["w"]) / 2)
                         for o in openings)
                if ok and free(r, 0.0):
                    add("sofa", "sofa_bench_1", cx, cy, [blen, 0.5, 0.45], rot)
                    blocked.append(r)
        # 안쪽 영역 격자 테이블 세트
        x0, y0, x1, y1 = inner
        sets = [("table", "table_square_1", [0.7, 0.7, 0.72], 2), ("table", "table_rect_1", [1.2, 0.7, 0.72], 4),
                ("table", "table_round_1", [0.6, 0.6, 0.72], 2)]
        cell_w, cell_d = 2.2, 2.7
        nx, ny = int((x1 - x0) // cell_w), int((y1 - y0) // cell_d)
        for i in range(nx):
            for j in range(ny):
                if rng.random() < 0.15:
                    continue
                _, model, size, nch = sets[rng.integers(len(sets))]
                cx = x0 + (i + 0.5) * cell_w + rng.uniform(-0.15, 0.15)
                cy = y0 + (j + 0.5) * cell_d + rng.uniform(-0.15, 0.15)
                rot = int(rng.choice([0, 90]))
                sofa = rng.random() < 0.12  # 소파 세트
                # v1.1: 소파(폭 최대 1.8m)가 테이블보다 넓어서 소파 세트는 소파 폭으로 검사
                foot = rect(cx, cy, max(size[0], 1.8) if sofa else size[0], size[1] + 1.1 + (0.4 if sofa else 0), rot)
                if not free(foot):
                    continue
                if sofa:
                    sm = pick(rng, ["sofa_fabric_1", "sofa_leather_1"], [50, 50])
                    add("table", model, cx, cy, size, rot)
                    oy = size[1] / 2 + 0.5
                    sx, sy = (cx, cy - oy) if rot == 0 else (cx - oy, cy)
                    add("sofa", sm, sx, sy, [1.6 if sm == "sofa_fabric_1" else 1.8, 0.85 if sm == "sofa_fabric_1" else 0.9, 0.8], rot)
                else:
                    add("table", model, cx, cy, size, rot)
                    oy = size[1] / 2 + 0.3
                    per = 1 if nch == 2 else 2
                    for sgn in (-1, 1):
                        for k in range(per):
                            ox = 0 if per == 1 else (k - 0.5) * 0.6
                            if rot == 0:
                                px, py, cr = cx + ox, cy + sgn * oy, (0 if sgn < 0 else 180)
                            else:
                                px, py, cr = cx + sgn * oy, cy + ox, (270 if sgn < 0 else 90)
                            add("chair", chair_m, px, py, [0.45, 0.5, 0.8], cr)
                blocked.append(foot)
        # 수납장 (40%): 안쪽 벽 가장자리
        if rng.random() < 0.4:
            m = pick(rng, ["storage_shelf_1", "storage_cabinet_1"], [50, 50])
            sz = [1.0, 0.35, 1.8] if m == "storage_shelf_1" else [1.2, 0.45, 0.9]
            cx, cy = 0.2 + sz[0] / 2 + 0.1, D - 0.2 - sz[1] / 2
            r = rect(cx, cy, sz[0], sz[1], 180)
            ok = all(not (o["wall"] == "wall_2" and abs((W - o["offset"]) - cx) < (sz[0] + o["w"]) / 2 + 0.2) for o in openings)
            if ok and free(r, 0.1):
                add("storage", m, cx, cy, sz, 180)

    # 부착물
    fixtures = []

    def fx(typ, x, y, z):
        n = len([f for f in fixtures if f["type"] == typ])
        fixtures.append({"id": f"{typ}_{n}", "type": typ, "pos": [round(x, 3), round(y, 3), round(z, 3)]})

    sp = rng.uniform(2.0, 3.0)
    for x in np.arange(sp / 2, W, sp):
        for y in np.arange(sp / 2, D, sp):
            fx("sprinkler", x, y, H - 0.05)
    for k in range(max(1, int(W * D / rng.uniform(30, 50)))):
        fx("detector", rng.uniform(1, W - 1), rng.uniform(1, D - 1), H - 0.02)
    fx("extinguisher", min(dx + dw / 2 + 0.4, W - 0.2), 0.15, 0.25)
    if counters and rng.random() < 0.5:
        c = next(o for o in objects if o["type"] == "counter")
        fx("extinguisher", c["center"][0] + 0.5, c["center"][1] + 0.6, 0.25)
    fx("exit_sign", dx, 0.05, min(dh + 0.2, H - 0.2))
    for o in openings:
        if o["type"] == "door" and not o["is_entrance"] and rng.random() < 0.5:
            w = next(x for x in walls if x["id"] == o["wall"])
            p1, p2 = np.array(w["p1"]), np.array(w["p2"])
            u = (p2 - p1) / np.linalg.norm(p2 - p1)
            p = p1 + u * o["offset"] + np.array([-u[1], u[0]]) * 0.05
            fx("exit_sign", p[0], p[1], 2.35)
    for k in range(int(rng.integers(2, 5))):
        fx("speaker", rng.uniform(1, W - 1), rng.uniform(1.5, D - 1.5), H - 0.02)
    for k in range(int(rng.integers(1, 3))):
        fx("aircon", rng.uniform(1.2, W - 1.2), rng.uniform(1.5, D - 1.5), H - 0.05)
    for k in range(int(rng.integers(1, 4))):
        fx("vent", rng.uniform(0.8, W - 0.8), rng.uniform(1, D - 1), H - 0.01)

    lights = {"kind": pick(rng, ["downlight", "pendant", "rail"], [50, 30, 20]), "kelvin": int(rng.uniform(2700, 5000)),
              "scale": float(np.round(rng.uniform(0.5, 1.5), 2)),
              "sky": pick(rng, ["day", "cloudy", "evening"], [50, 30, 20])}

    spec = {"store_id": f"synth_{seed:05d}", "seed": int(seed), "split": split, "furnished": furnished,
            "room": {"w": W, "d": D, "h": H}, "materials": mats, "colors": colors,
            "walls": walls, "openings": openings, "columns": columns, "objects": objects, "fixtures": fixtures,
            "lights": lights}
    spec["camera"] = camera_path(rng, spec, offs, dx)
    return spec


def camera_path(rng, spec, offs, door_x):
    """입구 → 벽에서 일정 간격으로 둘레 한 바퀴 → 입구 근처. 프레임별 위치·회전(도)"""
    W, D, H = spec["room"]["w"], spec["room"]["d"], spec["room"]["h"]
    o0, o1, o2, o3 = offs["wall_0"], offs["wall_1"], offs["wall_2"], offs["wall_3"]
    # v1.1: 문이 구석에 있어도 출발·도착은 옆벽 경로 안쪽 (카운터를 뚫지 않게)
    sx = float(np.clip(door_x, o3 + 0.3, W - o1 - 0.3)) if W - o1 - o3 > 0.6 else W / 2
    pts = [(sx, o0), (W - o1, o0), (W - o1, D - o2), (o3, D - o2), (o3, o0), (max(o3, sx - 0.3), o0)]
    pts = np.array(pts, float)
    frames = _walk(rng, pts, lambda xy: (W / 2, D / 2, min(W, D)))
    return {"fps": FPS, "hfov_deg": 70.0, "width": 640, "height": 480, "offsets": offs, "frames": frames}


def _walk(rng, pts, center_fn):
    """꺾은선 pts를 따라 걷는 프레임들. center_fn(xy) → (중심 x, 중심 y, 그 공간의 짧은 변) — 바라볼 "중심" (v1.1: 방 중심)"""
    # 모서리를 둥글게: 촘촘히 나눈 뒤 이동 평균
    seg = []
    for a, b in zip(pts[:-1], pts[1:]):
        n = max(2, int(np.linalg.norm(b - a) / 0.05))
        seg.append(np.linspace(a, b, n, endpoint=False))
    poly = np.vstack(seg + [pts[-1:]])
    k = 15
    pad = np.vstack([np.repeat(poly[:1], k, 0), poly, np.repeat(poly[-1:], k, 0)])
    poly = np.array([pad[i:i + 2 * k + 1].mean(0) for i in range(len(poly))])
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(poly, axis=0), axis=1))]
    L = s[-1]
    speed = rng.uniform(0.4, 0.8)
    dur = float(np.clip(L / speed, 20, 40))
    nf = int(dur * FPS)
    # 멈춤 1~2번 (각 1초)
    t = np.linspace(0, 1, nf)
    stops = rng.uniform(0.15, 0.85, int(rng.integers(1, 3)))
    w = np.ones(nf)
    for st in stops:
        w[np.abs(t - st) < 0.5 / dur] = 0.05
    prog = np.cumsum(w)
    prog = (prog - prog[0]) / (prog[-1] - prog[0]) * L
    xy = np.c_[np.interp(prog, s, poly[:, 0]), np.interp(prog, s, poly[:, 1])]
    tang = np.gradient(xy, axis=0)
    yaw = np.degrees(np.arctan2(tang[:, 1], tang[:, 0]))
    yaw = np.degrees(np.unwrap(np.radians(yaw)))

    def smooth_noise(n, amp, corr):
        x = rng.normal(0, 1, n + corr * 4)
        ker = np.hanning(corr * 2 + 1)
        y = np.convolve(x, ker / ker.sum(), "same")[corr * 2: corr * 2 + n]
        return y / (np.abs(y).max() + 1e-9) * amp

    # v1: 진행 방향+40°와 방 중심 방향의 중간을 봄 → 옆벽 정면 대신 방 안쪽 (12.02 복원 시험: 흰 벽만 보면 추적이 끊김)
    base = np.radians(yaw + 40)
    cx, cy, mn = center_fn(xy)
    to_c = np.arctan2(cy - xy[:, 1], cx - xy[:, 0])
    # v1.1: 경로가 방 중심 가까이 지나면 중심 방향이 확 뒤집힘 → 중심에서 가까울수록 중심 방향 비중을 줄임
    dist_c = np.hypot(cx - xy[:, 0], cy - xy[:, 1])
    wc = np.clip((dist_c - 0.5) / np.maximum(1.0, 0.5 * mn), 0, 1)
    yaw = np.degrees(np.unwrap(np.arctan2(np.sin(base) + wc * np.sin(to_c), np.cos(base) + wc * np.cos(to_c))))
    # 모퉁이에서 천천히 돌기: 2초 이동 평균 (초당 약 35° 이하)
    k = FPS
    padded = np.r_[np.repeat(yaw[:1], k), yaw, np.repeat(yaw[-1:], k)]
    yaw = np.convolve(padded, np.ones(2 * k + 1) / (2 * k + 1), "valid")
    # v1.1: 그래도 빠른 곳은 초당 25°로 자름 (흔들림 더해도 45° 이하) (앞뒤로 한 번씩)
    lim = 25.0 / FPS
    for order in (range(1, nf), range(nf - 2, -1, -1)):
        for i in order:
            j = i - 1 if order.step == 1 else i + 1
            yaw[i] = yaw[j] + np.clip(yaw[i] - yaw[j], -lim, lim)
    yaw = yaw + smooth_noise(nf, 8, 20)
    h0 = rng.uniform(1.4, 1.6)
    z = h0 + smooth_noise(nf, 0.02, 4)
    pitch = -5 + smooth_noise(nf, 5, 10)
    # 천장 한 번 올려다보기 (2초)
    tl = int(rng.uniform(0.3, 0.7) * nf)
    up = np.zeros(nf)
    m = int(FPS * 2)
    up[tl:tl + m] = np.sin(np.linspace(0, np.pi, len(up[tl:tl + m]))) * 50
    pitch = pitch + up
    roll = smooth_noise(nf, 2, 6)
    exposure = smooth_noise(nf, 0.3, 8)
    return [{"f": i, "pos": [round(float(xy[i, 0]), 4), round(float(xy[i, 1]), 4), round(float(z[i]), 4)],
             "yaw": round(float(yaw[i]), 3), "pitch": round(float(pitch[i]), 3), "roll": round(float(roll[i]), 3),
             "exposure": round(float(exposure[i]), 3)} for i in range(nf)]


# =====================================================================================================
# v2 (12.03): 구조 다양화 — ㄱ자 평면, 모서리 상가(옆벽도 도로), 입구 위치, 옆·뒷벽 창, 벽 기둥.  --v2 로만 켬
# 평면은 축 정렬 다각형(반시계). walls[i] = polygon[i] → polygon[i+1], 방은 벽 진행 방향의 왼쪽
# =====================================================================================================
def offset_poly(poly, offs):
    """직교 다각형의 변 i를 안쪽으로 offs[i]만큼 옮긴 다각형 (음수면 바깥). 꼭짓점 i = 변 i-1, i 의 교점"""
    poly = np.asarray(poly, float)
    n = len(poly)
    lines = []
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        u = (b - a) / np.linalg.norm(b - a)
        lines.append((a + np.array([-u[1], u[0]]) * offs[i], u))
    out = []
    for i in range(n):
        (p, u), (q, v) = lines[i - 1], lines[i]
        s = np.linalg.solve(np.array([[u[0], -v[0]], [u[1], -v[1]]]), q - p)[0]
        out.append(p + s * u)
    return np.array(out)


def inset_ok(poly, ins, minlen=0.6):
    """안쪽 다각형의 각 변이 원래 변과 같은 방향이고 minlen 이상이면 정상 (팔이 좁아 뒤집히지 않음)"""
    poly = np.asarray(poly, float)
    n = len(poly)
    for i in range(n):
        u = poly[(i + 1) % n] - poly[i]
        u = u / np.linalg.norm(u)
        if np.dot(ins[(i + 1) % n] - ins[i], u) < minlen - 1e-6:
            return False
    return True


def in_poly(P, poly):
    P = np.atleast_2d(np.asarray(P, float))
    poly = np.asarray(poly, float)
    x, y = P[:, 0], P[:, 1]
    inside = np.zeros(len(P), bool)
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % len(poly)]
        if y1 == y2:
            continue
        cond = (y1 > y) != (y2 > y)
        inside ^= cond & (x < x1 + (y - y1) * (x2 - x1) / (y2 - y1))
    return inside


def dist_boundary(P, poly):
    P = np.atleast_2d(np.asarray(P, float))
    poly = np.asarray(poly, float)
    d = np.full(len(P), np.inf)
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        ab = b - a
        t = np.clip((P - a) @ ab / (ab @ ab), 0, 1)
        d = np.minimum(d, np.linalg.norm(P - (a + t[:, None] * ab), axis=1))
    return d


def rect_in_poly(r, poly, tol=1e-6):
    """축 정렬 사각형이 직교 다각형 안(경계 포함)에 있는지: 네 꼭짓점이 안이고, 다각형 꼭짓점이 사각형 속으로 파고들지 않음"""
    x0, y0, x1, y1 = r
    C = np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]])
    if not (in_poly(C, poly) | (dist_boundary(C, poly) < tol)).all():
        return False
    return not any(x0 + tol < vx < x1 - tol and y0 + tol < vy < y1 - tol for vx, vy in np.asarray(poly, float))


def box_dist(a, b):
    """축 정렬 사각형(선분 포함) 사이 거리"""
    dx = max(0.0, a[0] - b[2], b[0] - a[2])
    dy = max(0.0, a[1] - b[3], b[1] - a[3])
    return math.hypot(dx, dy)


def make_spec_v2(seed):
    rng = np.random.default_rng(seed)
    split = "train" if seed < 10000 else ("val" if seed < 20000 else "test")
    Wmax = 12 if split == "test" else 10
    W = float(np.round(rng.uniform(4, Wmax), 2))
    D = float(np.round(rng.uniform(6, 20), 2))
    H = float(np.round(rng.uniform(2.7, 4.0), 2))
    T = 0.2
    mats = {
        "floor": pick(rng, ["floor_decotile", "floor_tile", "floor_wood", "floor_epoxy", "floor_concrete"],
                      REAL_MAT_WEIGHTS["floor"] if USE_REAL_MATS else [30, 25, 20, 15, 10]),
        "wall": pick(rng, ["wall_paint", "wall_gypsum", "wall_brick", "wall_wood", "wall_tile"],
                     REAL_MAT_WEIGHTS["wall"] if USE_REAL_MATS else [45, 15, 15, 10, 10]),
        "ceiling": pick(rng, ["ceiling_exposed", "ceiling_gypsum", "ceiling_tex", "ceiling_wood"],
                        REAL_MAT_WEIGHTS["ceiling"] if USE_REAL_MATS else [30, 35, 25, 10]),
    }
    palette = [[0.92, 0.91, 0.88], [0.85, 0.80, 0.72], [0.62, 0.64, 0.66], [0.25, 0.28, 0.30], [0.55, 0.62, 0.55], [0.80, 0.70, 0.60]]
    colors = {k: palette[rng.integers(len(palette))] for k in ("wall", "floor", "ceiling")}

    # ---- 평면: 직사각형 65% / ㄱ자 35% (뒤쪽 왼·오른 모서리를 잘라냄, 앞벽은 곧게)
    plan = "L" if rng.random() < 0.35 else "rect"
    corner = bool(rng.random() < 0.25)
    street_side = pick(rng, ["right", "left"], [50, 50]) if corner else None
    cut = None
    if plan == "L":
        while W * 0.7 < 3.0:  # 남는 팔 3m 이상이 되게 (폭 4.29m 미만이면 다시 뽑음)
            W = float(np.round(rng.uniform(4, Wmax), 2))
        # 모서리 상가는 도로 쪽 옆벽을 곧게 두고 반대쪽을 자름
        side = ("left" if street_side == "right" else "right") if corner else pick(rng, ["right", "left"], [50, 50])
        cw = float(np.round(rng.uniform(0.3 * W, min(0.5 * W, W - 3.0)), 2))
        cd = float(np.round(rng.uniform(0.3 * D, min(0.5 * D, D - 3.0)), 2))
        cut = {"side": side, "w": cw, "d": cd}
        if side == "right":
            poly = [(0, 0), (W, 0), (W, D - cd), (W - cw, D - cd), (W - cw, D), (0, D)]
            legs = [(0, 0, W, D - cd), (0, 0, W - cw, D)]
        else:
            poly = [(0, 0), (W, 0), (W, D), (cw, D), (cw, D - cd), (0, D - cd)]
            legs = [(0, 0, W, D - cd), (cw, 0, W, D)]
    else:
        poly = [(0, 0), (W, 0), (W, D), (0, D)]
        legs = [(0, 0, W, D)]
    poly = [[round(float(x), 2), round(float(y), 2)] for x, y in poly]
    PA = np.array(poly, float)
    n = len(poly)
    side_i = (1 if street_side == "right" else n - 1) if corner else None
    walls = [{"id": f"wall_{i}", "p1": list(poly[i]), "p2": list(poly[(i + 1) % n]), "h": H, "thickness": T,
              "neighbor": "street" if i in (0, side_i) else "unit"} for i in range(n)]
    street = [i for i in range(n) if walls[i]["neighbor"] == "street"]
    nonst = [i for i in range(n) if i not in street]

    def wgeo(i):
        a, b = np.array(walls[i]["p1"], float), np.array(walls[i]["p2"], float)
        L = float(np.linalg.norm(b - a))
        u = (b - a) / L
        return a, u, np.array([-u[1], u[0]]), L

    def wrect(i, s0, s1, d0, d1):
        """벽 i 를 따라 s0~s1, 안쪽으로 d0~d1 인 축 정렬 사각형"""
        a, u, nin, _ = wgeo(i)
        P = [a + u * s + nin * d for s in (s0, s1) for d in (d0, d1)]
        return (min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P))

    def wang(i):
        u = wgeo(i)[1]
        return int(round(math.degrees(math.atan2(u[1], u[0])))) % 360

    def from_front(i, dist):
        """옆벽 i 에서 앞 모서리(y=0)부터 dist 떨어진 곳의 offset"""
        return dist if i == 1 else wgeo(i)[3] - dist

    def widx(o):
        return int(o["wall"].split("_")[1])

    # ---- 유리 전면·입구
    openings = []
    used = {i: [] for i in range(n)}
    gh = float(np.round(min(rng.uniform(2.2, 3.0), H - 0.15), 2))
    gsill = float(np.round(rng.uniform(0.0, 0.3), 2))
    dw = float(np.round(rng.uniform(0.9, 1.8), 2))
    double = bool(rng.random() < 0.3 and dw >= 1.4)
    dh = float(np.round(min(rng.uniform(2.1, 2.4), gh - 0.05), 2))
    ent_wall, ent_c, zone = 0, None, None
    side_glass = None
    if corner:
        Ls = wgeo(side_i)[3]
        g_end = float(np.round(Ls * rng.uniform(0.4, 0.8), 2))  # 앞 모서리에서 옆 유리 끝까지
        sgw = round(g_end - 0.1, 2)
        side_glass = (round(from_front(side_i, 0.1 + sgw / 2), 3), sgw)
        if rng.random() < 0.4:  # 옆 도로벽 앞쪽(앞벽에서 1~3m)에 입구
            lo, hi = max(1.0, dw / 2 + 0.5), min(3.0, g_end - dw / 2 - 0.1)
            if lo <= hi:
                ent_wall, ent_c, zone = side_i, round(from_front(side_i, float(np.round(rng.uniform(lo, hi), 2))), 3), "side"
    if ent_wall == 0:  # 앞벽 왼쪽·가운데·오른쪽 고르게, 모서리에서 0.5m 이상
        a, b = dw / 2 + 0.5, W - dw / 2 - 0.5
        z = int(rng.integers(3))
        lo, hi = max(a, W * z / 3), min(b, W * (z + 1) / 3)
        ent_c = float(np.round(rng.uniform(lo, hi), 2)) if lo <= hi else float(np.round(np.clip(W * (z + 0.5) / 3, a, b), 2))
        zone = ["left", "center", "right"][z]
    gw = float(np.round(W * rng.uniform(0.5, 1.0) - 0.2, 2))
    gw = min(max(gw, 1.6, dw + 0.4 if ent_wall == 0 else 0.0), round(W - 0.2, 2))
    lo, hi = gw / 2 + 0.1, W - gw / 2 - 0.1
    if ent_wall == 0:
        lo, hi = max(lo, ent_c + dw / 2 + 0.1 - gw / 2), min(hi, ent_c - dw / 2 - 0.1 + gw / 2)
    gx = float(np.round(rng.uniform(lo, hi), 2)) if hi > lo else round((lo + hi) / 2, 3)
    openings.append({"id": "glass_front_0", "type": "glass_front", "wall": "wall_0", "offset": gx, "w": gw,
                     "h": round(gh - gsill, 2), "sill": gsill})
    used[0].append((gx, gw))
    if side_glass:
        openings.append({"id": "glass_front_1", "type": "glass_front", "wall": f"wall_{side_i}", "offset": side_glass[0],
                         "w": side_glass[1], "h": round(gh - gsill, 2), "sill": gsill})
        used[side_i].append(side_glass)
    openings.append({"id": "door_0", "type": "door", "wall": f"wall_{ent_wall}", "offset": ent_c, "w": dw, "h": dh, "sill": 0.0,
                     "is_entrance": True, "glazed": True, "double": double})

    # ---- 안쪽 문 0~2개 (도로가 아닌 벽), 창: 장면의 50%에 1~2개 (도로가 아닌 벽, ㄱ자 안쪽 벽 포함)
    def back_w(i):
        return 3.0 if wgeo(i)[1][0] < -0.5 else 1.0  # 뒤쪽을 보는 벽(v1.1의 wall_2 60%)

    def free_slot(i, w, margin, gap):
        L = wgeo(i)[3]
        if L < w + 2 * margin:
            return None
        for _ in range(30):
            c = float(np.round(rng.uniform(w / 2 + margin, L - w / 2 - margin), 2))
            if all(abs(c - c2) >= (w + w2) / 2 + gap for c2, w2 in used[i]):
                used[i].append((c, w))
                return c
        return None

    bw = np.array([back_w(i) for i in nonst])
    for _ in range(int(rng.choice([0, 1, 2], p=[0.3, 0.5, 0.2]))):
        i = nonst[rng.choice(len(nonst), p=bw / bw.sum())]
        w = float(np.round(rng.uniform(0.8, 0.9), 2))
        c = free_slot(i, w, 0.6, 0.4)
        if c is not None:
            openings.append({"id": f"door_{len([o for o in openings if o['type'] == 'door'])}", "type": "door", "wall": f"wall_{i}",
                             "offset": c, "w": w, "h": 2.1, "sill": 0.0, "is_entrance": False, "glazed": False, "double": False})
    if rng.random() < 0.5:
        for _ in range(int(rng.integers(1, 3))):
            for _try in range(5):
                i = nonst[int(rng.integers(len(nonst)))]
                w = float(np.round(rng.uniform(0.8, 2.0), 2))
                c = free_slot(i, w, 0.3, 0.3)
                if c is not None:
                    sill = float(np.round(rng.uniform(0.9, 1.2), 2))
                    hh = float(np.round(min(rng.uniform(1.0, 1.5), H - sill - 0.25), 2))
                    openings.append({"id": f"window_{len([o for o in openings if o['type'] == 'window'])}", "type": "window",
                                     "wall": f"wall_{i}", "offset": c, "w": w, "h": hh, "sill": sill})
                    break

    door_clear = wrect(ent_wall, ent_c - dw / 2 - 0.3, ent_c + dw / 2 + 0.3, 0, 1.2)
    op_rects = [wrect(widx(o), o["offset"] - o["w"] / 2, o["offset"] + o["w"] / 2, 0, 0.3) for o in openings]

    # ---- 벽 기둥 40%: 1~3개, 벽 따라 0.3~0.6m, 튀어나옴 0.2~0.4m, 천장까지. 개구부 앞을 막지 않게
    columns, att_rects = [], []
    if rng.random() < 0.4:
        for _ in range(int(rng.integers(1, 4))):
            for _try in range(30):
                i = int(rng.integers(n))
                L = wgeo(i)[3]
                along = float(np.round(rng.uniform(0.3, 0.6), 2))
                prot = float(np.round(rng.uniform(0.2, 0.4), 2))
                c = float(np.round(rng.uniform(along / 2, L - along / 2), 2))
                r = wrect(i, c - along / 2, c + along / 2, 0, prot)
                if any(overlap(r, q, 0.1) for q in op_rects) or overlap(r, door_clear) or any(overlap(r, q, 0.3) for q in att_rects):
                    continue
                columns.append({"id": f"column_{len(columns)}", "center": [round((r[0] + r[2]) / 2, 3), round((r[1] + r[3]) / 2, 3)],
                                "size": [round(r[2] - r[0], 3), round(r[3] - r[1], 3)], "h": H, "round": False,
                                "attached": True, "wall": f"wall_{i}"})
                att_rects.append(r)
                break

    furnished = bool(rng.random() < 0.5)
    has_counter = furnished or rng.random() < 0.5

    # ---- 카메라 경로 간격(벽에서) 1.2~1.5m. ㄱ자는 좁은 팔에서도 경로가 뒤집히지 않게 줄임 (팔 3m → 1.2m)
    base_off = float(np.round(rng.uniform(1.2, 1.5), 2))
    if plan == "L":
        base_off = min(base_off, math.floor((min(W - cut["w"], D - cut["d"]) - 0.6) / 2 * 100) / 100)
    offs = [base_off] * n
    # 창가 바 테이블: 의자가 앞벽에서 0.9m까지 → 경로를 앞벽에서 1.5m 이상으로 (카메라와 0.6m)
    bar = furnished and rng.random() < 0.4
    if bar:
        offs[0] = max(base_off, 1.5)
        if not inset_ok(PA, offset_poly(PA, offs)):
            offs[0], bar = base_off, False

    objects, cnt, counters = [], {}, []

    def add(typ, model, cx, cy, size, rot, z0=0.0):
        k = cnt.get(typ, 0)
        cnt[typ] = k + 1
        objects.append({"id": f"{typ}_{k}", "type": typ, "model": model, "center": [round(float(cx), 3), round(float(cy), 3), round(z0 + size[2] / 2, 3)],
                        "size": [round(s, 3) for s in size], "rot_z": int(rot)})
        return objects[-1]

    # ---- 카운터(+쇼케이스): 도로가 아닌 벽, 앞벽에서 2m 이상, 문 앞·벽 기둥 피함. 카운터 벽은 경로를 카운터 앞으로
    counter_wall = None
    if has_counter:
        cand = [i for i in nonst if wgeo(i)[3] >= 3.5]
        if cand:
            cwt = np.array([back_w(i) for i in cand])
            i = cand[rng.choice(len(cand), p=cwt / cwt.sum())]
            a0, u, nin, L = wgeo(i)
            clen = float(np.round(min(rng.uniform(2.0, 5.0), L - 2.0), 2))
            gap = 1.0
            model = pick(rng, ["counter_wood_1", "counter_stone_1"], [50, 50])
            show = rng.random() < 0.6 and L - clen > 3.4
            lo, hi = clen / 2 + 0.6, L - clen / 2 - (1.9 if show else 0.6)
            trial = list(offs)
            trial[i] = gap + 0.7 + 0.7
            doors_i = [(o["offset"], o["w"]) for o in openings if o["type"] == "door" and widx(o) == i]
            if clen >= 1.5 and lo <= hi and inset_ok(PA, offset_poly(PA, trial)):
                for _ in range(20):
                    c = float(np.round(rng.uniform(lo, hi), 2))
                    s0, s1 = c - clen / 2, c + clen / 2 + (1.3 if show else 0.0)
                    zone_r = wrect(i, s0, s1, 0, gap + 0.7)  # 카운터 + 뒤 작업 공간
                    if zone_r[1] < 2.0 - 1e-9 or overlap(zone_r, door_clear, 0.9) or any(overlap(zone_r, q) for q in att_rects):
                        continue
                    if any(abs((s0 + s1) / 2 - dc) < (s1 - s0 + dwi) / 2 + 0.3 for dc, dwi in doors_i):
                        continue
                    p = a0 + u * c + nin * (gap + 0.35)
                    add("counter", model, p[0], p[1], [clen, 0.7, 1.0], wang(i))
                    if show:
                        q = a0 + u * (c + clen / 2 + 0.7) + nin * (gap + 0.35)
                        add("showcase", "showcase_glass_1", q[0], q[1], [1.2, 0.7, 1.3], wang(i))
                    counters.append(zone_r)
                    offs, counter_wall = trial, i
                    break

    P = offset_poly(PA, offs)
    assert inset_ok(PA, P), f"seed {seed}: camera path polygon degenerate"
    P_edges = [(min(P[k][0], P[(k + 1) % n][0]), min(P[k][1], P[(k + 1) % n][1]),
                max(P[k][0], P[(k + 1) % n][0]), max(P[k][1], P[(k + 1) % n][1])) for k in range(n)]

    def inner_ok(r, margin=0.7):
        """카메라 경로 안쪽이고 경로에서 margin 이상 (모퉁이를 둥글게 돌아도 0.6m 이상 남게 0.7)"""
        return rect_in_poly(r, P) and all(box_dist(r, e) >= margin for e in P_edges)

    # ---- 방 안 기둥: 경로 안쪽에만
    pxmin, pymin = P.min(0)
    pxmax, pymax = P.max(0)
    ncol = int(rng.choice([0, 1, 2, 3], p=[0.4, 0.35, 0.2, 0.05]))
    room_cols = []
    for _ in range(ncol):
        s = float(np.round(rng.uniform(0.4, 0.8), 2))
        for _try in range(30):
            if pxmax - pxmin < s + 1.4 or pymax - pymin < s + 1.4:
                break
            cx = float(np.round(rng.uniform(pxmin + 0.7 + s / 2, pxmax - 0.7 - s / 2), 2))
            cy = float(np.round(rng.uniform(pymin + 0.7 + s / 2, pymax - 0.7 - s / 2), 2))
            r = rect(cx, cy, s, s, 0)
            if inner_ok(r) and all(not overlap(r, q, 1.5) for q in room_cols) and all(not overlap(r, q, 0.9) for q in counters):
                columns.append({"id": f"column_{len(columns)}", "center": [cx, cy], "size": [s, s], "h": H,
                                "round": bool(rng.random() < 0.2), "attached": False})
                room_cols.append(r)
                break

    # ---- v2.1 가벽: 경로 안쪽, 길이 1.5~3.5m, 두께 0.12m, 70%는 천장까지·30%는 2.1~2.4m. 기둥·카운터와 떨어지게
    inner_walls, part_rects = [], []
    if USE_PARTITIONS:
        pr = np.random.default_rng([seed, 555])
        for _ in range(int(pr.choice([1, 2], p=[0.6, 0.4]))):
            for _try in range(60):
                along_x = bool(pr.random() < 0.5)
                span = (pxmax - pxmin) if along_x else (pymax - pymin)
                Lw = float(np.round(min(pr.uniform(1.5, 3.5), span - 1.6), 2))
                if Lw < 1.2:
                    break
                tw = 0.12
                hx, hy = (Lw / 2, tw) if along_x else (tw, Lw / 2)
                xlo, xhi, ylo, yhi = pxmin + 0.8 + hx, pxmax - 0.8 - hx, pymin + 0.8 + hy, pymax - 0.8 - hy
                if xhi <= xlo or yhi <= ylo:  # 경로 안쪽이 좁으면 이 방향은 못 놓음
                    continue
                cx = float(np.round(pr.uniform(xlo, xhi), 2))
                cy = float(np.round(pr.uniform(ylo, yhi), 2))
                r = rect(cx, cy, Lw if along_x else tw, tw if along_x else Lw, 0)
                if not inner_ok(r, 0.8) or any(overlap(r, q, 1.2) for q in room_cols + part_rects) or any(overlap(r, q, 1.0) for q in counters):
                    continue
                hw = H if pr.random() < 0.7 else float(np.round(min(pr.uniform(2.1, 2.4), H - 0.2), 2))
                p1, p2 = ([cx - Lw / 2, cy], [cx + Lw / 2, cy]) if along_x else ([cx, cy - Lw / 2], [cx, cy + Lw / 2])
                inner_walls.append({"id": f"inner_wall_{len(inner_walls)}", "p1": [round(v, 3) for v in p1], "p2": [round(v, 3) for v in p2],
                                    "h": hw, "thickness": tw, "neighbor": "inner"})
                part_rects.append(r)
                break
    blocked = room_cols + att_rects + counters + part_rects

    def free(r, pad=0.45):
        return all(not overlap(r, b, pad) for b in blocked) and not overlap(r, door_clear, 0.0)

    if furnished:
        chair_m = pick(rng, ["chair_wood_1", "chair_metal_1"], [50, 50])
        if bar:  # 창가 바 테이블: 앞 유리 안쪽, 문 앞 제외
            ivs = [(gx - gw / 2 + 0.1, gx + gw / 2 - 0.1)]
            if ent_wall == 0:
                ivs = [(gx - gw / 2 + 0.1, ent_c - dw / 2 - 0.4), (ent_c + dw / 2 + 0.4, gx + gw / 2 - 0.1)]
            for x0, x1 in ivs:
                for k in range(int(max(0.0, x1 - x0) // 1.6)):
                    cx = x0 + 0.8 + k * 1.6
                    r = (cx - 0.8, 0.025, cx + 0.8, 0.9)  # 테이블 + 의자
                    if free(r, 0.0):
                        add("table", "table_bar_1", cx, 0.25, [1.6, 0.45, 1.05], 0)
                        blocked.append(r)
                        for sx in (cx - 0.4, cx + 0.4):
                            add("chair", "chair_stool_1", sx, 0.7, [0.4, 0.4, 0.75], 0)
        if rng.random() < 0.5:  # 옆벽 벤치: 앞 모서리 쪽부터
            i = [1, n - 1][int(rng.integers(2))]
            a0, u, nin, L = wgeo(i)
            far = 2 if i == 1 else n - 2
            blen = float(np.round(min(2.0 * int(rng.integers(1, 3)), L - offs[0] - offs[far] - 1.0), 2))
            if blen >= 1.5:
                c = from_front(i, offs[0] + 0.5 + blen / 2)
                r = wrect(i, c - blen / 2, c + blen / 2, 0, 0.5)
                ok = all(not (widx(o) == i and abs(o["offset"] - c) < (blen + o["w"]) / 2) for o in openings)
                if ok and free(r, 0.0):
                    p = a0 + u * c + nin * 0.25
                    add("sofa", "sofa_bench_1", p[0], p[1], [blen, 0.5, 0.45], wang(i))
                    blocked.append(r)
        # 안쪽 격자 테이블 세트: 의자·소파까지 포함한 자리가 경로 안쪽에 들어가야 함
        sets = [("table", "table_square_1", [0.7, 0.7, 0.72], 2), ("table", "table_rect_1", [1.2, 0.7, 0.72], 4),
                ("table", "table_round_1", [0.6, 0.6, 0.72], 2)]
        cell_w, cell_d = 2.2, 2.7
        x0, y0, x1, y1 = pxmin + 0.7, pymin + 0.7, pxmax - 0.7, pymax - 0.7
        nx, ny = int(max(0.0, x1 - x0) // cell_w), int(max(0.0, y1 - y0) // cell_d)
        for gi in range(nx):
            for gj in range(ny):
                if rng.random() < 0.15:
                    continue
                _, model, size, nch = sets[rng.integers(len(sets))]
                cx = x0 + (gi + 0.5) * cell_w + rng.uniform(-0.15, 0.15)
                cy = y0 + (gj + 0.5) * cell_d + rng.uniform(-0.15, 0.15)
                rot = int(rng.choice([0, 90]))
                sofa = rng.random() < 0.12
                parts = [("table", model, cx, cy, size, rot)]
                if sofa:
                    sm = pick(rng, ["sofa_fabric_1", "sofa_leather_1"], [50, 50])
                    oy = size[1] / 2 + 0.5
                    sx, sy = (cx, cy - oy) if rot == 0 else (cx - oy, cy)
                    parts.append(("sofa", sm, sx, sy, [1.6 if sm == "sofa_fabric_1" else 1.8, 0.85 if sm == "sofa_fabric_1" else 0.9, 0.8], rot))
                else:
                    oy = size[1] / 2 + 0.3
                    per = 1 if nch == 2 else 2
                    for sgn in (-1, 1):
                        for k in range(per):
                            ox = 0 if per == 1 else (k - 0.5) * 0.6
                            if rot == 0:
                                px, py, cr = cx + ox, cy + sgn * oy, (0 if sgn < 0 else 180)
                            else:
                                px, py, cr = cx + sgn * oy, cy + ox, (270 if sgn < 0 else 90)
                            parts.append(("chair", chair_m, px, py, [0.45, 0.5, 0.8], cr))
                rs = [rect(p[2], p[3], p[4][0], p[4][1], p[5]) for p in parts]
                foot = (min(q[0] for q in rs), min(q[1] for q in rs), max(q[2] for q in rs), max(q[3] for q in rs))
                if not inner_ok(foot) or not free(foot):
                    continue
                for p in parts:
                    add(*p)
                blocked.append(foot)
        if rng.random() < 0.4:  # 수납장: 도로가 아닌 벽 한쪽 끝
            m = pick(rng, ["storage_shelf_1", "storage_cabinet_1"], [50, 50])
            sz = [1.0, 0.35, 1.8] if m == "storage_shelf_1" else [1.2, 0.45, 0.9]
            cand = [i for i in nonst if wgeo(i)[3] >= sz[0] + 1.0]
            if cand:
                i = cand[int(rng.integers(len(cand)))]
                a0, u, nin, L = wgeo(i)
                c = 0.3 + sz[0] / 2 if rng.random() < 0.5 else L - 0.3 - sz[0] / 2
                r = wrect(i, c - sz[0] / 2, c + sz[0] / 2, 0.05, 0.05 + sz[1])
                ok = all(not (widx(o) == i and abs(o["offset"] - c) < (sz[0] + o["w"]) / 2 + 0.2) for o in openings)
                if ok and free(r, 0.1) and not overlap(r, door_clear, 0.6):  # 입구에서 0.9m 이상
                    p = a0 + u * c + nin * (0.05 + sz[1] / 2)
                    add("storage", m, p[0], p[1], sz, wang(i))

    # ---- 부착물 (다각형 안에만)
    fixtures = []

    def fx(typ, x, y, z, axis=None):
        k = len([f for f in fixtures if f["type"] == typ])
        fixtures.append({"id": f"{typ}_{k}", "type": typ, "pos": [round(float(x), 3), round(float(y), 3), round(float(z), 3)]})
        if axis:
            fixtures[-1]["axis"] = axis

    def rand_in(margin):
        for _ in range(200):
            p = np.array([rng.uniform(0, W), rng.uniform(0, D)])
            if in_poly(p, PA)[0] and dist_boundary(p, PA)[0] >= margin:
                return p
        return P.mean(0)

    sp = rng.uniform(2.0, 3.0)
    for x in np.arange(sp / 2, W, sp):
        for y in np.arange(sp / 2, D, sp):
            if in_poly((x, y), PA)[0] and dist_boundary((x, y), PA)[0] >= 0.2:
                fx("sprinkler", x, y, H - 0.05)
    area = W * D - (cut["w"] * cut["d"] if cut else 0)
    for _ in range(max(1, int(area / rng.uniform(30, 50)))):
        p = rand_in(1.0)
        fx("detector", p[0], p[1], H - 0.02)
    a0, u, nin, L = wgeo(ent_wall)
    p = a0 + u * min(ent_c + dw / 2 + 0.4, L - 0.2) + nin * 0.15
    fx("extinguisher", p[0], p[1], 0.25)
    if counters and rng.random() < 0.5:
        c = next(o for o in objects if o["type"] == "counter")
        a1, u1, n1, _ = wgeo(counter_wall)
        p = np.array(c["center"][:2]) - n1 * 0.6 + u1 * (c["size"][0] / 2 - 0.3)  # 카운터 뒤 작업 공간
        fx("extinguisher", p[0], p[1], 0.25)
    p = a0 + u * ent_c + nin * 0.05
    fx("exit_sign", p[0], p[1], min(dh + 0.2, H - 0.2), "x" if abs(u[0]) > 0.5 else "y")
    for o in openings:
        if o["type"] == "door" and not o["is_entrance"] and rng.random() < 0.5:
            a1, u1, n1, _ = wgeo(widx(o))
            p = a1 + u1 * o["offset"] + n1 * 0.05
            fx("exit_sign", p[0], p[1], 2.35, "x" if abs(u1[0]) > 0.5 else "y")
    for _ in range(int(rng.integers(2, 5))):
        p = rand_in(1.0)
        fx("speaker", p[0], p[1], H - 0.02)
    for _ in range(int(rng.integers(1, 3))):
        p = rand_in(1.2)
        fx("aircon", p[0], p[1], H - 0.05)
    for _ in range(int(rng.integers(1, 4))):
        p = rand_in(0.8)
        fx("vent", p[0], p[1], H - 0.01)

    lights = {"kind": pick(rng, ["downlight", "pendant", "rail"], [50, 30, 20]), "kelvin": int(rng.uniform(2700, 5000)),
              "scale": float(np.round(rng.uniform(0.5, 1.5), 2)),
              "sky": pick(rng, ["day", "cloudy", "evening"], [50, 30, 20])}

    spec = {"store_id": f"synth_{seed:05d}", "seed": int(seed), "split": split, "version": "v2", "plan": plan, "corner": corner,
            "furnished": furnished, "room": {"w": W, "d": D, "h": H, "polygon": poly}, "cut": cut,
            "entrance": {"wall": f"wall_{ent_wall}", "zone": zone}, "legs": [list(map(float, g)) for g in legs],
            "materials": mats, "colors": colors, "walls": walls, "openings": openings, "columns": columns, "objects": objects,
            "fixtures": fixtures, "lights": lights}
    if USE_PARTITIONS:
        spec["inner_walls"] = inner_walls
        spec["version"] = "v2.1"
    spec["camera"] = camera_path_v2(rng, PA, offs, legs, ent_wall, ent_c, seed)
    return spec


def camera_path_v2(rng, PA, offs, legs, ent_wall, ent_c, seed):
    """다각형을 벽마다 offs 만큼 줄인 둘레를 입구 안쪽에서 출발해 반시계로 한 바퀴.
    바라볼 "중심" = 지금 있는 팔(직사각형)의 중심 (팔 안쪽 깊이로 섞어서 팔 사이를 부드럽게 넘어감)"""
    n = len(PA)
    P = offset_poly(PA, offs)
    a, b = P[ent_wall], P[(ent_wall + 1) % n]
    L = float(np.linalg.norm(b - a))
    u = (b - a) / L
    wa, wb = PA[ent_wall], PA[(ent_wall + 1) % n]
    door = wa + (wb - wa) / np.linalg.norm(wb - wa) * ent_c
    s = float(np.clip(np.dot(door - a, u), 0.3, L - 0.3)) if L > 0.6 else L / 2
    pts = np.array([a + u * s] + [P[(ent_wall + k) % n] for k in range(1, n + 1)] + [a + u * max(0.0, s - 0.3)], float)
    G = np.array(legs, float)
    gc = np.c_[(G[:, 0] + G[:, 2]) / 2, (G[:, 1] + G[:, 3]) / 2]
    gm = np.minimum(G[:, 2] - G[:, 0], G[:, 3] - G[:, 1])

    def centers(xy):
        x, y = xy[:, :1], xy[:, 1:]
        dep = np.minimum.reduce([x - G[:, 0], G[:, 2] - x, y - G[:, 1], G[:, 3] - y])
        w = np.clip(dep, 0, 1) + 1e-6
        w = w / w.sum(1, keepdims=True)
        return w @ gc[:, 0], w @ gc[:, 1], w @ gm

    cam = {"fps": FPS, "hfov_deg": 70.0, "width": 640, "height": 480, "offsets": {f"wall_{i}": float(o) for i, o in enumerate(offs)}}
    # 막 찍기 여부·습관은 따로 뽑음 (설계도의 다른 값과 clean 카메라는 그대로)
    m = np.random.default_rng([seed, 777])
    habits = pick_habits(m)
    if not habits:
        cam.update(frames=_walk(rng, pts, centers), style="clean", habits=[])
        return cam
    loop = np.array([a + u * s] + [P[(ent_wall + k) % n] for k in range(1, n + 1)] + [a + u * s], float)  # 닫힌 한 바퀴
    frames, used, events = _walk_messy(seed, loop, centers, habits)
    cam.update(frames=frames, style="messy", habits=used, events=events)
    return cam


# -------------------------------------------------------------------------------------------------
# v2 막 찍기 카메라 (12.03): 실제 사장님들처럼 같은 곳 다시 지나기, 빨리 돌기, 바닥 보기 등.
# 복원 점구름에 벽이 두 줄로 겹치는 경우도 학습 데이터에 넣으려고. 위치는 항상 clean 과 같은 경로 위 (벽·물체에서 0.6m 이상)
# -------------------------------------------------------------------------------------------------
MESSY_RATE = 0.3
HABITS = ["back", "overlap", "pause_pan", "fast_turn", "look_down_up", "shaky", "speed_change"]
MAX_FRAMES = 750  # 50초
MESSY_YAW_LIMIT = 58.0  # 초당, 흔들림 포함 최종 (검사 한도 60)


def pick_habits(m):
    """장면의 30%가 막 찍기: 습관 2~3개. short(덜 돌기)는 15% 확률로만 (overlap 과 같이 안 씀)"""
    if m.random() >= MESSY_RATE:
        return []
    k = int(m.integers(2, 4))
    short = bool(m.random() < 0.15)
    pool = [h for h in HABITS if not (short and h == "overlap")]
    picks = [str(h) for h in m.choice(pool, k - short, replace=False)]
    return (["short"] if short else []) + picks


def _smooth_route(pts, step=0.05, k=15):
    seg = []
    for a, b in zip(pts[:-1], pts[1:]):
        nn = max(2, int(np.linalg.norm(b - a) / step))
        seg.append(np.linspace(a, b, nn, endpoint=False))
    poly = np.vstack(seg + [pts[-1:]])
    pad = np.vstack([np.repeat(poly[:1], k, 0), poly, np.repeat(poly[-1:], k, 0)])
    poly = np.array([pad[i:i + 2 * k + 1].mean(0) for i in range(len(poly))])
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(poly, axis=0), axis=1))]
    return poly, s


def _noise(r, n, amp, corr):
    x = r.normal(0, 1, n + corr * 4)
    ker = np.hanning(corr * 2 + 1)
    y = np.convolve(x, ker / ker.sum(), "same")[corr * 2: corr * 2 + n]
    return y / (np.abs(y).max() + 1e-9) * amp


def _ease(n):
    return (1 - np.cos(np.linspace(0, np.pi, n))) / 2


def _clip_rate(y, lim):
    """프레임마다 회전 한도(도/프레임, 배열 가능)로 앞뒤 한 번씩 자름 → 모든 프레임 사이가 한도 이하"""
    y = y.copy()
    lim = np.broadcast_to(lim, y.shape)
    for i in range(1, len(y)):
        y[i] = y[i - 1] + np.clip(y[i] - y[i - 1], -lim[i], lim[i])
    for i in range(len(y) - 2, -1, -1):
        y[i] = y[i + 1] + np.clip(y[i] - y[i + 1], -lim[i], lim[i])
    return y


def _walk_messy(seed, loop, center_fn, habits):
    """프레임 750개를 넘으면 먼저 걷는 속도를 올리고(최대 1.3m/s), 그래도 넘으면 습관을 하나씩 뺌"""
    habits = list(habits)
    vscale = 1.0
    for attempt in range(20):
        r = np.random.default_rng([seed, 777, attempt])
        out = _messy_try(r, loop, center_fn, habits, vscale)
        if out is not None:
            frames, events = out
            return frames, habits, events
        if vscale < 1.6:
            vscale *= 1.15
        else:
            drop = next((h for h in ["pause_pan", "back", "overlap", "speed_change", "look_down_up", "fast_turn", "shaky"] if h in habits), None)
            if drop is None:
                break
            habits.remove(drop)
            vscale = 1.0
    raise RuntimeError("messy camera did not fit")


def _messy_try(r, loop, center_fn, habits, vscale):
    has = set(habits)
    shk = r.uniform(2, 3) if "shaky" in has else 1.0
    _, s1 = _smooth_route(loop)
    Lp = s1[-1]  # 한 바퀴
    pts = np.vstack([loop, loop[1:]]) if "overlap" in has else loop
    poly, s = _smooth_route(pts)
    if "short" in has:
        Lend = Lp * r.uniform(0.6, 0.85)
    elif "overlap" in has:
        Lend = Lp * (1 + r.uniform(0.2, 0.4))
    else:
        Lend = Lp - 0.3
    Lend = min(Lend, s[-1])
    tg = np.gradient(poly, axis=0)
    tang = np.degrees(np.unwrap(np.arctan2(tg[:, 1], tg[:, 0])))
    # 기본 속도: clean 처럼 앞으로 걷는 시간이 20~36초가 되게 (나머지 시간은 습관)
    v0 = float(np.clip(r.uniform(0.4, 0.8) * vscale, Lend / 36, Lend / 20))
    if v0 > max(1.3, Lp / 40):  # clean 보다 빨라야 맞으면 (긴 방 + 한 번 더 걷기) 습관을 줄임
        return None
    # 속도 바꾸기: 3~6m 구간마다 0.5~1.5배
    marks, mults = [0.0], [1.0]
    if "speed_change" in has:
        while marks[-1] < Lend:
            marks.append(marks[-1] + r.uniform(3, 6))
            mults.append(r.uniform(0.5, 1.5))

    def mult(x):
        return mults[int(np.searchsorted(marks, x, side="right")) - 1]

    # 위치에 붙는 사건: 되돌아가기, 멈춰 둘러보기 (서로 3m 이상 떨어지게)
    ev = []

    def place(kind, k, param):
        for _ in range(k):
            for _try in range(30):
                x = r.uniform(0.15, 0.85) * Lend
                if all(abs(x - e[0]) > 3.0 for e in ev):
                    ev.append((x, kind, param()))
                    break

    if "back" in has:
        place("back", int(r.integers(1, 3)), lambda: r.uniform(2, 5))
    if "pause_pan" in has:
        place("pause_pan", int(r.integers(1, 3)), lambda: (r.uniform(1, 3), r.uniform(60, 120), r.choice([-1, 1])))
    ev.sort()
    S, pan, lab = [], [], []
    cur, ei, back_until = 0.0, 0, -1.0
    while cur < Lend:
        if ei < len(ev) and cur >= ev[ei][0]:
            _, kind, prm = ev[ei]
            ei += 1
            if kind == "back":
                b = min(prm, cur - 0.3)
                if b >= 1.0:
                    nb = max(2, int(b / (0.8 * v0) * 1.3 * FPS))
                    S += list(cur - b * _ease(nb)); pan += [0.0] * nb; lab += ["back"] * nb
                    back_until = cur
                    cur -= b
            else:
                hold, A, sg = prm
                # 1~3초 멈춘 뒤 좌우로 A° (가운데 → 한쪽 A/2 → 반대쪽 A/2 → 가운데), 평균 초당 36°로 (흔들림 더해도 60° 이하)
                nh = int(hold * FPS)
                offs_ = [0.0]
                for a0, a1 in [(0, sg * A / 2), (sg * A / 2, -sg * A / 2), (-sg * A / 2, 0)]:
                    nn = max(2, int(abs(a1 - a0) / 36 * FPS))
                    offs_ += list(a0 + (a1 - a0) * _ease(nn)[1:])
                seq = [0.0] * nh + offs_
                S += [cur] * len(seq); pan += seq; lab += ["pause_pan"] * len(seq)
            continue
        cur = min(cur + v0 * mult(cur) / FPS, Lend)
        S.append(cur); pan.append(0.0)
        lab.append("back" if cur < back_until else ("overlap" if cur > Lp else "walk"))
    nf = len(S)
    if nf > MAX_FRAMES:
        return None
    S, pan = np.array(S), np.array(pan)
    xy = np.c_[np.interp(S, s, poly[:, 0]), np.interp(S, s, poly[:, 1])]
    yaw_t = np.interp(S, s, tang)
    base = np.radians(yaw_t + 40)
    cx, cy, mn = center_fn(xy)
    to_c = np.arctan2(cy - xy[:, 1], cx - xy[:, 0])
    dist_c = np.hypot(cx - xy[:, 0], cy - xy[:, 1])
    wc = np.clip((dist_c - 0.5) / np.maximum(1.0, 0.5 * mn), 0, 1)
    yaw0 = np.degrees(np.unwrap(np.arctan2(np.sin(base) + wc * np.sin(to_c), np.cos(base) + wc * np.cos(to_c))))

    def movavg(y, k):
        p = np.r_[np.repeat(y[:1], k), y, np.repeat(y[-1:], k)]
        return np.convolve(p, np.ones(2 * k + 1) / (2 * k + 1), "valid")

    slow = movavg(yaw0, FPS)
    target = slow.copy()
    # 빠르게 돌기: 모서리 1~2곳에서 들어갈 때 방향을 유지하다 모서리 한가운데에서 나갈 때 방향으로 한 번에 (초당 40~55°)
    fastm = np.zeros(nf, bool)
    lim = np.full(nf, 25.0 / FPS)
    if "fast_turn" in has:
        turn = np.abs(np.gradient(tang, s)) if len(s) > 2 else np.zeros(len(s))
        cand = []
        for i in np.argsort(-turn):
            c = s[i]
            if c < 2.0 or c > Lend - 2.0 or any(abs(c - c2) < 3.0 for c2, _, _ in cand):
                continue
            i0 = int(np.argmax(S >= c - 1.5))
            later = np.nonzero(S[i0:] >= c + 1.5)[0]
            if not len(later) or fastm[i0]:
                continue
            i1 = i0 + int(later[0])
            if abs(slow[i1] - slow[i0]) >= 30:  # 보는 방향이 30° 이상 바뀌는 모서리만
                cand.append((c, i0, i1))
            if len(cand) >= 6:
                break
        k = min(len(cand), int(r.integers(1, 3)))
        flim = r.uniform(40, 55) / FPS
        for j in (r.choice(len(cand), k, replace=False) if k else []):
            _, i0, i1 = cand[j]
            mid = int(np.argmax(S[i0:i1 + 1] >= cand[j][0])) + i0
            target[i0:mid] = slow[i0]
            target[mid:i1 + 1] = slow[i1]
            lim[i0:i1 + 1] = flim
            fastm[i0:i1 + 1] = True
    wf = fastm.astype(float)
    yaw = _clip_rate(target, lim)
    yaw = yaw + pan + _noise(r, nf, 8 * shk, 20)
    yaw = _clip_rate(yaw, MESSY_YAW_LIMIT / FPS)
    h0 = r.uniform(1.4, 1.6)
    z = h0 + _noise(r, nf, 0.02 * shk, 4)
    pitch = -5 + _noise(r, nf, 5 * min(shk, 2.0), 10)
    tl = int(r.uniform(0.3, 0.7) * nf)  # clean 과 같은 천장 올려다보기 2초
    up = np.zeros(nf)
    up[tl:tl + 2 * FPS] = np.sin(np.linspace(0, np.pi, len(up[tl:tl + 2 * FPS]))) * 50
    pitch = pitch + up
    look = np.zeros(nf, bool)
    if "look_down_up" in has:
        # 1~2초 동안 아래 −35° 또는 위 +25° (0.7초에 걸쳐 내리고 올림)
        for _ in range(int(r.integers(1, 3))):
            hold = int(r.uniform(1, 2) * FPS)
            ramp = int(0.7 * FPS)
            span = hold + 2 * ramp
            for _try in range(30):
                t0 = int(r.uniform(0.1, 0.9) * nf)
                if t0 + span < nf and not look[max(0, t0 - FPS):t0 + span + FPS].any() and not (up[t0:t0 + span] > 1).any():
                    break
            else:
                continue
            tgt = -35.0 if r.random() < 0.6 else 25.0
            w = np.r_[_ease(ramp), np.ones(hold), _ease(ramp)[::-1]]
            pitch[t0:t0 + span] = pitch[t0:t0 + span] * (1 - w) + tgt * w
            look[t0:t0 + span] = True
    roll = _noise(r, nf, 2 * shk, 6)
    exposure = _noise(r, nf, 0.3, 8)
    frames = [{"f": i, "pos": [round(float(xy[i, 0]), 4), round(float(xy[i, 1]), 4), round(float(z[i]), 4)],
               "yaw": round(float(yaw[i]), 3), "pitch": round(float(pitch[i]), 3), "roll": round(float(roll[i]), 3),
               "exposure": round(float(exposure[i]), 3)} for i in range(nf)]
    lab = np.array(lab)
    masks = {"back": lab == "back", "overlap": lab == "overlap", "pause_pan": lab == "pause_pan", "fast_turn": wf > 0.3, "look_down_up": look}
    events = []
    for h, mk in masks.items():
        i = 0
        while i < nf:
            if mk[i]:
                j = i
                while j + 1 < nf and mk[j + 1]:
                    j += 1
                events.append({"habit": h, "f0": i, "f1": j})
                i = j + 1
            else:
                i += 1
    events.sort(key=lambda e: e["f0"])
    return frames, events


if __name__ == "__main__":
    args = [x for x in sys.argv[1:] if not x.startswith("--")]
    seed, out = int(args[0]), args[1]
    USE_REAL_MATS = "--real-mats" in sys.argv
    USE_PARTITIONS = "--partitions" in sys.argv
    spec = make_spec_v2(seed) if "--v2" in sys.argv else make_spec(seed)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False)
    print(spec["store_id"], spec["room"], "objects", len(spec["objects"]), "frames", len(spec["camera"]["frames"]))
