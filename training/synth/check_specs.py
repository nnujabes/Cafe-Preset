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
if "--v2" in sys.argv:
    # v2 (12.03): python check_specs.py --v2 [시작 끝]  (기본 seed 1000~1499)
    import collections, math, json
    base = None
    if "--base" in sys.argv:  # 비교할 기준 설계도 (seed → spec JSON 모음)
        base = json.load(open(sys.argv[sys.argv.index("--base") + 1], encoding="utf-8"))
    a = [int(x) for i, x in enumerate(sys.argv[1:], 1) if not x.startswith("--") and sys.argv[i - 1] != "--base"]
    seeds = range(a[0], a[1]) if a else range(1000, 1500)
    bad = collections.defaultdict(list); stat = collections.Counter(); maxr = []; mind = []
    habit_n = collections.Counter(); habit_drop = collections.Counter(); maxr_m = []; nfr_m = []
    def obj_corners(o): return corners(o["center"][0], o["center"][1], o["size"][0], o["size"][1], o["rot_z"])
    for sd in seeds:
        sp = gen_spec.make_spec_v2(sd); poly = np.array(sp["room"]["polygon"], float); cam = sp["camera"]["frames"]
        stat[sp["plan"]] += 1; stat["corner"] += sp["corner"]; stat["entrance_" + sp["entrance"]["zone"]] += 1
        stat["window"] += any(o["type"] == "window" for o in sp["openings"])
        stat["wall_column"] += any(c.get("attached") for c in sp["columns"]); stat["furnished"] += sp["furnished"]
        # 0) 막 찍기: 비율·습관, 영상 750프레임 이하, clean 은 기준 설계도와 같은지 (--base <json>)
        messy = sp["camera"].get("style") == "messy"; stat["messy"] += messy
        for h in sp["camera"].get("habits", []): habit_n[h] += 1
        if messy:
            want = gen_spec.pick_habits(np.random.default_rng([sd, 777]))
            for h in set(want) - set(sp["camera"]["habits"]): habit_drop[h] += 1
            maxr_m.append(np.abs(np.diff([f["yaw"] for f in cam])).max() * 15); nfr_m.append(len(cam))
        if len(cam) > 750: bad["video >750 frames"].append((sd, len(cam)))
        if base is not None:
            b = base[str(sd)]; a_ = json.loads(json.dumps(sp))
            for k in ("style", "habits", "events"): a_["camera"].pop(k, None)
            if messy:
                a_.pop("camera"); b = {k: v for k, v in b.items() if k != "camera"}
            if a_ != b: bad["differs from base spec" + (" (non-camera)" if messy else "")].append(sd)
        # 1) 카메라 회전 (흔들림 포함) clean 초당 43° 이하, messy 60° 이하
        lim_r = 60.0 if messy else 43.0
        y = np.array([f["yaw"] for f in cam]); r = np.abs(np.diff(y)) * 15; maxr.append(r.max()) if not messy else None
        if r.max() > lim_r: bad["yaw rate >43/s (clean) / >60/s (messy)"].append((sd, sp["camera"].get("style"), round(r.max(), 1)))
        # 2) 카메라가 다각형 안, 벽·물체·기둥에서 0.6m 이상
        P = np.array([f["pos"][:2] for f in cam])
        if not gen_spec.in_poly(P, poly).all(): bad["camera outside polygon"].append(sd)
        dw = gen_spec.dist_boundary(P, poly).min()
        boxes = [(o["center"][0], o["center"][1], o["size"][0], o["size"][1], o["rot_z"]) for o in sp["objects"]] + \
                [(c["center"][0], c["center"][1], c["size"][0], c["size"][1], 0) for c in sp["columns"]]
        do = min([dist_pts_rect(P, *b).min() for b in boxes], default=9); mind.append(min(dw, do))
        if dw < 0.6: bad["camera <0.6m from wall"].append((sd, round(dw, 2)))
        if do < 0.6: bad["camera <0.6m from object/column"].append((sd, round(do, 2)))
        # 3) 물체·기둥이 다각형 안
        polys = [obj_corners(o) for o in sp["objects"]] + [corners(c["center"][0], c["center"][1], c["size"][0], c["size"][1], 0) for c in sp["columns"]]
        names = [o["id"] for o in sp["objects"]] + [c["id"] for c in sp["columns"]]
        for nm, C in zip(names, polys):
            if not (gen_spec.in_poly(C, poly) | (gen_spec.dist_boundary(C, poly) < 1e-6)).all(): bad["object outside polygon"].append((sd, nm))
        # 4) 물체끼리·기둥(벽 기둥 포함)과 겹침 없음
        for i in range(len(polys)):
            for j in range(i + 1, len(polys)):
                if rect_overlap(polys[i], polys[j]): bad["object overlap"].append((sd, names[i], names[j]))
        # 5) 개구부끼리 겹침 없음 (입구 문은 같은 벽 유리 전면 안이 정상), 창은 다른 개구부·벽 끝과 0.3m 이상, 벽 기둥은 개구부와 안 겹침
        wl = {w["id"]: math.dist(w["p1"], w["p2"]) for w in sp["walls"]}
        ops = sp["openings"]
        for o in ops:
            m = 0.3 - 1e-6 if o["type"] == "window" else -1e-6
            if o["offset"] - o["w"] / 2 < m or o["offset"] + o["w"] / 2 > wl[o["wall"]] - m: bad["opening past wall end"].append((sd, o["id"]))
        for i in range(len(ops)):
            for j in range(i + 1, len(ops)):
                o1, o2 = ops[i], ops[j]
                if o1["wall"] != o2["wall"]: continue
                if {o1["type"], o2["type"]} == {"door", "glass_front"} and (o1.get("is_entrance") or o2.get("is_entrance")): continue
                g = abs(o1["offset"] - o2["offset"]) - (o1["w"] + o2["w"]) / 2
                need = 0.3 if "window" in (o1["type"], o2["type"]) else 0.0
                if g < need - 1e-6: bad["opening overlap/gap"].append((sd, o1["id"], o2["id"], round(g, 2)))
        for c in sp["columns"]:
            if not c.get("attached"): continue
            w = next(x for x in sp["walls"] if x["id"] == c["wall"]); p1 = np.array(w["p1"]); u = (np.array(w["p2"]) - p1) / wl[w["id"]]
            s = float(np.dot(np.array(c["center"]) - p1, u)); half = (c["size"][0] if abs(u[0]) > 0.5 else c["size"][1]) / 2
            for o in ops:
                if o["wall"] == c["wall"] and abs(s - o["offset"]) < half + o["w"] / 2: bad["wall column on opening"].append((sd, c["id"], o["id"]))
        # 6) 입구 앞 1.2m 비어 있음, 카운터·쇼케이스·수납장은 입구에서 0.9m 이상 (v1.1 검사)
        door = next(x for x in ops if x["id"] == "door_0"); w = next(x for x in sp["walls"] if x["id"] == door["wall"])
        p1 = np.array(w["p1"], float); u = (np.array(w["p2"], float) - p1) / wl[w["id"]]; nin = np.array([-u[1], u[0]])
        cpts = np.array([p1 + u * (door["offset"] + t) + nin * d for t in np.linspace(-door["w"] / 2, door["w"] / 2, 9) for d in np.linspace(0.01, 1.2, 7)])
        clear = np.array([p1 + u * (door["offset"] - door["w"] / 2) + nin * 0.01, p1 + u * (door["offset"] + door["w"] / 2) + nin * 0.01,
                          p1 + u * (door["offset"] + door["w"] / 2) + nin * 1.2, p1 + u * (door["offset"] - door["w"] / 2) + nin * 1.2])
        for nm, C in zip(names, polys):
            if rect_overlap(clear, C): bad["object within 1.2m in front of entrance"].append((sd, nm))
        dpts = np.array([p1 + u * (door["offset"] + t) for t in np.linspace(-door["w"] / 2, door["w"] / 2, 9)])
        for o in sp["objects"]:
            if o["type"] in ("counter", "showcase", "storage") and dist_pts_rect(dpts, o["center"][0], o["center"][1], o["size"][0], o["size"][1], o["rot_z"]).min() < 0.9:
                bad["counter/showcase within 0.9m of door"].append(sd)
        # 7) v1.1: 소파-기둥 겹침 (4에 포함되지만 따로 셈)
        for o in sp["objects"]:
            if o["type"] == "sofa":
                for c in sp["columns"]:
                    if rect_overlap(obj_corners(o), corners(c["center"][0], c["center"][1], c["size"][0], c["size"][1], 0)): bad["sofa-column overlap"].append(sd)
    N = len(seeds)
    print("v2 scenes", N, "|", ", ".join(f"{k} {v} ({v / N:.0%})" for k, v in sorted(stat.items())))
    print("clean yaw rate max", round(max(maxr), 1), "p99", round(np.percentile(maxr, 99), 1), "| camera min clearance p1", round(np.percentile(mind, 1), 2), "min", round(min(mind), 2))
    if maxr_m:
        print(f"messy {stat['messy']} ({stat['messy'] / N:.0%}) | yaw rate max {max(maxr_m):.1f} p50 {np.median(maxr_m):.1f} | frames max {max(nfr_m)} mean {np.mean(nfr_m):.0f}")
        print("habits:", dict(habit_n.most_common()), "| dropped to fit 750 frames:", dict(habit_drop))
    if base is not None:
        print("compared with base spec:", len(seeds), "scenes")
    for k in ["video >750 frames", "differs from base spec", "differs from base spec (non-camera)", "yaw rate >43/s (clean) / >60/s (messy)", "camera outside polygon", "camera <0.6m from wall", "camera <0.6m from object/column", "object outside polygon",
              "object overlap", "opening past wall end", "opening overlap/gap", "wall column on opening", "object within 1.2m in front of entrance",
              "counter/showcase within 0.9m of door", "sofa-column overlap"]:
        v = bad.get(k, [])
        print(f"{k}: {len(v)}", v[:5])
    sys.exit(0)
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
