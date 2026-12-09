"""비전 모델이 치수 적힌 평면도만 보고 배치 규칙 위반을 찾을 수 있나 시험 (12.09 혁준).

1) make : 3D 장면 JSON(c1view) 15안에 무작위로 위반을 심고(또는 그대로) 치수 평면도 PNG를 만듦.
          그림 이름은 무작위 코드, 정답은 answer.json 에만 (판정 전에 보지 않음)
2) score: judge.json(판정) 과 answer.json 비교
쓰기: python vision_test.py make | score
"""
import copy
import json
import math
import pathlib
import random
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon as MP  # noqa: E402
from shapely.geometry import Polygon, box  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

import zones as Z  # noqa: E402

OUT = pathlib.Path("D:/cafe-preset/c1_test/vision")
SCENES = ["synth_01306", "synth_01287", "synth_01046", "synth_01105", "synth_01085"]
KINDS = ["door", "aisle", "facing", "lone", "queue"]
RULES = """규칙 (이것만 기준):
R1 입구 앞 1.5 m (문 폭 + 양옆 0.2 m)에는 아무 가구도 없음
R2 다른 문 앞 0.9 m 에는 아무 가구·장비도 없음
R3 모든 자리(의자)까지 폭 0.9 m 이상 통로로 갈 수 있음 (가구 사이 빈틈 0.9 m 미만이면 위반)
R4 카운터 앞 1.5 m (주문 줄)에는 손님 가구 없음
R5 모든 의자·암체어에는 탁자가 있음 (0.6 m 안)
R6 의자는 자기 탁자 쪽을 봄 (의자 삼각형이 탁자를 가리킴)"""


def rect(c, s, r):
    x, y = c[:2]
    w, d = s[:2]
    a = math.radians(r or 0)
    ca, sa = math.cos(a), math.sin(a)
    return Polygon([(x + px * ca - py * sa, y + px * sa + py * ca) for px, py in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2))])


def groups(v):
    g = {}
    for o in v["objects"]:
        if o.get("of") and o["type"] in ("table", "chair", "armchair"):
            g.setdefault(o["of"], []).append(o)
    return {k: m for k, m in g.items() if any(o["type"] == "table" for o in m) and any(o["type"] == "chair" for o in m)
            and k.startswith("table_2")}


def gpoly(m):
    return unary_union([rect(o["center"], o["size"], o["rot_z"]) for o in m])


def shift(m, dx, dy):
    for o in m:
        o["center"] = [round(o["center"][0] + dx, 3), round(o["center"][1] + dy, 3), o["center"][2]]


def door_front(v, op, depth):
    W = {w["id"]: w for w in v["walls"]}
    w = W[op["wall"]]
    (ux, uy), (nx, ny), _ = Z.wall_axes(w)
    ox, oy = w["p1"][0] + ux * op["offset"], w["p1"][1] + uy * op["offset"]
    return ox + nx * depth, oy + ny * depth


def fits(v, m, others):
    room = Polygon(v["room"]["polygon"])
    p = gpoly(m)
    return room.buffer(-0.02).contains(p) and not any(p.intersects(q) for q in others)


def mutate(v, kind, rng):
    v = copy.deepcopy(v)
    G = groups(v)
    keys = sorted(G)
    rng.shuffle(keys)
    if not keys:
        return None, None
    allp = {k: gpoly(G[k]) for k in G}
    fixed = [rect(o["center"], o["size"], o["rot_z"]) for o in v["objects"] if o.get("of") not in G] + \
            [rect(e["center"], e["size"], e["rot_z"]) for e in v.get("equipment", []) if e["region"] not in ("on_counter", "under_counter")]
    if kind == "facing":
        k = keys[0]
        ch = [o for o in G[k] if o["type"] == "chair"][0]
        ch["rot_z"] = (ch["rot_z"] + 180) % 360
        return v, f"{ch['id']} 의자가 탁자 반대쪽을 봄"
    if kind == "lone":
        k = keys[0]
        t = [o for o in G[k] if o["type"] == "table"][0]
        v["objects"] = [o for o in v["objects"] if o is not t]
        return v, f"{k} 탁자 없이 의자만"
    for k in keys:
        m = G[k]
        others = fixed + [allp[q] for q in G if q != k]
        c0 = gpoly(m).centroid
        if kind in ("door", "queue"):
            if kind == "door":
                ops = [o for o in v["openings"] if o["type"] == "door"]
                rng.shuffle(ops)
                targets = [(door_front(v, o, 0.75 if o.get("is_entrance") else 0.55), o["id"]) for o in ops]
            else:
                cnt = next(o for o in v["objects"] if o["type"] == "counter")
                r = math.radians(cnt["rot_z"])
                fx, fy = -math.sin(r), math.cos(r)
                targets = [((cnt["center"][0] + fx * (cnt["size"][1] / 2 + 0.75), cnt["center"][1] + fy * (cnt["size"][1] / 2 + 0.75)), "counter")]
            for (tx, ty), tid in targets:
                mm = copy.deepcopy(m)
                shift(mm, tx - c0.x, ty - c0.y)
                if fits(v, mm, [q for q in others if not q.intersects(gpoly(mm)) or True][:0] + []) and not any(gpoly(mm).intersects(q) for q in others):
                    for o, n in zip(m, mm):
                        o["center"] = n["center"]
                    return v, f"{k} 를 {tid} 앞에 놓음"
        if kind == "aisle":
            for q in keys:
                if q == k:
                    continue
                bq = allp[q].bounds
                bk = gpoly(m).bounds
                wk, hk = bk[2] - bk[0], bk[3] - bk[1]
                for dx, dy in ((bq[2] + 0.4 - bk[0], (bq[1] + bq[3]) / 2 - (bk[1] + bk[3]) / 2),
                               (bq[0] - 0.4 - bk[2], (bq[1] + bq[3]) / 2 - (bk[1] + bk[3]) / 2),
                               ((bq[0] + bq[2]) / 2 - (bk[0] + bk[2]) / 2, bq[3] + 0.4 - bk[1]),
                               ((bq[0] + bq[2]) / 2 - (bk[0] + bk[2]) / 2, bq[1] - 0.4 - bk[3])):
                    mm = copy.deepcopy(m)
                    shift(mm, dx, dy)
                    if fits(v, mm, others):
                        for o, n in zip(m, mm):
                            o["center"] = n["center"]
                        return v, f"{k} 를 {q} 옆 0.4 m 에 붙임"
    return None, None


def draw(v, path):
    poly = v["room"]["polygon"]
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    W, H = max(xs) - min(xs), max(ys) - min(ys)
    fig, ax = plt.subplots(figsize=(2 + W * 0.9, 1.5 + H * 0.9))
    plt.rcParams["font.family"] = "Malgun Gothic"
    ax.add_patch(MP(poly, fill=False, lw=2.5, color="k"))
    for x in range(int(min(xs)), int(max(xs)) + 1):
        ax.axvline(x, color="#e6e6e6", lw=0.5, zorder=0)
    for y in range(int(min(ys)), int(max(ys)) + 1):
        ax.axhline(y, color="#e6e6e6", lw=0.5, zorder=0)
    for w in v["walls"]:
        (x1, y1), (x2, y2) = w["p1"], w["p2"]
        L = math.hypot(x2 - x1, y2 - y1)
        (ux, uy), (nx, ny), _ = Z.wall_axes(w)
        ax.text((x1 + x2) / 2 - nx * 0.35, (y1 + y2) / 2 - ny * 0.35, f"{L:.2f} m", ha="center", va="center", fontsize=9, color="#333")
    W_ = {w["id"]: w for w in v["walls"]}
    for o in v["openings"]:
        w = W_[o["wall"]]
        (ux, uy), (nx, ny), _ = Z.wall_axes(w)
        a = (w["p1"][0] + ux * (o["offset"] - o["w"] / 2), w["p1"][1] + uy * (o["offset"] - o["w"] / 2))
        b = (w["p1"][0] + ux * (o["offset"] + o["w"] / 2), w["p1"][1] + uy * (o["offset"] + o["w"] / 2))
        col = "#d62728" if o["type"] == "door" else "#1f77b4"
        ax.plot([a[0], b[0]], [a[1], b[1]], color=col, lw=6 if o["type"] == "door" else 3, solid_capstyle="butt")
        if o["type"] == "door":
            lab = ("입구" if o.get("is_entrance") else "문") + f" {o['w']:.2f} m"
            mx, my = (a[0] + b[0]) / 2 + nx * 0.25, (a[1] + b[1]) / 2 + ny * 0.25
            ax.text(mx, my, lab, color=col, fontsize=9, ha="center", va="center", fontweight="bold")
    for c in v.get("columns", []):
        ax.add_patch(MP(list(rect(c["center"], c["size"], 0).exterior.coords), fc="#555", ec="k"))
    for e in v.get("equipment", []):
        if e["region"] in ("on_counter", "under_counter") or e["kind"] == "wall_shelf":
            continue
        ax.add_patch(MP(list(rect(e["center"], e["size"], e["rot_z"]).exterior.coords), fc="#9ecae1", ec="#555", lw=0.6))
    for o in v["objects"]:
        t = o["type"]
        p = rect(o["center"], o["size"], o["rot_z"])
        if t == "counter":
            ax.add_patch(MP(list(p.exterior.coords), fc="#444", ec="k"))
            ax.text(o["center"][0], o["center"][1], "카운터", color="w", fontsize=8, ha="center", va="center")
        elif t == "showcase":
            ax.add_patch(MP(list(p.exterior.coords), fc="#bbb", ec="k"))
        elif t == "table":
            ax.add_patch(MP(list(p.exterior.coords), fc="#c8a27a", ec="#6b4a2b"))
        elif t in ("chair", "armchair"):
            ax.add_patch(MP(list(p.exterior.coords), fc="#f2e6d0", ec="#6b4a2b", lw=0.6))
            r = math.radians(o["rot_z"] or 0)
            fx, fy = -math.sin(r), math.cos(r)
            x, y = o["center"][:2]
            s = min(o["size"][:2]) * 0.4
            ax.add_patch(MP([(x + fx * s, y + fy * s), (x - fy * s * 0.6 - fx * s * 0.4, y + fx * s * 0.6 - fy * s * 0.4),
                             (x + fy * s * 0.6 - fx * s * 0.4, y - fx * s * 0.6 - fy * s * 0.4)], fc="#6b4a2b"))
        elif t in ("bench", "sofa"):
            ax.add_patch(MP(list(p.exterior.coords), fc="#e0c9a6", ec="#6b4a2b"))
        elif t == "partition":
            ax.add_patch(MP(list(p.exterior.coords), fc="#2a2622"))
    ax.plot([min(xs) + 0.2, min(xs) + 1.2], [min(ys) - 0.5, min(ys) - 0.5], "k-", lw=3)
    ax.text(min(xs) + 0.7, min(ys) - 0.75, "1 m (격자 1 m)", ha="center", fontsize=9)
    ax.set_aspect("equal")
    ax.set_xlim(min(xs) - 0.8, max(xs) + 0.8)
    ax.set_ylim(min(ys) - 1.0, max(ys) + 0.6)
    ax.axis("off")
    fig.savefig(path, dpi=110, bbox_inches="tight")
    plt.close(fig)


def make():
    OUT.mkdir(parents=True, exist_ok=True)
    rng = random.Random(20261209)
    items = [(s, c) for s in SCENES for c in "abc"]
    plan = ["none"] * 6 + KINDS + rng.sample(KINDS, 4)
    rng.shuffle(plan)
    ans = {}
    codes = rng.sample(range(100, 999), len(items))
    for (s, c), kind, code in zip(items, plan, codes):
        v = json.load(open(f"D:/cafe-preset/assets/c1view/{s}_{c}.json", encoding="utf-8"))
        note = None
        if kind != "none":
            v2, note = mutate(v, kind, rng)
            if v2 is None:
                kind = "none"
            else:
                v = v2
        name = f"P{code}"
        draw(v, OUT / f"{name}.png")
        ans[name] = {"scene": f"{s}_{c}", "kind": kind, "note": note}
    (OUT / "answer.json").write_text(json.dumps(ans, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "rules.txt").write_text(RULES, encoding="utf-8")
    print(len(ans), "장 만듦:", " ".join(sorted(ans)))


RULE_OF = {"door": {"R1", "R2"}, "aisle": {"R3"}, "facing": {"R6"}, "lone": {"R5"}, "queue": {"R4"}}


def score():
    ans = json.loads((OUT / "answer.json").read_text(encoding="utf-8"))
    jud = json.loads((OUT / "judge.json").read_text(encoding="utf-8"))
    rows, tp, fp, fn, tn = [], 0, 0, 0, 0
    for k in sorted(ans):
        a, j = ans[k], set(jud.get(k, {}).get("rules", []))
        want = RULE_OF.get(a["kind"], set())
        hit = bool(want & j) if want else not j
        if want:
            tp += bool(want & j)
            fn += not (want & j)
            fp += bool(j - want)
        else:
            tn += not j
            fp += bool(j)
        rows.append(f"| {k} | {a['scene']} | {a['kind']} | {', '.join(sorted(j)) or '없음'} | {'O' if hit and not (j - want) else ('△' if hit else 'X')} | {jud.get(k, {}).get('why', '')} |")
    out = ["| 그림 | 장면 | 심은 위반 | 판정 | 맞음 | 판정 이유 |", "|---|---|---|---|---|---|"] + rows + [
        "", f"위반 있는 그림 {tp + fn}장 중 찾음 {tp}, 놓침 {fn} / 위반 없는 그림 {tn + sum(1 for k in ans if ans[k]['kind'] == 'none') - tn}장 중 깨끗하다고 맞힘 {tn} / 없는 위반을 말함 {fp}"]
    (OUT / "결과.md").write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    {"make": make, "score": score}[sys.argv[1]]()
