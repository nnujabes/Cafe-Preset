"""재질 받기 (12.09 4종 더: boucle·cognac·cane·chrome): ambientCG·Poly Haven (CC0) 2K JPG -> D:/cafe-preset/assets/materials/<재질>/"""
import csv, io, json, os, shutil, sys, urllib.request, zipfile

ROOT = "D:/cafe-preset/assets/materials"
CSV = sys.argv[1]
DATE = "2026-12-09"
UA = {"User-Agent": "asset-fetch"}

# 재질: (출처, 원래 ID, m당 반복 수(임시), 메모)
PICK = {
    "boucle":  ("ph",  "wool_boucle", None, "부클 짜임: 체크 무늬 색은 안 씀, normal·roughness만 쓰고 크림색(colors.json)"),
    "cognac":  ("ph",  "fabric_leather_02", None, "밝은 갈색 코냑 가죽 (모던 의자·소파·벤치)"),
    "cane":    ("acg", "Wicker008A", 3.0, "뚫린 등나무 짜임 (opacity 있음): 벤트우드 좌판·캔틸레버 의자"),
}
ACG_MAP = {"Color": "color", "NormalGL": "normal", "Roughness": "roughness",
           "Metalness": "metalness", "AmbientOcclusion": "ao", "Opacity": "opacity"}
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

# 크롬: 질감 없음 (값만)
os.makedirs(f"{ROOT}/chrome", exist_ok=True)
with open(f"{ROOT}/chrome/material.json", "w", encoding="utf-8") as f:
    json.dump({"material": "chrome", "source": "직접 정함", "license": "-", "maps": [],
               "three": {"type": "MeshStandardMaterial", "color": "#e8e8e8", "metalness": 1.0, "roughness": 0.08},
               "note": "거울 같은 크롬 다리, 값은 임시", "date": DATE}, f, ensure_ascii=False, indent=2)
rows.append(["materials/chrome/", "material", "-", "Cafe-Preset", "own", "three.js 값만", DATE])

with open(CSV, "a", newline="", encoding="utf-8") as f:
    csv.writer(f).writerows(rows)
print("done", len(rows))
