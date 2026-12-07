"""스타일 키트 소품 받기 (Poly Haven, CC0, glTF 1K) -> D:/cafe-preset/assets/models/raw/decor/<ID>/
# 키 이름(nordic 등)은 12.07 처음 받을 때의 분류. 지금 쓰는 스타일 키트는 style_presets.json decor
쓰기: python -I fetch_decor.py <ASSETS.csv>
"""
import csv, json, os, sys, urllib.request

ROOT = "D:/cafe-preset/assets/models/raw/decor"
DATE = "2026-12-07"
UA = {"User-Agent": "asset-fetch"}
KIT = {
    "nordic": ["wooden_display_shelves_01", "ceramic_vase_01", "ceramic_vase_03", "potted_plant_01", "potted_plant_02",
               "potted_plant_04", "standing_picture_frame_01", "hanging_picture_frame_01", "throw_pillows_01"],
    "industrial": ["steel_frame_shelves_03", "worn_metal_rack", "industrial_wall_lamp", "industrial_pipe_lamp",
                   "caged_hanging_light", "metal_jug", "planter_pot_clay"],
    "vintage": ["wooden_bookshelf_worn", "decorative_book_set_01", "book_encyclopedia_set_01", "brass_vase_01",
                "brass_vase_03", "wall_clock", "antique_ceramic_vase_01", "fancy_picture_frame_01", "wicker_basket_01",
                "vintage_oil_lamp"],
}


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300).read()


rows = []
for style, ids in KIT.items():
    for aid in ids:
        out = f"{ROOT}/{aid}"
        files = json.loads(get(f"https://api.polyhaven.com/files/{aid}"))
        if "gltf" not in files:  # glTF가 없는 것은 건너뜀
            print("skip (glTF 없음)", aid, flush=True)
            continue
        info = json.loads(get(f"https://api.polyhaven.com/info/{aid}"))
        g = files["gltf"]["1k"]["gltf"]
        os.makedirs(out, exist_ok=True)
        with open(f"{out}/{aid}.gltf", "wb") as f:
            f.write(get(g["url"]))
        for rel, inc in g.get("include", {}).items():
            p = os.path.normpath(f"{out}/{rel}")
            assert p.startswith(os.path.normpath(out)), rel
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(get(inc["url"]))
        author = ", ".join(info.get("authors", {}).keys()) or "Poly Haven"
        json.dump({"id": aid, "style": style, "source": "Poly Haven", "source_url": f"https://polyhaven.com/a/{aid}",
                   "author": author, "license": "CC0", "polycount": info.get("polycount"),
                   "dimensions_mm": info.get("dimensions"), "date": DATE},
                  open(f"{out}/source.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        rows.append([f"models/decor/{aid}.glb", f"decor ({style})", f"https://polyhaven.com/a/{aid}", author, "CC0",
                     "원본 받음(glTF 1K)", DATE])
        print(style, aid, info.get("polycount"), [round(x) for x in info.get("dimensions", [])], flush=True)

with open(sys.argv[1], "a", newline="", encoding="utf-8") as f:
    csv.writer(f).writerows(rows)
print("done", len(rows))
