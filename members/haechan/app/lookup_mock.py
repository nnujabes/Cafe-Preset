"""가짜 건축물대장 조회 (실제 API 호출 없음).

돌려주는 모양은 실제 `members/yappang/bld/building.py` 의 `lookup()` 과 같음:
{"building": {address, use, floor, area_registered_m2, violation}, "notes": [...],
 "candidates": {"addresses": [], "dongs": [], "units": [{dongNm, hoNm, floor}]}, "detail": {...}}
- 못 찾아도 `building` 은 객체이고 안의 값만 null
- `violation` 은 항상 null (건축물대장 API에 항목 없음)
"""

import re
import time
from typing import Any

# building.py 의 VIOLATION_NOTE 와 같은 문장 (화면에서는 숨김)
VIOLATION_NOTE = "위반건축물 여부는 건축물대장 API에서 제공하지 않음 → null"
MOCK_UNITS = ("101", "102", "103")


def lookup(
    address: str,
    dong: str | None = None,
    ho: str | None = None,
    floor: int | None = None,
    pick: int = 0,
    delay: float = 1.5,
) -> dict[str, Any]:
    """주소에 든 글자에 따라 가짜 결과를 돌려줌. 주소에 "오류"가 있으면 예외."""
    if delay > 0:
        time.sleep(delay)
    if "오류" in address:
        raise RuntimeError("조회 오류")

    if not ho:
        m = re.search(r"(\d+)\s*호", address)
        ho = m.group(1) if m else None
    ho = re.sub(r"\s*호$", "", ho) if ho else None

    building: dict[str, Any] = {
        "address": address.strip() or None,
        "use": None,
        "floor": floor,
        "area_registered_m2": None,
        "violation": None,
    }
    notes: list[str] = []
    candidates: dict[str, list] = {"addresses": [], "dongs": [], "units": []}

    def out() -> dict[str, Any]:
        return {
            "building": building,
            "notes": notes + [VIOLATION_NOTE],
            "candidates": candidates,
            "detail": {"mock": True},
        }

    if "못찾음" in address:
        notes.append("주소 검색 결과 없음")
        return out()

    if "여러호실" in address and not ho:
        candidates["units"] = [{"dongNm": None, "hoNm": h, "floor": 1} for h in MOCK_UNITS]
        notes.append(f"집합건축물인데 호수를 몰라 전용면적을 정하지 않음 (호실 {len(MOCK_UNITS)}개)")
        return out()

    if ho and f"{ho}호" not in address:
        building["address"] = f"{address.strip()} {ho}호"
    building["use"] = "제2종근린생활시설"
    building["floor"] = floor if floor is not None else 1
    building["area_registered_m2"] = 42.5
    if "일반건축물" in address:
        notes.append("일반건축물: 호별 대장이 없어 층별개요 면적을 씀 (매장이 그 일부면 실제보다 큼)")
    return out()
