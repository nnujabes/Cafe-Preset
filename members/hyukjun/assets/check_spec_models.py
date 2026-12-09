"""style_presets.json spec_model_files 검사 (이슈 #57).

명세 ID 54개(docs/id_spec/cafepreset_id_spec.json models)가 빠짐없이 있는지, 남는 키는 없는지,
재질이 ID의 재질과 같은지, 3D 파일이 있는지(D:/cafe-preset/assets/models/<file>.glb, 없으면 건너뜀) 본다.
쓰기: python members/hyukjun/assets/check_spec_models.py
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
MODELS = pathlib.Path("D:/cafe-preset/assets/models")


def main():
    ids = json.loads((ROOT / "docs/id_spec/cafepreset_id_spec.json").read_text(encoding="utf-8"))["models"]
    m = json.loads((ROOT / "members/hyukjun/assets/style_presets.json").read_text(encoding="utf-8"))["spec_model_files"]
    m = {k: v for k, v in m.items() if not k.startswith("_")}
    bad = []
    bad += [f"빠짐: {i}" for i in ids if i not in m]
    bad += [f"명세에 없음: {k}" for k in m if k not in ids]
    for k, v in m.items():
        mat = k.rsplit("_", 2)[-2]
        if v.get("material") != mat:
            bad.append(f"재질 다름: {k} → {v.get('material')}")
        if MODELS.exists() and not (MODELS / f"{v['file']}.glb").exists():
            bad.append(f"파일 없음: {k} → {v['file']}.glb")
    print(f"명세 {len(ids)}개 · 표 {len(m)}개")
    for b in bad:
        print(" ", b)
    print("검사: 통과" if not bad else f"검사: {len(bad)}건")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
