"""GPT 이미지 가구용 1K 질감 (12.09). 우리 CC0 재질(materials/)에서 색만 바꿔 만듦 → D:/cafe-preset/gen/tex/<이름>/"""
import json, os
from PIL import Image, ImageOps, ImageEnhance
SRC = "D:/cafe-preset/assets/materials"
OUT = "D:/cafe-preset/gen/tex"
# 이름: (원본, 색 처리, 반복/m, 거칠기 배율)
# 색 처리: None = 그대로, ("tint", rgb, 대비) = 밝기만 남기고 색 입힘, ("mul", rgb) = 곱하기, ("inv", rgb) = 밝기 뒤집고 색
T = {
    "oak":        ("oak", ("mul", (1.08, 1.02, 0.92)), None),
    "birch":      ("birch", None, None),
    "walnut":     ("walnut", ("mul", (1.0, 0.74, 0.58)), None),
    "reclaimed":  ("wood", ("mul", (0.62, 0.50, 0.42)), None),
    "espresso":   ("bentwood", ("mul", (0.75, 0.68, 0.62)), None),
    "linen":      ("linen", ("tint", (205, 192, 172), 0.5), None),
    "boucle":     ("boucle", ("tint", (232, 226, 212), 0.0), None),
    "leather_old":("cognac", ("mul", (0.72, 0.56, 0.46)), None),
    "cognac":     ("cognac", None, None),
    "olive_wool": ("fabric", ("tint", (92, 98, 52), 0.5), None),
    "green_cord": ("velvet", ("tint", (52, 72, 40), 0.6), None),
    "olive_velvet":("velvet", ("tint", (62, 76, 38), 0.6), None),
    "char_velvet":("velvet", ("tint", (58, 58, 60), 0.6), None),
    "marble":     ("marble", ("mul", (1.18, 1.18, 1.18)), None),
    "marble_black":("marble", ("inv", (30, 30, 32)), None),
    "concrete":   ("concrete", ("mul", (1.05, 1.05, 1.05)), None),
    "steel":      ("steel", None, None),
    "galvanized": ("steel", ("mul", (0.55, 0.56, 0.58)), None),
    "iron":       ("metal", None, None),
    "brass":      ("brass", ("mul", (0.9, 0.72, 0.42)), None),
    "cane":       ("cane", ("mul", (1.15, 1.05, 0.85)), None),
    "paper_cord": ("rattan", ("tint", (200, 178, 135), 0.6), None),
    "rattan":     ("rattan", None, None),
}
for name, (src, op, _) in T.items():
    d = f"{SRC}/{src}"
    meta = json.load(open(f"{d}/material.json", encoding="utf-8"))
    o = f"{OUT}/{name}"
    os.makedirs(o, exist_ok=True)
    for m in ("color", "normal", "roughness", "ao", "opacity", "metalness"):
        p = f"{d}/{m}.jpg"
        if not os.path.exists(p):
            continue
        px = 1024 if m == "color" else 512
        im = Image.open(p).convert("RGB").resize((px, px), Image.LANCZOS)
        if m == "color" and op:
            if op[0] == "mul":
                r, g, b = im.split()
                im = Image.merge("RGB", [c.point(lambda v, k=k: min(255, int(v * k))) for c, k in zip((r, g, b), op[1])])
            elif op[0] in ("tint", "inv"):
                L = im.convert("L")
                if op[0] == "inv":
                    L = ImageOps.invert(L)
                    L = ImageEnhance.Contrast(L).enhance(1.6)
                    col = op[1]
                    im = Image.merge("RGB", [L.point(lambda v, c=c: int(c + (235 - c) * max(0, v - 150) / 105)) for c in col])
                else:
                    L = ImageOps.autocontrast(L)
                    k = op[2]
                    im = Image.merge("RGB", [L.point(lambda v, c=c: max(0, min(255, int(c * (1 - k / 2 + k * v / 255))))) for c in op[1]])
        im.save(f"{o}/{m}.jpg", quality=88)
    json.dump({"name": name, "from": src, "source_url": meta.get("source_url"), "license": meta.get("license"),
               "repeat_per_m": meta.get("repeat_per_m") or 1.0}, open(f"{o}/tex.json", "w", encoding="utf-8"), ensure_ascii=False)
    print(name, end=" ")
