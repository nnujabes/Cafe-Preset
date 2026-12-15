"""재질 16종 받기: ambientCG·Poly Haven (CC0) 2K JPG -> D:/cafe-preset/assets/materials/<재질>/"""
import csv, io, json, os, shutil, sys, urllib.request, zipfile

ROOT = "D:/cafe-preset/assets/materials"
CSV = sys.argv[1]
DATE = "2026-12-07"
UA = {"User-Agent": "asset-fetch"}

# 재질: (출처, 원래 ID, m당 반복 수(임시), 메모)
PICK = {
    "oak":      ("ph",  "oak_veneer_01", None, "밝은 참나무 무늬목"),
    "birch":    ("acg", "Wood090A", 1.0, "자작 상판"),
    "walnut":   ("ph",  "american_walnut_veneer", None, "어두운 호두 무늬목"),
    "wood":     ("acg", "Wood049", 1.0, "가구용 갈색 나무"),
    "bentwood": ("acg", "Wood051", 1.0, "짙은 갈색(에스프레소), 벤트우드 의자"),
    "fabric":   ("acg", "Fabric030", 2.0, "회색 천: 색(colors.json)을 곱해 씀"),
    "linen":    ("ph",  "rough_linen", None, "린넨"),
    "velvet":   ("ph",  "velour_velvet", None, "벨벳"),
    "leather":  ("acg", "Leather037", 2.0, "짙은 갈색 가죽"),
    "metal":    ("acg", "Metal046A", 1.0, "검은 철"),
    "steel":    ("acg", "Metal009", 1.0, "브러시드 스테인리스"),
    "concrete": ("acg", "Concrete034", 0.5, "textures/Concrete034와 같은 것의 2K"),
    "marble":   ("acg", "Marble012", 0.5, "textures/Marble012와 같은 것의 2K"),
    "brass":    ("acg", "Metal048A", 1.0, "황동 대신 금색 금속: three.js에서 색을 조금 낮춤"),
    "rattan":   ("acg", "Wicker010A", 2.0, "밝은 라탄 엮음"),
}
ACG_MAP = {"Color": "color", "NormalGL": "normal", "Roughness": "roughness",
           "Metalness": "metalness", "AmbientOcclusion": "ao"}
PH_MAP = {"Diffuse": "color", "nor_gl": "normal", "Rough": "roughness", "Metal": "metalness", "AO": "ao"}


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read()


rows = []
for mat, (src, aid, rep, memo) in PICK.items():
    out = f"{ROOT}/{mat}"
    os.makedirs(out, exist_ok=True)
    maps = []
    if src == "acg":
        url = f"https://ambientcg.com/view?id={aid}"
        z = zipfile.ZipFile(io.BytesIO(get(f"https://ambientcg.com/get?file={aid}_2K-JPG.zip")))
        for n in z.namelist():
            for k, v in ACG_MAP.items():
                if n == f"{aid}_2K-JPG_{k}.jpg":
                    with open(f"{out}/{v}.jpg", "wb") as f:
                        f.write(z.read(n))
                    maps.append(v)
        author = "ambientCG"
    else:
        url = f"https://polyhaven.com/a/{aid}"
        files = json.loads(get(f"https://api.polyhaven.com/files/{aid}"))
        info = json.loads(get(f"https://api.polyhaven.com/info/{aid}"))
        for k, v in PH_MAP.items():
            if k in files and "2k" in files[k] and "jpg" in files[k]["2k"]:
                with open(f"{out}/{v}.jpg", "wb") as f:
                    f.write(get(files[k]["2k"]["jpg"]["url"]))
                maps.append(v)
        dim = info.get("dimensions")  # mm [w, h]
        rep = round(1000 / dim[0], 2) if dim else 1.0
        author = ", ".join(info.get("authors", {}).keys()) or "Poly Haven"
    meta = {"material": mat, "source": "ambientCG" if src == "acg" else "Poly Haven",
            "source_id": aid, "source_url": url, "author": author, "license": "CC0",
            "resolution": "2K JPG", "maps": sorted(maps), "repeat_per_m": rep,
            "repeat_note": "Poly Haven은 원본 크기(mm)로 계산, ambientCG는 임시 값(화면 보고 고침)",
            "note": memo, "date": DATE}
    with open(f"{out}/material.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    rows.append([f"materials/{mat}/", "material", url, author, "CC0", "2K JPG만, 맵 이름 통일", DATE])
    print(mat, aid, maps, rep, flush=True)

# 유리: 질감 없음
os.makedirs(f"{ROOT}/glass", exist_ok=True)
with open(f"{ROOT}/glass/material.json", "w", encoding="utf-8") as f:
    json.dump({"material": "glass", "source": "직접 정함", "license": "-", "maps": [],
               "three": {"type": "MeshPhysicalMaterial", "transmission": 1.0, "roughness": 0.05,
                         "ior": 1.5, "thickness": 0.01},
               "note": "질감 없음, 값은 임시", "date": DATE}, f, ensure_ascii=False, indent=2)
rows.append(["materials/glass/", "material", "-", "Cafe-Preset", "own", "three.js 값만", DATE])

with open(CSV, "a", newline="", encoding="utf-8") as f:
    csv.writer(f).writerows(rows)
print("done", len(rows))
