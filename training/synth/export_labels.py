"""설계도 → 정답 파일
- layout/<id>.txt : SpatialLM 형식 (Wall / Door / Window / Bbox)
- cam/<id>.json   : 프레임별 카메라 위치·방향·화각 (설계도 camera 그대로)

SpatialLM 학습 라벨 이름 (README.md "정해 둔 것"): 유리 전면·창 → Window, 기둥 → column, 카운터 → counter,
쇼케이스 → refrigerator, 테이블 → dining table, 의자 → chair, 소파 → sofa, 수납장 → cabinet
사용: python export_labels.py <spec.json> <out_dir>
"""
import json
import math
import pathlib
import sys

LABEL = {"counter": "counter", "showcase": "refrigerator", "table": "dining table", "chair": "chair", "sofa": "sofa", "storage": "cabinet"}


def f(x):
    return f"{x:.2f}"


MIN_PANE = 0.3  # 문 옆에 남는 유리가 이보다 좁으면 창으로 넣지 않음 (m)


def split_glass(openings):
    """유리 전면을 같은 벽의 문 양옆 창으로 나눔 (정답에서 문·창이 겹치지 않게). 렌더 장면은 그대로"""
    out = []
    for o in openings:
        if o["type"] != "glass_front":
            out.append(o)
            continue
        segs = [(o["offset"] - o["w"] / 2, o["offset"] + o["w"] / 2)]
        for d in openings:
            if d["type"] != "door" or d["wall"] != o["wall"]:
                continue
            d0, d1 = d["offset"] - d["w"] / 2, d["offset"] + d["w"] / 2
            segs = [p for a, b in segs for p in ((a, min(b, d0)), (max(a, d1), b))]
        for k, (a, b) in enumerate(s for s in segs if s[1] - s[0] >= MIN_PANE):
            out.append({**o, "id": f"{o['id']}_{k}", "offset": (a + b) / 2, "w": b - a})
    return out


def layout_lines(spec):
    H = spec["room"]["h"]
    out, wid = [], {}
    for i, w in enumerate(spec["walls"]):
        (ax, ay), (bx, by) = w["p1"], w["p2"]
        out.append(f"wall_{i}=Wall({f(ax)},{f(ay)},0.00,{f(bx)},{f(by)},0.00,{f(w['h'])},{f(w['thickness'])})")
        wid[w["id"]] = (i, w)
    for k, w in enumerate(spec.get("inner_walls", [])):  # v2.1 가벽: 바깥 벽 다음 번호
        i = len(spec["walls"]) + k
        (ax, ay), (bx, by) = w["p1"], w["p2"]
        out.append(f"wall_{i}=Wall({f(ax)},{f(ay)},0.00,{f(bx)},{f(by)},0.00,{f(w['h'])},{f(w['thickness'])})")
        wid[w["id"]] = (i, w)
    nd = nw = 0
    for o in split_glass(spec["openings"]):
        i, w = wid[o["wall"]]
        (ax, ay), (bx, by) = w["p1"], w["p2"]
        L = math.dist((ax, ay), (bx, by))
        t = o["offset"] / L
        x, y = ax + (bx - ax) * t, ay + (by - ay) * t
        z = o["sill"] + o["h"] / 2
        if o["type"] == "door":
            out.append(f"door_{nd}=Door(wall_{i},{f(x)},{f(y)},{f(z)},{f(o['w'])},{f(o['h'])})")
            nd += 1
        else:
            out.append(f"window_{nw}=Window(wall_{i},{f(x)},{f(y)},{f(z)},{f(o['w'])},{f(o['h'])})")
            nw += 1
    nb = 0
    for c in spec["columns"]:
        x, y = c["center"]
        out.append(f"bbox_{nb}=Bbox(column,{f(x)},{f(y)},{f(H / 2)},0.00,{f(c['size'][0])},{f(c['size'][1])},{f(H)})")
        nb += 1
    for o in spec["objects"]:
        x, y, z = o["center"]
        w, d, h = o["size"]
        ang = math.radians(o["rot_z"])
        out.append(f"bbox_{nb}=Bbox({LABEL[o['type']]},{f(x)},{f(y)},{f(z)},{f(ang)},{f(w)},{f(d)},{f(h)})")
        nb += 1
    return out


if __name__ == "__main__":
    spec = json.load(open(sys.argv[1], encoding="utf-8"))
    root = pathlib.Path(sys.argv[2])
    (root / "layout").mkdir(parents=True, exist_ok=True)
    (root / "cam").mkdir(parents=True, exist_ok=True)
    sid = spec["store_id"]
    (root / "layout" / f"{sid}.txt").write_text("\n".join(layout_lines(spec)) + "\n", encoding="utf-8")
    json.dump(spec["camera"], open(root / "cam" / f"{sid}.json", "w", encoding="utf-8"))
    print(sid, "layout lines", len(layout_lines(spec)))
