"""카페프리셋 음향 엔진(C2): 흡음량 → 울림 시간(Eyring) → 격자별 음압 → 지표·경고 → 히트맵.

실행 (members/haechan/acoustic 폴더에서):
  python -I acoustics.py 공간.json 후보a.json [후보b.json ...] --out 결과폴더
        [--purpose meeting|long_work|date|takeout|dessert] [--q team|cone]
        [--occupancy occ_empty|occ_weekday|occ_peak]

학습 모델 없이 공식으로 계산한다. 예측값이며 실측 검증은 하지 않았다. 후보끼리 비교하는 용도다.
입력 형식은 2026-11-30 팀 합의를 따른다. 아직 가정한 부분은 README.md 에 적었다.
"""
import argparse
import csv
import json
import math
import pathlib
import re
import sys
import time

import numpy as np
from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
DATA = HERE / "values"  # 흡음률·가구·모델별·스피커 표와 pyroomacoustics 값 (이 폴더에 같이 둠)

BANDS = ["125Hz", "250Hz", "500Hz", "1000Hz", "2000Hz", "4000Hz"]
MID = (2, 3)  # 500Hz, 1kHz
EAR = 1.2
CELL = 0.25
BLOCKED = 0.25  # 가려진 직접음 계수 (-6dB, 팀 문서 범위 0.1~0.25)
OCCUPANCY = {"occ_empty": 0.0, "occ_weekday": 0.5, "occ_peak": 1.0}
OCCUPANCY_NAMES = {"occ_empty": "빈 매장", "occ_weekday": "평일", "occ_peak": "주말 피크"}
MERGED_MATERIAL = {"floor_epoxy": "floor_concrete"}  # 12.07 이슈 #43: 에폭시는 콘크리트로 합침. 옛 값이 들어와도 콘크리트로 읽는다
DEFAULT_MATERIAL = {"floor": "floor_tile", "wall": "wall_paint", "ceiling": "ceiling_gypsum"}  # 가정
# 좌석이 있는 종류: (좌석 흡음 키, 좌석 수가 없을 때의 값). 테이블 세트의 의자는 목재로 가정
SEATING = {
    "seat_single": ("absorb_seat_wood", 1), "table_2": ("absorb_seat_wood", 2),
    "table_4": ("absorb_seat_wood", 4), "armchair": ("absorb_seat_fabric", 1),
    "bar_stool": ("absorb_seat_wood", 1), "sofa": ("absorb_sofa_fabric", None),
}
# 상판: top_size 가 없을 때 쓰는 크기(m). None 이면 박스의 가로·세로가 곧 상판
TABLE_TOPS = {"table_2": (0.7, 0.7), "table_4": (1.2, 0.8), "bar_table": None}
# 겉넓이로 흡음하는 종류: (흡음 키, 드러난 면)
SOLIDS = {
    "counter": ("absorb_counter", "top_sides"), "showcase": ("absorb_showcase", "top_sides"),
    "shelf": ("absorb_shelf", "top_sides"), "partition": ("absorb_partition", "top_sides"),
    "column": ("absorb_column", "sides"),
}
NO_EFFECT = ("pendant_light", "plant", "speaker")  # 흡음·가림에 넣지 않음
OCCLUDERS = set(SEATING) | set(TABLE_TOPS) | set(SOLIDS)
RT_LIMIT = {"meeting": 0.7, "long_work": 0.8, "date": 0.8, "takeout": 1.0, "dessert": 1.0, None: 1.0}
SPREAD_LIMIT = 6.0  # 좌석 음압의 최대·최소 차이(dB)
DEFAULT_POWER_W = 0.001  # power_w 가 없을 때. 예시 매장 좌석 56~61dB (목표 음량은 가정)
GAIN_RANGE = (-12.0, 6.0)  # speakers[].gain_db 범위. 벗어난 값은 C1 이 막기로 함 (out_of_range)
SEAT_WIDTH = 0.6  # 좌석 수를 모르는 소파: 폭 0.6m당 1석
MID_WALL_DISTANCE = 0.5
# 주방 가벽 (공간 스키마 v1.9 후보 partitions[], 이슈 #71): 양면 반사면 + 가림. 문 자리는 비움
PARTITION_THICKNESS = 0.12
PARTITION_MATERIAL = "wall_gypsum"
# 스피커 자동 배치 (12.07, 설계는 README "스피커 자동 배치")
TARGET_DB = 60.0  # 좌석 평균 음압 목표 (배경 음악, 가정. 팀 결정 전)
PLACE_STEP = 0.5  # 천장 위치 후보 격자
PLACE_WALL_GAP = 0.6  # 벽에서 떨어질 거리
PLACE_COLUMN_GAP = 0.5  # 기둥에서 떨어질 거리
PLACE_SPACING = 1.5  # 스피커끼리 최소 거리
PLACE_MAX = 12
PLACE_ROUNDS = 10
CEILING_MODELS = ("dm5c", "dm8c")  # 천장 4m 이하 dm5c, 넘으면 dm8c. 출력이 모자라면 다음 모델


class Tables:
    """흡음률·가구 흡음량·스피커 사양을 초안 CSV 에서 읽는다."""

    def __init__(self, data=DATA):
        def rows(name):
            with open(data / name, encoding="utf-8-sig", newline="") as f:
                return list(csv.DictReader(f))

        def bands(row):
            return np.array([float(row[b]) for b in BANDS])

        self.material = {r["키"]: bands(r) for r in rows("흡음률_대응표_초안.csv")}
        self.item = {r["id"]: bands(r) for r in rows("가구_사람_흡음량_초안.csv")}
        self.speaker = {r["id"]: r for r in rows("스피커_사양표.csv")}
        db = json.loads((data / "pyroomacoustics" / "materials.json").read_text(encoding="utf-8"))
        flat = {k: v for group in db["absorption"].values() for k, v in group.items()}
        self.wooden_door = np.array(flat["wooden_door"]["coeffs"][:6])
        self.db = {k: np.array(v["coeffs"][:6]) for k, v in flat.items()}
        self.model = {r["model"]: r for r in rows("모델별_흡음값.csv")}  # 좌석_키, 면_DB키
        self.legacy_model = {r["old"]: r["new"] for r in rows("옛_모델ID_대응.csv")}  # ID 명세 v2.0 1.16


def polygon_area(points):
    x, y = np.array(points, dtype=float).T
    return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


class Box:
    """바닥에 놓인 상자. x, y 는 중심, bottom 은 밑면 높이, rot 은 시계 반대 방향(라디안)."""

    def __init__(self, x, y, bottom, w, d, h, rot=0.0):
        if min(w, d, h) <= 0:
            raise ValueError(f"크기는 0보다 커야 함: {w}, {d}, {h}")
        self.x, self.y, self.bottom, self.w, self.d, self.h, self.rot = x, y, bottom, w, d, h, rot

    def to_local(self, xy):
        """좌표를 상자 기준(중심 원점, 가로가 x축)으로 바꾼다."""
        c, s = math.cos(self.rot), math.sin(self.rot)
        shifted = np.asarray(xy, float) - (self.x, self.y)
        return shifted @ np.array([[c, -s], [s, c]])

    def to_world(self, local):
        c, s = math.cos(self.rot), math.sin(self.rot)
        return np.asarray(local, float) @ np.array([[c, s], [-s, c]]) + (self.x, self.y)

    def corners(self):
        w, d = self.w / 2, self.d / 2
        return self.to_world([[-w, -d], [w, -d], [w, d], [-w, d]])

    def contains(self, xy):
        local = self.to_local(xy)
        return (np.abs(local[..., 0]) <= self.w / 2) & (np.abs(local[..., 1]) <= self.d / 2)


def box_of(obj):
    """가구: center [x,y,z](상자 중심) + size [w,d,h] + rot_z(도). 기둥: center + size [w,d] + h, 회전 없음."""
    name = obj.get("id")
    try:
        center = [float(v) for v in obj["center"]]
        size = [float(v) for v in obj["size"]]
        if obj.get("type") == "column":
            if len(size) != 2 or len(center) not in (2, 3):
                raise ValueError("기둥은 size [w, d] 와 h")
            h = float(obj["h"])
            bottom = center[2] - h / 2 if len(center) == 3 else 0.0
            return Box(center[0], center[1], bottom, size[0], size[1], h)
        if len(center) != 3 or len(size) != 3:
            raise ValueError("center [x,y,z] 와 size [w,d,h] 가 필요")
        return Box(center[0], center[1], center[2] - size[2] / 2, *size, math.radians(float(obj.get("rot_z") or 0)))
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"물체 {name} 의 위치·크기를 읽을 수 없음: {error!r}") from error


def wall_boxes(p1, p2, height, thickness, gaps=()):
    """벽 선분 → 가림 상자들. gaps: (시작, 끝, 아래, 위) 벽을 따라 잰 구멍 (가벽의 문 자리)."""
    length = math.dist(p1, p2)
    if length < 1e-9:
        return []
    ux, uy = (p2[0] - p1[0]) / length, (p2[1] - p1[1]) / length
    rot = math.atan2(uy, ux)
    cuts = sorted({0.0, length, *(min(max(v, 0.0), length) for gap in gaps for v in gap[:2])})
    boxes = []
    for a, b in zip(cuts, cuts[1:]):
        if b - a < 1e-6:
            continue
        middle = (a + b) / 2
        z, spans = 0.0, []
        for low, high in sorted(g[2:] for g in gaps if g[0] <= middle <= g[1]):
            if low > z:
                spans.append((z, low))
            z = max(z, high)
        if z < height:
            spans.append((z, height))
        for low, high in spans:
            if high - low > 1e-6:
                boxes.append(Box(p1[0] + ux * middle, p1[1] + uy * middle, low, b - a, thickness, high - low, rot))
    return boxes


def segments_cross(a, b, p, q):
    """선분 ab 와 pq 가 만나는지 (끝점이 닿아도 만남)."""
    def side(o, x, y):
        return (x[0] - o[0]) * (y[1] - o[1]) - (x[1] - o[1]) * (y[0] - o[0])
    d1, d2, d3, d4 = side(p, q, a), side(p, q, b), side(a, b, p), side(a, b, q)
    return d1 * d2 <= 0 and d3 * d4 <= 0 and not (d1 == d2 == 0)


def seat_count(obj):
    if obj.get("type") not in SEATING:
        return 0
    if obj.get("seats") is not None:
        return int(obj["seats"])
    fallback = SEATING[obj["type"]][1]
    if fallback is not None:
        return fallback
    box = box_of(obj)
    return max(1, int(max(box.w, box.d) / SEAT_WIDTH + 1e-9))


def seat_points(obj):
    """좌석 목록이 없을 때: 가구의 긴 변을 따라 좌석 위치를 만든다."""
    n = seat_count(obj)
    if n == 0:
        return []
    box = box_of(obj)
    offsets = (np.arange(n) + 0.5) / n - 0.5
    local = [(o * box.w, 0.0) if box.w >= box.d else (0.0, o * box.d) for o in offsets]
    return [tuple(float(v) for v in p) for p in box.to_world(local)]


def opening_kind(opening):
    """door / window / glass_front. type 이 없으면 id 앞부분으로 본다."""
    kind = opening.get("type") or re.sub(r"_\d+$", "", str(opening.get("id", "")))
    return kind if kind in ("door", "window", "glass_front") else None


class Room:
    def __init__(self, space, candidate, tables):
        self.tables = tables
        self.notes = []  # 가정으로 채운 값과 입력에서 이상한 점
        room = space["room"]
        self.polygon = [(float(x), float(y)) for x, y in room["polygon"]]
        self.height = float(room["ceiling_h"])
        self.floor_area = polygon_area(self.polygon)
        if self.floor_area <= 0 or self.height <= 0:
            raise ValueError("바닥 넓이와 천장고는 0보다 커야 함")
        self.volume = float(room.get("volume_m3") or self.floor_area * self.height)
        if abs(self.volume / (self.floor_area * self.height) - 1) > 0.05:
            self.note("volume_m3 가 바닥 넓이 × 천장고와 5% 넘게 다름 (volume_m3 사용)")
        self.walls = space.get("walls", [])
        self.openings = list(space.get("openings", []))
        for key in ("doors", "windows", "glass_fronts"):  # 따로 나눠 적은 경우도 읽는다
            self.openings += space.get(key, [])
        self.surfaces = space.get("surfaces", {})
        self.furniture, self.seats = self.read_candidate(space, candidate)
        self.columns = [{**c, "type": "column"} for c in space.get("columns", [])]
        self.partitions = self.read_partitions(candidate)
        self.boxes = [(o, box_of(o)) for o in self.furniture + self.columns if o.get("type") in OCCLUDERS]
        self.boxes += self.wall_occluders()
        closed = zip(self.polygon, self.polygon[1:] + self.polygon[:1])
        self.perimeter = sum(math.dist(a, b) for a, b in closed)
        covered = sum(math.dist(w["p1"], w["p2"]) for w in self.walls if not self.inner(w))  # inner 는 둘레가 아님
        self.missing_wall = max(0.0, self.perimeter - covered)
        wall_area = sum(self.sides(w) * math.dist(w["p1"], w["p2"]) * self.wall_height(w) for w in self.walls)
        if self.missing_wall > 0.05 * self.perimeter:
            self.note(f"벽 길이 합이 둘레보다 {self.missing_wall:.1f}m 짧음 → 남은 면은 기본 벽 재질")
        else:
            self.missing_wall = 0.0
        self.surface_area = (2 * self.floor_area + wall_area + self.missing_wall * self.height
                             + sum(2 * p["area"] for p in self.partitions))
        self.kitchen = self.kitchen_grid()
        self.kitchen_area = float(self.kitchen[2].sum()) * CELL ** 2 if self.kitchen else 0.0

    def note(self, text):
        if text not in self.notes:
            self.notes.append(text)

    def read_candidate(self, space, candidate):
        """후보의 furniture 가 매장의 전체 가구다. 없으면 공간 JSON 의 objects 에서 지운 것을 뺀다."""
        removed = set(candidate.get("removed_objects", []))
        if "furniture" in candidate:
            furniture = list(candidate["furniture"])
            still = removed & {o.get("id") for o in furniture}
            if still:
                self.note(f"removed_objects 에 있는 물체가 furniture 에도 있음: {sorted(still)}")
        else:
            furniture = [o for o in space.get("objects", []) if o.get("id") not in removed]
            self.note("후보에 furniture 가 없어 공간 JSON 의 objects 를 사용")
        if any(o.get("type") == "column" for o in furniture):
            self.note("furniture 의 column 은 제외 (기둥은 공간 JSON 의 columns 에서 읽음)")
            furniture = [o for o in furniture if o.get("type") != "column"]
        seats = candidate.get("seats")
        if seats is not None:
            for seat in seats:
                if seat.get("seat_type") not in SEATING:
                    raise ValueError(f"좌석 {seat.get('id')}: 알 수 없는 seat_type '{seat.get('seat_type')}'")
                if len(seat.get("pos", [])) != 2:
                    raise ValueError(f"좌석 {seat.get('id')}: pos 는 [x, y]")
            total = sum(seat_count(o) for o in furniture)
            if total != len(seats):
                self.note(f"좌석 목록({len(seats)}석)과 가구의 좌석 수 합({total}석)이 다름")
        return furniture, seats

    def wall_height(self, wall):
        return float(wall.get("h") or self.height)

    @staticmethod
    def inner(wall):
        return wall.get("neighbor") == "inner"

    def sides(self, wall):
        """방 안 기존 벽(neighbor inner, 공간 스키마 v1.9)은 양면이 방 안에 있음."""
        return 2 if self.inner(wall) else 1

    def read_partitions(self, candidate):
        """후보 partitions[] (C1 이 제안하는 새 벽). 양면 넓이에서 문 자리를 뺀 것이 반사면."""
        parts = []
        for part in candidate.get("partitions") or []:
            name = part.get("id")
            try:
                p1, p2 = (tuple(float(v) for v in part[k]) for k in ("p1", "p2"))
                height = float(part.get("h") or self.height)
                thickness = float(part.get("thickness") or PARTITION_THICKNESS)
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(f"가벽 {name}: p1·p2·h 를 읽을 수 없음: {error!r}") from error
            length = math.dist(p1, p2)
            if length <= 0 or height <= 0 or len(p1) != 2 or len(p2) != 2:
                raise ValueError(f"가벽 {name}: 길이와 높이는 0보다 커야 함")
            if height > self.height + 0.01:
                self.note(f"{name}: 가벽 높이 {height:g}m 가 천장보다 높아 천장 높이로 계산")
                height = self.height
            middle = np.array([[(p1[0] + p2[0]) / 2], [(p1[1] + p2[1]) / 2]])
            if not inside(self.polygon, middle[0], middle[1])[0]:
                self.note(f"{name}: 가벽 가운데가 방 밖")
            material = part.get("material")
            if not material:
                self.note(f"{name}: material 이 없어 {PARTITION_MATERIAL} 로 계산")
                material = PARTITION_MATERIAL
            gaps, door_area = [], 0.0
            door = part.get("door")
            if door:
                offset, width = float(door["offset"]), float(door["w"])
                top = min(float(door["h"]), height)
                if offset - width / 2 < -0.01 or offset + width / 2 > length + 0.01:
                    self.note(f"{name}: 문이 가벽 밖으로 나감 (offset, w 확인)")
                low, high = max(0.0, offset - width / 2), min(length, offset + width / 2)
                if high > low:
                    gaps.append((low, high, 0.0, top))
                    door_area = (high - low) * top
            parts.append({"id": name, "p1": p1, "p2": p2, "length": length, "h": height, "thickness": thickness,
                          "gaps": gaps, "area": length * height - door_area,
                          "coefficient": self.material("wall", material, name)})
        return parts

    def wall_occluders(self):
        """가림 상자: 가벽(문 자리는 비움)과 방 안 기존 벽(inner, 문·창은 닫혀 있다고 봄)."""
        boxes = []
        for part in self.partitions:
            boxes += [({"id": part["id"], "type": "wall"}, box)
                      for box in wall_boxes(part["p1"], part["p2"], part["h"], part["thickness"], part["gaps"])]
        for wall in self.walls:
            if self.inner(wall):
                p1, p2 = (tuple(float(v) for v in wall[k]) for k in ("p1", "p2"))
                thickness = float(wall.get("thickness") or PARTITION_THICKNESS)
                boxes += [({"id": wall.get("id"), "type": "wall"}, box)
                          for box in wall_boxes(p1, p2, self.wall_height(wall), thickness)]
        return boxes

    def kitchen_grid(self):
        """가벽 뒤 주방 칸: 가벽(문 무시)으로 나뉜 바닥 칸 덩어리 중 가장 큰 것(홀)이 아닌 곳.
        돌려주는 값: (원점, (행, 열), 주방 여부 배열) 또는 가벽이 없으면 None."""
        if not self.partitions:
            return None
        xs0, ys0 = (min(v) for v in zip(*self.polygon))
        xs1, ys1 = (max(v) for v in zip(*self.polygon))
        cols, rows = math.ceil((xs1 - xs0) / CELL - 1e-9), math.ceil((ys1 - ys0) / CELL - 1e-9)
        gx, gy = np.meshgrid(xs0 + (np.arange(cols) + 0.5) * CELL, ys0 + (np.arange(rows) + 0.5) * CELL)
        valid = inside(self.polygon, gx.ravel(), gy.ravel()).reshape(rows, cols)
        segments = [(part["p1"], part["p2"]) for part in self.partitions]
        label = np.full((rows, cols), -1)
        sizes = []
        for r0 in range(rows):
            for c0 in range(cols):
                if not valid[r0, c0] or label[r0, c0] >= 0:
                    continue
                label[r0, c0] = len(sizes)
                stack, size = [(r0, c0)], 0
                while stack:
                    r, c = stack.pop()
                    size += 1
                    for r2, c2 in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
                        if not (0 <= r2 < rows and 0 <= c2 < cols) or not valid[r2, c2] or label[r2, c2] >= 0:
                            continue
                        a, b = (gx[r, c], gy[r, c]), (gx[r2, c2], gy[r2, c2])
                        if any(segments_cross(a, b, p, q) for p, q in segments):
                            continue
                        label[r2, c2] = label[r0, c0]
                        stack.append((r2, c2))
                sizes.append(size)
        kitchen = valid & (label != int(np.argmax(sizes))) if sizes else valid & False
        if not kitchen.any():
            self.note("가벽이 막는 주방 칸이 없음 (가벽 위치 확인)")
        return (xs0, ys0), (rows, cols), kitchen

    def in_kitchen(self, xy):
        """점 (x, y) 들이 가벽 뒤 주방 칸에 있는지."""
        xy = np.asarray(xy, float).reshape(-1, 2)
        if not self.kitchen:
            return np.zeros(len(xy), dtype=bool)
        (x0, y0), (rows, cols), kitchen = self.kitchen
        c = np.floor((xy[:, 0] - x0) / CELL).astype(int)
        r = np.floor((xy[:, 1] - y0) / CELL).astype(int)
        ok = (r >= 0) & (r < rows) & (c >= 0) & (c < cols)
        result = np.zeros(len(xy), dtype=bool)
        result[ok] = kitchen[r[ok], c[ok]]
        return result

    def material(self, surface, value, where):
        value = MERGED_MATERIAL.get(value, value)
        if value in self.tables.material and value.startswith(surface + "_"):
            return self.tables.material[value]
        default = DEFAULT_MATERIAL[surface]
        self.note(f"{where}: 재질 '{value}' → 기본값 {default} 사용, 확인 필요")
        return self.tables.material[default]

    def surface_absorption(self):
        total = self.floor_area * self.material("floor", self.surfaces.get("floor"), "바닥")
        total = total + self.floor_area * self.material("ceiling", self.surfaces.get("ceiling"), "천장")
        ids = set()
        for wall in self.walls:
            ids.add(wall.get("id"))
            sides = self.sides(wall)
            length = math.dist(wall["p1"], wall["p2"])
            gross = length * self.wall_height(wall)
            opened = 0.0
            for opening in (o for o in self.openings if o.get("wall") == wall.get("id")):
                if opening_kind(opening) is None:
                    self.note(f"{opening.get('id')}: 문·창·유리 전면이 아니어서 계산에서 빠짐")
                    continue
                w, h = float(opening["w"]), float(opening["h"])
                if opening.get("offset") is not None:
                    offset = float(opening["offset"])
                    if offset - w / 2 < -0.01 or offset + w / 2 > length + 0.01:
                        self.note(f"{opening.get('id')}: 벽 밖으로 나감 (offset, w 확인)")
                if float(opening.get("sill") or 0) + h > self.wall_height(wall) + 0.01:
                    self.note(f"{opening.get('id')}: 벽보다 높음 (sill, h 확인)")
                opened += w * h
                total = total + sides * w * h * self.opening_material(opening)
            if opened > gross + 1e-6:
                self.note(f"{wall.get('id')}: 문·창 넓이가 벽보다 큼")
            total = total + sides * max(0.0, gross - opened) * self.material("wall", wall.get("material"), wall.get("id"))
        for part in self.partitions:  # 가벽 양면
            total = total + 2 * part["area"] * part["coefficient"]
        for opening in self.openings:
            if opening.get("wall") not in ids:
                self.note(f"{opening.get('id')}: 연결된 벽이 없어 계산에서 빠짐")
        if self.missing_wall:
            total = total + self.missing_wall * self.height * self.tables.material[DEFAULT_MATERIAL["wall"]]
        return total

    def opening_material(self, opening):
        if opening_kind(opening) in ("window", "glass_front") or opening.get("glazed") is True:
            return self.tables.material["wall_glass"]
        if opening.get("glazed") is None:
            self.note(f"{opening.get('id')}: glazed 값이 없어 나무문으로 계산")
        return self.tables.wooden_door

    def model_row(self, obj):
        """가구 model 의 흡음값 행. model 이 없거나 표의 종류와 다르면 None (종류별 기본값을 씀)."""
        model = obj.get("model")
        if not model:
            return None
        if model not in self.tables.model and model in self.tables.legacy_model:
            new = self.tables.legacy_model[model]
            self.note(f"{obj.get('id')}: 옛 모델 ID '{model}' 를 '{new}' 로 읽음 (ID 명세 v2.0)")
            model = new
        row = self.tables.model.get(model)
        if row is None or row["type"] != obj.get("type"):
            self.note(f"{obj.get('id')}: {obj.get('type')} 의 모델 '{model}' 흡음값이 없어 종류별 기본값 사용")
            return None
        return row

    def seat_key(self, obj):
        row = self.model_row(obj)
        return row["좌석_키"] if row and row["좌석_키"] else SEATING[obj["type"]][0]

    def surface_of(self, obj, default_key):
        """상판·선반의 (흡음 계수, 이름). 모델에 면 값이 없으면 기본 계수."""
        row = self.model_row(obj)
        if row and row["면_DB키"]:
            return self.tables.db[row["면_DB키"]], row["면_DB키"]
        return self.tables.item[default_key], default_key

    def item_absorption(self):
        """빈 가구와 기둥의 흡음량."""
        total = np.zeros(6)
        floor = self.material("floor", self.surfaces.get("floor"), "바닥")
        for obj in self.furniture + self.columns:
            kind = obj.get("type")
            if kind in NO_EFFECT:
                continue
            if kind not in set(SEATING) | set(TABLE_TOPS) | set(SOLIDS) | {"curtain", "rug"}:
                self.note(f"{obj.get('id')}: 알 수 없는 종류 '{kind}' → 계산에서 제외")
                continue
            if kind in SEATING:
                key = self.seat_key(obj)
                total = total + seat_count(obj) * self.tables.item[key]
                self.note(f"{kind}: 좌석 흡음값 {key} 사용")
            if kind in TABLE_TOPS:
                size = obj.get("top_size")
                if not size:
                    box = box_of(obj)
                    size = TABLE_TOPS[kind] or (box.w, box.d)
                    if TABLE_TOPS[kind]:
                        self.note(f"{kind}: top_size 가 없어 상판 {size[0]}×{size[1]}m 로 가정")
                total = total + float(size[0]) * float(size[1]) * self.surface_of(obj, "absorb_table")[0]
            if kind in SOLIDS:
                key, faces = SOLIDS[kind]
                box = box_of(obj)
                sides = 2 * (box.w + box.d) * box.h
                coefficient, used = self.surface_of(obj, key)
                total = total + (sides if faces == "sides" else box.w * box.d + sides) * coefficient
                self.note(f"{kind}: 겉넓이 × {'기본 계수' if used == key else used + ' 계수'} 사용")
            if kind == "curtain":
                box = box_of(obj)
                total = total + max(box.w, box.d) * box.h * self.tables.item["absorb_curtain"]
            if kind == "rug":  # 러그는 그 넓이만큼 바닥을 대신한다
                box = box_of(obj)
                total = total + box.w * box.d * (self.tables.item["absorb_rug"] - floor)
        return total

    def people_absorption(self, share):
        if self.seats is not None:  # 좌석의 furniture 로 가구의 model 을 찾는다
            owners = {o["id"]: o for o in self.furniture if o.get("id") is not None}
            keys = []
            for seat in self.seats:
                owner = owners.get(seat.get("furniture"))
                if owner is not None and owner.get("type") == seat["seat_type"]:
                    keys.append(self.seat_key(owner))
                    continue
                if any(o.get("model") and o.get("type") in SEATING for o in self.furniture):
                    self.note(f"좌석 {seat.get('id')}: 같은 종류의 가구와 연결되지 않아 손님 흡음은 좌석 종류 기본값")
                keys.append(SEATING[seat["seat_type"]][0])
        else:
            keys = [self.seat_key(o) for o in self.furniture if o.get("type") in SEATING
                    for _ in range(seat_count(o))]
        return sum((share * self.tables.item[k + "_person"] for k in keys), np.zeros(6))

    def seat_positions(self):
        if self.seats is not None:
            return [(float(s["pos"][0]), float(s["pos"][1])) for s in self.seats]
        return [p for o in self.furniture if o.get("type") in SEATING for p in seat_points(o)]

    def absorption(self, share):
        return self.surface_absorption() + self.item_absorption() + self.people_absorption(share)

    def rt60(self, absorption):
        mean = np.minimum(absorption / self.surface_area, 0.95)
        return 0.161 * self.volume / (-self.surface_area * np.log(1 - mean))


def blocked_by(source, points, box):
    """스피커에서 각 점(귀 높이)으로 가는 선분이 상자를 지나는지 (3D, 회전 반영)."""
    start = np.array([*box.to_local(source[:2]), source[2]])
    ends = np.column_stack([box.to_local(points[:, :2]), points[:, 2]])
    low = np.array([-box.w / 2, -box.d / 2, box.bottom])
    high = np.array([box.w / 2, box.d / 2, box.bottom + box.h])
    delta = ends - start
    safe = np.where(np.abs(delta) < 1e-12, 1e-12, delta)
    a, b = (low - start) / safe, (high - start) / safe
    enter = np.minimum(a, b).max(axis=1)
    leave = np.maximum(a, b).min(axis=1)
    return (leave >= np.maximum(enter, 0.0) + 1e-9) & (enter <= 1.0)


def speakers_of(room, candidate, q_mode):
    speakers = []
    exposed = room.surfaces.get("ceiling") == "ceiling_exposed"
    for spk in candidate.get("speakers", []):
        spec = room.tables.speaker.get(spk.get("model"))
        if spec is None:
            raise ValueError(f"스피커 {spk.get('id')}: 사양표에 없는 model '{spk.get('model')}'")
        mount = spk.get("mount", spec["형태"])
        if mount != spec["형태"]:
            room.note(f"{spk.get('id')}: mount '{mount}' 가 사양표 형태 '{spec['형태']}' 와 다름")
        pos = [float(v) for v in spk["pos"]]
        if len(pos) == 2:
            height = (room.height - 0.3 if exposed else room.height) if mount == "ceiling" \
                else min(2.5, room.height - 0.3)
            pos.append(height)
            room.note(f"{spk.get('id')}: 높이를 규칙으로 {height:.2f}m 로 정함")
        if spk.get("power_w") is None:
            power = DEFAULT_POWER_W
            room.note(f"{spk.get('id')}: power_w 가 없어 기본값 {DEFAULT_POWER_W}W 사용")
        else:
            power = float(spk["power_w"])
        if power <= 0:
            raise ValueError(f"스피커 {spk.get('id')}: power_w 는 0보다 커야 함")
        gain = 0.0 if spk.get("gain_db") is None else float(spk["gain_db"])  # 누적값
        if not math.isfinite(gain):
            raise ValueError(f"스피커 {spk.get('id')}: gain_db 는 숫자여야 함")
        if not GAIN_RANGE[0] <= gain <= GAIN_RANGE[1]:
            room.note(f"{spk.get('id')}: gain_db {gain:g} 가 범위 "
                      f"{GAIN_RANGE[0]:g}~{GAIN_RANGE[1]:+g} 밖 (받은 값으로 계산)")
        power *= 10 ** (gain / 10)
        if power > float(spec["연속허용전력_W"]):
            room.note(f"{spk.get('id')}: power_w 가 연속 허용 전력을 넘음")
        q = float(spec["Q_팀문서"] if q_mode == "team" else spec["Q_지향각계산"])
        lw = float(spec["감도_dB_1W_1m"]) + 10 * math.log10(power) + 11 - 10 * math.log10(q)
        speakers.append({"id": spk.get("id"), "pos": np.array(pos), "q": q, "lw": lw})
    return speakers


def levels(room, speakers, points, absorption, direct_only=False):
    """각 점의 대표 음압(dB): 500Hz 와 1kHz 의 에너지 평균. direct_only 는 반사음을 뺀 값."""
    geometry = []
    for spk in speakers:
        blocked = np.zeros(len(points), dtype=bool)
        for _, box in room.boxes:
            blocked |= blocked_by(spk["pos"], points, box)
        r2 = np.maximum(((points - spk["pos"]) ** 2).sum(axis=1), 0.25)
        geometry.append((spk, np.where(blocked, BLOCKED, 1.0), r2))
    energy = np.zeros(len(points))
    for band in MID:
        mean = min(absorption[band] / room.surface_area, 0.95)
        constant = room.surface_area * mean / (1 - mean)
        for spk, g, r2 in geometry:
            reflected = 0.0 if direct_only else 4 / constant
            energy += 10 ** (spk["lw"] / 10) * (spk["q"] * g / (4 * math.pi * r2) + reflected)
    return 10 * np.log10(energy / len(MID))


def inside(polygon, xs, ys):
    result = np.zeros(xs.shape, dtype=bool)
    for (x1, y1), (x2, y2) in zip(polygon, polygon[1:] + polygon[:1]):
        if y1 == y2:
            continue
        crosses = (y1 > ys) != (y2 > ys)
        result ^= crosses & (xs < (x2 - x1) * (ys - y1) / (y2 - y1) + x1)
    return result


def distance_to_segment(points, a, b):
    a, b = np.array(a, float), np.array(b, float)
    ab = b - a
    t = np.clip((points - a) @ ab / max(ab @ ab, 1e-12), 0, 1)
    return np.linalg.norm(points - (a + t[:, None] * ab), axis=1)


def analyse(space, candidate, tables, purpose=None, q_mode="team", occupancy="occ_weekday", direct_heatmap=False):
    """direct_heatmap: 히트맵만 반사음을 뺀 값으로 (울림이 크면 전체 값은 어디나 비슷해 스피커 자리가 안 드러남)."""
    candidate_id = candidate.get("candidate_id")
    if not isinstance(candidate_id, str) or not candidate_id:
        raise ValueError("배치 후보에 candidate_id 가 없음")
    room = Room(space, candidate, tables)
    if not re.fullmatch(r"[a-z][a-z0-9_]*", candidate_id):
        room.note(f"candidate_id '{candidate_id}' 는 소문자로 적기로 함")
    base_version = candidate.get("base_version")
    space_version = space.get("meta", {}).get("version")
    if base_version is None:
        room.note("후보에 base_version 이 없어 결과에 null 로 기록")
    elif type(base_version) is not int:
        raise ValueError(f"base_version 은 정수여야 함: {base_version!r}")
    elif space_version is None:
        room.note("공간 JSON 에 meta.version 이 없어 base_version 을 대조하지 못함")
    elif base_version != space_version:
        room.note(f"base_version {base_version} 이 공간 JSON 버전 {space_version} 과 다름: 후보를 확인")
    revision = candidate.get("revision")  # C1 이 후보를 바꿀 때마다 +1 (공간 스키마 v1.6)
    if revision is None:
        room.note("후보에 revision 이 없어 candidate_revision 을 null 로 기록")
    elif type(revision) is not int or revision < 1:
        raise ValueError(f"revision 은 1 이상의 정수여야 함: {revision!r}")
    result = {"candidate_id": candidate_id, "base_version": base_version, "candidate_revision": revision,
              "q_mode": q_mode, "heatmap_occupancy": occupancy, "rt60": {}, "warnings": []}
    for name, share in OCCUPANCY.items():
        rt = room.rt60(room.absorption(share))
        result["rt60"][name] = {"bands": dict(zip(BANDS, np.round(rt, 2).tolist())),
                                "mid": round(float(rt[list(MID)].mean()), 2)}
    limit = RT_LIMIT[purpose]
    result["rt60_limit"] = limit
    for name, value in result["rt60"].items():
        if value["mid"] > limit:
            result["warnings"].append(
                {"code": "rt60_over", "occupancy": name, "value": value["mid"], "limit": limit})
    seats = room.seat_positions()
    result["seat_count"] = len(seats)

    speakers = speakers_of(room, candidate, q_mode)
    heatmap = None
    if not speakers:
        room.note("스피커가 없어 음압은 계산하지 않음")
    else:
        absorption = room.absorption(OCCUPANCY[occupancy])
        xs0, ys0 = (min(v) for v in zip(*room.polygon))
        xs1, ys1 = (max(v) for v in zip(*room.polygon))
        cols, rows = math.ceil((xs1 - xs0) / CELL - 1e-9), math.ceil((ys1 - ys0) / CELL - 1e-9)
        gx, gy = np.meshgrid(xs0 + (np.arange(cols) + 0.5) * CELL, ys0 + (np.arange(rows) + 0.5) * CELL)
        flat = np.column_stack([gx.ravel(), gy.ravel()])
        valid = inside(room.polygon, gx.ravel(), gy.ravel())
        for obj, box in room.boxes:
            if obj["type"] in ("column", "wall"):
                valid &= ~box.contains(flat)
        points = np.column_stack([flat, np.full(len(flat), EAR)])
        grid = np.full(len(flat), np.nan)
        grid[valid] = levels(room, speakers, points[valid], absorption, direct_heatmap)
        values = [[None if math.isnan(v) else round(float(v), 1) for v in row]
                  for row in grid.reshape(rows, cols)]
        heatmap = {"candidate_id": candidate_id, "base_version": base_version, "candidate_revision": revision,
                   "unit": "dB", "band": "500-1000Hz", "height": EAR,
                   "occupancy": occupancy, "origin": [xs0, ys0], "cell": CELL, "cols": cols, "rows": rows,
                   "min": round(float(np.nanmin(grid)), 1), "max": round(float(np.nanmax(grid)), 1),
                   "values": values}
        if seats:
            at = np.array([(x, y, EAR) for x, y in seats])
            seat = levels(room, speakers, at, absorption)
            spread = float(seat.max() - seat.min())
            result["seats"] = {"min": round(float(seat.min()), 1), "max": round(float(seat.max()), 1),
                               "mean": round(float(seat.mean()), 1), "std": round(float(seat.std()), 2),
                               "spread": round(spread, 1),
                               # 참고 지표: 반사음을 빼면 스피커 위치의 차이가 드러남. 경고에는 쓰지 않음
                               "direct_spread": round(float(np.ptp(levels(room, speakers, at, absorption, True))), 1)}
            if result["seats"]["spread"] > SPREAD_LIMIT:  # 기록하는 값(소수 1자리)으로 판단
                result["warnings"].append(
                    {"code": "seat_spread_over", "value": result["seats"]["spread"], "limit": SPREAD_LIMIT})
        result["wall_levels"] = {}
        for wall in room.walls:
            near = valid & (distance_to_segment(flat, wall["p1"], wall["p2"]) <= MID_WALL_DISTANCE)
            if near.any():
                mean = 10 * np.log10(np.mean(10 ** (grid[near] / 10)))
                result["wall_levels"][wall.get("id")] = round(float(mean), 1)
    result["notes"] = room.notes
    return result, heatmap, room, speakers


def speaker_count(area, height):
    """천장 스피커 대수: 한 대가 맡는 간격 s = 2 × (천장 높이 − 귀 높이), 넓이 / s² 를 올림."""
    if area < 15:
        return 1
    spacing = 2 * max(height - EAR, 1.0)
    return int(min(PLACE_MAX, max(2, math.ceil(area / spacing ** 2 - 1e-9))))


def place_candidates(room):
    """천장 위치 후보 (x, y): 방 안, 벽에서 PLACE_WALL_GAP, 기둥에서 PLACE_COLUMN_GAP 이상."""
    xs0, ys0 = (min(v) for v in zip(*room.polygon))
    xs1, ys1 = (max(v) for v in zip(*room.polygon))
    xs = np.arange(xs0 + PLACE_STEP / 2, xs1, PLACE_STEP)
    ys = np.arange(ys0 + PLACE_STEP / 2, ys1, PLACE_STEP)
    gx, gy = np.meshgrid(xs, ys)
    flat = np.column_stack([gx.ravel(), gy.ravel()])
    keep = inside(room.polygon, flat[:, 0], flat[:, 1])
    for a, b in zip(room.polygon, room.polygon[1:] + room.polygon[:1]):
        keep &= distance_to_segment(flat, a, b) >= PLACE_WALL_GAP - 1e-9
    for column in room.columns:
        box = box_of(column)
        grown = Box(box.x, box.y, box.bottom, box.w + 2 * PLACE_COLUMN_GAP, box.d + 2 * PLACE_COLUMN_GAP, box.h)
        keep &= ~grown.contains(flat)
    inner = [(w["p1"], w["p2"]) for w in room.walls if room.inner(w)]
    for a, b in inner + [(p["p1"], p["p2"]) for p in room.partitions]:  # 방 안 벽·가벽도 벽처럼 띄움
        keep &= distance_to_segment(flat, a, b) >= PLACE_WALL_GAP - 1e-9
    keep &= ~room.in_kitchen(flat)  # 가벽 뒤 주방에는 놓지 않음
    return flat[keep]


def listen_points(room):
    """맞출 곳: 좌석, 좌석이 없으면 방 안 0.5m 격자 (귀 높이)."""
    seats = room.seat_positions()
    if seats:
        behind = room.in_kitchen(seats)
        if behind.any():
            room.note(f"가벽 뒤 주방에 좌석 {int(behind.sum())}석이 있어 맞출 곳에서 뺌")
            seats = [s for s, b in zip(seats, behind) if not b]
    if seats:
        return np.array([(x, y, EAR) for x, y in seats]), "seats"
    flat = place_candidates(room)  # 벽·기둥에서 떨어진 바닥 점
    return np.column_stack([flat, np.full(len(flat), EAR)]), "floor"


def place_speakers(space, candidate, tables, q_mode="team", occupancy="occ_weekday", target=TARGET_DB,
                   count=None, most=None):
    """후보에 천장 스피커를 자동으로 놓는다. 돌려주는 speakers 는 후보 speakers[] 와 같은 모양.

    count 를 주면 그 대수로, most 를 주면 1)의 대수를 그만큼까지만 놓는다.
    필요한 대수보다 적으면 차이를 줄이는 대신 가장 작게 들리는 자리를 키운다 (차이만 보면 모든 자리에서 먼 구석이 뽑힘).
    1) 대수: speaker_count  2) 처음 위치: 맞출 곳을 n 묶음으로 나눈 가운데(k-평균, 무작위 없음)
    3) 한 대씩 다른 후보 위치로 옮겨 보며 직접음 차이(최대−최소)가 줄면 옮김  4) 좌석 평균이 target 이 되게 power_w
    """
    room = Room(space, {**candidate, "speakers": []}, tables)
    exposed = room.surfaces.get("ceiling") == "ceiling_exposed"
    z = room.height - 0.3 if exposed else room.height
    places = place_candidates(room)
    if len(places) == 0:
        raise ValueError("스피커를 놓을 천장 자리가 없음 (방이 너무 좁음)")
    hall = room.floor_area - room.kitchen_area  # 가벽 뒤 주방은 빼고 셈
    need = speaker_count(hall, room.height)
    n = min(count or min(need, most or PLACE_MAX), len(places))
    few = n < need
    points, kind = listen_points(room)
    model = CEILING_MODELS[0] if room.height <= 4.0 else CEILING_MODELS[1]
    q = float(tables.speaker[model]["Q_팀문서" if q_mode == "team" else "Q_지향각계산"])

    sources = np.column_stack([places, np.full(len(places), z)])
    direct = np.empty((len(places), len(points)))  # 후보 위치마다 맞출 곳의 직접음 (1W 기준 비율)
    for i, source in enumerate(sources):
        blocked = np.zeros(len(points), dtype=bool)
        for _, box in room.boxes:
            blocked |= blocked_by(source, points, box)
        r2 = np.maximum(((points - source) ** 2).sum(axis=1), 0.25)
        direct[i] = q * np.where(blocked, BLOCKED, 1.0) / (4 * math.pi * r2)

    def cost(chosen):
        level = 10 * np.log10(direct[chosen].sum(axis=0))
        if few:
            return round(-float(level.min()), 6), round(float(level.std()), 6)
        return round(float(np.ptp(level)), 6), round(float(level.std()), 6)

    def spread(chosen):
        return round(float(np.ptp(10 * np.log10(direct[chosen].sum(axis=0)))), 6)

    # 처음 위치: 맞출 곳을 k-평균으로 n 묶음 (처음 중심은 좌표 순서로 고르게 뽑음 → 같은 입력이면 같은 결과)
    xy = points[:, :2]
    order = np.lexsort((xy[:, 0], xy[:, 1]))
    centers = xy[order[np.linspace(0, len(xy) - 1, n).round().astype(int)]].astype(float)
    for _ in range(20):
        label = ((xy[:, None] - centers[None]) ** 2).sum(axis=2).argmin(axis=1)
        moved = np.array([xy[label == k].mean(axis=0) if (label == k).any() else centers[k] for k in range(n)])
        if np.allclose(moved, centers):
            break
        centers = moved
    chosen = []
    for center in centers:
        near = np.argsort(((places - center) ** 2).sum(axis=1), kind="stable")
        free = [int(i) for i in near if int(i) not in chosen
                and all(math.dist(places[i], places[j]) >= PLACE_SPACING for j in chosen)]
        chosen.append(free[0] if free else next(int(i) for i in near if int(i) not in chosen))
    first = chosen
    best = cost(chosen)
    for _ in range(PLACE_ROUNDS):
        improved = False
        for k in range(n):
            others = chosen[:k] + chosen[k + 1:]
            for i in range(len(places)):
                if i in chosen or any(math.dist(places[i], places[j]) < PLACE_SPACING for j in others):
                    continue
                trial = others[:k] + [i] + others[k:]
                score = cost(trial)
                if score < best:
                    best, chosen, improved = score, trial, True
        if not improved:
            break

    absorption = room.absorption(OCCUPANCY[occupancy])
    notes = [f"{n}대: 넓이 {hall:.1f}㎡, 천장 {room.height:g}m"
             + (" (노출 천장, 높이 −0.3m)" if exposed else "")
             + (f", 가벽 뒤 주방 {room.kitchen_area:.1f}㎡ 뺌" if room.kitchen_area else ""),
             f"맞춘 곳: {'좌석 ' + str(len(points)) + '석' if kind == 'seats' else '좌석이 없어 바닥 격자'}"]
    for model in CEILING_MODELS[CEILING_MODELS.index(model):]:
        spec = tables.speaker[model]
        placed = [{"id": f"speaker_{k}", "model": model, "mount": "ceiling",
                   "pos": [round(float(places[i][0]), 2), round(float(places[i][1]), 2), round(z, 2)],
                   "power_w": 1.0, "gain_db": 0} for k, i in enumerate(chosen)]
        test = Room(space, {**candidate, "speakers": placed}, tables)
        level = levels(test, speakers_of(test, {"speakers": placed}, q_mode), points, absorption)
        mean = 10 * math.log10(np.mean(10 ** (level / 10)))
        power = float(f"{10 ** ((target - mean) / 10):.4g}")
        if power <= float(spec["연속허용전력_W"]):
            break
        notes.append(f"{model}: 목표 {target:g}dB 에 {power:g}W 필요, 연속 허용 {spec['연속허용전력_W']}W 초과")
    for spk in placed:
        spk["power_w"] = power
    old = [s.get("id") for s in candidate.get("speakers", [])]
    if old:
        notes.append(f"후보에 있던 스피커 {len(old)}대를 바꿈: {old}")
    notes += [text for text in room.notes if "주방" in text]  # 주방 좌석·막지 못하는 가벽 알림
    report = {"count": n, "model": model, "mount": "ceiling", "target_db": target, "fit": kind,
              "direct_spread_start": spread(first), "direct_spread_end": spread(chosen), "notes": notes}
    return placed, report


# 울림을 줄이는 안내: 천장에 흡음 타일을 붙인다고 보고 목표에 드는 가장 작은 넓이를 찾음
ABSORB_TILE = "ceiling_fissured_tile"  # pyroomacoustics 표의 흡음 천장 타일
ABSORB_MAX_SHARE = 0.8  # 조명·환기구·설비 자리를 빼고 붙일 수 있다고 보는 천장 비율 (가정)


def absorb_plan(space, candidate, tables, purpose=None, occupancy="occ_weekday"):
    """울림 시간이 목표보다 길면, 목표에 들게 하는 천장 흡음 타일 넓이(1㎡ 단위). 목표 안이면 None.

    타일을 붙인 만큼 지금 천장 재질이 가려진다고 보고 흡음량을 바꿔 넣는다. 방 크기와 손님 수는 그대로.
    reached 가 False 면 붙일 수 있는 만큼 다 붙여도 목표에 못 드는 것.
    """
    room = Room(space, candidate, tables)
    absorption = room.absorption(OCCUPANCY[occupancy])
    limit = RT_LIMIT[purpose]

    def mid(total):
        return round(float(room.rt60(total)[list(MID)].mean()), 2)

    before = mid(absorption)
    if before <= limit:
        return None
    gain = tables.db[ABSORB_TILE] - room.material("ceiling", room.surfaces.get("ceiling"), "천장")
    if gain[list(MID)].min() <= 0:
        return None  # 지금 천장이 이미 더 잘 흡음함
    most = max(1, math.floor(room.floor_area * ABSORB_MAX_SHARE))
    area = next((m2 for m2 in range(1, most + 1) if mid(absorption + m2 * gain) <= limit), most)
    after = mid(absorption + area * gain)
    return {"material": ABSORB_TILE, "area_m2": area, "ceiling_m2": round(float(room.floor_area), 1),
            "rt60_before": before, "rt60_after": after, "limit": limit, "reached": after <= limit}


def describe(warning):
    """경고를 터미널에 보일 문장으로. 사장님께 보이는 문구는 통합 ID 명세가 정한다."""
    if warning["code"] == "rt60_over":
        return (f"울림 시간({OCCUPANCY_NAMES[warning['occupancy']]}) {warning['value']}초 > "
                f"목표 {warning['limit']}초: 흡음재 필요")
    return f"좌석 음압 차이 {warning['value']}dB > {warning['limit']}dB: 스피커 위치 조정"


def draw(path, heatmap, room, speakers, low, high):
    scale = 28 / CELL  # 1m 당 픽셀
    ox, oy = heatmap["origin"]
    width = int(heatmap["cols"] * CELL * scale) + 40
    height = int(heatmap["rows"] * CELL * scale) + 80
    image = Image.new("RGB", (width, height), "white")
    pen = ImageDraw.Draw(image)

    def at(x, y):  # y 가 위로 가도록 뒤집는다
        return 20 + (x - ox) * scale, 20 + (oy + heatmap["rows"] * CELL - y) * scale

    stops = np.array([[44, 62, 140], [52, 152, 160], [240, 214, 90], [214, 69, 50]], float)

    def color(v):
        t = 0.5 if high <= low else min(max((v - low) / (high - low), 0), 1)
        i = min(int(t * 3), 2)
        return tuple(int(c) for c in stops[i] + (stops[i + 1] - stops[i]) * (t * 3 - i))

    for r, row in enumerate(heatmap["values"]):
        for c, v in enumerate(row):
            if v is not None:
                x, y = ox + c * CELL, oy + r * CELL
                pen.rectangle([at(x, y + CELL), at(x + CELL, y)], fill=color(v))
    pen.polygon([at(*p) for p in room.polygon], outline="black")
    for obj, box in room.boxes:
        wall = obj.get("type") == "wall"  # 가벽·방 안 벽은 채워서
        pen.polygon([at(*p) for p in box.corners()], outline=(40, 40, 40), fill=(40, 40, 40) if wall else None)
    for spk in speakers:
        px, py = at(spk["pos"][0], spk["pos"][1])
        pen.ellipse([px - 7, py - 7, px + 7, py + 7], fill="white", outline="black", width=2)
    base = height - 45
    for i in range(200):
        pen.line([(20 + i, base), (20 + i, base + 14)], fill=color(low + (high - low) * i / 199))
    pen.text((20, base + 18), f"{low:.1f} dB", fill="black")
    pen.text((170, base + 18), f"{high:.1f} dB", fill="black")
    pen.text((240, base), f"candidate {heatmap['candidate_id']}  (500-1000Hz, ear {EAR}m)", fill="black")
    image.save(path)


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="카페프리셋 음향 계산")
    parser.add_argument("space")
    parser.add_argument("candidates", nargs="+")
    parser.add_argument("--out", required=True)
    parser.add_argument("--purpose", choices=[k for k in RT_LIMIT if k])
    parser.add_argument("--q", choices=["team", "cone"], default="team")
    parser.add_argument("--occupancy", choices=list(OCCUPANCY), default="occ_weekday")
    parser.add_argument("--place", action="store_true",
                        help="스피커를 자동으로 놓고 계산 (후보의 speakers 를 바꿈, 바꾼 후보는 candidate_<id>_auto.json)")
    args = parser.parse_args(argv)

    def read(path):
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8-sig"))

    started = time.perf_counter()
    tables, space = Tables(), read(args.space)
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    candidates = [read(c) for c in args.candidates]
    if args.place:
        for i, candidate in enumerate(candidates):
            placed, report = place_speakers(space, candidate, tables, args.q, args.occupancy)
            candidates[i] = {**candidate, "speakers": placed}
            name = "".join(ch for ch in str(candidate.get("candidate_id")) if ch.isalnum() or ch in "-_") or "candidate"
            (out / f"candidate_{name}_auto.json").write_text(json.dumps(candidates[i], ensure_ascii=False, indent=2),
                                                             encoding="utf-8")
            print(f"== 자동 배치 {candidate.get('candidate_id')}: {report['count']}대 {report['model']}, "
                  f"power_w {placed[0]['power_w']}, 직접음 차이 {report['direct_spread_start']:.1f} → "
                  f"{report['direct_spread_end']:.1f}dB")
            for text in report["notes"]:
                print("   참고:", text)
    done = [analyse(space, c, tables, args.purpose, args.q, args.occupancy) for c in candidates]
    names = [d[0]["candidate_id"] for d in done]
    if len(set(names)) != len(names):
        raise SystemExit("후보 이름(candidate_id)이 겹침")
    maps = [d[1] for d in done if d[1]]
    if maps:  # 색 범위는 후보끼리 같게
        low, high = min(m["min"] for m in maps), max(m["max"] for m in maps)
    for result, heatmap, room, speakers in done:
        name = "".join(ch for ch in result["candidate_id"] if ch.isalnum() or ch in "-_") or "candidate"
        if heatmap:
            heatmap["min"], heatmap["max"] = low, high
            (out / f"heatmap_{name}.json").write_text(json.dumps(heatmap, ensure_ascii=False), encoding="utf-8")
            draw(out / f"heatmap_{name}.png", heatmap, room, speakers, low, high)
        (out / f"result_{name}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                                 encoding="utf-8")
        print(f"== 후보 {result['candidate_id']} (좌석 {result['seat_count']}석, Q={args.q})")
        print("   울림 시간(500Hz~1kHz):", {k: v["mid"] for k, v in result["rt60"].items()})
        if "seats" in result:
            print("   좌석 음압:", result["seats"])
            print("   벽 가까이 음압(추정):", result["wall_levels"])
        for warning in result["warnings"]:
            print("   경고:", describe(warning))
        for text in result["notes"]:
            print("   참고:", text)
    print(f"계산 시간 {time.perf_counter() - started:.2f}초 → {out}")


if __name__ == "__main__":
    main()
