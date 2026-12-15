"""스타일별 C1 상태와 되돌리기·다시 실행 (12.11 혁준 요구).

- 같은 장면(공간 + 후보)이라도 화이트·빈티지·모던 상태를 따로 저장: state/{scene}__{style}.json
  재질·색·조명(공간)과 가구·좌석·배치·분위기(후보)를 모두 그 스타일 파일에만 씀
- 처음 여는 스타일은 원본 상태(state/{scene}.json)에서 만듦: 원본 스타일이면 그대로, 아니면 같이 추천한 3안(_a·_b·_c) 중
  그 스타일 안을 씀 (12.14 혁준: 스타일마다 자리도 다름). 3안이 없는 장면만 set_style(value) 한 번으로 모양을 바꿈
  (스타일만 고르는 것은 다른 스타일 파일을 건드리지 않음)
- 이력: 요청 1번 = 1단계 (주변 가구를 같이 옮겨도 한 단계). 바뀐 것이 없거나 실패한 요청은 이력에 넣지 않음
  되돌린 상태에서 새 요청이 반영되면 다시 실행 목록을 비움. 파일에 저장해 새로고침 뒤에도 유지
- A.X 대화 맥락(ax_history)도 단계마다 같이 저장 → 되돌리면 그 시점의 대화만 넘김
- 보기 장면: c1view/{scene}__{style}.json (3D가 읽음)
"""
import copy
import json
import os

import c1_view

STYLES = ("white_minimal", "vintage_industrial", "modern")
KEEP = 30  # 되돌리기 최대 단계


def _base(scene):
    p = c1_view.STATE / f"{os.path.basename(scene)}.json"
    return json.loads(p.read_text(encoding="utf-8"))


def _recommended(scene, style, base):
    """같이 추천한 3안 중 그 스타일 안. 같은 매장·같은 주방이 아니면 쓰지 않음."""
    name = os.path.basename(scene)
    if name[-2:] not in ("_a", "_b", "_c"):
        return None
    for cid in "abc":
        p = c1_view.STATE / f"{name[:-1]}{cid}.json"
        if not p.exists():
            continue
        other = json.loads(p.read_text(encoding="utf-8"))
        same = all(other["space"].get(k) == base["space"].get(k) for k in ("room", "walls", "openings", "columns", "kitchen"))
        if other["sid"] == base["sid"] and same and other["cand"]["style"] == style:
            return other
    return None


def _path(scene, style):
    if style not in STYLES:
        raise ValueError(f"없는 스타일: {style}")
    return c1_view.STATE / f"{os.path.basename(scene)}__{style}.json"


def view_name(scene, style):
    return f"{os.path.basename(scene)}__{style}"


def _write(scene, style, st):
    p = _path(scene, style)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)
    v, _ = c1_view.view_of(st["spec"], st["sid"], st["space"], st["cand"], st["notes"])
    v["store_id"] = view_name(scene, style)
    v["c1"]["undo"], v["c1"]["redo"] = len(st["undo"]), len(st["redo"])
    vp = c1_view.OUT / f"{v['store_id']}.json"
    tmp = vp.with_suffix(".tmp")
    tmp.write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, vp)
    return v


def get(scene, style):
    """그 스타일 상태. 없으면 원본에서 만듦 (다른 스타일 파일은 그대로)."""
    p = _path(scene, style)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    base = _base(scene)
    if base["cand"]["style"] != style:
        base = _recommended(scene, style, base) or base
    space, cand = copy.deepcopy(base["space"]), copy.deepcopy(base["cand"])
    cand.setdefault("base_version", space["meta"]["version"])
    if cand["style"] != style:
        import modify
        space, cand, res = modify.apply(space, cand, [{"op": "set_style", "value": style}])
        if not res["applied"]:
            raise ValueError(f"{style} 상태를 만들지 못했어요")
    st = {"sid": base["sid"], "spec": base["spec"], "notes": base["notes"], "space": space, "cand": cand,
          "ax_history": [], "undo": [], "redo": []}
    _write(scene, style, st)
    return st


def view(scene, style):
    st = get(scene, style)
    vp = c1_view.OUT / f"{view_name(scene, style)}.json"
    if not vp.exists():
        return _write(scene, style, st)
    return json.loads(vp.read_text(encoding="utf-8"))


def _snap(st, label=""):
    return {"space": st["space"], "cand": st["cand"], "ax_history": st["ax_history"], "label": label}


def commit(scene, style, space, cand, ax_history, label):
    """성공한 요청 하나 = 한 단계. 다시 실행 목록은 비움."""
    st = get(scene, style)
    st["undo"] = (st["undo"] + [_snap(st, label)])[-KEEP:]
    st["redo"] = []
    st["space"], st["cand"], st["ax_history"] = space, cand, ax_history
    return _write(scene, style, st)


def set_history(scene, style, ax_history):
    """배치는 그대로인 턴(되묻기·답변)의 대화 맥락만 저장. 이력 단계는 늘리지 않음."""
    st = get(scene, style)
    st["ax_history"] = ax_history
    p = _path(scene, style)
    p.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")


def undo(scene, style):
    st = get(scene, style)
    if not st["undo"]:
        return None
    prev = st["undo"].pop()
    st["redo"].append(_snap(st, prev["label"]))
    st["space"], st["cand"], st["ax_history"] = prev["space"], prev["cand"], prev["ax_history"]
    _write(scene, style, st)
    return prev["label"]


def redo(scene, style):
    st = get(scene, style)
    if not st["redo"]:
        return None
    nxt = st["redo"].pop()
    st["undo"].append(_snap(st, nxt["label"]))
    st["space"], st["cand"], st["ax_history"] = nxt["space"], nxt["cand"], nxt["ax_history"]
    _write(scene, style, st)
    return nxt["label"]


def counts(scene, style):
    st = get(scene, style)
    return {"undo": len(st["undo"]), "redo": len(st["redo"]),
            "undo_label": st["undo"][-1]["label"] if st["undo"] else None,
            "redo_label": st["redo"][-1]["label"] if st["redo"] else None}
