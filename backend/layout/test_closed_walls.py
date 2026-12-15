"""영상 복원에서 빠지거나 겹친 벽 → 방 윤곽대로 한 겹 (12.14). 외장 SSD 없이 실행."""
import math
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import c1_view as V  # noqa: E402

ROOM = [[10.6, 0.0], [10.6, 7.55], [0.0, 7.55], [0.0, 0.0]]


def wall(i, p1, p2, **kw):
    return {"id": f"wall_{i}", "p1": p1, "p2": p2, "h": 2.66, "thickness": 0.1, "neighbor": "unit", **kw}


def spot(w, o):
    n = math.dist(w["p1"], w["p2"])
    return [w["p1"][k] + (w["p2"][k] - w["p1"][k]) / n * o["offset"] for k in (0, 1)]


class ClosedWalls(unittest.TestCase):
    def test_gap_and_layers_become_one_wall(self):
        walls = [wall(0, [0, 7.475], [0, 0]), wall(1, [10.6, 7.55], [3.238, 7.55]), wall(2, [10.6, 0], [10.6, 7.55]),
                 wall(3, [3.763, 7.525], [10.6, 7.525]), wall(6, [0, 0], [10.6, 0], neighbor="street")]
        doors = [{"id": "door_0", "type": "door", "wall": "wall_6", "offset": 9.713, "w": 1.02, "h": 2.7, "sill": 0.0},
                 {"id": "win_0", "type": "window", "wall": "wall_3", "offset": 2.0, "w": 1.0, "h": 1.2, "sill": 0.9}]
        out, ops = V.closed_walls(ROOM, walls, doors, 2.7)
        self.assertEqual(len(out), 4)
        for w, (a, b) in zip(out, zip(ROOM, ROOM[1:] + ROOM[:1])):
            self.assertEqual((w["p1"], w["p2"], w["h"]), (a, b, 2.7))
        by = {w["id"]: w for w in out}
        at = {o["id"]: spot(by[o["wall"]], o) for o in ops}
        self.assertAlmostEqual(at["door_0"][0], 9.713, 2)
        self.assertAlmostEqual(at["win_0"][0], 5.763, 2)  # 겹친 벽에 있던 창도 같은 자리
        self.assertEqual(next(o for o in ops if o["id"] == "door_0")["h"], V.DOOR_H)
        self.assertEqual(by["wall_6"]["neighbor"], "street")

    def test_missing_side_and_inner_wall(self):
        walls = [wall(0, [0, 7.55], [0, 0]), wall(2, [10.6, 0], [10.6, 7.55]), wall(6, [0, 0], [10.6, 0]),
                 wall(9, [4, 0], [4, 3], neighbor="inner")]
        out, _ = V.closed_walls(ROOM[::-1], walls, [], 2.7)
        self.assertEqual(len(out), 5)
        self.assertIn([4, 3], [w["p2"] for w in out])
        self.assertEqual(sum(w["id"].startswith("view_") for w in out), 1)


if __name__ == "__main__":
    unittest.main()
