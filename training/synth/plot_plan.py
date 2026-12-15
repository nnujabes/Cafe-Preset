"""설계도를 위에서 본 평면 그림 (벽·유리·문·창·기둥·가구·카메라 경로)
사용: python plot_plan.py <출력 폴더> <seed...> [--v2] [--sheet 모음.png]
      python plot_plan.py <출력 폴더> <spec.json...> [--sheet 모음.png]
"""
import json
import math
import pathlib
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MPoly

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import gen_spec

HABIT_COLOR = {"back": "#ff0000", "overlap": "#0055ff", "pause_pan": "#ffd700", "fast_turn": "#00c853", "look_down_up": "#000000"}
OBJ_COLOR = {"counter": "#8c564b", "showcase": "#17becf", "table": "#ff7f0e", "chair": "#ffbb78", "sofa": "#9467bd", "storage": "#bcbd22"}


def corners(cx, cy, w, d, rot):
    a = math.radians(rot)
    c, s = math.cos(a), math.sin(a)
    return [(cx + c * x - s * y, cy + s * x + c * y) for x, y in [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]]


def draw(ax, sp):
    poly = sp["room"].get("polygon") or [[0, 0], [sp["room"]["w"], 0], [sp["room"]["w"], sp["room"]["d"]], [0, sp["room"]["d"]]]
    ax.add_patch(MPoly(poly, closed=True, fc="#f4f1ea", ec="none"))
    walls = {w["id"]: w for w in sp["walls"]}
    for w in sp["walls"]:
        (ax_, ay), (bx, by) = w["p1"], w["p2"]
        ax.plot([ax_, bx], [ay, by], color="#d62728" if w["neighbor"] == "street" else "#333", lw=3 if w["neighbor"] == "street" else 2.2,
                solid_capstyle="projecting", zorder=3)
    for w in sp.get("inner_walls", []):  # v2.1 가벽 (보라)
        (ax_, ay), (bx, by) = w["p1"], w["p2"]
        ax.plot([ax_, bx], [ay, by], color="#7b2cbf", lw=3.2 if w["h"] >= sp["room"]["h"] else 2.0, solid_capstyle="butt", zorder=3)
    for o in sp["openings"]:
        w = walls[o["wall"]]
        (x1, y1), (x2, y2) = w["p1"], w["p2"]
        L = math.dist((x1, y1), (x2, y2))
        ux, uy = (x2 - x1) / L, (y2 - y1) / L
        a, b = o["offset"] - o["w"] / 2, o["offset"] + o["w"] / 2
        p, q = (x1 + ux * a, y1 + uy * a), (x1 + ux * b, y1 + uy * b)
        if o["type"] == "glass_front":
            ax.plot([p[0], q[0]], [p[1], q[1]], color="#1f9bd6", lw=5, zorder=4)
        elif o["type"] == "window":
            ax.plot([p[0], q[0]], [p[1], q[1]], color="#5fd3f3", lw=5, zorder=4)
            ax.plot([p[0], q[0]], [p[1], q[1]], color="#1f77b4", lw=1, zorder=5)
        else:
            ent = o.get("is_entrance")
            ax.plot([p[0], q[0]], [p[1], q[1]], color="#2ca02c" if ent else "#a0522d", lw=7 if ent else 5, zorder=6)
            nx, ny = -uy, ux  # 방 안쪽
            ax.add_patch(matplotlib.patches.Wedge(p, o["w"], math.degrees(math.atan2(uy, ux)), math.degrees(math.atan2(ny, nx)),
                                                  fill=False, ec="#2ca02c" if ent else "#a0522d", lw=0.8, ls="--", zorder=6))
    for c in sp["columns"]:
        att = c.get("attached")
        ax.add_patch(MPoly(corners(c["center"][0], c["center"][1], c["size"][0], c["size"][1], 0), closed=True,
                           fc="#555" if att else "#999", ec="k", lw=0.6, hatch="////" if att else None, zorder=5))
    for o in sp["objects"]:
        ax.add_patch(MPoly(corners(o["center"][0], o["center"][1], o["size"][0], o["size"][1], o["rot_z"]), closed=True,
                           fc=OBJ_COLOR.get(o["type"], "#ccc"), ec="k", lw=0.4, alpha=0.9, zorder=4))
    fr = sp["camera"]["frames"]
    xs, ys = [f["pos"][0] for f in fr], [f["pos"][1] for f in fr]
    ax.plot(xs, ys, color="#e377c2", lw=1.2, zorder=7)
    # 막 찍기: 습관 구간을 색으로 (제자리 습관은 점, 오프셋을 조금 줘서 겹친 경로도 보이게)
    for e in sp["camera"].get("events", []):
        h, a, b = e["habit"], e["f0"], e["f1"]
        col_ = HABIT_COLOR[h]
        if h == "pause_pan":
            ax.plot(xs[a], ys[a], "*", color=col_, ms=12, mec="k", mew=0.4, zorder=10)
        elif h == "look_down_up":
            ax.plot(xs[a:b + 1], ys[a:b + 1], color=col_, lw=5, alpha=0.8, zorder=8, solid_capstyle="round")
        else:
            off = {"back": 0.12, "overlap": -0.12, "fast_turn": 0.0}[h]
            ax.plot([x + off for x in xs[a:b + 1]], [y + off for y in ys[a:b + 1]], color=col_, lw=2.6 if h != "fast_turn" else 4,
                    alpha=0.9, zorder=9)
    for i in range(0, len(fr), 45):  # 1.5초(45프레임)마다 바라보는 방향
        f = fr[i]
        a = math.radians(f["yaw"])
        ax.annotate("", xy=(f["pos"][0] + 0.6 * math.cos(a), f["pos"][1] + 0.6 * math.sin(a)), xytext=(f["pos"][0], f["pos"][1]),
                    arrowprops=dict(arrowstyle="->", color="#7b1fa2", lw=0.7), zorder=8)
    ax.plot(xs[0], ys[0], "o", color="#2ca02c", ms=6, zorder=9)
    ax.plot(xs[-1], ys[-1], "s", color="#d62728", ms=5, zorder=9)
    tags = [sp.get("plan", "rect")]
    if sp.get("corner"):
        tags.append("corner")
    if sp.get("entrance"):
        tags.append("entr:" + sp["entrance"]["zone"])
    if any(c.get("attached") for c in sp["columns"]):
        tags.append("wall-col")
    if any(o["type"] == "window" for o in sp["openings"]):
        tags.append("window")
    if sp.get("furnished"):
        tags.append("furnished")
    if sp["camera"].get("style") == "messy":
        tags.append("\nMESSY: " + ",".join(sp["camera"]["habits"]))
    ax.set_title(f"{sp['store_id']}  {sp['room']['w']:.1f}x{sp['room']['d']:.1f}m\n" + " ".join(tags), fontsize=8)
    ax.set_aspect("equal")
    ax.set_xlim(-0.8, sp["room"]["w"] + 0.8)
    ax.set_ylim(-0.8, sp["room"]["d"] + 0.8)
    ax.tick_params(labelsize=6)
    ax.grid(alpha=0.25, lw=0.4)


def load(arg, v2):
    if arg.endswith(".json"):
        return json.load(open(arg, encoding="utf-8"))
    gen_spec.USE_PARTITIONS = "--partitions" in sys.argv
    return gen_spec.make_spec_v2(int(arg)) if v2 else gen_spec.make_spec(int(arg))


if __name__ == "__main__":
    argv = sys.argv[1:]
    sheet = argv[argv.index("--sheet") + 1] if "--sheet" in argv else None
    v2 = "--v2" in argv
    args = [a for i, a in enumerate(argv) if not a.startswith("--") and (i == 0 or argv[i - 1] != "--sheet")]
    out = pathlib.Path(args[0])
    out.mkdir(parents=True, exist_ok=True)
    specs = [load(a, v2) for a in args[1:]]
    for sp in specs:
        fig, ax = plt.subplots(figsize=(5, 5 * min(2.5, max(0.8, sp["room"]["d"] / sp["room"]["w"]))))
        draw(ax, sp)
        fig.tight_layout()
        fig.savefig(out / f"{sp['store_id']}_plan.png", dpi=130)
        plt.close(fig)
    if sheet:
        n = len(specs)
        cols = min(6, n)
        rows = math.ceil(n / cols)
        fig, axs = plt.subplots(rows, cols, figsize=(3.3 * cols, 5.2 * rows))
        for ax in (axs.flat if n > 1 else [axs]):
            ax.axis("off")
        for ax, sp in zip(axs.flat if n > 1 else [axs], specs):
            ax.axis("on")
            draw(ax, sp)
        fig.text(0.5, 0.005, "red wall = street | blue = glass front | light blue = window | green = entrance door | brown = inner door | "
                 "hatched = wall column | grey = room column | pink = camera path (o start, ■ end), arrows = view dir every 3s\n"
                 "MESSY habits: red = back (walk back & redo) | blue = overlap (2nd lap) | yellow star = pause & pan | "
                 "green thick = fast turn | black thick = look down/up | (shaky, speed_change, short: in title)",
                 ha="center", fontsize=8)
        fig.tight_layout(rect=(0, 0.03, 1, 1))
        fig.savefig(sheet, dpi=110)
        plt.close(fig)
    print("plans", len(specs), "->", out, ("sheet " + sheet) if sheet else "")
