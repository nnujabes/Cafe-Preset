"""합성 장면 복원 vs 정답: 키프레임 카메라 위치로 Sim3 맞춤 → 크기·궤적 오차, 점구름 → 방 크기·벽면 거리
사용: python cmp_recon.py <store_id> <MASt3R-SLAM 결과 폴더(txt·ply)> <합성 데이터 폴더(spec·cam)> [건너뛰기=2]
"""
import sys, json, re, numpy as np
sid, logdir, root = sys.argv[1], sys.argv[2], sys.argv[3]
spec = json.load(open(f"{root}/spec/{sid}.json", encoding="utf-8")); cam = json.load(open(f"{root}/cam/{sid}.json"))
W, D, H = spec["room"]["w"], spec["room"]["d"], spec["room"]["h"]
tr = np.loadtxt(f"{logdir}/{sid}.txt")
STRIDE = int(sys.argv[4]) if len(sys.argv) > 4 else 2  # MP4 읽기는 건너뛴 뒤 번호 / fps 가 시간
fi = np.clip(np.round(tr[:, 0] * cam["fps"] * STRIDE).astype(int), 0, len(cam["frames"]) - 1)
est = tr[:, 1:4]; gt = np.array([cam["frames"][i]["pos"] for i in fi])
def umeyama(X, Y):
    mx, my = X.mean(0), Y.mean(0); Xc, Yc = X - mx, Y - my
    U, S, Vt = np.linalg.svd(Yc.T @ Xc / len(X)); d = np.sign(np.linalg.det(U @ Vt))
    E = np.diag([1, 1, d]); R = U @ E @ Vt; s = (S * np.diag(E)).sum() / (Xc ** 2).sum(1).mean()
    return s, R, my - s * R @ mx
s, R, t = umeyama(est, gt)
ate = np.linalg.norm((s * (R @ est.T)).T + t - gt, axis=1)
# 점구름 (binary ply, x y z 앞 3개 float)
raw = open(f"{logdir}/{sid}.ply", "rb").read(); hdr_end = raw.index(b"end_header\n") + 11
hdr = raw[:hdr_end].decode(); n = int(re.search(r"element vertex (\d+)", hdr).group(1))
props = re.findall(r"property (\w+) (\w+)", hdr); tmap = {"float": "f4", "double": "f8", "uchar": "u1", "int": "i4"}
dt = np.dtype([(nm, tmap[ty]) for ty, nm in props]); v = np.frombuffer(raw[hdr_end:hdr_end + n * dt.itemsize], dt)
P = np.stack([v["x"], v["y"], v["z"]], 1).astype(float); P = (s * (R @ P.T)).T + t
inside = (P[:, 0] > -0.3) & (P[:, 0] < W + 0.3) & (P[:, 1] > -0.3) & (P[:, 1] < D + 0.3) & (P[:, 2] > -0.3) & (P[:, 2] < H + 0.3)
Q = P[inside]
dshell = np.min(np.abs(np.stack([Q[:, 0], W - Q[:, 0], Q[:, 1], D - Q[:, 1], Q[:, 2], H - Q[:, 2]], 1)), 1)
# 가구·기둥 박스 근처 점은 따로 (박스 표면 10cm 안)
boxes = [(o["center"], o["size"], o["rot_z"]) for o in spec["objects"]] + [([c["center"][0], c["center"][1], H / 2], [c["size"][0], c["size"][1], H], 0) for c in spec["columns"]]
boxes += [([(w["p1"][0] + w["p2"][0]) / 2, (w["p1"][1] + w["p2"][1]) / 2, w["h"] / 2], [abs(w["p2"][0] - w["p1"][0]) + w["thickness"], abs(w["p2"][1] - w["p1"][1]) + w["thickness"], w["h"]], 0) for w in spec.get("inner_walls", [])]  # v2.1 가벽 (12.07)
near_obj = np.zeros(len(Q), bool)
for (cx, cy, cz), (sx, sy, sz), rz in boxes:
    a = np.radians(rz); c, si = np.cos(a), np.sin(a); dx, dy = Q[:, 0] - cx, Q[:, 1] - cy
    lx, ly = c * dx + si * dy, -si * dx + c * dy
    near_obj |= (np.abs(lx) < sx / 2 + 0.1) & (np.abs(ly) < sy / 2 + 0.1) & (np.abs(Q[:, 2] - cz) < sz / 2 + 0.1)
pct = lambda a, q: float(np.percentile(a, q))
ext = {k: round(pct(Q[:, i], 99) - pct(Q[:, i], 1), 2) for i, k in enumerate("wdh")}
r = {"scene": sid, "gt_room": [W, D, H], "keyframes": len(tr), "frames_span": [int(fi.min()), int(fi.max())], "of_frames": len(cam["frames"]),
     "sim3_scale": round(float(s), 3), "cam_err_mean_m": round(float(ate.mean()), 3), "cam_err_max_m": round(float(ate.max()), 3),
     "points": n, "inside_room_pct": round(100 * inside.mean(), 1),
     "shell_or_obj_within_10cm_pct": round(100 * ((dshell < 0.1) | near_obj).mean(), 1),
     "shell_within_10cm_pct": round(100 * (dshell < 0.1).mean(), 1), "shell_median_cm": round(100 * float(np.median(dshell[~near_obj])), 1),
     "extent_1_99pct": ext}
print(json.dumps(r, ensure_ascii=False, indent=1))
