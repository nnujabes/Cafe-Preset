"""conf 포함 ply → 기준 이상인 점만 남긴 ply (x y z rgb). 사용: python filter_conf.py in.ply out.ply 기준"""
import sys, numpy as np
from plyfile import PlyData, PlyElement
v = PlyData.read(sys.argv[1])["vertex"].data; th = float(sys.argv[3])
k = v[v["conf"] > th]
a = np.empty(len(k), dtype=[("x", "f4"), ("y", "f4"), ("z", "f4"), ("red", "u1"), ("green", "u1"), ("blue", "u1")])
for n in a.dtype.names: a[n] = k[n]
PlyData([PlyElement.describe(a, "vertex")], text=False).write(sys.argv[2])
print(f"{th}: {len(k)}/{len(v)}")
