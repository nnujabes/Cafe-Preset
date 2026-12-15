"""M3 VL 기준 점수: 평가 사진 목록을 만들고, 모델 답을 채점한다. 모델은 여기서 실행하지 않는다.

실행 (데이터/비전음향 폴더에서):
  python -I 스크립트/vl_eval.py build [--fixtures 50] [--dms 40]
  python -I 스크립트/vl_eval.py score <답.jsonl> [--name 모델이름]

build → 평가/baseline_v1/
  eval.jsonl      정답 (팀 라벨 교환 형식 + id)
  requests.jsonl  모델에 보낼 것: {"id", "image", "prompt"}. image 는 데이터/비전음향 기준 경로
  제외목록.txt     평가에 쓴 사진. 학습 자료를 만들 때 반드시 뺀다
답.jsonl 은 한 줄에 {"id": ..., "output": "모델이 낸 글 그대로"}.
부착물은 fixtures_v2 의 검증 목록에서, 재질은 사람이 확인한 DMS(변환/dms_vl/labels.jsonl)에서 뽑는다.
공개 데이터 점수이므로 실제 매장 성능이 아니다.
"""
import argparse
import collections
import csv
import json
import pathlib
import random
import re
import sys

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "평가" / "baseline_v1"
FIX = ROOT / "변환" / "fixtures_v2"
DMS = ROOT / "변환" / "dms_vl"
SEED = 31
SURFACES = ("floor", "wall", "ceiling")
# 2026-12-07 팀 결정: 에폭시는 콘크리트에 합침. 예전 답·라벨의 floor_epoxy 는 채점·학습 때 floor_concrete 로 본다.
MERGE = {"floor_epoxy": "floor_concrete"}
MATERIALS = {
    "floor": ["floor_tile", "floor_decotile", "floor_wood", "floor_concrete"],
    "wall": ["wall_paint", "wall_gypsum", "wall_brick", "wall_tile", "wall_glass", "wall_wood"],
    "ceiling": ["ceiling_exposed", "ceiling_tex", "ceiling_gypsum", "ceiling_wood"],
}
FIXTURES = ["sprinkler", "detector", "extinguisher", "exit_sign", "speaker", "aircon", "vent"]
IOU = (0.5, 0.3)  # 부착물은 작아서 느슨한 기준도 같이 본다


def read_lines(path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8-sig").split("\n") if l.strip()]


def write_lines(path, rows):
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def prompt_for(row):
    """정답이 있는 항목만 묻는다. 형식 안 5장의 문장."""
    surfaces = [s for s in SURFACES if s in row]
    kinds = row.get("labeled_fixtures", FIXTURES)
    ask, parts, keys = [], [], []
    if surfaces:
        names = {"floor": "바닥", "wall": "벽", "ceiling": "천장"}
        ask.append("·".join(names[s] for s in surfaces) + " 재질")
        parts += [f"{s}: {', '.join(MATERIALS[s])}." for s in surfaces]
        parts.append("목록에 없는 재질은 other, 안 보이는 면은 null.")  # v2 (12.07): other 답 허용
        keys += surfaces
    if kinds:
        ask.append(f"부착물({', '.join(kinds)})")
        parts.append('objects 는 [{"label": 이름, "bbox": [x1, y1, x2, y2]}] 배열, 좌표는 0~1000. 없으면 빈 배열.')
        keys.append("objects")
    return f"<image>\n사진의 {'과 '.join(ask)}을 JSON으로 답해. 키: {', '.join(keys)}. " + " ".join(parts)


def fixture_rows(count, rng):
    with open(FIX / "manifest.csv", encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["split"] == "valid" and r["use"] == "학습"]
    classes = (FIX / "classes.txt").read_text(encoding="utf-8").split()
    rng.shuffle(rows)
    chosen = {}
    # 드문 분류부터 같은 몫을 먼저 채우고 남은 자리는 무작위
    present = sorted((c for c in FIXTURES if any(int(r.get(c, 0)) for r in rows)),
                     key=lambda c: sum(int(r[c]) > 0 for r in rows))
    for kind in present:
        for r in rows:
            if sum(int(x[kind]) > 0 for x in chosen.values()) >= count // len(present):
                break
            if int(r[kind]) > 0 and len(chosen) < count:
                chosen[r["image"]] = r
    for r in rows:
        if len(chosen) >= count:
            break
        chosen.setdefault(r["image"], r)
    result = []
    for image, r in sorted(chosen.items()):
        path = pathlib.PurePosixPath(image)
        label = FIX / path.parent.parent / "labels" / (path.stem + ".txt")
        labeled = [k for k in r["labeled_classes"].split() if k in FIXTURES]
        boxes = []
        for line in label.read_text(encoding="utf-8").split("\n"):
            if not line.strip():
                continue
            number, cx, cy, w, h = line.split()
            kind = classes[int(number)]
            if kind in labeled:
                cx, cy, w, h = (float(v) for v in (cx, cy, w, h))
                box = [round(min(max(v, 0), 1) * 1000) for v in (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)]
                boxes.append({"type": kind, "box": box})
        result.append({"id": f"fx_{len(result):03}", "image": f"변환/fixtures_v2/{path}",
                       "source": r["dataset"], "fixtures": boxes, "labeled_fixtures": labeled})
    return result


def dms_rows(count, rng):
    labels = DMS / "labels.jsonl"
    if not labels.is_file():
        return []
    rows = read_lines(labels)
    rng.shuffle(rows)
    seen = collections.Counter()
    chosen = []
    while rows and len(chosen) < count:  # 아직 적게 뽑힌 재질이 든 사진부터
        best = min(rows, key=lambda r: min((seen[r[s]] for s in SURFACES if r.get(s)), default=10 ** 6))
        rows.remove(best)
        chosen.append(best)
        seen.update(best[s] for s in SURFACES if best.get(s))
    return [{"id": f"dms_{n:03}", **r, "image": f"변환/dms_vl/{r['image']}", "source": "dms"}
            for n, r in enumerate(chosen)]


def build(n_fixtures, n_dms):
    rng = random.Random(SEED)
    rows = fixture_rows(n_fixtures, rng) + dms_rows(n_dms, rng)
    missing = [r["image"] for r in rows if not (ROOT / r["image"]).is_file()]
    if missing:
        raise SystemExit(f"사진이 없음: {missing[:3]}")
    OUT.mkdir(parents=True, exist_ok=True)
    write_lines(OUT / "eval.jsonl", rows)
    write_lines(OUT / "requests.jsonl",
                [{"id": r["id"], "image": r["image"], "prompt": prompt_for(r)} for r in rows])
    (OUT / "제외목록.txt").write_text("".join(r["image"] + "\n" for r in rows), encoding="utf-8")
    boxes = collections.Counter(f["type"] for r in rows for f in r.get("fixtures", []))
    materials = collections.Counter(r[s] for r in rows for s in SURFACES if r.get(s))
    print("평가 사진", len(rows), collections.Counter(r["source"] for r in rows))
    print("부착물 박스", dict(boxes))
    print("재질", dict(materials) or "없음: DMS 검수를 반영한 뒤 다시 build")
    return rows


def parse_answer(text):
    """모델이 낸 글에서 JSON 을 꺼낸다. 실패하면 None. 반환: (재질 dict, 박스 목록)"""
    if not isinstance(text, str):
        return None
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    body = fenced.group(1) if fenced else text
    starts = [i for i in (body.find("{"), body.find("[")) if i >= 0]
    if not starts:
        return None
    try:
        value, _ = json.JSONDecoder().raw_decode(body[min(starts):])
    except json.JSONDecodeError:
        return None
    if isinstance(value, list):  # 원본 모델의 기본 박스 형식
        value = {"objects": value}
    if not isinstance(value, dict):
        return None
    objects = value.get("objects", value.get("fixtures", []))
    boxes = []
    for item in objects if isinstance(objects, list) else []:
        if not isinstance(item, dict):
            continue
        kind = item.get("label", item.get("type"))
        box = item.get("bbox", item.get("bbox_2d", item.get("box")))
        if isinstance(box, list) and len(box) == 4 and all(isinstance(v, (int, float)) for v in box):
            boxes.append((str(kind).strip(), [float(v) for v in box]))  # 앞뒤 공백은 형식 흔들림으로 본다
    return value, boxes


INVALID = "형식을 풀 수 없음"


def loosen(value):
    """다른 모양으로 낸 재질 답에서 뜻이 분명한 것만 꺼낸다. 아니면 INVALID.
    {"type": 값}, {"material": 값}, [값], 참인 재질이 하나뿐인 목록, 모두 null 인 목록(안 보임)."""
    if value is None or isinstance(value, str):
        return value.strip() if value else value
    if isinstance(value, list):
        return loosen(value[0]) if len(value) == 1 else INVALID
    if not isinstance(value, dict) or not value:
        return INVALID
    if len(value) == 1 and next(iter(value)) in ("type", "material"):
        return loosen(next(iter(value.values())))
    known = {m for names in MATERIALS.values() for m in names}
    if not set(value) <= known:
        return INVALID
    picked = [k for k, v in value.items() if v is True]
    if len(picked) == 1:
        return picked[0]
    return None if all(v is None for v in value.values()) else INVALID


def iou(a, b):
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])
    if width <= 0 or height <= 0:
        return 0.0
    inter = width * height
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union


def match(truth, guess, threshold):
    """같은 분류끼리 겹침이 큰 것부터 하나씩 짝짓는다. 반환: 짝의 IoU 목록"""
    pairs = sorted(((iou(t, g), i, j) for i, t in enumerate(truth) for j, g in enumerate(guess)), reverse=True)
    used_t, used_g, found = set(), set(), []
    for value, i, j in pairs:
        if value >= threshold and i not in used_t and j not in used_g:
            used_t.add(i)
            used_g.add(j)
            found.append(value)
    return found


def norm(value):
    """합친 재질 이름을 하나로 (floor_epoxy → floor_concrete)."""
    return MERGE.get(value, value) if isinstance(value, str) else value


def score(truth_rows, answers, include_other=True):
    """include_other: 정답이 other 인 칸도 채점 (v2 질문). 예전 질문(v1)으로 낸 답은 False 로."""
    material = {s: collections.Counter() for s in SURFACES}
    boxes = {t: collections.defaultdict(collections.Counter) for t in IOU}
    overlaps = {t: [] for t in IOU}
    problems = collections.Counter()
    for row in truth_rows:
        if row["id"] not in answers:
            problems["답 없음"] += 1
        parsed = parse_answer(answers.get(row["id"]))
        if parsed is None and row["id"] in answers:
            problems["JSON 으로 읽지 못함"] += 1
        value, guessed = parsed if parsed else ({}, [])
        for surface in SURFACES:
            if surface not in row or (row[surface] == "other" and not include_other):
                continue
            material[surface]["total"] += 1
            gold = norm(row[surface])
            # 안 보임(null)이 정답이면 null 이라고 답해야 맞음. 답에 항목이 없으면 틀림
            if surface in value and norm(value[surface]) == gold:
                material[surface]["right"] += 1
            if surface in value and norm(loosen(value[surface])) == gold:
                material[surface]["loose"] += 1
        for kind in row.get("labeled_fixtures", FIXTURES if "fixtures" in row else []):
            truth = [f["box"] for f in row.get("fixtures", []) if f["type"] == kind]
            mine = [b for k, b in guessed if k == kind]
            for threshold in IOU:
                found = match(truth, mine, threshold)
                counter = boxes[threshold][kind]
                counter["truth"] += len(truth)
                counter["guess"] += len(mine)
                counter["found"] += len(found)
                overlaps[threshold] += found
    return material, boxes, overlaps, problems


def ratio(a, b):
    return f"{a / b:.1%}" if b else "–"


def report(truth_rows, material, boxes, overlaps, problems, name, include_other=True):
    text = [f"# 기준 점수: {name}", "", f"평가 사진 {len(truth_rows)}장 (공개 데이터. 실제 매장 성능이 아님)",
            "정답이 `other` 인 칸을 " + ("점수에 넣음 (v2 질문). 에폭시는 콘크리트로 합쳐서 봄" if include_other
                                   else "점수에서 뺌 (v1 질문). 에폭시는 콘크리트로 합쳐서 봄"), "",
            "| 문제 | 장수 |", "| --- | --- |"]
    text += [f"| {k} | {problems[k]} |" for k in ("답 없음", "JSON 으로 읽지 못함")]
    text += ["", "## 재질 분류 정확도", "",
             "| 면 | 맞음 / 전체 | 정확도 | 형식을 풀어서 | 가장 흔한 정답만 말할 때 |",
             "| --- | --- | --- | --- | --- |"]
    for surface, c in material.items():
        answers_ = collections.Counter(norm(r[surface]) for r in truth_rows
                                       if surface in r and (include_other or r[surface] != "other"))
        common = max(answers_.values(), default=0)
        text.append(f"| {surface} | {c['right']} / {c['total']} | {ratio(c['right'], c['total'])} | "
                    f"{c['loose']} / {c['total']} ({ratio(c['loose'], c['total'])}) | "
                    f"{ratio(common, c['total'])} |")
    text.append("\n`정확도`는 시킨 형식 그대로 답해야 맞음. `형식을 풀어서`는 다른 모양이라도 고른 재질이 분명하면 맞음.")
    for threshold in IOU:
        text += ["", f"## 부착물 (겹침 IoU {threshold} 이상이면 찾음)", "",
                 "| 분류 | 정답 | 모델 박스 | 찾음 | 놓친 비율 | 정밀도 |", "| --- | --- | --- | --- | --- | --- |"]
        total = collections.Counter()
        for kind in FIXTURES:
            c = boxes[threshold].get(kind)
            if not c or not (c["truth"] or c["guess"]):
                continue
            total.update(c)
            text.append(f"| {kind} | {c['truth']} | {c['guess']} | {c['found']} | "
                        f"{ratio(c['truth'] - c['found'], c['truth'])} | {ratio(c['found'], c['guess'])} |")
        text.append(f"| **합계** | {total['truth']} | {total['guess']} | {total['found']} | "
                    f"{ratio(total['truth'] - total['found'], total['truth'])} | {ratio(total['found'], total['guess'])} |")
        values = overlaps[threshold]
        text.append(f"\n찾은 박스의 평균 IoU: {sum(values) / len(values):.2f}" if values else "\n찾은 박스 없음")
    return "\n".join(text) + "\n"


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="VL 기준 점수")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("--fixtures", type=int, default=50)
    b.add_argument("--dms", type=int, default=40)
    s = sub.add_parser("score")
    s.add_argument("answers")
    s.add_argument("--name", default="model")
    s.add_argument("--no-other", action="store_true", help="정답이 other 인 칸을 채점에서 뺀다 (v1 질문으로 낸 답)")
    sub.add_parser("requests", help="eval.jsonl 은 그대로 두고 requests.jsonl(질문)만 지금 prompt_for 로 다시 만든다")
    args = parser.parse_args(argv)
    if args.command == "build":
        build(args.fixtures, args.dms)
        return
    if args.command == "requests":
        rows = read_lines(OUT / "eval.jsonl")
        write_lines(OUT / "requests.jsonl",
                    [{"id": r["id"], "image": r["image"], "prompt": prompt_for(r)} for r in rows])
        print("requests.jsonl", len(rows), "개 다시 만듦")
        return
    truth = read_lines(OUT / "eval.jsonl")
    rows = read_lines(pathlib.Path(args.answers))
    answers = {r["id"]: r.get("output") for r in rows}
    unknown = set(answers) - {r["id"] for r in truth}
    if unknown or len(answers) != len(rows):
        raise SystemExit(f"답 파일에 모르는 id 또는 겹친 id 가 있음: {sorted(unknown)[:3]}")
    include_other = not args.no_other
    text = report(truth, *score(truth, answers, include_other), args.name, include_other)
    safe = "".join(c for c in args.name if c.isalnum() or c in "-_.") or "model"
    target = OUT / f"점수_{safe}.md"
    target.write_text(text, encoding="utf-8")
    print(text)
    print("저장", target)


if __name__ == "__main__":
    main()
