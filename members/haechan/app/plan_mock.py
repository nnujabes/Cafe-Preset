"""가짜 후보·음향·대화 (A.X·C1·C2·C3 없이 화면을 만들려고 씀).

- 후보 a·b·c: 예시 `candidate_S03_a.json` 을 스타일만 바꿔 씀 (b 빈티지 인더스트리얼, c 모던)
- 음향: 예시 `acoustic_summary.example.json`·`heatmap.example.json` 을 후보·손님 상태마다 값만 조금 바꿔 씀
- 대화: API 문서 4.1 intent 모양 (requirements·modify·clarify·answer·reject). 문장은 ID 명세 json 그대로
가짜 규칙 (시험용 낱말):
  후보가 없을 때  "철거"·"허물" → reject, "로스팅" 묻기 → answer, "N석" 없으면 → clarify(seats), 있으면 → requirements
  후보가 있을 때  "철거"·"허물" → reject, "옮" 이 있고 물체를 안 골랐으면 → clarify(target), 그 밖 → modify
  "음향실패" 가 들어가면 수정 뒤 음향을 다시 계산하지 않음 → 음향 stale
"""

import copy
import json
import re
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
SPACE_EXAMPLES = REPO_ROOT / "docs" / "schemas" / "space" / "examples"
ACOUSTIC_DIR = REPO_ROOT / "docs" / "schemas" / "acoustic"
ID_SPEC = json.loads((REPO_ROOT / "docs" / "id_spec" / "cafepreset_id_spec.json").read_text(encoding="utf-8"))

CANDIDATE_IDS = ("a", "b", "c")
CANDIDATE_STYLES = {"a": "white_minimal", "b": "vintage_industrial", "c": "modern"}
OCCUPANCIES = ("occ_empty", "occ_weekday", "occ_peak")
# 후보·손님 상태마다 가짜로 값을 바꾸는 정도 (울림 시간 배수, 히트맵 dB 더함)
RT60_SCALE = {"a": 1.0, "b": 1.25, "c": 0.85}
HEAT_SHIFT = {"a": 0.0, "b": 0.6, "c": -0.4}
OCC_SHIFT = {"occ_empty": 1.0, "occ_weekday": 0.0, "occ_peak": -0.8}
SEAT_DELTA = {"a": 0, "b": 4, "c": -2}

_BASE_CANDIDATE = json.loads((SPACE_EXAMPLES / "candidate_S03_a.json").read_text(encoding="utf-8"))
_BASE_EXEC = json.loads((SPACE_EXAMPLES / "exec_result_S03_a.json").read_text(encoding="utf-8"))
_BASE_SUMMARY = json.loads((ACOUSTIC_DIR / "acoustic_summary.example.json").read_text(encoding="utf-8"))
_BASE_HEATMAP = json.loads((ACOUSTIC_DIR / "heatmap.example.json").read_text(encoding="utf-8"))

SEATS_RE = re.compile(r"(\d+)\s*석")


def make_candidates(store_id: str, base_version: int) -> dict[str, dict[str, Any]]:
    """후보 a·b·c (revision 1)."""
    out = {}
    for cid in CANDIDATE_IDS:
        c = copy.deepcopy(_BASE_CANDIDATE)
        c.update(candidate_id=cid, store_id=store_id, base_version=base_version, style=CANDIDATE_STYLES[cid], revision=1)
        c["metrics"] = dict(c["metrics"], seats=c["metrics"]["seats"] + SEAT_DELTA[cid])
        c["changed_objects"], c["removed_objects"] = [], []
        out[cid] = c
    return out


def make_acoustic(candidate: dict[str, Any], occupancy: str) -> dict[str, Any]:
    """음향 요약 + 히트맵 (손님 상태 하나). 후보 번호 3개는 후보와 같게."""
    cid = candidate["candidate_id"]
    keys = {"candidate_id": cid, "base_version": candidate["base_version"], "candidate_revision": candidate["revision"]}
    summary = copy.deepcopy(_BASE_SUMMARY)
    summary.update(keys, heatmap_occupancy=occupancy)
    scale = RT60_SCALE[cid] * (1 + 0.03 * (candidate["revision"] - 1))
    for occ in summary["rt60"].values():
        occ["bands"] = {b: round(v * scale, 2) for b, v in occ["bands"].items()}
        occ["mid"] = round(occ["mid"] * scale, 2)
    limit = summary["rt60_limit"]
    summary["warnings"] = [
        {"code": "rt60_over", "occupancy": occ, "value": summary["rt60"][occ]["mid"], "limit": limit}
        for occ in OCCUPANCIES if summary["rt60"][occ]["mid"] > limit
    ]
    summary["seat_count"] = candidate["metrics"]["seats"]
    heatmap = copy.deepcopy(_BASE_HEATMAP)
    heatmap.update(keys, occupancy=occupancy)
    shift = HEAT_SHIFT[cid] + OCC_SHIFT[occupancy]
    # 방 밖 칸은 null (음향 스키마) → 그대로 둠
    heatmap["values"] = [[None if v is None else round(v + shift, 1) for v in row] for row in heatmap["values"]]
    flat = [v for row in heatmap["values"] for v in row if v is not None]
    heatmap["min"], heatmap["max"] = min(flat), max(flat)
    return {"summary": summary, "heatmap": heatmap}


def acoustic_warning_texts(summary: dict[str, Any]) -> list[str]:
    """음향 경고 코드 → ID 명세 warnings_acoustic 문장."""
    texts = []
    for w in summary.get("warnings", []):
        spec = ID_SPEC["warnings_acoustic"].get(w["code"])
        if not spec:
            continue
        msg = spec["message"]
        if "occupancy" in w:
            msg = msg.replace("{손님 상태}", ID_SPEC["occupancy_ko"].get(w["occupancy"], w["occupancy"]))
        for k in ("value", "limit"):
            if k in w:
                msg = msg.replace("{" + k + "}", f"{w[k]:g}")
        texts.append(msg)
    return texts


def _clarify(field: str) -> dict[str, Any]:
    spec = ID_SPEC["purpose_clarify"]["fields"][field]
    return {"intent": "clarify", "target": None, "field": field, "question": spec["question"], "options": spec["options"]}


def understand(message: str, has_candidates: bool, selected_object: str | None) -> dict[str, Any]:
    """가짜 A.X: 사장님 말 → intent JSON (ID 명세 2장 모양)."""
    if "철거" in message or "허물" in message:
        return {"intent": "reject", "reason": ID_SPEC["reject_sentences"]["demolish"][0]}
    if not has_candidates:
        if "로스팅" in message and ("뭐" in message or "무슨" in message or "?" in message):
            return {"intent": "answer", "topic": "roasting", "text": ID_SPEC["answer_topics"]["roasting"]}
        m = SEATS_RE.search(message)
        if not m:
            return _clarify("seats")
        return {"intent": "requirements", "purpose": {"seats": int(m.group(1))}, "missing": []}
    if "옮" in message and not selected_object:
        return {"intent": "clarify", "target": None, "field": "target", "question": "어떤 가구를 옮길까요? 화면에서 골라 주세요.", "options": []}
    return {"intent": "modify", "ops": [{"op": "set_seats", "delta": "+"}]}


def modify(candidate: dict[str, Any], message: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """가짜 C1: 후보를 고치고 (새 후보, 실행 결과). 예시 실행 결과 모양 그대로, 번호만 맞춤."""
    new = copy.deepcopy(candidate)
    new["revision"] = candidate["revision"] + 1
    before = candidate["metrics"]["seats"]
    new["metrics"] = dict(new["metrics"], seats=before + 1)
    result = copy.deepcopy(_BASE_EXEC)
    result.update(candidate_id=candidate["candidate_id"], base_version=candidate["base_version"],
                  new_version=candidate["base_version"], new_revision=new["revision"])
    result["changed"] = {"seats": [before, before + 1], "min_aisle_m": [new["metrics"]["min_aisle_m"]] * 2}
    return new, result
