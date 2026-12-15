"""LVIS 에어컨·환기구 사진을 부착물 학습 묶음(m3_fixtures_lvis_v1)으로 바꾼다.

고른 사진 목록은 원본/LVIS/av_picked.json (사용자가 직접 보고 에어컨 11장을 뺌), 박스는 LVIS 주석(lvis_av.json).
실행 (데이터/비전음향 폴더에서, numpy·PIL 이 있는 파이썬):
  ..\\..\\.venv-seg\\Scripts\\python -I 스크립트/make_m3_fixtures_lvis.py
결과: 변환/m3_fixtures_lvis_v1/ (labels_*.jsonl, *.jsonl, 선별.csv, 출처.csv, 요약.md), 사진은 변환/fixtures_lvis/images/
규칙
- 이 사진에서 묻는 것은 에어컨(aircon)·환기구(vent) 중 LVIS 박스가 있는 종류만 (`labeled_fixtures`). 다른 부착물은 묻지 않는다.
- 사진에 있는 해당 종류의 LVIS 박스는 전부 쓴다 (1차 고를 때 걸러낸 박스도 포함). 좌표는 0~1000.
- LVIS 는 사진마다 모든 물체에 박스를 달지는 않아서 박스가 빠진 에어컨·환기구가 있을 수 있다 (한계).
- 검증은 사진 이름으로 정한 약 10%.
"""
import collections
import csv
import hashlib
import importlib.util
import json
import pathlib
import shutil
import sys

HERE = pathlib.Path(__file__).resolve()
ROOT = HERE.parents[1]
LVIS = ROOT / "원본" / "LVIS"
IMAGES = ROOT / "변환" / "fixtures_lvis" / "images"
OUT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "변환" / "m3_fixtures_lvis_v1"
VALID_PERCENT = 10
# 사용자가 직접 보고 뺀 에어컨 (한국에서는 거의 볼 수 없는 창문·벽 관통형, 2026-12-03)
EXCLUDE_AIRCON = {165410, 192327, 479936, 499525, 516175, 516906, 87363, 174964, 232088, 233825, 27620}
# 사용자가 비상업(NC)·변경금지(ND) 라이선스까지 쓰기로 함(2026-12-03). 사용·공개 조건 확인 필요
EXCLUDE_WEB = set()  # 웹 사진 중 사용자가 뺀 번호(예: "W120")
EXCLUDE_NC = set()  # 확인 페이지(에어컨_환기구_후보_비상업.html)에서 사용자가 뺀 LVIS 사진 번호(image_id)
NC_LICENSES = {1, 2, 3, 6}
LICENSE = {1: "CC BY-NC-SA (비상업)", 2: "CC BY-NC (비상업)", 3: "CC BY-NC-ND (비상업·변경금지)", 4: "CC BY", 5: "CC BY-SA",
           6: "CC BY-ND (변경금지)", 7: "제한 없음(공개)", 8: "미국 정부 저작물"}


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE.with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vl = load("vl_eval")  # 질문 문장은 평가와 같은 것


def split_of(name):
    return "valid" if int(hashlib.sha1(name.encode()).hexdigest(), 16) % 100 < VALID_PERCENT else "train"


def box1000(bbox, w, h):
    x, y, bw, bh = bbox
    clip = lambda v: max(0, min(1000, round(v)))
    return [clip(x / w * 1000), clip(y / h * 1000), clip((x + bw) / w * 1000), clip((y + bh) / h * 1000)]


def build():
    picked = json.loads((LVIS / "av_picked.json").read_text(encoding="utf-8"))
    rows = json.loads((LVIS / "lvis_av.json").read_text(encoding="utf-8"))
    index = {i["file"]: i for i in json.loads((LVIS / "images_av.json").read_text(encoding="utf-8"))}
    folder = {f: "images_av" for f in index}
    nc_json = LVIS / "av_picked_nc.json"
    if nc_json.exists():
        picked = picked + [{"cat": p["cat"], "file": p["file"]} for p in json.loads(nc_json.read_text(encoding="utf-8"))]
        for i in json.loads((LVIS / "images_nc.json").read_text(encoding="utf-8")):
            index[i["file"]] = i
            folder[i["file"]] = "images_nc"
    by_image = collections.defaultdict(list)
    for r in rows:
        by_image[(r["split"], r["image_id"])].append(r)
    IMAGES.mkdir(parents=True, exist_ok=True)
    # 사용자가 검수 페이지(에어컨_환기구_검수.html)에서 받은 CSV: '제외'로 정한 사진(파일 이름)을 뺀다
    dropped = set()
    for review in (LVIS / "검수결과_에어컨_환기구.csv", LVIS / "검수결과_에어컨_환기구_2.csv", LVIS / "검수결과_에어컨_환기구_3.csv"):
        if review.exists():
            with open(review, encoding="utf-8-sig") as f:
                dropped |= {r["파일"] for r in csv.DictReader(f) if r["결정"].strip() == "제외"}
    items, kept = [], set()
    for p in picked:
        meta = index[p["file"]]
        split_name, image_id = p["file"].rsplit(".", 1)[0].split("_")[1:]
        image_id = int(image_id)
        if p["cat"] == "aircon" and image_id in EXCLUDE_AIRCON:
            continue
        if p["file"] in dropped:
            continue
        if folder[p["file"]] == "images_nc" and image_id in EXCLUDE_NC:
            continue
        if (split_name, image_id) in kept:  # 같은 사진이 두 번 뽑히면 한 번만
            continue
        kept.add((split_name, image_id))
        # 같은 사진에서 다른 종류를 '제외'로 정했으면 그 종류 박스는 쓰지 않는다
        drop_cats = {f.split("_")[0] for f in dropped if f.rsplit(".", 1)[0].split("_")[1:] == [split_name, str(image_id)]}
        anns = [a for a in by_image[(split_name, image_id)] if a["cat"] not in drop_cats]
        fixtures = [{"type": a["cat"], "box": box1000(a["bbox"], a["w"], a["h"])} for a in anns]
        labeled = sorted({a["cat"] for a in anns})
        name = f"lvis_{p['file']}"
        shutil.copy2(LVIS / folder[p["file"]] / p["file"], IMAGES / name)
        items.append({"image": f"변환/fixtures_lvis/images/{name}", "fixtures": fixtures, "labeled": labeled,
                      "split": split_of(name), "license": meta["license"], "flickr": meta["flickr"], "url": meta["url"]})
    # 웹 CC 천장 카세트형 에어컨 (Openverse, 박스는 사람이 사진을 보고 0~1000 으로 그림, 2026-12-03)
    web_json = ROOT / "원본" / "웹_CC사진" / "cassette_picked.json"
    if web_json.exists():
        for w in json.loads(web_json.read_text(encoding="utf-8")):
            if w["no"] in EXCLUDE_WEB or w["file"] in dropped:
                continue
            name = f"web_cas_{w['file']}"
            shutil.copy2(ROOT / "원본" / "웹_CC사진" / "cassette" / w["file"], IMAGES / name)
            items.append({"image": f"변환/fixtures_lvis/images/{name}",
                          "fixtures": [{"type": "aircon", "box": b} for b in w["boxes"]], "labeled": ["aircon"],
                          "split": split_of(name), "source": "web_cc",
                          "license": f"CC {w['license'].upper()} {w['version']} ({w['creator']})",
                          "flickr": w["source"], "url": w["url"]})
    return items


def records(items, split):
    labels, chats = [], []
    for n, item in enumerate(x for x in items if x["split"] == split):
        row = {"image": item["image"], "fixtures": item["fixtures"], "labeled_fixtures": item["labeled"],
               "source": item.get("source", "lvis"), "split": split}
        labels.append(row)
        chats.append({"id": f"fxl_{split}_{n:04}", "image": item["image"], "prompt": vl.prompt_for(row),
                      "answer": json.dumps({"objects": [{"label": f["type"], "bbox": f["box"]} for f in item["fixtures"]]},
                                           ensure_ascii=False)})
    return labels, chats


def main():
    items = build()
    OUT.mkdir(parents=True, exist_ok=True)
    for split in ("train", "valid"):
        labels, chats = records(items, split)
        vl.write_lines(OUT / f"labels_{split}.jsonl", labels)
        vl.write_lines(OUT / f"{split}.jsonl", chats)
    with open(OUT / "선별.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["image", "결과", "묻는 종류", "박스 수"])
        w.writerows([x["image"], x["split"], "+".join(x["labeled"]), len(x["fixtures"])] for x in items)
    with open(OUT / "출처.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["image", "라이선스", "원본 주소(Flickr)", "COCO 주소"])
        w.writerows([x["image"], LICENSE.get(x["license"], x["license"]), x["flickr"], x["url"]] for x in items)
    count = collections.Counter()
    for x in items:
        for f in x["fixtures"]:
            count[x["split"], f["type"]] += 1
    photos = collections.Counter((x["split"], k) for x in items for k in x["labeled"])
    text = ["# 부착물 학습 사진: LVIS 에어컨·환기구 (m3_fixtures_lvis_v1)", "", "만든 코드: `스크립트/make_m3_fixtures_lvis.py`", "",
            "| 분류 | train 사진 / 박스 | valid 사진 / 박스 |", "| --- | --- | --- |"]
    for kind in ("aircon", "vent"):
        text.append(f"| {kind} | {photos['train', kind]} / {count['train', kind]} | {photos['valid', kind]} / {count['valid', kind]} |")
    text += ["", f"합계 {len(items)}장. 사진은 `변환/fixtures_lvis/images/`, 라이선스·원본 주소는 `출처.csv`", "",
             "## 한계", "",
             "- 에어컨·환기구만 묻는 사진 (`labeled_fixtures`). 소방 설비와 합칠 때 형식이 같다",
             "- LVIS 는 사진마다 모든 물체에 박스를 달지 않아, 박스가 빠진 에어컨·환기구가 있을 수 있음",
             "- 대부분 가정집·호텔·주방 사진이라 카페 성능을 말해 주지 않음. 천장 카세트형 에어컨이 환기구로 달린 것, 주방 후드가 환기구로 달린 것이 섞여 있을 수 있음",
             "- 사용자가 직접 보고 한국에서 보기 어려운 창문형 에어컨 11장을 뺌",
             "- 라이선스: 영리 이용 가능한 것(CC BY, CC BY-SA, 제한 없음, 미국 정부)에 더해 **비상업(NC)·변경금지(ND) 사진을 포함**(사용자 결정 12.03). `출처.csv` 에 라이선스 표시. 사용·공개 조건 확인 필요(영리 서비스·모델 공개 전 NC 사진 제외 가능해야 함, `EXCLUDE_NC`/라이선스 열로 걸러냄)",
             "- 출처 표기 필요",
             "- 천장 카세트형 에어컨은 LVIS 에 거의 없어 웹 CC 사진(Openverse, 대부분 LG전자 홍보 사진·제조사 설치 사진, by/by-sa) 11장을 더함. 박스는 사람이 눈으로 그림(`원본/웹_CC사진/cassette_picked.json`), 정밀도 낮음. 같은 촬영 사진이 여러 장일 수 있음",
             "- 평가 사진과 비슷한지는 검사하지 않음", ""]
    (OUT / "요약.md").write_text("\n".join(text), encoding="utf-8")
    return items, "\n".join(text)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(main()[1])
