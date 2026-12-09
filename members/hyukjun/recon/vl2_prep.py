"""VL 2단계 준비 (12.09 혁준). recon_kf.sh 결과 폴더 → 서비스 좌표 맞추기(align) → 키프레임 점 지도도 같은 M으로.
사용: python vl2_prep.py <폴더> <ID> <영상.mp4>
출력: <폴더>/<ID>_aligned.ply, <ID>_align.json, kf/<ID>_0000.{jpg,_orig.jpg,_al.npy,_conf.npy}, kf/frames.json
"""
import json, sys, pathlib
import numpy as np, cv2, open3d as o3d
sys.path.insert(0, "/mnt/d/cafe-preset/recon_tools")  # 학습 변환과 같은 align
from align_for_spatiallm import align
d, ID, vid = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3]
pc = o3d.io.read_point_cloud(str(d / f"{ID}.ply")); traj = np.loadtxt(d / f"{ID}.txt")
P, C, M, info = align(np.asarray(pc.points), np.asarray(pc.colors), traj)
out = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(P)); out.colors = o3d.utility.Vector3dVector(C)
o3d.io.write_point_cloud(str(d / f"{ID}_aligned.ply"), out)
info["M"] = np.round(M, 6).tolist(); json.dump(info, open(d / f"{ID}_align.json", "w"))
kd = d / "kf"; kd.mkdir(exist_ok=True)
cap = cv2.VideoCapture(vid); fps = cap.get(cv2.CAP_PROP_FPS); nfr = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
frames = []
for i, f in enumerate(sorted((d / f"{ID}_kf").glob("*.npz"))):
    z = np.load(f); X = z["pts"]; h, w = X.shape[:2]
    Xa = X.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]; Xa = Xa.reshape(h, w, 3).astype(np.float32)
    conf = z["conf"].astype(np.float32); Xa[conf <= 3] = np.nan
    name = f"{ID}_{i:04d}"
    np.save(kd / f"{name}_al.npy", Xa); np.save(kd / f"{name}_conf.npy", conf)
    img = z["img"]; cv2.imwrite(str(kd / f"{name}.jpg"), cv2.cvtColor(img, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 95])
    t = float(traj[i, 0]) * 2  # txt 시각은 subsample 2 기준 → 실제 초
    # 원본 프레임: t 주변 ±3프레임에서 키프레임과 가장 닮은 것
    best = None; c = int(round(t * fps))
    for k in range(max(0, c - 3), min(nfr - 1, c + 3) + 1):
        cap.set(cv2.CAP_PROP_POS_FRAMES, k); ok, fr = cap.read()
        if not ok: continue
        oh, ow = fr.shape[:2]; s = max(h, w) / max(oh, ow)
        sm = cv2.resize(fr, (int(round(ow * s)), int(round(oh * s))), interpolation=cv2.INTER_AREA)
        cx = (sm.shape[1] - w) // 2; cy = (sm.shape[0] - h) // 2
        diff = float(np.abs(sm[cy:cy + h, cx:cx + w].astype(float) - cv2.cvtColor(img, cv2.COLOR_RGB2BGR)).mean()) if sm.shape[0] >= h and sm.shape[1] >= w else 999
        if best is None or diff < best[0]: best = (diff, k, fr, s, cx, cy)
    diff, k, fr, s, cx, cy = best
    cv2.imwrite(str(kd / f"{name}_orig.jpg"), fr, [cv2.IMWRITE_JPEG_QUALITY, 95])
    frames.append({"image": f"{name}.jpg", "original": f"{name}_orig.jpg", "orig_width": fr.shape[1], "orig_height": fr.shape[0],
                   "width": w, "height": h, "scale": round(s, 6), "crop_x": float(cx), "crop_y": float(cy), "walls": None,
                   "time_s": round(k / fps, 3), "match_diff": round(diff, 2),
                   "valid_px": int(np.isfinite(Xa[..., 0]).sum()), "px": h * w})
json.dump({"store_id": ID, "fps": fps, "frames": frames}, open(kd / "frames.json", "w"), indent=1)
print(ID, info, "키프레임", len(frames), "match_diff 최대", max(f["match_diff"] for f in frames))
