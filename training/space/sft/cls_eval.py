"""파인튜닝 전후 클래스별 채점: 맞음·놓침·헷갈림 (IoU 0.25).
사용: python cls_eval.py <정답 layout 폴더> <eval 폴더(metadata.csv, pred_sft/, pred_base/)>"""
import sys, re, csv, math, collections
import numpy as np
from scipy.optimize import linear_sum_assignment
from shapely.geometry import Polygon, MultiPoint

GT = sys.argv[1] if len(sys.argv) > 1 else r"D:/cafe-preset/final/train_pack/cafe/layout"
EV = sys.argv[2] if len(sys.argv) > 2 else r"D:/cafe-preset/models/spatiallm_cafe_sft_20261209/eval"
CL = ["chair", "table", "column", "counter", "storage", "sofa", "showcase"]
TH = 0.25

def parse(p):
    objs, walls = [], []
    for ln in open(p, encoding="utf-8"):
        m = re.match(r"\w+=Bbox\((\w+),(.*)\)", ln.strip())
        if m:
            v = [float(x) for x in m.group(2).split(",")]
            objs.append((m.group(1), v))
        m = re.match(r"wall_\d+=Wall\((.*)\)", ln.strip())
        if m:
            v = [float(x) for x in m.group(1).split(",")]
            walls += [(v[0], v[1]), (v[3], v[4])]
    return objs, walls

def poly(v):
    x, y, z, a, sx, sy, sz = v
    c, s = math.cos(a), math.sin(a)
    pts = [(x + c * dx - s * dy, y + s * dx + c * dy) for dx, dy in [(-sx/2, -sy/2), (sx/2, -sy/2), (sx/2, sy/2), (-sx/2, sy/2)]]
    return Polygon(pts)

def iou(a, b):
    pa, pb = poly(a), poly(b)
    inter = pa.intersection(pb).area
    if inter <= 0: return 0.0
    h = max(0, min(a[2] + a[6]/2, b[2] + b[6]/2) - max(a[2] - a[6]/2, b[2] - b[6]/2))
    vi = inter * h
    return vi / (a[4]*a[5]*a[6] + b[4]*b[5]*b[6] - vi)

def run(pred_dir, small_only=False):
    st = {c: dict(gt=0, pred=0, tp=0, conf=collections.Counter(), dist=[], size=[], fp_as=collections.Counter()) for c in CL}
    n = 0
    for r in csv.DictReader(open(f"{EV}/metadata.csv", encoding="utf-8")):
        g, w = parse(f"{GT}/{r['id']}.txt")
        area = MultiPoint(w).convex_hull.area if len(w) >= 3 else 0
        if small_only and area > 115.7: continue
        n += 1
        p, _ = parse(f"{pred_dir}/{r['id']}.txt")
        used_p = set()
        for c in CL:
            gi = [i for i, o in enumerate(g) if o[0] == c]
            pi = [i for i, o in enumerate(p) if o[0] == c]
            st[c]["gt"] += len(gi); st[c]["pred"] += len(pi)
            if gi and pi:
                M = np.array([[iou(g[i][1], p[j][1]) for j in pi] for i in gi])
                ri, ci = linear_sum_assignment(-M)
                matched = set()
                for a, b in zip(ri, ci):
                    if M[a, b] >= TH:
                        st[c]["tp"] += 1; matched.add(gi[a]); used_p.add(pi[b])
                        G, P = g[gi[a]][1], p[pi[b]][1]
                        st[c]["dist"].append(math.hypot(G[0]-P[0], G[1]-P[1]))
                        st[c]["size"].append((P[4]*P[5]*P[6]) / (G[4]*G[5]*G[6]))
            else:
                matched = set()
            for i in gi:
                if i in matched: continue
                best, bc = 0, "놓침"
                for j, o in enumerate(p):
                    if o[0] == c: continue
                    v = iou(g[i][1], o[1])
                    if v > best: best, bc = v, o[0]
                st[c]["conf"][bc if best >= TH else "놓침"] += 1
        for j, o in enumerate(p):
            if j in used_p or o[0] not in st: continue
            best, bc = 0, "없는 것"
            for gobj in g:
                if gobj[0] == o[0]: continue
                v = iou(gobj[1], o[1])
                if v > best: best, bc = v, gobj[0]
            st[o[0]]["fp_as"][bc if best >= TH else "없는 것"] += 1
    return n, st

for tag, d in [("sft", f"{EV}/pred_sft"), ("base", f"{EV}/pred_base")]:
    for small in (False, True):
        n, st = run(d, small)
        print(f"\n== {tag} {'35평 이하' if small else '전체'} ({n}장면) ==")
        for c in CL:
            s = st[c]
            if not s["gt"] and not s["pred"]: continue
            rec = s["tp"] / s["gt"] if s["gt"] else float("nan")
            pre = s["tp"] / s["pred"] if s["pred"] else float("nan")
            md = np.median(s["dist"]) if s["dist"] else float("nan")
            ms = np.median(s["size"]) if s["size"] else float("nan")
            print(f"{c:9s} 정답{s['gt']:4d} 예측{s['pred']:4d} 맞음{s['tp']:4d} 검출률{rec:.2f} 정밀도{pre:.2f} 중심오차{md:.2f}m 부피비{ms:.2f} | 못찾은것→{dict(s['conf'])} | 틀린예측의정체→{dict(s['fp_as'])}")
