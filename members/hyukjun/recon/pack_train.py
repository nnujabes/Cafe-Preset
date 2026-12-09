"""학습 데이터 묶기 (12.07): final/train_svc/* 의 변환 결과 → SpatialLM 학습 폴더 하나
- 빼는 규칙 (final/train_svc/EXCLUDE_RULE.txt, 혁준 확정):
    합성(v11·v12·v2): score10 < 50
    ScanNet++: comp10_gt < 15 또는 tilt_deg > 5 또는 n_wall == 0
  + 공통 검사: layout이 SpatialLM Layout으로 안 읽힘, 점 < 5000, 크기 변형(×1.25)·회전 뒤 32m 칸을 넘을 수 있는 큰 장면
- 질문 문장 = 서비스 추론(inference.py detect_type all, 종류 지정 없음)과 같음: "Detect walls, doors, windows, boxes."
- train/val: 합성은 manifest split(seed%20==7 → val, 같은 번호 v12·v2는 같은 쪽), ScanNet++는 md5(id)%20==7 → val
출력 <out>/: pcd/·layout/ (복사), <name>_train.json, <name>_val.json, dataset_info.json, split.csv, pack_report.csv(장면마다 넣음/뺌·이유), summary.txt
사용: python pack_train.py <out> [--name cafe] [--src final/train_svc/synth,...] [--dry]
"""
import sys, os, csv, json, glob, hashlib, shutil, argparse
from collections import Counter
import numpy as np

SPATIALLM = os.path.expanduser("~/work/SpatialLM")
sys.path.insert(0, SPATIALLM)
import types  # noqa: E402
_pkg = types.ModuleType("spatiallm"); _pkg.__path__ = [f"{SPATIALLM}/spatiallm"]; sys.modules["spatiallm"] = _pkg  # 모델 코드(transformers) 안 불러오고 layout만
from spatiallm.layout.layout import Layout  # noqa: E402

D = "/mnt/d/cafe-preset/final/train_svc"
SRC = [f"{D}/synth", f"{D}/synth_v11", f"{D}/synth_v11_pc2", f"{D}/scannetpp"]
PROMPT = "Detect walls, doors, windows, boxes."
PT, LS, LE = "<point_cloud>", "<|layout_s|>", "<|layout_e|>"


def f(x, d=np.nan):
    try: return float(x)
    except (TypeError, ValueError): return d


def reason(r, kind):
    if kind == "spp":
        if f(r.get("comp10_gt"), 0) < 15: return f"comp10_gt {r.get('comp10_gt')} < 15"
        if f(r.get("tilt_deg"), 0) > 5: return f"tilt {r.get('tilt_deg')} > 5"
        if str(r.get("n_wall")) == "0": return "벽 0개"
    else:
        if f(r.get("score10"), 0) < 50: return f"score {r.get('score10')} < 50"
    return ""


def ply_xyz(p):
    """ASCII/바이너리 ply의 x,y,z만 (open3d 없이도 되게)"""
    try:
        import open3d as o3d
        return np.asarray(o3d.io.read_point_cloud(p).points)
    except ImportError:
        from plyfile import PlyData
        v = PlyData.read(p)["vertex"]; return np.stack([v["x"], v["y"], v["z"]], 1)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--name", default="cafe")
    ap.add_argument("--src", default=",".join(SRC)); ap.add_argument("--dry", action="store_true")
    ap.add_argument("--spp-repeat", type=int, default=3)  # 12.07 혁준: 실내 벽 늘리려고 ScanNet++ train 3번 반복 (val은 1번)
    a = ap.parse_args()
    tmpl = open(f"{SPATIALLM}/code_template.txt").read()
    rows, seen = [], set()
    for s in a.src.split(","):
        man = f"{s}/manifest.csv"
        if not os.path.exists(man): print("없음(건너뜀)", s); continue
        kind = "spp" if "scannetpp" in s else "syn"
        for r in csv.DictReader(open(man, encoding="utf-8")):
            uid = r["id"]
            if uid in seen: continue  # manifest에 같은 장면이 두 번 있으면 첫 줄
            seen.add(uid)
            if kind == "syn": split = r.get("split") or "train"
            else: split = "val" if int(hashlib.md5(uid.encode()).hexdigest(), 16) % 20 == 7 else "train"
            rows.append(dict(uid=uid, src=s, kind=kind, tag=r.get("tag", "scannetpp"), split=split, why=reason(r, kind)))
    if not a.dry:
        for d in ("pcd", "layout"): os.makedirs(f"{a.out}/{d}", exist_ok=True)
    data = {"train": [], "val": []}; nb_before = nb_after = 0
    for i, r in enumerate(rows):
        pcd, lay = f"{r['src']}/pcd/{r['uid']}.ply", f"{r['src']}/layout/{r['uid']}.txt"
        if not r["why"] and not (os.path.exists(pcd) and os.path.exists(lay)): r["why"] = "파일 없음"
        if not r["why"]:
            txt = open(lay, encoding="utf-8").read()
            try:
                L = Layout(txt); ent = L.get_entities()
                if not ent: r["why"] = "layout 비어 있음"
            except Exception as e:
                r["why"] = f"layout 못 읽음 {e}"
        if not r["why"]:
            P = ply_xyz(pcd); r["points"] = len(P)
            ext = P.max(0) - P.min(0); diag = float(np.hypot(ext[0], ext[1])) * 1.25
            r["diag125"] = round(diag, 1)
            if len(P) < 5000: r["why"] = f"점 {len(P)} < 5000"
            elif diag > 32 or ext[2] * 1.25 > 25.6: r["why"] = f"너무 큼 (대각×1.25 {diag:.1f}m)"
            else:
                nb = len(L.bboxes); L.filter_empty_bboxes(P, num_points=100)
                nb_before += nb; nb_after += len(L.bboxes); r["bbox_kept"] = f"{len(L.bboxes)}/{nb}"
        if not r["why"]:
            if not a.dry:
                shutil.copy2(pcd, f"{a.out}/pcd/{r['uid']}.ply"); shutil.copy2(lay, f"{a.out}/layout/{r['uid']}.txt")
            data[r["split"]].append({"conversations": [
                {"from": "human", "value": f"{PT}{PROMPT} The reference code is as followed: {tmpl}"},
                {"from": "gpt", "value": f"{LS}{Layout(txt).to_language_string()}{LE}"}],
                "point_clouds": [f"pcd/{r['uid']}.ply"]})
            if r["kind"] == "spp" and r["split"] == "train":
                data["train"] += [data["train"][-1]] * (a.spp_repeat - 1)  # 같은 항목 반복 (파일은 한 벌)
        if i % 200 == 0: print(i, "/", len(rows), flush=True)
    os.makedirs(a.out, exist_ok=True)
    with open(f"{a.out}/pack_report.csv", "w", newline="", encoding="utf-8") as fo:
        w = csv.writer(fo); w.writerow(["id", "tag", "split", "included", "why", "points", "diag125", "bbox_kept"])
        for r in rows: w.writerow([r["uid"], r["tag"], r["split"], int(not r["why"]), r["why"], r.get("points", ""), r.get("diag125", ""), r.get("bbox_kept", "")])
    with open(f"{a.out}/split.csv", "w", newline="") as fo:
        w = csv.writer(fo); w.writerow(["id", "split"]); [w.writerow([r["uid"], r["split"]]) for r in rows if not r["why"]]
    if not a.dry:
        for sp in ("train", "val"): json.dump(data[sp], open(f"{a.out}/{a.name}_{sp}.json", "w"), ensure_ascii=False)
        info = {f"{a.name}_{sp}": {"file_name": f"{a.name}_{sp}.json", "formatting": "sharegpt",
                                   "columns": {"messages": "conversations", "point_clouds": "point_clouds"}} for sp in ("train", "val")}
        json.dump(info, open(f"{a.out}/dataset_info.json", "w"), indent=2)
    c = Counter((r["tag"], r["split"], "넣음" if not r["why"] else "뺌") for r in rows)
    lines = [f"묶음 {a.out}  (질문: {PROMPT})", f"train {len(data['train'])} · val {len(data['val'])} (ScanNet++ train ×{a.spp_repeat} 포함)",
             f"학습 때 점 100개 미만 가구 상자는 SpatialLM이 버림: {nb_after}/{nb_before} 남음"]
    for t in sorted({r['tag'] for r in rows}):
        lines.append(f"  {t}: 넣음 train {c[(t,'train','넣음')]} val {c[(t,'val','넣음')]} · 뺌 {c[(t,'train','뺌')] + c[(t,'val','뺌')]}")
    why = Counter(r["why"].split(" ")[0] for r in rows if r["why"]); lines.append(f"뺀 이유: {dict(why)}")
    open(f"{a.out}/summary.txt", "w", encoding="utf-8").write("\n".join(lines) + "\n"); print("\n".join(lines))


if __name__ == "__main__":
    main()
