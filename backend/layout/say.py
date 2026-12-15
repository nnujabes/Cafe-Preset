"""가구를 누르고 채팅으로 하는 말 → 수정 명령 (12.14 혁준: 버튼 대신 대화창으로).

가구 옮기기·돌리기·없애기·추가·전체 배치처럼 뜻이 분명한 말은 여기서 바로 처리하고, 나머지(색·재질·조명·분위기·좌석 수·모델)는 A.X.
A.X(run8a) 실제 시험(12.14): 돌리기·벽에 붙이기·고른 가구 옆에 추가·종류 없는 추가·전체 배치는 못 함. 옮기기·없애기도
"20m"를 2 m로 내거나, 고른 의자 대신 앞 대화의 테이블을 없앤 적이 있음.

parse(text, selected, cand, window=None) → None 또는
  {"kind": "ops", "ops": [...], "sure": bool, "left": [못 알아들은 부분]}
  {"kind": "ask", "question": str, "options": [눌러서 보낼 말]}   ← 대화창에 박스로 보여 줌
  {"kind": "relayout"} · {"kind": "undo"}
좌표: 입구에서 본 오른쪽 +x, 안쪽 +y. 돌리는 각도 deg 는 위에서 봐 반시계 + (공간 스키마 rot_z 와 같음)
"""
import re

KO = {"table_2": "2인 테이블", "table_4": "4인 테이블", "seat_single": "의자", "armchair": "암체어", "sofa": "소파",
      "bar_table": "바 테이블", "bar_stool": "바 스툴", "plant": "화분", "shelf": "선반", "partition": "칸막이"}
KINDS = [("table_2", r"(?:2|이|두)\s*인용?\s*(?:테이블|탁자|식탁|석)"), ("table_4", r"(?:4|사|네)\s*인용?\s*(?:테이블|탁자|식탁|석)"),
         ("bar_table", r"바\s*(?:테이블|탁자)"), ("bar_stool", r"(?:바\s*)?(?:스툴|바\s*의자)"), ("armchair", r"암\s*체어|안락\s*의자|1인\s*소파"),
         ("sofa", r"소파|쇼파|벤치"), ("plant", r"화분|식물|나무\s*화분"), ("shelf", r"선반|책장|진열대"),
         ("partition", r"칸막이|파티션|가벽"), ("table", r"테이블|탁자|식탁"), ("seat_single", r"의자|체어"), ("any", r"가구|물건")]
NUM = {"한": 1, "하나": 1, "두": 2, "둘": 2, "세": 3, "셋": 3, "네": 4, "넷": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9, "열": 10}
N = r"(\d+(?:\.\d+)?|" + "|".join(sorted(NUM, key=len, reverse=True)) + r"|반|일|이|삼)"
COUNT = re.compile(r"(\d+|" + "|".join(sorted(NUM, key=len, reverse=True)) + r")\s*(?:개|대|세트|쌍|그루|자리)|(하나|둘|셋|넷)")
DIST = re.compile(N + r"\s*(m\b|미터|메터|cm|센티(?:미터)?|센치|mm)", re.I)
DIRS = [((1, 0), r"오른쪽|우측|오른편"), ((-1, 0), r"왼쪽|좌측|왼편"), ((0, 1), r"안쪽|뒤쪽|뒤로|안으로"),
        ((0, -1), r"입구\s*쪽|앞쪽|앞으로|입구로|문\s*쪽")]
THIS = r"이거|이것|이\s*가구|고른|선택한|얘|이\s*(?:테이블|의자|소파|화분|선반|자리)"
UNDO = re.compile(r"^(?:방금|아까|지금|마지막)?\s*(?:한\s*)?(?:거|것|수정|바꾼\s*거)?\s*(?:을|를)?\s*(?:되돌려|되돌리기|취소|원래대로|원상\s*복구|이전으로)"
                  r"\s*(?:해|돌려|놔|놓아|돌아가)?\s*(?:줘|주세요|줄래|줘요)?[.!?]*$")
RELAY = re.compile(r"(?:전체|전부|모두|통째|싹|완전히|처음부터|다른).{0,8}(?:배치|레이아웃|구조|가구).{0,12}(?:바꿔|바꾸|바꿀|다시|새로|변경|짜|해\s*줘)"
                   r"|(?:배치|레이아웃|가구).{0,6}(?:전체|전부|모두|통째|싹|완전히).{0,8}(?:바꿔|바꾸|다시|새로|변경|짜)"
                   r"|(?:다시|새로|재)\s*배치|배치.{0,4}(?:다시|새로|바꿔|바꾸|변경)|다른\s*배치")
BACK = re.compile(r"원래\s*(?:대로|자리)|제자리")
FIXED = re.compile(r"(?:카운터|쇼케이스|진열장|기둥|냉장고|머신|싱크대?|개수대|제빙기|그라인더|포스기?|조명|펜던트)(?!\s*(?:옆|앞|뒤|근처|쪽|가까이|주변|맞은편))")
ROT = re.compile(r"(?<!되)(?:돌려|돌리|회전|틀어|돌릴)")
REMOVE = re.compile(r"없애|치워|치우|빼\s*(?:줘|주|고|버려)|지워|제거|삭제")
ADD = re.compile(r"추가|더\s*(?:놓|놔|넣)|놓아|놔|넣어|늘려|들여")
MOVE = re.compile(r"옮|이동|밀어|당겨|보내|움직|붙여|붙이|쪽으로|가까이|(?:조금|살짝|약간)")
OTHER = re.compile(r"색|재질|원목|조명|밝|어둡|분위기|스타일|바닥|천장|크게|작게|키워|줄여|좌석|음악|소리|석\b|바꿔|교체")


# "없애지 마", "옮기지 말고", "안 돌려도 돼" (12.14 해찬 #115). 부탁인 "어둡지 않게 해 줘", "옮기면 안 돼?"는 아님
DONT = re.compile(r"(?:없애|빼|치우|지우|옮기|움직이|돌리|추가하|늘리|줄이|넣|놓|바꾸|건드리|만지|붙이|하)지\s*(?:는|도|를|좀)?\s*(?:마|말|않아도|않았으면)"
                  r"|(?:^|\s)안\s*(?:없애|빼|치워|치우|옮|돌|추가|넣|놓|늘|줄여|바꾸|바꿔|건드)\S*(?:도|면\s*좋|았으면|었으면)")


def _ga(word):
    return word + ("이" if (ord(word[-1]) - 0xAC00) % 28 else "가")


def _num(s):
    return {"반": 0.5, "일": 1, "이": 2, "삼": 3}.get(s) or NUM.get(s) or float(s)


def _kind(t):
    return next((k for k, r in KINDS if re.search(r, t)), None)


def _count(t):
    t = re.sub(r"(?:2|4|이|사|두|네)\s*인용?", " ", t)
    m = COUNT.search(t)
    return int(_num(m.group(1) or m.group(2))) if m else None


def _metres(t):
    m = DIST.search(t)
    if m:
        unit = m.group(2).lower()
        return round(_num(m.group(1)) * (1 if unit in ("m", "미터", "메터") else 0.001 if unit == "mm" else 0.01), 3)
    if re.search(r"많이|멀리|훨씬|한참|끝까지", t):
        return 1.0
    return 0.3


def _degrees(t):
    m = re.search(r"(\d+)\s*(?:도|°)", t)
    deg = float(m.group(1)) if m else 180.0 if re.search(r"반대|뒤집|반\s*바퀴|거꾸로", t) else 45.0 if re.search(r"비스듬|대각|사선|조금|살짝", t) else 90.0
    left = re.search(r"반\s*시계|왼쪽", t)
    return deg if left else -deg


def _clauses(text):
    return [c.strip() for c in re.split(r"(?<=[기리우애여이내하])고\s+|,|그리고|그\s*다음에?|한\s*뒤에?|[.!?](?!\d)", text) if c and c.strip()]


def _move(clause, target, window):
    ops = []
    if re.search(r"벽\s*(?:쪽|에|으로|가까이)", clause) and not any(re.search(r, clause) for _, r in DIRS):
        return [{"op": "move", "target": target, "to": "wall"}], True
    found = sorted((m.start(), d) for d, r in DIRS for m in [re.search(r, clause)] if m)
    if not found and re.search(r"창(?:가|문)?\s*(?:쪽|으로|로|에)", clause) and window:
        return [{"op": "move", "target": target, "to": window}], False
    if not found:
        return None, False
    dx = dy = 0.0
    for i, (at, d) in enumerate(found):
        part = clause[at:found[i + 1][0] if i + 1 < len(found) else len(clause)]
        L = _metres(part if DIST.search(part) or len(found) > 1 else clause)
        dx, dy = dx + d[0] * L, dy + d[1] * L
    return [{"op": "move", "target": target, "dx": round(dx, 3), "dy": round(dy, 3)}], False


def _ask(question, options=()):
    return {"kind": "ask", "question": question, "options": list(options)}


def parse(text, selected, cand, window=None):
    t = re.sub(r"\s+", " ", text.strip())
    by = {}
    for f in cand["furniture"]:
        by.setdefault(f["type"], []).append(f["id"])
    sel_kind = next((k for k, v in by.items() if selected in v), None)
    selected = selected if sel_kind else None
    if UNDO.match(t) or (BACK.search(t) and not OTHER.search(t)):
        return {"kind": "undo"}
    if DONT.search(t):
        return _ask("하지 말라는 말씀이 있어서 그대로 뒀어요. 바꿀 것이 있으면 그것만 말씀해 주세요.")
    this = re.search(THIS, t)
    if RELAY.search(t) and not this and not OTHER.search(re.sub(r"바꿔", "", t)) and not REMOVE.search(t) and not ADD.search(t):
        return {"kind": "relayout"}
    ops, sure, left = [], False, []
    for c in _clauses(t):
        kind, n = _kind(c), _count(c)
        if FIXED.search(c) and not kind:  # 카운터·장비는 A.X(병수 안전장치)의 거절 문장으로
            left.append(c)
            continue
        # 말한 종류가 고른 가구와 다르면 고른 가구에 하지 않음. 매장에 하나뿐이면 그 가구
        named = kind if kind in by else "table_2" if kind == "table" and sel_kind == "table_2" else "table_4" if kind == "table" and sel_kind == "table_4" else None
        target = selected
        if kind and kind not in ("any", "table") and kind != sel_kind:
            target = by[kind][0] if len(by.get(kind, [])) == 1 else None
        if ROT.search(c):
            if not target:
                return _ask("어느 가구를 돌릴까요? 3D에서 가구를 누른 뒤 다시 말씀해 주세요.")
            ops.append({"op": "rotate", "target": target, "deg": _degrees(c)})
            sure = True
        elif REMOVE.search(c) and not OTHER.search(c):
            if re.search(r"전부|모두|다\s|모든|싹", c) and kind and kind != "any":
                ids = [i for k in (("table_2", "table_4") if kind == "table" else (kind,)) for i in by.get(k, [])]
                sure = sure or len(ids) > 1  # A.X는 한 개만 골라 낼 때가 있음
            elif n and kind and kind != "any" and not (n == 1 and target):
                ids = by.get(named or kind, [])[-n:]
                sure = True
            else:
                ids = [target] if target else []
            if not ids:
                have = [k for k in KO if by.get(k)]
                if kind and kind not in ("any", "table"):
                    if not by.get(kind):
                        return _ask(f"지금 배치에 {_ga(KO[kind])} 없어요.")
                    return _ask(f"{_ga(KO[kind])} {len(by[kind])}개 있어요. 3D에서 없앨 것을 누르거나 아래에서 골라 주세요.",
                                [f"{KO[kind]} 1개 없애 줘", f"{KO[kind]} 전부 없애 줘"])
                return _ask("무엇을 없앨까요? 3D에서 가구를 누르거나 아래에서 골라 주세요.", [f"{KO[k]} 1개 없애 줘" for k in have][:8])
            ops += [{"op": "remove", "target": i} for i in ids]
        elif ADD.search(c) and not OTHER.search(re.sub(r"늘려", "", c)) and (kind or re.search(r"(?:하나|개)", c)):
            n = n or 1
            by_side = selected and re.search(r"옆|근처|가까이|여기|주변|앞에|뒤에", c) and not re.search(r"카운터|입구|창|벽|기둥|쇼케이스", c)
            # "이거 하나 더"는 고른 것과 같은 종류
            if kind in (None, "any") and this and sel_kind in KO:
                kind = sel_kind
            if kind == "table" and sel_kind in ("table_2", "table_4") and (this or by_side):
                kind = sel_kind
            tail = f"{n}개 추가해 줘"
            head = "이 옆에 " if by_side else ""
            if kind in (None, "any"):
                return _ask(f"어떤 가구를 {n}개 추가할까요?", [f"{head}{KO[k]} {tail}" for k in ("table_2", "table_4", "seat_single", "sofa", "armchair", "plant", "shelf", "partition")])
            if kind == "table":
                return _ask("몇 인용 테이블로 할까요?", [f"{head}{KO[k]} {tail}" for k in ("table_2", "table_4")])
            op = {"op": "add", "type": kind, "count": n}
            if by_side:
                op["near"], sure = selected, True
            else:
                z = next((z for z, r in (("window", r"창가|창문|창\s*쪽"), ("counter", r"카운터"), ("entrance", r"입구"), ("inner", r"안쪽")) if re.search(r, c)), None)
                if z:
                    op["near"] = z
                elif kind == "seat_single" and selected:  # 의자는 고른 가구에 붙임
                    op["near"] = selected
                sure = sure or kind == "seat_single"
            ops.append(op)
        elif MOVE.search(c) and not OTHER.search(c):
            if not target:
                return _ask("어느 가구를 옮길까요? 3D에서 가구를 누른 뒤 다시 말씀해 주세요.")
            got, wall = _move(c, target, window)
            if not got:
                if re.search(r"옮|이동|움직", c) and not re.search(r"옆|앞|뒤|가운데|사이|구석|카운터|창", c):
                    return _ask("어느 쪽으로 옮길까요? 입구에서 본 방향이에요.",
                                [f"이거 {d} {m} 옮겨 줘" for d in ("왼쪽으로", "오른쪽으로", "안쪽으로", "입구 쪽으로") for m in ("0.3m", "1m")])
                left.append(c)
                continue
            ops += got
            sure = sure or wall
        else:
            left.append(c)
    if not ops:
        return None
    return {"kind": "ops", "ops": ops, "sure": sure, "left": left}


def settle(space, cand, ops):
    """"벽 쪽으로"처럼 거리가 정해지지 않은 이동을 dx·dy 로 정함: 그쪽으로 갈 수 있는 만큼."""
    out = []
    for op in ops:
        if op.get("op") != "move" or "to" not in op:
            out.append(op)
            continue
        import modify
        import zones as Z
        st = modify.State(space, cand)
        f = st.find(op["target"])
        if f is None:
            out.append({"op": "move", "target": op["target"], "dx": 0.0, "dy": 0.0})
            continue
        box = modify.unary_union([modify._box(g) for g in st.group(f)])
        way = {"왼쪽": (-1, 0), "오른쪽": (1, 0), "앞": (0, -1), "안쪽": (0, 1)}
        if op["to"] == "wall":
            x0, y0, x1, y1 = Z.room_poly(space).bounds
            a, b, c, d = box.bounds
            dirs = [v for _, v in sorted([(a - x0, (-1, 0)), (x1 - c, (1, 0)), (b - y0, (0, -1)), (y1 - d, (0, 1))])]
        else:
            dirs = [v for k, v in way.items() if k in op["to"]][:1]
        move = (0.0, 0.0)
        for vx, vy in dirs:
            L = 0.0  # 한 걸음씩 가다 부딪히기 바로 전까지
            while L < 20 and not st.touch(st.shifted(f, vx * (L + 0.05), vy * (L + 0.05))):
                L += 0.05
            if L >= 0.05:
                move = (round(vx * L, 3) + 0.0, round(vy * L, 3) + 0.0)
                break
            if op["to"] == "wall":
                break  # 이미 가장 가까운 벽에 붙어 있음
        out.append({"op": "move", "target": op["target"], "dx": move[0], "dy": move[1]})
    return out
