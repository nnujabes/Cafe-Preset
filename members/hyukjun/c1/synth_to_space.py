"""합성 상가 설계도(spec) → 공간 JSON (C1 시험용). 고정 물체(카운터·쇼케이스)만 objects 에 넣음.

사용: python synth_to_space.py <spec.json> <출력.json> [--cut left|right]   (--cut: 뒤쪽 모서리를 잘라 ㄱ자로)
"""
import argparse
import json
import math
import pathlib
import sys

import zones as Z

MAT = {"wall_paint", "wall_gypsum", "wall_brick", "wall_wood", "wall_tile"}


def convert(spec, cut=None):
    W, D, H = spec["room"]["w"], spec["room"]["d"], spec["room"]["h"]
    walls = [dict(w) for w in spec["walls"]]
    poly = [list(p) for p in spec["room"].get("polygon") or [[0, 0], [W, 0], [W, D], [0, D]]]  # 합성 v2: ㄱ자 윤곽 그대로
    if cut:  # 뒤쪽 모서리를 폭 40% × 깊이 35% 만큼 잘라 ㄱ자 (앞벽 wall_0 은 그대로)
        cw, cd = round(W * 0.4, 2), round(D * 0.35, 2)
        if cut == "right":
            poly = [[0, 0], [W, 0], [W, D - cd], [W - cw, D - cd], [W - cw, D], [0, D]]
        else:
            poly = [[0, 0], [W, 0], [W, D], [cw, D], [cw, D - cd], [0, D - cd]]
        walls = []
        for i in range(len(poly)):
            walls.append({"id": f"wall_{i}", "p1": poly[i], "p2": poly[(i + 1) % len(poly)], "h": H, "thickness": 0.2,
                          "neighbor": "street" if i == 0 else "unit"})
    wall_ids = {w["id"] for w in walls}
    mat = spec["materials"]["wall"] if spec["materials"]["wall"] in MAT else "wall_paint"
    for w in walls:
        w.update({"material": mat, "conf": 0.9})
        w["neighbor"] = w.get("neighbor", "unit")
    openings = []
    for o in spec["openings"]:
        if o["wall"] not in wall_ids or (cut and o["wall"] != "wall_0"):
            continue
        q = {k: o[k] for k in ("id", "type", "wall", "offset", "w", "h", "sill")}
        q["conf"] = 0.9
        if o["type"] == "door":
            q["is_entrance"], q["glazed"] = bool(o.get("is_entrance")), bool(o.get("glazed"))
        openings.append(q)
    room = Z.Polygon(poly)
    cols = [{"id": c["id"], "center": c["center"], "size": c["size"], "h": H, "conf": 0.9} for c in spec["columns"]
            if room.contains(Z.column_poly(c))]
    objs = []
    for o in spec["objects"]:
        if o["type"] in ("counter", "showcase") and room.contains(Z.obj_poly(o)):
            objs.append({"id": o["id"], "type": o["type"], "model": None, "center": o["center"], "size": o["size"],
                         "rot_z": o.get("rot_z", 0), "color": None, "conf": 0.9})
    glass = sum(o["w"] * o["h"] for o in openings if o["type"] in ("glass_front", "window"))
    wall_area = sum(math.dist(w["p1"], w["p2"]) * H for w in walls)
    wood_doors = sum(o["w"] * o["h"] for o in openings if o["type"] == "door" and not o["glazed"])
    area = round(room.area, 2)
    space = {
        "meta": {"store_id": f"S9{spec['seed']:05d}{ {None: 0, 'left': 1, 'right': 2}[cut]}", "version": 1, "source": "synthetic", "recon": "synthetic",
                 "scale_method": "synthetic", "created": "2026-12-03", "id_spec": "v1.7", "schema": "space_json_v1.6 (12.01)"},
        "room": {"polygon": poly, "area_m2": area, "ceiling_h": H, "ceiling_h_conf": 1.0, "volume_m3": round(area * H, 1),
                 "surfaces_area": {"floor": area, "ceiling": area, "wall": round(wall_area - glass - wood_doors, 1), "glass": round(glass, 1)},
                 "above": "unknown"},
        "walls": walls, "openings": openings, "columns": cols, "objects": objs,
        "surfaces": {"floor": spec["materials"]["floor"], "ceiling": spec["materials"]["ceiling"], "floor_conf": 1.0, "ceiling_conf": 1.0,
                     "floor_color": None, "wall_color": None, "ceiling_color": None},
        "lighting": {"brightness": 0, "warmth": 0},
        "fixtures": [{"id": f["id"], "type": f["type"], "pos": f["pos"], "views": 3, "visible": 3, "conf": 1.0} for f in spec["fixtures"]
                     if room.contains(Z.Point(f["pos"][:2]))],
        "zones": [],
        "building": {"use": None, "floor": 1, "area_registered_m2": None, "violation": None},
        "quality": {"area_check_ratio": None, "warnings": []},
    }
    space["zones"] = Z.zones_json(Z.zone_geoms(space))
    return space


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("out")
    ap.add_argument("--cut", choices=["left", "right"])
    a = ap.parse_args()
    s = convert(json.loads(pathlib.Path(a.spec).read_text(encoding="utf-8")), a.cut)
    pathlib.Path(a.out).write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    print("→", a.out, s["meta"]["store_id"], "면적", s["room"]["area_m2"])
