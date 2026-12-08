"""vl_to_space.py 시험: 가상 방(공간 예시 S03 크기)에 카메라를 두고 점 지도를 직접 계산해, 답 → 3D 가 맞는지 본다.
실제 매장 점 지도(혁준 2단계)가 오기 전 검사용. 실행: python -I -X utf8 test_vl_to_space.py
"""
import json
import math
import pathlib
import subprocess
import sys
import tempfile
import unittest

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import vl_to_space as V  # noqa: E402

REPO = HERE.parents[3]
EXAMPLE = REPO / "docs" / "schemas" / "space" / "examples" / "space_S03.json"
VALIDATE = REPO / "docs" / "schemas" / "space" / "tools" / "validate_space.py"
W, H = 72, 128  # 점 지도 크기 (실제 288×512 의 1/4, 시험을 빠르게)
FOV = math.radians(70)  # 세로 화각


def before_vl():
    s = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    s["surfaces"].update({k: None for k in ("floor", "ceiling", "floor_conf", "ceiling_conf")})
    for w in s["walls"]:
        w["material"] = None
    s["fixtures"] = []
    return s


def camera(pos, yaw_deg, pitch_deg):
    """반환: 화소마다 광선 방향 (H, W, 3). yaw 0 = +y(안쪽), 시계 반대 +, pitch + = 위"""
    yaw, pitch = math.radians(yaw_deg), math.radians(pitch_deg)
    fwd = np.array([-math.sin(yaw) * math.cos(pitch), math.cos(yaw) * math.cos(pitch), math.sin(pitch)])
    right = np.array([math.cos(yaw), math.sin(yaw), 0.0])
    up = np.cross(right, fwd)
    f = (H / 2) / math.tan(FOV / 2)
    u = (np.arange(W) + 0.5 - W / 2) / f
    v = (np.arange(H) + 0.5 - H / 2) / f
    uu, vv = np.meshgrid(u, v)
    d = fwd[None, None] + uu[..., None] * right[None, None] - vv[..., None] * up[None, None]
    return np.array(pos, float), d / np.linalg.norm(d, axis=2, keepdims=True), (fwd, right, up, f)


def point_map(origin, dirs, room_w, room_d, h):
    """직사각형 방 안쪽 면과 만나는 점"""
    best = np.full(dirs.shape[:2], np.inf)
    planes = [(2, 0.0), (2, h), (0, 0.0), (0, room_w), (1, 0.0), (1, room_d)]
    for axis, value in planes:
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (value - origin[axis]) / dirs[..., axis]
        t[(t <= 1e-6) | ~np.isfinite(t)] = np.inf
        best = np.minimum(best, t)
    return (origin + dirs * best[..., None]).astype(np.float32)


def project(point, origin, basis):
    """3D 점 → 0~1000 화면 좌표. 카메라 뒤면 None"""
    fwd, right, up, f = basis
    d = np.array(point) - origin
    z = d @ fwd
    if z <= 0.1:
        return None
    x = W / 2 + f * (d @ right) / z
    y = H / 2 - f * (d @ up) / z
    if not (0 <= x < W and 0 <= y < H):
        return None
    return x / W * 1000, y / H * 1000


# 정답: 바닥 데코타일, 천장 노출, 벽 wall_1 벽돌·wall_3 페인트, 부착물 4개
TRUTH_FX = [("sprinkler", [2.0, 6.0, 3.3]), ("sprinkler", [5.0, 6.0, 3.3]),
            ("detector", [3.6, 9.0, 3.3]), ("exit_sign", [7.2, 8.0, 2.3])]
WALL_TRUTH = {"wall_1": "wall_brick", "wall_3": "wall_paint", "wall_2": "wall_paint", "wall_0": "wall_paint"}
CAMS = [([3.6, 2.0, 1.5], 0, 25), ([3.6, 3.0, 1.5], -60, 20), ([3.6, 4.0, 1.5], 60, 20),
        ([2.0, 5.0, 1.5], -40, 35), ([5.0, 4.0, 1.5], 20, 30), ([3.6, 7.0, 1.5], -90, 10), ([4.5, 10.0, 1.5], -120, 10)]


def make_store(folder, noise=True):
    s = before_vl()
    room_w, room_d, h = 7.2, 11.5, s["room"]["ceiling_h"]
    frames, answers = [], []
    for k, (pos, yaw, pitch) in enumerate(CAMS):
        name = f"S03_{k:04d}"
        origin, dirs, basis = camera(pos, yaw, pitch)
        pts = point_map(origin, dirs, room_w, room_d, h)
        np.save(folder / f"{name}.npy", pts.astype(np.float16))
        frames.append({"image": f"{name}.jpg", "width": W, "height": H, "walls": None})
        boxes = []
        for kind, p in TRUTH_FX:
            c = project(p, origin, basis)
            if c:
                half = 12 if kind == "exit_sign" else 8
                boxes.append({"label": kind, "bbox": [c[0] - half, c[1] - half, c[0] + half, c[1] + half]})
        if noise and k == 2:  # 한 장에만 나온 헛잡음 → 버려야 함
            boxes.append({"label": "detector", "bbox": [480, 470, 520, 520]})
        # 그 사진에서 가장 넓게 보인 벽의 재질로 답함 (시험 정답 만들기용, 코드와 같은 계산)
        wall_share = {w["id"]: V.wall_pixels(pts.reshape(-1, 3), w, s["openings"]).sum() for w in s["walls"]}
        top = max(wall_share, key=wall_share.get)
        answers.append({"id": f"{name}_m", "output": json.dumps(
            {"floor": "floor_decotile", "wall": WALL_TRUTH[top], "ceiling": "ceiling_exposed"})})
        answers.append({"id": f"{name}_f", "output": "```json\n" + json.dumps({"objects": boxes}) + "\n```"})
    (folder / "transforms.json").write_text(json.dumps({"store_id": "S03", "keyframes": frames}), encoding="utf-8")
    (folder / "space_before.json").write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
    (folder / "answers.jsonl").write_text("".join(json.dumps(a) + "\n" for a in answers), encoding="utf-8")
    return s


class VLToSpace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = pathlib.Path(cls.tmp.name)
        make_store(cls.dir)
        cls.vl, cls.space, cls.info = V.run(cls.dir, cls.dir / "space_before.json", cls.dir / "answers.jsonl")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_fixture_positions(self):
        got = {(f["type"], tuple(f["pos"])) for f in self.vl["fixtures"]}
        self.assertEqual(len(self.vl["fixtures"]), len(TRUTH_FX), got)
        for kind, p in TRUTH_FX:
            near = [f for f in self.vl["fixtures"] if f["type"] == kind and math.dist(f["pos"], p) < 0.2]
            self.assertEqual(len(near), 1, f"{kind} {p} → {got}")

    def test_noise_dropped(self):
        self.assertEqual(self.info["fixtures_dropped"], 1)

    def test_views_visible_conf(self):
        for f in self.vl["fixtures"]:
            self.assertGreaterEqual(f["views"], 2)
            self.assertLessEqual(f["views"], f["visible"])
            self.assertAlmostEqual(f["conf"], round(f["views"] / f["visible"], 2))

    def test_surfaces(self):
        s = self.vl["surfaces"]
        self.assertEqual((s["floor"], s["ceiling"]), ("floor_decotile", "ceiling_exposed"))
        self.assertEqual(s["ceiling_conf"], 1.0)

    def test_walls(self):
        got = {w["id"]: w["material"] for w in self.vl["walls"]}
        voted = {k for k, v in got.items() if v}
        self.assertTrue(voted)
        for wid in voted:
            self.assertEqual(got[wid], WALL_TRUTH[wid])

    def test_space_sources(self):
        s = self.space
        self.assertEqual(s["surfaces"]["floor_source"], "vl")
        self.assertTrue(all(f["source"] == "vl" for f in s["fixtures"]))
        self.assertTrue(all((w["material"] is None) == (w["material_source"] is None) for w in s["walls"]))

    def test_vl_result_schema(self):
        import jsonschema
        sch = json.loads((REPO / "docs" / "schemas" / "acoustic" / "vl_result.schema.json").read_text(encoding="utf-8"))
        jsonschema.validate(self.vl, sch)

    def test_validate_space(self):
        path = self.dir / "space_after.json"
        V.write_json(path, self.space)
        done = subprocess.run([sys.executable, str(VALIDATE), str(path)], capture_output=True, encoding="utf-8", errors="replace")
        self.assertEqual(done.returncode, 0, (done.stdout or "") + (done.stderr or ""))

    def test_requests(self):
        rows = V.requests(self.dir)
        self.assertEqual(len(rows), 2 * len(CAMS))
        self.assertIn("재질", rows[0]["prompt"])
        self.assertIn("부착물", rows[1]["prompt"])

    def test_missing_point_map(self):
        (self.dir / "S03_0000.npy").rename(self.dir / "x.npy")
        try:
            with self.assertRaises(SystemExit):
                V.load_frames(self.dir)
        finally:
            (self.dir / "x.npy").rename(self.dir / "S03_0000.npy")


if __name__ == "__main__":
    unittest.main(verbosity=2)
