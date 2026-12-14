"""JSON Schema 3개를 만든다. 값 목록의 기준은 아래 주석 (바뀌면 여기만 고치고 다시 실행)."""
import json, pathlib

OUT = pathlib.Path(__file__).resolve().parent.parent / "schemas"

# ---- 값 목록: 이름은 통합 ID 명세 v2.1, 스피커 모델은 음향VL_schema v4.2 기준 ----
FURNITURE = ["seat_single", "table_2", "table_4", "sofa", "armchair", "bar_stool", "bar_table", "shelf",
             "pendant_light", "plant", "partition", "rug", "curtain", "speaker"]
FIXED = ["counter", "showcase"]
FIXTURES = ["sprinkler", "detector", "extinguisher", "exit_sign", "aircon", "vent", "speaker"]
FLOOR = ["floor_tile", "floor_decotile", "floor_wood", "floor_concrete"]  # v1.8: floor_epoxy는 floor_concrete로 합침 (ID 명세 v1.10, 이슈 #43)
WALL = ["wall_paint", "wall_gypsum", "wall_brick", "wall_tile", "wall_glass", "wall_wood"]
CEIL = ["ceiling_exposed", "ceiling_tex", "ceiling_gypsum", "ceiling_wood"]
ZONES = ["window", "entrance", "counter", "inner", "column_side"]
AREA_TYPES = ["work", "window_area", "group", "quiet", "takeout"]
COLORS = ["white", "light_beige", "oak", "walnut", "cement_gray", "black", "sage_green", "olive",
          "terracotta", "burgundy", "mustard", "navy", "cognac"]  # v1.9: cognac (ID 명세 v2.0)
STYLES = ["white_minimal", "vintage_industrial", "modern"]  # v1.9: ID 명세 v2.0 (옛 nordic·industrial·vintage는 legacy_ids로 읽음)
WARNINGS = ["glass_sparse", "ceiling_uncertain", "area_mismatch", "occluded_wall", "low_coverage", "entrance_uncertain",
            "area_unknown"]  # v1.7: 주소로 전용면적을 못 찾음 (이름·문구는 통합 ID 명세, 병수)
REASONS = ["aisle_too_narrow", "entrance_blocked", "overlap_wall", "overlap_object", "blocked_by_column", "no_space",
           "out_of_zone", "fixed_object", "not_resizable", "material_not_allowed", "same_model", "out_of_range",
           "no_zone_seats", "no_speaker"]
SEAT_TYPES = ["table_2", "table_4", "seat_single", "sofa", "armchair", "bar_stool"]
SPEAKER_MODELS = ["dm5c", "dm8c", "dm3se", "dm5se"]  # 기준: 음향VL_schema v4.2 (12.07) values.md. 바뀌면 음향 목록에 맞춤
OPS = ["move", "add", "remove", "resize", "replace", "set_style", "set_color", "set_material", "set_light",
       "set_seats", "set_zone_target",
       "rotate"]  # v1.19: 가구 돌리기 (3D 버튼·앱이 C1에 바로 보냄, A.X 출력에는 아직 없음)

def nul(s): return {"anyOf": [s, {"type": "null"}]}
NUM = {"type": "number"}
NONNEG = {"type": "number", "minimum": 0}
POS = {"type": "number", "exclusiveMinimum": 0}
CONF = {"type": "number", "minimum": 0, "maximum": 1}
XY = {"type": "array", "items": NUM, "minItems": 2, "maxItems": 2}
XYZ = {"type": "array", "items": NUM, "minItems": 3, "maxItems": 3}
WD = {"type": "array", "items": POS, "minItems": 2, "maxItems": 2}
WDH = {"type": "array", "items": POS, "minItems": 3, "maxItems": 3}
POLY = {"type": "array", "items": XY, "minItems": 3}
def obj(props, required=None, extra=False):
    return {"type": "object", "properties": props, "required": required if required is not None else list(props),
            "additionalProperties": extra}
MODEL = {"type": "string", "pattern": "^[a-z0-9_]+_[wim]$"}  # v1.9: 스타일 글자 w·i·m (ID 명세 v2.0)
SOURCE = {"enum": ["vl", "user"]}  # v1.9: 값을 누가 정했나 (vl = VL 인식, user = 사장님이 앱에서 고침)
STEP = {"type": "integer", "minimum": -2, "maximum": 2}

space = {
 "$schema": "https://json-schema.org/draft/2020-12/schema",
 "$id": "space.schema.json", "title": "공간 JSON v1.15 (ID 명세 v2.2)",
 **obj({
  "meta": obj({"store_id": {"type": "string", "pattern": "^S[0-9]{2,}$"},
               "version": {"type": "integer", "minimum": 1},
               "source": {"enum": ["video", "synthetic", "manual"]},
               "recon": {"type": "string"},
               "scale_method": {"enum": ["furniture", "area", "wall_length", "synthetic", "none"]},  # none: v1.3, 전용면적 없음. furniture: v1.9 가구 크기로 맞춤
               "scale_k": {"type": "number", "minimum": 0.5, "maximum": 1.2},  # v1.7 선택: 전용면적 × k = 실제 바닥
               "created": {"type": "string"},
               "id_spec": {"type": "string"}, "schema": {"type": "string"}},
              required=["store_id", "version", "source", "recon", "scale_method", "created", "id_spec", "schema"]),
  "room": obj({"polygon": POLY, "area_m2": POS, "ceiling_h": POS, "ceiling_h_conf": CONF, "volume_m3": POS,
               "surfaces_area": obj({k: NONNEG for k in ("floor", "ceiling", "wall", "glass")}),
               "above": {"enum": ["residential", "commercial", "none", "unknown"]}}),
  "walls": {"type": "array", "minItems": 3, "items": obj({
      "id": {"type": "string", "pattern": "^wall_[0-9]+$"}, "p1": XY, "p2": XY, "h": POS, "thickness": POS,
      "material": nul({"enum": WALL + ["other"]}),
      "neighbor": nul({"enum": ["unit", "street", "corridor", "inner"]}), "conf": CONF,  # inner: v1.9 방 안 벽(기존 가벽·주방 벽)
      "material_source": nul(SOURCE)},
      required=["id", "p1", "p2", "h", "thickness", "material", "neighbor", "conf"])},
  "openings": {"type": "array", "items": {
      "type": "object", "additionalProperties": False,
      "required": ["id", "type", "wall", "offset", "w", "h", "sill", "conf"],
      "properties": {"id": {"type": "string", "pattern": "^(door|window|glass_front)_[0-9]+$"},
                     "type": {"enum": ["door", "window", "glass_front"]}, "wall": {"type": "string", "pattern": "^wall_[0-9]+$"},
                     "offset": NONNEG, "w": POS, "h": POS, "sill": NONNEG,
                     "is_entrance": {"type": "boolean"}, "glazed": {"type": "boolean"}, "conf": CONF},
      "if": {"properties": {"type": {"const": "door"}}}, "then": {"required": ["is_entrance", "glazed"]}}},
  "columns": {"type": "array", "items": obj({"id": {"type": "string", "pattern": "^column_[0-9]+$"},
                                             "center": XY, "size": WD, "h": POS, "conf": CONF})},
  "objects": {"type": "array", "items": obj({
      "id": {"type": "string", "pattern": "^[a-z0-9_]+_[0-9]+$"}, "type": {"enum": FURNITURE + FIXED},
      "model": nul(MODEL), "center": XYZ, "size": WDH, "rot_z": NUM, "color": nul({"enum": COLORS}),
      "top_size": nul(WD), "top_h": nul(POS), "conf": CONF,
      "placement_source": {"enum": ["generated", "observed", "user"]}},
      required=["id", "type", "model", "center", "size", "rot_z", "color", "conf"])},
  "surfaces": obj({"floor": nul({"enum": FLOOR + ["other"]}), "ceiling": nul({"enum": CEIL + ["other"]}),
                   "floor_conf": nul(CONF), "ceiling_conf": nul(CONF),
                   "floor_color": nul({"enum": COLORS}), "wall_color": nul({"enum": COLORS}),
                   "ceiling_color": nul({"enum": COLORS}),
                   "floor_source": nul(SOURCE), "ceiling_source": nul(SOURCE),
                   "floor_color_source": nul(SOURCE), "wall_color_source": nul(SOURCE),
                   "ceiling_color_source": nul(SOURCE)},  # 색 출처: v1.11 선택
                  required=["floor", "ceiling", "floor_conf", "ceiling_conf", "floor_color", "wall_color", "ceiling_color"]),
  "lighting": obj({"brightness": STEP, "warmth": STEP}),
  # v1.9: source(선택). source = "user"(사장님이 더함)면 위치를 몰라 pos·views·visible·conf가 null이어도 됨
  "fixtures": {"type": "array", "items": {
      **obj({"id": {"type": "string", "pattern": "^[a-z_]+_[0-9]+$"}, "type": {"enum": FIXTURES}, "pos": nul(XYZ),
             "views": nul({"type": "integer", "minimum": 0}), "visible": nul({"type": "integer", "minimum": 0}),
             "conf": nul(CONF), "source": nul(SOURCE)},
            required=["id", "type", "pos", "views", "visible", "conf"]),
      "if": {"properties": {"source": {"const": "user"}}, "required": ["source"]}, "then": {},
      "else": {"properties": {"pos": XYZ, "views": {"type": "integer"}, "visible": {"type": "integer"}}}}},
  "zones": {"type": "array", "items": obj({"id": {"enum": ZONES}, "polygon": POLY})},
  "building": obj({"address": nul({"type": "string", "minLength": 1}),  # v1.7 선택: 사장님 입력 주소
                   "use": nul({"type": "string"}), "floor": nul({"type": "integer"}),
                   "area_registered_m2": nul(POS), "violation": nul({"type": "boolean"})},
                  required=["use", "floor", "area_registered_m2", "violation"]),
  # v1.1: 사장님 입력 (점검 결과 형식 v0.1). 선택 필드. unknown = 사장님이 모른다고 답함, null = 아직 안 받음
  "user_input": obj({"toilet": nul({"enum": ["in_unit", "shared", "none", "unknown"]}),
                     "kitchen_partition": nul({"enum": ["yes", "no", "planned", "unknown"]}),
                     "water_supply": nul({"enum": ["public", "other", "unknown"]}),
                     "entrance_step": nul({"enum": ["none", "yes", "unknown"]}),
                     "district": nul({"type": "string", "minLength": 1})}),
  "quality": obj({"area_check_ratio": nul(POS), "warnings": {"type": "array", "items": {"enum": WARNINGS}, "uniqueItems": True}}),
 })
}

FURN_ITEM = obj({
    "id": {"type": "string", "pattern": "^[a-z0-9_]+_[0-9]+$"}, "type": {"enum": FURNITURE + FIXED},
    "model": nul(MODEL), "center": XYZ, "size": WDH, "rot_z": NUM, "seats": {"type": "integer", "minimum": 0},
    "color": nul({"enum": COLORS}), "top_size": nul(WD), "top_h": nul(POS),
    "model_source": nul(SOURCE)},
    required=["id", "type", "model", "center", "size", "rot_z", "seats", "color"])
space["required"].remove("user_input")  # v1.1 선택 필드
space['properties']['kitchen'] = obj({
    'counter_id': {'type': 'string'}, 'polygon': POLY,
    'entry': {'type': 'array', 'items': XY, 'minItems': 2, 'maxItems': 2},
    'profile': {'enum': ['coffee_basic', 'coffee_large']}, 'staff_count': {'const': 1},
    'service_span': XY,
    'screens': {'type': 'array', 'items': obj({
        'id': {'type': 'string', 'pattern': '^new_wall_[0-9]+$'},
        'kind': {'const': 'kitchen'}, 'p1': XY, 'p2': XY,
        'h': POS, 'thickness': POS, 'material': {'enum': WALL}, 'door': {'type': 'null'}})}
})  # v1.13 선택: 기존 장면·스타일별 사용자 상태는 그대로 유효
space['properties']['kitchen']['properties'].update({
    'equipment_side': {'enum': ['rear', 'counter']},
    'entry_approach': POLY,
})  # v1.14 선택: 후면 장비 줄 / 하부 장비 통합, 직원 출입 앞 예약
candidate = {
 "$schema": "https://json-schema.org/draft/2020-12/schema",
 "$id": "candidate.schema.json", "title": "배치 후보 JSON v1.15 (ID 명세 v2.2)",
 **obj({
  "candidate_id": {"enum": ["a", "b", "c"]}, "store_id": {"type": "string"},
  "base_version": {"type": "integer", "minimum": 1}, "style": {"enum": STYLES},
  "revision": {"type": "integer", "minimum": 1},  # v1.6 선택 필드: C1이 이 후보를 바꿀 때마다 +1
  "mods": {"type": "array", "items": {"enum": ["brighter", "cozier", "premium", "minimal", "natural", "quieter", "livelier"]}, "uniqueItems": True},
  "furniture": {"type": "array", "items": FURN_ITEM},
  "seats": {"type": "array", "items": obj({
      "id": {"type": "string", "pattern": "^s_[0-9]{2,}$"}, "pos": XY, "zone": {"enum": ZONES},
      "area_type": nul({"enum": AREA_TYPES}), "furniture": {"type": "string"}, "seat_type": {"enum": SEAT_TYPES}})},
  "speakers": {"type": "array", "items": obj({
      "id": {"type": "string", "pattern": "^speaker_[0-9]+$"}, "model": {"enum": SPEAKER_MODELS},
      "mount": {"enum": ["ceiling", "wall"]}, "pos": XYZ, "power_w": POS,
      "gain_db": {"type": "number", "minimum": -12, "maximum": 6}})},
  "changed_objects": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
  "removed_objects": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
  "metrics": obj({"seats": {"type": "integer", "minimum": 0}, "min_aisle_m": nul(NONNEG),
                  "main_aisle_m": nul(NONNEG), "entrance_clear_m": nul(NONNEG),
                  "wheelchair_turn": {"type": "boolean"}}, required=["seats", "min_aisle_m"]),
  # v1.9 선택: C1이 새로 세우자고 제안하는 벽 (주방 가벽). 천장까지, 문 하나. 후보 a·b·c에 같은 값
  "partitions": {"type": "array", "items": obj({
      "id": {"type": "string", "pattern": "^new_wall_[0-9]+$"}, "kind": {"enum": ["kitchen", "pet_gate"]},  # pet_gate: v1.10
      "p1": XY, "p2": XY, "h": POS, "thickness": POS, "material": {"enum": WALL},
      "door": nul(obj({"offset": NONNEG, "w": POS, "h": POS}))})},
 })
}
candidate["required"].remove("mods")
candidate["required"].remove("revision")  # v1.6 선택 필드 (기존 JSON 그대로 통과)
candidate["required"].remove("partitions")  # v1.9 선택 필드
candidate['properties']['seat_reserve']={'type':'array','items':FURN_ITEM,'maxItems':30}

OPREF = obj({"op": {"enum": OPS}}, required=["op"], extra=True)
result = {
 "$schema": "https://json-schema.org/draft/2020-12/schema",
 "$id": "exec_result.schema.json", "title": "실행 결과 JSON v1 (C1 → A.X)",
 **obj({
  "status": {"enum": ["ok", "partial", "failed"]}, "candidate_id": {"enum": ["a", "b", "c"]},
  "base_version": {"type": "integer", "minimum": 1}, "new_version": {"type": "integer", "minimum": 1},
  "new_revision": {"type": "integer", "minimum": 1},  # v1.6 선택 필드: 실행 뒤 그 후보의 revision
  "applied": {"type": "array", "items": {**OPREF, "properties": {"op": {"enum": OPS},
              "new_ids": {"type": "array", "items": {"type": "string"}}}}},
  "failed": {"type": "array", "items": {**obj({"op": {"enum": OPS}, "reason": {"enum": REASONS},
             "message": {"type": "string"}}, required=["op", "reason", "message"], extra=True)}},
  "alternatives": {"type": "array", "items": obj({"ops": {"type": "array", "items": OPREF},
                   "effect": {"type": "object"}})},
  "changed": {"type": "object"},
  "notices": {"type": "array", "items": {"type": "string"}},
 }, required=["status", "candidate_id", "base_version", "new_version", "applied", "failed", "alternatives", "changed", "notices"])
}

OUT.mkdir(exist_ok=True)
for name, sch in (("space.schema.json", space), ("candidate.schema.json", candidate), ("exec_result.schema.json", result)):
    (OUT / name).write_text(json.dumps(sch, ensure_ascii=False, indent=2), encoding="utf-8")
print("schemas written")
