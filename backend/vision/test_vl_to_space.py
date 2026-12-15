"""vl_to_space.py 시험: 가상 방(공간 예시 S03 크기)에 카메라를 두고 점 지도를 직접 계산해, 답 → 3D 가 맞는지 본다.
실제 매장 점 지도(혁준 2단계)가 오기 전 검사용. 실행: python -I -X utf8 test_vl_to_space.py
"""
import contextlib
import io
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

REPO = HERE.parents[1]
EXAMPLE = REPO / "docs" / "schemas" / "space" / "examples" / "space_S03.json"
VALIDATE = REPO / "docs" / "schemas" / "space" / "tools" / "validate_space.py"
W, H = 72, 128  # 점 지도 크기 (실제 288×512 의 1/4, 시험을 빠르게)
FOV = math.radians(70)  # 세로 화각
CONF_ROWS = 12  # #89 형식 시험에서 신뢰도를 낮게 둔 아래 줄 수


def before_vl():
    s = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    s["surfaces"].update({k: None for k in ("floor", "ceiling", "floor_conf", "ceiling_conf")})
    for w in s["walls"]:
        w["material"] = None
    s["fixtures"] = []
    return s


# 원본 프레임 → 키프레임 (#89 vl2_prep 과 같은 관계): 원본을 S 로 줄인 뒤 (CX, CY) 에서 W×H 자름
OW, OH, S, CX, CY = 1080, 1920, 0.08, 7.0, 13.0  # 줄인 크기 86.4×153.6 → 72×128 자름


def camera(pos, yaw_deg, pitch_deg, orig=False):
    """반환: 키프레임 화소마다 광선 방향 (H, W, 3). yaw 0 = +y(안쪽), 시계 반대 +, pitch + = 위.
    orig=True 면 카메라 화면 = 원본 프레임(OW×OH), 키프레임은 그 일부 (project 도 원본 기준 0~1000)"""
    yaw, pitch = math.radians(yaw_deg), math.radians(pitch_deg)
    fwd = np.array([-math.sin(yaw) * math.cos(pitch), math.cos(yaw) * math.cos(pitch), math.sin(pitch)])
    right = np.array([math.cos(yaw), math.sin(yaw), 0.0])
    up = np.cross(right, fwd)
    sw, sh = (OW, OH) if orig else (W, H)
    f = (sh / 2) / math.tan(FOV / 2)
    xs, ys = np.arange(W) + 0.5, np.arange(H) + 0.5
    if orig:
        xs, ys = (xs + CX) / S, (ys + CY) / S
    u = (xs - sw / 2) / f
    v = (ys - sh / 2) / f
    uu, vv = np.meshgrid(u, v)
    d = fwd[None, None] + uu[..., None] * right[None, None] - vv[..., None] * up[None, None]
    return np.array(pos, float), d / np.linalg.norm(d, axis=2, keepdims=True), (fwd, right, up, f, sw, sh)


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
    fwd, right, up, f, sw, sh = basis
    d = np.array(point) - origin
    z = d @ fwd
    if z <= 0.1:
        return None
    x = sw / 2 + f * (d @ right) / z
    y = sh / 2 - f * (d @ up) / z
    if not (0 <= x < sw and 0 <= y < sh):
        return None
    return x / sw * 1000, y / sh * 1000


# 정답: 바닥 데코타일, 천장 노출, 벽 wall_1 벽돌·wall_3 페인트, 부착물 4개
TRUTH_FX = [("sprinkler", [2.0, 6.0, 3.3]), ("sprinkler", [5.0, 6.0, 3.3]),
            ("detector", [3.6, 9.0, 3.3]), ("exit_sign", [7.2, 8.0, 2.3])]
WALL_TRUTH = {"wall_1": "wall_brick", "wall_3": "wall_paint", "wall_2": "wall_paint", "wall_0": "wall_paint"}
CAMS = [([3.6, 2.0, 1.5], 0, 25), ([3.6, 3.0, 1.5], -60, 20), ([3.6, 4.0, 1.5], 60, 20),
        ([2.0, 5.0, 1.5], -40, 35), ([5.0, 4.0, 1.5], 20, 30), ([3.6, 7.0, 1.5], -90, 10), ([4.5, 10.0, 1.5], -120, 10)]


def make_store(folder, noise=True, orig=False):
    """orig=True: #89 형식 (원본 기준 박스, scale·crop, 신뢰도 지도, conf_threshold, <ID>_space.json)"""
    s = before_vl()
    room_w, room_d, h = 7.2, 11.5, s["room"]["ceiling_h"]
    frames, answers = [], []
    views = [0] * len(TRUTH_FX)  # orig: 정답 부착물이 키프레임 안에 들어온 장 수
    for k, (pos, yaw, pitch) in enumerate(CAMS):
        name = f"S03_{k:04d}"
        origin, dirs, basis = camera(pos, yaw, pitch, orig)
        pts = point_map(origin, dirs, room_w, room_d, h)
        frame = {"image": f"{name}.jpg", "width": W, "height": H, "walls": None}
        if orig:
            conf = np.full((H, W), 5.0, np.float32)
            conf[-CONF_ROWS:] = np.linspace(1.0, 3.0, CONF_ROWS)[:, None]  # 아래 줄은 신뢰도 1~3 → 버려야 함
            np.save(folder / f"{name}_conf.npy", conf)
            pts = pts.copy()
            pts[-CONF_ROWS:, :3] = 0.0  # 버려지지 않으면 엉뚱한 위치(원점)가 섞이도록
            frame.update({"original": f"{name}_orig.jpg", "orig_width": OW, "orig_height": OH,
                          "scale": S, "crop_x": CX, "crop_y": CY})
        np.save(folder / f"{name}.npy", pts.astype(np.float16))
        frames.append(frame)
        boxes = []
        for j, (kind, p) in enumerate(TRUTH_FX):
            c = project(p, origin, basis)
            if c and orig:
                kx, ky = c[0] / 1000 * OW * S - CX, c[1] / 1000 * OH * S - CY
                views[j] += (0 <= kx < W and 0 <= ky < H)
            if c:
                half = 12 if kind == "exit_sign" else 8
                boxes.append({"label": kind, "bbox": [c[0] - half, c[1] - half, c[0] + half, c[1] + half]})
        if noise and k == 2:  # 한 장에만 나온 헛잡음 → 버려야 함
            boxes.append({"label": "detector", "bbox": [480, 470, 520, 520]})
        # 그 사진에서 가장 넓게 보인 벽의 재질로 답함 (시험 정답 만들기용, 코드와 같은 계산)
        good = pts[:-CONF_ROWS] if orig else pts
        wall_share = {w["id"]: V.wall_pixels(good.reshape(-1, 3), w, s["openings"]).sum() for w in s["walls"]}
        top = max(wall_share, key=wall_share.get)
        answers.append({"id": f"{name}_m", "output": json.dumps(
            {"floor": "floor_decotile", "wall": WALL_TRUTH[top], "ceiling": "ceiling_exposed"})})
        answers.append({"id": f"{name}_f", "output": "```json\n" + json.dumps({"objects": boxes}) + "\n```"})
    meta = {"store_id": "S03", "keyframes": frames}
    if orig:
        meta["conf_threshold"] = 3.0
    (folder / "transforms.json").write_text(json.dumps(meta), encoding="utf-8")
    (folder / ("S03_space.json" if orig else "space_before.json")).write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
    (folder / "answers.jsonl").write_text("".join(json.dumps(a) + "\n" for a in answers), encoding="utf-8")
    make_store.views = views
    return s


class VLToSpace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = pathlib.Path(cls.tmp.name)
        make_store(cls.dir)
        cls.vl, cls.space, cls.info = V.run(cls.dir, cls.dir / "space_before.json", cls.dir / "answers.jsonl",
                                            keep_single=False)  # 2장 이상만 (1장짜리는 VLToSpaceFallback 에서)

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



class VLToSpaceFallback(unittest.TestCase):
    """보완 2가지: 면을 본 장이 0장이면 답 전체로 투표(conf 낮춤), 1장에서만 본 부착물을 낮은 conf 로 남김"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = pathlib.Path(cls.tmp.name)
        space = make_store(cls.dir)
        h = space["room"]["ceiling_h"]
        for f in cls.dir.glob("S03_????.npy"):  # 천장 점을 모두 지움 (어두운 노출 천장처럼)
            p = np.load(f).astype(np.float32)
            p[np.abs(p[..., 2] - h) <= V.FLOOR_Z] = np.nan
            np.save(f, p.astype(np.float16))
        cls.base = V.run(cls.dir, cls.dir / "space_before.json", cls.dir / "answers.jsonl")
        cls.tmp2 = tempfile.TemporaryDirectory()  # 천장 점을 안 지운 매장 (천장에 붙은 부착물 시험용)
        cls.dir2 = pathlib.Path(cls.tmp2.name)
        make_store(cls.dir2)
        args = (cls.dir2, cls.dir2 / "space_before.json", cls.dir2 / "answers.jsonl")
        cls.plain = V.run(*args, keep_single=False)
        cls.single = V.run(*args)  # 기본값 = 1장 부착물 남김

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()
        cls.tmp2.cleanup()

    def test_ceiling_vote_without_points(self):
        vl, _, info = self.base
        self.assertEqual(info["ceiling_seen"], 0)
        self.assertEqual(vl["surfaces"]["ceiling"], "ceiling_exposed")
        self.assertEqual(vl["surfaces"]["ceiling_conf"], V.NO_POINTS_CONF)  # 모두 같은 답 1.0 × 0.5
        self.assertTrue(any("surface_no_points: ceiling" in w for w in info["warnings"]), info["warnings"])
        self.assertFalse(any("floor" in w for w in info["warnings"]))  # 바닥은 점이 있어 그대로

    def test_floor_unchanged_when_seen(self):
        vl, _, _ = self.base
        self.assertEqual(vl["surfaces"]["floor"], "floor_decotile")
        self.assertEqual(vl["surfaces"]["floor_conf"], 1.0)

    def test_no_warning_in_normal_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_store(pathlib.Path(tmp))
            _, _, info = V.run(tmp, pathlib.Path(tmp) / "space_before.json", pathlib.Path(tmp) / "answers.jsonl")
        self.assertEqual(info["warnings"], [])

    def test_single_view_dropped_with_no_keep_single(self):
        self.assertEqual(self.plain[2]["fixtures_kept"], len(TRUTH_FX))
        self.assertEqual(self.plain[2]["fixtures_dropped"], 1)  # 한 장에만 나온 헛잡음

    def test_default_keeps_single_and_cli_flags(self):
        self.assertEqual(self.single[2]["fixtures_kept"], len(TRUTH_FX) + 1)  # 기본값이 켜짐
        out = {}
        for flag in ("--no-keep-single", "--keep-single", None):
            vl_path, space_path = self.dir2 / f"vl{flag}.json", self.dir2 / f"sp{flag}.json"
            argv = ["merge", str(self.dir2), str(self.dir2 / "answers.jsonl"), "--space", str(self.dir2 / "space_before.json"),
                    "--vl", str(vl_path), "--space-out", str(space_path)] + ([flag] if flag else [])
            with contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO(), encoding="utf-8")):
                V.main(argv)
            out[flag] = len(json.loads(vl_path.read_text(encoding="utf-8"))["fixtures"])
        self.assertEqual(out["--no-keep-single"], len(TRUTH_FX))
        self.assertEqual(out["--keep-single"], len(TRUTH_FX) + 1)
        self.assertEqual(out[None], len(TRUTH_FX) + 1)

    def test_single_view_kept_with_low_conf(self):
        vl, space, info = self.single
        self.assertEqual(info["fixtures_kept"], len(TRUTH_FX) + 1)
        self.assertEqual(info["fixtures_dropped"], 0)
        one = [f for f in vl["fixtures"] if f["views"] == 1]
        self.assertEqual(len(one), 1)
        self.assertLessEqual(one[0]["conf"], 0.5)
        self.assertEqual(one[0]["conf"], round(1 / one[0]["visible"], 2))  # 스키마 규칙 conf = views ÷ visible
        for f in vl["fixtures"]:
            if f["views"] >= 2:
                self.assertEqual(f["conf"], round(f["views"] / f["visible"], 2))  # 2장 이상은 그대로
        self.assertEqual(len([f for f in space["fixtures"] if f["source"] == "vl"]), len(TRUTH_FX) + 1)

    def test_single_view_vent_dropped(self):
        """환기구만: 1장짜리는 버리고, 2장 이상은 남김. 다른 종류의 1장짜리는 그대로 남음"""
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp)
            make_store(d, noise=False)
            rows = [json.loads(x) for x in (d / "answers.jsonl").read_text(encoding="utf-8").splitlines()]
            for r in rows:  # 3번째 장(번호 2)에만 환기구 1개와 감지기 1개 추가
                if r["id"] == "S03_0002_f":
                    boxes = json.loads(r["output"].split("\n", 1)[1].rsplit("\n", 1)[0])["objects"]
                    boxes += [{"label": "vent", "bbox": [300, 470, 340, 520]}, {"label": "detector", "bbox": [660, 470, 700, 520]}]
                    r["output"] = json.dumps({"objects": boxes})
            (d / "answers.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
            vl, _, info = V.run(d, d / "space_before.json", d / "answers.jsonl")
        kinds = [(f["type"], f["views"]) for f in vl["fixtures"]]
        self.assertNotIn("vent", [k for k, _ in kinds], kinds)
        self.assertIn(("detector", 1), kinds)
        self.assertEqual(info["fixtures_dropped"], 1)

    def test_two_view_vent_kept(self):
        frames = [{"name": f"f{i}", "points": np.full((H, W, 3), 2.0, np.float32), "orig": None} for i in range(2)]
        answers = {f["name"]: {"boxes": [("vent", [400, 400, 600, 600])]} for f in frames}
        out, dropped = V.fixtures(frames, answers, 3.3)
        self.assertEqual([(f["type"], f["views"]) for f in out], [("vent", 2)])
        self.assertEqual(dropped, 0)

    def test_validate_space_with_single(self):
        path = self.dir2 / "space_single.json"
        V.write_json(path, self.single[1])
        done = subprocess.run([sys.executable, str(VALIDATE), str(path)], capture_output=True, encoding="utf-8", errors="replace")
        self.assertEqual(done.returncode, 0, (done.stdout or "") + (done.stderr or ""))


class VLToSpaceOriginal(unittest.TestCase):
    """#89 형식: 원본 프레임 기준 박스 → scale·crop 으로 키프레임 화소, 신뢰도 ≤ 3 화소 버림"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = pathlib.Path(cls.tmp.name)
        make_store(cls.dir, orig=True)
        cls.views = make_store.views
        cls.vl, cls.space, cls.info = V.run(cls.dir, None, cls.dir / "answers.jsonl", keep_single=False)  # 공간 JSON 은 <ID>_space.json

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_positions_from_original_boxes(self):
        # 원본 박스는 화면 밖(잘린 곳)에도 있음 → 키프레임 안에 2장 이상 들어온 것만 나와야 함
        got = {(f["type"], tuple(f["pos"])) for f in self.vl["fixtures"]}
        expect = [fx for fx, v in zip(TRUTH_FX, self.views) if v >= V.MIN_VIEWS]
        self.assertGreaterEqual(len(expect), 3)
        self.assertLess(len(expect), len(TRUTH_FX))  # 잘린 곳에만 걸친 것이 버려지는지도 봄
        for kind, p in expect:
            near = [f for f in self.vl["fixtures"] if f["type"] == kind and math.dist(f["pos"], p) < 0.2]
            self.assertEqual(len(near), 1, f"{kind} {p} → {got}")
        self.assertEqual(len(self.vl["fixtures"]), len(expect), got)

    def test_low_conf_dropped(self):
        _, frames = V.load_frames(self.dir)
        for f in frames:
            low = f["points"][-CONF_ROWS:]
            self.assertTrue(np.isnan(low).all())
            self.assertFalse(np.isnan(f["points"][:-CONF_ROWS]).any())

    def test_box_mapping(self):
        _, frames = V.load_frames(self.dir)
        f = frames[0]
        # 키프레임 왼쪽 위 화소의 원본 좌표 → 0~1000
        x0, y0 = CX / S / OW * 1000, CY / S / OH * 1000
        x1, y1 = (CX + W) / S / OW * 1000, (CY + H) / S / OH * 1000
        got = V.to_keyframe([x0, y0, x1, y1], f)
        for a, b in zip(got, [0, 0, 1000, 1000]):
            self.assertAlmostEqual(a, b, places=3)
        self.assertIsNone(V.to_keyframe([0, 0, x0 * 0.9, 50], f))  # 키프레임 밖 (왼쪽 자른 곳)
        part = V.to_keyframe([x0 * 0.5, y0, x0 + 50, y0 + 50], f)  # 반쯤 걸침 → 잘라 냄
        self.assertEqual(part[0], 0)

    def test_fixture_just_outside_room(self):
        room = [[0, 0], [4, 0], [4, 3], [0, 3]]
        items = [{"type": "speaker", "pos": [2.0, -0.04, 2.5]}, {"type": "speaker", "pos": [1.0, 1.0, 2.5]},
                 {"type": "speaker", "pos": [2.0, -0.9, 2.5]}]
        got = V.into_room(items, room)  # 4cm 밖 → 벽 안쪽, 방 안 → 그대로, 90cm 밖 → 뺌
        self.assertEqual([f["pos"] for f in got], [[2.0, 0.05, 2.5], [1.0, 1.0, 2.5]])

    def test_without_original_unchanged(self):
        f = {"orig": None, "points": np.zeros((H, W, 3))}
        self.assertEqual(V.to_keyframe([1, 2, 3, 4], f), [1, 2, 3, 4])

    def test_validate_space(self):
        path = self.dir / "space_after.json"
        V.write_json(path, self.space)
        done = subprocess.run([sys.executable, str(VALIDATE), str(path)], capture_output=True, encoding="utf-8", errors="replace")
        self.assertEqual(done.returncode, 0, (done.stdout or "") + (done.stderr or ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
