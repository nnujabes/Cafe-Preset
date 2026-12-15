"""C1 배치 후보 → 3D 보기용 장면 (합성 설계도 형식).

합성 상가 설계도 → 공간 JSON (synth_to_space) → C1 후보 a·b·c → 장면 3개.
테이블 세트(table_2·table_4)는 상판 + 의자로 풀고, 소파·의자는 방 안쪽을 보게 돌림.
C1이 제안한 주방 벽(partitions)은 그대로 넘겨 backhouse.js가 그림.

쓰기: python c1_view.py [장면 id ...]   기본 synth_01096 synth_01069 synth_01111. 시험 공간: python c1_view.py T1 T2 T3 T4 T5
출력: D:/cafe-preset/assets/c1view/<장면>_<후보>.json → 보기 주소 ?scene=c1:<장면>_<후보>&style=<스타일>
"""
import copy
import json
import math
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # C1 도 같은 폴더 (backend/layout)
import equipment as EQ  # noqa: E402
import layout  # noqa: E402
from spec import table_shape  # noqa: E402
import partition as PT  # noqa: E402
import synth_to_space  # noqa: E402
import zones as Z  # noqa: E402
from shapely.geometry import LineString, Point  # noqa: E402

SPEC_DIR = pathlib.Path("D:/cafe-preset/final/render/v2/spec")
OUT = pathlib.Path("D:/cafe-preset/assets/c1view")
CHAIR = (0.45, 0.5, 0.8)
PLANTS = json.loads((HERE.parent / 'assets/plant_models.json').read_text(encoding='utf-8'))['models']
KITCHEN_MODELS = json.loads((HERE.parent / 'assets/kitchen_models.json').read_text(encoding='utf-8'))['equipment']
STOOL = (0.4, 0.4, 0.75)


def pick(a, b):
    """a 가 None 이 아니면 a (0° 도 값임 — 12.09: `a or b` 로 0° 의자가 반대로 돌던 것)."""
    return b if a is None else a


def face(px, py, tx, ty):
    """(px,py)에서 (tx,ty)를 보는 rot_z (rot 0 = 정면 +y)."""
    return round(math.degrees(math.atan2(-(tx - px), ty - py)), 1)


def local(f, u, v):
    a = math.radians(f["rot_z"])
    c, s = math.cos(a), math.sin(a)
    return f["center"][0] + c * u - s * v, f["center"][1] + s * u + c * v


def inward(room, f, walls=()):
    """벽·칸막이 쪽에 붙은 가구: 정면이 방 안쪽(앞이 더 넓은 쪽)을 보게 rot_z 를 고름."""
    best = None
    for r in (f["rot_z"], f["rot_z"] + 180):
        a = math.radians(r)
        d = (-math.sin(a), math.cos(a))
        p = (f["center"][0], f["center"][1])
        far = PT.ray(room, p, d)
        ray = LineString([p, (p[0] + d[0] * 50, p[1] + d[1] * 50)])
        for w in walls:
            hit = ray.intersection(w)
            if not hit.is_empty:
                far = min(far, Point(p).distance(hit))
        if best is None or far > best[0]:
            best = (far, r % 360)
    return best[1]


TOP_MODEL = {"round": "table_round_1", "square": "table_rect_1"}  # 12.09 곡선·직선 섞기 (spec.SHAPE)


def to_objects(cand, room):
    out = []

    cur = [None]  # 지금 풀고 있는 후보 가구 id (의자·상판이 어느 세트인지 = "of", check_facing 이 씀)

    def add(t, model, x, y, size, rot, src):
        out.append({"id": f"{src}_{len(out)}", "type": t, "model": model, "center": [round(x, 3), round(y, 3), size[2] / 2],
                    "size": list(size), "rot_z": rot, "of": cur[0]})

    bars = [f for f in cand["furniture"] if f["type"] == "bar_table" and f["size"][2] >= 0.8]
    tops = [f for f in cand["furniture"] if f["type"] in ("table_2", "table_4") or (f["type"] == "bar_table" and f["size"][2] < 0.85)]

    def toward_top(f):
        """가장 가까운 상판(1.2 m 안)을 보는 rot_z, 없으면 None."""
        x, y = f["center"][:2]
        near = [q for q in tops if math.dist(q["center"][:2], (x, y)) <= 1.2]
        if not near:
            return None
        q = min(near, key=lambda q: math.dist(q["center"][:2], (x, y)))
        return face(x, y, q["center"][0], q["center"][1])
    walls = [Z.obj_poly(f).exterior for f in cand["furniture"] if f["type"] == "partition"]
    # 12.09: 공용 테이블 = 붙은 4인 세트 둘 → 긴 상판 하나 (키트 communal 모델)
    t4 = [f for f in cand["furniture"] if f["type"] == "table_4"]
    pair = {}
    for i, a in enumerate(t4):
        for b in t4[i + 1:]:
            if a.get("model_source") == "user" or b.get("model_source") == "user":
                continue  # 직접 바꾼 상판 하나를 공용 테이블 합치기로 덮지 않음
            if a["id"] in pair or b["id"] in pair or a["rot_z"] != b["rot_z"]:
                continue
            if abs(math.dist(a["center"][:2], b["center"][:2]) - a["size"][0]) < 0.02:
                pair[a["id"]], pair[b["id"]] = b, a
    done = set()
    for f in cand["furniture"]:
        cur[0] = f["id"]
        t, (cx, cy, _), (w, d, h) = f["type"], f["center"], f["size"]
        if f["id"] in pair:
            if f["id"] in done:
                continue
            o = pair[f["id"]]
            done |= {f["id"], o["id"]}
            (tw, td) = f.get("top_size") or (1.2, 0.8)
            mx, my = (cx + o["center"][0]) / 2, (cy + o["center"][1]) / 2
            add("table", "table_communal", mx, my, (2 * tw, td, 0.75), f["rot_z"], t)
            along_x = abs(math.cos(math.radians(f["rot_z"]))) > 0.5  # 긴 변 방향
            for q in (f, o):
                for px, py in layout.seat_points(q):  # 긴 변 양쪽 의자 = 상판 가운데 줄을 봄
                    add("chair", "chair_wood_1", px, py, CHAIR, face(px, py, px, my) if along_x else face(px, py, mx, py), t)
            continue
        if t in ("counter", "showcase"):
            out.append({"id": f["id"], "type": t, "model": f"{t}_wood_1", "center": f["center"], "size": f["size"], "rot_z": f["rot_z"]})
        elif t == "table_2" and f.get("seats") == 1:  # 벽 벤치 앞 상판: 벤치 쪽 끝에 상판, 맞은편 의자 하나
            tx, ty = local(f, -w / 2 + 0.3, 0)
            add("table", "table_round_1", tx, ty, (0.6, 0.6, 0.75), f["rot_z"], t)
            px, py = local(f, w / 2 - 0.225, 0)
            add("chair", "chair_wood_1", px, py, CHAIR, face(px, py, tx, ty), t)
        elif t == "sofa" and w >= 2.0:  # 벽 붙박이 벤치 (3D 모양은 style3d.buildBench)
            out.append({"id": f["id"], "type": "bench", "model": "bench", "center": [cx, cy, h / 2], "size": [w, d, h],
                        "rot_z": f["rot_z"]})
        elif t in ("table_2", "table_4"):
            (tw, td), th = f["top_size"] or ((0.7, 0.7) if t == "table_2" else (1.2, 0.8)), 0.75
            add("table", TOP_MODEL[table_shape(cand["style"], f)], cx, cy, (tw, td, th), f["rot_z"], t)
            for px, py in layout.seat_points(f):
                add("chair", "chair_wood_1", px, py, CHAIR, face(px, py, cx, cy), t)
        elif t == "sofa" and d <= 0.6:  # 12.09: 벽 벤치 한 칸 (sofa 2석, 깊이 BENCH_D)
            out.append({"id": f["id"], "type": "bench", "model": "bench", "center": [cx, cy, h / 2], "size": [w, d, h],
                        "rot_z": f["rot_z"]})
        elif t == "bar_table" and 0.6 <= h < 0.85:  # 12.09: 벽 벤치 앞 상판 (앉는 높이), 모양은 spec.SHAPE
            add("table", TOP_MODEL[table_shape(cand["style"], f)], cx, cy, (w, d, 0.75), f["rot_z"], t)
        elif t == "bar_table" and h < 0.6:  # 12.09: 소파·암체어 앞 낮은 탁자
            add("table", "table_coffee_1", cx, cy, (w, d, h), f["rot_z"], t)
        elif t == "bar_table":
            add("table", "table_bar_1", cx, cy, (w, d, 1.05), inward(room, f, walls), t)
        elif t == "bar_stool":
            b = min(bars, key=lambda q: math.dist(q["center"][:2], (cx, cy))) if bars else None
            rot = 0
            if b:  # 12.09: 바 상판에서 가장 가까운 점을 봄 (긴 바 끝 스툴이 바 중심을 보며 돌던 것)
                br = math.radians(b["rot_z"] or 0)
                ux, uy = math.cos(br), math.sin(br)
                rx, ry = cx - b["center"][0], cy - b["center"][1]
                a_ = max(-b["size"][0] / 2, min(b["size"][0] / 2, rx * ux + ry * uy))
                b_ = max(-b["size"][1] / 2, min(b["size"][1] / 2, -rx * uy + ry * ux))
                rot = face(cx, cy, b["center"][0] + a_ * ux - b_ * uy, b["center"][1] + a_ * uy + b_ * ux)
            add("chair", "chair_stool_1", cx, cy, STOOL, rot, t)
        elif t == "sofa":
            add("sofa", "sofa_leather_1", cx, cy, (w, d, h), inward(room, f, walls), t)
        elif t == "armchair":  # 12.09: 라운지 = 낮은 탁자를 봄 (방 안쪽이 아니라)
            add("armchair", "armchair_1", cx, cy, (w, d, h), pick(toward_top(f), inward(room, f, walls)), t)
        elif t == "seat_single":  # 벽 벤치 맞은편 의자 = 앞 상판을 봄
            add("chair", "chair_wood_1", cx, cy, CHAIR, pick(toward_top(f), inward(room, f, walls)), t)
        elif t == "partition":  # 구역 나누기 칸막이 (3D 모양은 style3d.buildDivider)
            out.append({"id": f["id"], "type": "partition", "model": "partition", "center": f["center"], "size": f["size"], "rot_z": f["rot_z"]})
        elif t == "shelf":
            add("storage", "storage_shelf_1", cx, cy, (w, d, h), inward(room, f, walls), t)
        elif t in ("plant", "rug", "curtain"):
            out.append({"id": f["id"], "type": t, "model": t, "center": f["center"],
                        "size": [w, d, h], "rot_z": f["rot_z"]})
    by_id = {f["id"]: f for f in cand["furniture"]}
    for obj in out:
        source = by_id.get(obj.get("of") or obj["id"])
        if source is None:
            continue
        if source.get("color"):
            obj["color"] = source["color"]
        role = {"table_2": "table", "table_4": "table", "bar_table": "table",
                "seat_single": "chair", "bar_stool": "chair", "shelf": "storage"}.get(source["type"], source["type"])
        if source.get("model_source") == "user" and source.get("model") and obj["type"] == role:
            obj["asset_model"] = PLANTS[source["model"]]["file"] if source["model"] in PLANTS else f"v3/{source['model']}"
    return out


TEST_DIR = pathlib.Path("D:/cafe-preset/c1_test")  # 시험 공간 T1–T5 (c1/test_spaces.py)
VIEW_ONLY = {"colors": {"wall": [0.85, 0.82, 0.76], "floor": [0.62, 0.64, 0.66], "ceiling": [0.9, 0.9, 0.9]},
             "lights": {"kind": "downlight", "kelvin": 4000, "scale": 0.55, "sky": "day"}, "plan": "rect"}


def load_spec(sid):
    """합성 장면 id 또는 시험 공간(T1–T5). 시험 공간은 3D 보기에만 쓰는 값(색·조명)을 채움."""
    if sid in TEST:
        import test_spaces
        spec = test_spaces.spaces()[sid]
        for k, v in VIEW_ONLY.items():
            spec.setdefault(k, copy.deepcopy(v))
        if len(spec["room"]["polygon"]) != 4:
            spec["plan"] = "L"
        return spec
    return json.loads((SPEC_DIR / f"{sid}.json").read_text(encoding="utf-8"))


TEST = ("T1", "T2", "T3", "T4", "T5")


STATE = OUT / "state"  # 12.10: 장면별 C1 상태(공간 + 후보) — 3D에서 옮기기(serve.py /api/c1/move)가 읽고 고침


DOOR_H = 2.2  # 영상에서 잰 문 높이가 천장까지 닿을 때 (문틀 위를 못 봄) 쓰는 값


def closed_walls(polygon, walls, openings, height):
    """방 윤곽의 모든 변에 벽이 하나씩 있게 → (벽, 문·창).

    영상 복원은 벽 일부를 못 찾거나(3D에 뚫린 곳) 같은 벽을 여러 겹 찾음(12.14 S104: 뒤 벽 왼쪽 3 m 없음, 오른쪽은 세 겹).
    변마다 벽 하나를 끝에서 끝까지, 높이는 천장 높이로 (벽마다 2.68–2.72 로 어긋나던 것). 문·창은 같은 자리로 옮겨 잼. 방 안 벽은 그대로."""
    poly = [list(map(float, p)) for p in polygon]
    if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1])) < 0:
        poly.reverse()  # 벽 p1→p2 의 왼쪽이 방 안
    used, out, ops = set(), [], {o["id"]: o for o in openings}
    for i, (a, b) in enumerate(zip(poly, poly[1:] + poly[:1])):
        L = math.dist(a, b)
        if L < 0.05:
            continue
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        along = lambda p: (p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1]
        same = []
        for w in walls:
            p, q = w["p1"], w["p2"]
            n = math.dist(p, q)
            if w["id"] in used or w.get("neighbor") == "inner" or n < 1e-6:
                continue
            off = max(abs((x[0] - a[0]) * u[1] - (x[1] - a[1]) * u[0]) for x in (p, q))
            lo, hi = sorted((along(p), along(q)))
            if off < 0.3 and abs((q[0] - p[0]) * u[0] + (q[1] - p[1]) * u[1]) / n > 0.98 and min(hi, L) - max(lo, 0) > 0.5 * n:
                same.append((w, lo, hi))
        used |= {w["id"] for w, _, _ in same}
        has = {o["wall"] for o in openings}
        main = max(same, key=lambda r: (r[0]["id"] in has, r[2] - r[1]))[0] if same else {"id": f"view_{i}", "thickness": 0.1}
        wall = {**copy.deepcopy(main), "p1": a, "p2": b, "h": height,
                "neighbor": "street" if any(w.get("neighbor") == "street" for w, _, _ in same) else "unit"}
        out.append(wall)
        for w, _, _ in same:
            n = math.dist(w["p1"], w["p2"])
            for o in openings:
                if o["wall"] == w["id"]:
                    x, y = (w["p1"][k] + (w["p2"][k] - w["p1"][k]) / n * o["offset"] for k in (0, 1))
                    half = o["w"] / 2
                    ops[o["id"]] = {**o, "wall": wall["id"], "offset": round(min(max(along((x, y)), half), max(L - half, half)), 3)}
    out += [copy.deepcopy(w) for w in walls if w["id"] not in used]
    for k, o in ops.items():
        if o["type"] == "door" and not o.get("glazed") and o["h"] > height * 0.88:
            ops[k] = {**o, "h": DOOR_H}
    return out, list(ops.values())


def view_of(spec, sid, space2, c, notes):
    """C1 후보 → 3D 보기 장면 JSON."""
    room = Z.room_poly(space2)
    v = copy.deepcopy(spec)
    v["store_id"] = f"{sid}_{c['candidate_id']}"
    if (space2.get("meta") or {}).get("source") == "video":
        v["walls"], v["openings"] = closed_walls(v["room"]["polygon"], v["walls"], v["openings"], v["room"]["h"])
        number = re.search(r"\d+", str(space2["meta"].get("store_id") or ""))
        v["seed"] = int(number.group()) if number else 0  # 질감을 고르는 번호. 앱과 이 보기가 같은 매장에 같은 질감을 쓰게
    v["objects"] = to_objects(c, room)
    v["partitions"] = c.get("partitions", [])
    # 3D는 원본 spec만 복사하지 않고 C1이 실제 바꾼 마감도 전달받음.
    surfaces = space2["surfaces"]
    overrides = {}
    for key in ("floor", "wall", "ceiling"):
        change = {}
        if key != "wall" and surfaces.get(f"{key}_source") == "user":
            change["material"] = surfaces[key]
        if surfaces.get(f"{key}_color_source") == "user":
            change["color"] = surfaces[f"{key}_color"]
        if change:
            overrides[key] = change
    wall_changes = {w["id"]: {"material": w["material"]} for w in space2["walls"]
                    if w.get("material_source") == "user"}
    if wall_changes:
        overrides["walls"] = wall_changes
        nonglass = [w for w in space2["walls"] if w.get("material") != "wall_glass"]
        if nonglass and all(w["id"] in wall_changes for w in nonglass) and len({w["material"] for w in nonglass}) == 1:
            overrides.setdefault("wall", {})["material"] = nonglass[0]["material"]
    v["c1_mods"] = copy.deepcopy(c.get("mods", []))
    v["finish_overrides"] = overrides
    v["c1_lighting"] = copy.deepcopy(space2.get("lighting") or {})
    if space2.get('kitchen'):
        v['kitchen'] = copy.deepcopy(space2['kitchen'])
    v["equipment"], eq_notes = EQ.place(space2, c)  # 바·주방 장비 (3D 보기용)
    for item in v['equipment']:
        model = KITCHEN_MODELS.get(item['kind'])
        if model:
            item['asset_model'] = model['file']
            item['asset_body_size'] = model.get('body_size')
    v["c1"] = {"candidate": c["candidate_id"], "style": c["style"], "seats": c["metrics"]["seats"],
               "min_aisle_m": c["metrics"]["min_aisle_m"], "notes": notes, "revision": c.get("revision", 1)}
    return v, eq_notes


def save(sid, spec, space2, c, notes):
    v, eq_notes = view_of(spec, sid, space2, c, notes)
    (OUT / f"{v['store_id']}.json").write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / f"{v['store_id']}.json").write_text(json.dumps({"sid": sid, "spec": spec, "space": space2, "cand": c, "notes": notes},
                                                            ensure_ascii=False), encoding="utf-8")
    return v, eq_notes


def main(ids):
    OUT.mkdir(parents=True, exist_ok=True)
    for sid in ids:
        spec = load_spec(sid)
        space = synth_to_space.convert(spec)
        space2, cands, notes = layout.make_candidates(space, {"style": "recommend", "purpose": {}, "seats": None})
        eq_notes = []
        for c in cands:
            v, eq_notes = save(sid, spec, space2, c, notes)
            print(f"{v['store_id']}.json", c["style"], "좌석", c["metrics"]["seats"], "가벽", len(v["partitions"]), "물체", len(v["objects"]))
        for n in notes + eq_notes:
            print("  메모:", n)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:] or ["synth_01096", "synth_01069", "synth_01111", "synth_01092", "synth_01102"])
