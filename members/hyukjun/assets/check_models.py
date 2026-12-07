"""가구 모델 21개 검사 (3D 재료 가이드 1-2절). 파이썬 기본 모듈만 씀.
쓰기: python check_models.py [모델 폴더]   (기본 D:/cafe-preset/assets/models)
보는 것: 파일이 있는지, 크기가 사양표 ±3% 안인지, 원점(바닥 가운데), 면 수, 파일 크기 2MB, 재질 슬롯 이름.
glb는 +Y up(three.js)이라 x=w, y=h, z=d 로 읽음. Draco로 눌러도 accessor min/max로 크기를 봄.
"""
import json
import os
import struct
import sys

DIR = sys.argv[1] if len(sys.argv) > 1 else "D:/cafe-preset/assets/models"
TOL = 0.03
MAX_KB = 2048
SEAT, MID, BIG = 5000, 10000, 20000

# 이름: (w, d, h), 면 수 한도  — 가구 사양표 v1.0, 테이블은 상판 + 높이 0.72
SPEC = {}
for s in "AB":
    SPEC[f"seat_single_{s}"] = ((0.45, 0.50, 0.80), SEAT)
    SPEC[f"armchair_{s}"] = ((0.75, 0.75, 0.80), MID)
    SPEC[f"sofa_{s}"] = ((1.50, 0.80, 0.80), BIG)
    SPEC[f"bar_stool_{s}"] = ((0.40, 0.40, 0.75), SEAT)
    SPEC[f"table_2_{s}"] = ((0.70, 0.70, 0.72), BIG)
    SPEC[f"table_4_{s}"] = ((1.20, 0.80, 0.72), BIG)
    SPEC[f"bar_table_{s}"] = ((1.20, 0.50, 1.05), BIG)
    SPEC[f"shelf_{s}"] = ((1.00, 0.35, 1.80), BIG)
    SPEC[f"pendant_light_{s}"] = ((0.35, 0.35, 0.40), MID)
SPEC["counter"] = ((2.40, 0.70, 1.05), BIG)
SPEC["showcase"] = ((1.20, 0.70, 1.20), BIG)
SPEC["plant"] = ((0.50, 0.50, 1.20), BIG)
ROLES = ("body", "frame", "emissive", "glass")


def read_glb(path):
    with open(path, "rb") as f:
        magic, _, _ = struct.unpack("<4sII", f.read(12))
        assert magic == b"glTF", "glb 아님"
        n, kind = struct.unpack("<I4s", f.read(8))
        assert kind == b"JSON"
        return json.loads(f.read(n))


def bounds(g):
    """메시 노드의 POSITION min/max (노드 이동·크기까지, 회전은 없다고 봄)."""
    mn, mx = [1e9] * 3, [-1e9] * 3
    for node in g.get("nodes", []):
        if "mesh" not in node:
            continue
        if "rotation" in node and any(abs(a - b) > 1e-6 for a, b in zip(node["rotation"], (0, 0, 0, 1))):
            raise ValueError("노드에 회전이 남아 있음")
        t = node.get("translation", [0, 0, 0])
        s = node.get("scale", [1, 1, 1])
        for p in g["meshes"][node["mesh"]]["primitives"]:
            a = g["accessors"][p["attributes"]["POSITION"]]
            for i in range(3):
                mn[i] = min(mn[i], a["min"][i] * s[i] + t[i])
                mx[i] = max(mx[i], a["max"][i] * s[i] + t[i])
    return mn, mx


def tris(g):
    n = 0
    for m in g["meshes"]:
        for p in m["primitives"]:
            n += g["accessors"][p["indices"]]["count"] // 3 if "indices" in p else 0
    return n


def check(name):
    (w, d, h), lim = SPEC[name]
    path = f"{DIR}/{name}.glb"
    if not os.path.exists(path):
        return ["파일 없음"]
    errs = []
    g = read_glb(path)
    mn, mx = bounds(g)
    got = (mx[0] - mn[0], mx[2] - mn[2], mx[1] - mn[1])  # w, d, h
    for lab, a, b in zip("wdh", got, (w, d, h)):
        if abs(a - b) > TOL * b:
            errs.append(f"{lab} {a:.3f} (사양 {b})")
    if abs(mn[1]) > 0.005:
        errs.append(f"바닥이 0이 아님 ({mn[1]:.3f})")
    cx, cz = (mn[0] + mx[0]) / 2, (mn[2] + mx[2]) / 2
    if abs(cx) > 0.005 or abs(cz) > 0.005:
        errs.append(f"가운데가 원점이 아님 ({cx:.3f}, {cz:.3f})")
    t = tris(g)
    if t > lim:
        errs.append(f"면 {t} > {lim}")
    kb = os.path.getsize(path) / 1024
    if kb > MAX_KB:
        errs.append(f"{kb:.0f}KB > 2MB")
    names = [m.get("name", "") for m in g.get("materials", [])]
    if "body" not in names:
        errs.append("재질 body 없음")
    bad = [n for n in names if n.split("_")[0] not in ROLES]
    if bad:
        errs.append(f"재질 이름 {bad}")
    return errs


if __name__ == "__main__":
    fail = 0
    total = 0
    for name in SPEC:
        errs = check(name)
        p = f"{DIR}/{name}.glb"
        total += os.path.getsize(p) if os.path.exists(p) else 0
        print(("OK  " if not errs else "FAIL") + f" {name}" + ("" if not errs else ": " + "; ".join(errs)))
        fail += bool(errs)
    print(f"{len(SPEC) - fail}/{len(SPEC)} 통과, 전체 {total / 1024 / 1024:.1f}MB")
    sys.exit(1 if fail else 0)
