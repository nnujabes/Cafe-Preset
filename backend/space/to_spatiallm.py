"""합성 복원 결과 → SpatialLM 파인튜닝 형식 (pcd/*.ply + layout/*.txt + manifest.csv)

사용: python to_spatiallm.py <합성 데이터 폴더(spec·cam)> <복원 결과 폴더(ply·txt·json)> <출력 폴더> [--tag v12] [--check 5]

- 점구름: 복원 카메라 궤적 ↔ 정답 카메라로 Sim3(크기 포함) 맞춰 방 좌표(m, z 위)로 옮김
  → 방 범위 ±1m 밖 점 버림 → 2.5cm 격자로 줄임 (SpatialLM: 32m / 1280칸)
- 정답: 설계도 벽(wall), 문(door), 창·유리 전면(window), 가구·기둥(bbox). 단위 m, 각도 rad
- manifest.csv: 장면별 점수(가구포함10cm)·버전·막 찍기 여부 → 품질 거르기·나누기에 씀
- --check N: 처음 N장면은 위에서 본 그림(점 + 정답 상자)을 <출력>/check/ 에 저장
"""
import sys, os, json, re, csv, glob, argparse
import numpy as np

GRID = 32.0 / 1280  # 2.5cm
CLASS = {"counter": "counter", "table": "table", "chair": "chair", "sofa": "sofa",
         "showcase": "showcase", "storage": "storage", "column": "column"}


def load_ply(p):
    raw = open(p, "rb").read(); e = raw.index(b"end_header\n") + 11
    hdr = raw[:e].decode(); n = int(re.search(r"element vertex (\d+)", hdr).group(1))
    props = re.findall(r"property (\w+) (\w+)", hdr); tm = {"float": "f4", "double": "f8", "uchar": "u1", "int": "i4"}
    dt = np.dtype([(nm, tm[ty]) for ty, nm in props]); v = np.frombuffer(raw[e:e + n * dt.itemsize], dt)
    P = np.stack([v["x"], v["y"], v["z"]], 1).astype(np.float64)
    C = np.stack([v["red"], v["green"], v["blue"]], 1) if "red" in v.dtype.names else np.full((n, 3), 128, np.uint8)
    ok = np.isfinite(P).all(1)
    return P[ok], C[ok]


def save_ply(p, P, C):
    a = np.empty(len(P), dtype=[("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("red", "u1"), ("green", "u1"), ("blue", "u1")])
    a["x"], a["y"], a["z"] = P.T; a["red"], a["green"], a["blue"] = C.T
    hdr = ("ply\nformat binary_little_endian 1.0\nelement vertex %d\nproperty float x\nproperty float y\nproperty float z\n"
           "property uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n" % len(P)).encode()
    open(p, "wb").write(hdr + a.tobytes())


def umeyama(X, Y):
    mx, my = X.mean(0), Y.mean(0); Xc, Yc = X - mx, Y - my
    U, S, Vt = np.linalg.svd(Yc.T @ Xc / len(X)); d = np.sign(np.linalg.det(U @ Vt))
    E = np.diag([1, 1, d]); R = U @ E @ Vt; s = (S * np.diag(E)).sum() / (Xc ** 2).sum(1).mean()
    return s, R, my - s * R @ mx


def to_room(sid, syn, rec, stride=2):
    """cmp_recon.py 와 같은 방법: 키프레임 시간 → 정답 카메라 위치로 Sim3"""
    cam = json.load(open(f"{syn}/cam/{sid}.json"))
    tr = np.loadtxt(f"{rec}/txt/{sid}.txt")
    fi = np.clip(np.round(tr[:, 0] * cam["fps"] * stride).astype(int), 0, len(cam["frames"]) - 1)
    s, R, t = umeyama(tr[:, 1:4], np.array([cam["frames"][i]["pos"] for i in fi]))
    P, C = load_ply(f"{rec}/ply/{sid}.ply")
    return (s * (R @ P.T)).T + t, C


def voxel(P, C, g=GRID):
    k = np.floor(P / g).astype(np.int64)
    _, idx = np.unique(k, axis=0, return_index=True)
    return P[idx], C[idx]


def layout_lines(sp):
    H = sp["room"]["h"]; L = []; wid = {}
    for i, w in enumerate(sp["walls"]):
        wid[w["id"]] = i
        (ax, ay), (bx, by) = w["p1"], w["p2"]
        L.append(f"wall_{i}=Wall({ax:.3f},{ay:.3f},0.000,{bx:.3f},{by:.3f},0.000,{w['h']:.3f},{w.get('thickness', 0.2):.3f})")
    nd = nw = 0
    walls = {w["id"]: w for w in sp["walls"]}
    for o in sp["openings"]:
        w = walls.get(o["wall"])
        if w is None: continue
        p1, p2 = np.array(w["p1"], float), np.array(w["p2"], float); u = (p2 - p1) / np.linalg.norm(p2 - p1)
        c = p1 + u * o["offset"]; z = o.get("sill", 0.0) + o["h"] / 2
        if o["type"] == "door":
            L.append(f"door_{nd}=Door(wall_{wid[o['wall']]},{c[0]:.3f},{c[1]:.3f},{z:.3f},{o['w']:.3f},{o['h']:.3f})"); nd += 1
        else:  # window, glass_front
            L.append(f"window_{nw}=Window(wall_{wid[o['wall']]},{c[0]:.3f},{c[1]:.3f},{z:.3f},{o['w']:.3f},{o['h']:.3f})"); nw += 1
    nb = 0
    for o in sp["objects"]:
        cls = CLASS.get(o["type"])
        if cls is None: continue
        (x, y, z), (sx, sy, sz) = o["center"], o["size"]
        L.append(f"bbox_{nb}=Bbox({cls},{x:.3f},{y:.3f},{z:.3f},{np.radians(o['rot_z']):.4f},{sx:.3f},{sy:.3f},{sz:.3f})"); nb += 1
    for c in sp.get("columns", []):
        h = c.get("h", H)
        L.append(f"bbox_{nb}=Bbox(column,{c['center'][0]:.3f},{c['center'][1]:.3f},{h / 2:.3f},0.0000,{c['size'][0]:.3f},{c['size'][1]:.3f},{h:.3f})"); nb += 1
    return L


def draw(path, P, sp):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 7))
    m = (P[:, 2] > 0.2) & (P[:, 2] < sp["room"]["h"] - 0.2)
    ax.scatter(P[m, 0], P[m, 1], s=0.2, c="gray", alpha=0.3)
    for w in sp["walls"]:
        ax.plot([w["p1"][0], w["p2"][0]], [w["p1"][1], w["p2"][1]], "b-", lw=2)
    for o in sp["objects"]:
        (x, y, _), (sx, sy, _) = o["center"], o["size"]; a = np.radians(o["rot_z"])
        R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
        q = (np.array([[-1, -1], [1, -1], [1, 1], [-1, 1], [-1, -1]]) * [sx / 2, sy / 2]) @ R.T + [x, y]
        ax.plot(q[:, 0], q[:, 1], "r-", lw=1)
    ax.set_aspect("equal"); ax.set_title(f"{sp['store_id']}  (gray=recon, blue=GT wall, red=GT furniture)", fontsize=8)
    fig.savefig(path, dpi=90); plt.close(fig)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("syn"); ap.add_argument("rec"); ap.add_argument("out")
    ap.add_argument("--tag", default=""); ap.add_argument("--check", type=int, default=0)
    a = ap.parse_args()
    for d in ("pcd", "layout", "check"): os.makedirs(f"{a.out}/{d}", exist_ok=True)
    man = f"{a.out}/manifest.csv"; done = set()
    if os.path.exists(man): done = {r["id"] for r in csv.DictReader(open(man, encoding="utf-8"))}
    f = open(man, "a", newline="", encoding="utf-8"); wr = csv.writer(f)
    if not done: wr.writerow(["id", "tag", "score10", "shell10", "points", "plan", "messy", "furnished", "n_bbox", "split"])
    ids = sorted(os.path.basename(p)[:-5] for p in glob.glob(f"{a.rec}/json/*.json"))
    nchk = 0
    for sid in ids:
        if sid in done or not os.path.exists(f"{a.rec}/ply/{sid}.ply"): continue
        try:
            sp = json.load(open(f"{a.syn}/spec/{sid}.json", encoding="utf-8")); js = json.load(open(f"{a.rec}/json/{sid}.json"))
            P, C = to_room(sid, a.syn, a.rec)
            W, D, H = sp["room"]["w"], sp["room"]["d"], sp["room"]["h"]
            k = (P[:, 0] > -1) & (P[:, 0] < W + 1) & (P[:, 1] > -1) & (P[:, 1] < D + 1) & (P[:, 2] > -0.5) & (P[:, 2] < H + 0.5)
            P, C = voxel(P[k], C[k])
            save_ply(f"{a.out}/pcd/{sid}.ply", P, C)
            L = layout_lines(sp); open(f"{a.out}/layout/{sid}.txt", "w").write("\n".join(L) + "\n")
            habits = sp.get("camera", {}).get("habits", [])
            split = "val" if sp["seed"] % 20 == 7 else "train"  # 약 5%
            wr.writerow([sid, a.tag, js.get("shell_or_obj_within_10cm_pct"), js.get("shell_within_10cm_pct"), len(P),
                         sp.get("plan", "rect"), int(bool(habits)), int(sp.get("furnished", True)), sum(l.startswith("bbox") for l in L), split])
            f.flush()
            if nchk < a.check: draw(f"{a.out}/check/{sid}.png", P, sp); nchk += 1
            print(sid, len(P), "점", js.get("shell_or_obj_within_10cm_pct"), flush=True)
        except Exception as e:
            print(sid, "실패", e, flush=True)


if __name__ == "__main__":
    main()
