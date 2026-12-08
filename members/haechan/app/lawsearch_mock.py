"""가짜 법령 검색 (모델·조문 파일 없이 화면을 만들려고 씀).

돌려주는 모양은 병수 `members/yappang/lawsearch/` 의 `search()` 와 같게 맞춤 (이슈 #64):
{"found": bool, "best": 가장 높은 유사도(숫자), "results": [{chunk_id, law, where, summary, text}]}
- 결과는 최대 5개, 못 찾으면 found False·results []
- 조문 내용은 시험용 가짜 문장 (실제 조문 아님)
"""

import threading
import time
from typing import Any

MAX_RESULTS = 5

# (찾는 낱말들, 결과) — 법 이름만 실제, 위치·내용은 가짜
_CHUNKS: tuple[tuple[tuple[str, ...], dict[str, str]], ...] = (
    (("주차", "차"), {"chunk_id": "mock-parking-1", "law": "주차장법", "where": "시험용 1조",
                      "summary": "시험용: 부설주차장 설치 기준", "text": "시험용 가짜 조문이에요. 실제 조문은 모델이 연결되면 나와요."}),
    (("주차",), {"chunk_id": "mock-parking-2", "law": "주차장법 시행령", "where": "시험용 2조",
                 "summary": "시험용: 주차 대수 계산", "text": "시험용 가짜 조문이에요."}),
    (("간판", "광고"), {"chunk_id": "mock-sign-1", "law": "옥외광고물법", "where": "시험용 3조",
                        "summary": "시험용: 간판 표시 허가·신고", "text": "시험용 가짜 조문이에요."}),
    (("화장실", "위생", "주방", "영업"), {"chunk_id": "mock-food-1", "law": "식품위생법 시행규칙", "where": "시험용 4조",
                                       "summary": "시험용: 휴게음식점 시설 기준", "text": "시험용 가짜 조문이에요."}),
    (("용도", "근린"), {"chunk_id": "mock-use-1", "law": "건축법 시행령", "where": "시험용 5조",
                        "summary": "시험용: 건축물 용도 분류", "text": "시험용 가짜 조문이에요."}),
    (("경사로", "장애인", "턱", "계단"), {"chunk_id": "mock-access-1", "law": "장애인등편의법 시행령", "where": "시험용 6조",
                                      "summary": "시험용: 출입구 높이 차이 없애기", "text": "시험용 가짜 조문이에요."}),
)

_state = {"ready": False}
_lock = threading.Lock()


def warmup(delay: float = 0.0) -> None:
    """실제는 모델을 올리느라 15~40초. 가짜는 delay 만큼 기다림."""
    if delay > 0:
        time.sleep(delay)
    with _lock:
        _state["ready"] = True


def ready() -> bool:
    with _lock:
        return _state["ready"]


def reset() -> None:
    """시험용: 준비 전 상태로 되돌림."""
    with _lock:
        _state["ready"] = False


def search(query: str) -> dict[str, Any]:
    """질문에 든 낱말로 가짜 조문을 찾음. 질문에 "오류"가 있으면 예외."""
    if "오류" in query:
        raise RuntimeError("검색 오류")
    results = [dict(chunk) for words, chunk in _CHUNKS if any(w in query for w in words)][:MAX_RESULTS]
    return {"found": bool(results), "best": 0.8 if results else 0.3, "results": results}
