"""사람이 확인한 DMS 재질 라벨을 학습 묶음(라벨 교환 형식 + Qwen 질문·답)으로 바꾼다.

검수 CSV 를 받으면 (데이터/비전음향 폴더에서, numpy 가 있는 파이썬):
  ..\\..\\.venv-seg\\Scripts\\python -I 스크립트/dms_vl.py apply <검수 CSV>
  ..\\..\\.venv-seg\\Scripts\\python -I 스크립트/make_m3_dms.py
결과: 변환/m3_dms_v1/ (다시 실행하면 새로 씀. 사진은 복사하지 않고 dms_vl 을 가리킨다)
  labels_train.jsonl, labels_valid.jsonl, train.jsonl, valid.jsonl, 선별.csv, 요약.md
빼는 것: 평가 사진, 평가 사진과 비슷한 사진, 물을 면이 없는 사진.
v2(2026-12-07): `other`(목록에 없는 재질)도 정답으로 묻는다(질문에 "목록에 없는 재질은 other" 추가). 라벨하지 않은 면은 묻지 않는다.
null(안 보임)은 정답으로 둔다. `floor_epoxy` 는 `floor_concrete` 로 합쳐서 만든다(팀 결정).
검증은 사진 번호로 정한 약 10% 라서, 검수를 더 해도 앞서 나눈 사진은 옮겨 가지 않는다.
"""
import collections
import csv
import hashlib
import importlib.util
import json
import pathlib
import sys

import numpy as np
from PIL import Image

HERE = pathlib.Path(__file__).resolve()
ROOT = HERE.parents[1]
LABELS = ROOT / "변환" / "dms_vl" / "labels.jsonl"
EXTRA = ROOT / "변환" / "dms_vl" / "외부_labels.jsonl"
OUT = ROOT / "변환" / "m3_dms_v1"
VALID_PERCENT = 10


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE.with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vl = load("vl_eval")  # 질문 문장은 평가와 같은 것
fx = load("make_m3_fixtures")  # 비슷한 사진 기준을 부착물과 같게


def split_of(image):
    number = int(hashlib.sha1(pathlib.PurePosixPath(image).name.encode()).hexdigest(), 16) % 100
    return "valid" if number < VALID_PERCENT else "train"


def vector(image):
    with Image.open(ROOT / image) as opened:
        return fx.thumbnail(opened)


def collect(rows, excluded):
    """rows: dms_vl/labels.jsonl 의 줄. excluded: 평가 사진 경로(데이터/비전음향 기준)."""
    evaluation = sorted(i for i in excluded if i.startswith("변환/dms_vl/"))
    others = np.stack([vector(i) for i in evaluation]) if evaluation else None
    items, seen = [], set()
    for row in rows:
        image = f"변환/dms_vl/{row['image']}"
        if image in seen:
            raise SystemExit(f"같은 사진이 두 번 나옴: {image}")
        seen.add(image)
        surfaces = {}
        for surface in vl.SURFACES:
            if surface not in row:
                continue
            value = vl.norm(row[surface])  # 에폭시 → 콘크리트 (12.07 팀 결정)
            if value is not None and value != "other" and value not in vl.MATERIALS[surface]:
                raise SystemExit(f"알 수 없는 재질: {image} {surface} {row[surface]!r}")
            surfaces[surface] = value  # other(목록에 없는 재질)도 정답으로 넣는다 (v2 질문)
        if not (ROOT / image).is_file():
            raise SystemExit(f"사진이 없음: {image}")
        if image in excluded:
            result, reason = "제외", "평가 사진"
        elif others is not None and float((others @ vector(image)).max()) >= fx.NEAR_EVAL:
            result, reason = "제외", "평가 사진과 비슷함"
        elif all(v is None for v in surfaces.values()):  # 모두 '안 보임'이거나 물을 면이 없음
            result, reason = "제외", "재질이 있는 면이 없음"
        else:
            result, reason = ("train" if "/synth_" in image else "valid" if "/real_" in image else split_of(image)), ""  # 합성은 train 만, 실제 검증용(real_)은 valid 만
        items.append({"image": image, "surfaces": surfaces, "result": result, "reason": reason})
    return items


def records(items, split):
    labels, chats = [], []
    for item in sorted((x for x in items if x["result"] == split), key=lambda x: x["image"]):
        row = {"image": item["image"], **item["surfaces"], "fixtures": [], "labeled_fixtures": [],
               "source": ("synth" if "/synth_" in item["image"] else "real_valid" if "/real_" in item["image"] else "web_cc" if "/web_" in item["image"] else "dms"),
               "split": split}
        name = pathlib.PurePosixPath(item["image"]).stem
        labels.append(row)
        chats.append({"id": f"{name}_{split}", "image": item["image"], "prompt": vl.prompt_for(row),
                      "answer": json.dumps(item["surfaces"], ensure_ascii=False)})
    return labels, chats


def summary(items):
    text = ["# 재질 학습 사진 (m3_dms_v1)", "", "만든 코드: `스크립트/make_m3_dms.py`", "",
            "## 어디로 갔나", "", "| 결과 | 이유 | 사진 |", "| --- | --- | --- |"]
    table = collections.Counter((x["result"], x["reason"]) for x in items)
    text += [f"| {r} | {why or '–'} | {n} |" for (r, why), n in sorted(table.items())]
    text += [f"| 합계 (사람이 확인한 사진) | | {len(items)} |", "", "## 재질별 사진", "",
             "| 값 | train | valid |", "| --- | --- | --- |"]
    counts = {split: collections.Counter((s, v) for x in items if x["result"] == split
                                         for s, v in x["surfaces"].items()) for split in ("train", "valid")}
    for surface in vl.SURFACES:
        for value in vl.MATERIALS[surface] + ["other", None]:
            name = value or f"{surface}: 안 보임"
            text.append(f"| {name} | {counts['train'][surface, value]} | {counts['valid'][surface, value]} |")
    text += ["", "## 한계", "",
             "- DMS 사진(라벨 CC BY-NC 4.0)이라 매장 사진의 성능을 말해 주지 않음",
             "- `web_` 로 시작하는 사진은 웹 CC 사진(Openverse, 출처·라이선스는 `변환/dms_vl/외부_출처.csv`). 쓰면 출처 표기 필요, 에폭시는 바닥만·석고 벽은 벽만 라벨",
             "- `synth_` 로 시작하는 사진은 공간 담당의 합성(3D) 사진. 검증에는 넣지 않고 train 에만 씀. 바닥·벽 라벨을 쓰고, 천장은 노출 천장(ceiling_exposed) 사진에만 라벨을 씀(12.03 추가분 147장: 벽 타일·노출 천장 겨냥, 나머지 합성은 천장 안 물음)",
             "- `real_` 로 시작하는 사진은 검증 전용 실제 사진(12.04, 웹 사진 20장은 출처·라이선스 불명이라 내부 평가용만·저장소 금지, 혁준 키프레임 S107·S105 17장은 같은 공간이라 서로 비슷함). 라벨 있는 면만 물음(`외부_출처.csv`, 스크립트 `import_real_valid.py`)",
             "- 부착물은 묻지 않음 (`labeled_fixtures` 가 빈 배열)",
             "- 비슷한 사진 검사는 평가 사진에만 함", ""]
    return "\n".join(text)


def build(labels_path=LABELS, out=OUT):
    excluded = {line.strip() for line in (vl.OUT / "제외목록.txt").read_text(encoding="utf-8").split("\n")
                if line.strip()}
    rows = vl.read_lines(labels_path)
    if labels_path == LABELS and EXTRA.is_file():  # 웹 CC 사진 (외부_labels.jsonl, 출처는 외부_출처.csv)
        rows += vl.read_lines(EXTRA)
    items = collect(rows, excluded)
    out.mkdir(parents=True, exist_ok=True)
    for split in ("train", "valid"):
        labels, chats = records(items, split)
        vl.write_lines(out / f"labels_{split}.jsonl", labels)
        vl.write_lines(out / f"{split}.jsonl", chats)
    with open(out / "선별.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["image", "결과", "이유"])
        writer.writerows([x["image"], x["result"], x["reason"]] for x in items)
    text = summary(items)
    (out / "요약.md").write_text(text, encoding="utf-8")
    return items, text


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 1:
        raise SystemExit(__doc__)
    print(build()[1])
