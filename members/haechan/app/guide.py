"""범위 밖 말 안내 (12.10 강사 피드백).

A.X 의 ops 형식은 바꾸지 않고, 앱이 실행하기 전에 "지금 가진 에셋으로 보이는 것"만 남김.
빠진 것은 "지금은 준비된 것이 아니에요 (가능: …)" 로 알림.
"""

import re
from typing import Any

import axlink

SPEC = axlink.SPEC
SURFACE_KO = {"floor": "바닥", "wall": "벽", "ceiling": "천장"}
# 질감이 없거나 C1 이 다루지 않는 값: 벽 전체 유리
BLOCKED_MATERIALS = {("wall", "wall_glass")}
# 3D 에 그려지지 않는 종류 (혁준 viewer 에 모델·그리기가 없음)
HIDDEN_TYPES = ("rug", "curtain", "pendant_light", "speaker", "partition")
NOT_READY = "지금은 준비된 것이 아니에요."


def material_names(surface: str) -> list[str]:
    return [name for key, name in SPEC["surface_materials"][surface].items() if (surface, key) not in BLOCKED_MATERIALS]


def surface_guide(surface: str) -> str:
    colors = "·".join(list(SPEC["colors"].values())[:6])
    return (f"{NOT_READY} (가능: {SURFACE_KO[surface]} 재질 = {'·'.join(material_names(surface))}, "
            f"색 = {colors} 등 {len(SPEC['colors'])}가지)")


FURNITURE_GUIDE = f"가구 모델·색 바꾸기는 {NOT_READY} (가능: 가구 옮기기·치우기, 테이블 크기, 화분 놓기, 스타일·분위기 바꾸기)"
ALL_GUIDE = (f"{NOT_READY} (가능: 바닥·벽·천장 재질과 색, 스타일(화이트 미니멀·빈티지·모던)·분위기, "
             "가구 옮기기·치우기, 테이블 크기, 화분, 좌석 수, 조명, 구역 음악)")
EXAMPLES = {
    "floor": ["바닥을 나무로 바꿔 줘", "바닥을 타일로 바꿔 줘"],
    "wall": ["벽을 벽돌로 해 줘", "벽 색을 세이지 그린으로"],
    "ceiling": ["천장을 목재로 바꿔 줘", "천장 색을 화이트로"],
    "furniture": ["좀 더 아늑하게", "빈티지 스타일로 바꿔 줘"],
    "all": ["바닥을 나무로 바꿔 줘", "좀 더 아늑하게", "좌석 두 개 줄여 줘"],
}

UNSUPPORTED_WORDS = re.compile(r"창문|창을|러그|카펫|커튼|샹들리에|조명 ?기구|펜던트|에어컨|티비|TV|텔레비전|액자|그림|벽지|간판|화장실|문을|계단|복층")
FURNITURE_WORDS = re.compile(r"의자|테이블|탁자|소파|암체어|스툴|가구|선반|카운터|벤치")
SWAP_WORDS = re.compile(r"다른|교체|색|가죽|원목|패브릭|대리석|오크|월넛|자작|(?:으)?로 ?바꿔")
PLACE_WORDS = re.compile(r"위치|자리|방향|옆|쪽|크게|작게|스타일|분위기|왼|오른|안쪽|입구")


def surface_in(message: str) -> str | None:
    if re.search(r"바닥|마루", message):
        return "floor"
    if re.search(r"천장|천정", message):
        return "ceiling"
    if re.search(r"벽(?!돌)|벽(?:을|은|에|의)|통유리", message) and not re.search(r"벽(?:에|으로|쪽)? ?(?:붙|밀)", message):
        return "wall"
    return None


def for_message(message: str, selected: str | None) -> tuple[str, str] | None:
    """A.X 가 알아듣지 못했거나 거절한 말 → (안내 문장, 예시 묶음). 안내할 것이 없으면 None."""
    surface = surface_in(message)
    if surface == "wall" and "유리" in message:
        return f"벽 전체를 유리로 바꾸는 것은 {surface_guide('wall')}", "wall"
    if UNSUPPORTED_WORDS.search(message):
        return ALL_GUIDE, "all"
    if surface and not FURNITURE_WORDS.search(message):
        return surface_guide(surface), surface
    if (selected or FURNITURE_WORDS.search(message)) and SWAP_WORDS.search(message) and not PLACE_WORDS.search(message):
        return FURNITURE_GUIDE, "furniture"
    return None


# 값을 말한 말("대리석으로"). 값 없이 "바닥 바꿔 줘" 면 A.X 의 되묻기를 그대로 둠
VALUE_SAID = re.compile(r"[가-힣]+(?:으)?로(?![가-힣])|통유리")
OBJECT_ID = re.compile(r"[a-z]+(?:_[a-z0-9]+)*_[0-9]+")
VAGUE = "조금 더"  # A.X 안전장치가 알아듣지 못했을 때 쓰는 말
AGAIN = re.compile(r"더|또|다시|한 ?번|계속|마저")


def check_unclear(intent: dict[str, Any], message: str, selected: str | None, previous: str | None) -> tuple[dict[str, Any], bool]:
    """A.X 의 되묻기·거절 → 필요하면 가능한 것 안내로 바꿈. 반환: (intent, 안내로 바꿨는지)."""
    question, options = intent.get("question") or "", intent.get("options") or []
    if UNSUPPORTED_WORDS.search(message):  # 없는 것을 두고 "어디에?" 하고 되묻지 않게
        return guided(*(for_message(message, selected) or (ALL_GUIDE, "all"))), True
    if any(OBJECT_ID.match(o) for o in options):  # 선택지가 물체 ID 면 눌러서 고르게 함
        return {**intent, "question": "도면에서 가구를 눌러 고른 뒤 다시 말씀해 주세요.", "options": []}, False
    asks_value = intent["intent"] == "clarify" and options and not VALUE_SAID.search(message)
    if intent["intent"] == "reject" or (intent["intent"] == "clarify" and not asks_value and
                                        (VAGUE in question or intent.get("field") == "value")):
        hit = for_message(message, selected)
        if hit:
            return guided(*hit), True
    if intent["intent"] == "clarify" and question and question == previous:  # 같은 되묻기를 또 함
        return guided(ALL_GUIDE, "all"), True
    if "유리" in options:
        intent = {**intent, "options": [o for o in options if o != "유리"]}
    return intent, False


def guided(text: str, topic: str) -> dict[str, Any]:
    """안내를 화면이 보여 주는 모양(되묻기 + 눌러 말하는 예시)으로."""
    return {"intent": "clarify", "target": None, "field": "guide", "question": text, "options": EXAMPLES[topic]}


def screen(ops: list[dict[str, Any]], space: dict[str, Any], finish: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str], str]:
    """실행할 ops 만 남김. 반환: (ops, 뺀 이유 문장, 예시 묶음)."""
    keep: list[dict[str, Any]] = []
    notes: list[str] = []
    topic = "all"
    has_window = any(o.get("type") in ("window", "glass_front") for o in space.get("openings", []))
    for op in ops:
        kind, target, value = op.get("op"), op.get("target"), op.get("value")
        if kind == "replace" or (kind == "set_color" and target not in SURFACE_KO):
            notes.append(FURNITURE_GUIDE)
            topic = "furniture"
        elif kind == "set_material" and (target, value) in BLOCKED_MATERIALS:
            notes.append(f"벽 전체를 유리로 바꾸는 것은 {surface_guide('wall')}")
            topic = "wall"
        elif kind == "set_material" and finish.get(target, {}).get("material") == value:
            notes.append(f"{SURFACE_KO[target]}은 이미 {SPEC['surface_materials'][target][value]} 재질이에요.")
            topic = target
        elif kind == "set_color" and finish.get(target, {}).get("color") == value:
            notes.append(f"{SURFACE_KO[target]}은 이미 {SPEC['colors'].get(value, value)} 색이에요.")
            topic = target
        elif kind == "add" and op.get("type") in HIDDEN_TYPES:
            name = SPEC["furniture_types"][op["type"]]["name"]
            notes.append(f"{name} 놓기는 {NOT_READY} (가능: 화분, 의자·테이블·소파·선반)")
        elif kind == "add" and op.get("near") == "window" and not has_window:
            notes.append("이 매장에는 창이 없어서 창가에는 놓을 수 없어요. (가능: 입구·카운터 앞·안쪽)")
        else:
            keep.append(op)
    return keep, list(dict.fromkeys(notes)), topic


def friendly(failed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """C1 실패 문장 가운데 뜻이 어긋나는 것을 바꿈."""
    out = []
    for item in failed:
        if item.get("op") == "resize" and item.get("reason") != "not_resizable":
            item = {**item, "message": "벽이나 옆 가구에 걸려서 더 키울 수 없어요. 먼저 옮겨서 자리를 만들어 주세요."}
        elif item.get("op") == "add" and item.get("reason") == "no_space":
            item = {**item, "message": "놓을 빈자리가 없어요. 다른 곳을 말하거나 가구를 하나 치워 주세요."}
        out.append(item)
    return out


def record(finish: dict[str, Any], applied: list[dict[str, Any]]) -> dict[str, Any]:
    """사장님이 말로 바꾼 마감 (3D 에서 스타일 기본값보다 우선)."""
    out = {k: dict(v) for k, v in finish.items()}
    for op in applied:
        target = op.get("target")
        if op["op"] == "set_material":
            out[target] = {"material": op["value"]}  # 재질을 새로 고르면 앞의 색은 지움
        elif op["op"] == "set_color" and target in SURFACE_KO:
            out.setdefault(target, {})["color"] = op["value"]
    return out
