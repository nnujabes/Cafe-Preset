"""실제 모듈 잇기: 미리 복원해 둔 매장 → VL 답 합치기 → C1 배치 → 음향 → 평면 그림 (GPU 없음).

- 매장 데이터는 저장소 밖 (사람 얼굴이 있을 수 있음). 환경변수 `CAFEPRESET_DATA` = 데이터/비전음향 폴더
    <data>/VL2단계_1209/<ID>/            키프레임·점 지도·transforms.json·<ID>_space.json (3D 복원, 미리 계산)
    <data>/평가/매장_1209_VL2/답_*.jsonl  VL 답 (미리 추론)
  두 폴더 이름은 `CAFEPRESET_KEYFRAMES`·`CAFEPRESET_VL_ANSWERS`(파일)로 바꿀 수 있음
- 남의 모듈(C1·음향·VL 합치기)은 import 만 함. 무거운 패키지(shapely 등)는 부를 때 읽음
"""

import copy
import importlib
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
KEYFRAMES_SUB = Path("VL2단계_1209")
ANSWERS_SUB = Path("평가") / "매장_1209_VL2"
ANSWERS_GLOB = "답_*.jsonl"
STORE_RE = re.compile(r"S\d+")
DEMO_RE = re.compile(r"T\d+")  # 혁준 합성 시험 공간 묶음 (실매장 아님)
DEMO_SUB = Path("demo_1211") / "demo_1211"


def _module(sub: str, name: str) -> Any:
    path = str(REPO_ROOT / sub)
    if path not in sys.path:
        sys.path.append(path)
    if sub == "members/hyukjun/c1":
        _point_assets()
    return importlib.import_module(name)


def _point_assets() -> None:
    """C1 이 재질·모델 목록을 만들 때 보는 폴더(D: 고정)를 앱의 3D 자산 폴더로."""
    data = os.environ.get("CAFEPRESET_VIEWER_DATA")
    capabilities = importlib.import_module("capabilities")
    if data and capabilities.DATA != Path(data) / "assets":
        capabilities.DATA = Path(data) / "assets"
        capabilities.catalog.cache_clear()


def keyframes_root() -> Path | None:
    if os.environ.get("CAFEPRESET_KEYFRAMES"):
        return Path(os.environ["CAFEPRESET_KEYFRAMES"])
    data = os.environ.get("CAFEPRESET_DATA")
    return Path(data) / KEYFRAMES_SUB if data else None


def answers_file() -> Path | None:
    if os.environ.get("CAFEPRESET_VL_ANSWERS"):
        path = Path(os.environ["CAFEPRESET_VL_ANSWERS"])
        return path if path.is_file() else None
    data = os.environ.get("CAFEPRESET_DATA")
    if not data:
        return None
    found = sorted((Path(data) / ANSWERS_SUB).glob(ANSWERS_GLOB))
    return found[-1] if found else None


def demo_root() -> Path | None:
    """시험 공간 묶음 폴더: <T2>/space.json, candidate_a·b·c.json. `CAFEPRESET_DEMO` 또는 3D 자산 폴더 안."""
    if os.environ.get("CAFEPRESET_DEMO"):
        return Path(os.environ["CAFEPRESET_DEMO"])
    data = os.environ.get("CAFEPRESET_VIEWER_DATA")
    return Path(data) / DEMO_SUB if data else None


def list_demos() -> list[str]:
    root = demo_root()
    if root is None or not root.is_dir():
        return []
    return sorted(d.name for d in root.iterdir() if DEMO_RE.fullmatch(d.name) and (d / "space.json").is_file())


def demo_candidates(demo_id: str) -> dict[str, dict[str, Any]] | None:
    """시험 공간에 같이 온 검증 3안 (없으면 None → C1 이 새로 만듦)."""
    if demo_id not in list_demos():
        return None
    files = [demo_root() / demo_id / f"candidate_{c}.json" for c in "abc"]
    if not all(f.is_file() for f in files):
        return None
    return {c: json.loads(f.read_text(encoding="utf-8")) for c, f in zip("abc", files)}


def list_stores() -> list[str]:
    """고를 수 있는 매장 ID. 데이터나 VL 답이 없으면 시험 공간만."""
    return _real_stores() + list_demos()


def _real_stores() -> list[str]:
    """고를 수 있는 실제 매장 ID."""
    root = keyframes_root()
    if root is None or not root.is_dir() or answers_file() is None:
        return []
    return sorted(d.name for d in root.iterdir()
                  if STORE_RE.fullmatch(d.name) and (d / "transforms.json").is_file()
                  and (d / f"{d.name}_space.json").is_file())


def build_space(demo_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """VL 답 + 점 지도 → 공간 JSON (해찬 vl_to_space). 반환: (공간 JSON, 합치기 정보)."""
    if demo_id in list_demos():
        space = json.loads((demo_root() / demo_id / "space.json").read_text(encoding="utf-8"))
        return space, {}
    vl_to_space = _module("members/haechan/vl/스크립트", "vl_to_space")
    if demo_id not in list_stores():
        raise ValueError(f"없는 매장이에요: {demo_id}")
    folder = keyframes_root() / demo_id
    own = sorted(folder.glob(ANSWERS_GLOB))  # 올린 영상은 매장 폴더 안에 자기 VL 답이 있음
    _vl, space, info = vl_to_space.run(folder, None, own[-1] if own else answers_file())
    return space, info


def with_building(space: dict[str, Any], building: dict[str, Any] | None) -> dict[str, Any]:
    """건축물대장 값을 공간 JSON 에 넣고 영상 넓이와 비교 (혁준 recon/area_check). 크기는 안 바뀜."""
    return _plain(_module("members/hyukjun/recon", "area_check").apply(space, building))


def infeasible_text(exc: Exception) -> str | None:
    """C1 이 배치를 추천하지 않는 이유 (27㎡ 미만 등). 다른 오류면 None."""
    layout = _module("members/hyukjun/c1", "layout")
    return str(exc) if isinstance(exc, layout.LayoutInfeasible) else None


def make_candidates(space: dict[str, Any], seats: int | None, style: str = "recommend",
                    purpose: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, dict[str, Any]], list[str]]:
    """C1 추천 3안(혁준) + 천장 스피커 자동 배치(음향). 반환: (구역을 채운 공간 JSON, {a,b,c}, C1 메모)."""
    layout = _module("members/hyukjun/c1", "layout")
    acoustics = _module("members/haechan/acoustic", "acoustics")
    zoned, cands, notes = layout.make_candidates(space, {"style": style, "purpose": purpose or {}, "seats": seats})
    tables = acoustics.Tables()
    out = {}
    for cand in cands:
        speakers, _report = acoustics.place_speakers(zoned, cand, tables, most=MAX_SPEAKERS)
        out[cand["candidate_id"]] = _plain({**cand, "speakers": speakers})
    return _plain(zoned), out, [str(n) for n in notes]


def _rotate_furniture(space: dict[str, Any], candidate: dict[str, Any], target: str, angle: int = 90) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """가구(와 같이 움직이는 묶음)를 제자리에서 angle 도 회전. 벽·기둥·다른 가구와 겹치면 거절."""
    c1 = _module("members/hyukjun/c1", "modify")
    new_cand = copy.deepcopy(candidate)
    state = c1.State(copy.deepcopy(space), copy.deepcopy(new_cand))
    item = state.find(target)
    cid = new_cand["candidate_id"]
    rev = int(new_cand.get("revision", 0))
    seats = int((new_cand.get("metrics") or {}).get("seats", 0))
    fail = lambda msg: (
        _plain(space),
        _plain(new_cand),
        {"candidate_id": cid, "revision": rev, "applied": [], "failed": [{"op": "rotate", "target": target, "message": msg}],
         "notices": [], "changed": {"seats": [seats, seats]}},
    )
    if item is None or state.is_fixed(target):
        return fail("이 가구는 돌릴 수 없어요.")
    group = state.group(item)
    bounds = [c1._box(g).bounds for g in group]
    cx = (min(b[0] for b in bounds) + max(b[2] for b in bounds)) / 2
    cy = (min(b[1] for b in bounds) + max(b[3] for b in bounds)) / 2
    rad = math.radians(angle)
    cos_a, sin_a = math.cos(rad), math.sin(rad)
    for g in group:
        dx, dy = g["center"][0] - cx, g["center"][1] - cy
        g["center"] = [round(cx + dx * cos_a - dy * sin_a, 3), round(cy + dx * sin_a + dy * cos_a, 3), *g["center"][2:]]
        g["rot_z"] = round((float(g.get("rot_z") or 0) + angle) % 360, 1)
    ids = {g["id"] for g in group}
    room = state.p.g.room.buffer(1e-6)
    others = [c1._box(o) for o in state.p.items if o["id"] not in ids and o["type"] not in ("rug", "pendant_light")]
    columns = [c1.Z.column_poly(c) for c in space.get("columns", [])]
    for g in group:
        box = c1._box(g)
        if not room.contains(box) or any(box.intersects(o) for o in others + columns):
            return fail("돌릴 공간이 부족해요.")
    by_id = {g["id"]: g for g in group}
    new_cand["furniture"] = [by_id[f["id"]] if f["id"] in by_id else f for f in new_cand.get("furniture", [])]
    new_cand["revision"] = rev + 1
    return (
        _plain(space),
        _plain(new_cand),
        {"candidate_id": cid, "revision": rev + 1, "applied": [{"op": "rotate", "target": target, "angle": angle}],
         "failed": [], "notices": [], "changed": {"seats": [seats, seats]}},
    )


def _has_new_overlap(space: dict[str, Any], before_cand: dict[str, Any], after_cand: dict[str, Any]) -> bool:
    """C1 그리드 오차로 인해 이동 후 가구가 다른 가구·기둥과 새로 겹쳤는지 Shapely 다각형으로 확인."""
    c1 = _module("members/hyukjun/c1", "modify")
    skip = ("rug", "pendant_light", "partition")
    before_items = {f["id"]: f for f in before_cand.get("furniture", []) if f.get("type") not in skip}
    after_items = [f for f in after_cand.get("furniture", []) if f.get("type") not in skip]
    moved = [
        f for f in after_items
        if f["id"] in before_items and (
            abs(f["center"][0] - before_items[f["id"]]["center"][0]) > 1e-4
            or abs(f["center"][1] - before_items[f["id"]]["center"][1]) > 1e-4
        )
    ]
    if not moved:
        return False
    after_boxes = {f["id"]: c1._box(f) for f in after_items}
    before_boxes = {fid: c1._box(f) for fid, f in before_items.items()}
    columns = [c1.Z.column_poly(c) for c in space.get("columns", [])]
    for g in moved:
        gb = after_boxes[g["id"]]
        if any(gb.intersection(col).area > 1e-4 for col in columns):
            return True
        for o in after_items:
            if o["id"] == g["id"]:
                continue
            if gb.intersection(after_boxes[o["id"]]).area > 1e-4:
                was_overlapping = (
                    o["id"] in before_boxes
                    and before_boxes[g["id"]].intersection(before_boxes[o["id"]]).area > 1e-4
                )
                if not was_overlapping:
                    return True
    return False


FREE_STEP = 0.05  # 겹치면 이 간격으로 가까운 빈자리를 찾음
FREE_REACH = 1.0
FREE_TOUCH = 0.03  # 이만큼 겹치는 것은 붙여 놓은 것으로 봄
FREE_NOTES = {  # C1 규칙에는 걸리지만 막지 않고 알려만 주는 것
    "aisle_too_narrow": "지나다닐 길이 좁아졌어요.",
    "entrance_blocked": "문이나 주문하는 자리 앞을 막을 수 있어요.",
    "overlap_object": "의자를 뺄 자리가 좁아요.",
    "overlap_wall": "의자를 뺄 자리가 좁아요.",
    "blocked_by_column": "의자를 뺄 자리가 좁아요.",
}


def _free_move(space: dict[str, Any], candidate: dict[str, Any], op: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """사장님이 손으로 옮길 때: 방 밖이거나 실제로 겹칠 때만 막음. 겹치면 가장 가까운 빈자리에 놓음.

    통로 폭·의자 뺄 자리 같은 C1 추천 규칙은 막지 않고 알림으로만 (12.14 해찬). 점검은 새 통로 폭으로 다시 봄.
    """
    c1 = _module("members/hyukjun/c1", "modify")
    measure = _module("members/hyukjun/c1", "metrics").measure
    from shapely.affinity import translate

    new = copy.deepcopy(candidate)
    state = c1.State(copy.deepcopy(space), new)
    target, want = op["target"], (float(op["dx"]), float(op["dy"]))
    seats, aisle = new["metrics"]["seats"], new["metrics"].get("min_aisle_m")
    result = {"status": "failed", "candidate_id": new["candidate_id"], "applied": [], "failed": [], "notices": [],
              "changed": {"seats": [seats, seats], "min_aisle_m": [aisle, aisle]}}

    def fail(message: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        result["failed"] = [{"op": "move", "target": target, "message": message}]
        return _plain(space), _plain(candidate), _plain(result)

    item = state.find(target)
    if item is None or state.is_fixed(target):
        return fail("이 가구는 옮길 수 없어요.")
    group = state.group(item)
    ids = {g["id"] for g in group}
    boxes = [c1._box(g) for g in group]
    others = [c1._box(o) for o in new["furniture"] if o["id"] not in ids and o["type"] not in c1.LAYER]
    others += [c1.Z.column_poly(c) for c in space.get("columns", [])]
    grid, room = state.p.g, state.p.g.room.buffer(1e-6)

    # 방 밖으로 끌면 벽 앞까지만
    inner = state.p.g.room.bounds
    edge = [pick(b.bounds[k] for b in boxes) for k, pick in enumerate((min, min, max, max))]
    want = tuple(min(max(want[k], inner[k] - edge[k]), inner[k + 2] - edge[k + 2]) for k in (0, 1))

    def fits(dx: float, dy: float) -> bool:
        for box in boxes:
            moved = translate(box, dx, dy)
            core = moved.buffer(-FREE_TOUCH)
            if not room.contains(moved) or any(core.intersects(o) for o in others) or (grid.raster([core]) & state.base[0]).any():
                return False
        return True

    reach = int(round(FREE_REACH / FREE_STEP))
    near = sorted((i * i + j * j, i, j) for i in range(-reach, reach + 1) for j in range(-reach, reach + 1))
    start = math.hypot(*want)
    spot = None
    for square, i, j in near:
        if math.sqrt(square) * FREE_STEP >= start:  # 처음 자리보다 더 먼 곳으로는 보내지 않음
            break
        dx, dy = round(want[0] + i * FREE_STEP, 3), round(want[1] + j * FREE_STEP, 3)
        if fits(dx, dy):
            spot = (dx, dy)
            break
    if spot is None:
        return fail("벽이나 다른 가구에 닿아서 더 옮길 수 없어요.")
    why = state._try([(g, *spot) for g in group])
    if why:
        result["notices"].append(FREE_NOTES.get(why, "추천 기준보다 좁게 놓였어요."))
    for g in group:
        g["center"][0], g["center"][1] = round(g["center"][0] + spot[0], 3), round(g["center"][1] + spot[1], 3)
    state.rebuild()
    by_id = {f["id"]: f for f in new["furniture"]}
    counts: dict[str, int] = {}
    points = {g["id"]: c1.layout.seat_points(g) for g in group}
    for seat in new["seats"]:  # 같이 움직인 가구의 좌석만 새 자리로
        owner = seat.get("furniture")
        if owner in points:
            k = counts.get(owner, 0)
            counts[owner] = k + 1
            x, y = points[owner][k][:2]
            zone = c1.Z.zone_of((x, y), space["zones"])
            seat.update(pos=[x, y], zone=zone, area_type=c1.layout.area_type(by_id[owner], zone))
    new["metrics"] = {"seats": len(new["seats"]), "min_aisle_m": state.p.min_aisle()}
    new["metrics"].update(measure(space, new))
    new["changed_objects"] = sorted({*new.get("changed_objects", []), *ids})
    new["revision"] = new.get("revision", 1) + 1
    result.update(status="ok", new_revision=new["revision"], applied=[{"op": "move", "target": target, "dx": spot[0], "dy": spot[1]}])
    result["changed"] = {"seats": [seats, new["metrics"]["seats"]], "min_aisle_m": [aisle, new["metrics"]["min_aisle_m"]]}
    return _plain(space), _plain(new), _plain(result)


def modify(space: dict[str, Any], candidate: dict[str, Any], ops: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """C1 수정 명령 실행(혁준 ax_bridge → modify). 반환: (공간 JSON, 후보, 실행 결과)."""
    if len(ops) == 1 and ops[0].get("op") == "rotate":
        return _rotate_furniture(space, candidate, ops[0].get("target", ""), int(ops[0].get("angle", 90)))
    if len(ops) == 1 and ops[0].get("free"):
        return _free_move(space, candidate, ops[0])
    c1 = _module("members/hyukjun/c1", "modify")
    bridge = _module("members/hyukjun/c1", "ax_bridge")
    # A.X 가 add 의 count·near 를 빼기도 함 (C1 기본값을 채움)
    ops = [{"count": 1, "near": None, **op} if op.get("op") == "add" else op for op in ops]
    try:
        done = bridge.apply(space, candidate, {"intent": "modify", "ops": ops})
        new_space, new_candidate, result = done["space"], done["candidate"], done["exec_result"]
        result["failed"] = [*result["failed"], *done.get("dropped", [])]  # 시작 전에 거절한 명령의 이유도 보여 줌
    except ValueError:  # 명세 밖 명령은 C1 이 실패 이유를 하나씩 알려 줌
        new_space, new_candidate, result = c1.apply(space, candidate, ops)
    if any(op.get("op") == "move" for op in result.get("applied") or []) and _has_new_overlap(new_space, candidate, new_candidate):
        seats = int((candidate.get("metrics") or {}).get("seats", 0))
        target = next((op.get("target") for op in ops if op.get("target")), "")
        return _plain(space), _plain(candidate), {
            "candidate_id": candidate["candidate_id"],
            "revision": int(candidate.get("revision", 0)),
            "applied": [],
            "failed": [{"op": "move", "target": target, "message": "다른 가구와 겹쳐서 옮길 수 없어요."}],
            "notices": [],
            "changed": {"seats": [seats, seats]},
        }
    return _plain(new_space), _plain(new_candidate), _plain(result)


def ax_objects(space: dict[str, Any], candidate: dict[str, Any]) -> list[tuple[str, str]]:
    """A.X 에 넘기는 물체 목록 (혁준 c1/ax_context.py)."""
    context = _module("members/hyukjun/c1", "ax_context")
    return [(i, d) for i, d in context.objects(space, candidate)]


def move_groups(space: dict[str, Any], candidate: dict[str, Any]) -> dict[str, list[str]]:
    """가구마다 C1 이 같이 움직이는 묶음 (벤치+상판, 암체어+낮은 탁자 …). C1 규칙을 그대로 읽기만 함."""
    c1 = _module("members/hyukjun/c1", "modify")
    state = c1.State(copy.deepcopy(space), copy.deepcopy(candidate))
    return {f["id"]: [g["id"] for g in state.group(f)] for f in state.p.items}


MAX_SPEAKERS = 3  # 추천하는 천장 스피커는 3대까지 (12.14 해찬)
SNAP_GAP = 0.05  # 벽·물체와 남기는 틈
SNAP_STEP = 0.01


def snap_to_wall(space: dict[str, Any], candidate: dict[str, Any], target: str,
                 direction: str | None, units: dict[str, tuple[int, int]]) -> dict[str, Any] | None:
    """target(과 같이 움직이는 묶음)을 direction 의 벽까지 얼마나 옮길 수 있는지. direction 이 없으면 가장 가까운 벽.

    벽·가구·기둥까지 거리를 잰 뒤, C1 의 규칙 검사(통로·입구 앞 …)를 통과하는 가장 먼 거리로 정함.
    반환: {"direction", "dx", "dy", "distance", "stop": wall|column|object|rule|already, "reason"} (가구가 없으면 None)
    """
    from shapely.affinity import translate

    c1 = _module("members/hyukjun/c1", "modify")
    state = c1.State(copy.deepcopy(space), copy.deepcopy(candidate))
    item = state.find(target)
    if item is None or state.is_fixed(target):
        return None
    group = state.group(item)
    ids = {g["id"] for g in group}
    boxes = [c1._box(g) for g in group]
    room = state.p.g.room.buffer(1e-6)
    others = [c1._box(o) for o in state.p.items if o["id"] not in ids and o["type"] not in ("rug", "pendant_light")]
    columns = [c1.Z.column_poly(c) for c in space.get("columns", [])]

    def gap(unit: tuple[int, int]) -> tuple[float, str]:
        """그 방향으로 처음 닿는 것까지 거리와 닿는 것."""
        for i in range(1, 3001):
            moved = [translate(b, unit[0] * i * SNAP_STEP, unit[1] * i * SNAP_STEP) for b in boxes]
            if not all(room.contains(m) for m in moved):
                return (i - 1) * SNAP_STEP, "wall"
            for kind, polys in (("column", columns), ("object", others)):
                if any(m.intersection(o).area > 1e-6 and b.intersection(o).area <= 1e-6
                       for m, b in zip(moved, boxes) for o in polys):
                    return (i - 1) * SNAP_STEP, kind
        return 0.0, "wall"

    if direction is None:  # 벽이 바로 보이는 방향 중 가장 가까운 곳
        found = {key: gap(unit) for key, unit in units.items()}
        walls = [key for key in found if found[key][1] == "wall"] or list(found)
        direction = min(walls, key=lambda key: found[key][0])
    unit = units[direction]
    free, stop = gap(unit)
    out: dict[str, Any] = {"direction": direction, "dx": 0.0, "dy": 0.0, "distance": 0.0, "stop": stop, "reason": None}
    want = round(free - SNAP_GAP, 2)
    if want <= 0.005:
        out["stop"] = "already" if stop == "wall" else stop
        return out
    def blocked(d: float) -> str | None:
        """C1 규칙에 걸리거나, 실제로 옮겼을 때 통로가 좁아져 거절되면 그 이유."""
        reason = state._try([(g, unit[0] * d, unit[1] * d) for g in group])
        if reason:
            return reason
        op = {"op": "move", "target": target, "dx": round(unit[0] * d, 3), "dy": round(unit[1] * d, 3)}
        result = modify(space, candidate, [op])[2]
        return None if result["applied"] else (result["failed"] or [{}])[0].get("reason") or "aisle_too_narrow"

    reason = blocked(want)
    distance = want
    if reason:  # 10cm 씩 당겨 보고, 되는 곳에서 2cm 씩 다시 밀어 봄 (검사가 느려서 두 번에 나눔)
        distance = round(want - 0.1, 2)
        while distance > 0.005 and blocked(distance):
            distance = round(distance - 0.1, 2)
        distance = max(distance, 0.0)
        while distance + 0.02 < want and not blocked(round(distance + 0.02, 2)):
            distance = round(distance + 0.02, 2)
    if want - distance > 0.1:  # 규칙 때문에 벽 앞에서 멈춤
        out["stop"] = "rule"
    if reason and (out["stop"] == "rule" or distance <= 0):
        out["reason"] = c1._msg(reason)
    out.update(distance=distance, dx=round(unit[0] * distance, 3), dy=round(unit[1] * distance, 3))
    return out


def make_acoustic(space: dict[str, Any], candidate: dict[str, Any], occupancy: str) -> dict[str, Any]:
    """음향 요약 + 히트맵 (손님 상태 하나)."""
    acoustics = _module("members/haechan/acoustic", "acoustics")
    summary, heatmap, _room, _speakers = acoustics.analyse(space, candidate, acoustics.Tables(), occupancy=occupancy)
    return {"summary": _plain(summary), "heatmap": _plain(heatmap)}


def make_speaker_options(space: dict[str, Any], candidate: dict[str, Any], occupancy: str) -> list[dict[str, Any]]:
    """스피커를 1·2·3대 놓을 때마다 추천 자리, 자리별 크기, 히트맵(스피커에서 바로 오는 소리). 지금 가구 배치로 매번 새로 계산."""
    acoustics = _module("members/haechan/acoustic", "acoustics")
    tables = acoustics.Tables()
    out = []
    for count in range(1, MAX_SPEAKERS + 1):
        speakers, _report = acoustics.place_speakers(space, candidate, tables, occupancy=occupancy, count=count)
        if len(speakers) < count:  # 방이 좁아 더 놓을 자리가 없음
            break
        summary, heatmap, _room, _speakers = acoustics.analyse(space, {**candidate, "speakers": speakers}, tables,
                                                                  occupancy=occupancy, direct_heatmap=True)
        out.append(_plain({"count": count, "speakers": speakers, "seats": summary.get("seats"), "heatmap": heatmap}))
    return out


def make_absorb_plan(space: dict[str, Any], candidate: dict[str, Any], occupancy: str) -> dict[str, Any] | None:
    """울림이 목표보다 길 때 천장 흡음 타일 안내. 목표 안이면 None."""
    acoustics = _module("members/haechan/acoustic", "acoustics")
    return _plain(acoustics.absorb_plan(space, candidate, acoustics.Tables(), occupancy=occupancy))


def make_empty_acoustic(space: dict[str, Any]) -> dict[str, Any]:
    """빈 공실(가구·손님 없음)의 음향. 스피커는 자동 배치."""
    acoustics = _module("members/haechan/acoustic", "acoustics")
    tables = acoustics.Tables()
    meta = space.get("meta") or {}
    empty: dict[str, Any] = {"candidate_id": "a", "store_id": meta.get("store_id"), "base_version": meta.get("version", 1),
                             "revision": 1, "style": "white_minimal", "furniture": [], "seats": [], "partitions": [],
                             "metrics": {"seats": 0, "min_aisle_m": 0}}
    empty["speakers"], _report = acoustics.place_speakers(space, empty, tables, most=MAX_SPEAKERS)
    return make_acoustic(space, empty, "occ_empty")


def plan_png(space: dict[str, Any], candidate: dict[str, Any]) -> bytes:
    """위에서 본 배치 그림 (혁준 run_c1.draw). 사진은 들어가지 않음."""
    run_c1 = _module("members/hyukjun/c1", "run_c1")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "plan.png"
        run_c1.draw(path, space, candidate)
        return path.read_bytes()


def _plain(value: Any) -> Any:
    """numpy 값이 섞여도 JSON 으로 보낼 수 있게 바꿈."""
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        return value.item()
    return value
