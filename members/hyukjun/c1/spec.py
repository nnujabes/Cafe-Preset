"""C1이 쓰는 고정값. 출처: 가구 사양표 v1.0, 공간 스키마 v1.6, 통합 ID 명세 v1.7.
숫자 중 "조정 가능"은 C1 개발 중 다듬을 수 있는 값 (형식은 그대로)."""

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
ENTRANCE_SIDE = 0.3
ENTRANCE_DEPTH = 1.5
COUNTER_FRONT = 1.0
COLUMN_RING = 0.6

# 배치 규칙 (조정 가능, ID 명세 2장 "규칙 숫자는 C1 개발 때")
AISLE = 0.9          # 가구 사이 통로
DOOR_FRONT = 0.9     # 주 출입구가 아닌 문 앞 비우기
REACH = 0.9          # 좌석 위치에서 이 거리 안에 통로가 있으면 갈 수 있음
CELL = 0.05          # 격자 (m)
AREA_PER_SEAT = 2.0  # 좌석 수를 모를 때: 전용면적 2㎡당 1석

# 스타일 정의표(병수, 12.05) 전까지 임시: 스타일별 종류 기본 모델 = 가구 사양표 2장 각 칸의 첫 모델
STYLE_LETTER = {"nordic": "n", "industrial": "i", "vintage": "v"}
DEFAULT_MODEL = {
    "n": {"seat_single": "seat_single_wood_n", "armchair": "armchair_fabric_n", "sofa": "sofa_fabric_n",
          "table_2": "table_2_oak_n", "table_4": "table_4_oak_n", "bar_stool": "bar_stool_wood_n",
          "bar_table": "bar_table_oak_n", "shelf": "shelf_oak_n", "pendant_light": "pendant_light_glass_n"},
    "i": {"seat_single": "seat_single_metal_i", "armchair": "armchair_leather_i", "sofa": "sofa_leather_i",
          "table_2": "table_2_steel_i", "table_4": "table_4_steel_i", "bar_stool": "bar_stool_metal_i",
          "bar_table": "bar_table_steel_i", "shelf": "shelf_metal_i", "pendant_light": "pendant_light_metal_i"},
    "v": {"seat_single": "seat_single_bentwood_v", "armchair": "armchair_velvet_v", "sofa": "sofa_velvet_v",
          "table_2": "table_2_walnut_v", "table_4": "table_4_walnut_v", "bar_stool": "bar_stool_wood_v",
          "bar_table": "bar_table_walnut_v", "shelf": "shelf_walnut_v", "pendant_light": "pendant_light_brass_v"},
}
RECOMMEND_STYLES = ["nordic", "industrial", "vintage"]  # style=recommend 이면 후보 a·b·c 에 하나씩 (임시)

# 스피커 (음향 스키마 v4.1 모델 이름, 높이 규칙은 공간 스키마 3장). 자동 배치는 음향(해찬 12.07) 몫
SPEAKER_CEILING = "dm5c"
SPEAKER_WALL = "dm3se"
SPEAKER_POWER_W = 0.001
SPEAKER_AREA = 30.0  # 기존 스피커가 없을 때 임시: 30㎡당 1대
