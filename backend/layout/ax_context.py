"""A.X에 넘길 공간 요약·물체 목록 (12.10, 이슈 #100 5장 1번 → C1이 만듦).

- space_line(space) → 'TASK=requirements' 의 "공간:" 줄
  예: '전용 72㎡(폭 6m×깊이 12m), 천장 3.2m, 전면 유리, 기둥 1개, 10–20평·좁고 긴'
- objects(space, cand) → [(id, 설명)]  ax_client.sys_modify 의 objects
  예: [("counter_0", "카운터"), ("table_2_0", "2인 테이블, 창가")]
  위치 이름 = 공간 구역 우선순위(입구 > 카운터 앞 > 기둥 옆 > 창가 > 안쪽)로 가구 중심이 든 곳
- window_line(space) → "창가 쪽으로" 를 풀 때 쓰는 창 벽 줄 (#97: A.X 입력에 창 벽 한 줄)
이름은 ID 명세 json(furniture_types·fixed_objects)에서 읽음.
"""
import json
import pathlib

import strategy as ST
import zones as Z

SPEC = json.loads((pathlib.Path(__file__).resolve().parents[2] / "docs" / "id_spec" / "cafepreset_id_spec.json").read_text(encoding="utf-8"))
NAMES = {**{k: (v["name"] if isinstance(v, dict) else v) for k, v in SPEC["furniture_types"].items()}, **{k: v["name"] for k, v in SPEC["fixed_objects"].items()}}
WHERE = {"entrance": "입구", "counter": "카운터 앞", "column_side": "기둥 옆", "window": "창가", "inner": "안쪽"}
SKIP = {"pendant_light", "rug", "speaker"}  # 말로 고르기 어려운 것 (3D에서 골라야 함)


def where(space, xy):
    zs = space.get("zones") or Z.zones_json(Z.zone_geoms(space))
    return WHERE.get(Z.zone_of(xy, zs), "안쪽")


def objects(space, cand):
    """후보 가구 + 목록에 넣는 고정 물체 → [(id, 설명)]."""
    zs = space.get("zones") or Z.zones_json(Z.zone_geoms(space))
    out = []
    fixed = [o for o in space.get("objects", []) if SPEC["fixed_objects"].get(o["type"], {}).get("in_object_list")]
    seen = set()
    for f in fixed + list(cand.get("furniture", [])):
        if f["id"] in seen or f["type"] in SKIP:
            continue
        seen.add(f["id"])
        name = NAMES.get(f["type"], f["type"])
        if f["type"] == "sofa" and f["size"][1] <= 0.6 + 1e-6:
            name = "벽 벤치"
        if f["type"] == "bar_table" and (f.get("top_h") or f["size"][2]) <= 0.5:
            name = "낮은 탁자"
        w = WHERE.get(Z.zone_of(f["center"][:2], zs), "안쪽")
        out.append((f["id"], name if f["type"] in SPEC["fixed_objects"] else f"{name}, {w}"))
    return out


def window_line(space):
    walls = {w["id"]: w for w in space["walls"]}
    glass = [o for o in space.get("openings", []) if o.get("type") in ("glass_front", "window")]
    if not glass:
        return "창: 없음"
    side = {}
    for o in glass:
        w = walls[o["wall"]]
        (ux, uy), (nx, ny), _ = Z.wall_axes(w)
        # 입구 기준 방향: 안쪽 법선의 반대쪽이 벽 위치
        d = "앞(입구 벽)" if ny > 0.7 else "안쪽 끝" if ny < -0.7 else "왼쪽" if nx > 0.7 else "오른쪽" if nx < -0.7 else "비스듬한 벽"
        side[d] = side.get(d, 0) + o["w"]
    return "창: " + ", ".join(f"{d} {L:.1f}m" for d, L in side.items())


def space_line(space):
    area = (space.get("building") or {}).get("area_registered_m2") or space["room"]["area_m2"]
    xs = [p[0] for p in space["room"]["polygon"]]
    ys = [p[1] for p in space["room"]["polygon"]]
    glass = any(o.get("type") == "glass_front" for o in space.get("openings", []))
    cols = len(space.get("columns", []))
    c = ST.classify(space)
    parts = [f"전용 {area:.0f}㎡(폭 {max(xs) - min(xs):.0f}m×깊이 {max(ys) - min(ys):.0f}m)", f"천장 {space['room']['ceiling_h']:.1f}m"]
    if glass:
        parts.append("전면 유리")
    if cols:
        parts.append(f"기둥 {cols}개")
    parts.append(f"{ST.NAME[c['size']]}·{ST.NAME[c['shape']]}")
    return ", ".join(parts)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    sp = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    cd = json.loads(pathlib.Path(sys.argv[2]).read_text(encoding="utf-8"))
    print(space_line(sp))
    print(window_line(sp))
    print(", ".join(f"{i}({d})" for i, d in objects(sp, cd)))
