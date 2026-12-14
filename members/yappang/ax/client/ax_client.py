#!/usr/bin/env python3
"""A.X 연결 모듈 (12.04, 기본 틀). 앱·테스트 화면이 A.X(llama-server)에 말을 걸고 답을 받는 과정을 한곳에 모음.
  1) 입력 문장(시스템) 만들기: 통합 ID 명세 v1.7 형식 (TASK, 현재, 물체, 선택한 물체, 방향 기준 …)
  2) 대화 형식 붙이기: A.X 템플릿 <|im_start|><|역할|>내용<|im_end|> … <|im_start|><|assistant|>
     (학습·평가에 쓴 HF 템플릿과 157/157 같음을 확인. 글자 입력 토큰도 157/157 같음, 12.04 4060 측정)
  3) llama-server /completion 호출: 탐욕 생성(temperature 0, top_k 1), 최대 384토큰 — 평가와 같은 설정
  4) 안전장치(postcheck): 명세 밖 값·고정 물체 이동을 되묻기·거절로 바꿈
  5) 점검 설명(TASK=explain): 명세 문장 틀이 있으면 A.X를 부르지 않고 틀로 바로 만듦 (12.04, run5에서 새 조문에 엉뚱한 문장이 나옴)
표준 라이브러리만 씀. [해찬 확인] 표시는 앱과 맞출 곳.
사용 예:
  ax = AXClient("http://127.0.0.1:8080", spec_path)
  sys_txt = ax.sys_modify(style="nordic", seats=22, objects=[("partition_0", "가벽, 안쪽"), ...])
  r = ax.ask(sys_txt, history=[], user="가벽 왼쪽으로 조금 밀어 줘")
  r["final"]  # {"intent":"modify","ops":[...]}   r["history"] 를 다음 턴에 넘김"""
import json, time, urllib.request, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from postcheck import PostCheck, to_old_ids, to_new_names
DIRECTION_BASIS = "입구에서 매장 안을 바라본 방향"
EXPLAIN_ASK = "이 결과를 사장님께 설명해 줘"
class AXClient:
    def __init__(self, url="http://127.0.0.1:8080", spec_path=None, max_new_tokens=384, timeout=60, use_postcheck=True, explain_by_template=True, old_ids=False):
        """old_ids=True: 옛 명세(v1.x)로 학습한 모델(run7b 등)에 명세 v2.0 입력을 보낼 때. 입력의 새 스타일 ID·이름을 옛 것으로 바꿔 보내고, 답은 안전장치가 새 ID로 바꿈 (12.07)"""
        self.explain_by_template = explain_by_template; self.old_ids = old_ids
        self.url = url.rstrip("/"); self.max_new_tokens = max_new_tokens; self.timeout = timeout
        self.spec = json.load(open(spec_path, encoding="utf-8")) if spec_path else None
        self.pc = PostCheck(spec_path) if (spec_path and use_postcheck) else None
    # ---------- 1) 입력 문장(시스템) ----------
    @staticmethod
    def sys_requirements(space_line):
        """space_line 예: '전용 72㎡(폭 6m×깊이 12m), 천장 3.2m, 전면 유리, 기둥 1개' (공간 요약 함수 결과) [해찬 확인]"""
        return f"TASK=requirements\n공간: {space_line}"
    @staticmethod
    def sys_modify(style, seats, objects, selected=None, basis=DIRECTION_BASIS):
        """objects: [(id, 설명)] 예: [("counter_0", "카운터"), ("table_2_0", "2인 테이블, 창가")]. 새로 생긴 물체(new_ids)도 넣어야 함 [해찬 확인]"""
        obj = ", ".join(f"{i}({d})" for i, d in objects)
        return f"TASK=modify\n현재: style={style}, seats={seats}\n물체: {obj}\n선택한 물체: {selected or '없음'}\n방향 기준: {basis}"
    @staticmethod
    def sys_explain(item, status, statute, listing):
        """점검 설명. status: '확인됨' 또는 '확인 필요', statute 예: '[식품위생법 제37조제4항]', listing: 매물 요약"""
        return f"TASK=explain\n확인 항목: {item}\n상태: {status}\n근거: {statute}\n매물: {listing}"
    @staticmethod
    def sys_explain_style(candidate, style, score, evidence, others="없음"):
        """후보 설명. candidate 예: 'B안', score: 정수(점), evidence: '좌석 31석(목표 31석), 울림 시간 0.61초', others: '다른 후보' 줄"""
        return f"TASK=explain_style\n후보: {candidate}\n스타일: {style}\n목적 적합도: {score}점\n근거: {evidence}\n다른 후보: {others}"
    # ---------- 2) 대화 형식 ----------
    @staticmethod
    def render(messages):
        return "".join(f"<|im_start|><|{m['role']}|>{m['content']}<|im_end|>" for m in messages) + "<|im_start|><|assistant|>"
    # ---------- 3) 호출 ----------
    def generate(self, messages):
        body = json.dumps({"prompt": self.render(messages), "n_predict": self.max_new_tokens, "temperature": 0, "top_k": 1, "cache_prompt": True}).encode()
        req = urllib.request.Request(self.url + "/completion", data=body, headers={"Content-Type": "application/json"})
        t = time.time(); r = json.loads(urllib.request.urlopen(req, timeout=self.timeout).read())
        return r["content"].strip(), round((time.time() - t) * 1000), r.get("timings", {})
    def health(self):
        try: return json.loads(urllib.request.urlopen(self.url + "/health", timeout=3).read()).get("status") == "ok"
        except Exception: return False
    # ---------- 4) 한 턴 ----------
    def ask(self, system, history, user, clause=None, window=None):
        """history: 이전 턴 [{"role":"user"/"assistant","content":...}] (assistant는 안전장치를 거친 답)
        clause: 점검 설명일 때 점검 결과 items[].clause (조문 요지 문장)
        window: 배치 수정일 때 창 줄 (예 "창: 오른쪽 벽", 12.11). A.X 입력에는 넣지 않고 안전장치만 씀 ("창가 쪽으로" 방향)
        돌려줌: raw(모델 원문), final(안전장치 뒤, JSON이면 dict), notes(고친 내용), ms, history(이번 턴까지)"""
        msgs = [{"role": "system", "content": system}] + list(history) + [{"role": "user", "content": user}]
        tpl = self.pc.explain_text(system, clause) if (self.pc and self.explain_by_template) else None
        if tpl:  # 점검 설명은 입력만으로 문장이 정해짐 → A.X 호출 없음
            hist = list(history) + [{"role": "user", "content": user}, {"role": "assistant", "content": tpl}]
            return {"raw": tpl, "final": tpl, "notes": ["명세 문장 틀로 만듦 (A.X 호출 없음)"], "changed": False, "ms": 0,
                    "gen_tokens": 0, "gen_tps": 0, "history": hist}
        if self.old_ids and self.spec: msgs = [dict(m, content=to_old_ids(m["content"], self.spec.get("legacy_ids", {}))) if m["role"] != "user" else m for m in msgs]
        raw, ms, tm = self.generate(msgs)
        is_explain = system.startswith("TASK=explain")
        final_txt, notes = raw, []
        if is_explain:
            if self.old_ids: final_txt = to_new_names(raw); notes.append("옛 스타일 이름 → 새 이름") if final_txt != raw else None
            if self.spec:
                bad = [w for w in self.spec["forbidden"] if w in raw]
                if bad: notes.append(f"금지 표현 {bad}")  # 설명은 고치지 않고 알림만 [해찬 확인: 화면 처리]
        elif self.pc:
            final_txt, notes = self.pc.fix(system, raw, history, user=user, window=window)
        try: final = json.loads(final_txt)
        except Exception: final = final_txt
        hist = list(history) + [{"role": "user", "content": user}, {"role": "assistant", "content": final_txt}]
        return {"raw": raw, "final": final, "notes": notes, "changed": final_txt != raw, "ms": ms,
                "gen_tokens": tm.get("predicted_n"), "gen_tps": round(tm.get("predicted_per_second", 0), 1), "history": hist}
