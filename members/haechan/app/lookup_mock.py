"""가짜 건축물대장 조회 모듈 (실제 API 호출 없음)."""

import time
from typing import Any


def lookup(address: str, delay: float = 1.5) -> dict[str, Any]:
    """주소에 포함된 키워드에 따라 가짜 건축물대장 조회 결과를 반환한다."""
    if delay > 0:
        time.sleep(delay)

    if "오류" in address:
        raise RuntimeError("조회 오류")

    if "여러호실" in address and not any(
        unit in address for unit in ("101호", "102호", "103호")
    ):
        return {
            "building": None,
            "candidates": {"units": ["101호", "102호", "103호"]},
            "notes": ["호실이 여럿이에요. 하나를 골라 주세요"],
        }

    if "못찾음" in address:
        return {
            "building": None,
            "candidates": None,
            "notes": ["주소를 찾지 못했어요"],
        }

    notes: list[str] = []
    if "일반건축물" in address:
        notes.append("일반건축물은 호별 대장이 없어 층 전체 면적이 나왔어요")

    return {
        "building": {
            "address": address,
            "use": "제2종근린생활시설",
            "floor": 1,
            "area_registered_m2": 42.5,
            "violation": False,
        },
        "candidates": None,
        "notes": notes,
    }
