"""전체 배치 바꾸기 (12.14 혁준): 방·카운터·주방·마감은 그대로, 손님 가구만 같은 스타일의 다른 안으로 새로 놓음.

가구 하나를 직접 옮길 때와 달리 C1이 자리를 정하므로 추천과 같은 필수 규칙(주 통로 1.2 m, 좌석 통로 0.9 m, 문 앞, 의자 여유,
직원 출입)을 모두 지킨 안만 씀. 지금 배치·앞서 보여 준 배치와 많이 다른 안을 점수 순서로 고름.

propose(space, cand, seen=[]) → (새 후보, 알림 목록). 지킬 수 있는 다른 안이 없으면 ValueError
"""
import copy

import audit
import equipment as EQ
import layout
import metrics
import modify
import optimize
import partition as PT
import safety
import zones as Z
from spec import STYLE_LAYOUT

SAME_M = 0.4     # 이 거리 안에 같은 종류가 있으면 같은 자리로 봄
MOVED_MIN = 0.5  # 좌석 가구의 절반 이상이 다른 자리여야 "다른 배치"
TRIES = 10


def moved_share(a, b):
    """a 좌석 가구 중 b 에 같은 종류·같은 자리가 없는 비율."""
    fa, fb = ([f for f in c["furniture"] if layout.SEATS.get(f["type"]) or f["type"] == "bar_table"] for c in (a, b))
    if not fa:
        return 1.0
    far = [f for f in fa if not any(g["type"] == f["type"] and abs(g["center"][0] - f["center"][0]) <= SAME_M
                                    and abs(g["center"][1] - f["center"][1]) <= SAME_M for g in fb)]
    return len(far) / len(fa)


def passes(space, cand):
    bad, _ = audit.audit_cand(space, space, cand, 0, True)
    return not any(name in audit.MUST_CHECKS for name, _ in bad) and not safety.Inspector(space, cand).measure(cand)["penalty"] \
        and metrics.staff_access(space, cand) is not False


def propose(space, cand, seen=()):
    style, cid = cand["style"], cand["candidate_id"]
    base = copy.deepcopy(space)
    base["objects"] = [o for o in base["objects"] if o["type"] in layout.FIXED]
    geoms = Z.zone_geoms(base)
    base["zones"] = Z.zones_json(geoms)
    parts, blocked, _ = PT.plan(base)
    equipment, _ = EQ.place(base, {"partitions": parts})
    obstacles = list(blocked) + PT.inner_walls(base) + EQ.bodies(equipment)
    area = (base.get("building") or {}).get("area_registered_m2") or base["room"]["area_m2"]
    target = max(2, round(layout.seat_target(area) * STYLE_LAYOUT[style]["density"]), len(cand["seats"]))
    base["objects"] = copy.deepcopy(space["objects"])  # 현장 가구가 있던 공간이면 새 이름이 겹치지 않고 '치운 물건'으로 남게
    rows = optimize.best(base, geoms, cid, style, [], target, obstacles, parts, area, every=True)
    avoid = [cand, *seen]
    best = None
    for trial, _ in [r for r in rows if min(moved_share(r[0], o) for o in avoid) >= MOVED_MIN][:TRIES]:
        done, _ = layout.finalize_generated(base, trial, target, obstacles, parts)
        if cand.get("mods"):
            _, done, _ = modify.apply(base, done, [{"op": "set_style", "mods": cand["mods"]}])
            if not passes(base, done):
                _, done, _ = modify.apply(base, trial, [{"op": "set_style", "mods": cand["mods"]}], mods_furniture=False)
        if not done["seats"] or min(moved_share(done, o) for o in avoid) < MOVED_MIN or not passes(base, done):
            continue
        if best is None or len(done["seats"]) > len(best["seats"]):
            best = done
        if len(best["seats"]) >= len(cand["seats"]):
            break
    if best is None:
        raise ValueError("통로와 문 앞을 지키면서 지금과 많이 다른 배치를 찾지 못했어요. 지금 배치를 그대로 두었어요.")
    out = {**copy.deepcopy(cand), **copy.deepcopy(best)}
    out.pop("seat_reserve", None)
    notes = ["통로 1.2 m·좌석 사이 0.9 m·문 앞을 지킨 배치예요."]
    old = [f for f in cand["furniture"] if f["type"] not in layout.FIXED and (f.get("color") or f.get("model_source") == "user")]
    if old:  # 종류 전체를 같은 것으로 바꿔 두었으면 새 배치에도 이어 줌
        kept = set()
        for kind in {f["type"] for f in old}:
            same = [f for f in cand["furniture"] if f["type"] == kind]
            looks = {(f["model"], f.get("color"), f.get("model_source")) for f in same}
            if len(looks) == 1:
                kept.add(kind)
                model, color, source = looks.pop()
                for f in out["furniture"]:
                    if f["type"] == kind:
                        f.update(model=model, color=color, **({"model_source": source} if source else {}))
        if {f["type"] for f in old} - kept:
            notes.append("가구 하나씩 바꿔 둔 색·모델은 새 배치에서 기본으로 돌아갔어요.")
    out["metrics"].update(metrics.measure(space, out))
    out.update(candidate_id=cid, style=style, base_version=space["meta"]["version"], revision=cand.get("revision", 1) + 1,
               changed_objects=sorted(
                   f["id"] for f in out["furniture"] if f["type"] not in layout.FIXED))
    return out, notes
