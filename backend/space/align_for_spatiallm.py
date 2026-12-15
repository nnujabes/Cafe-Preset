"""MASt3R-SLAM 점구름 → SpatialLM 입력 (서비스 앞단 4단계, 학습 변환도 같은 함수를 씀)
1) 이상점 제거 (nb 10, std 1.5)
2) z가 위 (바닥·천장 평면), 벽이 x·y축과 나란하게 (수직면 법선 방향의 90° 주기 최빈값)
3) 바닥 z=0, 크기는 MASt3R 미터 그대로
사용: python align_for_spatiallm.py <입력.ply> <키프레임.txt> <출력.ply>
함수: align(P, C, traj) → (P2, C2, M, info)   M: 4x4, 입력 좌표 → 맞춘 좌표 (자르기 전 점에도 그대로 적용됨)
원본(12.01): align_for_spatiallm.orig.py — 동작은 같고 함수로 나눔 + 평면 못 찾을 때 대비만 더함 (12.06)
12.07: 천장 안전장치(ceil_guard) — 천장 위 점이 2% 넘으면 위쪽 99.5% 높이를 천장으로 (천장 안 찍힌 영상에서 벽 윗부분 잘림 막기)
"""
import json, sys
import numpy as np
import open3d as o3d


def qmat(q):
    x, y, z, w = q
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)], [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)], [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])


def align(P0, C0, traj):
    C0 = np.asarray(C0, float)
    pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(np.asarray(P0, float)))
    pc.colors = o3d.utility.Vector3dVector(C0 / 255.0 if C0.size and C0.max() > 1 else C0)
    pc = pc.voxel_down_sample(0.01)
    pc, _ = pc.remove_statistical_outlier(nb_neighbors=10, std_ratio=1.5)

    # 위 방향 첫 추정: 키프레임 카메라 y축의 반대 (세로로 들고 찍음)
    up0 = -np.mean([qmat(r[4:8])[:, 1] for r in traj], axis=0); up0 /= np.linalg.norm(up0)

    # 수평 평면들로 위 방향 다듬기
    o3d.utility.random.seed(0)
    rest, ns, hs = pc.voxel_down_sample(0.03), [], []
    for _ in range(10):
        if len(rest.points) < 2000: break
        (a, b, c, d), inl = rest.segment_plane(0.03, 3, 3000)
        n = np.array([a, b, c]); n /= np.linalg.norm(n)
        if abs(n @ up0) > np.cos(np.radians(20)):
            if n @ up0 < 0: n, d = -n, -d
            ns.append(n * len(inl)); hs.append((-d, len(inl)))
        rest = rest.select_by_index(inl, invert=True)
    up = np.sum(ns, 0) if ns else up0.copy(); up /= np.linalg.norm(up)

    # up → z 회전
    z = np.array([0, 0, 1.0]); v = np.cross(up, z); s = np.linalg.norm(v); c = up @ z
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    R1 = np.eye(3) + K + K @ K * ((1 - c) / (s * s)) if s > 1e-8 else np.eye(3)
    P = np.asarray(pc.points) @ R1.T

    # 벽 방향: 수직면 법선의 방위각, 90° 주기 최빈값
    tmp = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(P)).voxel_down_sample(0.03)
    tmp.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=0.1, max_nn=30))
    N = np.asarray(tmp.normals)
    vert = np.abs(N[:, 2]) < 0.15
    ang = np.arctan2(N[vert, 1], N[vert, 0])
    hist, edges = np.histogram(np.mod(ang, np.pi / 2), bins=180, range=(0, np.pi / 2))
    hist = np.convolve(np.r_[hist[-5:], hist, hist[:5]], np.ones(5) / 5, "same")[5:-5]
    theta = edges[np.argmax(hist)] + (edges[1] - edges[0]) / 2
    cz, sz = np.cos(-theta), np.sin(-theta)
    R2 = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    P = P @ R2.T

    # 바닥 z = 0 (가장 낮은 큰 수평면). 평면이 없으면 아래쪽 1%
    heights = sorted(h for h, _ in hs)
    floor_up = heights[0] if heights else float(np.percentile(P[:, 2], 1))
    ceil = (heights[-1] - floor_up) if len(heights) > 1 else float(np.percentile(P[:, 2], 99) - floor_up)
    P[:, 2] -= floor_up
    # 12.07 안전장치: 천장이 안 찍힌 영상에선 탁자·카운터 윗면을 천장으로 잡아 벽 윗부분을 잘랐음 (ScanNet++ 8장면).
    # 천장으로 잡은 면 + 0.5m 위에 점이 2% 넘게 있으면 진짜 천장이 아님 → 위쪽 99.5% 높이를 천장으로 봄
    ceil_guard = bool(np.mean(P[:, 2] > ceil + 0.5) > 0.02)
    if ceil_guard: ceil = float(np.percentile(P[:, 2], 99.5))
    keep =(P[:, 2] > -0.15) & (P[:, 2] < ceil + 0.5)  # 바닥 아래 0.15m·천장 위 0.5m 밖은 버림 (창밖·반사). 12.06: 천장 위 0.15→0.5 (S107 천장 아래 보·턱을 천장으로 잡아 진짜 천장 점 1.2% 잘림)
    P = P[keep]
    xy0 = P[:, :2].min(0)
    P[:, :2] -= xy0  # ScanNet처럼 x, y ≥ 0
    M = np.eye(4); M[:3, :3] = R2 @ R1; M[:3, 3] = [-xy0[0], -xy0[1], -floor_up]
    C = np.asarray(pc.colors)[keep]
    info = {"points": int(len(P)), "ceiling_h": round(float(ceil), 3), "wall_dir_deg": round(float(np.degrees(theta)), 1),
            "n_hplanes": len(hs), "ceil_guard": ceil_guard, "extent_xy": np.round(P[:, :2].max(0), 2).tolist()}
    return P, C, M, info


if __name__ == "__main__":
    src, traj_path, dst = sys.argv[1:4]
    pc = o3d.io.read_point_cloud(src)
    P, C, M, info = align(np.asarray(pc.points), np.asarray(pc.colors), np.loadtxt(traj_path))
    out = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(P))
    out.colors = o3d.utility.Vector3dVector(C)
    o3d.io.write_point_cloud(dst, out)
    info["M"] = np.round(M, 6).tolist()
    json.dump(info, open(dst.replace(".ply", "_align.json"), "w"))
    print(info)
