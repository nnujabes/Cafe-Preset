"""C5 보기 페이지 로컬 서버 (읽기만). 쓰기: python serve.py [포트]  → http://127.0.0.1:8765/viewer/
  /viewer/*  -> 이 폴더 (코드)
  /assets/*  -> D:/cafe-preset/assets (모델·질감, 저장소에 없음). 단 REPO_JSON 은 저장소 members/hyukjun/assets 것
               (12.09: D: 의 예전 복사본을 읽어 새 키트·질감이 3D에 안 들어갔던 것)
  /final/*   -> D:/cafe-preset/final  (합성 정답 spec·layout)
12.10 C1 시제품 API (127.0.0.1 만, 쓰기는 D:/cafe-preset/assets/c1view 만):
  POST /api/c1/move     {"scene": "T1_a", "target": "table_2_0", "dx": 0.3, "dy": 0}  → C1 수정 결과 (modify.apply), 되면 장면 다시 만듦
  GET  /api/c1/objects?scene=T1_a  → A.X용 공간 줄·창 줄·물체 목록 (c1/ax_context.py)
  GET  /api/law?q=칸막이  → 조문 조각(data/M5/chunks.jsonl) 낱말 검색 (법령 검색 칸 시제품, 병수 M5 API 오기 전)
"""
import http.server
import json
import threading
import os
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ASSETS = os.path.normpath(os.path.join(HERE, "..", "assets"))
REPO_JSON = {"style_presets.json", "materials_map.json"}  # 기준은 저장소 (D: 에 복사하지 않음)
ROOTS = {"viewer": HERE, "assets": "D:/cafe-preset/assets", "final": "D:/cafe-preset/final"}


sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "c1")))
sys.path.insert(0, HERE)
LOCK = threading.RLock()
AX_LOCK = threading.Lock()
AX_HISTORY = {}
CHUNKS = os.path.normpath(os.path.join(HERE, "..", "..", "..", "data", "M5", "chunks.jsonl"))


def _state(scene):
    import c1_view
    p = c1_view.STATE / f"{os.path.basename(scene)}.json"
    return p, json.loads(p.read_text(encoding="utf-8"))


def api_move(body):
    import c1_view
    import modify
    with LOCK:
        p, st = _state(body["scene"])
        op = {"op": "move", "target": body["target"], "dx": float(body.get("dx", 0)), "dy": float(body.get("dy", 0))}
        cand = st["cand"]
        cand.setdefault("base_version", st["space"]["meta"]["version"])
        s2, c2, res = modify.apply(st["space"], cand, [op])
        if res["applied"]:
            c2["revision"] = cand.get("revision", 1) + 1
            c1_view.save(st["sid"], st["spec"], s2, c2, st["notes"])
        res["seats"] = c2["metrics"]["seats"]
        return res


def api_apply(body):
    """A.X의 안전장치 뒤 출력 → C1 → 실제 보기 장면 저장. 앱 앞단과 별개인 시제품 API."""
    import ax_bridge
    import c1_view
    import capabilities
    with LOCK:
        _, st = _state(body["scene"])
        output = ax_bridge.normalize(body["ax_output"])
        capabilities.check_output(output, st["cand"])
        result = ax_bridge.apply(st["space"], st["cand"], output)
        if result["intent"] == "modify":
            if result["changed"]:
                c1_view.save(st["sid"], st["spec"], result["space"], result["candidate"], st["notes"])
            return {"intent": "modify", "result": result["exec_result"], "context": result["context"],
                    "scene": body["scene"], "changed": result["changed"]}
        if result["intent"] == "requirements":
            scenes = []
            for cand in result["candidates"]:
                view, _ = c1_view.save(st["sid"], st["spec"], result["space"], cand, result["notes"])
                scenes.append(view["store_id"])
            return {"intent": "requirements", "scenes": scenes, "pending_fields": result["pending_fields"],
                    "notes": result["notes"], "changed": True}
        return {"intent": result["intent"], "response": result["response"], "changed": False}


def api_chat(body):
    """실제 A.X 서버에 요청. 연결이 없으면 실패를 표시하고 대체 출력을 만들지 않음."""
    import ax_bridge
    import pathlib
    client_dir = pathlib.Path(HERE).parents[1] / "yappang/ax/client"
    sys.path.insert(0, str(client_dir))
    from ax_client import AXClient
    spec_path = pathlib.Path(HERE).parents[2] / "docs/id_spec/cafepreset_id_spec.json"
    client = AXClient(os.environ.get("CAFE_AX_URL", "http://127.0.0.1:8080"), str(spec_path))
    user = body.get("text")
    if not isinstance(user, str) or not user.strip():
        raise ValueError("변경할 내용을 적어 주세요.")
    with AX_LOCK:
        with LOCK:
            _, st = _state(body["scene"])
            revision = (st["space"]["meta"]["version"], st["cand"].get("revision", 1))
            import copy
            active = body.get("style", st["cand"]["style"])
            if active not in ("white_minimal", "vintage_industrial", "modern"):
                active = st["cand"]["style"]
            prompt_cand = copy.deepcopy(st["cand"])
            prompt_cand["style"] = active
            prompt = ax_bridge.system_prompt(client, st["space"], prompt_cand, body.get("selected"))
        try:
            answer = client.ask(prompt, AX_HISTORY.get(body["scene"], []), user.strip())
        except (OSError, TimeoutError) as e:
            raise ConnectionError("A.X 모델 서버가 응답하지 않습니다. 연결 주소와 모델 실행 상태를 확인해 주세요.") from e
        with LOCK:
            _, fresh = _state(body["scene"])
            if revision != (fresh["space"]["meta"]["version"], fresh["cand"].get("revision", 1)):
                return {"changed": False, "error": "요청 중 배치가 바뀌었어요. 현재 가구를 다시 골라 말씀해 주세요."}
            output = ax_bridge.normalize(answer["final"])
            if output["intent"] == "modify":
                import re
                explicit_style = re.search(r"화이트|미니멀|빈티지|인더스트리얼|모던|white_minimal|vintage_industrial|modern", user)
                if not explicit_style:
                    for op in output["ops"]:
                        if op.get("op") == "set_style":
                            op.pop("value", None)
                    output["ops"] = [op for op in output["ops"] if op.get("op") != "set_style" or op.get("mods")]
                if active != fresh["cand"]["style"]:
                    output["ops"].insert(0, {"op": "set_style", "value": active})
                if not output["ops"]:
                    return {"changed": False, "error": "현재 스타일을 유지했어요. 요청한 변경을 명령으로 확인하지 못했어요."}
            result = api_apply({"scene": body["scene"], "ax_output": output})
        history = list(answer["history"])
        if len(history) >= 2:
            history[-2] = {"role": "user", "content": user.strip()}
            history[-1] = {"role": "assistant", "content": json.dumps(output, ensure_ascii=False)}
        AX_HISTORY[body["scene"]] = history
        return {**result, "ax_ms": answer["ms"]}


def api_objects(scene):
    import ax_context as AX
    _, st = _state(scene)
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
                if u.path == "/api/c1/objects":
                    return self._json(api_objects(q["scene"][0]))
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
