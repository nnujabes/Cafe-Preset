"""C1 실행: 공간 JSON + 요구사항 JSON → 구역을 채운 공간 JSON, 배치 후보 a·b·c, 평면 그림, 검사.

사용: python run_c1.py <공간.json> <요구사항.json> --out <폴더>
"""
import argparse
import math
import json
import pathlib
import subprocess
import sys
import time

from PIL import Image, ImageDraw

import layout
import zones as Z

HERE = pathlib.Path(__file__).resolve().parent
VALIDATE = HERE.parents[1] / "docs" / "schemas" / "space" / "tools" / "validate_space.py"
COLOR = {"table_2": (196, 160, 110), "table_4": (176, 130, 80), "bar_table": (140, 100, 60), "bar_stool": (220, 190, 140),
         "sofa": (120, 150, 190), "armchair": (150, 175, 205), "seat_single": (230, 200, 150), "plant": (110, 170, 110),
         "counter": (90, 90, 90), "showcase": (130, 130, 130), "partition": (60, 120, 60)}
ZONE_COLOR = {"entrance": (255, 210, 210), "counter": (255, 235, 200), "column_side": (230, 230, 255), "window": (210, 240, 255)}


def draw(path, space, cand):
    s = 60  # 1m 당 픽셀
    x0, y0, x1, y1 = Z.room_poly(space).bounds
    W, H = int((x1 - x0) * s) + 40, int((y1 - y0) * s) + 70
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)

    def at(x, y):
        return 20 + (x - x0) * s, 20 + (y1 - y) * s  # 입구(y=0)가 아래

    for z in space["zones"]:
        if z["id"] in ZONE_COLOR:
            d.polygon([at(*p) for p in z["polygon"]], fill=ZONE_COLOR[z["id"]])
    d.polygon([at(*p) for p in space["room"]["polygon"]], outline="black", width=3)
    walls = {w["id"]: w for w in space["walls"]}
    for o in space["openings"]:
        u, n, L = Z.wall_axes(walls[o["wall"]])
        px, py = walls[o["wall"]]["p1"]
        a = (px + u[0] * (o["offset"] - o["w"] / 2), py + u[1] * (o["offset"] - o["w"] / 2))
        b = (px + u[0] * (o["offset"] + o["w"] / 2), py + u[1] * (o["offset"] + o["w"] / 2))
        col = (60, 140, 220) if o["type"] != "door" else ((220, 40, 40) if o.get("is_entrance") else (160, 90, 40))
        d.line([at(*a), at(*b)], fill=col, width=6 if o["type"] == "door" else 4)
    for c in space["columns"]:
        d.polygon([at(*p) for p in list(Z.column_poly(c).exterior.coords)], fill=(60, 60, 60))
    for w in cand.get("partitions", []):  # v1.9 주방 벽 (문은 빈칸)
        (ax, ay), (bx, by) = w["p1"], w["p2"]
        L = math.hypot(bx - ax, by - ay)
        cuts = [(0.0, L)]
        if w["door"]:
            o, dw = w["door"]["offset"], w["door"]["w"]
            cuts = [(0.0, o - dw / 2), (o + dw / 2, L)]
        for s0, s1 in cuts:
            if s1 - s0 > 0.01:
                pa = (ax + (bx - ax) * s0 / L, ay + (by - ay) * s0 / L)
                pb = (ax + (bx - ax) * s1 / L, ay + (by - ay) * s1 / L)
                d.line([at(*pa), at(*pb)], fill=(40, 40, 40), width=max(3, int(w["thickness"] * s)))
    from spec import table_shape
    style = cand.get("style")
    for f in cand["furniture"]:
        if f["type"] == "pendant_light":
            continue
        t = f["type"]
        if t in ("table_2", "table_4"):  # 12.09: 세트 박스 대신 상판 + 의자 (곡선 스타일은 둥근 상판)
            tw, td = f.get("top_size") or ((0.7, 0.7) if t == "table_2" else (1.2, 0.8))
            r = math.radians(f["rot_z"] or 0)
            top = {"center": f["center"], "size": [tw, td, 0.75], "rot_z": f["rot_z"]}
            for q in layout.seat_points(f):
                cx, cy = at(*q)
                d.rectangle([cx - 12, cy - 12, cx + 12, cy + 12], fill=COLOR["seat_single"], outline=(40, 40, 40))
            if table_shape(style, f) == "round":
                cx, cy = at(f["center"][0], f["center"][1])
                rr = min(tw, td) / 2 * s if t == "table_2" else None
                if rr:
                    d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=COLOR[t], outline=(40, 40, 40))
                else:
                    a_, b_ = tw / 2 * s, td / 2 * s
                    if round(f["rot_z"] or 0) % 180 == 90:
                        a_, b_ = b_, a_
                    d.ellipse([cx - a_, cy - b_, cx + a_, cy + b_], fill=COLOR[t], outline=(40, 40, 40))
            else:
                d.polygon([at(*p) for p in list(Z.obj_poly(top).exterior.coords)], fill=COLOR[t], outline=(40, 40, 40))
            continue
        if t == "bar_table" and f["size"][2] < 0.85 and table_shape(style, f) == "round":
            cx, cy = at(f["center"][0], f["center"][1])
            a_, b_ = f["size"][0] / 2 * s, f["size"][1] / 2 * s
            if round(f["rot_z"] or 0) % 180 == 90:
                a_, b_ = b_, a_
            d.ellipse([cx - a_, cy - b_, cx + a_, cy + b_], fill=COLOR[t], outline=(40, 40, 40))
            continue
        pts = [at(*p) for p in list(Z.obj_poly(f).exterior.coords)]
        d.polygon(pts, fill=COLOR.get(t, (200, 200, 200)), outline=(40, 40, 40))
    for f in cand["furniture"]:
        if f["type"] == "pendant_light":
            cx, cy = at(f["center"][0], f["center"][1])
            d.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], outline=(230, 160, 0), width=2)
    for st in cand["seats"]:
        cx, cy = at(*st["pos"])
        d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=(30, 30, 30))
    for sp in cand["speakers"]:
        cx, cy = at(sp["pos"][0], sp["pos"][1])
        d.rectangle([cx - 5, cy - 5, cx + 5, cy + 5], outline=(200, 0, 200), width=2)
    m = cand["metrics"]
    d.text((20, H - 40), f"candidate {cand['candidate_id']} ({cand['style']})  seats {m['seats']}  min aisle {m['min_aisle_m']}m", fill="black")
    im.save(path)


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("space")
    ap.add_argument("req")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    space = json.loads(pathlib.Path(a.space).read_text(encoding="utf-8-sig"))
    req = json.loads(pathlib.Path(a.req).read_text(encoding="utf-8-sig"))
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    space2, cands, notes = layout.make_candidates(space, req)
    sec = time.perf_counter() - t0
    sp = out / f"space_{space['meta']['store_id']}.json"
    sp.write_text(json.dumps(space2, ensure_ascii=False, indent=1), encoding="utf-8")
    files = []
    for c in cands:
        p = out / f"candidate_{space['meta']['store_id']}_{c['candidate_id']}.json"
        p.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
        draw(out / f"plan_{c['candidate_id']}.png", space2, c)
        files.append(str(p))
        kinds = {}
        for f in c["furniture"]:
            kinds[f["type"]] = kinds.get(f["type"], 0) + 1
        print(f"후보 {c['candidate_id']} ({c['style']}): 좌석 {c['metrics']['seats']}, 최소 통로 {c['metrics']['min_aisle_m']}m, 가구 {kinds}")
    for n in notes:
        print("메모:", n)
    print(f"계산 {sec:.1f}초 → {out}")
    r = subprocess.run([sys.executable, str(VALIDATE), str(sp)] + files, capture_output=True, text=True, encoding="utf-8",
                       env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
    print("검사:", (r.stdout + r.stderr).strip()[-2000:])


if __name__ == "__main__":
    main()
