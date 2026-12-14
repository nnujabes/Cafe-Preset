"""음향 엔진 시험. 실행 (members/haechan/acoustic 폴더에서): python -I test_acoustics.py"""
import copy
import importlib.util
import json
import math
import pathlib
import tempfile
import unittest
from unittest import mock

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("acoustics", HERE / "acoustics.py")
ac = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ac)

TABLES = ac.Tables()
ITEM = TABLES.item


def plain_room(floor="floor_concrete", wall="wall_paint", ceiling="ceiling_exposed", **extra):
    corners = [[0, 0], [6.2, 0], [6.2, 9.8], [0, 9.8]]
    return {"room": {"polygon": corners, "ceiling_h": 3.2},
            "walls": [{"id": f"wall_{i}", "p1": corners[i], "p2": corners[(i + 1) % 4], "material": wall}
                      for i in range(4)],
            "openings": [], "surfaces": {"floor": floor, "ceiling": ceiling}, **extra}


def item(kind, x=1.0, y=1.0, w=0.5, d=0.5, h=0.8, rot=0, bottom=0.0, n=0, **extra):
    return {"id": f"{kind}_{n}", "type": kind, "center": [x, y, bottom + h / 2], "size": [w, d, h],
            "rot_z": rot, **extra}


def layout(*furniture, speakers=(), **extra):
    return {"candidate_id": "t", "furniture": list(furniture), "speakers": list(speakers), **extra}


def speaker(power=1.0, pos=(1.0, 4.9, 3.0), model="dm5c", n=0):
    return {"id": f"speaker_{n}", "model": model, "pos": list(pos), "power_w": power}


def run(space, candidate, **kw):
    return ac.analyse(space, candidate, TABLES, **kw)


def grid(heatmap):
    return np.array([[np.nan if v is None else v for v in row] for row in heatmap["values"]])


def furniture_absorption(*furniture, space=None):
    return ac.Room(space or plain_room(), layout(*furniture), TABLES).item_absorption()


class RoomAcoustics(unittest.TestCase):
    def rt500(self, space, candidate=None):
        return run(space, candidate or layout())[0]["rt60"]["occ_empty"]["bands"]["500Hz"]

    def test_matches_hand_calculation(self):
        floor, wall = 6.2 * 9.8, 2 * (6.2 + 9.8) * 3.2
        a = {k: TABLES.material[k][2] for k in ("floor_concrete", "wall_paint", "ceiling_exposed")}
        absorbed = floor * a["floor_concrete"] + wall * a["wall_paint"] + floor * a["ceiling_exposed"]
        surface = 2 * floor + wall
        expected = 0.161 * floor * 3.2 / (-surface * math.log(1 - absorbed / surface))
        self.assertAlmostEqual(self.rt500(plain_room()), expected, delta=0.006)
        self.assertAlmostEqual(expected, 3.88, delta=0.02)
        # 텍스는 석고 텍스로 본다 (12.01 팀 합의)
        self.assertAlmostEqual(self.rt500(plain_room(ceiling="ceiling_tex")), 2.50, delta=0.02)

    def test_old_epoxy_is_read_as_concrete(self):
        # 12.07 이슈 #43: 에폭시는 콘크리트로 합침. 옛 값이 들어와도 같은 결과, 기본값 안내 없음
        self.assertNotIn("floor_epoxy", TABLES.material)
        old, new = run(plain_room(floor="floor_epoxy"), layout())[0], run(plain_room(floor="floor_concrete"), layout())[0]
        self.assertEqual(old["rt60"], new["rt60"])
        self.assertNotIn("floor_epoxy", " ".join(old["notes"]))

    def test_unknown_material_uses_default_and_says_so(self):
        result = run(plain_room(floor=None, wall="other", ceiling="decotile"), layout())[0]
        text = " ".join(result["notes"])
        for word in ("floor_tile", "wall_paint", "ceiling_gypsum"):
            self.assertIn(word, text)

    def test_openings_new_format(self):
        space = plain_room(wall="wall_wood")
        base = self.rt500(space)
        space["openings"] = [{"id": "glass_front_0", "wall": "wall_0", "offset": 3.1, "w": 6.0, "h": 3.0, "sill": 0}]
        self.assertGreater(self.rt500(space), base)  # 흡음이 큰 목재가 유리로 바뀜
        wooden = copy.deepcopy(space)
        wooden["openings"][0].update(id="door_0", glazed=False)
        glass_room, door_room = (ac.Room(s, layout(), TABLES) for s in (space, wooden))
        np.testing.assert_allclose(door_room.surface_absorption() - glass_room.surface_absorption(),
                                   18 * (TABLES.wooden_door - TABLES.material["wall_glass"]))
        split = copy.deepcopy(space)
        split["glass_fronts"], split["openings"] = split["openings"], []
        np.testing.assert_allclose(ac.Room(split, layout(), TABLES).surface_absorption(),
                                   glass_room.surface_absorption())
        space["openings"][0]["offset"] = 0.5
        self.assertIn("벽 밖", " ".join(run(space, layout())[0]["notes"]))

    def test_wall_height(self):
        space = plain_room()
        low = ac.Room(space, layout(), TABLES).surface_area
        space["walls"][0]["h"] = 4.2
        self.assertAlmostEqual(ac.Room(space, layout(), TABLES).surface_area - low, 6.2)

    def test_candidate_furniture_replaces_existing_objects(self):
        space = plain_room(objects=[item("counter", w=3, d=0.7, h=1.0)])
        counted = furniture_absorption(item("counter", w=3, d=0.7, h=1.0), space=space)
        np.testing.assert_allclose(counted, (3 * 0.7 + 2 * 3.7 * 1.0) * ITEM["absorb_counter"])  # 한 번만
        fallback = ac.Room(space, {"candidate_id": "t"}, TABLES)
        self.assertEqual(len(fallback.furniture), 1)
        self.assertEqual(ac.Room(space, {"candidate_id": "t", "removed_objects": ["counter_0"]}, TABLES).furniture, [])

    def test_columns_come_from_space(self):
        column = {"id": "column_0", "center": [3.0, 5.0], "size": [0.5, 0.4], "h": 3.2}
        room = ac.Room(plain_room(columns=[column]), layout(item("column")), TABLES)
        self.assertEqual([o["id"] for o, _ in room.boxes], ["column_0"])
        self.assertAlmostEqual(room.boxes[0][1].bottom, 0.0)
        np.testing.assert_allclose(room.item_absorption(), 2 * 0.9 * 3.2 * ITEM["absorb_column"])

    def test_table_sets_and_tops(self):
        two = furniture_absorption(item("table_2", w=1.75, d=0.7, seats=2))
        np.testing.assert_allclose(two, 2 * ITEM["absorb_seat_wood"] + 0.7 * 0.7 * ITEM["absorb_table"])
        four = furniture_absorption(item("table_4", w=1.9, d=1.7, seats=4, top_size=None))
        np.testing.assert_allclose(four, 4 * ITEM["absorb_seat_wood"] + 1.2 * 0.8 * ITEM["absorb_table"])
        given = furniture_absorption(item("table_4", w=1.9, d=1.7, seats=4, top_size=[1.0, 1.0], top_h=0.74))
        np.testing.assert_allclose(given, 4 * ITEM["absorb_seat_wood"] + 1.0 * ITEM["absorb_table"])
        bar = furniture_absorption(item("bar_table", w=2.4, d=0.45, h=1.05, seats=0, top_size=None))
        np.testing.assert_allclose(bar, 2.4 * 0.45 * ITEM["absorb_table"])  # 박스가 곧 상판, 좌석 없음

    def test_seat_defaults(self):
        for kind, expected in (("table_2", 2), ("table_4", 4), ("seat_single", 1), ("armchair", 1),
                               ("bar_stool", 1), ("bar_table", 0), ("counter", 0)):
            self.assertEqual(ac.seat_count(item(kind)), expected, kind)
        sofa = item("sofa", w=1.8, d=0.8)
        self.assertEqual(ac.seat_count(sofa), 3)
        self.assertEqual(ac.seat_count({**sofa, "seats": 2}), 2)

    def test_rug_replaces_floor_and_ignored_types(self):
        rug = furniture_absorption(item("rug", w=2, d=1, h=0.01))
        np.testing.assert_allclose(rug, 2 * (ITEM["absorb_rug"] - TABLES.material["floor_concrete"]))
        np.testing.assert_allclose(furniture_absorption(item("plant"), item("pendant_light"), item("speaker")), 0)
        result = run(plain_room(), layout(item("table"), item("chair")))[0]  # 이전 형식의 종류
        self.assertEqual(sum("알 수 없는 종류" in n for n in result["notes"]), 2)

    def test_seat_list_is_used(self):
        furniture = item("table_2", x=3.0, y=3.0, w=1.75, d=0.7, seats=2)
        seats = [{"id": "s_01", "pos": [2.35, 3.0], "seat_type": "table_2", "furniture": "table_2_0"}]
        room = ac.Room(plain_room(), layout(furniture, seats=seats), TABLES)
        self.assertEqual(room.seat_positions(), [(2.35, 3.0)])
        np.testing.assert_allclose(room.people_absorption(1.0), ITEM["absorb_seat_wood_person"])
        self.assertIn("다름", " ".join(room.notes))
        derived = ac.Room(plain_room(), layout(furniture), TABLES)
        np.testing.assert_allclose(np.array(derived.seat_positions()), [[2.5625, 3.0], [3.4375, 3.0]])
        with self.assertRaises(ValueError):
            ac.Room(plain_room(), layout(furniture, seats=[{"id": "s_01", "pos": [1, 1], "seat_type": "chair"}]), TABLES)

    def test_people_and_furniture_shorten_reverb(self):
        chairs = [item("seat_single", x=1 + i * 0.6, n=i) for i in range(8)]
        result = run(plain_room(), layout(*chairs))[0]
        rt = result["rt60"]
        bare = run(plain_room(), layout())[0]["rt60"]["occ_empty"]["mid"]
        self.assertGreater(bare, rt["occ_empty"]["mid"])
        self.assertGreater(rt["occ_empty"]["mid"], rt["occ_weekday"]["mid"])
        self.assertGreater(rt["occ_weekday"]["mid"], rt["occ_peak"]["mid"])
        self.assertEqual(result["seat_count"], 8)
        self.assertEqual(set(rt), {"occ_empty", "occ_weekday", "occ_peak"})


class ModelAbsorption(unittest.TestCase):
    def test_table_covers_54_models_with_known_keys(self):
        self.assertEqual(len(TABLES.model), 54)  # ID 명세 v2.0 1.3
        for name, row in TABLES.model.items():
            self.assertTrue(name.startswith(row["type"] + "_"), name)
            self.assertEqual(bool(row["좌석_키"]), row["type"] in ac.SEATING, name)
            if row["좌석_키"]:
                self.assertIn(row["좌석_키"], ITEM)
                self.assertIn(row["좌석_키"] + "_person", ITEM)
            self.assertEqual(bool(row["면_DB키"]), row["type"] in {"table_2", "table_4", "bar_table", "shelf"}, name)
            if row["면_DB키"]:
                self.assertIn(row["면_DB키"], TABLES.db)

    def test_seat_model_changes_value(self):
        np.testing.assert_allclose(furniture_absorption(item("armchair")), ITEM["absorb_seat_fabric"])
        np.testing.assert_allclose(furniture_absorption(item("armchair", model="armchair_leather_i")),
                                   ITEM["absorb_seat_leather"])
        np.testing.assert_allclose(furniture_absorption(item("sofa", seats=2, model="sofa_leather_i")),
                                   2 * ITEM["absorb_seat_leather"])

    def test_surface_model_changes_value(self):
        marble = furniture_absorption(item("table_2", w=1.6, d=0.7, seats=2, model="table_2_marble_m"))
        np.testing.assert_allclose(marble, 2 * ITEM["absorb_seat_wood"] + 0.7 * 0.7 * TABLES.db["marble_floor"])
        shelf = furniture_absorption(item("shelf", w=1.0, d=0.35, h=1.8, model="shelf_metal_i"))
        np.testing.assert_allclose(shelf, (1.0 * 0.35 + 2 * 1.35 * 1.8) * TABLES.db["hard_surface"])
        oak = furniture_absorption(item("bar_table", w=1.2, d=0.5, h=1.05, model="bar_table_oak_w"))
        np.testing.assert_allclose(oak, furniture_absorption(item("bar_table", w=1.2, d=0.5, h=1.05)), atol=1e-3)

    def test_unknown_or_wrong_type_model_uses_default_and_says_so(self):
        for model in ("armchair_gold_x", "sofa_leather_i"):
            room = ac.Room(plain_room(), layout(item("armchair", model=model)), TABLES)
            np.testing.assert_allclose(room.item_absorption(), ITEM["absorb_seat_fabric"])
            self.assertIn(f"모델 '{model}' 흡음값이 없어", " ".join(room.notes))

    def test_old_model_id_is_read_as_new_id(self):
        """ID 명세 v2.0 1.16: 옛 ID 는 새 ID 로 읽고 notes 에 남김. 같은 재질이 없으면 그 스타일 기본 모델."""
        self.assertTrue(set(TABLES.legacy_model.values()) <= set(TABLES.model))
        for old, new, value in (("armchair_leather_v", "armchair_leather_m", ITEM["absorb_seat_leather"]),
                                ("sofa_leather_n", "sofa_linen_w", 2 * ITEM["absorb_sofa_fabric"])):
            kind = new.split("_")[0]
            room = ac.Room(plain_room(), layout(item(kind, seats=1 if kind == "armchair" else 2, model=old)), TABLES)
            np.testing.assert_allclose(room.item_absorption(), value)
            self.assertIn(f"옛 모델 ID '{old}' 를 '{new}' 로 읽음", " ".join(room.notes))

    def test_people_follow_furniture_model(self):
        chair = item("armchair", x=3.0, y=3.0, model="armchair_leather_m")
        seat = {"id": "s_01", "pos": [3.0, 3.0], "seat_type": "armchair", "furniture": "armchair_0"}
        for candidate in (layout(chair), layout(chair, seats=[seat])):
            room = ac.Room(plain_room(), candidate, TABLES)
            np.testing.assert_allclose(room.people_absorption(1.0), ITEM["absorb_seat_leather_person"])
        for broken in ({**seat, "furniture": "none"}, {k: v for k, v in seat.items() if k != "furniture"}):
            room = ac.Room(plain_room(), layout(chair, seats=[broken]), TABLES)
            np.testing.assert_allclose(room.people_absorption(1.0), ITEM["absorb_seat_fabric_person"])
            self.assertIn("연결되지 않아", " ".join(room.notes))


class Geometry(unittest.TestCase):
    def test_center_z_is_box_middle(self):
        box = ac.box_of({"id": "shelf_0", "type": "shelf", "center": [1, 2, 1.5], "size": [1, 1, 0.4]})
        self.assertAlmostEqual(box.bottom, 1.3)

    def test_rotation_is_counter_clockwise(self):
        box = ac.box_of(item("counter", x=2, y=3, w=2, d=0.5, rot=90))
        np.testing.assert_allclose(box.to_world([1, 0]), [2, 4], atol=1e-9)
        self.assertTrue(box.contains(np.array([2.0, 3.9])))
        self.assertFalse(box.contains(np.array([2.9, 3.0])))
        np.testing.assert_allclose(box.to_local(box.to_world([[0.3, 0.1]])), [[0.3, 0.1]], atol=1e-9)

    def test_rotated_object_blocks(self):
        source, point = np.array([1.0, 4.9, 3.0]), np.array([[5.0, 5.7, 1.2]])
        for rot, expected in ((0, False), (90, True)):  # 90도면 가로(2m)가 y 방향
            screen = ac.box_of(item("partition", x=3.0, y=4.9, w=2.0, d=0.1, h=2.8, rot=rot))
            self.assertEqual(bool(ac.blocked_by(source, point, screen)[0]), expected, rot)

    def test_floating_box_does_not_block(self):
        source, point = np.array([1.0, 4.9, 3.0]), np.array([[5.0, 4.9, 1.2]])
        on_floor = ac.box_of(item("shelf", x=3, y=4.9, w=0.1, d=2, h=2.8))
        high_up = ac.box_of(item("shelf", x=3, y=4.9, w=0.1, d=2, h=0.3, bottom=2.7))
        self.assertTrue(ac.blocked_by(source, point, on_floor)[0])
        self.assertFalse(ac.blocked_by(source, point, high_up)[0])

    def test_old_format_is_refused(self):
        for bad in ({"id": "x", "type": "counter", "bbox": [1, 1, 0, 1, 1, 1]},
                    {"id": "x", "type": "counter", "center": [1, 1], "size": [1, 1, 1]},
                    item("counter", w=0)):
            with self.assertRaises(ValueError):
                ac.box_of(bad)
        with self.assertRaises(ValueError):
            run(plain_room(), {"candidate": "A"})


class SoundLevels(unittest.TestCase):
    def heat(self, space, candidate, **kw):
        return grid(run(space, candidate, **kw)[1])

    def assert_three_db(self, difference):
        values = difference[~np.isnan(difference)]  # 방 밖 칸은 비어 있음
        self.assertGreater(values.size, 900)
        np.testing.assert_allclose(values, np.full(values.shape, 3.01), atol=0.11)

    def test_power_doubling_adds_three_db(self):
        one, two = (self.heat(plain_room(), layout(speakers=[speaker(p)])) for p in (1, 2))
        self.assert_three_db(two - one)

    def test_two_equal_speakers_add_three_db(self):
        single = self.heat(plain_room(), layout(speakers=[speaker()]))
        double = self.heat(plain_room(), layout(speakers=[speaker(), speaker(n=1)]))
        self.assert_three_db(double - single)

    def test_formula_at_one_point(self):
        candidate = layout(speakers=[speaker()])
        room = ac.Room(plain_room(), candidate, TABLES)
        absorption = room.absorption(0)
        value = ac.levels(room, ac.speakers_of(room, candidate, "team"), np.array([[3.0, 4.9, 1.2]]), absorption)[0]
        lw = 87 + 11 - 10 * math.log10(2)
        r2 = 2.0 ** 2 + 1.8 ** 2
        parts = []
        for band in (2, 3):
            mean = absorption[band] / room.surface_area
            constant = room.surface_area * mean / (1 - mean)
            parts.append(10 ** (lw / 10) * (2 / (4 * math.pi * r2) + 4 / constant))
        self.assertAlmostEqual(value, 10 * math.log10(sum(parts) / 2), places=6)

    def test_blocking_lowers_only_direct_sound(self):
        candidate = layout(speakers=[speaker()])
        room = ac.Room(plain_room(wall="wall_wood", ceiling="ceiling_wood"), candidate, TABLES)
        speakers = ac.speakers_of(room, candidate, "team")
        absorption = room.absorption(0)
        points = np.array([[5.0, 4.9, 1.2]])
        clear = ac.levels(room, speakers, points, absorption)[0]
        for height, blocked in ((1.0, False), (2.8, True)):
            screen = item("partition", x=3.0, y=4.9, w=0.1, d=2.0, h=height)
            room.boxes = [(screen, ac.box_of(screen))]
            drop = clear - ac.levels(room, speakers, points, absorption)[0]
            if blocked:
                self.assertGreater(drop, 0.1)
            else:
                self.assertAlmostEqual(drop, 0.0, places=9)

    def test_empty_cells_and_names(self):
        space = plain_room(columns=[{"id": "column_0", "center": [3.0, 5.0], "size": [0.5, 0.5], "h": 3.2}])
        space["room"]["polygon"] = [[0, 0], [6.2, 0], [6.2, 5.0], [3.0, 5.0], [3.0, 9.8], [0, 9.8]]
        result, heatmap, _, _ = run(space, layout(speakers=[speaker()]))
        values = grid(heatmap)
        self.assertTrue(np.isnan(values[int(8 / 0.25), int(5 / 0.25)]))
        self.assertTrue(np.isnan(values[int(4.9 / 0.25), int(2.9 / 0.25)]))
        self.assertFalse(np.isnan(values[4, 4]))
        self.assertEqual((heatmap["candidate_id"], heatmap["occupancy"]), ("t", "occ_weekday"))
        self.assertNotIn("candidate", heatmap)
        self.assertEqual((result["candidate_id"], result["heatmap_occupancy"]), ("t", "occ_weekday"))

    def test_no_speaker(self):
        result, heatmap, _, _ = run(plain_room(), layout())
        self.assertIsNone(heatmap)
        self.assertIn("스피커가 없어", " ".join(result["notes"]))

    def test_default_power(self):
        given = self.heat(plain_room(), layout(speakers=[speaker(0.001)]))
        for missing in ({k: v for k, v in speaker().items() if k != "power_w"}, speaker(None)):
            result, heatmap, _, _ = run(plain_room(), layout(speakers=[missing]))
            np.testing.assert_allclose(grid(heatmap), given)
            self.assertIn("기본값 0.001W", " ".join(result["notes"]))
        self.assert_three_db(self.heat(plain_room(), layout(speakers=[speaker(0.002)])) - given)

    def test_gain_db(self):
        def with_gain(value, power=0.001):
            return run(plain_room(), layout(speakers=[{**speaker(power), "gain_db": value}]))

        base = self.heat(plain_room(), layout(speakers=[speaker(0.001)]))
        for same in (0, None):
            np.testing.assert_allclose(grid(with_gain(same)[1]), base)
        for difference, expected in ((base - grid(with_gain(-3)[1]), 3.0), (grid(with_gain(6)[1]) - base, 6.0)):
            values = difference[~np.isnan(difference)]
            np.testing.assert_allclose(values, np.full(values.shape, expected), atol=0.11)
        for value, outside in ((-12, False), (6, False), (-15, True), (9, True)):
            notes = " ".join(with_gain(value)[0]["notes"])
            self.assertEqual("범위 -12~+6 밖" in notes, outside, value)
        # 연속 허용 전력(dm5c 60W)은 gain 을 더한 출력으로 본다
        self.assertIn("연속 허용 전력", " ".join(with_gain(6, 20)[0]["notes"]))
        self.assertNotIn("연속 허용 전력", " ".join(with_gain(0, 20)[0]["notes"]))
        with self.assertRaises(ValueError):
            with_gain(float("nan"))

    def test_base_version(self):
        space = plain_room(meta={"version": 2})
        for value, word in ((2, None), (1, "다름"), (None, "null")):
            extra = {} if value is None else {"base_version": value}
            result, heatmap, _, _ = run(space, layout(speakers=[speaker()], **extra))
            self.assertEqual((result["base_version"], heatmap["base_version"]), (value, value))
            notes = " ".join(n for n in result["notes"] if "base_version" in n)
            self.assertEqual(notes, "") if word is None else self.assertIn(word, notes)
            self.assertFalse([w for w in result["warnings"] if "base_version" in w])
        self.assertIn("대조하지 못함", " ".join(run(plain_room(), layout(base_version=2))[0]["notes"]))
        for bad in ("2", 2.0, True):
            with self.assertRaises(ValueError):
                run(space, layout(base_version=bad))

    def test_candidate_revision(self):
        for value in (1, 7, None):
            extra = {} if value is None else {"revision": value}
            result, heatmap, _, _ = run(plain_room(), layout(speakers=[speaker()], **extra))
            self.assertEqual((result["candidate_revision"], heatmap["candidate_revision"]), (value, value))
            self.assertEqual("revision 이 없어" in " ".join(result["notes"]), value is None)
        for bad in (0, -1, "2", 2.0, True):
            with self.assertRaises(ValueError):
                run(plain_room(), layout(revision=bad))

    def test_rt60_warning_is_code_and_numbers(self):
        result = run(plain_room(), layout(), purpose="meeting")[0]
        self.assertEqual([w["occupancy"] for w in result["warnings"]], list(ac.OCCUPANCY))
        for warning in result["warnings"]:
            self.assertEqual(warning, {"code": "rt60_over", "occupancy": warning["occupancy"], "limit": 0.7,
                                       "value": result["rt60"][warning["occupancy"]]["mid"]})
            self.assertIn("흡음재", ac.describe(warning))
        quiet = run(plain_room(wall="wall_wood", ceiling="ceiling_wood"), layout(), purpose="takeout")[0]
        self.assertEqual(quiet["warnings"], [])

    def test_seat_spread_warning(self):
        seats = [{"pos": [0.4, 0.4], "seat_type": "table_2"}, {"pos": [5.8, 9.4], "seat_type": "table_2"}]
        candidate = layout(speakers=[speaker(pos=(0.5, 0.5, 2.0))], seats=seats)
        limit = ac.SPREAD_LIMIT
        try:
            ac.SPREAD_LIMIT = 0.0  # 지금 식에서는 차이가 작아 기준을 낮춰 확인
            result = run(plain_room(), candidate)[0]
        finally:
            ac.SPREAD_LIMIT = limit
        found = [w for w in result["warnings"] if w["code"] == "seat_spread_over"]
        self.assertEqual(found, [{"code": "seat_spread_over", "value": result["seats"]["spread"], "limit": 0.0}])
        self.assertIn("스피커 위치", ac.describe(found[0]))

    def test_bad_speaker_input_is_refused(self):
        for bad in (speaker(model="nope"), speaker(power=0)):
            with self.assertRaises(ValueError):
                run(plain_room(), layout(speakers=[bad]))

    def test_examples_and_command_line(self):
        examples = HERE / "예시"
        with tempfile.TemporaryDirectory() as folder:
            ac.main([str(examples / "space_example.json"), str(examples / "candidate_a.json"),
                     str(examples / "candidate_b.json"), "--out", folder, "--purpose", "long_work"])
            out = pathlib.Path(folder)
            a, b = (json.loads((out / f"heatmap_{n}.json").read_text(encoding="utf-8")) for n in "ab")
            self.assertEqual((a["min"], a["max"]), (b["min"], b["max"]))
            self.assertEqual((len(a["values"]), len(a["values"][0])), (a["rows"], a["cols"]))
            for n in "ab":
                result = json.loads((out / f"result_{n}.json").read_text(encoding="utf-8"))
                candidate = json.loads((examples / f"candidate_{n}.json").read_text(encoding="utf-8"))
                self.assertEqual(result["seat_count"], len(candidate["seats"]))
                self.assertFalse([t for t in result["notes"] if "알 수 없는" in t or "다름" in t or "벽 밖" in t])


def seated(space=None):
    """좌석이 한쪽에 몰린 후보 (자동 배치가 좌석 쪽으로 가야 함)."""
    tables = [item("table_4", x, y, 1.6, 1.6, 0.75, n=i, seats=4) for i, (x, y) in
              enumerate([(1.5, 1.5), (4.5, 1.5), (1.5, 4.0), (4.5, 4.0)])]
    return layout(*tables, speakers=[speaker(n=0), speaker(n=1, pos=(5.0, 9.0, 3.0))])


class AutoSpeakers(unittest.TestCase):
    def place(self, space=None, candidate=None, **kw):
        return ac.place_speakers(space or plain_room(), candidate or seated(), TABLES, **kw)

    def test_count_rule(self):
        self.assertEqual(ac.speaker_count(10, 3.0), 1)
        self.assertEqual(ac.speaker_count(20, 3.0), 2)  # 최소 2대
        self.assertEqual(ac.speaker_count(82.8, 3.3), 5)  # 간격 4.2m
        self.assertEqual(ac.speaker_count(1000, 3.0), ac.PLACE_MAX)
        self.assertLess(ac.speaker_count(200, 5.0), ac.speaker_count(200, 3.0))  # 높으면 적게

    def test_shape_matches_candidate_speakers(self):
        placed, report = self.place()
        self.assertEqual(len(placed), report["count"])
        self.assertEqual([s["id"] for s in placed], [f"speaker_{i}" for i in range(len(placed))])
        for spk in placed:
            self.assertEqual(set(spk), {"id", "model", "mount", "pos", "power_w", "gain_db"})
            self.assertEqual((spk["model"], spk["mount"], spk["gain_db"]), ("dm5c", "ceiling", 0))
            self.assertEqual(len(spk["pos"]), 3)
            self.assertGreater(spk["power_w"], 0)
        self.assertEqual(len({s["power_w"] for s in placed}), 1)

    def test_positions_keep_distance(self):
        space = plain_room(columns=[{"id": "column_0", "center": [3.1, 4.9], "size": [0.6, 0.6], "h": 3.2}])
        placed, _ = self.place(space)
        for spk in placed:
            x, y, z = spk["pos"]
            self.assertTrue(ac.PLACE_WALL_GAP - 1e-6 <= x <= 6.2 - ac.PLACE_WALL_GAP + 1e-6)
            self.assertTrue(ac.PLACE_WALL_GAP - 1e-6 <= y <= 9.8 - ac.PLACE_WALL_GAP + 1e-6)
            self.assertFalse(abs(x - 3.1) < 0.3 + ac.PLACE_COLUMN_GAP and abs(y - 4.9) < 0.3 + ac.PLACE_COLUMN_GAP)
            self.assertAlmostEqual(z, 3.2 - 0.3)  # 노출 천장
        for a in placed:
            for b in placed:
                if a is not b:
                    self.assertGreaterEqual(math.dist(a["pos"], b["pos"]), ac.PLACE_SPACING - 1e-6)
        placed, _ = self.place(plain_room(ceiling="ceiling_gypsum"))
        self.assertTrue(all(s["pos"][2] == 3.2 for s in placed))

    def test_hits_target_and_improves(self):
        candidate = seated()
        placed, report = self.place(candidate=candidate, target=62.0)
        result, _ = run(plain_room(), {**candidate, "speakers": placed})[:2]
        self.assertAlmostEqual(10 * math.log10(np.mean(10 ** (np.array([result["seats"]["mean"]]) / 10))),
                               62.0, delta=0.5)
        self.assertLessEqual(report["direct_spread_end"], report["direct_spread_start"])
        before = run(plain_room(), candidate)[0]["seats"]["direct_spread"]
        self.assertLess(result["seats"]["direct_spread"], before)
        self.assertTrue(all(s["pos"][1] < 6.5 for s in placed))  # 좌석이 있는 앞쪽으로

    def test_same_input_same_result(self):
        self.assertEqual(self.place(), self.place())

    def test_no_seats_uses_floor(self):
        placed, report = self.place(candidate=layout())
        self.assertEqual(report["fit"], "floor")
        self.assertEqual(len(placed), ac.speaker_count(6.2 * 9.8, 3.2))

    def test_tall_room_uses_bigger_model(self):
        space = plain_room(ceiling="ceiling_gypsum")
        space["room"]["ceiling_h"] = 4.5
        placed, _ = self.place(space)
        self.assertEqual(placed[0]["model"], "dm8c")

    def test_command_line_place(self):
        examples = HERE / "예시"
        with tempfile.TemporaryDirectory() as folder:
            ac.main([str(examples / "space_example.json"), str(examples / "candidate_a.json"), "--out", folder,
                     "--place"])
            out = pathlib.Path(folder)
            auto = json.loads((out / "candidate_a_auto.json").read_text(encoding="utf-8"))
            result = json.loads((out / "result_a.json").read_text(encoding="utf-8"))
            self.assertTrue(auto["speakers"])
            self.assertAlmostEqual(result["seats"]["mean"], ac.TARGET_DB, delta=0.5)


class KitchenPartitions(unittest.TestCase):
    """이슈 #71: 후보 partitions[](주방 가벽) = 양면 석고 반사면 + 가림 + 스피커 배치 장애물, walls neighbor inner 는 양면."""

    @staticmethod
    def corner(door=True):
        """방(6.2×9.8) 왼쪽 위 모서리 2×2m 주방. 앞 가벽에 문 0.9×2.1m (x 1.0~1.9)."""
        return [{"id": "new_wall_0", "kind": "kitchen", "p1": [0, 7.8], "p2": [2.0, 7.8], "h": 3.2, "thickness": 0.12,
                 "material": "wall_gypsum", "door": {"offset": 1.45, "w": 0.9, "h": 2.1} if door else None},
                {"id": "new_wall_1", "kind": "kitchen", "p1": [2.0, 7.8], "p2": [2.0, 9.8], "h": 3.2, "thickness": 0.12,
                 "material": "wall_gypsum", "door": None}]

    def test_no_partitions_is_same_as_before(self):
        cand = layout(item("table_2", x=3.0, y=3.0, seats=2), speakers=[speaker()])
        for extra in ({"partitions": []}, {"partitions": None}):
            self.assertEqual(run(plain_room(), cand)[:2], run(plain_room(), {**cand, **extra})[:2])

    def test_wall_boxes_leave_door_open(self):
        boxes = ac.wall_boxes((0, 7.8), (2.0, 7.8), 3.2, 0.12, [(1.0, 1.9, 0.0, 2.1)])
        self.assertEqual([(round(b.w, 2), round(b.bottom, 2), round(b.h, 2)) for b in boxes],
                         [(1.0, 0.0, 3.2), (0.9, 2.1, 1.1), (0.1, 0.0, 3.2)])
        self.assertAlmostEqual(sum(b.w * b.h for b in boxes), 2.0 * 3.2 - 0.9 * 2.1)

    def test_both_faces_are_gypsum_surface(self):
        plain, parted = (ac.Room(plain_room(), layout(**extra), TABLES) for extra in ({}, {"partitions": self.corner()}))
        faces = 2 * (2 * 2.0 * 3.2 - 0.9 * 2.1)
        self.assertAlmostEqual(parted.surface_area - plain.surface_area, faces)
        np.testing.assert_allclose(parted.surface_absorption() - plain.surface_absorption(),
                                   faces * TABLES.material["wall_gypsum"])
        rt = [run(plain_room(), layout(**extra))[0]["rt60"]["occ_empty"]["mid"]
              for extra in ({}, {"partitions": self.corner()})]
        self.assertLess(rt[1], rt[0])

    def test_missing_material_is_gypsum(self):
        part = {k: v for k, v in self.corner()[0].items() if k != "material"}
        room = ac.Room(plain_room(), layout(partitions=[part]), TABLES)
        np.testing.assert_allclose(room.partitions[0]["coefficient"], TABLES.material["wall_gypsum"])
        self.assertIn("material 이 없어 wall_gypsum", " ".join(room.notes))

    def test_partition_blocks_direct_sound_except_door(self):
        room = ac.Room(plain_room(), layout(partitions=self.corner()), TABLES)
        source = np.array([1.45, 5.0, 3.0])
        points = np.array([[1.45, 9.0, ac.EAR],   # 문 너머 (선이 문 자리 1.0~1.9 를 2.1m 아래로 지남)
                           [0.5, 9.0, ac.EAR],    # 벽 너머
                           [1.45, 6.0, ac.EAR]])  # 홀
        blocked = np.zeros(3, dtype=bool)
        for obj, box in room.boxes:
            if obj["type"] == "wall":
                blocked |= ac.blocked_by(source, points, box)
        self.assertEqual(blocked.tolist(), [False, True, False])

    def test_kitchen_is_the_side_cut_off_by_partitions(self):
        room = ac.Room(plain_room(), layout(partitions=self.corner()), TABLES)
        self.assertAlmostEqual(room.kitchen_area, 4.0)
        self.assertEqual(room.in_kitchen([[1.0, 9.0], [3.0, 9.0], [1.0, 7.0]]).tolist(), [True, False, False])
        # 문은 무시하고 나눔 (문이 있어도 주방)
        self.assertAlmostEqual(ac.Room(plain_room(), layout(partitions=self.corner(door=False)), TABLES).kitchen_area, 4.0)
        # 막지 못하는 가벽은 주방이 없다고 알림
        loose = [{**self.corner()[0], "p1": [1.0, 5.0], "p2": [3.0, 5.0]}]
        room = ac.Room(plain_room(), layout(partitions=loose), TABLES)
        self.assertEqual(room.kitchen_area, 0.0)
        self.assertIn("가벽이 막는 주방 칸이 없음", " ".join(room.notes))

    def test_auto_speakers_avoid_kitchen_and_partitions(self):
        space = plain_room()
        for cand in (layout(partitions=self.corner()),  # 좌석 없음 → 바닥 격자 (주방 빼고)
                     layout(item("table_2", x=3.5, y=8.8, seats=2), item("seat_single", x=1.0, y=9.0),
                            partitions=self.corner())):
            placed, report = ac.place_speakers(space, cand, TABLES)
            room = ac.Room(space, cand, TABLES)
            xy = np.array([s["pos"][:2] for s in placed])
            self.assertFalse(room.in_kitchen(xy).any())
            for part in room.partitions:
                self.assertTrue((ac.distance_to_segment(xy, part["p1"], part["p2"]) >= ac.PLACE_WALL_GAP - 1e-9).all())
            self.assertIn("가벽 뒤 주방 4.0㎡ 뺌", report["notes"][0])
            self.assertEqual(report["count"], ac.speaker_count(6.2 * 9.8 - 4.0, 3.2))
        self.assertIn("가벽 뒤 주방에 좌석 1석이 있어 맞출 곳에서 뺌", " ".join(report["notes"]))
        _, floor = ac.listen_points(ac.Room(space, layout(partitions=self.corner()), TABLES))
        self.assertEqual(floor, "floor")

    def test_inner_wall_counts_both_faces_and_blocks(self):
        inner = {"id": "wall_4", "p1": [3.0, 0.0], "p2": [3.0, 5.0], "material": "wall_paint", "neighbor": "inner"}
        plain = ac.Room(plain_room(), layout(), TABLES)
        room = ac.Room(plain_room(walls=plain_room()["walls"] + [inner]), layout(), TABLES)
        self.assertAlmostEqual(room.surface_area - plain.surface_area, 2 * 5.0 * 3.2)
        self.assertEqual(room.missing_wall, 0.0)  # 방 안 벽은 둘레에 안 셈
        np.testing.assert_allclose(room.surface_absorption() - plain.surface_absorption(),
                                   2 * 5.0 * 3.2 * TABLES.material["wall_paint"])
        source, point = np.array([1.5, 2.5, 3.0]), np.array([[4.5, 2.5, ac.EAR]])
        self.assertTrue(any(ac.blocked_by(source, point, box)[0] for obj, box in room.boxes if obj["type"] == "wall"))

    def test_low_seating_partition_does_not_block_ceiling_speakers(self):
        """#72 손님 구역 칸막이(furniture partition, 1.0~1.2m): 지금도 가림 상자에 들어 있음.
        스피커(천장, 벽걸이 2.5m)는 귀 1.2m 보다 높아서, 1.2m 이하 칸막이는 선을 막지 못함 → 결과 같음.
        귀보다 높은 칸막이(가구 사양표 기본 1.5m)는 바로 뒤 좌석을 가림."""
        self.assertIn("partition", ac.OCCLUDERS)
        seat = np.array([[1.0, 4.0, ac.EAR]])  # 칸막이 바로 뒤 (0.3m) 좌석
        for source in ((1.0, 6.0, 3.0), (1.0, 6.0, 2.5), (1.0, 8.0, 2.5)):  # 천장, 벽걸이 2.5m, 먼 벽걸이
            for h, blocks in ((1.0, False), (1.2, False), (1.5, True)):
                wall = ac.box_of(item("partition", x=1.0, y=4.3, w=1.2, d=0.1, h=h))
                self.assertEqual(bool(ac.blocked_by(np.array(source), seat, wall)[0]), blocks, (source, h))

    def test_absorb_plan_finds_smallest_area(self):
        """흡음 안내: 목표에 드는 가장 작은 넓이, 이미 목표 안이면 None."""
        space, cand = plain_room(), layout()
        plan = ac.absorb_plan(space, cand, TABLES)
        room = ac.Room(space, cand, TABLES)
        base = room.absorption(ac.OCCUPANCY["occ_weekday"])
        gain = TABLES.db[ac.ABSORB_TILE] - room.material("ceiling", room.surfaces.get("ceiling"), "천장")
        mid = lambda m2: round(float(room.rt60(base + m2 * gain)[list(ac.MID)].mean()), 2)
        self.assertEqual((plan["rt60_before"], plan["rt60_after"]), (mid(0), mid(plan["area_m2"])))
        self.assertGreater(plan["rt60_before"], plan["limit"])
        self.assertLessEqual(plan["area_m2"], plan["ceiling_m2"] * ac.ABSORB_MAX_SHARE)
        self.assertEqual(plan["reached"], plan["rt60_after"] <= plan["limit"])
        if plan["reached"]:
            self.assertGreater(mid(plan["area_m2"] - 1), plan["limit"])
        with mock.patch.dict(ac.RT_LIMIT, {None: 99.0}):
            self.assertIsNone(ac.absorb_plan(space, cand, TABLES))


if __name__ == "__main__":
    unittest.main(verbosity=2)
