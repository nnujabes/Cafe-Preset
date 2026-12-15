"""C6 도면: 공간 JSON + 배치 후보 → A3 축척 평면도 (PDF·PNG·SVG·DXF, ZIP) (12.14 혁준).

- 3D 화면과 같은 상태(공간 + 후보)를 그대로 그림. 말로 수정한 뒤 다시 만들면 바뀐 배치가 나옴
- 벽은 방 윤곽(room.polygon)을 따라 한 겹으로 그림. 영상에서 온 벽은 겹치거나 끊길 수 있음. 치수 = 벽 안쪽 사이
- PDF·SVG·PNG: A3 가로, 축척은 종이에 들어가는 가장 큰 것 (1:20 – 1:200). DXF: 실제 크기 mm, 레이어별
쓰기: python drawings.py <장면> <스타일> <출력 폴더>   예: python drawings.py S104_a white_minimal out
"""
import datetime
import io
import math
import sys
import zipfile
from collections import Counter

import matplotlib
from matplotlib import font_manager
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Arc, Circle, Polygon as Patch
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

import c1_view
import equipment as EQ
import zones as Z

STYLE_NAME = {"white_minimal": "화이트 미니멀", "vintage_industrial": "빈티지 인더스트리얼", "modern": "모던"}
SCALES = (20, 25, 30, 40, 50, 60, 75, 100, 125, 150, 200)
PAPER = (420, 297)          # A3 가로 (mm)
AREA = (14, 14, 308, 283)   # 평면이 들어갈 칸 (mm). 오른쪽은 표
DIM1, DIM2 = 9, 17          # 벽 바깥면에서 치수선까지 (mm): 문·창 구간, 전체
WALL_T = 0.1
FORMATS = ("pdf", "png", "svg", "dxf", "zip")
# 레이어: (선 색, 선 굵기 pt, 채움, DXF 색 번호)
LAYERS = {
    "WALL": ("#222222", 0.8, "#3b3b3b", 7), "COLUMN": ("#222222", 0.8, "#777777", 8), "OPENING": ("#222222", 0.7, "#ffffff", 4),
    "KITCHEN": ("#eef3ee", 0.4, "#eef3ee", 3), "SCREEN": ("#33443a", 0.7, "#8fa597", 3), "COUNTER": ("#222222", 0.9, "#d9c4a5", 30),
    "SHOWCASE": ("#222222", 0.9, "#cfe3ea", 140), "EQUIP": ("#4f6f7c", 0.5, "#ffffff", 150),
    "FURNITURE": ("#333333", 0.6, "#ffffff", 7), "SEAT": ("#666666", 0.5, "#f4f0e8", 8), "DIM": ("#8a2f1c", 0.4, None, 1), "TEXT": ("#222222", 0.5, None, 7),
}
KIND = {"table": "테이블", "chair": "의자", "sofa": "소파", "armchair": "암체어", "bench": "벽 벤치", "storage": "선반",
        "plant": "화분", "partition": "칸막이"}
SHORT = {"table_fridge": "하부 냉장고", "ice_maker": "제빙기", "prep_table": "작업대", "bar_sink": "세척 싱크", "hand_sink": "손 싱크",
         "drink_fridge": "유리문 냉장고", "water_station": "정수·온수"}


class Plan:
    """도면 요소 (단위 m, 글자 높이·치수 간격만 종이 mm)."""

    def __init__(self, scale):
        self.scale, self.items = scale, []
        self.mm = scale / 1000  # 종이 1 mm = 실제 m

    def poly(self, layer, pts, closed=True, fill=True):
        self.items.append(("poly", layer, [tuple(p[:2]) for p in pts], closed, fill and closed))

    def line(self, layer, a, b):
        self.poly(layer, [a, b], False)

    def circle(self, layer, c, r, fill=True):
        self.items.append(("circle", layer, tuple(c[:2]), r, fill))

    def arc(self, layer, c, r, a0, a1):
        self.items.append(("arc", layer, tuple(c), r, a0, a1))

    def text(self, p, s, h=2.6, rot=0, layer="TEXT", box=False):
        self.items.append(("text", layer, tuple(p[:2]), str(s), h, rot, box))

    def dim(self, a, b, out, offset, h=2.4):
        """a–b 사이 치수선. out = 바깥쪽 단위 벡터, offset = 종이 mm."""
        length = math.dist(a, b)
        if length < 0.05:
            return
        d, over, tick = offset * self.mm, 1.5 * self.mm, 1.0 * self.mm
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        p, q = [(v[0] + out[0] * d, v[1] + out[1] * d) for v in (a, b)]
        for v, w in ((a, p), (b, q)):
            start = d - 5 * self.mm
            self.line("DIM", (v[0] + out[0] * start, v[1] + out[1] * start), (w[0] + out[0] * over, w[1] + out[1] * over))
            self.line("DIM", (w[0] - (ux + out[0]) * tick, w[1] - (uy + out[1]) * tick), (w[0] + (ux + out[0]) * tick, w[1] + (uy + out[1]) * tick))
        self.line("DIM", p, q)
        rot = math.degrees(math.atan2(uy, ux))
        rot = rot - 180 if rot > 90.01 else rot + 180 if rot <= -89.99 else rot  # 아래·오른쪽에서 읽게
        up = (-math.sin(math.radians(rot)), math.cos(math.radians(rot)))
        label = f"{length * 1000:,.0f}"
        # 좁은 구간은 글자를 바깥으로 한 줄 더 띄움
        narrow = length / self.mm <= len(label) * h * 0.62
        lift = (4.6 if narrow else 1.9) * self.mm
        self.text(((p[0] + q[0]) / 2 + up[0] * lift, (p[1] + q[1]) / 2 + up[1] * lift), label, h, rot, "DIM", narrow)


def _corners(o):
    return list(Z.obj_poly(o).exterior.coords)[:-1]


def _local(o, x, y):
    a = math.radians(o.get("rot_z") or 0)
    return (o["center"][0] + x * math.cos(a) - y * math.sin(a), o["center"][1] + x * math.sin(a) + y * math.cos(a))


def _in_local(o, q):
    a = math.radians(o.get("rot_z") or 0)
    dx, dy = q[0] - o["center"][0], q[1] - o["center"][1]
    return dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) + dy * math.cos(a)


def _behind_front(counter, room, q, inset=0.0):
    """점이 카운터 앞면(손님 쪽)보다 나와 있으면 앞면 - inset 까지 당김. 3D의 일체형 앞면과 같음."""
    side = Z.front_sign(counter, room)
    x, y = _in_local(counter, q)
    return _local(counter, x, side * min(side * y, counter["size"][1] / 2 - inset))


def _edges(poly):
    """방 윤곽 변: (시작, 끝, 방향, 바깥쪽, 길이)."""
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1]))
    sign = 1 if area > 0 else -1
    out = []
    for a, b in zip(poly, poly[1:] + poly[:1]):
        length = math.dist(a, b)
        if length < 1e-6:
            continue
        u = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
        out.append((a, b, u, (u[1] * sign, -u[0] * sign), length))
    return out


def _openings(space, edges):
    """문·창을 가장 가까운 윤곽 변으로 옮김 → {변 번호: [(시작, 끝, 문·창)]}"""
    walls = {w["id"]: w for w in space["walls"]}
    found = {}
    for o in space["openings"]:
        w = walls[o["wall"]]
        (ux, uy), _, _ = Z.wall_axes(w)
        c = (w["p1"][0] + ux * o["offset"], w["p1"][1] + uy * o["offset"])
        best = None
        for i, (a, _, u, out, length) in enumerate(edges):
            if abs(u[0] * ux + u[1] * uy) < 0.95:
                continue
            along = (c[0] - a[0]) * u[0] + (c[1] - a[1]) * u[1]
            gap = abs((c[0] - a[0]) * out[0] + (c[1] - a[1]) * out[1]) + max(0, -along, along - length)
            if best is None or gap < best[0]:
                best = (gap, i, along, length)
        if best is None or best[0] > 0.5:  # 방 안쪽 벽의 문 등: 윤곽에 없음
            continue
        _, i, along, length = best
        found.setdefault(i, []).append((max(0, along - o["w"] / 2), min(length, along + o["w"] / 2), o))
    return {i: sorted(v, key=lambda t: t[0]) for i, v in found.items()}


def _draw(space, cand, scale):
    p = Plan(scale)
    room_pts = [tuple(q) for q in space["room"]["polygon"]]
    room, edges = Z.room_poly(space), _edges(room_pts)
    kitchen = space.get("kitchen")
    # 벽
    if kitchen:
        counter = next((o for o in space["objects"] if o["id"] == kitchen["counter_id"]), None)
        zone = kitchen["polygon"] if counter is None else [_behind_front(counter, room, q) for q in kitchen["polygon"]]
        p.poly("KITCHEN", list(Polygon(zone).intersection(room).exterior.coords)[:-1])
    _screens(p, space, cand)
    ring = Polygon(room_pts).buffer(WALL_T, join_style="mitre").exterior.coords
    p.items.append(("ring", "WALL", list(ring)[:-1], room_pts))
    for w in space["walls"]:
        if w.get("neighbor") == "inner":
            u, n, length = Z.wall_axes(w)
            t = w["thickness"] / 2
            p.poly("WALL", [(q[0] + s * n[0] * t, q[1] + s * n[1] * t) for q, s in ((w["p1"], 1), (w["p2"], 1), (w["p2"], -1), (w["p1"], -1))])
    for c in space["columns"]:
        p.poly("COLUMN", list(Z.column_poly(c).exterior.coords)[:-1])
    # 문·창
    found = _openings(space, edges)
    for i, (a, b, u, out, length) in enumerate(edges):
        at = lambda t, d: (a[0] + u[0] * t + out[0] * d, a[1] + u[1] * t + out[1] * d)  # noqa: E731
        stops = [0.0]
        for s, e, o in sorted(found.get(i, []), key=lambda t: t[2]["type"] == "door"):  # 문을 유리 위에
            stops += [s, e]
            p.poly("OPENING", [at(s, 0), at(e, 0), at(e, WALL_T), at(s, WALL_T)])
            if o["type"] == "door":
                p.line("OPENING", at(s, 0), at(s, -(e - s)))  # 문짝 (여는 방향은 표시용)
                hinge = math.degrees(math.atan2(u[1], u[0]))
                leaf = math.degrees(math.atan2(-out[1], -out[0]))
                a0, a1 = (hinge, leaf) if (leaf - hinge) % 360 < 180 else (leaf, hinge)
                p.arc("OPENING", at(s, 0), e - s, a0, a1)
                if o.get("is_entrance"):
                    p.text(at((s + e) / 2, WALL_T + 3 * p.mm), "주 출입구", 2.6)
            else:
                p.line("OPENING", at(s, WALL_T / 2), at(e, WALL_T / 2))
        stops = sorted(stops + [length])  # 유리 안에 문이 있으면 구간이 겹침 → 순서대로
        stops = [t for j, t in enumerate(stops) if j == 0 or t - stops[j - 1] > 0.01]
        base = lambda t: at(t, WALL_T)  # noqa: E731
        if len(stops) > 2:
            for s, e in zip(stops, stops[1:]):
                p.dim(base(s), base(e), out, DIM1)
        if length >= 0.3:
            p.dim(base(0), base(length), out, DIM2 if len(stops) > 2 else DIM1)
    # 주방 장비
    units = [e for e in EQ.place(space, cand)[0] if e["kind"] in SHORT]
    under = {e["kind"] for e in units if e["region"] == "under_counter"}
    # 가구 (3D와 같은 물체 목록)
    objects = c1_view.to_objects(cand, room)
    for o in sorted(objects, key=lambda q: q["type"] in ("table", "counter", "showcase")):
        kind = o["type"]
        if kind in ("counter", "showcase"):
            p.poly(kind.upper(), _corners(o))
        elif kind in ("chair", "sofa", "armchair", "bench"):
            p.poly("SEAT", _corners(o))
            w, d = o["size"][0] / 2, o["size"][1] / 2
            back = min(0.12, d * 0.3)
            p.line("SEAT", _local(o, -w, -d + back), _local(o, w, -d + back))  # 등받이 (rot 0 = 정면 +y)
        elif kind == "table":
            if o["model"] == "table_round_1":
                w, d = o["size"][0] / 2, o["size"][1] / 2  # 3D도 4인 원형은 1.2×0.8 타원
                if abs(w - d) < 0.01:
                    p.circle("FURNITURE", o["center"], w)
                else:
                    p.poly("FURNITURE", [_local(o, w * math.cos(i * math.pi / 24), d * math.sin(i * math.pi / 24)) for i in range(48)])
            else:
                p.poly("FURNITURE", _corners(o))
        elif kind == "plant":
            p.circle("FURNITURE", o["center"], o["size"][0] / 2, False)
        elif kind in ("storage", "partition"):
            p.poly("FURNITURE", _corners(o))
    number = 0
    listed = []
    for e in units:
        number += 1
        listed.append((number, SHORT[e["kind"]], e["size"]))
        p.poly("EQUIP", _corners(e), fill=e["kind"] not in under)
        spot = e["center"]
        if e["region"] == "under_counter":  # 직원 쪽으로 비켜 카운터 이름·정수기와 안 겹치게
            host = next(o for o in objects if o["type"] == "counter")
            x = _in_local(host, spot)[0]
            spot = _local(host, x, -Z.front_sign(host, room) * (host["size"][1] / 2 - 0.1))
        p.text(spot, number, 2.2 if e["region"] == "under_counter" else 2.4)
    # 카운터 줄 치수와 이름 (손님 쪽)
    row = [o for o in objects if o["type"] in ("counter", "showcase")]
    main = next((o for o in row if kitchen and o["id"] == kitchen["counter_id"]), None)
    for o in row:
        side = Z.front_sign(main or o, room)
        a = math.radians((main or o).get("rot_z") or 0)
        front = (-math.sin(a) * side, math.cos(a) * side)
        w, d = o["size"][0] / 2, side * o["size"][1] / 2
        p.dim(_local(o, -w, d), _local(o, w, d), front, 5)
        name = "카운터" if o["type"] == "counter" else "쇼케이스"
        rot = (o.get("rot_z") or 0) % 180
        spot = _local(o, 0, side * 0.1) if o is main and under else o["center"]
        p.text(spot, name, 2.4, rot - 180 if rot > 90 else rot, box=True)
    if kitchen:
        work = Polygon(kitchen["polygon"])
        blocked = [Z.obj_poly(q) for q in row + units]
        free = work
        for b in blocked:
            free = free.difference(b)
        spot = max(getattr(free, "geoms", [free]), key=lambda g: g.area).representative_point()
        p.text((spot.x, spot.y), "주방", 3)
    return p, objects, listed


def _screens(p, space, cand):
    """새 벽. 주방 가벽은 3D처럼 앞면을 카운터 앞면에 맞추고 (integrated-kitchen.mjs counterScreens) 매장 벽에 묻힌 끝은 뺌."""
    kitchen = space.get("kitchen")
    room = Z.room_poly(space)
    counter = next((o for o in space["objects"] if kitchen and o["id"] == kitchen["counter_id"]), None)
    shapes = []
    for w in cand.get("partitions") or (kitchen or {}).get("screens", []):
        a, b, t = w["p1"], w["p2"], w["thickness"] / 2
        if counter and w.get("kind") == "kitchen":
            a, b = [_behind_front(counter, room, q, t) for q in (a, b)]
        if math.dist(a, b) > 0.01:
            shapes.append(LineString([a, b]).buffer(t, cap_style="square"))
    solid = [Z.obj_poly(o) for o in space["objects"] if o["type"] in ("counter", "showcase")]
    merged = unary_union(shapes).intersection(room).difference(unary_union(solid)) if shapes else Polygon()
    for g in getattr(merged, "geoms", [merged]):
        if g.area > 1e-3:
            p.poly("SCREEN", list(g.exterior.coords)[:-1])


def build(space, cand):
    """축척을 골라 (Plan, 물체 목록, 장비 목록, 원점 이동)."""
    xs, ys = zip(*space["room"]["polygon"])
    w, d = max(xs) - min(xs), max(ys) - min(ys)
    margin = 2 * (DIM2 + 7)
    for scale in SCALES:
        mm = scale / 1000
        if (w + 2 * WALL_T) / mm + margin <= AREA[2] - AREA[0] and (d + 2 * WALL_T) / mm + margin <= AREA[3] - AREA[1]:
            break
    plan, objects, units = _draw(space, cand, scale)
    origin = ((AREA[0] + AREA[2]) / 2 - (min(xs) + max(xs)) / 2 / plan.mm, (AREA[1] + AREA[3]) / 2 - (min(ys) + max(ys)) / 2 / plan.mm)
    return plan, objects, units, origin


def _table(space, cand, name, plan, objects, units):
    """오른쪽 표: [(제목, [(왼쪽, 오른쪽)])]"""
    area = space["room"]["area_m2"]
    registered = (space.get("building") or {}).get("area_registered_m2")
    info = [("매장", name), ("스타일", STYLE_NAME.get(cand["style"], cand["style"])),
            ("바닥 면적", f"{area:.1f} ㎡ ({area / 3.3058:.1f}평)")]
    if registered:
        info.append(("전용면적 (대장)", f"{registered:.1f} ㎡"))
    info += [("천장 높이", f"{space['room']['ceiling_h'] * 1000:,.0f}"), ("좌석", f"{len(cand['seats'])}석"),
             ("축척", f"1:{plan.scale} (A3)"), ("만든 날", datetime.date.today().isoformat())]
    size = lambda s: f"{s[0] * 1000:,.0f}×{s[1] * 1000:,.0f}"  # noqa: E731
    count = Counter((o["type"], size(o["size"])) for o in objects if o["type"] in KIND)
    fixed = [({"counter": "카운터", "showcase": "쇼케이스"}[o["type"]], f"{size(o['size'])}, 높이 {o['size'][2] * 1000:,.0f}")
             for o in objects if o["type"] in ("counter", "showcase")]
    rows = [(KIND[k], f"{s}   {n}개") for (k, s), n in sorted(count.items(), key=lambda t: (list(KIND).index(t[0][0]), t[0][1]))]
    return [("정보", info), ("카운터", fixed), ("주방 장비", [(f"{n}  {label}", size(s)) for n, label, s in units]), ("가구", rows)]


NOTE = ("단위 mm. 벽 치수는 안쪽 사이 거리예요.", "영상에서 복원한 치수로 만든 배치 검토용 도면이에요.", "시공·발주 전에 꼭 현장에서 실측해 주세요.", "문 여는 방향은 표시용이에요.")


def _font():
    for family in ("Malgun Gothic", "NanumGothic", "Noto Sans CJK KR", "Noto Sans KR", "AppleGothic"):
        try:
            return font_manager.FontProperties(fname=font_manager.findfont(family, fallback_to_default=False))
        except ValueError:
            continue
    raise RuntimeError("한글 글꼴이 없어 도면 글자를 쓸 수 없어요 (맑은 고딕 또는 나눔고딕 설치).")


def _figure(plan, origin, table):
    pt = 72 / 25.4
    font = _font()
    fig = Figure(figsize=(PAPER[0] / 25.4, PAPER[1] / 25.4))
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, PAPER[0]), ylim=(0, PAPER[1]))
    ax.axis("off")
    at = lambda q: (origin[0] + q[0] / plan.mm, origin[1] + q[1] / plan.mm)  # noqa: E731

    def write(x, y, s, h, rot=0, color="#222222", ha="center", box=False):
        extra = {"bbox": {"boxstyle": "square,pad=0.15", "fc": "white", "ec": "none", "alpha": 0.85}} if box else {}
        ax.text(x, y, s, fontproperties=font, fontsize=h * pt, rotation=rot, rotation_mode="anchor", color=color, ha=ha,
                va="center_baseline" if rot == 0 else "center", zorder=20, **extra)
    for z, item in enumerate(plan.items):
        kind, layer = item[:2]
        color, width, fill, _ = LAYERS[layer]
        order = 2 + z / 10000
        if kind == "ring":
            from matplotlib.path import Path
            from matplotlib.patches import PathPatch
            verts, codes = [], []
            for loop in (item[2], item[3][::-1] if _same_turn(item[2], item[3]) else item[3]):
                q = [at(v) for v in loop]
                verts += q + [q[0]]
                codes += [Path.MOVETO] + [Path.LINETO] * (len(q) - 1) + [Path.CLOSEPOLY]
            ax.add_patch(PathPatch(Path(verts, codes), fc=fill, ec=color, lw=width, zorder=order))
        elif kind == "poly":
            _, _, pts, closed, filled = item
            if closed:
                ax.add_patch(Patch([at(v) for v in pts], closed=True, fc=fill if filled and fill else "none", ec=color, lw=width, zorder=order,
                                   ls="--" if layer == "EQUIP" and not filled else "-"))
            else:
                q = [at(v) for v in pts]
                ax.plot([v[0] for v in q], [v[1] for v in q], color=color, lw=width, zorder=order, solid_capstyle="butt")
        elif kind == "circle":
            _, _, c, r, filled = item
            ax.add_patch(Circle(at(c), r / plan.mm, fc=fill if filled else "none", ec=color, lw=width, zorder=order))
        elif kind == "arc":
            _, _, c, r, a0, a1 = item
            ax.add_patch(Arc(at(c), 2 * r / plan.mm, 2 * r / plan.mm, theta1=a0, theta2=a1, ec=color, lw=width * 0.7, zorder=order))
        else:
            _, _, q, s, h, rot, box = item
            write(*at(q), s, h, rot, color, box=box)
    # 테두리·표
    ax.add_patch(Patch([(8, 8), (412, 8), (412, 289), (8, 289)], closed=True, fc="none", ec="#222222", lw=1))
    ax.plot([314, 314], [8, 289], color="#222222", lw=0.8)
    write(320, 279, "배치 평면도", 6, ha="left")
    y = 268
    step = min(6.0, (268 - 40) / max(1, sum(len(r) + 1.8 for _, r in table if r)))
    h = min(3.0, step * 0.55)
    for title, rows in table:
        if not rows:
            continue
        write(320, y, title, h * 1.1, color="#8a2f1c", ha="left")
        ax.plot([320, 406], [y - step * 0.5] * 2, color="#999999", lw=0.4)
        y -= step * 1.1
        for left, right in rows:
            write(320, y, left, h, ha="left")
            write(406, y, right, h, ha="right")
            y -= step
        y -= step * 0.7
    for i, s in enumerate(NOTE):
        write(320, 30 - i * 5, s, 2.7, color="#555555", ha="left")
    bar = 1 if plan.scale <= 60 else 2  # 축척 막대 (m)
    ax.plot([20, 20 + bar / plan.mm], [14, 14], color="#222222", lw=1.6, solid_capstyle="butt")
    write(20 + bar / plan.mm + 2, 14, f"{bar} m", 2.6, ha="left")
    return fig


def _same_turn(a, b):
    turn = lambda p: sum(x[0] * y[1] - y[0] * x[1] for x, y in zip(p, p[1:] + p[:1])) > 0  # noqa: E731
    return turn(a) == turn(b)


def _dxf(plan, table):
    """AutoCAD R12 DXF (실제 크기 mm, 한글 cp949)."""
    k, out = 1000, []

    def put(*pairs):
        for code, value in pairs:
            out.append(f"{code}\n{value:.3f}" if isinstance(value, float) else f"{code}\n{value}")
    put((0, "SECTION"), (2, "HEADER"), (9, "$ACADVER"), (1, "AC1009"), (9, "$DWGCODEPAGE"), (3, "ANSI_949"), (0, "ENDSEC"))
    put((0, "SECTION"), (2, "TABLES"), (0, "TABLE"), (2, "LTYPE"), (70, 1), (0, "LTYPE"), (2, "CONTINUOUS"), (70, 0), (3, "Solid"), (72, 65), (73, 0), (40, 0.0), (0, "ENDTAB"))
    put((0, "TABLE"), (2, "LAYER"), (70, len(LAYERS)))
    for name, (_, _, _, color) in LAYERS.items():
        put((0, "LAYER"), (2, name), (70, 0), (62, color), (6, "CONTINUOUS"))
    put((0, "ENDTAB"), (0, "TABLE"), (2, "STYLE"), (70, 1), (0, "STYLE"), (2, "KOR"), (70, 0), (40, 0.0), (41, 1.0), (50, 0.0), (71, 0), (42, 2.5), (3, "malgun.ttf"), (4, ""))
    put((0, "ENDTAB"), (0, "ENDSEC"), (0, "SECTION"), (2, "ENTITIES"))

    def pline(layer, pts, closed):
        put((0, "POLYLINE"), (8, layer), (66, 1), (10, 0.0), (20, 0.0), (30, 0.0), (70, 1 if closed else 0))
        for x, y in pts:
            put((0, "VERTEX"), (8, layer), (10, float(x * k)), (20, float(y * k)), (30, 0.0))
        put((0, "SEQEND"), (8, layer))

    def text(layer, x, y, s, h, rot=0.0, align=1):
        put((0, "TEXT"), (8, layer), (10, float(x * k)), (20, float(y * k)), (30, 0.0), (40, float(h * plan.scale)), (1, s), (50, float(rot)), (7, "KOR"))
        put((72, align), (11, float(x * k)), (21, float(y * k)), (31, 0.0), (73, 2))
    for item in plan.items:
        kind, layer = item[:2]
        if kind == "ring":
            pline(layer, item[2], True)
            pline(layer, item[3], True)
        elif kind == "poly":
            pline(layer, item[2], item[3])
        elif kind == "circle":
            put((0, "CIRCLE"), (8, layer), (10, float(item[2][0] * k)), (20, float(item[2][1] * k)), (30, 0.0), (40, float(item[3] * k)))
        elif kind == "arc":
            put((0, "ARC"), (8, layer), (10, float(item[2][0] * k)), (20, float(item[2][1] * k)), (30, 0.0), (40, float(item[3] * k)),
                (50, float(item[4] % 360)), (51, float(item[5] % 360)))
        else:
            text(layer, *item[2], item[3], item[4], item[5])
    xs = [q[0] for i in plan.items if i[0] == "ring" for q in i[2]]
    ys = [q[1] for i in plan.items if i[0] == "ring" for q in i[2]]
    x, y = max(xs) + (DIM2 + 20) * plan.mm, max(ys)
    for title, rows in table:
        if not rows:
            continue
        for s in [f"[{title}]"] + [f"{a} : {b}" for a, b in rows] + [""]:
            if s:
                text("TEXT", x, y, s, 3, align=0)
            y -= 6 * plan.mm
    for s in NOTE:
        text("TEXT", x, y, s, 2.6, align=0)
        y -= 6 * plan.mm
    put((0, "ENDSEC"), (0, "EOF"))
    return ("\r\n".join("\r\n".join(v.split("\n")) for v in out) + "\r\n").encode("cp949", errors="replace")


def make(space, cand, name, formats=("pdf", "png", "svg", "dxf")):
    """→ {형식: bytes}. 'zip' 을 넣으면 네 형식을 묶음. name = 표에 적을 매장 이름."""
    bad = set(formats) - set(FORMATS)
    if bad:
        raise ValueError(f"없는 도면 형식: {', '.join(sorted(bad))}")
    space = Z.face_walls_inward(space)
    plan, objects, units, origin = build(space, cand)
    table = _table(space, cand, name, plan, objects, units)
    wanted = set(formats) | ({"pdf", "png", "svg", "dxf"} if "zip" in formats else set())
    out = {}
    if wanted & {"pdf", "png", "svg"}:
        with matplotlib.rc_context({"pdf.fonttype": 42, "svg.fonttype": "path"}):
            fig = _figure(plan, origin, table)
            for f in ("pdf", "png", "svg"):
                if f in wanted:
                    b = io.BytesIO()
                    fig.savefig(b, format=f, dpi=200, facecolor="white")
                    out[f] = b.getvalue()
    if "dxf" in wanted:
        out["dxf"] = _dxf(plan, table)
    if "zip" in formats:
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
            for f in ("pdf", "png", "svg", "dxf"):
                z.writestr(f"{file_name(name, cand)}.{f}", out[f])
        out["zip"] = b.getvalue()
    return {f: out[f] for f in formats}


def file_name(name, cand):
    return f"{name}_{STYLE_NAME.get(cand['style'], cand['style']).replace(' ', '')}_평면도"


def of_scene(scene, style, fmt):
    """3D 장면의 지금 상태 → (파일 이름, bytes)."""
    import c1_store
    st = c1_store.get(scene, style)
    return f"{file_name(st['sid'], st['cand'])}.{fmt}", make(st["space"], st["cand"], st["sid"], (fmt,))[fmt]


if __name__ == "__main__":
    import pathlib
    sys.stdout.reconfigure(encoding="utf-8")
    scene_, style_, folder = sys.argv[1:4]
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for f_ in FORMATS:
        fname, data = of_scene(scene_, style_, f_)
        (folder / fname).write_bytes(data)
        print(folder / fname, len(data))
