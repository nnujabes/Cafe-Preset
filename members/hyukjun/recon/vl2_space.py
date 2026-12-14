"""VL 2단계 파일 만들기 (12.09 혁준, 해찬 요청). 공간 스키마 v1.9 6장.
입력 (WSL vl2_prep.py + SpatialLM 결과를 D:로 복사한 폴더): <ID>_layout.txt, <ID>_align.json, <ID>.txt(궤적), kf/(<ID>_0000.jpg·_orig.jpg·_al.npy·_conf.npy, frames.json)
출력: <out>/<ID>/ <ID>_0000.jpg·_orig.jpg·.npy(float16, 공간 JSON 좌표 m, conf ≤ 3 NaN)·_conf.npy, transforms.json(walls 채움), <ID>_space.json(VL 전), <ID>_plan.png
사용: python vl2_space.py <작업폴더> <ID> <출력 상위폴더> [--note "..."]
벽 방향(12.14): 바깥 벽은 p1→p2 로 갈 때 왼쪽이 방 안 (room.polygon 과 같은 시계 반대). offset 도 바뀐 p1 기준. inner 벽은 양쪽이 방 안이라 그대로.
좌표: SpatialLM 결과(align 좌표) → 90° 단위 회전 + 이동으로 주 출입구 벽이 y = 0, 안쪽 +y (공간 스키마 1장). 점 지도도 같은 변환.
"""
import argparse, json, math, os, pathlib, re, shutil, sys
import numpy as np

# 저장소 위치: 환경변수 CAFE_REPO → 이 파일이 든 저장소 → 혁준 PC. (앱 video_pipeline.py 가 REPO_C1·REPO_VAL 줄을 바꿔 쓰므로 한 줄씩 둠)
_here = pathlib.Path(__file__).resolve()
_repo = pathlib.Path(os.environ["CAFE_REPO"]) if os.environ.get("CAFE_REPO") else next((d for d in _here.parents if (d / "members/hyukjun/c1").is_dir()), pathlib.Path(r"C:\Users\user\Documents\Cafe-Preset"))
REPO_C1 = _repo / "members/hyukjun/c1"
REPO_VAL = _repo / "docs/schemas/space/tools"
CONF_TH = 3.0  # 서비스 앞단과 같은 기준 (filter_conf.py 3)
SNAP = 0.12    # 벽 끝점 잇기 허용 거리 (m)
MIN_RING = 4.0 # 이보다 좁은 고리는 방이 아님 (㎡). 겹친 벽끼리 만든 넓이 0 고리 (12.14, 해찬 #107)
TILT = 6.0     # 축에서 이 각도(°) 안으로 기운 벽은 축에 맞춤 (파인튜닝 모델이 1–2° 기울여 냄, 12.14)
CORNER = 0.4   # 짝 없는 벽 끝끼리 이 거리 안이면 모서리로 이음 (m)
GHOST = 0.2    # 카메라가 지나간 방 안 벽에서, 1.5 m 위에 점이 있는 길이가 이 비율 아래면 가짜 벽 (12.14)
EDGE = 0.25    # 고리가 없을 때, 바깥 사각형 변에서 이 거리 안에 두 끝이 있으면 바깥 벽 (m)
CONF0 = 0.5    # SpatialLM은 물체별 신뢰도를 주지 않음 → 인식 결과는 0.5로 둠 (확인 질문 기준 0.5 미만엔 안 걸림)
T0 = 0.1       # SpatialLM 1.1이 벽 두께 0을 내면 0.1 m (3D·도면 표시용)

ap = argparse.ArgumentParser(); ap.add_argument("work"); ap.add_argument("id"); ap.add_argument("out"); ap.add_argument("--note", default="")
a = ap.parse_args()
W = pathlib.Path(a.work); ID = a.id; OUT = pathlib.Path(a.out) / ID; OUT.mkdir(parents=True, exist_ok=True)


# ---------- SpatialLM 결과 읽기
def nums(s): return [float(v) for v in s]
walls0, doors0, wins0, boxes0 = {}, [], [], []
for line in (W / f"{ID}_layout.txt").read_text().splitlines():
    m = re.match(r"(\w+)=(\w+)\((.*)\)", line.strip())
    if not m: continue
    name, kind, args = m.group(1), m.group(2), [x.strip() for x in m.group(3).split(",")]
    if kind == "Wall":
        ax, ay, az, bx, by, bz, h, t = nums(args); walls0[name] = {"p1": [ax, ay], "p2": [bx, by], "h": h, "t": t}
    elif kind in ("Door", "Window"):
        x, y, z, w, h = nums(args[1:]); (doors0 if kind == "Door" else wins0).append({"wall": args[0], "c": [x, y], "z": z, "w": w, "h": h})
    elif kind == "Bbox":
        x, y, z, ang, sx, sy, sz = nums(args[1:]); boxes0.append({"cls": args[0], "c": [x, y, z], "ang": ang, "s": [sx, sy, sz]})
walls0 = {k: v for k, v in walls0.items() if math.dist(v["p1"], v["p2"]) > 0.05}

# ---------- 기운 벽을 축에 맞추고, 벌어진 모서리 잇기 (12.14)
def axis(w):
    d = math.degrees(math.atan2(w["p2"][1] - w["p1"][1], w["p2"][0] - w["p1"][0])) % 180
    return 0 if min(d, 180 - d) <= TILT else (1 if abs(d - 90) <= TILT else None)  # 0 = 가로(y 같음), 1 = 세로(x 같음)
ends0 = [(k, e, tuple(w[e])) for k, w in walls0.items() for e in ("p1", "p2")]
joined = {(k, e): {(k2, e2) for k2, e2, q in ends0 if k2 != k and math.dist(p, q) < SNAP} for k, e, p in ends0}  # 원래 붙어 있던 끝
ax0 = {k: axis(w) for k, w in walls0.items()}
for k, w in walls0.items():
    if ax0[k] is not None and math.dist(w["p1"], w["p2"]) >= 0.3: i = 1 - ax0[k]; w["p1"][i] = w["p2"][i] = (w["p1"][i] + w["p2"][i]) / 2
for (k, e), js in joined.items():  # 가로·세로 벽 끝이 만나면 교점으로 (원래 붙었거나, 둘 다 짝이 없고 가까움)
    if ax0[k] != 0: continue
    h = walls0[k]; c = [(math.dist(h[e], walls0[k2][e2]), k2, e2) for k2, e2, _ in ends0 if ax0[k2] == 1 and ((k2, e2) in js or not js and not joined[(k2, e2)])]
    if not c: continue
    d, k2, e2 = min(c)
    if d < CORNER: q = [walls0[k2][e2][0], h[e][1]]; h[e], walls0[k2][e2] = list(q), list(q)

# ---------- 방 윤곽: 벽 끝점을 이어 닫힌 고리 (가장 넓은 것)
pts = []
def node(p):
    for i, q in enumerate(pts):
        if math.dist(p, q) < SNAP: return i
    pts.append(list(p)); return len(pts) - 1
E = {k: (node(v["p1"]), node(v["p2"])) for k, v in walls0.items()}
adj = {}
for k, (i, j) in E.items(): adj.setdefault(i, []).append((j, k)); adj.setdefault(j, []).append((i, k))
def area(poly): return sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly))) / 2
best = None; ring_dir = {}  # 바깥 벽 → 고리를 도는 방향 (앞 노드, 뒤 노드)
for start in adj:  # 차수 2 노드를 따라가는 고리 찾기
    for nxt, k0 in adj[start]:
        path, used, cur, prev_k = [start], [k0], nxt, k0
        while cur != start and len(path) < 200:
            cand = [(n, k) for n, k in adj.get(cur, []) if k != prev_k and k not in used]
            if not cand: break
            if len(cand) > 1:  # 갈림길: 진행 방향에서 가장 왼쪽(반시계)으로 꺾는 쪽
                p0, p1 = pts[path[-1]], pts[cur]; d0 = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
                cand.sort(key=lambda nk: -((math.atan2(pts[nk[0]][1] - p1[1], pts[nk[0]][0] - p1[0]) - d0 + math.pi) % (2 * math.pi)))
            n, k = cand[0]; path.append(cur); used.append(k); prev_k = k; cur = n
        if cur == start and len(path) >= 3:
            poly = [pts[i] for i in path]; A = abs(area(poly))
            if A <= MIN_RING: continue
            if best is None or A > best[0]: best = (A, poly, set(used))
            if best and best[1] is poly: ring_dir = {k: (path[i], path[(i + 1) % len(path)]) for i, k in enumerate(used)}
warn = []
if best:
    _, poly, ring = best
else:  # 고리가 안 닫히면 벽 끝점 전체를 감싸는 직사각형
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    poly = [[min(xs), min(ys)], [max(xs), min(ys)], [max(xs), max(ys)], [min(xs), max(ys)]]; ring = set()
    warn.append("occluded_wall")
    for i in range(4):  # 사각형 변에 붙은 벽 = 바깥 벽 (모두 inner 가 되면 출입구까지 막힌 것으로 계산됨)
        q0, q1 = np.array(poly[i]), np.array(poly[(i + 1) % 4]); u = (q1 - q0) / max(np.linalg.norm(q1 - q0), 1e-9)
        for k, w in walls0.items():
            v = [np.array(w[e]) - q0 for e in ("p1", "p2")]
            if k in ring or abs(np.dot(v[1] - v[0], u)) < 0.05 or max(abs(u[0] * x[1] - u[1] * x[0]) for x in v) >= EDGE: continue
            ring.add(k); ring_dir[k] = E[k] if np.dot(v[1] - v[0], u) > 0 else E[k][::-1]
cw = area(poly) < 0
if cw: poly = poly[::-1]
# 12.14: SpatialLM 은 벽 방향이 제각각 → 바깥 벽을 시계 반대(안쪽이 p1→p2 의 왼쪽)로. C1 이 이 방향으로 안팎을 봄
for k, d in ring_dir.items():
    if (E[k] != d) != cw: walls0[k]["p1"], walls0[k]["p2"] = walls0[k]["p2"], walls0[k]["p1"]
# 일직선 위 점 빼기
def clean(p):
    out = []
    for i in range(len(p)):
        a0, b0, c0 = p[i - 1], p[i], p[(i + 1) % len(p)]
        if abs((b0[0] - a0[0]) * (c0[1] - a0[1]) - (b0[1] - a0[1]) * (c0[0] - a0[0])) > 1e-4: out.append(b0)
    return out
poly = clean(poly)

# ---------- 주 출입구: 첫 카메라 위치에서 가장 가까운, 바깥 벽에 붙은 문
al = json.loads((W / f"{ID}_align.json").read_text()); M = np.array(al["M"])
traj = np.loadtxt(W / f"{ID}.txt"); cam0 = (M[:3, :3] @ traj[0, 1:4] + M[:3, 3])[:2]
def wlen(k): return math.dist(walls0[k]["p1"], walls0[k]["p2"])
outer_doors = [d for d in doors0 if d["wall"] in (ring or walls0) and wlen(d["wall"]) >= 1.0]
if not outer_doors:  # 12.09: SpatialLM이 문을 못 찾음(S101·S103·S106) 또는 문 붙은 벽이 너무 짧음(S102) → 첫 카메라에서 가장 가까운 바깥 벽에 추정 문 (conf 0.1)
    cand = [k for k in (ring or walls0) if wlen(k) >= 1.0]
    def segd(k):
        p1, p2 = np.array(walls0[k]["p1"]), np.array(walls0[k]["p2"]); u = (p2 - p1) / np.linalg.norm(p2 - p1)
        s_ = np.clip(np.dot(cam0 - p1, u), 0.45, np.linalg.norm(p2 - p1) - 0.45); return np.linalg.norm(p1 + u * s_ - cam0), (p1 + u * s_).tolist()
    k = min(cand, key=lambda k: segd(k)[0])
    syn = {"wall": k, "c": segd(k)[1], "z": 1.05, "w": 0.9, "h": 2.1, "synthetic": True}; doors0.append(syn); outer_doors = [syn]
    warn.append("entrance_uncertain")
# 12.09: 첫 카메라가 방 안에서 시작하는 영상이 있어(S107) → 문·창 폭 합이 가장 큰 바깥 벽(가게 앞면)의 문, 그 벽 가운데에 가장 가까운 것
ow = {}
for d in [x for x in doors0 + wins0 if x["wall"] in (ring or walls0) and wlen(x["wall"]) >= 1.0]: ow[d["wall"]] = ow.get(d["wall"], 0) + d["w"]
front = max((w for w in ow if any(d["wall"] == w for d in outer_doors)), key=lambda w: ow[w])
fm = (np.array(walls0[front]["p1"]) + walls0[front]["p2"]) / 2
ent = min([d for d in outer_doors if d["wall"] == front], key=lambda d: math.dist(d["c"], fm))
if len(outer_doors) > 1: warn.append("entrance_uncertain")
ew = walls0[ent["wall"]]
# 안쪽 방향: 벽 중점에서 방 중심 쪽 법선
cx, cy = np.mean(poly, axis=0)
dx, dy = ew["p2"][0] - ew["p1"][0], ew["p2"][1] - ew["p1"][1]; L = math.hypot(dx, dy)
nrm = np.array([-dy / L, dx / L]); mid = (np.array(ew["p1"]) + ew["p2"]) / 2
if np.dot(nrm, np.array([cx, cy]) - mid) < 0: nrm = -nrm
th = math.atan2(1, 0) - math.atan2(nrm[1], nrm[0]); th = round(th / (math.pi / 2)) * (math.pi / 2)  # 90° 단위
R = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
P_rot = np.array(poly) @ R.T
ent_y = float((np.array(ew["p1"]) @ R.T)[1])
t = np.array([-P_rot[:, 0].min(), -ent_y])
def T(p): return (np.asarray(p, float) @ R.T + t)
def r2(v): return [round(float(x), 3) for x in v]
poly_s = [r2(p) for p in T(poly)]
for p in poly_s:  # 출입구 벽 줄은 정확히 0
    if abs(p[1]) < 0.02: p[1] = 0.0
poly_s = [[p[0], max(p[1], 0.0)] for p in poly_s]
ceil_h = round(float(np.median([w["h"] for w in walls0.values()])), 2)

# ---------- 벽
names = sorted(walls0, key=lambda k: int(k.split("_")[1]))
wall_id = {k: f"wall_{i}" for i, k in enumerate(names)}
walls = []
for k in names:
    w = walls0[k]; p1, p2 = r2(T(w["p1"])), r2(T(w["p2"]))
    if k == ent["wall"]: p1[1] = p2[1] = 0.0
    nb = "inner" if k not in ring else ("street" if k == ent["wall"] else "unit")
    walls.append({"id": wall_id[k], "p1": p1, "p2": p2, "h": round(w["h"], 2), "thickness": round(w["t"] if w["t"] > 0 else T0, 3),
                  "material": None, "neighbor": nb, "conf": CONF0})
Wd = {w["id"]: w for w in walls}

# 벽 끝점이 윤곽 밖이면 (방 안 벽이 바깥으로 삐져나옴) 윤곽 안으로 당김
from shapely.geometry import Polygon, Point, LineString, box
room = Polygon(poly_s)
for w in walls:
    for key in ("p1", "p2"):
        p = Point(w[key])
        if not room.buffer(1e-6).contains(p):
            q = room.exterior.interpolate(room.exterior.project(p)); w[key] = r2([q.x, q.y])

short = {w["id"] for w in walls if math.dist(w["p1"], w["p2"]) < 0.05 and w["id"] != wall_id[ent["wall"]]}
walls = [w for w in walls if w["id"] not in short]; Wd = {w["id"]: w for w in walls}
wall_id = {k: v for k, v in wall_id.items() if v not in short}

# 12.14: 방을 가로지르는 가짜 벽 빼기 (S103·S104). 카메라가 뚫고 지나갔고 + 1.5 m 위에 점이 거의 없을 때만. 문을 지나간 진짜 벽은 위쪽에 점이 있어 남음
cam = T((traj[:, 1:4] @ M[:3, :3].T + M[:3, 3])[:, :2])
kfp = [np.load(f).reshape(-1, 3) for f in sorted((W / "kf").glob(f"{ID}_*_al.npy"))]
kfp = np.concatenate([x[np.isfinite(x[:, 0]) & (x[:, 2] > 1.5) & (x[:, 2] < 2.3)] for x in kfp]) if kfp else np.zeros((0, 3))
kfp = kfp[:, :2] @ R.T + t; ghost = set()
for w in walls:
    if w["neighbor"] != "inner" or w["id"] == wall_id[ent["wall"]] or not len(kfp) or len(cam) < 2: continue
    p1, p2 = np.array(w["p1"]), np.array(w["p2"]); L = float(np.linalg.norm(p2 - p1)); u = (p2 - p1) / L
    if not LineString(cam).crosses(LineString([p1, p2])): continue
    s_ = (kfp - p1) @ u; e_ = np.abs((kfp - p1) @ np.array([-u[1], u[0]])); nb = max(1, int(L / 0.1))
    hit = np.bincount(np.minimum((s_[(e_ < 0.12) & (s_ > 0) & (s_ < L)] / L * nb).astype(int), nb - 1), minlength=nb)
    if (hit >= 5).mean() < GHOST: ghost.add(w["id"])
walls = [w for w in walls if w["id"] not in ghost]; Wd = {w["id"]: w for w in walls}
wall_id = {k: v for k, v in wall_id.items() if v not in ghost}

# ---------- 열림 (문·창)
openings = []; n = {"door": 0, "window": 0}
for kind, src in (("door", doors0), ("window", wins0)):
    for d in src:
        if d["wall"] not in wall_id: continue
        w = Wd[wall_id[d["wall"]]]; p1, p2 = np.array(w["p1"]), np.array(w["p2"]); L = float(np.linalg.norm(p2 - p1))
        if L < 0.3: continue
        u = (p2 - p1) / L; c = T(d["c"]); off = float(np.dot(c - p1, u))
        ww = math.floor(min(d["w"], L - 0.004) * 1000) / 1000; off = round(min(max(off, ww / 2 + 0.001), L - ww / 2 - 0.001), 3)  # 반올림해도 벽 안
        sill = 0.0 if kind == "door" else max(0.0, d["z"] - d["h"] / 2)
        hh = min(d["h"], w["h"] - sill)
        o = {"id": f"{kind}_{n[kind]}", "type": kind, "wall": w["id"], "offset": round(off, 3), "w": round(ww, 3), "h": round(hh, 3),
             "sill": round(sill, 3), "conf": CONF0}
        if d.get("synthetic"): o["conf"] = 0.1
        if kind == "door": o.update({"is_entrance": d is ent, "glazed": False})
        openings.append(o); n[kind] += 1

# ---------- 기둥·물체 (인식 → 종류 ID, 공간 스키마 2장 표)
TABLE = {"table", "dining_table", "coffee_table", "side_table", "dining_table", "desk", "bar_table", "counter_table"}
CHAIR = {"chair", "dining_chair", "stool", "bar_stool", "armchair", "office_chair"}
MAP = {"sofa": "sofa", "couch": "sofa", "cabinet": "shelf", "cupboard": "shelf", "shelf": "shelf", "bookcase": "shelf", "bookshelf": "shelf", "storage": "shelf",
       "counter": "counter", "showcase": "showcase", "plant": "plant", "potted_plant": "plant", "curtain": "curtain", "rug": "rug", "carpet": "rug",
       "chandelier": "pendant_light", "pendant_lamp": "pendant_light", "pendant_light": "pendant_light", "speaker": "speaker"}
columns, objects, cnt, dropped = [], [], {}, []
for b in boxes0:
    c = T(b["c"][:2]); rot = (math.degrees(b["ang"] + th)) % 360; rot = round(rot / 90) * 90 % 360
    sx, sy, sz = b["s"]
    if b["cls"] == "column":
        if rot % 180 == 90: sx, sy = sy, sx
        cb = box(c[0] - sx / 2, c[1] - sy / 2, c[0] + sx / 2, c[1] + sy / 2)
        if room.contains(cb): columns.append({"id": f"column_{len(columns)}", "center": r2(c), "size": r2([sx, sy]), "h": ceil_h, "conf": CONF0})
        continue
    if b["cls"] in TABLE: typ = "bar_table" if sz >= 0.9 else ("table_2" if min(sx, sy) < 0.9 and max(sx, sy) < 0.9 else "table_4")
    elif b["cls"] in CHAIR: typ = "armchair" if min(sx, sy) >= 0.65 else "seat_single"
    else: typ = MAP.get(b["cls"])
    if typ is None: dropped.append(b["cls"]); continue
    fw, fd = (sy, sx) if rot % 180 == 90 else (sx, sy)
    if not room.contains(box(c[0] - fw / 2, c[1] - fd / 2, c[0] + fw / 2, c[1] + fd / 2)): dropped.append(b["cls"] + "(방 밖)"); continue
    z = (ceil_h - 0.6 - sz / 2) if typ == "pendant_light" else sz / 2
    i = cnt.get(typ, 0); cnt[typ] = i + 1
    objects.append({"id": f"{typ}_{i}", "type": typ, "model": None, "center": r2([c[0], c[1], z]), "size": r2([sx, sy, sz]),
                    "rot_z": rot, "color": None, "conf": CONF0})

# ---------- 넓이
A = round(room.area, 2)
glass = sum(o["w"] * o["h"] for o in openings if o["type"] in ("window", "glass_front"))
wood = sum(o["w"] * o["h"] for o in openings if o["type"] == "door" and not o["glazed"])
per = sum(math.dist(w["p1"], w["p2"]) * w["h"] * (2 if w["neighbor"] == "inner" else 1) for w in walls)
if not best: warn = warn  # 윤곽을 못 닫음 → occluded_wall 이미 들어감
warn.append("area_unknown")
space = {
    "meta": {"store_id": ID, "version": 1, "source": "video", "recon": "mast3r_slam+spatiallm", "scale_method": "none",
             "created": "2026-12-09", "id_spec": "v2.1", "schema": "space_json_v1.9 (12.08)"},
    "room": {"polygon": poly_s, "area_m2": A, "ceiling_h": ceil_h, "ceiling_h_conf": CONF0, "volume_m3": round(A * ceil_h, 1),
             "surfaces_area": {"floor": A, "ceiling": A, "wall": round(per - glass - wood, 1), "glass": round(glass, 1)}, "above": "unknown"},
    "walls": walls, "openings": openings, "columns": columns, "objects": objects,
    "surfaces": {"floor": None, "ceiling": None, "floor_conf": None, "ceiling_conf": None, "floor_color": None, "wall_color": None, "ceiling_color": None},
    "lighting": {"brightness": 0, "warmth": 0}, "fixtures": [], "zones": [],
    "building": {"use": None, "floor": None, "area_registered_m2": None, "violation": None},
    "quality": {"area_check_ratio": None, "warnings": sorted(set(warn))},
}
sys.path.insert(0, str(REPO_C1))
import zones as Z
space["zones"] = Z.zones_json(Z.zone_geoms(space))
(OUT / f"{ID}_space.json").write_text(json.dumps(space, ensure_ascii=False, indent=1), encoding="utf-8")

# ---------- 키프레임: 점 지도 공간 좌표로 + 보이는 벽
fr = json.loads((W / "kf" / "frames.json").read_text())
segs = [(w["id"], np.array(w["p1"]), np.array(w["p2"]), w["h"]) for w in walls]
kfs = []
for f in fr["frames"]:
    name = f["image"][:-4]
    X = np.load(W / "kf" / f"{name}_al.npy"); conf = np.load(W / "kf" / f"{name}_conf.npy")
    xy = X[..., :2].reshape(-1, 2) @ R.T + t; X2 = np.concatenate([xy.reshape(X.shape[0], X.shape[1], 2), X[..., 2:3]], axis=2)
    np.save(OUT / f"{name}.npy", X2.astype(np.float16)); np.save(OUT / f"{name}_conf.npy", conf.astype(np.float32))
    for s in ("", "_orig"): shutil.copy(W / "kf" / f"{name}{s}.jpg", OUT / f"{name}{s}.jpg")
    V = X2.reshape(-1, 3); V = V[np.isfinite(V[:, 0])]
    seen = []
    for wid, p1, p2, h in segs:
        L = np.linalg.norm(p2 - p1); u = (p2 - p1) / L; nn = np.array([-u[1], u[0]])
        d = V[:, :2] - p1; along = d @ u; perp = np.abs(d @ nn)
        k = int(((perp < 0.15) & (along > -0.05) & (along < L + 0.05) & (V[:, 2] > 0.05) & (V[:, 2] < h)).sum())
        if k >= max(300, 0.01 * len(V)): seen.append((k, wid))
    g = {kk: f[kk] for kk in ("image", "original", "orig_width", "orig_height", "width", "height", "scale", "crop_x", "crop_y")}
    g["walls"] = [wid for _, wid in sorted(seen, reverse=True)]
    g["time_s"] = f["time_s"]; g["match_diff"] = f["match_diff"]; g["valid_ratio"] = round(f["valid_px"] / f["px"], 3)
    kfs.append(g)
tr = {"store_id": ID, "source_video": f"{ID}.mp4", "note": a.note, "conf_threshold": CONF_TH, "keyframes": kfs}
(OUT / "transforms.json").write_text(json.dumps(tr, ensure_ascii=False, indent=1), encoding="utf-8")

# ---------- 그림 (확인용)
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
fig, ax = plt.subplots(figsize=(7, 7)); ax.fill(*np.array(poly_s + [poly_s[0]]).T, color="#f2ede4")
for w in walls:
    ax.plot([w["p1"][0], w["p2"][0]], [w["p1"][1], w["p2"][1]], color="k" if w["neighbor"] != "inner" else "tab:orange", lw=2)
    ax.text(*(np.add(w["p1"], w["p2"]) / 2), w["id"].split("_")[1], fontsize=7, color="b")
for o in openings:
    w = Wd[o["wall"]]; p1, p2 = np.array(w["p1"]), np.array(w["p2"]); u = (p2 - p1) / np.linalg.norm(p2 - p1)
    a0, b0 = p1 + u * (o["offset"] - o["w"] / 2), p1 + u * (o["offset"] + o["w"] / 2)
    ax.plot([a0[0], b0[0]], [a0[1], b0[1]], color="red" if o.get("is_entrance") else ("tab:green" if o["type"] == "door" else "tab:cyan"), lw=5)
for o in objects:
    fw, fd = (o["size"][1], o["size"][0]) if o["rot_z"] % 180 == 90 else o["size"][:2]
    ax.add_patch(plt.Rectangle((o["center"][0] - fw / 2, o["center"][1] - fd / 2), fw, fd, fill=False, ec="tab:purple"))
    ax.text(o["center"][0], o["center"][1], o["type"], fontsize=6, ha="center")
c0 = T(cam0); ax.plot(*c0, "r*", ms=12)
ax.set_aspect("equal"); ax.set_title(f"{ID}  {A} m2  ceil {ceil_h} m  (red = entrance, * = first camera)")
fig.savefig(OUT / f"{ID}_plan.png", dpi=110, bbox_inches="tight")

# ---------- 검사
import subprocess
r = subprocess.run([sys.executable, str(REPO_VAL / "validate_space.py"), str(OUT / f"{ID}_space.json")], capture_output=True, text=True, encoding="utf-8", env={**__import__("os").environ, "PYTHONUTF8": "1"})
print(ID, "면적", A, "천장", ceil_h, "벽", len(walls), "(고리", len(ring), ") 열림", len(openings), "물체", len(objects), "기둥", len(columns),
      "뺀 것", dropped, "가짜 벽", sorted(ghost), "경고", space["quality"]["warnings"])
print("키프레임", len(kfs), "보이는 벽 없는 것", sum(1 for k in kfs if not k["walls"]))
print("검사:", r.returncode, (r.stdout + r.stderr).strip()[-1500:])
