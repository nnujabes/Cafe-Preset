"""건축물대장 전용면적 → 공간 JSON에 넣고, 영상으로 잰 넓이와 비교 (12.14 혁준).

    space = area_check.apply(space, building)   # building = 병수 building.lookup(...)["building"], 없으면 None

- building 값을 공간 JSON에 넣음 → C1이 27㎡ 최소 면적을 전용면적으로 판단
- 영상 공간(scale_method "none")이면 quality.area_check_ratio = 영상 넓이 ÷ (전용면적 × k), 0.7–1.3 밖이면 area_mismatch
- 크기는 바꾸지 않음. 벽·점 지도·카메라를 함께 바꿔야 하고, 일부만 찍힌 영상을 늘리면 방 모양이 틀어짐
- 받은 space는 고치지 않고 새로 돌려줌

명령줄: python area_check.py space.json 42.5 [출력.json]
"""
import copy, json, sys

K = 0.9              # 전용면적(벽 중심선) → 실제 바닥. 공간 스키마의 처음 값, 실사로 확인 전
LOW, HIGH = 0.7, 1.3  # validate_space.py 와 같은 범위
KEYS = ("use", "floor", "area_registered_m2", "violation")


def apply(space, building, k=K):
    out = copy.deepcopy(space)
    b = building or {}
    reg = b.get("area_registered_m2")
    reg = float(reg) if reg and float(reg) > 0 else None
    out["building"] = {**{key: b.get(key) for key in KEYS}, "area_registered_m2": reg}
    if b.get("address"):
        out["building"]["address"] = b["address"]
    if out["meta"]["scale_method"] != "none":  # 합성·이미 크기를 맞춘 공간은 비교하지 않음
        return out
    q = out["quality"]
    warn = set(q["warnings"]) - {"area_unknown", "area_mismatch"}
    out["meta"].pop("scale_k", None)
    if reg is None:
        q["area_check_ratio"] = None
        warn.add("area_unknown")
    else:
        out["meta"]["scale_k"] = k
        q["area_check_ratio"] = round(out["room"]["area_m2"] / (reg * k), 3)
        if not LOW <= q["area_check_ratio"] <= HIGH:
            warn.add("area_mismatch")
    q["warnings"] = sorted(warn)
    return out


if __name__ == "__main__":
    src, dst = sys.argv[1], (sys.argv[3] if len(sys.argv) > 3 else sys.argv[1])
    with open(src, encoding="utf-8") as f:
        result = apply(json.load(f), {"area_registered_m2": float(sys.argv[2])})
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print(result["room"]["area_m2"], "㎡ · 비율", result["quality"]["area_check_ratio"], result["quality"]["warnings"])
