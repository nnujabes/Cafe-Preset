"""ScanNet++ → SpatialLM 학습 데이터 (서비스 앞단 그대로, 12.06)
1) 결과 고르기 = 서비스 규칙(recon_auto.sh)과 같게, 정답 안 씀:
   recon_auto 결과(scannetpp_auto, scannetpp_pc2_auto: *.auto.json)가 있으면 그것.
   없으면 설정별 결과(scannetpp_cfgs, scannetpp_pc2_cfgs): 0.2가 영상 80% 이상 덮으면 0.2, 아니면 0.25(더 덮을 때), 0.2 실패면 0.25.
   덮음 = 마지막 키프레임 시각 / (영상 길이/2)  (recon_auto 와 같은 계산). 덮음 < 0.8 이면 retake=1 (서비스는 다시 찍어 달라고 함 → 학습에서 뺌)
2) 입력 점구름 = to_spatiallm_svc 와 같음: align(4단계) → 크기만 정답 배율 → SpatialLM 정리(2.5cm + 잡점)
3) 라벨 = ScanNet++ 정답(메시 좌표, z 위) → 맞춘 좌표:
   복원→정답 = 카메라 Sim3 + ICP(크기 포함, cmp_icp 와 같음)  (라벨 옮길 때만 정답 씀)
   벽: 'wall' 인스턴스 꼭짓점을 위에서 본 2D에서 RANSAC 직선으로 나눔(5cm, 0.5m 이상, 0.6m 넘게 비면 끊음), 높이 = 바닥~95% 높이, 두께 0.1
   문·창: obb (door·double door / window·french window), 가장 가까운 벽(0.5m 안)에 붙임
   가구: category_map.map_class 로 7종, obb → 중심·돌림각·크기
   acc10_gt·comp10_gt: 라벨 맞춤 품질(정답 메시 10cm 안 비율) — 망가진 복원(1ae9 등) 거를 때 참고만
   보이는 것만: 상자(10cm 넓힌) 안 복원 점 30개 이상 / 벽 선 위 점 중 20% 이상이 복원 점 20cm 안
사용: python to_spatiallm_scannetpp.py <출력 폴더> [--ids a,b] [--check 5] [--list 장면목록]
"""
import sys, os, json, csv, glob, argparse, re
import numpy as np
import cv2
from plyfile import PlyData
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from align_for_spatiallm import align
from to_spatiallm import load_ply, save_ply
from to_spatiallm_svc import cleanup, umeyama, draw_aligned
from category_map import map_class

D = "/mnt/d/cafe-preset"; R = f"{D}/data/recon"; PREP = f"{D}/data/scannetpp/prep"; SD = f"{D}/data/scannetpp/data/data"
COV = 0.8
DOOR = {"door", "double door"}; WIN = {"window", "french window"}


def coverage(txt, vid):
    t = np.loadtxt(txt, ndmin=2)
    c = cv2.VideoCapture(vid); dur = c.get(cv2.CAP_PROP_FRAME_COUNT) / max(c.get(cv2.CAP_PROP_FPS), 1) / 2
    return (min(1.0, t[-1, 0] / dur) if len(t) else 0.0), len(t)


def pick(sid):
    """서비스 규칙으로 고름 → (출처, ply, txt, used, coverage) 또는 None"""
    vid = f"{PREP}/video/{sid}.mp4"
    for name in ("scannetpp_auto", "scannetpp_pc2_auto", "scannetpp_pc2_auto2"):  # 12.07 auto2 = PC2 남은 27장면
        aj = f"{R}/{name}/{sid}.auto.json"
        if os.path.exists(aj) and os.path.exists(f"{R}/{name}/{sid}.ply"):
            a = json.load(open(aj)); return name, f"{R}/{name}/{sid}.ply", f"{R}/{name}/{sid}.txt", a.get("used"), float(a.get("coverage", 0))
    for name in ("scannetpp_cfgs", "scannetpp_pc2_cfgs"):
        r = {}
        for k in ("k20", "k25"):
            b = f"{R}/{name}/exp_s2_st_{k}/{sid}"
            if os.path.exists(b + ".ply") and os.path.exists(b + ".txt") and os.path.getsize(b + ".txt") > 0:
                r[k] = (b + ".ply", b + ".txt", coverage(b + ".txt", vid)[0])
        if not r: continue
        if "k20" in r and (r["k20"][2] >= COV or "k25" not in r or r["k25"][2] <= r["k20"][2]): k = "k20"
        else: k = "k25"
        return name, r[k][0], r[k][1], k, r[k][2]
    return None


def gt_mesh(sid):
    v = PlyData.read(f"{SD}/{sid}/scans/mesh_aligned_0.05.ply")["vertex"]
    V = np.stack([v["x"], v["y"], v["z"]], 1).astype(float)
    seg = np.array(json.load(open(f"{SD}/{sid}/scans/segments.json"))["segIndices"])
    groups = json.load(open(f"{SD}/{sid}/scans/segments_anno.json"))["segGroups"]
    return V, seg, groups


def recon_to_gt(sid, P, tr, V):
    cam = json.load(open(f"{PREP}/cam/{sid}.json"))
    fi = np.clip(np.round(tr[:, 0] * cam["fps"] * 2).astype(int), 0, len(cam["frames"]) - 1)
    s, Rr, t = umeyama(tr[:, 1:4], np.array([cam["frames"][i]["pos"] for i in fi]))
    Q = P[np.random.default_rng(0).choice(len(P), min(len(P), 150000), replace=False)]
    Q = (s * (Rr @ Q.T)).T + t
    tree = cKDTree(V)
    for th in (0.5, 0.3, 0.2, 0.15, 0.1, 0.1, 0.1, 0.1):
        d, j = tree.query(Q); k = d < th
        if k.sum() < 100: break
        s2, R2, t2 = umeyama(Q[k], V[j[k]]); Q = (s2 * (R2 @ Q.T)).T + t2
        s, Rr, t = s2 * s, R2 @ Rr, s2 * (R2 @ t) + t2
    acc = float((tree.query(Q)[0] < 0.1).mean() * 100); comp = float((cKDTree(Q).query(V)[0] < 0.1).mean() * 100)
    return s, Rr, t, acc, comp


def wall_segments(XY, Z, z0):
    """한 벽 인스턴스 꼭짓점 → [(p1, p2, 높이)]"""
    # 12.06 고침: 처음엔 남은 점에서 아무 직선이나 잡아 사선 벽이 생김 → 가까운 두 점(0.3~2m)으로만 직선 후보,
    #  한 칸(10cm) 안에 점이 고르게 차 있어야(1m당 칸 채움 60% 이상) 벽 조각으로 인정, 높이 폭 1m 이상, 원래 점의 10% 밑이면 멈춤
    out = []; rng = np.random.default_rng(0); pts = np.c_[XY, Z]; n0 = len(pts)
    for _ in range(12):
        if len(pts) < max(200, 0.1 * n0): break
        best = None
        for _ in range(300):
            a = pts[rng.integers(len(pts)), :2]
            j = rng.integers(len(pts)); b = pts[j, :2]; u = b - a; L = np.linalg.norm(u)
            if not (0.3 <= L <= 2.0): continue
            u /= L; nrm = np.array([-u[1], u[0]])
            inl = np.abs((pts[:, :2] - a) @ nrm) < 0.05
            if best is None or inl.sum() > best[0].sum(): best = (inl, a, u)
        if best is None or best[0].sum() < 200: break
        inl, a, u = best; I = pts[inl]
        c = I[:, :2].mean(0); u = np.linalg.svd(I[:, :2] - c, full_matrices=False)[2][0]
        proj = (I[:, :2] - c) @ u; o = np.argsort(proj); proj, I = proj[o], I[o]
        cuts = np.where(np.diff(proj) > 0.3)[0] + 1
        for sp, si in zip(np.split(proj, cuts), np.split(I, cuts)):
            Ls = sp[-1] - sp[0]
            if Ls < 0.5 or len(si) < 50: continue
            fill = len(np.unique(np.floor((sp - sp[0]) / 0.1))) / (np.floor(Ls / 0.1) + 1)
            zr = np.percentile(si[:, 2], 95) - np.percentile(si[:, 2], 5)
            h = float(np.percentile(si[:, 2], 95) - z0)
            if fill >= 0.6 and zr >= 1.0 and h > 0.5: out.append((c + u * sp[0], c + u * sp[-1], h))
        pts = pts[~inl]
    return out


def obb_box(g):
    o = g["obb"]; A = np.array(o["normalizedAxes"], float).reshape(3, 3); L = np.array(o["axesLengths"], float)
    iv = int(np.argmax(np.abs(A[:, 2]))); hs = [i for i in range(3) if i != iv]
    yaw = float(np.arctan2(A[hs[0], 1], A[hs[0], 0]))
    return np.array(o["centroid"], float), yaw, float(L[hs[0]]), float(L[hs[1]]), float(L[iv])


def one(sid, out, check):
    pk = pick(sid)
    if pk is None: return None, "후보 없음"
    src, ply, txt, used, cov = pk
    tr = np.loadtxt(txt, ndmin=2)
    if len(tr) < 3: return None, f"키프레임 {len(tr)}"
    P0, C0 = load_ply(ply)
    V, seg, groups = gt_mesh(sid)
    s, Rg, tg, acc, comp = recon_to_gt(sid, P0, tr, V)
    P, C, M, info = align(P0, C0, tr)
    P = P * s; P, C = cleanup(P, C)
    A = M[:3, :3] @ Rg.T; Mt = M[:3, 3]
    f = lambda x: (A @ (np.asarray(x, float) - tg).T).T + s * Mt
    yaw0 = float(np.arctan2(A[1, 0], A[0, 0])); wrap = lambda r: (r + np.pi) % (2 * np.pi) - np.pi
    tree = cKDTree(P)
    # 바닥 높이 (정답 좌표)
    fl = [g for g in groups if g["label"] == "floor"]
    fz = float(np.median(V[np.isin(seg, sum([g["segments"] for g in fl], []))][:, 2])) if fl else float(np.percentile(V[:, 2], 1))
    L = []; walls = []
    for g in groups:
        if g["label"] != "wall": continue
        W = V[np.isin(seg, g["segments"])]
        for p1, p2, h in wall_segments(W[:, :2], W[:, 2], fz):
            a, b = f([[*p1, fz]])[0], f([[*p2, fz]])[0]
            line = a[None] + np.linspace(0, 1, 30)[:, None] * (b - a)[None] + np.array([0, 0, 1.0]) * min(h, 2.0) / 2
            if (tree.query(line)[0] < 0.2).mean() < 0.2: continue
            walls.append((a, b)); L.append(f"wall_{len(walls) - 1}=Wall({a[0]:.3f},{a[1]:.3f},{a[2]:.3f},{b[0]:.3f},{b[1]:.3f},{b[2]:.3f},{h:.3f},0.100)")
    nd = nw = nb = 0
    def near_wall(c):
        best = (None, 0.5)
        for i, (a, b) in enumerate(walls):
            u = b[:2] - a[:2]; t = np.clip((c[:2] - a[:2]) @ u / (u @ u), 0, 1); d = np.linalg.norm(a[:2] + t * u - c[:2])
            if d < best[1]: best = (i, d)
        return best[0]
    def seen(c, yaw, sx, sy, sz, n=30, pad=0.1):
        idx = tree.query_ball_point(c, r=0.5 * np.sqrt(sx * sx + sy * sy + sz * sz) + pad)
        if len(idx) < n: return False
        q = P[idx] - c; cr, sr = np.cos(-yaw), np.sin(-yaw)
        x = q[:, 0] * cr - q[:, 1] * sr; y = q[:, 0] * sr + q[:, 1] * cr
        return int(((np.abs(x) < sx / 2 + pad) & (np.abs(y) < sy / 2 + pad) & (np.abs(q[:, 2]) < sz / 2 + pad)).sum()) >= n
    for g in groups:
        lab = g["label"].strip().lower()
        if "obb" not in g: continue
        c0, yaw, sx, sy, sz = obb_box(g); c = f([c0])[0]; r = wrap(yaw + yaw0)
        if lab in DOOR or lab in WIN:
            wi = near_wall(c)
            if wi is None or not seen(c, r, max(sx, sy), max(min(sx, sy), 0.2), sz, n=20, pad=0.2): continue
            w = max(sx, sy)
            if w < 0.3: continue
            if lab in DOOR: L.append(f"door_{nd}=Door(wall_{wi},{c[0]:.3f},{c[1]:.3f},{c[2]:.3f},{w:.3f},{sz:.3f})"); nd += 1
            else: L.append(f"window_{nw}=Window(wall_{wi},{c[0]:.3f},{c[1]:.3f},{c[2]:.3f},{w:.3f},{sz:.3f})"); nw += 1
            continue
        cls = map_class(lab)
        if cls is None or not seen(c, r, sx, sy, sz, n=int(max(30, 40 * sx * sy))): continue  # 큰 상자는 바닥 넓이 1㎡당 40점 이상
        L.append(f"bbox_{nb}=Bbox({cls},{c[0]:.3f},{c[1]:.3f},{c[2]:.3f},{r:.4f},{sx:.3f},{sy:.3f},{sz:.3f})"); nb += 1
    uid = f"spp_{sid}"
    save_ply(f"{out}/pcd/{uid}.ply", P.astype(np.float32), C)
    open(f"{out}/layout/{uid}.txt", "w", newline="\n").write("\n".join(L) + "\n")
    if check: draw_aligned(f"{out}/check/{uid}.png", P, L, uid)
    tilt = float(np.degrees(np.arccos(np.clip(A[2, 2], -1, 1))))
    return [uid, "scannetpp", src, used, round(cov, 3), int(cov < COV), len(tr), len(P), round(s, 4), round(tilt, 2),
            round(info["ceiling_h"] * s, 3), len(walls), nd, nw, nb, round(acc, 1), round(comp, 1)], ""


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--ids", default=""); ap.add_argument("--check", type=int, default=0)
    ap.add_argument("--list", default=f"{D}/data/scannetpp/data/selected_150.txt")
    a = ap.parse_args()
    for d in ("pcd", "layout", "check"): os.makedirs(f"{a.out}/{d}", exist_ok=True)
    ids = a.ids.split(",") if a.ids else [l.strip() for l in open(a.list) if l.strip()]
    man = f"{a.out}/manifest.csv"; done = set(); new = not os.path.exists(man)
    if not new: done = {r["id"] for r in csv.DictReader(open(man, encoding="utf-8"))}
    fo = open(man, "a", newline="", encoding="utf-8"); w = csv.writer(fo)
    if new: w.writerow(["id", "tag", "source", "used", "coverage", "retake", "kf", "points", "gt_scale", "tilt_deg", "ceiling_h", "n_wall", "n_door", "n_window", "n_bbox", "acc10_gt", "comp10_gt"])
    nchk = 0
    for sid in ids:
        if f"spp_{sid}" in done: continue
        try:
            row, why = one(sid, a.out, nchk < a.check)
            if row is None: print(sid, "건너뜀", why, flush=True); continue
            w.writerow(row); fo.flush(); nchk += 1
            print(row, flush=True)
        except Exception as e:
            print(sid, "실패", repr(e), flush=True)


if __name__ == "__main__":
    main()
