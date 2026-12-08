"""M6(해찬) 조건 이미지 뽑기: 시점마다 photo · depth · edge PNG(768) + 카메라 json.
CPU 그래픽(SwiftShader)만 씀, 4060 안 씀. serve.py(127.0.0.1:8765)가 떠 있어야 함.
쓰기: python m6_capture.py [출력 폴더]   기본 D:/cafe-preset/share/to_haechan/m6
"""
import base64
import json
import os
import re
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image
import io

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
OUT = sys.argv[1] if len(sys.argv) > 1 else "D:/cafe-preset/share/to_haechan/m6"
SIZE = 768
# (장면, 스타일, 뷰 번호) 뷰: 2 입구에서, 3 카운터 앞, 4 가운데에서 안쪽, 5 안쪽에서 입구
SHOTS = [
    ("synth_01096", "vintage_industrial", 2), ("synth_01096", "vintage_industrial", 4),
    ("synth_01096", "white_minimal", 2), ("synth_01096", "white_minimal", 4),
    ("synth_01096", "modern", 2), ("synth_01096", "modern", 4),
    ("synth_01069", "vintage_industrial", 2), ("synth_01069", "vintage_industrial", 3),
]


def shot(scene, style, view):
    url = f"http://127.0.0.1:8765/viewer/?scene={scene}&style={style}&view={view}&m6={SIZE}"
    with tempfile.TemporaryDirectory() as prof:
        dom = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--use-angle=swiftshader",
                              "--enable-unsafe-swiftshader", f"--user-data-dir={prof}", "--window-size=1500,900",
                              "--virtual-time-budget=180000", "--dump-dom", url],
                             capture_output=True, text=True, encoding="utf-8", timeout=1500).stdout
    m = re.search(r'<script id="m6out" type="application/json">(.*?)</script>', dom, re.S)
    if not m:
        print("FAIL", scene, style, view, flush=True)
        return 0
    d = json.loads(m.group(1).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"))
    name = f"{scene}_{style}_v{view}"
    for k in ("photo", "edge"):
        with open(f"{OUT}/{name}_{k}.png", "wb") as f:
            f.write(base64.b64decode(d[k].split(",", 1)[1]))
    # 깊이: RGB 24비트 → 거리(m) → 1/거리를 1·99 백분위로 펴서 8비트 (가까울수록 밝게)
    rgb = np.asarray(Image.open(io.BytesIO(base64.b64decode(d["depth"].split(",", 1)[1]))).convert("RGB"), dtype=np.float64)
    t = rgb[..., 0] / 255 + rgb[..., 1] / 255 ** 2 + rgb[..., 2] / 255 ** 3
    far = d["camera"]["depth"]["encode_far_m"]
    dist = np.clip(t * far, 0.3, far)
    inv = 1 / dist
    lo, hi = np.percentile(inv, 1), np.percentile(inv, 99)
    img = np.clip((inv - lo) / (hi - lo), 0, 1)
    Image.fromarray((img * 255 + 0.5).astype(np.uint8), "L").save(f"{OUT}/{name}_depth.png")
    d["camera"]["depth"].update(white_m=round(1 / hi, 3), black_m=round(1 / lo, 3),
                                note="8비트 = (1/거리 - 1/black_m) / (1/white_m - 1/black_m), 가까울수록 밝음")
    d["camera"]["files"] = {k: f"{name}_{k}.png" for k in ("photo", "depth", "edge")}
    json.dump(d["camera"], open(f"{OUT}/{name}_camera.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("OK", name, d["camera"]["view"], flush=True)
    return 4


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    n = sum(shot(*s) for s in SHOTS)
    print("files", n)
