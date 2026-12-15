"""M3 VL 답 → 공간 JSON (3D 위치·재질 투표). GPU 를 쓰지 않는다.

입력 (공간 스키마 6장 "VL에 주는 파일", 매장 하나. 혁준 vl2_space.py(#89) 가 만드는 폴더 그대로):
  <키프레임 폴더>/transforms.json   conf_threshold(없으면 3.0), keyframes[] (image, original, orig_width, orig_height,
                                    width, height, scale, crop_x, crop_y, walls(많이 보인 순), valid_ratio …)
  <키프레임 폴더>/<ID>_0000.jpg / _orig.jpg  키프레임(원본을 scale 로 줄이고 (crop_x, crop_y) 에서 width×height 자름) / 원본
  <키프레임 폴더>/<ID>_0000.npy      점 지도 (키프레임 크기 × 3, float16, 공간 JSON 좌표 m, 못 믿는 화소 NaN)
  <키프레임 폴더>/<ID>_0000_conf.npy 점 신뢰도 (MASt3R 값 1 이상). conf ≤ conf_threshold 인 화소는 버림 (#89 와 같게)
  <키프레임 폴더>/<ID>_space.json    VL 전 공간 JSON (surfaces 값·walls[].material 은 null, fixtures 는 빈 목록)
  답 파일 (vl_run.py 형식, 한 줄 {"id", "output"}). id 는 "<키프레임 이름(확장자 뺌)>_m" (재질 질문) /
  "_f" (부착물 질문). requests 명령이 같은 id 로 질문 파일을 만든다.

출력:
  VL 결과 (음향VL 스키마 ④ vl_result) 와, 그것을 합친 공간 JSON (*_source = "vl")

방법:
  - 박스 좌표: requests 는 원본(original)을 보냄 → 박스(0~1000)는 원본 기준. 원본 화소 × scale − crop = 키프레임 화소로
    바꾼 뒤 점 지도를 읽음. 키프레임 밖 부분은 잘라 내고, 다 나가면 그 박스는 버림. original 이 없으면 키프레임 기준.
  - 부착물: 박스 가운데 절반 안의 점 지도 값의 중앙값 = 3D 위치. 같은 종류끼리 가까운 것(MERGE_M)을
    여러 장에서 묶고, 서로 다른 사진 MIN_VIEWS 장 이상에서 나온 것만 남김 (한 장에만 나온 것은 헛잡음으로 봄).
    visible = 점 지도에 그 위치 근처(SEE_M) 점이 있는 키프레임 수, conf = views ÷ visible.
  - 바닥·천장: 그 면이 보인 키프레임(점 지도의 SURF_SHARE 이상이 바닥 높이·천장 높이)에서 낸 답으로 투표.
    conf = 이긴 재질로 답한 사진 수 ÷ 그 면이 보인 사진 수. null 답은 표를 주지 않음.
  - 벽: 키프레임마다 점 지도로 화면에서 가장 넓게 보인 벽(열림 부분 뺌)을 찾고, 그 사진의 벽 답을 그 벽에 투표.
    그 벽이 화면의 SURF_SHARE 보다 작게 보이면 투표 안 함. transforms 의 walls 가 있으면 그 안에서만 고름.
    면·벽 비율은 키프레임(점 지도) 기준인데 답은 원본을 보고 낸 것: 원본이 좌우로 조금 더 넓어 키프레임 밖 벽을 보고
    답했을 수 있음. 가장 넓은 벽은 보통 키프레임 안에도 크게 있어 그대로 씀 (실제 매장에서 어긋나면 crop 비율을 봄).

실행 순서 (GPU 는 2번만):
  1. python -I vl_to_space.py requests <키프레임 폴더> --out requests.jsonl
  2. vl_run.py 로 답 받기 (질문 파일만 바꿔서)
  3. python vl_to_space.py merge <키프레임 폴더> <답.jsonl> --vl vl_result.json --space-out space.json [--space VL전.json]
     (--space 를 안 주면 <키프레임 폴더>/<store_id>_space.json)
  4. python docs/schemas/space/tools/validate_space.py space.json
"""
import argparse
import collections
import copy
import json
import math
import pathlib
import sys

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from vl_eval import FIXTURES, MATERIALS, loosen, norm, parse_answer, prompt_for  # noqa: E402

MERGE_M = {"sprinkler": 0.5, "detector": 0.5, "speaker": 0.6, "extinguisher": 0.8, "exit_sign": 0.8,
           "aircon": 1.0, "vent": 0.8}  # 같은 물체로 묶는 거리
MIN_VIEWS = 2       # 서로 다른 사진 몇 장에서 나와야 남기나
OUT_M = 0.5        # 방 밖으로 이만큼 넘게 나간 부착물은 뺌 (임시 값)
IN_WALL_M = 0.05   # 방 밖으로 조금 나간 부착물을 벽에서 이만큼 안쪽에 둠 (임시 값)
NO_SINGLE = ("vent",)  # 1장에서만 본 것은 남기지 않는 종류. 12.10 매장 7곳: 1장 환기구 31개 중 28개가 헛잡음 (레일·천장 경계·점검구)
NO_POINTS_CONF = 0.5  # 면이 점 지도에 안 보여 VL 답 전체로 투표할 때 conf 에 곱함
SEE_M = 0.3         # 이 거리 안에 점이 있으면 그 키프레임에서 "보였다"
SURF_SHARE = 0.05   # 화면의 이만큼 이상이면 그 면·벽이 보였다
WALL_M = 0.15       # 벽 선분에서 이 거리 안의 점 = 그 벽
FLOOR_Z = 0.1       # 바닥 높이 ± 이 값 = 바닥 점, 천장도 같은 폭
CONF_THRESHOLD = 3.0  # transforms.json 에 conf_threshold 가 없을 때. 신뢰도 ≤ 이 값이면 버림 (#89 vl2_prep 과 같음)


def read_lines(path):
    return [json.loads(l) for l in pathlib.Path(path).read_text(encoding="utf-8-sig").split("\n") if l.strip()]


def write_json(path, data):
    pathlib.Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


# ---------- 키프레임 읽기 ----------

def load_frames(folder):
    """transforms.json 과 점 지도. 반환: [{"name", "walls", "points": (H, W, 3) float32, NaN = 못 믿음}]"""
    folder = pathlib.Path(folder)
    meta = json.loads((folder / "transforms.json").read_text(encoding="utf-8"))
    threshold = meta.get("conf_threshold", CONF_THRESHOLD)
    frames = []
    for k in meta["keyframes"]:
        stem = pathlib.Path(k["image"]).stem
        npy = folder / f"{stem}.npy"
        if not npy.is_file():
            raise SystemExit(f"점 지도가 없음: {npy} (공간 스키마 6장, 혁준 2단계 파일)")
        pts = np.load(npy).astype(np.float32)
        conf_path = folder / f"{stem}_conf.npy"
        if conf_path.is_file():
            pts[np.load(conf_path) <= threshold] = np.nan
        # 답의 박스가 원본 기준이면 키프레임으로 바꿀 값 (requests 가 원본을 보낼 때와 같은 조건)
        orig = None
        if k.get("original"):
            if not (k.get("orig_width") and k.get("orig_height")):
                raise SystemExit(f"{k['image']}: original 이 있는데 orig_width/orig_height 가 없음 (박스를 키프레임으로 못 바꿈)")
            orig = (k["orig_width"], k["orig_height"], k.get("scale", 1.0), k.get("crop_x", 0.0), k.get("crop_y", 0.0))
        frames.append({"name": stem, "walls": k.get("walls"), "points": pts, "orig": orig})
    return meta.get("store_id"), frames


def to_keyframe(box, frame):
    """원본 기준 박스(0~1000) → 키프레임 기준(0~1000). 키프레임 밖은 잘라 냄, 다 나가면 None. 원본이 없으면 그대로."""
    if frame["orig"] is None:
        return box
    ow, oh, s, cx, cy = frame["orig"]
    h, w = frame["points"].shape[:2]
    x1, x2 = (v / 1000 * ow * s - cx for v in (box[0], box[2]))
    y1, y2 = (v / 1000 * oh * s - cy for v in (box[1], box[3]))
    x1, x2 = max(min(x1, x2), 0), min(max(x1, x2), w)
    y1, y2 = max(min(y1, y2), 0), min(max(y1, y2), h)
    if x2 <= x1 or y2 <= y1:
        return None
    return [x1 / w * 1000, y1 / h * 1000, x2 / w * 1000, y2 / h * 1000]


def requests(folder):
    """키프레임마다 재질 질문(_m)과 부착물 질문(_f). 원본 프레임이 있으면 그것을 보냄(박스는 0~1000 상대값이라 같음)."""
    folder = pathlib.Path(folder)
    meta = json.loads((folder / "transforms.json").read_text(encoding="utf-8"))
    out = []
    for k in meta["keyframes"]:
        stem = pathlib.Path(k["image"]).stem
        image = (folder / (k.get("original") or k["image"])).as_posix()
        m = {surface: None for surface in ("floor", "wall", "ceiling")}
        m["labeled_fixtures"] = []
        out.append({"id": f"{stem}_m", "image": image, "prompt": prompt_for(m)})
        out.append({"id": f"{stem}_f", "image": image, "prompt": prompt_for({"labeled_fixtures": FIXTURES})})
    return out


# ---------- 답 읽기 ----------

def read_answers(path):
    """반환: {키프레임 이름: {"materials": {floor, wall, ceiling}, "boxes": [(종류, [x1,y1,x2,y2])]}}"""
    found = collections.defaultdict(lambda: {"materials": {}, "boxes": []})
    for row in read_lines(path):
        rid = row["id"]
        stem, kind = (rid[:-2], rid[-1]) if rid[-2:] in ("_m", "_f") else (rid, "mf")
        parsed = parse_answer(row.get("output"))
        if parsed is None:
            continue
        value, boxes = parsed
        if "m" in kind:
            for surface, names in MATERIALS.items():
                got = norm(loosen(value.get(surface)))
                if got in names or got == "other":
                    found[stem]["materials"][surface] = got
        if "f" in kind:
            found[stem]["boxes"] += [(t, b) for t, b in boxes if t in FIXTURES]
    return dict(found)


# ---------- 부착물 ----------

def box_point(points, box):
    """박스 가운데 절반 안의 점 중앙값. 점이 없으면 None."""
    h, w, _ = points.shape
    x1, y1, x2, y2 = (min(max(v, 0), 1000) / 1000 for v in box)
    cx, cy, hw, hh = (x1 + x2) / 2, (y1 + y2) / 2, max((x2 - x1) / 4, 0.5 / w), max((y2 - y1) / 4, 0.5 / h)
    c0, c1 = int((cx - hw) * w), int(math.ceil((cx + hw) * w))
    r0, r1 = int((cy - hh) * h), int(math.ceil((cy + hh) * h))
    patch = points[max(r0, 0):min(r1, h), max(c0, 0):min(c1, w)].reshape(-1, 3)
    patch = patch[~np.isnan(patch).any(axis=1)]
    return None if len(patch) == 0 else np.median(patch, axis=0)


def seen_in(points, pos, radius=SEE_M):
    p = points.reshape(-1, 3)
    p = p[~np.isnan(p).any(axis=1)]
    return bool(len(p)) and bool((np.linalg.norm(p - pos, axis=1) <= radius).any())


def fixtures(frames, answers, ceiling_h, min_views=MIN_VIEWS, keep_single=True):
    """사진마다 박스를 3D 로 옮기고 같은 물체를 묶는다. 반환: (VL 결과 fixtures, 버린 것 수)
    keep_single (기본 켜짐): 1장에서만 본 것도 버리지 않고 views=1 로 남김. 스키마가 conf = views ÷ visible 이라 conf 를 따로 깎지 못함 →
    visible 을 최소 2로 셈 (conf ≤ 0.5, 2장 이상과 구분됨). NO_SINGLE 종류(환기구)는 켜져 있어도 1장짜리를 버림"""
    hits = []  # (종류, 키프레임 번호, 위치)
    for i, f in enumerate(frames):
        for kind, box in answers.get(f["name"], {}).get("boxes", []):
            box = to_keyframe(box, f)
            pos = None if box is None else box_point(f["points"], box)
            if pos is not None:
                hits.append((kind, i, pos))
    groups = []  # 같은 종류, 가까운 것끼리 (평균 위치와 비교해 붙임)
    for kind, i, pos in hits:
        near = [g for g in groups if g["type"] == kind and np.linalg.norm(g["mean"] - pos) <= MERGE_M[kind]]
        if near:
            g = min(near, key=lambda g: np.linalg.norm(g["mean"] - pos))
            g["hits"].append((i, pos))
            g["mean"] = np.mean([p for _, p in g["hits"]], axis=0)
        else:
            groups.append({"type": kind, "hits": [(i, pos)], "mean": pos})
    out, dropped, count = [], 0, collections.Counter()
    for g in sorted(groups, key=lambda g: (FIXTURES.index(g["type"]), -len(g["hits"]))):
        views = len({i for i, _ in g["hits"]})
        single = views < min_views
        if single and not (keep_single and views == 1 and g["type"] not in NO_SINGLE):
            dropped += 1
            continue
        pos = np.median([p for _, p in g["hits"]], axis=0)
        pos[2] = min(float(pos[2]), ceiling_h)
        visible = max(views, sum(seen_in(f["points"], pos) for f in frames), MIN_VIEWS if single else 0)
        n = count[g["type"]]
        count[g["type"]] += 1
        out.append({"id": f"{g['type']}_{n}", "type": g["type"], "pos": [round(float(v), 2) for v in pos],
                    "conf": round(views / visible, 2), "views": views, "visible": visible})
    return out, dropped


# ---------- 재질 투표 ----------

def share(points, mask_fn):
    p = points.reshape(-1, 3)
    good = ~np.isnan(p).any(axis=1)
    return 0.0 if not good.any() else float(mask_fn(p[good]).sum()) / len(p)


def vote(answers_by_frame, seen):
    """seen = 그 면이 보인 키프레임 이름들. 반환: (재질, conf)"""
    votes = collections.Counter(answers_by_frame[n] for n in seen if answers_by_frame.get(n))
    if not votes:
        return None, None
    best = max(sorted(votes), key=lambda m: votes[m])
    return best, round(votes[best] / len(seen), 2)


def wall_pixels(p, wall, openings):
    """점 p (N, 3) 중 이 벽에 붙은 점 (열림 부분 뺌)"""
    a, b = np.array(wall["p1"], float), np.array(wall["p2"], float)
    d = b - a
    length = float(np.linalg.norm(d))
    t = np.clip(((p[:, :2] - a) @ d) / (length ** 2), 0, 1)
    dist = np.linalg.norm(p[:, :2] - (a + t[:, None] * d), axis=1)
    on = (dist <= WALL_M) & (p[:, 2] > FLOOR_Z) & (p[:, 2] < wall["h"] - FLOOR_Z)
    s = t * length
    for o in openings:
        if o["wall"] == wall["id"]:  # offset = 벽 p1 에서 열림 가운데까지
            on &= ~((np.abs(s - o["offset"]) <= o["w"] / 2) & (p[:, 2] >= o["sill"]) & (p[:, 2] <= o["sill"] + o["h"]))
    return on


def materials(frames, answers, space):
    h = space["room"]["ceiling_h"]
    per = {s: {f["name"]: answers.get(f["name"], {}).get("materials", {}).get(s) for f in frames}
           for s in ("floor", "wall", "ceiling")}
    floor_seen = [f["name"] for f in frames if share(f["points"], lambda p: np.abs(p[:, 2]) <= FLOOR_Z) >= SURF_SHARE]
    ceil_seen = [f["name"] for f in frames if share(f["points"], lambda p: np.abs(p[:, 2] - h) <= FLOOR_Z) >= SURF_SHARE]
    warnings = []
    floor, floor_conf = vote(per["floor"], floor_seen)
    ceiling, ceiling_conf = vote(per["ceiling"], ceil_seen)
    # 그 면을 본 키프레임이 0장 (점 지도에 없음, 예: 어두운 노출 천장) → 답 전체로 투표, conf 는 낮춤
    for key in ("floor", "ceiling"):
        if (floor_seen if key == "floor" else ceil_seen):
            continue
        answered = [f["name"] for f in frames if per[key].get(f["name"])]
        mat, conf = vote(per[key], answered)
        if mat is not None:
            warnings.append(f"surface_no_points: {key} (답 {len(answered)}장으로 투표, conf × {NO_POINTS_CONF})")
            if key == "floor":
                floor, floor_conf = mat, round(conf * NO_POINTS_CONF, 2)
            else:
                ceiling, ceiling_conf = mat, round(conf * NO_POINTS_CONF, 2)
    wall_votes = collections.defaultdict(collections.Counter)
    for f in frames:
        answer = per["wall"][f["name"]]
        if not answer:
            continue
        allowed = set(f["walls"]) if f["walls"] else None
        p = f["points"].reshape(-1, 3)
        p = p[~np.isnan(p).any(axis=1)]
        total = f["points"].shape[0] * f["points"].shape[1]
        best, best_share = None, 0.0
        for w in space["walls"]:
            if allowed is not None and w["id"] not in allowed:
                continue
            got = float(wall_pixels(p, w, space["openings"]).sum()) / total
            if got > best_share:
                best, best_share = w["id"], got
        if best and best_share >= SURF_SHARE:
            wall_votes[best][answer] += 1
    walls = []
    for w in space["walls"]:
        v = wall_votes.get(w["id"])
        walls.append({"id": w["id"], "material": max(sorted(v), key=lambda m: v[m]) if v else None})
    return ({"floor": floor, "ceiling": ceiling, "floor_conf": floor_conf, "ceiling_conf": ceiling_conf},
            walls, {"floor_seen": len(floor_seen), "ceiling_seen": len(ceil_seen), "warnings": warnings,
                    "wall_votes": {k: dict(v) for k, v in wall_votes.items()}})


# ---------- 합치기 ----------

def run(folder, space_path, answers_path, min_views=MIN_VIEWS, keep_single=True):
    store_id, frames = load_frames(folder)
    if space_path is None:
        space_path = pathlib.Path(folder) / f"{store_id}_space.json"
    space = json.loads(pathlib.Path(space_path).read_text(encoding="utf-8"))
    if store_id and store_id != space["meta"]["store_id"]:
        raise SystemExit(f"매장이 다름: transforms {store_id}, 공간 JSON {space['meta']['store_id']}")
    answers = read_answers(answers_path)
    surfaces, walls, info = materials(frames, answers, space)
    fx, dropped = fixtures(frames, answers, space["room"]["ceiling_h"], min_views, keep_single)
    vl = {"surfaces": surfaces, "walls": walls, "fixtures": fx}
    info.update({"frames": len(frames), "answered": sum(f["name"] in answers for f in frames),
                 "fixtures_kept": len(fx), "fixtures_dropped": dropped})
    return vl, merge(space, vl), info


def into_room(fixtures_, polygon):
    """벽에 붙은 부착물은 점 지도 오차로 방 밖에 몇 cm 나가기도 함 → 벽 안쪽으로 당김 (방 밖 스피커는 C1 이 추천을 멈춤).
    OUT_M 넘게 나간 것은 문·유리 너머 다른 공간 것으로 보고 뺌."""
    from shapely.geometry import Point, Polygon
    from shapely.ops import nearest_points

    room = Polygon(polygon)
    inner = room.buffer(-IN_WALL_M)
    out = []
    for f in fixtures_:
        point = Point(f["pos"][:2])
        if room.distance(point) > OUT_M:
            continue
        if not room.contains(point):
            near = nearest_points(inner, point)[0]
            f = dict(f, pos=[round(near.x, 2), round(near.y, 2), f["pos"][2]])
        out.append(f)
    return out


def merge(space, vl):
    """VL 결과를 공간 JSON 에 넣음. 공간 담당이 같은 일을 하면 그쪽 코드를 따름."""
    out = copy.deepcopy(space)
    s = out["surfaces"]
    for key in ("floor", "ceiling", "floor_conf", "ceiling_conf"):
        s[key] = vl["surfaces"][key]
    s["floor_source"] = "vl" if s["floor"] is not None else None
    s["ceiling_source"] = "vl" if s["ceiling"] is not None else None
    by_id = {w["id"]: w["material"] for w in vl["walls"]}
    for w in out["walls"]:
        w["material"] = by_id.get(w["id"])
        w["material_source"] = "vl" if w["material"] is not None else None
    out["fixtures"] = [f for f in out["fixtures"] if f.get("source") == "user"] + [
        dict(f, source="vl") for f in into_room(vl["fixtures"], space["room"]["polygon"])]
    return out


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="VL 답 → 공간 JSON (3D 위치·재질 투표)")
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("requests", help="키프레임 폴더 → vl_run.py 질문 파일")
    r.add_argument("folder")
    r.add_argument("--out", required=True)
    m = sub.add_parser("merge", help="답 → VL 결과 + 공간 JSON")
    m.add_argument("folder")
    m.add_argument("answers")
    m.add_argument("--space", help="VL 전 공간 JSON. 없으면 <폴더>/<store_id>_space.json")
    m.add_argument("--vl", required=True, help="VL 결과(④) 저장 경로")
    m.add_argument("--space-out", required=True, help="합친 공간 JSON 저장 경로")
    m.add_argument("--min-views", type=int, default=MIN_VIEWS)
    m.add_argument("--keep-single", dest="keep_single", action="store_true", default=True,
                   help="1장에서만 본 부착물도 views=1, conf ≤ 0.5 로 남김 (기본 켜짐, 환기구는 제외)")
    m.add_argument("--no-keep-single", dest="keep_single", action="store_false", help="1장에서만 본 부착물은 버림")
    args = parser.parse_args(argv)
    if args.command == "requests":
        rows = requests(args.folder)
        pathlib.Path(args.out).write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf-8")
        print(f"질문 {len(rows)}개 → {args.out}")
        return
    vl, space, info = run(args.folder, args.space, args.answers, args.min_views, args.keep_single)
    write_json(args.vl, vl)
    write_json(args.space_out, space)
    print(json.dumps(info, ensure_ascii=False))


if __name__ == "__main__":
    main()
