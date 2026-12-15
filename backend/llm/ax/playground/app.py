#!/usr/bin/env python3
"""A.X 플레이그라운드 (12.04) — 병수가 run4 모델을 직접 대화해 보는 시험 화면. 통합·서비스용 아님.
연결은 client/ax_client.py(연결 모듈)를 그대로 씀. 표준 라이브러리만 씀.
사용: python app.py [--llama http://127.0.0.1:8080] [--port 7860] [--open] [--label run4]  (llama-server를 먼저 띄움, run_playground.bat 참고)
12.04 run5 대비: 기본 명세를 v1.9 초안으로(좌석 되묻기·손님 기타·용어 설명), 값 이름(손님·머무는 방식 등)은 명세에서 읽음
12.07: 건축물대장 탭 (주소 → 공간 JSON building 값, 점검 설명 매물 줄로 보내기)
12.05: 오른쪽에 참고 예시 패널 (examples.json, 유형 5개 × 10개, 기대 결과는 숨김)"""
import argparse, json, os, sys, threading, time, webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "../../../.."))
sys.path.insert(0, os.path.join(HERE, "../client"))
from ax_client import AXClient
sys.path.insert(0, os.path.join(HERE, "../../bld"))
import building as BLD  # 12.07 건축물대장 함수 (키는 서버에서만 .env로 읽음, 화면에 보내지 않음)
sys.path.insert(0, os.path.join(HERE, "../../checkup"))
import checkup as CK  # 12.07 점검 로직 v1 (C3)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../lawsearch"))
import law_search as LAW  # 12.08 관련 법령 검색 탭 (M5)
import copy
ap = argparse.ArgumentParser(); ap.add_argument("--llama", default="http://127.0.0.1:8080"); ap.add_argument("--port", type=int, default=7860)
ap.add_argument("--spec", default=os.path.join(ROOT, "docs/id_spec/cafepreset_id_spec.json")); ap.add_argument("--open", action="store_true")
ap.add_argument("--old_ids", action="store_true", help="옛 명세로 학습한 모델(run7b 등)을 쓸 때")
ap.add_argument("--label", default="run8a", help="화면 위에 보이는 모델 이름 (bat이 모델 파일 이름으로 넘김)")
a = ap.parse_args()
ax = AXClient(a.llama, a.spec, old_ids=a.old_ids)
PRESETS = json.load(open(os.path.join(HERE, "presets.json"), encoding="utf-8"))
EXF = os.path.join(HERE, "examples.json")  # 오른쪽 참고 예시 (12.05, 평가셋 아님)
if os.path.exists(EXF): PRESETS["examples"] = json.load(open(EXF, encoding="utf-8"))
for k, v in (ax.spec or {}).get("requirement_values", {}).items():  # 값 이름은 명세를 따름 (기타, 만남·대화)
    if isinstance(v, dict): PRESETS["labels"]["rv"][k] = v
PRESETS["labels"]["topics"] = {"area_types": "구역", "roasting": "로스팅", "music_importance": "음악 중요도", "style": "스타일", "mods": "분위기", "stay": "머무는 방식", "price": "가격대", "peak": "붐비는 때",
                               "seats": "좌석", "extras": "추가", "customer": "손님", "next": "남은 항목 안내", "next_complete": "다 됨 안내", "out_of_scope": "다루지 않는 질문"}
LOG = os.path.join(ROOT, "data/AX4Light/demo/playground_log.jsonl")  # 대화 기록 (data/ 아래라 git에 안 올라감)
EXD = os.path.join(ROOT, "docs/schemas/space/examples")  # 점검 탭 기본 매장: 팀 예시 S03 (공간 JSON + 후보 a)
CK_SPACE = json.load(open(os.path.join(EXD, "space_S03.json"), encoding="utf-8")); CK_CAND = json.load(open(os.path.join(EXD, "candidate_S03_a.json"), encoding="utf-8"))
PRESETS["checkup_base"] = {"building": CK_SPACE.get("building"), "user_input": CK_SPACE.get("user_input"), "above": CK_SPACE["room"]["above"], "aisle_a": CK_CAND["metrics"]["min_aisle_m"]}
BLD_LOG = os.path.join(ROOT, "data/bld/bld_log.jsonl")  # 건축물대장 조회 기록 (git 제외)
FLAGS = os.path.join(ROOT, "data/AX4Light/demo/playground_flags.jsonl")  # "이상함" 표시와 메모 (12.04)
TURNS = {}  # 이번 실행 중 턴 id → 기록
class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        b = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *x): pass
    def do_GET(self):
        if self.path in ("/", "/index.html"): return self._send(200, open(os.path.join(HERE, "index.html"), "rb").read(), "text/html; charset=utf-8")
        if self.path == "/api/presets": return self._send(200, PRESETS)
        if self.path == "/api/health": return self._send(200, {"llama": ax.health(), "url": a.llama, "label": a.label, "spec": os.path.basename(a.spec)})
        self._send(404, {"error": "없음"})
    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if self.path == "/api/flag":
            rec = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "turn_id": q.get("turn_id"), "memo": q.get("memo", ""), "expected": q.get("expected", ""), "turn": TURNS.get(q.get("turn_id"))}
            if q.get("task"): rec.update(task=q["task"], ctx=q.get("ctx"))  # 12.08: 건축물대장·점검·법령 검색 탭은 입력·결과를 화면에서 함께 보냄
            with open(FLAGS, "a", encoding="utf-8") as f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            return self._send(200, {"ok": True})
        if self.path == "/api/building":  # 12.07 건축물대장 탭
            fl = q.get("floor"); fl = int(fl) if str(fl or "").lstrip("-").isdigit() else None
            r = BLD.lookup(q.get("address", ""), q.get("dong") or None, q.get("ho") or None, fl, pick=int(q.get("pick") or 0))
            os.makedirs(os.path.dirname(BLD_LOG), exist_ok=True)
            with open(BLD_LOG, "a", encoding="utf-8") as f: f.write(json.dumps({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "q": q, "building": r["building"], "notes": r["notes"]}, ensure_ascii=False) + "\n")
            r["listing"] = CK.listing_summary({"building": r["building"]}) if (r["building"] or {}).get("area_registered_m2") else None  # 12.07: 매물 문장은 점검 로직과 같은 함수 (공간이 없으니 벽면은 "일반 벽면")
            return self._send(200, r)
        if self.path == "/api/checkup":  # 12.07 점검 탭: S03 예시에 화면 입력값을 덮어써서 점검 로직 v1을 돌림 (A.X 호출 없음)
            sp = copy.deepcopy(CK_SPACE); sp["building"].update(q.get("building") or {}); sp["user_input"].update(q.get("user_input") or {})
            if q.get("above"): sp["room"]["above"] = q["above"]
            cands = []
            for cid, rev in (("a", 2), ("b", 1)):
                v = (q.get("aisle") or {}).get(cid)
                if v is None: continue
                c = copy.deepcopy(CK_CAND); c.update(candidate_id=cid, revision=rev); c["metrics"]["min_aisle_m"] = v; cands.append(c)
            try: r = CK.run(sp, cands)
            except Exception as e: return self._send(500, {"error": f"{type(e).__name__}: {e}"})
            ex, plain = {}, {}  # 조문 문장 있는 것 / 뺀 것 (비교용)
            if ax.pc:
                for it in r["items"]:
                    if not it["display_only"]:
                        s = AXClient.sys_explain(it["name"], it["status_ax"], it["statute"], r["listing_summary"])
                        ex[it["id"]] = ax.pc.explain_text(s, it.get("clause")); plain[it["id"]] = ax.pc.explain_text(s)
            return self._send(200, {"result": r, "explain": ex, "explain_plain": plain})
        if self.path == "/api/law":  # 12.08 관련 법령 검색 탭 (A.X 호출 없음)
            try: return self._send(200, LAW.search(q.get("query", "")))
            except Exception as e: return self._send(500, {"error": f"{type(e).__name__}: {e} (data/M5 의 chunks.jsonl·KURE-v1 확인)"})
        if self.path != "/api/send": return self._send(404, {"error": "없음"})
        try:
            r = ax.ask(q["system"], q.get("history", []), q["user"])
            tid = time.strftime("%m%d-%H%M%S") + f"-{len(TURNS) + 1}"; r["turn_id"] = tid
            rec = {"turn_id": tid, "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "system": q["system"], "history": q.get("history", []), "user": q["user"], "raw": r["raw"], "final": r["final"], "notes": r["notes"], "ms": r["ms"]}
            TURNS[tid] = rec
            with open(LOG, "a", encoding="utf-8") as f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            self._send(200, r)
        except Exception as e:
            self._send(500, {"error": f"{type(e).__name__}: {e}", "hint": "llama-server가 떠 있는지 확인하세요 (" + a.llama + ")"})
print(f"플레이그라운드: http://127.0.0.1:{a.port}  (A.X: {a.llama}, 연결 {'됨' if ax.health() else '안 됨 - llama-server를 먼저 띄우세요'})")
if a.open: webbrowser.open(f"http://127.0.0.1:{a.port}")
def _law_warmup():  # 첫 질문이 느리지 않게 뒤에서 미리 읽음. 실패해도 다른 탭은 그대로
    try: LAW.warmup(); print("법령 검색 준비 끝", flush=True)
    except Exception as e: print(f"법령 검색 준비 실패: {type(e).__name__}: {e}", flush=True)
threading.Thread(target=_law_warmup, daemon=True).start()
ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()
