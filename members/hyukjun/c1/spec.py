"""C1이 쓰는 고정값. 출처: 가구 사양표 v1.1, 공간 스키마 v1.9, 통합 ID 명세 v2.1.
숫자 중 "조정 가능"은 C1 개발 중 다듬을 수 있는 값 (형식은 그대로)."""
import json
import pathlib

# 가구 사양표 1장: 종류별 기본 크기 [w, d, h] (m), 좌석 수
SIZE = {
    "seat_single": (0.45, 0.50, 0.80), "armchair": (0.75, 0.75, 0.80), "sofa": (1.50, 0.80, 0.80),
    "bar_stool": (0.40, 0.40, 0.75), "table_2": (1.60, 0.70, 0.80), "table_4": (1.20, 1.80, 0.80),
    "bar_table": (1.20, 0.50, 1.05), "shelf": (1.00, 0.35, 1.80), "plant": (0.50, 0.50, 1.20),
    "partition": (1.20, 0.10, 1.50), "rug": (1.60, 2.30, 0.01), "curtain": (2.00, 0.10, 2.40),
    "pendant_light": (0.35, 0.35, 0.40),
}
SEATS = {"seat_single": 1, "armchair": 1, "sofa": 2, "bar_stool": 1, "table_2": 2, "table_4": 4}
TOP = {"table_2": ((0.70, 0.70), 0.72), "table_4": ((1.20, 0.80), 0.72)}  # bar_table 은 박스 w·d, 1.05
BAR_TOP_H = 1.05
PENDANT_DROP = 0.6  # 펜던트 박스 윗면 = 천장고 − 0.6
FIXED = ("counter", "showcase")  # 고정 물체 (명령 대상 아님, 후보에 그대로)

# 공간 스키마 2장: 위치 구역 (조정 가능)
ZONE_ORDER = ["entrance", "counter", "column_side", "window", "inner"]
WINDOW_DEPTH_GLASS = 1.8
WINDOW_DEPTH_WINDOW = 1.2
from rules import ENTRANCE_DEPTH, ENTRANCE_SIDE  # noqa: E402,F401 (12.10 공통 규칙 치수는 rules.py)
COUNTER_FRONT = 1.0
COLUMN_RING = 0.6

# 배치 규칙 (조정 가능, ID 명세 2장 "규칙 숫자는 C1 개발 때")
from rules import AISLE, DOOR_FRONT, DOOR_SIDE  # noqa: E402,F401
REACH = 0.9          # 좌석 위치에서 이 거리 안에 통로가 있으면 갈 수 있음
CELL = 0.05          # 격자 (m)
AREA_PER_SEAT = 2.0  # (12.09까지) 좌석 수를 모를 때 2㎡당 1석 → seat_target 으로 바꿈
from rules import QUEUE_DEPTH  # noqa: E402,F401


def seat_target(area):
    """좌석 수를 모를 때 기본 목표 (12.09, 실제 카페 평면 10곳 + 혁준 조사).
    평당 좌석: 10평 이하 0.6 (바·카운터가 40–50%) → 20평 1.0 → 35평까지 1.0 → 그 위는 0.7씩 더함 (소파 구역·여유).
    실제: 10평 이하 0.4–0.7, 20–35평 0.9–1.4, 60평 0.8 (plans/20261209_실제카페_평면_좌석.md)."""
    py = area / 3.3058
    if py <= 10:
        n = 0.6 * py
    elif py <= 20:
        n = py * (0.6 + 0.04 * (py - 10))
    elif py <= 35:
        n = py
    else:
        n = 35 + 0.7 * (py - 35)
    return max(2, round(n))
ALIGN_BONUS = 0.4    # 줄 맞춤: 이미 놓은 테이블과 x나 y가 같은 자리를 이만큼(m) 가깝게 침 (12.08, 정돈돼 보이게)

# 스타일 (통합 ID 명세 v2.0, 12.07). 기본 모델은 style_presets.json default_model (혁준, 스타일 정의표 전까지)
STYLE_LETTER = {"white_minimal": "w", "vintage_industrial": "i", "modern": "m"}
LEGACY_STYLE = {"nordic": "white_minimal", "industrial": "vintage_industrial", "vintage": "modern"}  # ID 명세 legacy_ids
_PRESETS = json.loads((pathlib.Path(__file__).resolve().parent.parent / "assets" / "style_presets.json").read_text(encoding="utf-8"))
DEFAULT_MODEL = {v["letter"]: v["default_model"] for v in _PRESETS["styles"].values()}
RECOMMEND_STYLES = ["white_minimal", "vintage_industrial", "modern"]  # style=recommend 이면 후보 a·b·c 에 하나씩

# 스타일별 배치 (12.08 혁준: 스타일은 가구 위치·간격으로 달라 보여야 함). 조정 가능
#   gap: 가구 사이 기본 간격 (통로 최소 AISLE 0.9는 모든 스타일 공통, 넓은 값은 기본값일 뿐)
#   density: 목표 좌석 배율 (12.09: seat_target 기준 화이트 0.8, 빈티지 1.1, 모던 0.9), pattern: 놓는 순서 (layout.KIND)
#   12.09: 4인 세트는 주 가구에서 뺌 (실제 매장에 거의 없음) → 공용 테이블(communal, 4인 둘을 붙인 8인)·창가 바·2인
#   cap: 종류별 최대 개수 (12.09 인테리어 기준: 라운지 암체어는 창가·구석 한 구역 4개까지, 흩뿌리지 않음)
STYLE_LAYOUT = {  # 12.09 사례 기준 (plans/20261209_배치_평가.md): 긴 벽 벤치 줄 → 스타일 주 가구 → 가운데 줄. 모든 자리에 탁자
    #   stagger: 가운데 줄을 반 칸씩 엇갈림 (둥근 상판과 함께 곡선 느낌), 아니면 격자 (직선 느낌)
    #   화이트 = Lepur·Montibeller·Osom: 흰 벤치 + 작은 둥근 2인, 가운데 비움 / 빈티지 = Sipply·Roquet·49th: 바·긴 공용 테이블·곧은 줄
    #   모던 = Luma·Mitte·OOP: 가죽 벤치 + 둥근 4인 격자 + 안쪽 암체어 라운지·소파 세트
    "white_minimal": {"gap": 1.15, "density": 0.8, "pattern": ["bench", "table_2"],
                      "cap": {"bench": 2}, "stagger": True},
    "vintage_industrial": {"gap": 0.9, "density": 1.1, "pattern": ["bar", "bench", "communal", "table_2"],
                           "cap": {"communal": 2, "bench": 1}, "stagger": False},
    "modern": {"gap": 1.0, "density": 0.9, "pattern": ["sofa_set", "lounge", "bench", "table_2"],  # 라운지가 좌석의 20% 넘게 (화이트와 달라 보이게), 4인 없음
               "cap": {"bench": 1, "sofa_set": 2, "lounge": 4}, "stagger": False, "bench_share": 0.25},
}
# 곡선·직선 섞기 (12.09 혁준: 분위기에 따라 유연하게, 한쪽만 쓰지 않음). 가구 역할 → 모양 (round = 둥근, square = 각진)
#   bench_top 벽 벤치 앞 상판, center 가운데 2인, group 4인·공용, low 소파·암체어 앞 낮은 탁자. 벤치·바·소파 몸체는 모두 곧음
#   화이트: 곧은 흰 벤치 + 둥근 상판 (부드러움) / 빈티지: 각진 상판·긴 공용 테이블 + 둥근 비스트로 2인·낮은 탁자로 숨통
#   모던: 각진 벤치 상판·4인 + 둥근 가운데 2인·낮은 탁자 (반반)
SHAPE = {
    "white_minimal": {"bench_top": "round", "center": "round", "group": "round", "low": "round"},
    "vintage_industrial": {"bench_top": "square", "center": "round", "group": "square", "low": "round"},
    "modern": {"bench_top": "square", "center": "round", "group": "square", "low": "round"},
}


def table_role(f):
    """가구 → 모양 표의 역할 (없으면 None)."""
    t, h = f["type"], f["size"][2]
    if t == "table_2":
        return "center"
    if t == "table_4":
        return "group"
    if t == "bar_table" and h < 0.6:
        return "low"
    if t == "bar_table" and h < 0.85:
        return "bench_top"
    return None


def table_shape(style, f):
    r = table_role(f)
    return SHAPE.get(style, {}).get(r, "square") if r else "square"


LOW_H = 0.45  # 소파·암체어 앞 낮은 탁자 높이
LOW_W = 0.55  # 라운지 탁자 한 변

# 소형 매장 (12.08 혁준: 소형 카페엔 칸막이 불필요) — 전용면적 SMALL_AREA ㎡ 미만이면 칸막이 없이
# 가구로 구역: 창가 바(bar) + 벽 붙박이 벤치(bench, 2인 상판 줄) + 남는 곳 테이블
SMALL_AREA = 80
DIVIDER_MIN_AREA = 80
SMALL_PATTERN = {  # 12.09: 작은 매장도 긴 벽 벤치가 먼저 (Montibeller 25 ㎡, Osom)
    "white_minimal": ["bench", "table_2"],
    "vintage_industrial": ["bar", "table_4", "bench", "table_2"],  # 12.09: 큰 나무 4인 (화이트 2인 줄과 달라 보이게)
    "modern": ["lounge", "bench", "sofa_set", "table_2"],  # 12.09: 작은 매장도 라운지 (화이트와 달라 보이게)
}
# 아주 작은 매장 (10평, 33 ㎡ 미만): 테이크아웃 + 벤치·바 (혁준 조사 12.09)
TINY_AREA = 33
TINY_PATTERN = {
    "white_minimal": ["bench", "table_2"],
    "vintage_industrial": ["bar", "bench", "table_2"],
    "modern": ["lounge", "bench", "table_2"],
}
BENCH_D = 0.55        # 벤치 깊이
BENCH_SET_D = 0.95    # 벤치 앞 상판 0.6 + 의자 줄
BENCH_PITCH = 1.2     # 상판 간격 (상판 하나 = 벤치 2자리 + 맞은편 의자 1)

# 손님 자리 구역 나누기 칸막이 (dividers.py, 가구 종류 partition). h 높이, opening 통로 폭, spine 가운데 등받이
STYLE_DIVIDER = {  # 12.10 #97: 모두 1.4 m (객석 칸막이 1.5 m 미만, 식품위생법 시행규칙 별표14 8.나.1)나))
    "white_minimal": {"h": 1.4, "opening": 1.4, "spine": False},       # 흰 미장 반벽 + 오크 캡
    "vintage_industrial": {"h": 1.4, "opening": 1.4, "spine": False},  # 월넛 아래판 + 검은 철 격자 유리 (공장 창)
    "modern": {"h": 1.4, "opening": 1.4, "spine": True},               # 바닥–2.2 m 월넛 세로 루버, 가운데 부스 등받이
}

# 주방 벽 (공간 스키마 v1.9 배치 후보 partitions). 카운터 뒤가 넓으면 C1이 세우자고 제안
PART_T = 0.12          # 가벽 두께
KITCHEN_MIN = 1.5      # 가벽 뒤 주방 최소 깊이
KITCHEN_WALLS = False  # 12.09 혁준: 창고·주방을 벽으로 막지 않음 (창고 자체가 필요 없음). 장비는 카운터 뒤 열린 백바에
from rules import BARISTA_AISLE, BACKBAR_D, STAFF_ENTRY, WORK_DEPTH  # noqa: E402,F401
PART_DOOR = (0.9, 2.1) # 문 폭·높이
PART_TO_WALL = 1.5     # 가벽 끝에서 옆 벽까지 이 거리 안이면 벽까지 잇고, 멀면 꺾어서 뒤 벽까지
PART_MATERIAL = "wall_gypsum"
SIDE_KITCHEN_W = (1.5, 3.2)  # 12.08: 옆 벽이 멀 때 폭 2.0 → 3.0 (SIDE_KITCHEN_W_FREE)
SIDE_KITCHEN_W_FREE = 3.0
_ = None  # 카운터 뒤가 좁을 때 옆 주방 폭: 최소, 옆 벽까지 잇는 최대 (2.0 폭 + 남는 틈 1.2 m 미만이면 벽까지)
SIDE_KITCHEN_D = 2.2         # 옆 주방 깊이 (뒤 벽에서). 12.08: 1.8 → 2.2, 4도어 냉장고·2조 싱크·창고 선반 + 앞 0.8 m 가 들어가게

# 스피커 (음향 스키마 v4.1 모델 이름, 높이 규칙은 공간 스키마 3장). 자동 배치는 음향(해찬 12.07) 몫
SPEAKER_CEILING = "dm5c"
SPEAKER_WALL = "dm3se"
SPEAKER_POWER_W = 0.001
SPEAKER_AREA = 30.0  # 기존 스피커가 없을 때 임시: 30㎡당 1대


# 카페 바·주방 장비 (12.08 혁준: 정수기·제빙기 등 주방 장비를 고려). equipment.py 가 배치, 3D는 viewer/equip3d.js
# 출처: 업소용 주방기기 업체 가이드(필수 = 머신·그라인더·제빙기·온수기·테이블 냉장/냉동고·쇼케이스·블렌더),
#       바 동선(컵 → 추출 → 우유·얼음 → 시럽 → 픽업, 우유 냉장고는 머신 한 걸음 안), 제빙기는 테이블 냉장고 옆.
# (종류, 이름, 폭, 깊이, 높이, 구역, 우선순위 1 = 꼭) — 구역: bar = 카운터 뒤 백바, kitchen = 가벽 안 주방
EQUIP = [
    ("table_fridge", "테이블 냉장고 (우유·재료)", 1.20, 0.65, 0.85, "bar", 1),
    ("ice_maker", "제빙기 (언더형 50kg)", 0.60, 0.65, 0.85, "bar", 1),
    ("bar_sink", "바 싱크 + 피처 린서", 0.60, 0.65, 0.85, "bar", 1),
    ("hand_sink", "손 씻는 개수대", 0.45, 0.65, 0.85, "bar", 1),  # 12.10 병수 #96: 별표14 8.가.2)다) 조리·세척·손 씻는 시설 각각
    ("water_station", "정수기 + 온수기", 0.60, 0.65, 0.85, "bar", 1),
    ("blender_station", "블렌더 2대 작업대", 0.60, 0.65, 0.85, "bar", 2),
    ("fridge_4door", "4도어 냉장고", 1.26, 0.80, 1.90, "kitchen", 1),
    ("sink_2", "2조 싱크", 1.20, 0.60, 0.85, "kitchen", 1),
    ("storage_shelf", "창고 선반 (원두·컵·박스)", 1.20, 0.45, 1.80, "kitchen", 1),
    ("work_oven", "작업대 + 오븐", 0.90, 0.70, 0.85, "kitchen", 1),
    ("dishwasher", "식기세척기", 0.60, 0.60, 0.85, "kitchen", 3),
    ("freezer", "냉동고 (수직형)", 0.70, 0.75, 1.90, "kitchen", 3),
    ("storage_shelf", "창고 선반 2", 1.20, 0.45, 1.80, "kitchen", 4),
]
from rules import EQUIP_FRONT  # noqa: E402,F401
