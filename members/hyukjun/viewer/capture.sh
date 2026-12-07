#!/usr/bin/env bash
# 보기 페이지 캡처 (화면 없는 Chrome, CPU 그래픽 SwiftShader → 4060 안 씀). serve.py가 떠 있어야 함.
# 쓰기: bash capture.sh [출력 폴더] [장면]
OUT="${1:-D:/cafe-preset/assets/captures}"
SCENE="${2:-synth_01096}"
CHROME="/c/Program Files/Google/Chrome/Application/chrome.exe"
PROF="$(mktemp -d)"
mkdir -p "$OUT"
shot() {  # 이름 주소옵션
  "$CHROME" --headless=new --disable-gpu --use-angle=swiftshader --enable-unsafe-swiftshader \
    --user-data-dir="$PROF" --window-size=1500,900 --virtual-time-budget=60000 --hide-scrollbars \
    --screenshot="$(cygpath -w "$OUT/$1.png")" "http://127.0.0.1:8765/viewer/?scene=$SCENE&$2" >/dev/null 2>&1
  echo "$OUT/$1.png"
}
for st in spec white_minimal vintage_industrial modern; do
  shot "${SCENE}_${st}_top" "style=$st"
  shot "${SCENE}_${st}_eye" "style=$st&view=2"
done
for m in brighter cozier premium; do
  shot "${SCENE}_white_minimal+${m}_eye" "style=white_minimal&mods=$m&view=2"
done
rm -rf "$PROF"
