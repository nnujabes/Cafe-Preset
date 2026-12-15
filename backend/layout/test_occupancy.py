"""점유 지도 시험 (합성): 복원 점구름을 정답 카메라로 Sim3 맞춤 → 가구를 "모르는 물체"로 두고 찾는지, C1 이 피하는지.

사용: python test_occupancy.py <seed> <복원 폴더(ply·txt)> [--out 폴더]
"""
import argparse
import json
import pathlib
import sys

import numpy as np
from shapely.ops import unary_union

import layout
import occupancy as O
import synth_to_space as S
import zones as Z

SYN = pathlib.Path("C:/Users/user/data/synth_v11eval")


def umeyama(X, Y):
    mx, my = X.mean(0), Y.mean(0)
    Xc, Yc = X - mx, Y - my
    U, Sg, Vt = np.linalg.svd(Yc.T @ Xc / len(X))
    d = np.sign(np.linalg.det(U @ Vt))
    E = np.diag([1, 1, d])
    R = U @ E @ Vt
    s = (Sg * np.diag(E)).sum() / (Xc ** 2).sum(1).mean()
    return s, R, my - s * R @ mx


def read_ply_xyz(path):
    """binary little endian ply → (N,3) (plyfile 없이)."""
    import re
    raw = open(path, "rb").read()
    end = raw.index(b"end_header\n") + 11
    hdr = raw[:end].decode()
    n = int(re.search(r"element vertex (\d+)", hdr).group(1))
    tmap = {"float": "f4", "double": "f8", "uchar": "u1", "int": "i4"}
    dt = np.dtype([(nm, "<" + tmap[ty]) for ty, nm in re.findall(r"property (\w+) (\w+)", hdr)])
    v = np.frombuffer(raw[end:end + n * dt.itemsize], dt)
    return np.stack([v["x"], v["y"], v["z"]], 1).astype(float)


def aligned_points(sid, logdir, stride=2):
    cam = json.load(open(SYN / "cam" / f"{sid}.json"))
    tp = pathlib.Path(logdir) / f"{sid}.txt"
    if not tp.exists() or tp.stat().st_size == 0:  # _c3 폴더의 txt 는 WSL 링크라 윈도에서 못 읽음 → 원래 폴더
        tp = pathlib.Path(str(logdir).rsplit("_c", 1)[0]) / f"{sid}.txt"
    tr = np.loadtxt(tp)
    fi = np.clip(np.round(tr[:, 0] * cam["fps"] * stride).astype(int), 0, len(cam["frames"]) - 1)
    s, R, t = umeyama(tr[:, 1:4], np.array([cam["frames"][i]["pos"] for i in fi]))
    P = read_ply_xyz(pathlib.Path(logdir) / f"{sid}.ply")
    return (s * (R @ P.T)).T + t


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("seed", type=int)
    ap.add_argument("logdir")
    ap.add_argument("--out")
    a = ap.parse_args()
    sid = f"synth_{a.seed:05d}"
    spec = json.loads((SYN / "spec" / f"{sid}.json").read_text(encoding="utf-8"))
    space = S.convert(spec)  # 카운터·쇼케이스만 앎, 나머지 가구는 모르는 물체
    pts = aligned_points(sid, a.logdir)
    obs = O.unknown_obstacles(pts, space)
    gt = [Z.obj_poly(o) for o in spec["objects"] if o["type"] not in ("counter", "showcase")]
    gt_u = unary_union(gt) if gt else None
    ob_u = unary_union(O.obstacle_polys(obs)) if obs else None
    if gt_u is not None and ob_u is not None:
        recall = gt_u.intersection(ob_u).area / gt_u.area
        false = ob_u.difference(gt_u.buffer(0.15)).area
        print(f"{sid}: 정답 가구 {len(gt)}개 {gt_u.area:.1f}㎡ / 찾은 덩어리 {len(obs)}개 {ob_u.area:.1f}㎡ / 정답 넓이 중 찾은 비율 {recall:.0%} / 정답 밖 {false:.1f}㎡")
    else:
        print(f"{sid}: 정답 가구 {len(gt)}개, 찾은 덩어리 {len(obs)}개 {0 if ob_u is None else ob_u.area:.1f}㎡")
    req = {"purpose": {"stay": "meeting"}, "style": "industrial", "seats": None}
    sp2, cands, _ = layout.make_candidates(space, req, obstacles=O.obstacle_polys(obs))
    if gt_u is not None:
        for c in cands:
            hit = sum(1 for f in c["furniture"] if f["type"] not in ("counter", "showcase", "pendant_light")
                      and Z.obj_poly(f).intersection(gt_u).area > 0.01)
            print(f"  후보 {c['candidate_id']}: 좌석 {c['metrics']['seats']}, 기존 가구(모르는 물체)와 겹친 새 가구 {hit}개")
    if a.out:
        import run_c1
        out = pathlib.Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        sp2 = dict(sp2)
        for c in cands:
            run_c1.draw(out / f"occ_{a.seed}_{c['candidate_id']}.png", sp2, c)
        json.dump(obs, open(out / f"obstacles_{a.seed}.json", "w"), indent=1)


if __name__ == "__main__":
    main()
