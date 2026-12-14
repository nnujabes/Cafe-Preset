"""가구 옮기는 말 다루기: 방향말 맞추기, "벽에 붙여" 알아채기, 옮긴 결과 문장.

방향 기준은 A.X·C1 과 같음: 입구에서 매장 안을 본 방향 (왼쪽 -x, 오른쪽 +x, 안쪽 +y, 입구 쪽 -y).
"""

import re
from typing import Any

UNIT = {"left": (-1, 0), "right": (1, 0), "back": (0, 1), "front": (0, -1)}
NAME = {"left": "왼쪽", "right": "오른쪽", "back": "안쪽", "front": "입구 쪽"}
GUIDE = "왼쪽·오른쪽·앞·안쪽 중 어느 쪽으로 옮길까요? (도면의 화살표 기준)"
GUIDE_OPTIONS = ["왼쪽으로", "오른쪽으로", "앞으로", "안쪽으로"]

# 화면 도면 기준: 위 = 안쪽, 아래 = 입구 쪽. A.X 가 아는 말로 바꿈
REWRITE = (
    (r"(?:북쪽|위쪽|위)(?:으로|로)", "안쪽으로"),
    (r"(?:남쪽|아래쪽|아래|입구 ?쪽)(?:으로|로)", "앞으로"),
    (r"동쪽(?:으로|로)", "오른쪽으로"),
    (r"서쪽(?:으로|로)", "왼쪽으로"),
    (r"(?:북쪽|위쪽|위) ?벽", "안쪽 벽"),
    (r"(?:남쪽|아래쪽|아래|입구 ?쪽) ?벽", "앞 벽"),
    (r"동쪽 ?벽", "오른쪽 벽"),
    (r"서쪽 ?벽", "왼쪽 벽"),
)
WORDS = (
    ("left", r"왼|좌측|서쪽"),
    ("right", r"오른|우측|동쪽"),
    ("back", r"안쪽|뒤|북쪽|위쪽|위로|위 ?벽"),
    ("front", r"앞|입구|남쪽|아래"),
)


def normalize(message: str) -> str:
    for pattern, new in REWRITE:
        message = re.sub(pattern, new, message)
    return message


def direction_of(message: str) -> str | None:
    """말에 방향이 하나만 있으면 그 방향. 없거나 둘 이상이면 None."""
    found = [key for key, pattern in WORDS if re.search(pattern, message)]
    return found[0] if len(found) == 1 else None


SAID = {"왼쪽": "left", "왼편": "left", "오른쪽": "right", "오른편": "right",
        "안쪽": "back", "뒤쪽": "back", "뒤": "back", "앞쪽": "front", "앞": "front"}
# "카운터 앞으로"처럼 다른 물건을 가리키는 말은 방향으로 보지 않음
THING = r"(?:카운터|기둥|문|입구|벽|가구|테이블|소파|의자|암체어|화분|선반|창)\s*(?:의\s*)?$"


def said_direction(message: str) -> str | None:
    """"~쪽으로"처럼 옮길 방향을 분명히 말했으면 그 방향 (normalize 한 말 기준)."""
    found = {SAID[m.group(1)] for m in re.finditer(r"(" + "|".join(SAID) + r")\s*(?:으로|로)", message)
             if not re.search(THING, message[:m.start()])}
    return found.pop() if len(found) == 1 else None


def follow_words(message: str, selected: str | None, intent: dict[str, Any]) -> dict[str, Any]:
    """말한 방향이 분명하면 A.X 방향 대신 그 방향을 씀 (A.X 가 앞뒤를 거꾸로 내는 때가 있음). 거리는 A.X 값."""
    direction = said_direction(normalize(message))
    if direction is None:
        return intent
    ux, uy = UNIT[direction]
    if intent.get("intent") == "clarify" and intent.get("field") == "direction" and selected:
        return {"intent": "modify", "ops": [{"op": "move", "target": selected, "dx": ux * 0.3, "dy": uy * 0.3}]}
    if intent.get("intent") != "modify":
        return intent
    ops = []
    for op in intent.get("ops") or []:
        if op.get("op") == "move":
            size = max(abs(op.get("dx") or 0), abs(op.get("dy") or 0)) or 0.3
            op = {**op, "dx": ux * size, "dy": uy * size}
            if selected:
                op["target"] = selected
        ops.append(op)
    return {**intent, "ops": ops}


def is_wall_snap(message: str) -> bool:
    """"벽에 붙여" 류. "벽에 붙은 의자 빼 줘"처럼 이미 붙은 것을 가리키는 말은 뺌."""
    return "벽" in message and bool(re.search(r"붙(?!은|어 ?있|이지)", message))


def length(meters: float) -> str:
    return f"{round(meters * 100)}cm" if meters < 0.995 else f"{round(meters, 1):g}m"


def moved_text(dx: float, dy: float) -> str:
    parts = []
    if abs(dx) >= 0.005:
        parts.append((NAME["right" if dx > 0 else "left"], length(abs(dx))))
    if abs(dy) >= 0.005:
        parts.append((NAME["back" if dy > 0 else "front"], length(abs(dy))))
    return ", ".join(f"{name}으로 {size}" for name, size in parts) + " 옮겼어요." if parts else ""


def snap_texts(snap: dict[str, Any]) -> list[str]:
    """pipeline.snap_to_wall 결과 → 사장님 문장."""
    name = NAME[snap["direction"]]
    size = length(snap["distance"])
    stop = snap["stop"]
    if stop == "already":
        return [f"이미 {name} 벽에 붙어 있어요."]
    if stop == "wall":
        return [f"{name} 벽에 붙였어요 ({size})."]
    reason = snap.get("reason")
    if snap["distance"] <= 0:
        return [f"{name} 벽 쪽으로는 옮길 수 없어요."] + ([reason] if reason else [])
    if stop in ("column", "object"):
        thing = "기둥" if stop == "column" else "다른 가구"
        return [f"{name}으로 {size} 옮겨 {thing} 앞까지 붙였어요. 벽까지는 {thing}에 막혀요."]
    return [f"{name}으로 {size} 옮겼어요. 벽까지는 붙일 수 없어요."] + ([reason] if reason else [])
