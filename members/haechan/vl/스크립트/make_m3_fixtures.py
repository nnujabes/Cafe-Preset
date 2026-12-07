"""fixtures_v2 에서 부착물 학습 사진을 고르고 7종 교환 형식과 Qwen 질문·답으로 바꾼다.

실행 (데이터/비전음향 폴더에서, numpy 가 있는 파이썬):
  ..\\..\\.venv-seg\\Scripts\\python -I 스크립트/make_m3_fixtures.py [--count 1000]
결과: 변환/m3_fixtures_v1/ (있으면 중단. 사진은 복사하지 않고 fixtures_v2 를 가리킨다)
  labels_train.jsonl, labels_valid.jsonl  팀 라벨 교환 형식 (+ source, split)
  train.jsonl, valid.jsonl                {"id", "image", "prompt", "answer"}. image 는 데이터/비전음향 기준
  선별.csv                                학습 가능 사진마다 어디에 갔는지와 이유
  요약.md
빼는 순서: 평가 사진 → 평가 사진과 비슷함 → 틀린 원본 라벨(WRONG_LABELS) → 짧은 변 8픽셀 미만 박스 → (학습) 검증 사진과 비슷함 → 학습 안의 비슷한 사진.
비슷함은 32×32 회색조의 상관계수다. 자르거나 뒤집은 사본, 같은 장소의 다른 구도는 찾지 못한다.
검수를 반영해 fixtures_v2 의 manifest.csv 가 바뀌면 결과 폴더 이름을 바꿔 다시 만든다.
"""
import argparse
import collections
import csv
import importlib.util
import json
import pathlib
import random
import sys

import numpy as np
from PIL import Image

HERE = pathlib.Path(__file__).resolve()
ROOT = HERE.parents[1]
FIX = ROOT / "변환" / "fixtures_v2"
OUT = ROOT / "변환" / "m3_fixtures_v1"
SEED = 47
MIN_BOX_PIXELS = 8  # 재질 ID·라벨 형식 안의 가정값
NEAR_EVAL = 0.88  # 평가 사진은 넉넉히 뺀다 (0.89~0.97 인 쌍을 눈으로 보니 모두 같은 장면)
NEAR_VALID = 0.92
NEAR_TRAIN = 0.95  # 이 아래는 다른 장면이 섞여 있었다
MIN_VALID_PER_CLASS = 30  # 검증에서 분류마다 최소한 이만큼의 사진
# 눈으로 보고 원본 라벨이 틀린 사진 (파일 이름 → 이유)
WRONG_LABELS = {"0098_jpg.rf.eb9ac5fbdfb589f0bad2274c7df35cbe.jpg": "안내판에 소화기 박스"}


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE.with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vl = load("vl_eval")  # 질문 문장은 평가와 같은 것을 쓴다


def read_boxes(path, classes, labeled):
    """YOLO 라벨 → [(분류, [x1, y1, x2, y2] 0~1000)], 원래 크기의 (w, h) 비율 목록. 평가 정답과 같은 반올림."""
    boxes, ratios = [], []
    for line in path.read_text(encoding="utf-8").split("\n"):
        if not line.strip():
            continue
        number, cx, cy, w, h = line.split()
        kind = classes[int(number)]
        if kind not in labeled:
            raise SystemExit(f"라벨을 달지 않은 분류의 박스: {path.name} {kind}")
        cx, cy, w, h = (float(v) for v in (cx, cy, w, h))
        box = [round(min(max(v, 0), 1) * 1000) for v in (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)]
        boxes.append((kind, box))
        ratios.append((w, h))
    return boxes, ratios


def thumbnail(image):
    g = np.asarray(image.convert("L").resize((32, 32), Image.BILINEAR), dtype=np.float32).ravel()
    g = g - g.mean()
    norm = np.linalg.norm(g)
    return g / norm if norm else g


def collect():
    with open(FIX / "manifest.csv", encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["use"] == "학습"]
    classes = (FIX / "classes.txt").read_text(encoding="utf-8").split()
    excluded = {line.strip() for line in (vl.OUT / "제외목록.txt").read_text(encoding="utf-8").split("\n")}
    items = []
    for r in sorted(rows, key=lambda r: r["image"]):
        relative = pathlib.PurePosixPath(r["image"])
        label = FIX / relative.parent.parent / "labels" / (relative.stem + ".txt")
        labeled = [k for k in vl.FIXTURES if k in r["labeled_classes"].split()]
        boxes, ratios = read_boxes(label, classes, labeled)
        found = collections.Counter(k for k, _ in boxes)
        if any(found[k] != int(r[k]) for k in classes):
            raise SystemExit(f"manifest 와 라벨 파일의 박스 수가 다름: {r['image']}")
        with Image.open(FIX / relative) as image:
            if image.getexif().get(274, 1) not in (1, None):
                raise SystemExit(f"회전 정보가 남은 사진: {r['image']}")
            width, height = image.size
            vector = thumbnail(image)
        short = min(min(w * width, h * height) for w, h in ratios)
        broken = any(not (b[0] < b[2] and b[1] < b[3]) for _, b in boxes)
        items.append({"image": f"변환/fixtures_v2/{relative}", "dataset": r["dataset"], "split": r["split"],
                      "labeled": labeled, "boxes": boxes, "kinds": set(found), "short": short,
                      "broken": broken, "vector": vector})
    missing = [i for i in excluded if i.startswith("변환/fixtures_v2/") and i not in {x["image"] for x in items}]
    if missing:
        raise SystemExit(f"평가 사진이 학습 가능 목록에 없음: {missing[:3]}")
    for item in items:
        item["eval"] = item["image"] in excluded
    return items


def choose(items, count):
    """items 에 result(train/valid/제외)와 reason 을 적는다."""
    vectors = np.stack([x["vector"] for x in items])
    similar = vectors @ vectors.T

    def drop(item, reason):
        item["result"], item["reason"] = "제외", reason

    def near(n, group, limit):
        return any(similar[n, m] >= limit for m in group)

    evaluation = [n for n, x in enumerate(items) if x["eval"]]
    valid, pool = [], []
    for n, item in enumerate(items):
        if item["eval"]:
            drop(item, "평가 사진")
        elif near(n, evaluation, NEAR_EVAL):
            drop(item, "평가 사진과 비슷함")
        elif pathlib.PurePosixPath(item["image"]).name in WRONG_LABELS:
            drop(item, "틀린 원본 라벨")
        elif item["broken"]:
            drop(item, "넓이가 0인 박스")
        elif item["short"] < MIN_BOX_PIXELS:
            drop(item, "너무 작은 박스")
        elif item["split"] == "train":
            pool.append(n)
        else:
            valid.append(n)

    rng = random.Random(SEED)
    rng.shuffle(valid)
    kept_valid = []
    for n in valid:
        if near(n, kept_valid, NEAR_TRAIN):
            drop(items[n], "검증 안의 비슷한 사진")
        else:
            items[n]["result"], items[n]["reason"] = "valid", ""
            kept_valid.append(n)

    rng.shuffle(pool)
    unique = []
    for n in pool:
        if near(n, kept_valid, NEAR_VALID):
            drop(items[n], "검증 사진과 비슷함")
        elif near(n, unique, NEAR_TRAIN):
            drop(items[n], "학습 안의 비슷한 사진")
        else:
            unique.append(n)

    # 지금까지 가장 적게 뽑힌 분류가 든 사진부터 하나씩
    queues = {k: [n for n in unique if k in items[n]["kinds"]] for k in vl.FIXTURES}
    taken, have = set(), collections.Counter()
    while len(taken) < count:
        open_kinds = []
        for kind, queue in queues.items():
            while queue and queue[-1] in taken:
                queue.pop()
            if queue:
                open_kinds.append(kind)
        if not open_kinds:
            break
        kind = min(open_kinds, key=lambda k: have[k])
        n = queues[kind].pop()
        taken.add(n)
        have.update(items[n]["kinds"])
    for n in unique:
        if n in taken:
            items[n]["result"], items[n]["reason"] = "train", ""
        else:
            drop(items[n], "목표 장수를 채우고 남음")

    # 원래 검증 분할에는 소화기·비상구 표시가 거의 없다(평가에 쓰임). 남은 사진 중 train 과 덜 비슷한 것으로 채운다
    in_valid = collections.Counter(k for n in kept_valid for k in items[n]["kinds"])
    chosen_train = sorted(taken)
    for kind in vl.FIXTURES:
        for n in unique:
            if in_valid[kind] >= MIN_VALID_PER_CLASS:
                break
            if (kind in items[n]["kinds"] and items[n]["result"] == "제외"
                    and not near(n, chosen_train, NEAR_VALID) and not near(n, kept_valid, NEAR_TRAIN)):
                items[n]["result"], items[n]["reason"] = "valid", "남은 학습 분할에서 보충"
                kept_valid.append(n)
                in_valid.update(items[n]["kinds"])


def records(items, split):
    labels, chats = [], []
    for n, item in enumerate(x for x in items if x["result"] == split):
        boxes = sorted(item["boxes"], key=lambda b: (b[1][1], b[1][0], b[0]))
        row = {"image": item["image"], "fixtures": [{"type": k, "box": b} for k, b in boxes],
               "labeled_fixtures": item["labeled"], "source": item["dataset"], "split": split}
        answer = {"objects": [{"label": k, "bbox": b} for k, b in boxes]}
        labels.append(row)
        chats.append({"id": f"fx_{split}_{n:04}", "image": item["image"], "prompt": vl.prompt_for(row),
                      "answer": json.dumps(answer, ensure_ascii=False)})
    return labels, chats


def summary(items, count):
    text = ["# 부착물 학습 사진 (m3_fixtures_v1)", "",
            f"만든 코드: `스크립트/make_m3_fixtures.py --count {count}` (seed {SEED})", "",
            "## 어디로 갔나", "", "| 결과 | 이유 | 사진 |", "| --- | --- | --- |"]
    table = collections.Counter((x["result"], x["reason"]) for x in items)
    text += [f"| {r} | {why or '–'} | {n} |" for (r, why), n in sorted(table.items())]
    text += [f"| 합계 | | {len(items)} |", "", "## 분류별 (사진 / 박스)", "",
             "| 분류 | train | valid |", "| --- | --- | --- |"]
    for kind in vl.FIXTURES:
        cells = []
        for split in ("train", "valid"):
            chosen = [x for x in items if x["result"] == split]
            cells.append(f"{sum(kind in x['kinds'] for x in chosen)} / "
                         f"{sum(k == kind for x in chosen for k, _ in x['boxes'])}")
        text.append(f"| {kind} | {cells[0]} | {cells[1]} |")
    text += ["", "## 출처별 사진", "", "| 출처 | train | valid |", "| --- | --- | --- |"]
    for source in sorted({x["dataset"] for x in items}):
        n = collections.Counter(x["result"] for x in items if x["dataset"] == source)
        text.append(f"| {source} | {n['train']} | {n['valid']} |")
    text += ["", "## 한계", "",
             "- 스피커·에어컨·환기구는 0장. 합성·촬영 사진에서 채워야 함",
             "- `labeled_fixtures` 안의 분류만 질문함 (UMD 는 sprinkler 만). 그 분류 안의 라벨 누락은 확인하지 않음",
             "- 원본 라벨은 전부 확인하지 않음. 표본에서 틀린 것을 본 사진만 `WRONG_LABELS` 로 뺌",
             "- 검증 사진 중 `남은 학습 분할에서 보충` 은 원래 train 분할에서 온 것",
             "- 비슷한 사진 검사는 32×32 상관계수라 자른 사본, 같은 장소의 다른 구도는 남을 수 있음",
             "- 공개 데이터라 매장 사진의 성능을 말해 주지 않음", ""]
    return "\n".join(text)


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="부착물 학습 사진 선별·변환")
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--name", default="m3_fixtures_v1", help="결과 폴더 이름 (변환/ 아래). 이미 있으면 멈춤")
    args = parser.parse_args(argv)
    global OUT
    OUT = ROOT / "변환" / args.name
    if OUT.exists():
        raise SystemExit(f"이미 있음: {OUT}")
    items = collect()
    choose(items, args.count)
    OUT.mkdir(parents=True)
    for split in ("train", "valid"):
        labels, chats = records(items, split)
        vl.write_lines(OUT / f"labels_{split}.jsonl", labels)
        vl.write_lines(OUT / f"{split}.jsonl", chats)
    with open(OUT / "선별.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["image", "dataset", "원래 분할", "결과", "이유"])
        writer.writerows([x["image"], x["dataset"], x["split"], x["result"], x["reason"]] for x in items)
    text = summary(items, args.count)
    (OUT / "요약.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
