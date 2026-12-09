"""배치 최적화 시험 공간 5개 (12.09 혁준: 공간이 달라지면 배치도 달라지는지 봄).

합성 상가 설계도(spec) 형식으로 만들어 synth_to_space → C1 추천 3안 → 평면 그림·숫자.
| T1 좁고 긴 상가 | 3.4×15 m, 앞 유리, 카운터 맨 안쪽 |
| T2 넓고 얕은 상가 | 15×6.5 m, 앞 전체 유리, 문 오른쪽 끝, 카운터 오른쪽 벽 |
| T3 ㄱ자 상가 | 앞 12 m, 왼쪽 깊이 14 m · 오른쪽 7 m, 카운터 왼쪽 안쪽 (뒤 2.8 m → 주방 벽) |
| T4 기둥 많은 중형 | 12×11 m, 기둥 4개, 왼쪽 벽 창, 카운터 뒤 오른쪽 |
| T5 모서리 사다리꼴 | 앞 10 m · 뒤 13 m, 오른쪽 비스듬한 유리벽(모퉁이), 카운터 왼쪽 벽, 기둥 1개 |

쓰기: python test_spaces.py [T1 ...]  → D:/cafe-preset/c1_test/<T>/ (spec.json, space.json, plan_<후보>.png, 숫자)
"""
import json
import math
import pathlib
import sys

import layout
import run_c1
import synth_to_space

OUT = pathlib.Path("D:/cafe-preset/c1_test")
H = 3.1


def walls_of(poly, street=(0,)):
    return [{"id": f"wall_{i}", "p1": poly[i], "p2": poly[(i + 1) % len(poly)], "h": H, "thickness": 0.2,
             "neighbor": "street" if i in street else "unit"} for i in range(len(poly))]


def glass(wid, off, w, i=0):
    return {"id": f"glass_front_{i}", "type": "glass_front", "wall": wid, "offset": off, "w": w, "h": 2.7, "sill": 0.05}


def window(wid, off, w, i=0):
    return {"id": f"window_{i}", "type": "window", "wall": wid, "offset": off, "w": w, "h": 1.4, "sill": 1.0}


def door(wid, off, w=1.2):
    return {"id": "door_0", "type": "door", "wall": wid, "offset": off, "w": w, "h": 2.2, "sill": 0.0, "is_entrance": True, "glazed": True}


def counter(x, y, rot, w=2.4):
    return {"id": "counter_0", "type": "counter", "model": None, "center": [x, y, 0.5], "size": [w, 0.7, 1.0], "rot_z": rot}


def col(i, x, y, s=0.6):
    return {"id": f"column_{i}", "center": [x, y], "size": [s, s], "h": H, "round": False, "attached": False}


def spec(name, seed, poly, openings, objects, columns=(), street=(0,)):
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    return {"store_id": name, "seed": seed, "room": {"w": max(xs), "d": max(ys), "h": H, "polygon": poly},
            "walls": walls_of(poly, street), "openings": openings, "columns": list(columns), "objects": objects,
            "fixtures": [], "materials": {"floor": "floor_concrete", "wall": "wall_paint", "ceiling": "ceiling_gypsum"}}


def spaces():
    out = {}
    # T1 좁고 긴: 앞 3.4 m 전체 유리 + 문, 카운터는 맨 안쪽 벽 앞 (뒤 1.0 m)
    p = [[0, 0], [3.4, 0], [3.4, 15], [0, 15]]
    out["T1"] = spec("T1", 90001, p, [glass("wall_0", 1.7, 3.2), door("wall_0", 2.6, 1.0)], [counter(1.7, 15 - 1.0 - 0.35, 180, 2.2)])
    # T2 넓고 얕은: 앞 15 m 유리, 문 오른쪽 끝, 카운터는 오른쪽 벽 앞 (뒤 1.0 m, 정면 −x)
    p = [[0, 0], [15, 0], [15, 6.5], [0, 6.5]]
    out["T2"] = spec("T2", 90002, p, [glass("wall_0", 7.0, 13.0), door("wall_0", 14.0, 1.4)], [counter(15 - 1.0 - 0.35, 3.8, 90, 2.4)])
    # T3 ㄱ자: 왼쪽 깊이 14, 오른쪽 7. 카운터 왼쪽 안쪽 (뒤 2.8 m → 주방 벽), 오른쪽 계단벽에 창
    p = [[0, 0], [12, 0], [12, 7], [6, 7], [6, 14], [0, 14]]
    out["T3"] = spec("T3", 90003, p, [glass("wall_0", 6.0, 10.0), door("wall_0", 1.5, 1.2), window("wall_2", 3.0, 4.0)],
                     [counter(3.0, 14 - 2.8 - 0.35, 180, 2.6)])
    # T4 기둥 4개: 12×11, 왼쪽 벽 창 2개, 카운터 뒤 오른쪽
    p = [[0, 0], [12, 0], [12, 11], [0, 11]]
    out["T4"] = spec("T4", 90004, p, [glass("wall_0", 6.0, 6.0), door("wall_0", 6.0, 1.6), window("wall_3", 3.0, 2.0, 0), window("wall_3", 7.5, 2.0, 1)],
                     [counter(8.5, 11 - 1.0 - 0.35, 180, 2.6)],
                     [col(0, 4.0, 3.7), col(1, 8.0, 3.7), col(2, 4.0, 7.3), col(3, 8.0, 7.3)])
    # T5 모서리 사다리꼴: 앞 10, 뒤 13, 오른쪽 비스듬한 벽(유리, 길가), 카운터 왼쪽 벽 (정면 +x), 기둥 1개
    p = [[0, 0], [10, 0], [13, 9], [0, 9]]
    L1 = math.dist(p[1], p[2])
    out["T5"] = spec("T5", 90005, p, [glass("wall_0", 6.0, 6.5), door("wall_0", 1.6, 1.2), glass("wall_1", L1 / 2, L1 - 1.0, 1)],
                     [counter(1.0 + 0.35, 6.0, 270, 2.4)], [col(0, 6.5, 5.0, 0.7)], street=(0, 1))
    return out


def run(name, sp):
    d = OUT / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "spec.json").write_text(json.dumps(sp, ensure_ascii=False, indent=1), encoding="utf-8")
    space = synth_to_space.convert(sp)
    space, cands, notes = layout.make_candidates(space, {"style": "recommend", "purpose": {}, "seats": None})
    (d / "space.json").write_text(json.dumps(space, ensure_ascii=False), encoding="utf-8")
    rows = []
    for c in cands:
        (d / f"cand_{c['candidate_id']}.json").write_text(json.dumps(c, ensure_ascii=False, default=float), encoding="utf-8")
        run_c1.draw(d / f"plan_{c['candidate_id']}.png", space, c)
        m = c["metrics"]
        rows.append((c["candidate_id"], c["style"], m["seats"], m["min_aisle_m"]))
    return space, cands, notes, rows


def main(names):
    sps = spaces()
    for n in names or sps:
        space, cands, notes, rows = run(n, sps[n])
        print(f"== {n} {space['room']['area_m2']}㎡")
        for t in notes:
            print("  ", t)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
