"""범위 밖 말 안내 (12.10 강사 피드백).

A.X 의 ops 형식은 바꾸지 않고, 앱이 실행하기 전에 "지금 가진 에셋으로 보이는 것"만 남김.
되는 것의 목록은 혁준 `members/hyukjun/c1/capabilities_1210.json`.
빠진 것은 "지금은 준비된 것이 아니에요 (가능: …)" 로 알림.
"""

import json
from pathlib import Path
import re
from typing import Any, Callable

import axlink

SPEC = axlink.SPEC
SURFACE_KO = {"floor": "바닥", "wall": "벽", "ceiling": "천장"}
CAN = json.loads((Path(__file__).resolve().parents[2] / "hyukjun" / "c1" / "capabilities_1210.json")
                 .read_text(encoding="utf-8"))
NOT_READY = "지금은 준비된 것이 아니에요."


def with_ro(word: str) -> str:
    """"~(으)로": 받침이 있고 ㄹ 이 아니면 "으로"."""
    final = (ord(word[-1]) - 0xAC00) % 28 if "가" <= word[-1] <= "힣" else 0
    return word + ("로" if final in (0, 8) else "으로")


def type_name(kind: str) -> str:
    return SPEC["furniture_types"][kind]["name"]


def material_names(surface: str) -> list[str]:
    return [item["name"] for item in CAN["materials"][surface]]


def surface_guide(surface: str) -> str:
    colors = "·".join(list(CAN["color_names"].values())[:6])
    return (f"{NOT_READY} (가능: {SURFACE_KO[surface]} 재질 = {'·'.join(material_names(surface))}, "
            f"색 = {colors} 등 {len(CAN['colors'])}가지)")


TABLE_SCALES = "·".join(f"{x:g}" for x in CAN["resize_scales"]["table_scales"])
OTHER_SCALES = "·".join(f"{x:g}" for x in CAN["resize_scales"]["scales"])
SIZE_GUIDE = (f"의자·소파·암체어는 크기를 바꿀 수 없어요. (가능: 2·4인 테이블 {TABLE_SCALES}배, "
              f"바 테이블·화분·선반·칸막이·러그·커튼 {OTHER_SCALES}배)")
ALL_GUIDE = (f"{NOT_READY} (가능: 바닥·벽·천장 재질과 색, 스타일(화이트 미니멀·빈티지·모던)·분위기, "
             "가구 옮기기·치우기·모델과 색, 테이블 크기, 화분·러그·커튼, 좌석 수, 조명, 구역 음악)")
EXAMPLES = {
    "floor": ["바닥을 나무로 바꿔 줘", "바닥을 타일로 바꿔 줘"],
    "wall": ["벽을 벽돌로 해 줘", "벽 색을 세이지 그린으로"],
    "ceiling": ["천장을 목재로 바꿔 줘", "천장 색을 화이트로"],
    "size": ["좌석 두 개 줄여 줘", "좀 더 아늑하게"],
    "all": ["바닥을 나무로 바꿔 줘", "좀 더 아늑하게", "좌석 두 개 줄여 줘"],
}

UNSUPPORTED_WORDS = re.compile(r"창문|창을|샹들리에|조명 ?기구|펜던트|에어컨|티비|TV|텔레비전|액자|그림|벽지|간판|화장실|문을|계단|복층")
FURNITURE_WORDS = re.compile(r"의자|테이블|탁자|소파|암체어|스툴|가구|선반|카운터|벤치")
SIZE_WORDS = re.compile(r"크게|작게|키워|크기|줄여")
SEAT_WORDS = re.compile(r"의자|소파|암체어|스툴")
DECOR_WORDS = re.compile(r"러그|카펫|커튼|화분")
SWAP_WORDS = re.compile(r"다른|교체|바꿔|바꾸")


def is_seat_resize(message: str) -> bool:
    """의자·소파를 크게/작게 (좌석 수·음악 말은 아님)."""
    return bool(SEAT_WORDS.search(message) and SIZE_WORDS.search(message) and not re.search(r"석|자리|개|소리|음악", message))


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
    if is_seat_resize(message):
        return SIZE_GUIDE, "size"
    return None


# 값을 말한 말("대리석으로"). 값 없이 "바닥 바꿔 줘" 면 A.X 의 되묻기를 그대로 둠
VALUE_SAID = re.compile(r"[가-힣]+(?:으)?로(?![가-힣])|통유리")
OBJECT_ID = re.compile(r"[a-z]+(?:_[a-z0-9]+)*_[0-9]+")
VAGUE = "조금 더"  # A.X 안전장치가 알아듣지 못했을 때 쓰는 말
AGAIN = re.compile(r"더|또|다시|한 ?번|계속|마저")


def model_choices(selected: str | None, candidate: dict[str, Any] | None) -> list[str]:
    """고른 가구를 바꿀 수 있는 모델 재질 말. 예: ["가죽", "원목", …] (지금 모델의 재질은 뺌)."""
    item = next((f for f in (candidate or {}).get("furniture", []) if f["id"] == selected), None)
    if item is None or item["type"] not in CAN["replace_types"] or _is_bench(item):
        return []
    prefix = item["type"] + "_"
    now = (item.get("model") or "")[len(prefix):].rsplit("_", 1)[0]
    found = [m[len(prefix):].rsplit("_", 1)[0] for m in CAN["replace_models"] if m.startswith(prefix)]
    return [SPEC["material_ko"][k] for k in dict.fromkeys(found) if k != now]


PRESETS = json.loads((Path(__file__).resolve().parents[2] / "hyukjun" / "assets" / "style_presets.json")
                     .read_text(encoding="utf-8"))["styles"]
CHAIR_TYPES = ("seat_single", "bar_stool", "armchair")
ONE_ONLY = re.compile(r"이 (의자|암체어|스툴)|(하나|한 개|1개)만")
NOUNS = {"seat_single": "의자", "bar_stool": "바 의자", "armchair": "암체어", "sofa": "소파",
         "table_2": "테이블", "table_4": "테이블", "bar_table": "테이블"}


NO_CHAIR = "이 안에는 따로 바꿀 수 있는 의자가 없어요. 테이블에 딸린 의자는 아직 바꿀 수 없어요."


def chair_target(message: str, selected: str | None, candidate: dict[str, Any]) -> tuple[str | None, str | None]:
    """"다른 의자로": 의자를 안 골랐어도 이 안의 의자를 대상으로 (어차피 같은 종류를 모두 바꿈).
    반환: (대상 id, 바꿀 의자가 없을 때 안내)."""
    if (not re.search("의자|암체어|스툴", message) or not re.search("다른|교체|로 ?(바꿔|해)", message)
            or re.search("색|크게|작게|추가|놓|치워", message)):
        return selected, None
    kinds = ("armchair",) if "암체어" in message else ("bar_stool",) if re.search("스툴|바 의자", message) else CHAIR_TYPES
    furniture = candidate["furniture"]
    if any(f["id"] == selected and f["type"] in kinds for f in furniture):
        return selected, None
    for kind in ("seat_single", "armchair", "bar_stool"):
        found = next((f["id"] for f in furniture if f["type"] == kind and kind in kinds), None)
        if found:
            return found, None
    return None, NO_CHAIR


def all_chairs(ops: list[dict[str, Any]], message: str, candidate: dict[str, Any]) -> list[dict[str, Any]]:
    """의자 교체는 같은 종류를 모두 (하나만 바꾸면 3D 에서 알아보기 어려움). "이 의자만" 이면 고른 것만."""
    if ONE_ONLY.search(message):
        return ops
    kinds = {f["id"]: f["type"] for f in candidate["furniture"]}
    targets = {op.get("target") for op in ops if op.get("op") == "replace"}
    out = []
    for op in ops:
        out.append(op)
        kind = kinds.get(op.get("target"))
        if op.get("op") != "replace" or kind not in CHAIR_TYPES or not str(op.get("with")).startswith(kind + "_"):
            continue
        for item in candidate["furniture"]:
            if item["type"] == kind and item["id"] not in targets and item.get("model") != op["with"]:
                targets.add(item["id"])
                out.append({**op, "target": item["id"]})
    return out


def change_texts(applied: list[dict[str, Any]], space: dict[str, Any],
                 candidate: dict[str, Any]) -> tuple[list[str], list[str]]:
    """바꾼 것을 말로 (space·candidate 는 바꾸기 전). 반환: (바꾼 문장, 알림)."""
    texts, notes = [], []
    kinds = {f["id"]: f["type"] for f in candidate["furniture"]}
    swapped: dict[tuple[str, str], int] = {}
    for op in applied:
        if op["op"] == "replace" and op.get("target") in kinds:
            key = (kinds[op["target"]], op["with"])
            swapped[key] = swapped.get(key, 0) + 1
        elif op["op"] == "set_material" and op.get("target") in SURFACE_KO:
            surface, value = op["target"], op["value"]
            name = SPEC["surface_materials"][surface][value]
            texts.append(f"{SURFACE_KO[surface]}을 {with_ro(name)} 바꿨어요.")
            style = PRESETS.get(candidate.get("style"))
            if style and user_finish(space, surface)[0] is None and style["finish"][surface]["material"] == value:
                notes.append(f"{style['name']}은 원래 {name} {SURFACE_KO[surface]}이라 3D 에서는 크게 안 달라 보여요.")
    for (kind, model), count in swapped.items():
        material = SPEC["material_ko"].get(model.removeprefix(kind + "_").rsplit("_", 1)[0], "다른")
        noun = NOUNS.get(kind, type_name(kind))
        texts.append(f"{type_name(kind)} {count}개를 {with_ro(f'{material} {noun}')} 바꿨어요.")
        if kind == "seat_single" and any(f["type"] in ("table_2", "table_4") for f in candidate["furniture"]):
            notes.append("테이블에 딸린 의자는 아직 바꿀 수 없어요.")
    return texts, notes


def chosen_model(message: str, selected: str | None, candidate: dict[str, Any] | None) -> dict[str, Any] | None:
    """앱이 보여 준 선택지("가죽으로 바꿔 줘")를 누른 것 → replace 명령. A.X 가 이 답을 자주 못 알아들음."""
    choices = model_choices(selected, candidate)
    if not choices:
        return None
    kind = next(f for f in candidate["furniture"] if f["id"] == selected)["type"]
    noun = NOUNS.get(kind, type_name(kind))
    names = [c for c in choices if re.fullmatch(  # "가죽으로 바꿔 줘", "가죽 의자로 바꿔 줘", "의자를 가죽으로 해 줘"
        rf"(?:이 )?(?:{noun}[를을만]? )?{c}(?: {noun})?(?:으)?로 ?(?:바꿔|해)(?: ?(?:줘|주세요))?[.!]?", message.strip())]
    if not names:
        return None
    material = next(k for k, v in SPEC["material_ko"].items() if v == names[0])
    models = [m for m in CAN["replace_models"] if m.startswith(f"{kind}_{material}_")]
    letter = next((k for k, v in SPEC["style_letter"].items() if v == candidate.get("style")), "")
    return {"op": "replace", "target": selected, "with": next((m for m in models if m.endswith(f"_{letter}")), models[0])}


def _is_bench(item: dict[str, Any]) -> bool:
    return item["type"] == "sofa" and item["size"][1] <= 0.6 + 1e-6


def swap_op(target: str, kind: str, model: str, candidate: dict[str, Any]) -> dict[str, Any]:
    """"바꾸기": 같은 종류면 모양만(replace), 다른 종류·화분·벽 벤치면 빼고 그 자리에 놓음."""
    item = next((f for f in candidate["furniture"] if f["id"] == target), None)
    if item and item["type"] == kind and model in CAN["replace_models"] and not _is_bench(item):
        return {"op": "replace", "target": target, "with": model}
    return {"op": "add", "type": kind, "count": 1, "model": model, "instead": target}


def check_unclear(intent: dict[str, Any], message: str, selected: str | None, previous: str | None,
                  candidate: dict[str, Any] | None = None) -> tuple[dict[str, Any], bool]:
    """A.X 의 되묻기·거절 → 필요하면 가능한 것 안내로 바꿈. 반환: (intent, 안내로 바꿨는지)."""
    question, options = intent.get("question") or "", intent.get("options") or []
    if UNSUPPORTED_WORDS.search(message):  # 없는 것을 두고 "어디에?" 하고 되묻지 않게
        return guided(*(for_message(message, selected) or (ALL_GUIDE, "all"))), True
    if is_seat_resize(message):
        return guided(SIZE_GUIDE, "size"), True
    decor = DECOR_WORDS.search(message)
    if decor and intent["intent"] == "clarify":  # 어디에 놓을지 말하면 알아들음
        name = "러그" if decor.group() == "카펫" else decor.group()
        return {**intent, "question": f"{name}{'을' if (ord(name[-1]) - 0xAC00) % 28 else '를'} 어디에 놓을까요?",
                "options": [f"{name} 하나 {place}에 놓아 줘" for place in ("안쪽", "입구")]}, False
    swapping = bool(model_choices(selected, candidate)) and SWAP_WORDS.search(message) and not surface_in(message)
    if any(OBJECT_ID.match(o) for o in options) and not swapping:  # 선택지가 물체 ID 면 눌러서 고르게 함
        return {**intent, "question": "도면에서 가구를 눌러 고른 뒤 다시 말씀해 주세요.", "options": []}, False
    asks_value = intent["intent"] == "clarify" and options and not VALUE_SAID.search(message)
    if intent["intent"] == "reject" or (intent["intent"] == "clarify" and not asks_value and
                                        (VAGUE in question or intent.get("field") == "value")):
        hit = for_message(message, selected)
        if hit:
            return guided(*hit), True
    # "다른 의자로": A.X 의 선택지 대신 그 종류에 실제로 있는 모델 재질을 보여 줌
    choices = model_choices(selected, candidate)
    if intent["intent"] == "clarify" and choices and SWAP_WORDS.search(message) and not surface_in(message):
        kind = next(f for f in candidate["furniture"] if f["id"] == selected)["type"]
        noun = NOUNS.get(kind, type_name(kind))
        return {**intent, "question": f"어떤 {with_ro(type_name(kind))} 바꿀까요?",
                "options": [f"{with_ro(f'{c} {noun}')} 바꿔 줘" for c in choices]}, False
    if intent["intent"] == "clarify" and question and question == previous:  # 같은 되묻기를 또 함
        return guided(ALL_GUIDE, "all"), True
    if "유리" in options:
        intent = {**intent, "options": [o for o in options if o != "유리"]}
    return intent, False


def guided(text: str, topic: str) -> dict[str, Any]:
    """안내를 화면이 보여 주는 모양(되묻기 + 눌러 말하는 예시)으로."""
    return {"intent": "clarify", "target": None, "field": "guide", "question": text, "options": EXAMPLES[topic]}


def user_finish(space: dict[str, Any], surface: str) -> tuple[str | None, str | None]:
    """사장님이 이미 바꾼 (재질, 색). C1 이 남긴 `*_source: "user"` 표시를 읽음."""
    surfaces = space.get("surfaces") or {}
    if surface == "wall":
        walls = [w for w in space.get("walls", []) if w.get("material") != "wall_glass"]
        same = {w.get("material") for w in walls if w.get("material_source") == "user"}
        material = same.pop() if len(same) == 1 and all(w.get("material_source") == "user" for w in walls) else None
    else:
        material = surfaces.get(surface) if surfaces.get(f"{surface}_source") == "user" else None
    color = surfaces.get(f"{surface}_color") if surfaces.get(f"{surface}_color_source") == "user" else None
    return material, color


def screen(ops: list[dict[str, Any]], space: dict[str, Any], candidate: dict[str, Any],
           model_exists: Callable[[str], bool]) -> tuple[list[dict[str, Any]], list[str], str]:
    """실행할 ops 만 남김. 반환: (ops, 뺀 이유 문장, 예시 묶음)."""
    keep: list[dict[str, Any]] = []
    notes: list[str] = []
    topic = "all"
    has_window = any(o.get("type") in ("window", "glass_front") for o in space.get("openings", []))
    items = {f["id"]: f for f in candidate.get("furniture", [])}
    for op in ops:
        kind, target, value = op.get("op"), op.get("target"), op.get("value")
        item = items.get(target)
        if kind == "set_material" and value not in [m["id"] for m in CAN["materials"].get(target, [])]:
            topic = target if target in SURFACE_KO else "all"
            head = "벽 전체를 유리로 바꾸는 것은 " if value == "wall_glass" else ""
            notes.append(head + (surface_guide(topic) if target in SURFACE_KO else ALL_GUIDE))
        elif kind == "set_material" and user_finish(space, target)[0] == value:
            notes.append(f"{SURFACE_KO[target]}은 이미 {SPEC['surface_materials'][target][value]} 재질이에요.")
            topic = target
        elif kind == "set_color" and target in SURFACE_KO and user_finish(space, target)[1] == value:
            notes.append(f"{SURFACE_KO[target]}은 이미 {SPEC['colors'].get(value, value)} 색이에요.")
            topic = target
        elif kind == "replace" and item is not None and (
                op.get("with") not in CAN["replace_models"] or not op["with"].startswith(item["type"] + "_") or _is_bench(item)):
            notes.append(f"그 모델로 바꾸는 것은 {NOT_READY} (가능: 같은 종류의 가구 모델. 벽 벤치는 제외)")
        elif kind == "replace" and item is not None and not model_exists(op["with"]):
            notes.append("그 가구 모델 파일이 이 컴퓨터에 아직 없어요.")
        elif kind == "resize" and item is not None and item["type"] not in CAN["resize_types"]:
            notes.append(SIZE_GUIDE)
            topic = "size"
        elif kind == "add" and op.get("type") not in CAN["add_types"]:
            notes.append(f"{type_name(op['type']) if op.get('type') in SPEC['furniture_types'] else '그것'} 놓기는 "
                         f"{NOT_READY} (가능: 의자·테이블·소파·선반·화분·칸막이·러그·커튼)")
        elif kind == "add" and op.get("near") == "window" and not has_window:
            notes.append("이 매장에는 창이 없어서 창가에는 놓을 수 없어요. (가능: 입구·카운터 앞·안쪽)")
        else:
            keep.append(op)
    return keep, list(dict.fromkeys(notes)), topic


def fix_targets(ops: list[dict[str, Any]], candidate: dict[str, Any], selected: str | None) -> list[dict[str, Any]]:
    """A.X 가 물체 ID 대신 모델 이름 등을 target 으로 내면, 고른 가구로 바꿈."""
    ids = {f["id"] for f in candidate.get("furniture", [])}
    return [{**op, "target": selected}
            if selected in ids and op.get("target") not in (None, *ids, *SURFACE_KO) else op for op in ops]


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
