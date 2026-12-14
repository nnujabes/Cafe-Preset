"""A.X(M4) 잇기: 병수 연결 모듈(ax_client)에 넘길 입력 만들기와 서버 고르기.

- 환경변수 `CAFEPRESET_AX` = auto(기본: llama-server 가 켜져 있으면 실제, 아니면 가짜) / real / mock
  `CAFEPRESET_AX_URL` (기본 http://127.0.0.1:8080), `CAFEPRESET_AX_SPEC` (기본 docs/id_spec 의 ID 명세 json)
- 병수 모듈은 import 만 함. 입력 줄 모양은 ID 명세 2.1
"""

import functools
import importlib
import json
import os
from pathlib import Path
import sys
from typing import Any

import pipeline

REPO_ROOT = Path(__file__).resolve().parents[3]
CLIENT_DIR = REPO_ROOT / "members" / "yappang" / "ax" / "client"
SPEC_PATH = REPO_ROOT / "docs" / "id_spec" / "cafepreset_id_spec.json"
DEFAULT_URL = "http://127.0.0.1:8080"
HISTORY_MAX = {"requirements": 12, "modify": 6}  # 메시지 수. llama-server -c 2048 안에 들게

SPEC = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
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


FIXED_KINDS = ("counter", "showcase")


def object_list(space: dict[str, Any], candidate: dict[str, Any]) -> list[tuple[str, str]]:
    """`물체:` 줄: 혁준 c1/ax_context.py (이름은 ID 명세, 위치는 공간 구역. 러그·펜던트·스피커는 뺌)."""
    return pipeline.ax_objects(space, candidate)


def screen_objects(space: dict[str, Any], candidate: dict[str, Any]) -> list[dict[str, Any]]:
    """화면용 가구 이름. 이름·위치 말은 A.X 물체 목록과 같고 번호를 붙임. 2·4인 테이블은 의자까지 한 상자라 "세트"."""
    said = dict(object_list(space, candidate))
    out, count = [], {}
    for item in candidate.get("furniture", []):
        if item["id"] not in said:
            continue
        name, _, place = said[item["id"]].partition(", ")
        if item["type"] in ("table_2", "table_4"):
            name += " 세트"
        fixed = item["type"] in FIXED_KINDS
        if not fixed:
            count[name] = count.get(name, 0) + 1
            name = f"{name} {count[name]}"
        out.append({"id": item["id"], "label": f"{name} ({place})" if place else name, "fixed": fixed})
    return out


@functools.lru_cache(maxsize=1)
def _explain_tools() -> tuple[Any, Any] | None:
    """점검 설명 틀(PostCheck.explain_text)을 쓰기 위한 (AXClient 클래스, PostCheck 인스턴스). A.X 서버 없이 동작."""
    if str(CLIENT_DIR) not in sys.path:
        sys.path.append(str(CLIENT_DIR))
    try:
        ax_mod = importlib.import_module("ax_client")
        pc_mod = importlib.import_module("postcheck")
        spec_path = os.environ.get("CAFEPRESET_AX_SPEC") or str(SPEC_PATH)
        return ax_mod.AXClient, pc_mod.PostCheck(spec_path)
    except Exception:  # noqa: BLE001
        return None


def explain_checkup_items(result: dict[str, Any]) -> dict[str, str]:
    """점검 항목별 설명 문장(명세 문장 틀 기반, A.X 호출 없음). playground /api/checkup 과 같은 방식."""
    tools = _explain_tools()
    if tools is None:
        return {}
    ax_cls, pc = tools
    listing = result.get("listing_summary") or ""
    out: dict[str, str] = {}
    for item in result.get("items") or []:
        if item.get("display_only"):
            continue
        sys_txt = ax_cls.sys_explain(item.get("name", ""), item.get("status_ax", ""), item.get("statute", ""), listing)
        text = pc.explain_text(sys_txt, item.get("clause"))
        if text:
            # 명세 문장 틀의 "… 매물 정보를 살펴보니"는 화면에서 어색해 매장 기준으로 바꿈
            out[item["id"]] = text.replace(f"{listing} 매물 정보를 살펴", f"이 매장({listing})을 살펴")
    return out
