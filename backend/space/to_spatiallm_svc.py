"""서비스 앞단과 같은 코드로 합성 학습 데이터 만들기 (12.06, 혁준: 학습 데이터 만드는 코드 = 서비스 앞단)
입력 점구름은 정답을 쓰지 않음:
  recon_auto.sh 결과(신뢰도 3 거름) → align_for_spatiallm.align (4단계: 위쪽 z·벽 축·바닥 0, 바닥 아래/천장 위 자름)
  → 크기만 정답 배율(서비스에선 전용면적×k로 맞출 자리, 5단계) → SpatialLM inference 와 같은 정리(2.5cm 격자 + 잡점 nb15 std2.0)
정답 배치(라벨)만 정답 카메라를 써서 맞춘 좌표로 옮김:
  x_맞춤 = s·M_R·x_복원 + s·M_t,  x_복원 = R_gt^T (x_정답 − t_gt) / s_gt   (s = s_gt: 정답 크기)
  → x_맞춤 = M_R R_gt^T (x_정답 − t_gt) + s_gt·M_t
학습 때 SpatialLM이 크기 ±25%·방향 무작위 흔들기를 하므로 여기선 정답 크기 그대로 둠.
사용: python to_spatiallm_svc.py <합성 render 폴더(spec·cam)> <복원 폴더(<id>.ply·<id>.txt)> <출력 폴더> --tag v2 [--check 5] [--ids a,b]
  v1.1 (12.07): --flat <다시 복원 폴더>  복원 폴더가 ply/·txt/·json/ 로 나뉜 옛 복원(정답 렌즈값, 혁준 결정으로 그대로 씀).
        다시 복원(synth_rerecon/v11)이 있으면 점수 높은 쪽을 씀. used = old / rerecon
출력: pcd/<tag>_<id>.ply, layout/<tag>_<id>.txt, manifest.csv (id·tag·점수·덮음·사용 설정·크기 배율·위쪽 기울기 등)
"""
import sys, os, json, csv, glob, argparse
import numpy as np
import open3d as o3d
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from align_for_spatiallm import align
from to_spatiallm import load_ply, save_ply, CLASS, draw

GRID = 32.0 / 1280  # 2.5cm (SpatialLM)


def umeyama(X, Y):
    mx, my = X.mean(0), Y.mean(0); Xc, Yc = X - mx, Y - my
    U, S, Vt = np.linalg.svd(Yc.T @ Xc / len(X)); d = np.sign(np.linalg.det(U @ Vt))
    E = np.diag([1, 1, d]); R = U @ E @ Vt; s = (S * np.diag(E)).sum() / (Xc ** 2).sum(1).mean()
    return s, R, my - s * R @ mx


def cleanup(P, C):
    """SpatialLM inference.py cleanup_pcd 와 같음: voxel_down_sample(2.5cm) → remove_statistical_outlier(15, 2.0)"""
    pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(P)); pc.colors = o3d.utility.Vector3dVector(C)
    pc = pc.voxel_down_sample(GRID); pc, _ = pc.remove_statistical_outlier(15, std_ratio=2.0)
    return np.asarray(pc.points), (np.asarray(pc.colors) * 255).round().astype(np.uint8)


def layout_lines(sp, f, yaw):
    """정답 spec → SpatialLM layout 줄, 좌표는 f(정답 xyz) 로 옮김, 각도는 yaw 더함"""
    L = []; wid = {}
    for i, w in enumerate(sp["walls"]):
        wid[w["id"]] = i
        a = f([*w["p1"], 0.0]); b = f([*w["p2"], 0.0])
        L.append(f"wall_{i}=Wall({a[0]:.3f},{a[1]:.3f},{a[2]:.3f},{b[0]:.3f},{b[1]:.3f},{b[2]:.3f},{w['h']:.3f},{w.get('thickness', 0.2):.3f})")
    nd = nw = 0; walls = {w["id"]: w for w in sp["walls"]}
    for o in sp["openings"]:
        w = walls.get(o["wall"])
        if w is None: continue
        p1, p2 = np.array(w["p1"], float), np.array(w["p2"], float); u = (p2 - p1) / np.linalg.norm(p2 - p1)
        c2 = p1 + u * o["offset"]; c = f([c2[0], c2[1], o.get("sill", 0.0) + o["h"] / 2])
        if o["type"] == "door":
            L.append(f"door_{nd}=Door(wall_{wid[o['wall']]},{c[0]:.3f},{c[1]:.3f},{c[2]:.3f},{o['w']:.3f},{o['h']:.3f})"); nd += 1
        else:
            L.append(f"window_{nw}=Window(wall_{wid[o['wall']]},{c[0]:.3f},{c[1]:.3f},{c[2]:.3f},{o['w']:.3f},{o['h']:.3f})"); nw += 1
    nb = 0
    for o in sp["objects"]:
        cls = CLASS.get(o["type"])
        if cls is None: continue
        c = f(o["center"]); sx, sy, sz = o["size"]
        r = (np.radians(o["rot_z"]) + yaw + np.pi) % (2 * np.pi) - np.pi
        L.append(f"bbox_{nb}=Bbox({cls},{c[0]:.3f},{c[1]:.3f},{c[2]:.3f},{r:.4f},{sx:.3f},{sy:.3f},{sz:.3f})"); nb += 1
    H = sp["room"]["h"]
    for col in sp.get("columns", []):
        h = col.get("h", H); c = f([col["center"][0], col["center"][1], h / 2])
        r = (yaw + np.pi) % (2 * np.pi) - np.pi
        L.append(f"bbox_{nb}=Bbox(column,{c[0]:.3f},{c[1]:.3f},{c[2]:.3f},{r:.4f},{col['size'][0]:.3f},{col['size'][1]:.3f},{h:.3f})"); nb += 1
    return L


def src(sid, a):
    """→ (ply, txt, 점수, used, coverage, retake) 또는 None"""
    if a.flat is None:
        if not os.path.exists(f"{a.rec}/{sid}.ply"): return None
        aj = json.load(open(f"{a.rec}/{sid}.auto.json"))
        js = f"{a.rec}/json/{sid}.json"; sc = json.load(open(js)).get("shell_or_obj_within_10cm_pct") if os.path.exists(js) else ""
        return f"{a.rec}/{sid}.ply", f"{a.rec}/{sid}.txt", sc, aj.get("used"), aj.get("coverage"), aj.get("retake")
    c = []
    for d, nm in ((a.rec, "old"), (a.flat, "rerecon")):
        if os.path.exists(f"{d}/ply/{sid}.ply") and os.path.exists(f"{d}/json/{sid}.json"):
            sc = json.load(open(f"{d}/json/{sid}.json")).get("shell_or_obj_within_10cm_pct") or 0
            c.append((sc, f"{d}/ply/{sid}.ply", f"{d}/txt/{sid}.txt", nm))
    if not c: return None
    sc, ply, txt, nm = max(c)
    return ply, txt, sc, nm, "", ""


def one(sid, a, ply, txt):
    sp = json.load(open(f"{a.syn}/spec/{sid}.json", encoding="utf-8")); cam = json.load(open(f"{a.syn}/cam/{sid}.json"))
    tr = np.loadtxt(txt, ndmin=2)
    if len(tr) < 3: raise RuntimeError(f"키프레임 {len(tr)}개")
    fi = np.clip(np.round(tr[:, 0] * cam["fps"] * 2).astype(int), 0, len(cam["frames"]) - 1)
    s, Rg, tg = umeyama(tr[:, 1:4], np.array([cam["frames"][i]["pos"] for i in fi]))
    P0, C0 = load_ply(ply)
    P, C, M, info = align(P0, C0, tr)                    # 서비스 4단계 (정답 안 씀)
    P = P * s                                            # 5단계 자리: 크기만 정답 배율
    P, C = cleanup(P, C)                                 # SpatialLM inference 정리
    MR, Mt = M[:3, :3], M[:3, 3]
    A = MR @ Rg.T
    f = lambda x: A @ (np.asarray(x, float) - tg) + s * Mt
    yaw = float(np.arctan2(A[1, 0], A[0, 0]))
    tilt = float(np.degrees(np.arccos(np.clip(A[2, 2], -1, 1))))
    L = layout_lines(sp, f, yaw)
    return sp, P, C, L, s, tilt, info


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("syn"); ap.add_argument("rec"); ap.add_argument("out")
    ap.add_argument("--tag", required=True); ap.add_argument("--check", type=int, default=0); ap.add_argument("--ids", default=""); ap.add_argument("--flat", default=None)
    a = ap.parse_args()
    for d in ("pcd", "layout", "check"): os.makedirs(f"{a.out}/{d}", exist_ok=True)
    man = f"{a.out}/manifest.csv"; done = set()
    if os.path.exists(man): done = {r["id"] for r in csv.DictReader(open(man, encoding="utf-8"))}
    new = not os.path.exists(man)
    fo = open(man, "a", newline="", encoding="utf-8"); wr = csv.writer(fo)
    if new: wr.writerow(["id", "tag", "seed", "score10", "used", "coverage", "retake", "points", "gt_scale", "tilt_deg", "ceiling_h", "plan", "messy", "furnished", "n_bbox", "split"])
    if a.ids: ids = a.ids.split(",")
    elif a.flat is not None: ids = sorted(os.path.basename(p)[:-4] for p in glob.glob(f"{a.rec}/ply/*.ply"))
    else: ids = sorted(os.path.basename(p)[:-10] for p in glob.glob(f"{a.rec}/*.auto.json"))
    nchk = 0
    for sid in ids:
        uid = f"{a.tag}_{sid}"
        if uid in done: continue
        r = src(sid, a)
        if r is None: continue
        ply, txt, sc, used, cov, retake = r
        try:
            sp, P, C, L, s, tilt, info = one(sid, a, ply, txt)
            save_ply(f"{a.out}/pcd/{uid}.ply", P.astype(np.float32), C)
            open(f"{a.out}/layout/{uid}.txt", "w", newline="\n").write("\n".join(L) + "\n")
            split = "val" if sp["seed"] % 20 == 7 else "train"  # 번호 기준 → 같은 번호 v12·v2 는 같은 쪽
            wr.writerow([uid, a.tag, sp["seed"], sc, used, cov, retake, len(P), round(s, 4), round(tilt, 2),
                         round(info["ceiling_h"] * s, 3), sp.get("plan", "rect"), int(bool(sp.get("camera", {}).get("habits"))),
                         int(sp.get("furnished", True)), sum(l.startswith("bbox") for l in L), split]); fo.flush()
            if nchk < a.check:
                draw_aligned(f"{a.out}/check/{uid}.png", P, L, uid); nchk += 1
            print(uid, len(P), "점, 기울기", round(tilt, 2), flush=True)
        except Exception as e:
            print(uid, "실패", e, flush=True)


def draw_aligned(path, P, L, title):
    import re, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 7))
    m = (P[:, 2] > 0.3) & (P[:, 2] < np.percentile(P[:, 2], 95) - 0.2)
    ax.scatter(P[m, 0], P[m, 1], s=0.2, c="gray", alpha=0.3)
    for l in L:
        v = [float(x) for x in re.findall(r"[-\d.]+", l.split("(", 1)[1])] if not l.startswith("bbox") else None
        if l.startswith("wall"): ax.plot([v[0], v[3]], [v[1], v[4]], "b-", lw=2)
        elif l.startswith("bbox"):
            q = l.split("(", 1)[1].rstrip(")").split(","); x, y, _, r, sx, sy = map(float, q[1:7])
            R = np.array([[np.cos(r), -np.sin(r)], [np.sin(r), np.cos(r)]])
            b = (np.array([[-1, -1], [1, -1], [1, 1], [-1, 1], [-1, -1]]) * [sx / 2, sy / 2]) @ R.T + [x, y]
            ax.plot(b[:, 0], b[:, 1], "r-", lw=1)
    ax.set_aspect("equal"); ax.set_title(f"{title} (gray=service-aligned recon, blue=GT wall, red=GT bbox)", fontsize=8)
    fig.savefig(path, dpi=90); plt.close(fig)


if __name__ == "__main__":
    main()
