"""MASt3R-SLAM 복원 결과를 RoomPlan(아이폰 라이다) 치수와 비교.
사용: python compare_roomplan.py <복원 이름> <RoomPlan assets/Mesh 폴더>

보는 것 (벽 하나하나를 뽑는 건 SpatialLM 몫이라 여기선 방 전체 크기만):
- 천장고: 바닥 평면과 천장 평면 사이 거리  ↔ RoomPlan 벽 높이
- 바닥 크기: 위 방향에 수직으로 투영한 점들의 두 주축 길이 (1~99% 범위) ↔ RoomPlan 바닥 박스
- 바닥 면적 ↔ RoomPlan 바닥 다각형 면적
- 크기 보정(설계서 방식): s = √(정답 면적 ÷ 복원 면적)을 곱한 뒤 천장고·바닥 크기를 다시 비교
"""
import json, pathlib, re, sys
import numpy as np
import open3d as o3d

name, mesh_dir = sys.argv[1], pathlib.Path(sys.argv[2])
root = pathlib.Path.home() / "work" / "MASt3R-SLAM" / "logs" / name

# ---------- 정답 (RoomPlan)
def usda_mesh(p):
    t = p.read_text()
    pts = re.search(r"point3f\[\] points = \[(.*?)\]", t, re.S).group(1)
    v = np.array([list(map(float, m)) for m in re.findall(r"\(([-\d.e]+), ([-\d.e]+), ([-\d.e]+)\)", pts)])
    idx = np.array(list(map(int, re.search(r"faceVertexIndices = \[(.*?)\]", t, re.S).group(1).split(","))))
    return v, idx.reshape(-1, 3)

fv, ff = usda_mesh(mesh_dir / "Floors" / "Floor0.usda")
top = [f for f in ff if np.allclose(fv[f][:, 2], 0)]
gt_area = sum(0.5 * abs(np.cross(fv[b] - fv[a], fv[c] - fv[a])[2]) for a, b, c in top)
top_pts = fv[np.abs(fv[:, 2]) < 1e-6][:, :2]
gt_dims = sorted((top_pts.max(0) - top_pts.min(0)).round(2).tolist(), reverse=True)
walls = {}
for p in sorted((mesh_dir / "Walls").rglob("Wall*.usda")):
    v, _ = usda_mesh(p)
    v = v[:8]
    walls[p.stem] = round(float(v[:, 0].max() - v[:, 0].min()), 2)
    if p.stem == "Wall0":
        gt_h = round(float(v[:, 1].max() - v[:, 1].min()), 2)

# ---------- 복원
pc = o3d.io.read_point_cloud(str(root / f"{name}.ply")).voxel_down_sample(0.02)
pc, _ = pc.remove_statistical_outlier(nb_neighbors=20, std_ratio=2.0)
P = np.asarray(pc.points)

# 위 방향 첫 추정: 키프레임 카메라 y축(영상 아래쪽)의 반대. 세로로 들고 찍으므로 대체로 중력 방향
traj = np.loadtxt(root / f"{name}.txt")
def qmat(q):
    x, y, z, w = q
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                     [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                     [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])
up0 = -np.mean([qmat(r[4:8])[:, 1] for r in traj], axis=0)
up0 /= np.linalg.norm(up0)

# 평면을 여러 개 찾고, 위 방향과 25° 안인 평면 = 바닥·천장 후보
rest = pc
horiz = []
for _ in range(8):
    if len(rest.points) < 2000:
        break
    (a, b, c, d), inl = rest.segment_plane(distance_threshold=0.03, ransac_n=3, num_iterations=2000)
    n = np.array([a, b, c]); n /= np.linalg.norm(n)
    if abs(n @ up0) > np.cos(np.radians(25)):
        if n @ up0 < 0:
            n, d = -n, -d
        horiz.append((n, d, len(inl)))
    rest = rest.select_by_index(inl, invert=True)

up = up0
res = {"name": name}
if horiz:
    up = np.mean([h[0] * h[2] for h in horiz], axis=0); up /= np.linalg.norm(up)
    heights = sorted(-h[1] for h in horiz)  # 위 방향 좌표
    res["horizontal_planes_m"] = [round(h, 2) for h in heights]
    if len(heights) >= 2:
        res["ceiling_h_m"] = round(heights[-1] - heights[0], 2)

# 바닥 크기: 위 방향에 수직인 평면으로 투영 → 주축 두 개
e1 = np.cross(up, [1, 0, 0]);  e1 = e1 if np.linalg.norm(e1) > 0.1 else np.cross(up, [0, 1, 0]); e1 /= np.linalg.norm(e1)
e2 = np.cross(up, e1)
Q = np.c_[P @ e1, P @ e2]
Q -= Q.mean(0)
_, _, vt = np.linalg.svd(Q, full_matrices=False)
R = Q @ vt.T
lo, hi = np.percentile(R, 1, axis=0), np.percentile(R, 99, axis=0)
dims = sorted((hi - lo).round(2).tolist(), reverse=True)
res["floor_dims_m"] = dims
# 면적: 2D 격자(10cm)에서 점이 있는 칸의 외곽을 채운 넓이 ≈ 볼록 껍질 대신 직사각형 근사
area = float(np.prod(hi - lo))
res["floor_area_rect_m2"] = round(area, 1)

s = (gt_area / area) ** 0.5
res["scale_by_area"] = round(s, 3)
gt = {"ceiling_h_m": gt_h, "floor_dims_m": gt_dims, "floor_area_m2": round(gt_area, 1), "walls_m": walls}

def err(a, b):
    return f"{(a - b) / b * 100:+.1f}%"

out = {"gt": gt, "recon": res, "error_raw": {}, "error_area_scaled": {}}
if "ceiling_h_m" in res:
    out["error_raw"]["ceiling_h"] = err(res["ceiling_h_m"], gt_h)
    out["error_area_scaled"]["ceiling_h"] = err(res["ceiling_h_m"] * s, gt_h)
for i in range(2):
    out["error_raw"][f"floor_dim{i}"] = err(dims[i], gt_dims[i])
    out["error_area_scaled"][f"floor_dim{i}"] = err(dims[i] * s, gt_dims[i])
out["error_raw"]["floor_area"] = err(area, gt_area)

json.dump(out, open(pathlib.Path.home() / "work" / "measure" / name / "vs_roomplan.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
