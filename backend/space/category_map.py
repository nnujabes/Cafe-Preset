"""카테고리 대응표: 데이터마다 다른 물건 이름 → 우리 7종
table, chair, sofa, counter, showcase, storage, column   (나머지는 None = 학습에서 뺌)

정한 것 (12.04, 추천안으로 시작 → 혁준이 바꿀 수 있음)
- 냉장고·냉동 진열장 → showcase (카페 음료 냉장고)
- 안락의자 → chair (공간 스키마가 폭 0.65m 이상 chair를 armchair로 바꿈), 벤치·오토만 → sofa
- 주방 설비(싱크대·오븐·레인지·식기세척기·작업대) → counter (옮길 수 없는 바닥 설비)
- 벽에 붙은 것(벽 수납장, 화이트보드, TV, 모니터, 조명)과 작은 물건은 뺌

사용: python category_map.py <ScanNet++ instance_classes.txt> → 같은 폴더에 category_map_scannetpp.csv + 종류별 개수
"""
import re, sys, csv, os, collections

OURS = ["table", "chair", "sofa", "counter", "showcase", "storage", "column"]

SYNTH = {k: k for k in OURS}  # 합성은 이미 우리 이름

B = r"\b"
# (우리 이름, 들어 있으면 해당, 들어 있으면 제외) — 위에서부터 먼저 맞는 것
RULES = [
    ("showcase", r"fridge|refrigerator|freezer|display case|display cabinet|showcase|vending machine|beverage cooler|wine cooler",
                 r"magnet|handle|door$"),
    ("column",   r"\bpillar\b|\bcolumn\b", r"radiator|speaker"),
    ("sofa",     r"sofa|couch|\bbench\b|ottoman|pouf|\bfuton\b|loveseat|daybed",
                 r"sofa chair|workbench|work bench|experiment bench|laborator|lab bench|bench press|power supply|back rest|bench vise|bench stool|cover|cushion|pillow|adjustable bench"),
    ("chair",    r"chair|stool|\bseat\b", r"wheelchair|toilet|car seat|cushion|chair leg|step stool|cover"),
    ("table",    r"table|\bdesk\b|workbench|work bench|work station|workstation|experiment bench|laboratory bench|lab bench",
                 r"table lamp|tablet|tablecloth|table cloth|table mat|paddle|desk lamp|desk fan|organizer|desk mat|desk pad|timetable|turntable|vegetable|portable|adjustable|stable"),
    ("counter",  r"counter|kitchen island|^bar$|\bsink\b|\bstove\b|\boven\b|cooktop|dishwasher|kitchen unit|worktop",
                 r"bathroom|toilet|shower|bath|faucet|microwave|toaster|mini oven|pipe|glove|lamp|appliance|bedside|mitt|brush|sink shelf|hood|panel|sponge|plug|strainer|drain|cover"),
    ("storage",  r"cabinet|shelf|shelves|bookcase|\brack\b|wardrobe|drawer|dresser|locker|sideboard|cupboard|credenza|closet|filing|storage",
                 r"wall cabinet|medicine cabinet|electrical cabinet|bathroom cabinet|bath cabinet|cabinet door|towel rack|coat rack|hat rack|cable rack|drying rack|dish rack|spice rack|key rack|bike rack|squat rack|storage box|storage bin|storage container|storage bag|wall shelf|shelf bracket|closet door|wall-mounted|wall mounted|mirror cabinet|fuse|server rack|network rack|bathroom"),
]


def map_class(name):
    n = name.strip().lower()
    for ours, inc, exc in RULES:
        if re.search(inc, n) and not re.search(exc, n):
            return ours
    return None


if __name__ == "__main__":
    src = sys.argv[1]
    names = [l.strip() for l in open(src, encoding="utf-8") if l.strip()]
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "category_map_scannetpp.csv")
    by = collections.defaultdict(list)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["scannetpp_class", "ours"])
        for n in names:
            m = map_class(n); w.writerow([n, m or ""]); by[m].append(n)
    for k in OURS:
        print(f"{k:9s} {len(by[k]):4d}  예: {', '.join(by[k][:25])}")
    print(f"뺌       {len(by[None]):4d}  (앞쪽 예: {', '.join(by[None][:30])})")
    print("저장:", out)
