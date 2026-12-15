"""스타일 마감 질감 (12.09). 바닥·벽·천장 라벨(VL 학습 라벨, materials_map.json 키)은 그대로 두고,
그 라벨 안에서 고를 질감만 우리 CC0 질감(ambientCG)의 색을 바꿔 새로 만듦.
출력: D:/cafe-preset/assets/textures/<이름>/<이름>_1K-JPG_{Color,NormalGL,Roughness}.jpg (뷰어 finishMaterial 이름 규칙)
쓰기: python fin_tex.py  → 질감을 만들고 materials_map.json 목록과 style_presets.json finish 를 고침"""
import json
import os
import shutil
import sys

from PIL import Image, ImageEnhance, ImageOps

TEX = "D:/cafe-preset/assets/textures"
HERE = os.path.dirname(os.path.abspath(__file__))
MAP = os.path.join(HERE, "..", "materials_map.json")
PRESETS = os.path.join(HERE, "..", "style_presets.json")

# 이름: (VL 라벨, 원본 ambientCG 질감, 색 처리, 거칠기 배율)
#   ("tint", rgb, 대비) = 밝기 무늬만 남기고 색 입힘, ("mul", rgb) = 곱하기
T = {
    # 화이트 미니멀: 밝은 마이크로시멘트 바닥, 따뜻한 흰 미장 벽·천장
    "CP_MicroCementLight": ("floor_concrete", "Concrete031", ("tint", (214, 207, 194), 0.22), 0.8),
    "CP_PlasterWarmWhite": ("wall_paint", "PaintedPlaster017", ("tint", (241, 237, 229), 0.10), 1.0),
    # 빈티지 인더스트리얼: 닳은 회색 콘크리트, 붉은 갈색 오래된 벽돌, 짙은 노출 천장
    "CP_ConcreteWorn": ("floor_concrete", "Concrete034", ("mul", (0.80, 0.78, 0.76)), 1.0),
    "CP_BrickAged": ("wall_brick", "Bricks085", ("mul", (0.90, 0.72, 0.62)), 1.0),
    "CP_ConcreteCharcoal": ("ceiling_exposed", "Concrete030", ("tint", (62, 62, 64), 0.45), 1.0),
    # 모던: 월넛 바닥, 월넛 벽 패널 (천장은 CP_ConcreteCharcoal 같이 씀)
    "CP_WoodWalnutFloor": ("floor_wood", "WoodFloor064", ("mul", (0.80, 0.62, 0.50)), 0.9),
    "CP_PanelWalnut": ("wall_wood", "Planks023A", ("mul", (0.80, 0.62, 0.48)), 1.0),
}
# 같은 질감을 다른 라벨에서도 고를 수 있게
ALSO = {"CP_PlasterWarmWhite": ["ceiling_gypsum"]}
# 스타일 → 부위 → (라벨, 질감, 색 덮기)  — 색 None = 질감 색 그대로
STYLE = {
    "white_minimal": {"floor": ("floor_concrete", "CP_MicroCementLight", None),
                      "wall": ("wall_paint", "CP_PlasterWarmWhite", "white"),
                      "ceiling": ("ceiling_gypsum", "CP_PlasterWarmWhite", "white")},
    "vintage_industrial": {"floor": ("floor_concrete", "CP_ConcreteWorn", None),
                           "wall": ("wall_brick", "CP_BrickAged", None),
                           "ceiling": ("ceiling_exposed", "CP_ConcreteCharcoal", None)},
    "modern": {"floor": ("floor_wood", "CP_WoodWalnutFloor", None),
               "wall": ("wall_wood", "CP_PanelWalnut", None),
               "ceiling": ("ceiling_exposed", "CP_ConcreteCharcoal", None)},
}


def color(im, op):
    if op[0] == "mul":
        return Image.merge("RGB", [c.point(lambda v, k=k: min(255, int(v * k))) for c, k in zip(im.split(), op[1])])
    L = ImageOps.autocontrast(im.convert("L"))
    k = op[2]
    return Image.merge("RGB", [L.point(lambda v, c=c: max(0, min(255, int(c * (1 - k / 2 + k * v / 255))))) for c in op[1]])


def make():
    for name, (label, src, op, rough) in T.items():
        s, o = f"{TEX}/{src}/{src}_1K-JPG", f"{TEX}/{name}"
        os.makedirs(o, exist_ok=True)
        color(Image.open(f"{s}_Color.jpg").convert("RGB"), op).save(f"{o}/{name}_1K-JPG_Color.jpg", quality=90)
        shutil.copy(f"{s}_NormalGL.jpg", f"{o}/{name}_1K-JPG_NormalGL.jpg")
        r = Image.open(f"{s}_Roughness.jpg").convert("L")
        if rough != 1.0:
            r = r.point(lambda v: min(255, int(v * rough)))
        r.save(f"{o}/{name}_1K-JPG_Roughness.jpg", quality=90)
        json.dump({"name": name, "label": label, "from": src, "source_url": f"https://ambientcg.com/view?id={src}",
                   "license": "CC0", "op": op, "date": "2026-12-09"},
                  open(f"{o}/tex.json", "w", encoding="utf-8"), ensure_ascii=False)
        print("만듦", name, "←", src, "라벨", label)


def wire():
    m = json.load(open(MAP, encoding="utf-8"))
    for name, (label, *_rest) in T.items():
        for lab in [label] + ALSO.get(name, []):
            if name not in m[lab]["textures"]:
                m[lab]["textures"].append(name)
    json.dump(m, open(MAP, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    p = json.load(open(PRESETS, encoding="utf-8"))
    for st, parts in STYLE.items():
        for part, (label, tex, col) in parts.items():
            f = p["styles"][st]["finish"][part]
            f["material"], f["texture"], f["color"] = label, tex, col
            f.pop("brighten", None)  # 새 질감이 이미 밝음
    json.dump(p, open(PRESETS, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("materials_map·style_presets 고침")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    make()
    wire()
