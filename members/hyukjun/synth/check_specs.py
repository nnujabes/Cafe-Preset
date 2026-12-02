"""설계도만 만들어 검사 (렌더 없음): 카메라 회전 속도, 카메라와 카운터·기둥 거리, 소파·기둥 겹침, 카운터가 입구 앞을 막는지
사용: python check_specs.py   (train 0~999, val 10000~10199, test 20000~20199)
"""
import sys, numpy as np
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import gen_spec
def corners(cx, cy, w, d, rot):
    a = np.radians(rot); c, s = np.cos(a), np.sin(a)
    return np.array([[cx + c * x - s * y, cy + s * x + c * y] for x, y in [(-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2)]])
def dist_pts_rect(P, cx, cy, w, d, rot):
    a = np.radians(rot); c, s = np.cos(a), np.sin(a); dx, dy = P[:,0]-cx, P[:,1]-cy
    lx, ly = c*dx + s*dy, -s*dx + c*dy
    qx, qy = np.maximum(np.abs(lx) - w/2, 0), np.maximum(np.abs(ly) - d/2, 0)
    return np.hypot(qx, qy)
def rect_overlap(A, B):  # 분리축
    for poly in (A, B):
        for i in range(4):
            e = poly[(i+1)%4] - poly[i]; n = np.array([-e[1], e[0]])
            pa, pb = A @ n, B @ n
            if pa.max() <= pb.min() + 1e-6 or pb.max() <= pa.min() + 1e-6: return False
    return True
seeds = list(range(0, 1000)) + list(range(10000, 10200)) + list(range(20000, 20200))
rate_over = []; near = []; sofa_col = []; counter_door = []; maxr = []; mind = []
for sd in seeds:
    sp = gen_spec.make_spec(sd); cam = sp["camera"]["frames"]
    y = np.array([f["yaw"] for f in cam]); r = np.abs(np.diff(y)) * 15; maxr.append(r.max())
    if r.max() > 45: rate_over.append((sd, round(r.max())))
    P = np.array([f["pos"][:2] for f in cam])
    big = [o for o in sp["objects"] if o["type"] in ("counter", "showcase", "storage")]
    obs = [(o["center"][0], o["center"][1], o["size"][0], o["size"][1], o["rot_z"]) for o in big] + \
          [(c["center"][0], c["center"][1], c["size"][0], c["size"][1], 0) for c in sp["columns"]]
    dmin = min([dist_pts_rect(P, *b).min() for b in obs], default=9); mind.append(dmin)
    if dmin < 0.25: near.append((sd, round(dmin, 2)))
    for o in sp["objects"]:
        if o["type"] == "sofa":
            A = corners(o["center"][0], o["center"][1], o["size"][0], o["size"][1], o["rot_z"])
            for c in sp["columns"]:
                if rect_overlap(A, corners(c["center"][0], c["center"][1], c["size"][0], c["size"][1], 0)): sofa_col.append(sd)
    door = next(x for x in sp["openings"] if x["id"] == "door_0")
    dpts = np.array([[door["offset"] + t, 0.0] for t in np.linspace(-door["w"]/2, door["w"]/2, 9)])
    for o in big:
        if dist_pts_rect(dpts, o["center"][0], o["center"][1], o["size"][0], o["size"][1], o["rot_z"]).min() < 0.9: counter_door.append(sd)
print("scenes", len(seeds))
print("yaw rate >45/s:", len(rate_over), rate_over[:5], "| max", round(max(maxr)), "p99", round(np.percentile(maxr, 99)))
print("camera <0.25m from counter/showcase/storage/column:", len(near), near[:5], "| p1 dist", round(np.percentile(mind, 1), 2))
print("sofa-column overlap:", len(set(sofa_col)), sorted(set(sofa_col))[:5])
print("counter/showcase within 0.9m of door:", len(set(counter_door)), sorted(set(counter_door))[:5])
