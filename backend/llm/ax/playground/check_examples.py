#!/usr/bin/env python3
"""플레이그라운드 예시(examples.json)가 평가셋 문장과 겹치는지 검사 (12.05).
평가셋 내용은 출력하지 않고, 예시 id와 가장 비슷한 정도(0~1)만 보여 줌.
사용: python check_examples.py  (저장소 루트 기준 data/AX4Light 아래 평가셋을 모두 찾음)"""
import difflib, glob, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "../../../.."))
norm = lambda s: re.sub(r"[\s.,!?~·'\"]", "", s)
files = sorted({os.path.realpath(f) for f in glob.glob(os.path.join(ROOT, "data/AX4Light/**/*eval*.jsonl"), recursive=True)})
ev = set()
for f in files:
    for l in open(f, encoding="utf-8"):
        try: msgs = json.loads(l).get("messages", [])
        except Exception: continue
        ev |= {norm(m["content"]) for m in msgs if m.get("role") == "user" and len(m.get("content", "")) > 3}
EX = json.load(open(os.path.join(HERE, "examples.json"), encoding="utf-8"))
TH = 0.8; bad = []
for kind, items in EX["types"].items():
    for x in items:
        n = norm(x["text"]); best = max((difflib.SequenceMatcher(None, n, e).ratio() for e in ev), default=0)
        if best >= TH: bad.append((x["id"], round(best, 2)))
        print(f'{x["id"]}\t{best:.2f}')
print(f"평가셋 파일 {len(files)}개, 문장 {len(ev)}개, 예시 {sum(len(v) for v in EX['types'].values())}개, {TH} 이상 {len(bad)}개: {bad}")
sys.exit(1 if bad else 0)
