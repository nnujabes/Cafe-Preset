"""Poly Haven (CC0) 가구 모델 받기 -> D:/cafe-preset/assets/models/raw/<자리>/ (glTF, 질감 1K)
크기·원점 맞추기(Blender)는 따로. ASSETS.csv에 한 줄씩 붙임.
쓰기: python -I fetch_models.py <ASSETS.csv>
"""
import csv, json, os, sys, urllib.request

ROOT = "D:/cafe-preset/assets/models/raw"
DATE = "2026-12-07"
UA = {"User-Agent": "asset-fetch"}

# 자리 -> Poly Haven ID
PICK = {
    "seat_single_A_ph": "painted_wooden_chair_01",  # 예비 (Sketchfab 것으로 바꿈),
    "armchair_A": "modern_arm_chair_01",
    "armchair_B": "ArmChair_01",
    "sofa_B": "sofa_02",
    "bar_stool_A": "metal_stool_01",
    "bar_stool_B": "bar_chair_round_01",
    "table_2_B": "round_wooden_table_01",
    "table_A_ph": "wooden_table_02",  # 예비,
    "table_4_B": "painted_wooden_table",
    "shelf_A": "steel_frame_shelves_01",
    "shelf_B": "vintage_cabinet_01",
    "pendant_light_A": "hanging_industrial_lamp",
    "pendant_light_B": "modern_ceiling_lamp_01",
    "plant": "pachira_aquatica_01",
}


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300).read()


rows = []
for slot, aid in PICK.items():
    out = f"{ROOT}/{slot}"
    os.makedirs(out, exist_ok=True)
    files = json.loads(get(f"https://api.polyhaven.com/files/{aid}"))
    info = json.loads(get(f"https://api.polyhaven.com/info/{aid}"))
    g = files["gltf"]["1k"]["gltf"]
    with open(f"{out}/{aid}.gltf", "wb") as f:
        f.write(get(g["url"]))
    for rel, inc in g.get("include", {}).items():
        p = os.path.normpath(f"{out}/{rel}")
        assert p.startswith(os.path.normpath(out)), rel  # 폴더 밖으로 못 나가게
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(get(inc["url"]))
    author = ", ".join(info.get("authors", {}).keys()) or "Poly Haven"
    with open(f"{out}/source.json", "w", encoding="utf-8") as f:
        json.dump({"slot": slot, "source": "Poly Haven", "source_id": aid,
                   "source_url": f"https://polyhaven.com/a/{aid}", "author": author, "license": "CC0",
                   "polycount": info.get("polycount"), "dimensions_mm": info.get("dimensions"), "date": DATE},
                  f, ensure_ascii=False, indent=2)
    rows.append([f"models/{slot}.glb", "model", f"https://polyhaven.com/a/{aid}", author, "CC0",
                 "원본 받음(glTF 1K), 크기·원점 맞추기 전", DATE])
    print(slot, aid, info.get("polycount"), info.get("dimensions"), flush=True)

with open(sys.argv[1], "a", newline="", encoding="utf-8") as f:
    csv.writer(f).writerows(rows)
print("done", len(rows))
