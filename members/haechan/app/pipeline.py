"""실제 모듈 잇기: 미리 복원해 둔 매장 → VL 답 합치기 → C1 배치 → 음향 → 평면 그림 (GPU 없음).

- 매장 데이터는 저장소 밖 (사람 얼굴이 있을 수 있음). 환경변수 `CAFEPRESET_DATA` = 데이터/비전음향 폴더
    <data>/VL2단계_1209/<ID>/            키프레임·점 지도·transforms.json·<ID>_space.json (3D 복원, 미리 계산)
    <data>/평가/매장_1209_VL2/답_*.jsonl  VL 답 (미리 추론)
  두 폴더 이름은 `CAFEPRESET_KEYFRAMES`·`CAFEPRESET_VL_ANSWERS`(파일)로 바꿀 수 있음
- 남의 모듈(C1·음향·VL 합치기)은 import 만 함. 무거운 패키지(shapely 등)는 부를 때 읽음
"""

import copy
import importlib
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


def list_stores() -> list[str]:
    """고를 수 있는 매장 ID. 데이터나 VL 답이 없으면 빈 목록."""
    root = keyframes_root()
    if root is None or not root.is_dir() or answers_file() is None:
        return []
    return sorted(d.name for d in root.iterdir()
                  if STORE_RE.fullmatch(d.name) and (d / "transforms.json").is_file()
                  and (d / f"{d.name}_space.json").is_file())


def build_space(demo_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """VL 답 + 점 지도 → 공간 JSON (해찬 vl_to_space). 반환: (공간 JSON, 합치기 정보)."""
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
    """C1 수정 명령 실행(혁준). 반환: (공간 JSON, 후보, 실행 결과)."""
    c1 = _module("members/hyukjun/c1", "modify")
    new_space, new_candidate, result = c1.apply(space, candidate, ops)
    return _plain(new_space), _plain(new_candidate), _plain(result)


def move_groups(space: dict[str, Any], candidate: dict[str, Any]) -> dict[str, list[str]]:
    """가구마다 C1 이 같이 움직이는 묶음 (벤치+상판, 암체어+낮은 탁자 …). C1 규칙을 그대로 읽기만 함."""
    c1 = _module("members/hyukjun/c1", "modify")
    state = c1.State(copy.deepcopy(space), copy.deepcopy(candidate))
    return {f["id"]: [g["id"] for g in state.group(f)] for f in state.p.items}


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
