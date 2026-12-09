"""C5 보기 페이지 로컬 서버 (읽기만). 쓰기: python serve.py [포트]  → http://127.0.0.1:8765/viewer/
  /viewer/*  -> 이 폴더 (코드)
  /assets/*  -> D:/cafe-preset/assets (모델·질감, 저장소에 없음). 단 REPO_JSON 은 저장소 members/hyukjun/assets 것
               (12.09: D: 의 예전 복사본을 읽어 새 키트·질감이 3D에 안 들어갔던 것)
  /final/*   -> D:/cafe-preset/final  (합성 정답 spec·layout)
"""
import http.server
import os
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ASSETS = os.path.normpath(os.path.join(HERE, "..", "assets"))
REPO_JSON = {"style_presets.json", "materials_map.json"}  # 기준은 저장소 (D: 에 복사하지 않음)
ROOTS = {"viewer": HERE, "assets": "D:/cafe-preset/assets", "final": "D:/cafe-preset/final"}


class H(http.server.SimpleHTTPRequestHandler):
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
