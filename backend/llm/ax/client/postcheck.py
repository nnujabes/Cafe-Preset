#!/usr/bin/env python3
"""A.X 답 뒤처리 (안전장치, 12.03). A.X가 명세에 없는 값을 만들거나 고정 물체를 옮기는 답을 내도 앱에 그대로 넘기지 않음.
사용: from postcheck import PostCheck; pc = PostCheck(spec_json 경로); fixed, notes = pc.fix(system_text, answer_text)
- 수정 단계: 대상이 고정 물체(카운터·쇼케이스·기둥) → 거절(물체별 문장). 물체 목록에 없는 대상·없는 명령·없는 값 → 되묻기
- 장비 거절(12.09, 명세 v2.2 fixed_object.equipment): 수정 단계에서 사장님이 주방·바 장비를 옮기거나 바꾸라고 하면 A.X 답과 상관없이 거절. 장비는 ID가 없어 말에서 이름을 찾음 (user를 넘겨야 동작)
- 요구사항 단계: 없는 값은 버림. customer·stay·price가 없는 값이면 null로 두고 정해진 순서로 되묻기
- 거절 문장: 고정 물체 거절은 명세 문장으로 맞춤, 명세 밖 거절 문장은 대체(요구사항 단계는 직전 요구사항 유지)
- 되묻기(12.04): 명세 밖 항목은 대체, 요구사항 단계 되묻기는 명세 문구·선택지로 맞춤, 목록에 없는 대상은 null
- 명세 v1.9 초안 (12.04, run5): 좌석 되묻기(첫 질문·다시 묻기 문구 둘 다 인정, 요구사항에 좌석이 없으면 좌석 되묻기),
  손님 other, 용어 설명 {"intent":"answer","topic","text"}(요구사항 단계만, text는 명세 고정 문장으로 맞춤, next는 직전 요구사항의 빠진 항목으로 채움)
- 점검 설명(12.04 run5 뒤): 명세 explain_templates가 있으면 explain_text()로 문장을 입력만으로 만듦 (A.X 문장을 쓰지 않음)
- 거리 없는 이동(12.05): 명세 move_default가 있으면, 방향만 말하고 거리를 말하지 않은 이동은 조금(0.3m)으로 맞춤 (user를 넘겨야 동작)
- 색·재질 혼동(12.05 플레이그라운드): set_material인데 값이 색 ID(또는 "면_색 ID", 예 wall_sage_green)면 set_color로 바꿈
- 옛 ID(12.07, 명세 v1.10 legacy_ids): set_material 값이 옛 ID(floor_epoxy)면 새 ID(floor_concrete)로 바꿈. 옛 명세 json에서도 동작
- 옛 스타일·모델 ID(12.07, 명세 v2.0 legacy_ids): 요구사항 style, set_style 값, replace 모델이 옛 ID(nordic, sofa_fabric_v 등)면 새 ID로 바꿈 (run7b처럼 옛 명세로 학습한 모델용)
- 값 되묻기 선택지(12.05): 명세 밖 값으로 되묻기를 낼 때 명령별 명세 선택지를 채움 (색·재질·조명·스타일·분위기·구역·크기)
- 좌석 필드(12.10, #94): set_seats는 delta(정수·"+"·"-")만 남김. value 같은 명세 밖 필드는 버리고, delta가 없거나 틀리면 좌석 되묻기
- 값 되묻기 대상(12.10): target은 물체 목록의 ID만, floor·wall·ceiling은 null
- 목표 좌석 수(12.10, 명세 seats_target): 사장님 말이 목표 수("28석으로", "스물여덟 곳으로", 좌석 되묻기의 답 "20석")이고 모델 답이 set_seats면
  delta = 목표 − 현재로 덮어씀. 현재 = system "현재" 줄 seats + 앞 턴 set_seats 정수 delta (앞 턴에 "+"·"-"가 있으면 계산하지 않음). 늘릴 양("4석 늘려")은 그대로
- 창가 쪽으로(12.11, #97·#101): 앱이 창 줄(window, 예 "창: 오른쪽 벽")을 넘기고 사장님이 "창가 쪽으로·창가로·창 가까이"처럼 창을 목적지로 말하면
  move의 방향을 창 벽 쪽으로 바꿈 (거리는 모델 값, 0이면 move_default). 창 줄은 A.X 입력에 넣지 않음 (run8a·run12a는 이 줄 없이 학습)
notes는 무엇을 고쳤는지 (로그용). 학습 데이터·평가 정답은 바꾸지 않음."""
import json, re, sys
D = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
OBJ = re.compile(r"([a-z0-9_]+?_\d+)\(([^)]*)\)")
class PostCheck:
    def __init__(self, spec_path):
        S = json.load(open(spec_path, encoding="utf-8")); self.S = S
        self.OPS = set(S["ops"]); self.MODELS = set(S["models"]); self.COL = set(S["colors"]); self.NEAR = set(S["near"]); self.FT = set(S["furniture_types"])
        self.SURF = {k: set(v) for k, v in S["surface_materials"].items()}; self.AREA = set(S["area_types"]); self.MODS = set(S["mods"]); self.STY = set(S["styles"])
        self.RV = {k: set(v) for k, v in S["requirement_values"].items()}; self.SCALES = set(S["resize"]["scales"])
        self.MOVE = {0, 0.0} | {v for x in S["move_offsets_m"].values() for v in (x, -x)}
        self.NUM = "move_numeric" in S  # 숫자 거리 허용 (0.1m 단위)
        self.MOVE_DEF = (S.get("move_default") or {}).get("value")  # 12.05: 거리 없는 이동 기본값
        fx = S["reject_sentences"].get("fixed_object")
        if isinstance(fx, dict): self.FXS = fx  # v1.8 초안: 물체별 문장
        else:
            base = S["fixed_sentences"]["고정 물체 거절"].split(" (")[0]  # v1.7: "카운터는 고정 설비라 …" 형식
            self.FXS = {k: base.replace("카운터", n) for k, n in (("counter", "카운터"), ("showcase", "쇼케이스"), ("column", "기둥"))}
        self.LEG = S.get("legacy_ids") or {"floor_epoxy": "floor_concrete"}  # v1.10: 옛 ID → 새 ID
        self.PC = S["purpose_clarify"]
        self.ET = S.get("explain_templates")  # v1.9 초안: 점검 설명 문장 틀
        self.AT = {k: v for k, v in S.get("answer_topics", {}).items() if not k.startswith("_")}; self.MK = S.get("missing_ko", {})  # v1.9 초안
        self.REJ = {x for v in S["reject_sentences"].values() for x in (v.values() if isinstance(v, dict) else v)} | set(self.FXS.values())
    def explain_text(self, system_text, clause=None):
        """점검 설명 문장을 명세 틀로 만듦 (TASK=explain). 틀이 없거나 모르는 항목이면 None
        clause: 점검 결과 items[].clause (v2.1). 없거나 명세에 조문 틀이 없으면 조문 문장을 뺌"""
        if not self.ET or not system_text.startswith("TASK=explain\n"): return None
        f = dict(l.split(": ", 1) for l in system_text.split("\n")[1:] if ": " in l)
        item, st, law, lst = f.get("확인 항목"), f.get("상태"), f.get("근거"), f.get("매물")
        if item == "영업 신고": return self.ET["영업 신고"]
        if None in (item, st, law, lst) or (st == "확인 필요" and item not in self.ET["guide"]) or st not in ("확인됨", "확인 필요"): return None
        pk = self.ET["parking"] if item == "부설주차장" else ""
        cl = self.ET["clause"].format(summary=clause["summary"]) if clause and "clause" in self.ET else ""
        if st == "확인됨": return self.ET["확인됨"].format(statute=law, listing=lst, clause=cl, parking=pk)
        return self.ET["확인 필요"].format(statute=law, listing=lst, clause=cl, guide=self.ET["guide"][item], parking=pk)
    def _clarify(self, target, field, q, options=None):
        return {"intent": "clarify", "target": target, "field": field, "question": q, "options": options or []}
    LIGHT_KO = {"brighter": "더 밝게", "dimmer": "더 어둡게", "warmer": "더 따뜻하게", "cooler": "더 하얗게"}
    SCALE_KO = {0.5: "절반으로", 0.8: "조금 작게", 1.2: "조금 크게", 1.5: "1.5배로"}
    def _value_options(self, op, tg):
        """값 되묻기 선택지 (12.05): 명세 이름 목록. 없으면 빈 목록"""
        S = self.S
        if op == "set_color": return list(S["colors"].values())
        if op == "set_material": return list(S["surface_materials"].get(tg, {}).values())
        if op == "set_light": return list(self.LIGHT_KO.values())
        if op == "set_style": return [v for k, v in S["styles"].items() if k != "recommend"] + list(S["mods"].values())
        if op == "set_zone_target": return list(S["area_types"].values())
        if op == "resize": return [self.SCALE_KO[x] for x in S["resize"]["scales"] if x in self.SCALE_KO]
        return []
    def _mv(self, v):
        return v in self.MOVE or (self.NUM and isinstance(v, (int, float)) and not isinstance(v, bool) and abs(round(v, 1) - v) < 1e-9)
    def _fixed_kind(self, target):
        for k in ("counter", "showcase", "column"):
            if isinstance(target, str) and (target == k or target.startswith(k + "_")): return k
    AMOUNT = re.compile(r"조금|약간|살짝|많이|꽤|크게|훨씬|한참|멀리|\d|cm|센티|미터|반 ?걸음|한 칸|두 칸")
    UNDO = re.compile(r"원래|되돌|돌려|제자리|그 자리|아까 옮긴|방금 옮긴|반대로")  # 되돌리기는 직전 이동의 반대라 거리를 그대로 둠
    # 장비 이름 뒤에 옆·앞·쪽 같은 말이 오면 위치를 가리키는 것이라 거절하지 않음 ("냉장고 옆에 화분 놓아 줘")
    EQUIP = re.compile(r"(?:머신|그라인더|포스(?:기|(?![기터트]))|제빙기|얼음 ?만드는 ?기계|냉장고|냉동고|싱크(?:대|(?!대))|개수대|정수기|온수기|블렌더|믹서기|오븐|(?:식기 ?)?세척기|작업대)"
                       r"(?!(?:이|가)?\s*(?:있는|놓인)?\s*(?:바로\s*|그\s*|양\s*)?(?:옆|앞|뒤|근처|주변|쪽|위(?!치)|아래|밑|맞은편|반대편|건너편|가까이|에서|에 ))"
                       r"(?!(?:이|가|은|는)\s*[^,.?!]{0,12}?있(?:는데|고|어서|으니|잖))")  # 12.09: "바로 옆", "양옆", "싱크가 기둥 옆에 있는데 그 옆"
    CHANGE = re.compile(r"옮|옴겨|이동|바꿔|바꾸|바꿀|교체|치워|치우|치웠|빼|없애|돌려|밀어|당겨|키워|줄여|늘려|크게|작게|추가|놔|놓|넣|들여|해 ?줘|해 ?주|가져|배치|오도록|오게|붙여|붙이|보내|내려|올려")  # 12.09: 가져가·보내·내려·붙여 등 추가
    # 12.11: 창을 목적지로 말함 ("창가 쪽으로", "창가로", "창문 가까이"). "창가 테이블을 안쪽으로"처럼 물체를 꾸미는 말은 아님
    TO_WINDOW = re.compile(r"창(?:가|문)?\s*(?:쪽|방향)?\s*(?:으로|로)(?!\s*(?:있|놓|부터))|창(?:가|문)?\s*(?:쪽\s*)?(?:가까이|붙여|붙이)")
    # 창 줄 → (dx, dy) 방향. 좌표: +x 입구에서 본 오른쪽, +y 안쪽. 정한 형식(#97)과 C1 window_line 형식 둘 다 읽음
    WIN_DIR = (("오른쪽", (1, 0)), ("왼쪽", (-1, 0)), ("앞", (0, -1)), ("입구", (0, -1)), ("뒤", (0, 1)), ("안쪽", (0, 1)))
    @classmethod
    def window_dir(cls, window):
        """창 줄 → (dx, dy) 단위 방향. 창이 여러 벽이면 길이(m)가 가장 긴 벽 (길이가 없으면 처음 벽). 없음·모름이면 None"""
        if not isinstance(window, str): return None
        body = window.split(":", 1)[-1].strip()
        if not body or body.startswith("없음"): return None
        best = None
        for part in body.split(","):
            d = next((v for k, v in cls.WIN_DIR if k in part), None)
            if d is None: continue
            m = re.search(r"(\d+(?:\.\d+)?)\s*m", part); L = float(m.group(1)) if m else 0.0
            if best is None or L > best[0]: best = (L, d)
        return best[1] if best else None
    def fix(self, system_text, answer_text, history=None, user=None, window=None):
        """history: 이전 턴 [{"role","content"}] (있으면 명세 밖 답을 직전 요구사항으로 되돌릴 때 씀, 12.04)
        user: 이번 사장님 말 (있으면 거리 없는 이동 기본값 적용, 12.05)
        window: 창 줄 (예 "창: 오른쪽 벽", 12.11). 있으면 "창가 쪽으로" 이동 방향을 창 벽 쪽으로"""
        self._hist = history or []; self._user = user; self._window = window
        try: return self._fix(system_text, answer_text)
        except Exception as e:  # 형식이 이상한 답에서 멈추지 않음 (12.04, 검토 지적) → 되묻기
            return D(self._clarify(None, "value", "조금 더 자세히 말씀해 주시겠어요?")), [f"형식 오류 {type(e).__name__} → 되묻기"]
    def _prev_req(self):
        for m in reversed(self._hist):
            if m.get("role") == "assistant" and str(m.get("content", "")).startswith('{"intent":"requirements"'): return m["content"]
    def _fallback(self, system_text, why):
        """명세 밖 답의 대체: 요구사항 단계는 직전 요구사항 JSON 유지(없으면 정해진 순서의 첫 되묻기), 수정 단계는 일반 되묻기 (12.04 플레이그라운드에서 발견)"""
        if system_text.startswith("TASK=requirements"):
            prev = self._prev_req()
            if prev: return prev, [why + " → 직전 요구사항 유지"]
            f = self.PC["order"][0]; c = self.PC["fields"][f]
            return D({"intent": "clarify", "target": None, "field": f, "question": c["question"], "options": c["options"]}), [why + f" → {f} 되묻기"]
        return D(self._clarify(None, "value", "조금 더 자세히 말씀해 주시겠어요?")), [why + " → 되묻기"]
    CF = {"customer", "stay", "price", "style", "mods", "target", "direction", "value"}  # 명세 2.2 clarify.field (seats는 v1.9 초안에서 추가)
    def _clar(self, f, retry=False):
        c = self.PC["fields"][f]; q = c.get("question_retry") if retry and c.get("question_retry") else c["question"]
        return {"intent": "clarify", "target": None, "field": f, "question": q, "options": c["options"]}
    # 12.10 목표 좌석 수 (명세 seats_target): 모델이 계산을 틀려도 안전장치가 delta = 목표 − 현재로 맞춤
    KTEN = {"열": 10, "스물": 20, "스무": 20, "서른": 30, "마흔": 40, "쉰": 50, "예순": 60, "일흔": 70, "여든": 80, "아흔": 90}
    KONE = {"하나": 1, "한": 1, "둘": 2, "두": 2, "셋": 3, "세": 3, "넷": 4, "네": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9}
    SEATN = re.compile(r"(?<![가-힣0-9])(\d+|(?:열|스물|스무|서른|마흔|쉰|예순|일흔|여든|아흔)?(?:하나|한|둘|두|셋|세|넷|네|다섯|여섯|일곱|여덟|아홉)?)\s*(석|자리|곳|좌석|개|명)?")
    S_AMOUNT = re.compile(r"\s*(?:분|을|를|만|씩|이|가)?\s*(?:더|늘|줄|빼|추가|비워|비우|덜|많|적|확보|만큼|넣|놓|보태|플러스|확장|없애|없앤)")  # "6석 줄인", "셋 추가" = 늘릴 양
    S_TARGET = re.compile(r"\s*(?:(?:자리|좌석)\s*)?(?:으로|로|이\s*되|가\s*되|되|을\s*목표|를\s*목표|에\s*맞|맞춰|이면|정도로|인\s|(?:이|가|은|는)?\s*(?:남게|남도록|나오|나올|들어가|앉|한꺼번에|동시에)|까지|짜리|규모|만\s*쓰)")
    S_BEFORE = re.compile(r"(?:목표는?|총|최종|전체)\s*$")  # "목표는 33석", "총 21석"
    def _num(self, s):
        if s.isdigit(): return int(s)
        m = re.fullmatch(r"(열|스물|스무|서른|마흔|쉰|예순|일흔|여든|아흔)?(하나|한|둘|두|셋|세|넷|네|다섯|여섯|일곱|여덟|아홉)?", s)
        return (self.KTEN.get(m.group(1), 0) + self.KONE.get(m.group(2), 0)) if m and s else None
    def _seat_target(self, system_text):
        """사장님 말이 목표 좌석 수면 (목표, 현재)를 돌려줌. 현재 = system "현재" 줄 seats + 앞 턴 set_seats 정수 delta.
        늘릴 양("4석 늘려")이거나, 앞 턴에 "+"·"-"가 있어 현재를 모르면 None"""
        u = self._user or ""
        if not re.search(r"좌석|자리|석|앉|수용|곳|정원|인원|명", u): return None
        asked = self._last_asked() == "seats"  # 좌석 되묻기의 답("24석")은 목표 수
        tgt = None
        for m in self.SEATN.finditer(u):
            n = self._num(m.group(1)) if m.group(1) else None
            if not n: continue
            rest = u[m.end():]
            if m.group(2) and self.S_AMOUNT.match(rest): return None
            if not m.group(2):  # 단위 없는 숫자("2인 소파", "마흔으로")는 "으로·로·이 되" 등이 붙을 때만
                if re.match(r"\s*(?:으로|로|이\s*되|가\s*되|이\s*한꺼번에|이\s*동시에)", rest): tgt = n if tgt in (None, n) else -1
                continue
            if self.S_TARGET.match(rest) or self.S_BEFORE.search(u[:m.start()]) or asked:
                if tgt is not None and tgt != n: return None  # 목표 수가 둘 → 모름
                tgt = n
        if tgt is None or tgt < 0: return None
        c = re.search(r"seats=(\d+)", system_text)
        if not c: return None
        cur = int(c.group(1))
        for h in self._hist:
            if h.get("role") != "assistant": continue
            try: j = json.loads(h["content"])
            except Exception: continue
            if not isinstance(j, dict) or j.get("intent") != "modify": continue
            for o in j.get("ops", []):
                if o.get("op") == "set_seats":
                    d = o.get("delta")
                    if not isinstance(d, int) or isinstance(d, bool): return None
                    cur += d
        return tgt, cur
    def _last_asked(self):  # 직전 assistant가 되묻기였으면 그 항목
        for m in reversed(self._hist):
            if m.get("role") == "assistant":
                try: j = json.loads(m["content"])
                except Exception: return None
                return j.get("field") if isinstance(j, dict) and j.get("intent") == "clarify" else None
    def _answer(self, system_text, j):
        """용어 설명 (v1.9 초안). 요구사항 단계만, 명세 주제만, 문장은 명세 고정 문장"""
        if not self.AT or not system_text.startswith("TASK=requirements"): return self._fallback(system_text, "요구사항 단계 밖 용어 설명")
        t = j.get("topic"); notes = []
        if t not in self.AT: return self._fallback(system_text, f"명세 밖 용어 주제 {t}")
        if t in ("next", "next_complete"):
            prev = self._prev_req()
            if prev:
                ms = [self.MK.get(k, k) for k in json.loads(prev).get("missing", [])]
                t2 = "next" if ms else "next_complete"; txt = self.AT["next"].replace("{missing}", "·".join(ms)) if ms else self.AT["next_complete"]
            else: return self._fallback(system_text, "요구사항을 내기 전 진행 안내")  # 학습 데이터에서 next는 요구사항 JSON 뒤에만 나옴
            if t2 != t: notes.append(f"용어 주제 {t} → {t2}")
            t = t2
        else: txt = self.AT[t]
        if j.get("text") != txt: notes.append(f"{t} 설명 문장 → 명세 문장")
        return D({"intent": "answer", "topic": t, "text": txt}), notes
    def _furniture_named(self, answer_text):
        """12.09: 모델 답이 가구 수정이고, 그 가구 이름(화분·선반·소파 등)이 사장님 말에 있으면 장비는 위치를 가리킨 말로 보고 거절하지 않음
        ("오븐 바로 옆에 선반 추가해 줘" → add shelf 그대로)"""
        try: j = json.loads(answer_text)
        except Exception: return False
        ops = j.get("ops") if isinstance(j, dict) and j.get("intent") == "modify" else None
        if not ops: return False
        FT = self.S.get("furniture_types", {})
        for o in ops:
            t = o.get("type") or re.sub(r"_\d+$", "", str(o.get("target") or ""))
            n = FT.get(t, {}).get("name") if isinstance(FT.get(t), dict) else None
            if not n or n.split()[-1] not in self._user: return False
        return True
    def _fix(self, system_text, answer_text):
        notes = []
        eq = self.FXS.get("equipment")  # v2.2: 옛 명세 json에는 없음
        if eq and system_text.startswith("TASK=modify") and self._user and self.EQUIP.search(self._user) and self.CHANGE.search(self._user) and not self._furniture_named(answer_text):
            return D({"intent": "reject", "reason": eq}), ["장비 변경 요청 → 거절"]
        try: j = json.loads(answer_text)
        except Exception: j = None
        if not isinstance(j, dict) or "intent" not in j:
            return D(self._clarify(None, "value", "조금 더 자세히 말씀해 주시겠어요?")), ["JSON 아님 → 되묻기"]
        it = j["intent"]
        if it == "answer": return self._answer(system_text, j)
        if it not in ("requirements", "modify", "clarify", "reject"): return self._fallback(system_text, f"없는 intent {it}")
        if it == "clarify":
            f = j.get("field"); req = system_text.startswith("TASK=requirements")
            cf = self.CF | ({"seats"} if "seats" in self.PC["fields"] else set())
            if f not in cf: return self._fallback(system_text, f"명세 밖 되묻기 항목 {f}")
            if req:
                if f not in self.PC["fields"]: return self._fallback(system_text, f"요구사항 단계에서 {f} 되묻기")
                c = self.PC["fields"][f]; ok_q = {c["question"]} | ({c["question_retry"]} if c.get("question_retry") else set())
                if j.get("question") not in ok_q or j.get("options") != c["options"] or j.get("target") is not None:
                    want = self._clar(f, retry=(f == "seats" and self._last_asked() == "seats"))  # 좌석을 방금 물었는데 또 물으면 다시 묻기 문구
                    j.update(want); notes.append(f"{f} 되묻기 문구·선택지 → 명세 문구")
            else:
                line = [l for l in system_text.split("\n") if l.startswith("물체: ")]
                ids = {oid for oid, _ in OBJ.findall(line[0])} if line else None
                tg = j.get("target")
                if tg is not None and ids is not None and tg not in ids:
                    k = self._fixed_kind(tg)
                    if k: return D({"intent": "reject", "reason": self.FXS[k]}), [f"고정 물체 {tg} 되묻기 → 거절"]
                    j["target"] = None; notes.append(f"목록에 없는 되묻기 대상 {tg} → null")
            return D(j), notes
        if it == "reject":
            r = str(j.get("reason", ""))
            for k, n in (("counter", "카운터"), ("showcase", "쇼케이스"), ("column", "기둥")):
                if r.startswith(n) and ("고정" in r or "옮기지 않" in r or "옮기거나" in r) and r != self.FXS[k]: j["reason"] = self.FXS[k]; notes.append(f"고정 물체 거절 문장 → 명세 문장({k})")
            if j["reason"] not in self.REJ: return self._fallback(system_text, "명세 밖 거절 문장")
            return D(j), notes
        if it == "modify":
            line = [l for l in system_text.split("\n") if l.startswith("물체: ")]
            ids = {oid for oid, _ in OBJ.findall(line[0])} if line else None
            for o in j.get("ops", []):
                op = o.get("op"); tg = o.get("target")
                k = self._fixed_kind(tg)
                if k: return D({"intent": "reject", "reason": self.FXS[k]}), notes + [f"고정 물체 {tg} {op} → 거절"]
                if op == "set_style" and o.get("value") in self.LEG and self.LEG[o["value"]] in self.STY:  # 12.07 v2.0: 옛 스타일 ID
                    notes.append(f"옛 스타일 ID {o['value']} → {self.LEG[o['value']]}"); o["value"] = self.LEG[o["value"]]
                if op == "replace" and o.get("with") in self.LEG and self.LEG[o["with"]] in self.MODELS:  # 12.07 v2.0: 옛 모델 ID
                    notes.append(f"옛 모델 ID {o['with']} → {self.LEG[o['with']]}"); o["with"] = self.LEG[o["with"]]
                if op == "set_material" and o.get("value") in self.LEG and self.LEG[o["value"]] in self.SURF.get(tg, ()):  # 12.07: 옛 ID (에폭시 → 콘크리트)
                    notes.append(f"옛 재질 ID {o['value']} → {self.LEG[o['value']]}"); o["value"] = self.LEG[o["value"]]
                if op == "set_material" and tg in self.SURF and o.get("value") not in self.SURF[tg] and isinstance(o.get("value"), str):  # 12.05: 색을 재질로 낸 답
                    c = o["value"][len(tg) + 1:] if o["value"].startswith(tg + "_") else o["value"]
                    if c in self.COL: o.clear(); o.update({"op": "set_color", "target": tg, "value": c}); op = "set_color"; notes.append(f"재질 명령의 색 값 → set_color {tg} {c}")
                if op not in self.OPS: return D(self._clarify(None, "value", "어떻게 바꿀지 조금 더 자세히 말씀해 주시겠어요?")), notes + [f"없는 명령 {op} → 되묻기"]
                if op == "set_seats":  # 12.10 (#94): 필드는 delta만 (정수 또는 "+"·"-"). value 같은 명세 밖 필드는 C1에 넘기지 않음
                    st = self._seat_target(system_text)  # 12.10: 목표 좌석 수는 안전장치가 계산 (모델 계산을 믿지 않음)
                    if st and st[0] != st[1] and (o.get("delta") != st[0] - st[1] or len(o) != 2):
                        notes.append(f"목표 좌석 {st[0]}석, 현재 {st[1]}석 → delta {st[0] - st[1]} (모델 {o})"); o.clear(); o.update({"op": "set_seats", "delta": st[0] - st[1]})
                    d = o.get("delta")
                    if not (d in ("+", "-") or (isinstance(d, int) and not isinstance(d, bool))):
                        ask = self._clar("seats") if "seats" in self.PC["fields"] else self._clarify(None, "value", "어떤 걸로 할지 조금 더 알려 주시겠어요?")
                        return D(ask), notes + [f"명세 밖 값 {o} → 좌석 되묻기"]
                    extra = [x for x in o if x not in ("op", "delta")]
                    for x in extra: del o[x]
                    if extra: notes.append(f"set_seats 명세 밖 필드 버림 {extra}")
                if tg is not None and op in ("move", "remove", "resize", "replace") and ids is not None and tg not in ids:
                    return D(self._clarify(None, "target", "어떤 걸 말씀하시는 건가요?")), notes + [f"목록에 없는 대상 {tg} → 되묻기"]
                bad = ((op == "replace" and o.get("with") not in self.MODELS) or (op == "set_color" and o.get("value") not in self.COL)
                       or (op == "set_material" and o.get("value") not in self.SURF.get(tg, ())) or (op == "resize" and o.get("scale") not in self.SCALES)
                       or (op == "move" and not (self._mv(o.get("dx")) and self._mv(o.get("dy"))))
                       or (op == "add" and (o.get("type") not in self.FT or o.get("near") not in self.NEAR))
                       or (op == "set_zone_target" and (o.get("zone") not in self.AREA or o.get("level") not in ("quieter", "louder")))
                       or (op == "set_light" and o.get("level") not in ("brighter", "dimmer", "warmer", "cooler"))
                       or (op == "set_style" and ((o.get("value") is not None and o["value"] not in self.STY - {"recommend"}) or any(x not in self.MODS for x in o.get("mods", [])))))
                # 12.10: 되묻기 target은 물체 목록의 ID만. floor·wall·ceiling처럼 목록에 없으면 null
                if bad: return D(self._clarify(tg if op in ("replace", "set_color", "resize", "move") and (ids is None or tg in ids) else None, "value","어떤 걸로 할지 조금 더 알려 주시겠어요?", self._value_options(op, tg))), notes + [f"명세 밖 값 {o} → 되묻기"]
            if self.MOVE_DEF and self._user is not None:  # 12.05: 거리를 말하지 않은 이동 → 조금(0.3)
                said = self._user
                if OBJ.fullmatch(said.strip()) or said.strip() in (ids or set()):  # 대상 되묻기 선택지로 답함 → 그 앞 사장님 말까지 봄
                    prev = [m.get("content", "") for m in self._hist if m.get("role") == "user"]
                    if prev and prev[-1] == self._user: prev = prev[:-1]  # 평가 CLI는 history에 이번 말이 들어 있음
                    said = prev[-1] if prev else ""
                said = OBJ.sub(" ", said)  # 물체 ID의 숫자(armchair_0)를 거리로 읽지 않게
                if not self.AMOUNT.search(said) and not self.UNDO.search(said):
                    for o in j.get("ops", []):
                        if o.get("op") == "move":
                            for ax in ("dx", "dy"):
                                v = o.get(ax)
                                if isinstance(v, (int, float)) and not isinstance(v, bool) and v and abs(v) != self.MOVE_DEF:
                                    o[ax] = self.MOVE_DEF if v > 0 else -self.MOVE_DEF; notes.append(f"거리 말 없는 이동 {ax} {v} → {o[ax]}")
            wd = self.window_dir(self._window)
            if wd and self._user and self.TO_WINDOW.search(OBJ.sub(" ", self._user)):  # 12.11: 창가 쪽으로 → 창 벽 방향
                for o in j.get("ops", []):
                    if o.get("op") != "move": continue
                    vs = [abs(o[a]) for a in ("dx", "dy") if isinstance(o.get(a), (int, float)) and not isinstance(o.get(a), bool)]
                    mag = max(vs, default=0) or self.MOVE_DEF or 0.3
                    new = {"dx": wd[0] * mag, "dy": wd[1] * mag}
                    new = {a: (0 if v == 0 else v) for a, v in new.items()}  # -0.0 → 0
                    if (o.get("dx"), o.get("dy")) != (new["dx"], new["dy"]):
                        notes.append(f"창가 쪽 이동 ({self._window}) dx {o.get('dx')}·dy {o.get('dy')} → {new['dx']}·{new['dy']}"); o.update(new)
            return D(j), notes
        if it == "requirements":
            p = j.get("purpose")
            if not isinstance(p, dict): raise ValueError("purpose 없음")
            for k in ("menu", "peak", "extras"):
                if not isinstance(p.get(k), list): p[k] = []; notes.append(f"{k} 배열 아님 → []")
                v = [x for x in p.get(k, []) if isinstance(x, str) and x in self.RV["purpose." + k]]
                if v != p.get(k, []): notes.append(f"{k} 명세 밖 값 버림 {set(p.get(k, [])) - set(v)}"); p[k] = list(dict.fromkeys(v))
            for key, allowed in (("area_types", self.AREA), ("mods", self.MODS)):
                if not isinstance(j.get(key), list): j[key] = []
                v = [x for x in j.get(key, []) if isinstance(x, str) and x in allowed]
                if v != j.get(key, []): notes.append(f"{key} 명세 밖 값 버림"); j[key] = v
            if j.get("style") in self.LEG and self.LEG[j["style"]] in self.STY: notes.append(f"옛 스타일 ID {j['style']} → {self.LEG[j['style']]}"); j["style"] = self.LEG[j["style"]]  # 12.07 v2.0
            if j.get("style") not in self.STY: notes.append(f"style {j.get('style')} → recommend"); j["style"] = "recommend"
            if j.get("music_importance") is not None and j["music_importance"] not in self.RV["music_importance"]: j["music_importance"] = None; notes.append("music_importance 버림")
            bad = [f for f in ("customer", "stay", "price") if p.get(f) is not None and (not isinstance(p[f], str) or p[f] not in self.RV["purpose." + f])]
            if bad:
                for f in bad: p[f] = None
                notes.append(f"명세 밖 값 {bad} → null")
            if "missing" in j:  # 빠진 항목 다시 계산
                core = ["customer", "stay", "menu", "peak", "price", "seats"]
                j["missing"] = [k for k in core if (j.get("seats") if k == "seats" else p.get(k)) in (None, [])]
            if bad:
                f = [x for x in self.PC["order"] if x in bad][0]
                return D(self._clar(f)), notes + [f"{f} 되묻기"]
            if "seats" in self.PC["fields"]:  # v1.9 초안: 좌석은 사장님 답을 꼭 받음
                sv = j.get("seats")
                if not (isinstance(sv, int) and not isinstance(sv, bool) and 1 <= sv <= 300):
                    return D(self._clar("seats", retry=self._last_asked() == "seats")), notes + [f"좌석 {sv} → 좌석 되묻기"]
            return D(j), notes
        return D(j), notes
if __name__ == "__main__":  # 평가 예측 파일에 뒤처리를 적용: python postcheck.py spec.json eval.jsonl pred.jsonl out.jsonl
    pc = PostCheck(sys.argv[1]); G = {r["id"]: r for r in map(json.loads, open(sys.argv[2], encoding="utf-8"))}; n = 0
    with open(sys.argv[4], "w", encoding="utf-8") as fo:
        for r in map(json.loads, open(sys.argv[3], encoding="utf-8")):
            gm = G[r["id"]]["messages"]; s = gm[0]["content"]; new = []
            ai = [i for i, m in enumerate(gm) if m["role"] == "assistant"]
            for k, p in enumerate(r["preds"]):
                hist = gm[1:ai[k]] if k < len(ai) else gm[1:]
                if s.startswith("TASK=explain\n"):  # 점검 설명은 명세 틀 문장으로 (앱과 같은 처리)
                    t = pc.explain_text(s); f, notes = (t, ["점검 설명 → 명세 틀"]) if t and t != p else (p, [])
                else:
                    us = [m["content"] for m in gm[1:ai[k]] if m["role"] == "user"] if k < len(ai) else []
                    f, notes = pc.fix(s, p, hist, user=us[-1] if us else None) if not s.startswith("TASK=explain") else (p, [])
                if notes: n += 1; print(r["id"], notes)
                new.append(f)
            fo.write(json.dumps({**r, "preds": new}, ensure_ascii=False) + "\n")
    print("고친 답", n)

OLD_NAMES = [("화이트 미니멀", "노르딕"), ("빈티지 인더스트리얼", "인더스트리얼"), ("모던", "빈티지")]  # v2.0 새 이름 → 옛 이름 (옛 명세 모델에 보낼 때)
def to_old_ids(text, legacy):
    """옛 명세(v1.x)로 학습한 모델에 보낼 입력: 새 스타일 ID·이름을 옛 것으로 (12.07, 명세 v2.0). 모델 ID는 입력 줄에 없어 바꾸지 않음"""
    import re as _re
    rev = {n: o for o, n in legacy.items() if o in ("nordic", "industrial", "vintage")}
    for n, o in sorted(rev.items(), key=lambda x: -len(x[0])): text = _re.sub(r"(?<![a-z_])" + n + r"(?![a-z_])", o, text)
    for n, o in OLD_NAMES: text = text.replace(n, o)
    return text
def to_new_names(text):
    """옛 모델이 쓴 설명 문장의 옛 스타일 이름을 새 이름으로 (조사는 그대로 둠: 받침이 같은 쌍만 바로 바꾸고 빈티지는 모던으로)"""
    text = text.replace("빈티지 인더스트리얼", "\x00").replace("인더스트리얼", "빈티지 인더스트리얼").replace("\x00", "빈티지 인더스트리얼")
    text = text.replace("노르딕으로", "화이트 미니멀로").replace("노르딕", "화이트 미니멀")
    for a, b in (("빈티지로", "모던으로"), ("빈티지예요", "모던이에요"), ("빈티지는", "모던은"), ("빈티지가", "모던이"), ("빈티지를", "모던을"), ("빈티지와", "모던과")):
        text = text.replace(a, b)
    return _re_sub_vintage(text)
def _re_sub_vintage(text):
    import re as _re
    return _re.sub(r"빈티지(?! 인더스트리얼)", "모던", text)
