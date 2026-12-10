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
    return importlib.import_module(name)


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
    _vl, space, info = vl_to_space.run(keyframes_root() / demo_id, None, answers_file())
    return space, info


def make_candidates(space: dict[str, Any], seats: int | None, style: str = "recommend",
                    purpose: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, dict[str, Any]], list[str]]:
    """C1 추천 3안(혁준) + 천장 스피커 자동 배치(음향). 반환: (구역을 채운 공간 JSON, {a,b,c}, C1 메모)."""
    layout = _module("members/hyukjun/c1", "layout")
    acoustics = _module("members/haechan/acoustic", "acoustics")
    zoned, cands, notes = layout.make_candidates(space, {"style": style, "purpose": purpose or {}, "seats": seats})
    tables = acoustics.Tables()
    out = {}
    for cand in cands:
        speakers, _report = acoustics.place_speakers(zoned, cand, tables)
        out[cand["candidate_id"]] = _plain({**cand, "speakers": speakers})
    return _plain(zoned), out, [str(n) for n in notes]


def modify(space: dict[str, Any], candidate: dict[str, Any], ops: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """C1 수정 명령 실행(혁준 ax_bridge → modify). 반환: (공간 JSON, 후보, 실행 결과)."""
    c1 = _module("members/hyukjun/c1", "modify")
    bridge = _module("members/hyukjun/c1", "ax_bridge")
    # A.X 가 add 의 count·near 를 빼기도 함 (C1 기본값을 채움)
    ops = [{"count": 1, "near": None, **op} if op.get("op") == "add" else op for op in ops]
    try:
        done = bridge.apply(space, candidate, {"intent": "modify", "ops": ops})
        new_space, new_candidate, result = done["space"], done["candidate"], done["exec_result"]
    except ValueError:  # 명세 밖 명령은 C1 이 실패 이유를 하나씩 알려 줌
        new_space, new_candidate, result = c1.apply(space, candidate, ops)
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
        return state._try([(g, unit[0] * d, unit[1] * d) for g in group])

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


def make_empty_acoustic(space: dict[str, Any]) -> dict[str, Any]:
    """빈 공실(가구·손님 없음)의 음향. 스피커는 자동 배치."""
    acoustics = _module("members/haechan/acoustic", "acoustics")
    tables = acoustics.Tables()
    meta = space.get("meta") or {}
    empty: dict[str, Any] = {"candidate_id": "a", "store_id": meta.get("store_id"), "base_version": meta.get("version", 1),
                             "revision": 1, "style": "white_minimal", "furniture": [], "seats": [], "partitions": [],
                             "metrics": {"seats": 0, "min_aisle_m": 0}}
    empty["speakers"], _report = acoustics.place_speakers(space, empty, tables)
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
