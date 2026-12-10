"""A.X(M4) 잇기: 병수 연결 모듈(ax_client)에 넘길 입력 만들기와 서버 고르기.

- 환경변수 `CAFEPRESET_AX` = auto(기본: llama-server 가 켜져 있으면 실제, 아니면 가짜) / real / mock
  `CAFEPRESET_AX_URL` (기본 http://127.0.0.1:8080), `CAFEPRESET_AX_SPEC` (기본 docs/id_spec 의 ID 명세 json)
- 병수 모듈은 import 만 함. 입력 줄 모양은 ID 명세 2.1
"""

import importlib
import json
import os
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
CLIENT_DIR = REPO_ROOT / "members" / "yappang" / "ax" / "client"
SPEC_PATH = REPO_ROOT / "docs" / "id_spec" / "cafepreset_id_spec.json"
DEFAULT_URL = "http://127.0.0.1:8080"
HISTORY_MAX = {"requirements": 12, "modify": 6}  # 메시지 수. llama-server -c 2048 안에 들게

SPEC = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
# 위치 이름은 학습 예시(playground presets.json)와 같게. 앞 구역이 우선 (C1 zones 와 같은 순서)
ZONE_KO = {"entrance": "입구", "counter": "카운터 앞", "column_side": "기둥 옆", "window": "창가", "inner": "안쪽"}
# 학습 예시에서 쓴 이름
NAMES = {"counter": "카운터", "showcase": "쇼케이스", "seat_single": "1인 의자", "table_2": "2인 테이블",
         "table_4": "4인 테이블", "sofa": "소파", "armchair": "암체어", "bar_stool": "바 스툴",
         "bar_table": "바 테이블", "plant": "화분", "shelf": "선반", "partition": "가벽", "rug": "러그",
         "curtain": "커튼", "pendant_light": "펜던트 조명", "speaker": "스피커"}


def client(mode: str) -> Any:
    """쓸 수 있는 AXClient, 가짜를 써야 하면 None. real 인데 서버가 꺼져 있으면 오류."""
    if mode == "mock":
        return None
    if str(CLIENT_DIR) not in sys.path:
        sys.path.append(str(CLIENT_DIR))
    url = os.environ.get("CAFEPRESET_AX_URL") or DEFAULT_URL
    ax = importlib.import_module("ax_client").AXClient(url, os.environ.get("CAFEPRESET_AX_SPEC") or str(SPEC_PATH))
    if ax.health():
        return ax
    if mode == "real":
        raise RuntimeError(f"A.X 서버에 연결할 수 없어요 ({url})")
    return None


def space_line(space: dict[str, Any]) -> str:
    """요구사항 입력의 `공간:` 줄. 예: 전용 72㎡(폭 6m×깊이 12m), 천장 3.2m(노출), 전면 유리, 기둥 1개"""
    room = space["room"]
    xs = [p[0] for p in room["polygon"]]
    ys = [p[1] for p in room["polygon"]]
    exposed = "(노출)" if (space.get("surfaces") or {}).get("ceiling") == "ceiling_exposed" else ""
    parts = [f"전용 {room['area_m2']:.0f}㎡(폭 {max(xs) - min(xs):.1f}m×깊이 {max(ys) - min(ys):.1f}m)",
             f"천장 {room['ceiling_h']:.1f}m{exposed}"]
    if any(o.get("type") == "glass_front" for o in space.get("openings", [])):
        parts.append("전면 유리")
    if space.get("columns"):
        parts.append(f"기둥 {len(space['columns'])}개")
    return ", ".join(parts)


def _inside(x: float, y: float, polygon: list[list[float]]) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in zip(polygon, polygon[1:] + polygon[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def _place(pos: list[float], zones: list[dict[str, Any]]) -> str | None:
    for name, ko in ZONE_KO.items():
        if any(z["id"] == name and _inside(pos[0], pos[1], [p[:2] for p in z["polygon"]]) for z in zones):
            return ko
    return None


def _describe(kind: str, model: str | None) -> str:
    """`model` 이 있으면 재질까지 (ID 명세 2.1). 예: 2인 패브릭 소파"""
    name = NAMES.get(kind, kind)
    parts = (model or "").split("_")
    material = SPEC["material_ko"].get(parts[-2]) if len(parts) > 2 else None
    if not material:
        return name
    if kind == "sofa":
        return f"2인 {material} {name}"
    head, _, tail = name.partition(" ")
    return f"{head} {material} {tail}" if head.endswith("인") and tail else f"{material} {name}"


def object_list(candidate: dict[str, Any], zones: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """`물체:` 줄: 후보의 가구(고정 물체 포함) + 스피커. 카운터는 위치 없이."""
    out = []
    items = list(candidate.get("furniture", [])) + [{**s, "type": "speaker"} for s in candidate.get("speakers", [])]
    for item in items:
        text = _describe(item["type"], item.get("model") if item["type"] != "speaker" else None)
        pos = item.get("center") or item.get("pos")
        place = _place(pos, zones) if pos and item["type"] != "counter" else None
        out.append((item["id"], f"{text}, {place}" if place else text))
    return out


FIXED_KINDS = ("counter", "showcase")


def screen_objects(candidate: dict[str, Any], zones: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """화면용 가구 이름. 위치 말은 A.X 에 넘기는 물체 목록과 같음. 2·4인 테이블은 의자까지 한 상자라 "세트"."""
    out, count = [], {}
    for item in candidate.get("furniture", []):
        kind = item["type"]
        name = _describe(kind, item.get("model"))
        if kind in ("table_2", "table_4"):
            name += " 세트"
        fixed = kind in FIXED_KINDS
        if not fixed:
            count[kind] = count.get(kind, 0) + 1
            name = f"{name} {count[kind]}"
        place = _place(item["center"], zones) if item.get("center") and kind != "counter" else None
        out.append({"id": item["id"], "label": f"{name} ({place})" if place else name, "fixed": fixed})
    return out
