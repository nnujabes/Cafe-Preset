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
    to_c = np.arctan2(D / 2 - xy[:, 1], W / 2 - xy[:, 0])
    # v1.1: 경로가 방 중심 가까이 지나면 중심 방향이 확 뒤집힘 → 중심에서 가까울수록 중심 방향 비중을 줄임
    dist_c = np.hypot(W / 2 - xy[:, 0], D / 2 - xy[:, 1])
    wc = np.clip((dist_c - 0.5) / max(1.0, 0.5 * min(W, D)), 0, 1)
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
    frames = [{"f": i, "pos": [round(float(xy[i, 0]), 4), round(float(xy[i, 1]), 4), round(float(z[i]), 4)],
               "yaw": round(float(yaw[i]), 3), "pitch": round(float(pitch[i]), 3), "roll": round(float(roll[i]), 3),
               "exposure": round(float(exposure[i]), 3)} for i in range(nf)]
    return {"fps": FPS, "hfov_deg": 70.0, "width": 640, "height": 480, "offsets": offs, "frames": frames}


if __name__ == "__main__":
    seed, out = int(sys.argv[1]), sys.argv[2]
    USE_REAL_MATS = "--real-mats" in sys.argv
    spec = make_spec(seed)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False)
    print(spec["store_id"], spec["room"], "objects", len(spec["objects"]), "frames", len(spec["camera"]["frames"]))
