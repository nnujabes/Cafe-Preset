"""C5 보기 페이지 로컬 서버 (읽기만). 쓰기: python serve.py [포트]  → http://127.0.0.1:8765/viewer/
  /viewer/*  -> frontend/viewer (화면 코드)
  /assets/*  -> D:/cafe-preset/assets (모델·질감, 저장소에 없음). 단 REPO_JSON 은 저장소 backend/assets 것
               (12.09: D: 의 예전 복사본을 읽어 새 키트·질감이 3D에 안 들어갔던 것)
  /final/*   -> D:/cafe-preset/final  (합성 정답 spec·layout)
12.10 C1 시제품 API (127.0.0.1 만, 쓰기는 D:/cafe-preset/assets/c1view 만):
  POST /api/c1/move     {"scene": "T1_a", "target": "table_2_0", "dx": 0.3, "dy": 0}  → C1 수정 결과 (modify.apply), 되면 장면 다시 만듦
  GET  /api/c1/objects?scene=T1_a  → A.X용 공간 줄·창 줄·물체 목록 (c1/ax_context.py)
  12.11 스타일별 상태(c1_store.py): GET /api/c1/view?scene=&style= · POST /api/c1/chat {scene,style,selected,text}
        POST /api/c1/undo·redo {scene,style} · move 도 style 받음
  GET  /api/c1/drawings?scene=&style=&format=pdf|png|svg|dxf|zip  → 지금 배치의 A3 평면도 (drawings.py, 12.14)
  GET  /api/law?q=칸막이  → 조문 조각(data/M5/chunks.jsonl) 낱말 검색 (법령 검색 칸 시제품, 병수 M5 API 오기 전)
"""
import http.server
import json
import threading
import os
import sys
import urllib.parse
import hashlib
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ASSETS = os.path.normpath(os.path.join(HERE, "..", "assets"))
REPO_JSON = {"style_presets.json", "materials_map.json"}  # 기준은 저장소 (D: 에 복사하지 않음)
VIEWER = os.path.normpath(os.path.join(HERE, "..", "..", "frontend", "viewer"))
ROOTS = {"viewer": VIEWER, "assets": "D:/cafe-preset/assets", "final": "D:/cafe-preset/final"}


sys.path.insert(0, HERE)
LOCK = threading.RLock()
AX_LOCK = threading.Lock()
AX_HISTORY = {}
STARTED_SOURCE = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12]
CHUNKS = os.path.normpath(os.path.join(HERE, "..", "..", "data", "M5", "chunks.jsonl"))


def _state(scene):
    import c1_view
    p = c1_view.STATE / f"{os.path.basename(scene)}.json"
    return p, json.loads(p.read_text(encoding="utf-8"))


def _style_of(scene, style):
    import c1_store
    if style in c1_store.STYLES:
        return style
    import c1_view
    return json.loads((c1_view.STATE / f"{os.path.basename(scene)}.json").read_text(encoding="utf-8"))["cand"]["style"]


def describe(a):
    """반영된 명령 → 쉬운 한국어 한 줄 (채팅에 '실제 변경 내용'으로 보여 줌)."""
    import ax_bridge as B
    k = a.get("op")
    ko = lambda d, v: (B.IDS.get(d) or {}).get(v, v) if isinstance(B.IDS.get(d), dict) else v
    if k == "set_material":
        return f"{ {'floor': '바닥', 'wall': '벽', 'ceiling': '천장'}.get(a['target'], a['target']) } 재질 → {B.IDS['surface_materials'].get(a['target'], {}).get(a['value'], a['value'])}"
    if k == "set_color":
        return f"{ {'floor': '바닥', 'wall': '벽', 'ceiling': '천장'}.get(a['target'], a['target']) } 색 → {ko('colors', a['value'])}"
    if k == "set_light":
        return "조명 " + {"brighter": "밝게", "dimmer": "어둡게", "warmer": "따뜻한 색", "cooler": "하얀 색"}[a["level"]]
    if k == "set_style":
        parts = []
        if a.get("value"):
            parts.append(f"스타일 → {B.IDS['styles'].get(a['value'], a['value'])}")
        if a.get("mods"):
            parts.append("분위기 → " + ", ".join(B.IDS["mods"].get(m, m) for m in a["mods"]))
        eff = a.get("mods_effects")
        return " · ".join(parts) + (f" (가구 효과 {len(eff)}건)" if eff else "")
    if k == "set_seats":
        return f"좌석 {a['delta']:+d}"
    if k == "add":
        return f"{B.ax_context.NAMES.get(a['type'], a['type'])} {len(a.get('new_ids', []))}개 추가"
    import re
    who = B.ax_context.NAMES.get(re.sub(r"_\d+$", "", str(a.get("target"))), a.get("target"))
    if k == "remove":
        return f"{who} 없앰"
    if k == "move":
        return f"{who} " + _move_words(a).replace("옮기기", "옮김")
    if k == "rotate":
        return f"{who} {abs(a['deg']):.0f}도 돌림 ({'반시계' if a['deg'] > 0 else '시계'} 방향)"
    if k == "resize":
        return f"{who} 크기 ×{a['scale']}"
    if k == "replace":
        return f"{who} 모델 → {a['with']}"
    if k == "set_zone_target":
        return f"{a['zone']} 음악 {'작게' if a['level'] == 'quieter' else '크게'}"
    return k


def _apply_styled(scene, style, ops, ax_history, label):
    """(장면, 스타일) 상태에 명령 반영. 되면 한 단계로 저장, 안 되면 이력에 넣지 않음."""
    import ax_bridge
    import c1_store
    st = c1_store.get(scene, style)
    seats0 = st["cand"]["metrics"]["seats"]
    out = ax_bridge.apply(st["space"], st["cand"], {"intent": "modify", "ops": ops})
    er = out["exec_result"]
    if out["changed"]:
        c1_store.commit(scene, style, out["space"], out["candidate"], ax_history, label)
        seats1 = out["candidate"]["metrics"]["seats"]
    else:
        c1_store.set_history(scene, style, ax_history)
        seats1 = seats0
    return {"intent": "modify", "changed": out["changed"], "style": style, "result": er, "boxes": [], "dropped": out["dropped"],
            "applied_text": [describe(a) for a in er.get("applied", [])], "seats": [seats0, seats1],
            **c1_store.counts(scene, style)}


def api_move(body):
    """방향 버튼 이동. 채팅과 같은 검사·이력 (스타일별)."""
    import c1_store
    with LOCK:
        style = _style_of(body["scene"], body.get("style"))
        op = {"op": "move", "target": body["target"], "dx": float(body.get("dx", 0)), "dy": float(body.get("dy", 0))}
        st = c1_store.get(body["scene"], style)
        r = _apply_styled(body["scene"], style, [op], st["ax_history"], f"{body['target']} 옮기기")
        er = r["result"]
        return {**r, "applied": er.get("applied", []), "failed": er.get("failed", []) + [
            {"message": d["message"]} for d in r["dropped"]], "notices": er.get("notices", []),
            "alternatives": er.get("alternatives", [])}


def api_view(scene, style):
    import c1_store
    with LOCK:
        return c1_store.view(scene, _style_of(scene, style))


def api_undo(body, redo=False):
    import c1_store
    with LOCK:
        style = _style_of(body["scene"], body.get("style"))
        label = (c1_store.redo if redo else c1_store.undo)(body["scene"], style)
        st = c1_store.get(body["scene"], style)
        return {"changed": label is not None, "label": label, "style": style,
                "seats": st["cand"]["metrics"]["seats"], **c1_store.counts(body["scene"], style)}


def api_apply(body):
    """A.X의 안전장치 뒤 출력 → C1 → 실제 보기 장면 저장. 앱 앞단과 별개인 시제품 API."""
    import ax_bridge
    import c1_view
    import capabilities
    with LOCK:
        output = ax_bridge.normalize(body["ax_output"])
        if output.get("intent") == "modify":
            # 12.11: 수정은 스타일별 상태에만 씀. 원본 상태(state/{장면}.json)를 덮으면 세 스타일이 모두 오염됨
            # (Codex 시험 때 T2_rules1211_a 원본 바닥이 원목으로 바뀌어 세 스타일 모두 원목으로 시작한 원인)
            import c1_store
            style = _style_of(body["scene"], body.get("style"))
            hist = c1_store.get(body["scene"], style)["ax_history"]
            return {**_apply_styled(body["scene"], style, output["ops"], hist, body.get("label") or "직접 명령"),
                    "scene": body["scene"]}
        _, st = _state(body["scene"])
        capabilities.check_output(output, st["cand"])
        result = ax_bridge.apply(st["space"], st["cand"], output)
        if result["intent"] == "requirements":
            scenes = []
            for cand in result["candidates"]:
                view, _ = c1_view.save(st["sid"], st["spec"], result["space"], cand, result["notes"])
                scenes.append(view["store_id"])
            return {"intent": "requirements", "scenes": scenes, "pending_fields": result["pending_fields"],
                    "notes": result["notes"], "changed": True}
        return {"intent": result["intent"], "response": result["response"], "changed": False}


STYLE_WORDS = {"white_minimal": r"화이트|white_minimal", "vintage_industrial": r"빈티지|인더스트리얼|vintage",
               "modern": r"모던|modern"}


def _move_words(op):
    """대안 이동 → 박스에 쓸 말."""
    parts = [f"{w} {abs(v):g} m" for v, w in ((op["dx"], "오른쪽으로" if op["dx"] > 0 else "왼쪽으로"),
                                              (op["dy"], "안쪽으로" if op["dy"] > 0 else "입구 쪽으로")) if abs(v) > 1e-6]
    return " ".join(parts) + " 옮기기"


def _alternatives(r):
    """막혔을 때의 대안을 대화창 박스로: [{label, ops}]."""
    alts = (r.get("result") or {}).get("alternatives") or []
    r["boxes"] = [{"label": _move_words(a["ops"][0]), "ops": a["ops"]} for a in alts if a["ops"][0]["op"] == "move"]
    return r


def _direct(scene, style, said, label):
    """c1/say.py 가 알아들은 말 → 바로 반영 (A.X를 거치지 않음). 되묻기는 고를 박스(options)와 함께."""
    import c1_store
    import say
    if said["kind"] == "undo":
        back = api_undo({"scene": scene, "style": style})
        return {"intent": "undo", "undone": back["changed"], **back,
                "response": {"text": f"되돌렸어요: {back['label']}" if back["changed"] else "되돌릴 것이 없어요."}}
    st = c1_store.get(scene, style)
    if said["kind"] == "ask":
        return {"intent": "clarify", "changed": False, "style": style,
                "response": {"question": said["question"], "options": said["options"]}, **c1_store.counts(scene, style)}
    if said["kind"] == "relayout":
        import relayout
        n0 = st["cand"]["metrics"]["seats"]
        seen = [s["cand"] for s in st["undo"] if len(s["cand"]["furniture"]) and s["label"].startswith("전체 배치")][-3:]
        try:
            cand, notes = relayout.propose(st["space"], st["cand"], seen)
        except ValueError as e:
            return {"intent": "modify", "changed": False, "style": style, "error": str(e), **c1_store.counts(scene, style)}
        c1_store.commit(scene, style, st["space"], cand, st["ax_history"], f"전체 배치: {label}")
        return {"intent": "relayout", "changed": True, "style": style, "applied_text": ["전체 배치를 다른 안으로 바꿈"],
                "seats": [n0, cand["metrics"]["seats"]], "dropped": [],
                "result": {"applied": [], "failed": [], "notices": notes, "alternatives": []}, **c1_store.counts(scene, style)}
    ops = say.settle(st["space"], st["cand"], said["ops"])
    if all(o["op"] == "move" and not o["dx"] and not o["dy"] for o in ops):
        return {"intent": "modify", "changed": False, "style": style, "response": {"text": "이미 그쪽 벽에 붙어 있어요."}, **c1_store.counts(scene, style)}
    r = _apply_styled(scene, style, ops, st["ax_history"], label)
    r["dropped"] = r["dropped"] + [{"message": f"'{x}'은(는) 따로 한 번 더 말씀해 주세요."} for x in said["left"]]
    return r


def api_chat(body):
    """실제 A.X 서버에 요청 → 그 스타일 상태에 반영. 연결이 없으면 실패를 표시하고 대체 출력을 만들지 않음.
    12.11: 스타일별 상태·이력, A.X 대화 맥락도 스타일 상태에 저장 (되돌리면 맥락도 그 시점으로)."""
    import ax_bridge
    import ax_context
    import c1_store
    import pathlib
    import re
    client_dir = pathlib.Path(HERE).parent / "llm/ax/client"
    sys.path.insert(0, str(client_dir))
    from ax_client import AXClient
    spec_path = pathlib.Path(HERE).parents[1] / "docs/id_spec/cafepreset_id_spec.json"
    client = AXClient(os.environ.get("CAFE_AX_URL", "http://127.0.0.1:8080"), str(spec_path))
    user = body.get("text")
    if not isinstance(user, str) or not user.strip():
        raise ValueError("변경할 내용을 적어 주세요.")
    user = user.strip()
    scene = body["scene"]
    with AX_LOCK:
        with LOCK:
            style = _style_of(scene, body.get("style"))
            st = c1_store.get(scene, style)
            mark = (st["space"]["meta"]["version"], st["cand"].get("revision", 1), len(st["undo"]), len(st["redo"]))
            import say
            # 12.14: 가구 말은 뜻이 분명하면 코드가 바로 처리. 실제 시험에서 A.X(run8a)가 돌리기·옆에 추가·전체 배치를 못 하고,
            # "20m"를 2 m로, 고른 의자 대신 앞에서 말한 테이블을 없앴음. 나머지(색·재질·조명·분위기·좌석·모델)는 A.X
            said = say.parse(user, body.get("selected"), st["cand"], ax_context.window_line(st["space"]))
            if said and (said["kind"] != "ops" or said["sure"] or not said["left"]):
                return _alternatives(_direct(scene, style, said, user))
            prompt = ax_bridge.system_prompt(client, st["space"], st["cand"], body.get("selected"))
            hist = list(st["ax_history"])
        try:
            answer = client.ask(prompt, hist, user, window=ax_context.window_line(st["space"]))
        except (OSError, TimeoutError) as e:
            if said:  # A.X가 꺼져 있어도 가구 옮기기·없애기·추가는 되게
                with LOCK:
                    return _alternatives({**_direct(scene, style, said, user), "ax_down": True})
            raise ConnectionError("A.X 모델 서버가 응답하지 않습니다. 연결 주소와 모델 실행 상태를 확인해 주세요.") from e
        with LOCK:
            st = c1_store.get(scene, style)
            if mark != (st["space"]["meta"]["version"], st["cand"].get("revision", 1), len(st["undo"]), len(st["redo"])):
                return {"changed": False, "error": "요청 중 배치가 바뀌었어요. 다시 말씀해 주세요."}
            output = ax_bridge.normalize(answer["final"])
            picked = body.get("selected")
            if output["intent"] == "modify" and picked in {f["id"] for f in st["cand"]["furniture"]} and re.search(say.THIS, user):
                for op in output["ops"]:  # "이거"는 지금 고른 가구. A.X가 앞 대화의 가구를 내면 바로잡음
                    if op.get("target") not in (None, "floor", "wall", "ceiling", picked) and len(output["ops"]) == 1:
                        op["target"] = picked
            # 병수 안전장치가 되묻기로 바꾼 경우: A.X 원문 명령 중 C1이 ID 명세 안에서 맞출 수 있는 것은 반영, 못 하는 것은 이유와 함께 뺌
            raw_used, raw_dropped = False, []
            if output["intent"] == "clarify" and answer.get("changed"):
                try:
                    raw = json.loads(answer["raw"]) if isinstance(answer["raw"], str) else answer["raw"]
                    if isinstance(raw, dict) and raw.get("intent") == "modify" and raw.get("ops"):
                        kept, dropped, _ = ax_bridge.split_ops(raw["ops"], st["cand"])
                        if kept:
                            output, raw_used = ax_bridge.normalize(raw), True
                        else:
                            raw_dropped = dropped
                except (ValueError, TypeError):
                    pass
            if output["intent"] != "modify" and said and not said["left"]:  # A.X가 되묻거나 거절했지만 뜻이 분명한 가구 명령
                return _alternatives({**_direct(scene, style, said, user), "ax_ms": answer["ms"]})
            turn = [{"role": "user", "content": user}, {"role": "assistant", "content": json.dumps(output, ensure_ascii=False)}]
            new_hist = hist + turn
            info = {"ax_ms": answer["ms"], "ax_raw_used": raw_used}
            if output["intent"] != "modify":
                c1_store.set_history(scene, style, new_hist)
                return {"intent": output["intent"], "response": output, "changed": False, "style": style,
                        "dropped": raw_dropped, **c1_store.counts(scene, style), **info}
            # 스타일 바꾸기: 사장님이 스타일 이름을 말했을 때만. 다른 스타일 상태로 넘어가 나머지 명령을 거기에 반영
            target = style
            ops = []
            for op in output["ops"]:
                op = dict(op)
                if op.get("op") == "set_style" and op.get("value"):
                    v = op.pop("value")
                    if v in c1_store.STYLES and re.search(STYLE_WORDS[v], user):
                        target = v
                    if not op.get("mods"):
                        continue
                ops.append(op)
            if target != style:
                c1_store.set_history(scene, style, new_hist)
                hist_t = c1_store.get(scene, target)["ax_history"] + turn
            else:
                hist_t = new_hist
            if not ops:
                c1_store.set_history(scene, target, hist_t)
                st_t = c1_store.get(scene, target)
                return {"intent": "modify", "changed": False, "style": target, "switch_style": target if target != style else None,
                        "result": {"applied": [], "failed": [], "notices": []}, "dropped": [],
                        "applied_text": [], "seats": [st_t["cand"]["metrics"]["seats"]] * 2,
                        **c1_store.counts(scene, target), **info,
                        **({} if target != style else {"error": "요청을 명령으로 확인하지 못했어요. 배치는 그대로예요."})}
            r = _apply_styled(scene, target, ops, hist_t, user)
            return _alternatives({**r, "switch_style": target if target != style else None, **info})


def api_objects(scene, style=None):
    import ax_context as AX
    import c1_store
    st = c1_store.get(scene, _style_of(scene, style))
    return {"space_line": AX.space_line(st["space"]), "window_line": AX.window_line(st["space"]),
            "objects": [{"id": i, "desc": d} for i, d in AX.objects(st["space"], st["cand"])]}


def api_law(q):
    words = [w for w in q.split() if w]
    out = []
    with open(CHUNKS, encoding="utf-8") as f:
        for line in f:
            c = json.loads(line)
            t = " ".join(str(c.get(k) or "") for k in ("law", "where", "title", "summary", "text"))
            sc = sum(t.count(w) for w in words)
            if sc:
                out.append((sc, {k: c.get(k) for k in ("law", "where", "title", "summary")}))
    out.sort(key=lambda x: -x[0])
    return {"q": q, "hits": [h for _, h in out[:5]]}


class H(http.server.SimpleHTTPRequestHandler):
    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _drawing(self, scene, style, fmt):
        types = {"pdf": "application/pdf", "png": "image/png", "svg": "image/svg+xml", "dxf": "image/vnd.dxf", "zip": "application/zip"}
        if fmt not in types:
            return self._json({"error": f"없는 도면 형식: {fmt}"}, 400)
        import drawings
        with LOCK:
            name, data = drawings.of_scene(scene, _style_of(scene, style), fmt)
        self.send_response(200)
        self.send_header("Content-Type", types[fmt])
        self.send_header("Content-Length", str(len(data)))
        way = "inline" if fmt in ("pdf", "png", "svg") else "attachment"
        self.send_header("Content-Disposition", f"{way}; filename*=UTF-8''{urllib.parse.quote(name)}")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
            if self.path == "/api/c1/move":
                return self._json(api_move(body))
            if self.path == "/api/c1/apply":
                return self._json(api_apply(body))
            if self.path == "/api/c1/chat":
                return self._json(api_chat(body))
            if self.path == "/api/c1/undo":
                return self._json(api_undo(body))
            if self.path == "/api/c1/redo":
                return self._json(api_undo(body, redo=True))
            self._json({"error": "없는 주소"}, 404)
        except (ValueError, KeyError, TypeError) as e:
            self._json({"error": str(e)[:300]}, 400)
        except ConnectionError as e:
            self._json({"error": str(e)}, 503)
        except Exception as e:  # noqa: BLE001
            self._json({"error": repr(e)[:300]}, 500)

    def translate_path(self, path):
        parts = urllib.parse.unquote(urllib.parse.urlparse(path).path).lstrip("/").split("/")
        if parts[0] == "assets" and len(parts) == 2 and parts[1] in REPO_JSON:
            return os.path.join(REPO_ASSETS, parts[1])
        root = ROOTS.get(parts[0])
        if root is None:
            return os.path.join(HERE, "__none__")
        full = os.path.normpath(os.path.join(root, *parts[1:]))
        if not full.startswith(os.path.normpath(root)):  # 폴더 밖 금지
            return os.path.join(HERE, "__none__")
        return full

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path.startswith("/api/"):
            q = urllib.parse.parse_qs(u.query)
            try:
                if u.path == "/api/health":
                    return self._json({'service':'Cafe-Preset viewer','pid':os.getpid(),
                                       'source':STARTED_SOURCE})
                if u.path == "/api/c1/objects":
                    return self._json(api_objects(q["scene"][0], q.get("style", [None])[0]))
                if u.path == "/api/c1/view":
                    return self._json(api_view(q["scene"][0], q.get("style", [None])[0]))
                if u.path == "/api/c1/drawings":
                    return self._drawing(q["scene"][0], q.get("style", [None])[0], q.get("format", ["pdf"])[0])
                if u.path == "/api/c1/capabilities":
                    import capabilities
                    return self._json(capabilities.catalog())
                if u.path == "/api/law":
                    return self._json(api_law(q.get("q", [""])[0]))
                return self._json({"error": "없는 주소"}, 404)
            except Exception as e:  # noqa: BLE001
                return self._json({"error": repr(e)[:300]}, 500)
        if self.path in ("/", ""):
            self.send_response(302)
            self.send_header("Location", "/viewer/")
            self.end_headers()
            return
        super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print(f"http://127.0.0.1:{port}/viewer/")
    http.server.ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
