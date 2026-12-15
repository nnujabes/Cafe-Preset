"""앱 단위 시험. 건축물대장은 가짜 조회, 분석은 대기 0초."""

import json
import re
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from importlib.util import find_spec

from fastapi.testclient import TestClient

import app as app_module
import lawsearch_mock
import lookup_mock

VALIDATOR = app_module.REPO_ROOT / "docs" / "schemas" / "space" / "tools" / "validate_space.py"
NULL_INPUT = {k: None for k in app_module.USER_INPUT_VALUES}


class AppTestBase(unittest.TestCase):
    def setUp(self) -> None:
        app_module.app.state.lookup_delay = 0.0
        app_module.app.state.analyze_delay = 0.0
        app_module.app.state.chat_delay = 0.0
        app_module.app.state.lookup_mode = "mock"
        app_module.app.state.lawsearch_mode = "mock"
        app_module.app.state.ax_mode = "mock"
        app_module.pipeline._module(app_module.paths.LAYOUT, "modify")  # 재질·모델 목록 위치는 3D 를 끄기 전에 정함
        viewer_off = unittest.mock.patch.dict("os.environ", {"CAFEPRESET_VIEWER_DATA": ""})
        viewer_off.start()
        self.addCleanup(viewer_off.stop)
        app_module.app.state.lawsearch_warmup_delay = 0.0
        self.client = TestClient(app_module.app)

    def _create_store(self, name: str = "테스트 카페") -> str:
        res = self.client.post("/stores", json={"name": name})
        self.assertEqual(res.status_code, 200)
        return res.json()["store_id"]

    def _wait_for_job(self, job_id: str) -> dict:
        for _ in range(300):
            res = self.client.get(f"/jobs/{job_id}")
            self.assertEqual(res.status_code, 200)
            body = res.json()
            if body["status"] in ("done", "failed"):
                return body
            time.sleep(0.01)
        self.fail(f"작업 {job_id} 이 시간 안에 끝나지 않았습니다")

    def _lookup(self, store_id: str, address: str, **lookup) -> dict:
        body: dict = {"address": address}
        if lookup:
            body["lookup"] = lookup
        res = self.client.put(f"/stores/{store_id}/input", json=body)
        self.assertEqual(res.status_code, 200, res.text)
        return self._wait_for_job(res.json()["job_id"])

    def _upload(self, store_id: str, name: str = "store.mp4", body: bytes = b"\x00" * 2048, ctype: str = "video/mp4"):
        return self.client.post(f"/stores/{store_id}/video", files={"file": (name, body, ctype)})

    def _analyzed_store(self) -> str:
        store_id = self._create_store()
        self.assertEqual(self._upload(store_id).status_code, 200)
        job_id = self.client.post(f"/stores/{store_id}/analyze").json()["job_id"]
        self.assertEqual(self._wait_for_job(job_id)["status"], "done")
        return store_id


class PagesTest(AppTestBase):
    def test_pages_serve_html_without_cdn(self) -> None:
        expect = {
            "/": "시작하기",
            "/address": "매장 주소",
            "/upload": "매장 영상을 올려 주세요",
            "/plan": "배치 후보",
        }
        for path, text in expect.items():
            res = self.client.get(path)
            self.assertEqual(res.status_code, 200, path)
            self.assertIn(text, res.text, path)
            self.assertNotIn("cdn.jsdelivr", res.text, path)

    def test_home_start(self) -> None:
        # 12.15 홈: 시작하기 하나 (주소는 영상 화면에서 "주소 넣기"), 뒤에 예시 매장 3D
        html = self.client.get("/").text
        self.assertIn('href="/upload"', html)
        self.assertIn("c1:home_a", html)

    def test_home_scenes(self) -> None:
        for c in "abc":
            res = self.client.get(f"/assets/c1view/home_{c}.json")
            self.assertEqual(res.status_code, 200, c)
            self.assertEqual(res.json()["store_id"], f"home_{c}", c)
        self.assertEqual(self.client.get("/assets/c1view/home_d.json").status_code, 404)

    def test_removed_pages(self) -> None:
        for path in ("/details", "/checkup", "/material"):
            self.assertEqual(self.client.get(path).status_code, 404, path)
        plan = self.client.get("/plan").text
        for text in ("/recommend", "/law/search", "/checkup", "직접 확인할 것", "영상에서 찾은 재질"):
            self.assertIn(text, plan)
        self.assertNotIn("empty/acoustic", plan)


class MessagesTest(AppTestBase):
    """사장님용 문장(#79)과 오류 reason (API 문서 v0.3 5.4)."""

    def test_messages_js_served_and_used(self) -> None:
        res = self.client.get("/static/messages.js")
        self.assertEqual(res.status_code, 200)
        self.assertIn("javascript", res.headers["content-type"])
        for key in ("not_found", "bad_input", "stale", "busy", "not_ready:order", "not_ready:warming",
                    "read_only", "module_failed", "building", "merge", "mood_image"):
            self.assertIn(key, res.text)
        for page in ("/address", "/upload", "/plan"):  # 첫 화면은 링크만 있어 안 씀
            self.assertIn('<script src="/static/messages.js"></script>', self.client.get(page).text, page)

    def test_error_has_reason(self) -> None:
        store_id = self._create_store()
        body = self.client.post(f"/stores/{store_id}/analyze").json()["error"]
        self.assertEqual((body["code"], body["reason"]), ("not_ready", "order"))
        body = self.client.get(f"/stores/{store_id}/checkup").json()["error"]
        self.assertEqual((body["code"], body["reason"]), ("not_ready", "order"))
        body = self.client.get("/stores/없음").json()["error"]
        self.assertEqual((body["code"], body["reason"]), ("not_found", None))
        body = self.client.post("/stores", json={}).json()["error"]
        self.assertEqual((body["code"], body["reason"]), ("bad_input", None))

    def test_law_not_ready_is_warming(self) -> None:
        lawsearch_mock.reset()
        store_id = self._create_store()
        body = self.client.post(f"/stores/{store_id}/law/search", json={"query": "주차"}).json()["error"]
        self.assertEqual((body["code"], body["reason"]), ("not_ready", "warming"))

class LookupTest(AppTestBase):
    def test_lookup_source_auto_checks_key_names_only(self) -> None:
        app_module.app.state.lookup_mode = "auto"
        with unittest.mock.patch.dict("os.environ", {k: "" for k in app_module.KEY_NAMES}):
            self.assertEqual(app_module.lookup_source(), "mock")
        with unittest.mock.patch.dict("os.environ", {k: "x" for k in app_module.KEY_NAMES}):
            self.assertEqual(app_module.lookup_source(), "real")

    def test_default_lookup_returns_real_shape(self) -> None:
        store_id = self._create_store()
        address = "서울 강남구 테헤란로 1 상가동 101호"
        job = self._lookup(store_id, address)
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["step"], "building")
        result = job["result"]
        self.assertEqual(set(result), {"building", "notes", "candidates", "detail"})
        self.assertEqual(
            result["building"],
            {"address": address, "use": "제2종근린생활시설", "floor": 1, "area_registered_m2": 42.5, "violation": None},
        )
        self.assertEqual(result["candidates"], {"addresses": [], "dongs": [], "units": []})
        self.assertIn(lookup_mock.VIOLATION_NOTE, result["notes"])
        store = self.client.get(f"/stores/{store_id}").json()
        self.assertEqual(store["building"]["area_registered_m2"], 42.5)
        self.assertEqual(store["lookup_source"], "mock")

    def test_general_building_note(self) -> None:
        job = self._lookup(self._create_store(), "서울 마포구 일반건축물 12")
        self.assertTrue(any(n.startswith("일반건축물") for n in job["result"]["notes"]))

    def test_multiple_units_then_pick_unit(self) -> None:
        store_id = self._create_store()
        result = self._lookup(store_id, "서울 종로구 여러호실")["result"]
        self.assertIsNotNone(result["building"])
        self.assertIsNone(result["building"]["area_registered_m2"])
        self.assertEqual(result["candidates"]["units"][0], {"dongNm": None, "hoNm": "101", "floor": 1})

        result2 = self._lookup(store_id, "서울 종로구 여러호실", ho="102")["result"]
        self.assertEqual(result2["building"]["area_registered_m2"], 42.5)
        self.assertEqual(result2["building"]["address"], "서울 종로구 여러호실 102호")

    def test_not_found_keeps_building_object(self) -> None:
        job = self._lookup(self._create_store(), "서울 못찾음 99")
        self.assertEqual(job["status"], "done")
        self.assertEqual(set(job["result"]["building"]), {"address", "use", "floor", "area_registered_m2", "violation"})
        self.assertIsNone(job["result"]["building"]["use"])
        self.assertIn("주소 검색 결과 없음", job["result"]["notes"])

    def test_error_lookup_fails_job(self) -> None:
        job = self._lookup(self._create_store(), "서울 오류 테스트")
        self.assertEqual(job["status"], "failed")
        self.assertEqual(job["error"], "조회 오류")

    def test_bad_input_and_not_found(self) -> None:
        store_id = self._create_store()
        for body in ({"address": "   "}, {}):
            res = self.client.put(f"/stores/{store_id}/input", json=body)
            self.assertEqual(res.status_code, 422, body)
            self.assertEqual(res.json()["error"]["code"], "bad_input")
        res = self.client.put("/stores/missing/input", json={"address": "서울 강남구 테헤란로 1"})
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.json()["error"]["code"], "not_found")
        self.assertEqual(self.client.get("/jobs/missing").status_code, 404)


class UserInputTest(AppTestBase):
    def test_save_user_input_without_lookup(self) -> None:
        store_id = self._create_store()
        res = self.client.put(f"/stores/{store_id}/input", json={"user_input": {"toilet": "shared", "district": " 마포구 "}})
        self.assertEqual(res.status_code, 200)
        self.assertIsNone(res.json()["job_id"])
        self.assertEqual(res.json()["user_input"], {**NULL_INPUT, "toilet": "shared", "district": "마포구"})

        res = self.client.put(f"/stores/{store_id}/input", json={"user_input": {"water_supply": "unknown"}})
        self.assertEqual(res.json()["user_input"]["toilet"], "shared")
        self.assertEqual(res.json()["user_input"]["water_supply"], "unknown")

    def test_user_input_during_analysis(self) -> None:
        app_module.app.state.analyze_delay = 0.05
        store_id = self._create_store()
        self._upload(store_id)
        job_id = self.client.post(f"/stores/{store_id}/analyze").json()["job_id"]
        res = self.client.put(f"/stores/{store_id}/input", json={"user_input": {"entrance_step": "yes"}})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.client.get(f"/stores/{store_id}").json()["state"], "analyzing")
        self._wait_for_job(job_id)

    def test_bad_user_input(self) -> None:
        store_id = self._create_store()
        for ui in ({"note": "1층"}, {"toilet": "maybe"}, {"district": 3}):
            res = self.client.put(f"/stores/{store_id}/input", json={"user_input": ui})
            self.assertEqual(res.status_code, 422, ui)


class VideoAnalyzeTest(AppTestBase):
    def test_upload_then_analyze_runs_steps(self) -> None:
        store_id = self._create_store()
        res = self._upload(store_id)
        self.assertEqual(res.json(), {"state": "uploaded", "filename": "store.mp4", "size": 2048})
        job_id = self.client.post(f"/stores/{store_id}/analyze").json()["job_id"]
        job = self._wait_for_job(job_id)
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["step"], "merge")
        self.assertIsNone(job["progress"])  # 가짜 분석은 잰 값이 없음: 화면이 걸린 시간(step_sec)으로 %를 냄
        self.assertGreaterEqual(job["step_sec"], 0)
        self.assertEqual(job["result"]["example"], "space_S03.json")
        self.assertEqual(self.client.get(f"/stores/{store_id}").json()["state"], "space_ready")
        self.assertIn("room", self.client.get(f"/stores/{store_id}/space").json())

    def test_real_video_reports_progress_and_early_model(self) -> None:
        """재질 찾기의 %와, 재질을 찾기 전에 미리 보여 주는 빈 매장 3D."""
        space = json.loads(app_module.EXAMPLE_SPACE_PATH.read_text(encoding="utf-8"))
        seen = {}

        def run(_video, _sid, on_step, on_progress, on_space) -> None:
            on_step("vl")
            on_space(space)
            on_progress(60)
            job = self.client.get(f"/jobs/{app_module._stores[store_id]['analyze_job_id']}").json()
            seen.update(job, scene=self.client.get(f"/assets/c1view/app_{store_id}_empty_early.json").status_code)
            raise RuntimeError("여기까지")

        store_id = self._create_store()
        pipe = app_module.video_pipeline
        with tempfile.TemporaryDirectory() as tmp, unittest.mock.patch.object(pipe, "work_root", lambda: Path(tmp)), \
                unittest.mock.patch.object(pipe, "enabled", lambda: True), unittest.mock.patch.object(pipe, "run", run), \
                unittest.mock.patch.object(pipe, "new_store_id", lambda: "S999"):
            self._upload(store_id)
            job = self._wait_for_job(self.client.post(f"/stores/{store_id}/analyze").json()["job_id"])
        self.assertIn("여기까지", job["error"])
        self.assertEqual((seen["step"], seen["progress"], seen["preview"], seen["scene"]), ("vl", 60, True, 200))

    def test_analyze_failure_stops_at_recon(self) -> None:
        store_id = self._create_store()
        self._upload(store_id, name="오류.mp4")
        job = self._wait_for_job(self.client.post(f"/stores/{store_id}/analyze").json()["job_id"])
        self.assertEqual(job["status"], "failed")
        self.assertEqual(job["step"], "recon")
        self.assertEqual(self.client.get(f"/stores/{store_id}").json()["state"], "failed")

    def test_analyze_and_space_need_video(self) -> None:
        store_id = self._create_store()
        self.assertEqual(self.client.post(f"/stores/{store_id}/analyze").json()["error"]["code"], "not_ready")
        self.assertEqual(self.client.get(f"/stores/{store_id}/space").status_code, 409)
        self.assertEqual(self.client.post("/stores/missing/analyze").status_code, 404)

    def test_bad_video_files(self) -> None:
        store_id = self._create_store()
        for name, body, ctype in (("menu.pdf", b"x", "application/pdf"), ("empty.mp4", b"", "video/mp4")):
            res = self._upload(store_id, name, body, ctype)
            self.assertEqual(res.status_code, 422, name)
            self.assertEqual(res.json()["error"]["code"], "bad_input")
        self.assertEqual(self._upload("missing").status_code, 404)


class CheckupTest(AppTestBase):
    def test_checkup_uses_owner_input_and_building(self) -> None:
        store_id = self._analyzed_store()
        self._lookup(store_id, "서울 강남구 테헤란로 1 101호")
        self.client.put(f"/stores/{store_id}/input", json={"user_input": {"toilet": "none"}})
        res = self.client.get(f"/stores/{store_id}/checkup")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["version"], "checkup_v0.5")
        items = {i["id"]: i for i in body["items"]}
        self.assertEqual(items["toilet"]["inputs_used"], ["user_input.toilet"])
        self.assertEqual(items["water_supply"]["status_ax"], "확인 필요")  # 아직 안 받음(null)
        self.assertIn("42.5", body["listing_summary"])

    def test_checkup_needs_analysis(self) -> None:
        res = self.client.get(f"/stores/{self._create_store()}/checkup")
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.json()["error"]["code"], "not_ready")


class SurfaceEditTest(AppTestBase):
    def test_view_shows_vl_result_and_json_options(self) -> None:
        store_id = self._analyzed_store()
        view = self.client.get(f"/stores/{store_id}/space/surfaces").json()
        self.assertEqual(view["floor"], {"value": "floor_decotile", "conf": 0.77, "source": "vl"})
        self.assertEqual([w["id"] for w in view["walls"]], ["wall_0", "wall_1", "wall_2", "wall_3"])
        self.assertEqual(list(view["options"]["floor"]), ["floor_tile", "floor_decotile", "floor_wood", "floor_concrete"])
        self.assertNotIn("floor_epoxy", view["options"]["floor"])
        self.assertIn("speaker", view["options"]["fixtures"])

    def test_edit_only_wrong_values(self) -> None:
        store_id = self._analyzed_store()
        res = self.client.put(
            f"/stores/{store_id}/space/surfaces",
            json={
                "floor": "floor_epoxy",
                "ceiling": "ceiling_exposed",  # 같은 값 → 고친 것 아님
                "walls": {"wall_2": "wall_wood"},
                "fixtures": {"remove": ["detector_0"], "add": ["extinguisher", "sprinkler"]},
            },
        )
        self.assertEqual(res.status_code, 200, res.text)
        view = res.json()
        self.assertEqual(view["floor"], {"value": "floor_concrete", "conf": 0.77, "source": "user"})
        self.assertEqual(view["ceiling"]["source"], "vl")
        walls = {w["id"]: w for w in view["walls"]}
        self.assertEqual((walls["wall_2"]["value"], walls["wall_2"]["source"]), ("wall_wood", "user"))
        self.assertEqual(walls["wall_0"]["source"], "vl")
        fixtures = {f["id"]: f for f in view["fixtures"]}
        self.assertNotIn("detector_0", fixtures)
        self.assertEqual(fixtures["sprinkler_1"]["source"], "user")
        self.assertEqual(fixtures["extinguisher_0"]["type"], "extinguisher")
        self.assertEqual(view["removed_fixtures"], ["detector_0"])

        space = self.client.get(f"/stores/{store_id}/space").json()
        self.assertEqual(space["surfaces"]["floor"], "floor_concrete")
        self.assertEqual(space["walls"][2]["material"], "wall_wood")
        self.assertNotIn("source", space["surfaces"])  # v1.9 전에는 공간 JSON 에 표시 칸을 넣지 않음

    def test_edit_rejects_bad_values(self) -> None:
        store_id = self._analyzed_store()
        for body in (
            {"floor": "wall_paint"},
            {"walls": {"wall_9": "wall_paint"}},
            {"walls": {"wall_0": "floor_wood"}},
            {"fixtures": {"remove": ["nope_0"]}},
            {"fixtures": {"add": ["chair"]}},
        ):
            res = self.client.put(f"/stores/{store_id}/space/surfaces", json=body)
            self.assertEqual(res.status_code, 422, body)
        res = self.client.put(f"/stores/{store_id}/space/surfaces", json={"floor": "other"})
        self.assertEqual(res.json()["floor"]["value"], "other")

    def test_write_sources_v19(self) -> None:
        store_id = self._analyzed_store()
        self.client.put(
            f"/stores/{store_id}/space/surfaces",
            json={"floor": "floor_wood", "walls": {"wall_1": "wall_tile"}, "fixtures": {"add": ["vent"]}},
        )
        space = self.client.get(f"/stores/{store_id}/space").json()
        self.assertEqual((space["surfaces"]["floor_source"], space["surfaces"]["ceiling_source"]), ("user", "vl"))
        self.assertEqual([w["material_source"] for w in space["walls"]], ["vl", "user", "vl", "vl"])
        fixtures = {f["id"]: f for f in space["fixtures"]}
        self.assertEqual((fixtures["vent_0"]["source"], fixtures["sprinkler_0"]["source"]), ("user", "vl"))
        self.assertIsNone(fixtures["vent_0"]["pos"])

    def test_confirm_without_change_marks_vl(self) -> None:
        store_id = self._analyzed_store()
        self.client.put(f"/stores/{store_id}/space/surfaces", json={})
        space = self.client.get(f"/stores/{store_id}/space").json()
        self.assertEqual(space["surfaces"]["floor_source"], "vl")
        self.assertTrue(all(w["material_source"] == "vl" for w in space["walls"]))
        self.assertTrue(all(f["source"] == "vl" for f in space["fixtures"]))

    def test_edited_space_passes_v19_validator(self) -> None:
        store_id = self._analyzed_store()
        self.client.put(
            f"/stores/{store_id}/space/surfaces",
            json={"ceiling": "ceiling_wood", "walls": {"wall_0": "wall_glass"},
                  "fixtures": {"remove": ["sprinkler_0"], "add": ["speaker", "vent"]}},
        )
        space = self.client.get(f"/stores/{store_id}/space").json()
        self.assertEqual(space["meta"]["schema"], "space_json_v1.9 (12.08)")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "space.json"
            path.write_text(json.dumps(space, ensure_ascii=False), encoding="utf-8")
            proc = subprocess.run([sys.executable, str(VALIDATOR), str(path)], capture_output=True, text=True, encoding="utf-8",
                                  env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_detector_sprinkler_need_check(self) -> None:
        self.assertEqual(app_module.CHECK_FIXTURES, ("detector", "sprinkler"))
        self.assertTrue(set(app_module.CHECK_FIXTURES) <= set(app_module.FIXTURE_NAMES))
        store_id = self._analyzed_store()
        view = self.client.get(f"/stores/{store_id}/space/surfaces").json()
        need = {f["id"]: f["needs_check"] for f in view["fixtures"]}
        self.assertEqual(need, {"sprinkler_0": True, "exit_sign_0": False, "detector_0": True, "speaker_0": False})

    def test_confirm_and_remove_mark_user(self) -> None:
        store_id = self._analyzed_store()
        res = self.client.put(
            f"/stores/{store_id}/space/surfaces",
            json={"fixtures": {"confirm": ["sprinkler_0"], "remove": ["detector_0"], "add": ["detector"]}},
        )
        self.assertEqual(res.status_code, 200, res.text)
        view = {f["id"]: f for f in res.json()["fixtures"]}
        self.assertEqual((view["sprinkler_0"]["source"], view["sprinkler_0"]["needs_check"]), ("user", False))
        self.assertNotIn("detector_0", view)
        self.assertFalse(view["detector_1"]["needs_check"])  # 사장님이 더한 것은 확인 안 함
        self.assertIn("detector_0", res.json()["removed_fixtures"])
        space = {f["id"]: f for f in self.client.get(f"/stores/{store_id}/space").json()["fixtures"]}
        self.assertEqual((space["sprinkler_0"]["source"], space["exit_sign_0"]["source"]), ("user", "vl"))

    def test_confirm_bad_input(self) -> None:
        store_id = self._analyzed_store()
        url = f"/stores/{store_id}/space/surfaces"
        self.assertEqual(self.client.put(url, json={"fixtures": {"confirm": ["없음_0"]}}).status_code, 422)
        both = {"fixtures": {"confirm": ["sprinkler_0"], "remove": ["sprinkler_0"]}}
        self.assertEqual(self.client.put(url, json=both).status_code, 422)

    def test_legacy_ids_only_materials(self) -> None:
        self.assertEqual(app_module.LEGACY_MATERIALS.get("floor_epoxy"), "floor_concrete")
        self.assertNotIn("nordic", app_module.LEGACY_MATERIALS)  # v2.0 스타일 옛 ID 는 재질이 아님
        store_id = self._analyzed_store()
        res = self.client.put(f"/stores/{store_id}/space/surfaces", json={"floor": "nordic"})
        self.assertEqual(res.status_code, 422)

    def test_edit_needs_analysis(self) -> None:
        store_id = self._create_store()
        self.assertEqual(self.client.get(f"/stores/{store_id}/space/surfaces").status_code, 409)
        self.assertEqual(self.client.put(f"/stores/{store_id}/space/surfaces", json={}).status_code, 409)




class PlanTest(AppTestBase):
    """후보 3안·음향·대화 (API 4장, 가짜)."""

    def test_swap_same_kind_changes_only_the_model(self) -> None:
        cand = {"style": "modern", "furniture": [{"id": "table_2_0", "type": "table_2", "size": [1.6, 0.7, 0.7]},
                                                 {"id": "sofa_0", "type": "sofa", "size": [1.8, 0.5, 0.8]}]}
        guide = app_module.guide
        self.assertEqual(guide.swap_op("table_2_0", "table_2", "table_2_oak_w", cand),
                         {"op": "replace", "target": "table_2_0", "with": "table_2_oak_w"})
        self.assertEqual(guide.swap_op("table_2_0", "sofa", "sofa_linen_w", cand)["instead"], "table_2_0")
        self.assertEqual(guide.swap_op("sofa_0", "sofa", "sofa_linen_w", cand)["op"], "add")  # 벽 벤치는 빼고 소파를 놓음

    def test_products_come_in_three_styles(self) -> None:
        rows = self.client.get("/products").json()
        self.assertEqual(list(rows), ["table_2", "table_4", "seat_single", "armchair", "sofa", "plant", "shelf"])
        self.assertTrue(all({"model", "file", "name", "style"} <= set(r) for items in rows.values() for r in items))

    def _chat(self, store_id: str, message: str, **kw):
        return self.client.post(f"/stores/{store_id}/chat", json={"message": message, **kw})

    def _chat_done(self, store_id: str, message: str, **kw) -> dict:
        res = self._chat(store_id, message, **kw)
        self.assertEqual(res.status_code, 200, res.text)
        job = self._wait_for_job(res.json()["job_id"])
        self.assertEqual(job["status"], "done", job)
        return job["result"]

    def _planned_store(self) -> str:
        store_id = self._analyzed_store()
        self.assertEqual(self._chat_done(store_id, "직장인 카페, 20석")["intent"], "requirements")
        return store_id

    def test_plan_page(self) -> None:
        html = self.client.get("/plan").text
        self.assertIn("배치 후보", html)
        self.assertNotIn("https://", html)
        self.assertIn('<script src="/static/messages.js"></script>', html)

    def test_chat_needs_analysis(self) -> None:
        store_id = self._create_store()
        err = self._chat(store_id, "20석").json()["error"]
        self.assertEqual((err["code"], err["reason"]), ("not_ready", "order"))
        self.assertEqual(self._chat(self._analyzed_store(), "  ").status_code, 422)

    def test_recommend_makes_three_without_talking(self) -> None:
        store_id = self._analyzed_store()
        res = self.client.post(f"/stores/{store_id}/recommend")
        self.assertEqual(res.status_code, 200, res.text)
        job = self._wait_for_job(res.json()["job_id"])
        self.assertEqual(job["status"], "done", job)
        cands = self.client.get(f"/stores/{store_id}/candidates").json()["candidates"]
        self.assertEqual([c["candidate_id"] for c in cands], ["a", "b", "c"])
        self.assertEqual(self.client.post(f"/stores/{store_id}/recommend").json()["error"]["code"], "stale")
        self.assertEqual(self.client.post("/stores/missing/recommend").status_code, 404)

    def test_objects_have_names_not_ids(self) -> None:
        store_id = self._planned_store()
        objects = self.client.get(f"/stores/{store_id}/candidates/a/objects").json()["objects"]
        furniture = self.client.get(f"/stores/{store_id}/candidates/a").json()["furniture"]
        self.assertEqual([o["id"] for o in objects], [f["id"] for f in furniture])
        for obj in objects:
            self.assertNotIn("_", obj["label"])
            self.assertIn(obj["id"], obj["group"])
        self.assertEqual(self.client.get(f"/stores/{store_id}/candidates/z/objects").status_code, 404)

    def test_screen_names_follow_ax_places(self) -> None:
        store_id = self._planned_store()
        space = self.client.get(f"/stores/{store_id}/space").json()
        candidate = self.client.get(f"/stores/{store_id}/candidates/a").json()
        said = dict(app_module.axlink.object_list(space, candidate))
        got = app_module.axlink.screen_objects(space, candidate)
        for obj in got:
            name, _, place = said[obj["id"]].partition(", ")
            self.assertTrue(obj["label"].startswith(name), obj)
            if place:
                self.assertTrue(obj["label"].endswith(f"({place})"), obj)
        self.assertTrue(any("테이블 세트" in o["label"] for o in got))
        self.assertTrue(any(o["fixed"] and o["label"] == "카운터" for o in got))

    def test_no_candidates_yet_is_empty_list(self) -> None:
        store_id = self._analyzed_store()
        self.assertEqual(self.client.get(f"/stores/{store_id}/candidates").json()["candidates"], [])

    def test_clarify_answer_reject(self) -> None:
        store_id = self._analyzed_store()
        r = self._chat_done(store_id, "직장인 카페")
        self.assertEqual((r["intent"], r["field"]), ("clarify", "seats"))
        self.assertIn("20석", r["options"])
        self.assertEqual(self._chat_done(store_id, "로스팅이 뭐예요?")["intent"], "answer")
        self.assertEqual(self._chat_done(store_id, "벽 철거해 줘")["intent"], "reject")
        self.assertEqual(self.client.get(f"/stores/{store_id}/candidates").json()["candidates"], [])

    def test_requirements_makes_three_candidates(self) -> None:
        store_id = self._planned_store()
        body = self.client.get(f"/stores/{store_id}/candidates").json()
        cands = body["candidates"]
        self.assertEqual([c["candidate_id"] for c in cands], ["a", "b", "c"])
        self.assertEqual([c["style"] for c in cands], ["white_minimal", "vintage_industrial", "modern"])
        self.assertEqual([c["style_name"] for c in cands], ["화이트 미니멀", "빈티지 인더스트리얼", "모던"])
        for c in cands:
            self.assertEqual((c["revision"], c["base_version"], c["acoustic_stale"]), (1, body["base_version"], False))
            self.assertTrue(c["warnings"])  # 예시 음향은 울림 시간이 목표보다 김
        cand = self.client.get(f"/stores/{store_id}/candidates/b").json()
        self.assertEqual((cand["candidate_id"], cand["style"]), ("b", "vintage_industrial"))
        self.assertEqual(self.client.get(f"/stores/{store_id}/candidates/z").status_code, 404)

    def test_acoustic_shape_and_occupancy(self) -> None:
        store_id = self._planned_store()
        url = f"/stores/{store_id}/candidates/a/acoustic"
        body = self.client.get(url).json()
        heat, summary = body["heatmap"], body["summary"]
        self.assertEqual((heat["candidate_id"], heat["candidate_revision"], heat["occupancy"]), ("a", 1, "occ_weekday"))
        self.assertEqual((len(heat["values"]), len(heat["values"][0])), (heat["rows"], heat["cols"]))
        self.assertEqual(summary["candidate_revision"], 1)
        self.assertFalse(body["stale"])
        self.assertTrue(any("평일" in t for t in body["warning_texts"]))
        peak = self.client.get(url, params={"occupancy": "occ_peak"}).json()["heatmap"]
        self.assertLess(peak["max"], heat["max"])
        self.assertEqual(self.client.get(url, params={"occupancy": "rain"}).status_code, 422)

    def test_modify_bumps_revision_and_shows_messages(self) -> None:
        store_id = self._planned_store()
        r = self._chat_done(store_id, "좌석 늘려 줘", candidate_id="a", revision=1, base_version=1)
        self.assertEqual(r["intent"], "modify")
        self.assertEqual(r["changed_candidates"], ["a"])
        ex = r["exec_result"]
        self.assertEqual((ex["candidate_id"], ex["new_revision"]), ("a", 2))
        self.assertTrue(ex["failed"][0]["message"])
        self.assertTrue(ex["notices"])
        cands = {c["candidate_id"]: c for c in self.client.get(f"/stores/{store_id}/candidates").json()["candidates"]}
        self.assertEqual((cands["a"]["revision"], cands["b"]["revision"]), (2, 1))
        heat = self.client.get(f"/stores/{store_id}/candidates/a/acoustic").json()["heatmap"]
        self.assertEqual(heat["candidate_revision"], 2)

    def test_stale_revision(self) -> None:
        store_id = self._planned_store()
        self._chat_done(store_id, "좌석 늘려 줘", candidate_id="a", revision=1, base_version=1)
        res = self._chat(store_id, "좌석 늘려 줘", candidate_id="a", revision=1, base_version=1)
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.json()["error"]["code"], "stale")
        self.assertEqual(self._chat(store_id, "좌석 늘려 줘").status_code, 422)  # candidate_id 없음

    def test_acoustic_failure_leaves_stale(self) -> None:
        store_id = self._planned_store()
        self._chat_done(store_id, "좌석 늘려 줘 음향실패", candidate_id="c", revision=1, base_version=1)
        body = self.client.get(f"/stores/{store_id}/candidates/c/acoustic").json()
        self.assertTrue(body["stale"])
        self.assertEqual(body["heatmap"]["candidate_revision"], 1)
        cands = {c["candidate_id"]: c for c in self.client.get(f"/stores/{store_id}/candidates").json()["candidates"]}
        self.assertTrue(cands["c"]["acoustic_stale"])

    def test_clarify_target_without_selected_object(self) -> None:
        store_id = self._planned_store()
        r = self._chat_done(store_id, "소파 옮겨 줘", candidate_id="a", revision=1, base_version=1)
        self.assertEqual((r["intent"], r["field"]), ("clarify", "target"))
        r = self._chat_done(store_id, "소파 옮겨 줘", candidate_id="a", revision=1, base_version=1, selected_object="sofa_0")
        self.assertEqual(r["intent"], "modify")

    def test_new_video_clears_candidates(self) -> None:
        store_id = self._planned_store()
        self.assertEqual(self._upload(store_id).status_code, 200)
        self.assertEqual(self.client.get(f"/stores/{store_id}/candidates").status_code, 409)

class LawSearchTest(AppTestBase):
    def setUp(self) -> None:
        super().setUp()
        lawsearch_mock.warmup()

    def tearDown(self) -> None:
        lawsearch_mock.reset()

    def _search(self, store_id: str, query: str):
        return self.client.post(f"/stores/{store_id}/law/search", json={"query": query})

    def test_found_shape(self) -> None:
        store_id = self._create_store()
        res = self._search(store_id, "주차 몇 대 필요해요?")
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertTrue(body["found"])
        self.assertEqual(body["source"], "mock")
        self.assertLessEqual(len(body["results"]), 5)
        for r in body["results"]:
            self.assertEqual(set(r), {"chunk_id", "law", "where", "summary", "text"})

    def test_not_found(self) -> None:
        store_id = self._create_store()
        body = self._search(store_id, "고양이").json()
        self.assertFalse(body["found"])
        self.assertEqual(body["results"], [])

    def test_bad_input_and_unknown_store(self) -> None:
        store_id = self._create_store()
        self.assertEqual(self._search(store_id, "   ").json()["error"]["code"], "bad_input")
        self.assertEqual(self._search(store_id, "가" * 201).status_code, 422)
        self.assertEqual(self._search("없는매장", "주차").status_code, 404)

    def test_not_ready(self) -> None:
        lawsearch_mock.reset()
        store_id = self._create_store()
        res = self._search(store_id, "주차")
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.json()["error"]["code"], "not_ready")

    def test_module_failed(self) -> None:
        store_id = self._create_store()
        res = self._search(store_id, "오류")
        self.assertEqual(res.status_code, 500)
        self.assertEqual(res.json()["error"]["code"], "module_failed")

    def test_auto_uses_mock_without_files(self) -> None:
        app_module.app.state.lawsearch_mode = "auto"
        with unittest.mock.patch.object(app_module, "law_files_ready", return_value=False):
            self.assertIs(app_module.law_module(), lawsearch_mock)
        self.assertIsNotNone(app_module.lawsearch, "law_search 를 불러와야 함 (#65)")
        with unittest.mock.patch.object(app_module, "law_files_ready", return_value=True):
            self.assertIs(app_module.law_module(), app_module.lawsearch)

    def test_real_mode_errors(self) -> None:
        store_id = self._create_store()
        app_module.app.state.lawsearch_mode = "real"
        with unittest.mock.patch.object(app_module, "lawsearch", None):
            res = self._search(store_id, "주차")
            self.assertEqual(res.status_code, 500)
            self.assertEqual(res.json()["error"]["code"], "module_failed")
        with unittest.mock.patch.object(app_module.app.state, "lawsearch_warmup_error", "OSError: 모델 없음"):
            res = self._search(store_id, "주차")
            self.assertEqual(res.json()["error"]["code"], "module_failed")

    def test_warmup_on_server_start(self) -> None:
        lawsearch_mock.reset()
        with TestClient(app_module.app):
            for _ in range(100):
                if lawsearch_mock.ready():
                    break
                time.sleep(0.01)
        self.assertTrue(lawsearch_mock.ready())

class NoDataTest(AppTestBase):
    def test_precomputed_hidden_without_data(self) -> None:
        with unittest.mock.patch.dict("os.environ", {"CAFEPRESET_DATA": "", "CAFEPRESET_KEYFRAMES": "", "CAFEPRESET_VL_ANSWERS": ""}):
            self.assertEqual(self.client.get("/precomputed").json(), {"stores": []})
            res = self.client.post(f"/stores/{self._create_store()}/precomputed", json={"id": "S03"})
            self.assertEqual(res.status_code, 404)


def _load_test_space() -> dict:
    """S03 예시 공간의 고정 카운터·쇼케이스를 직원 출입 통로(0.9 m) 확보 위치로 보정."""
    space = json.loads(app_module.EXAMPLE_SPACE_PATH.read_text(encoding="utf-8"))
    for obj in space.get("objects", []):
        if obj.get("type") in ("counter", "showcase"):
            obj["center"][1] = 9.8
    return space


@unittest.skipUnless(all(find_spec(m) for m in ("numpy", "shapely", "scipy", "PIL")), "C1·음향 패키지가 없음")
class PrecomputedData(AppTestBase):
    """미리 복원해 둔 매장 시험 데이터: 예시 공간 + 빈 점 지도."""

    def setUp(self) -> None:
        super().setUp()
        import numpy as np

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name) / "S03"
        folder.mkdir()
        space = _load_test_space()
        (folder / "S03_space.json").write_text(json.dumps(space, ensure_ascii=False), encoding="utf-8")
        np.save(folder / "S03_0000.npy", np.full((4, 4, 3), np.nan, dtype=np.float16))
        (folder / "transforms.json").write_text(json.dumps(
            {"store_id": space["meta"]["store_id"], "keyframes": [{"image": "S03_0000.jpg", "walls": []}]}), encoding="utf-8")
        answers = Path(tmp.name) / "answers.jsonl"
        output = json.dumps({"floor": "floor_wood", "wall": "wall_paint", "ceiling": "ceiling_gypsum"})
        answers.write_text(json.dumps({"id": "S03_0000_m", "output": output}) + "\n", encoding="utf-8")
        env = unittest.mock.patch.dict("os.environ", {"CAFEPRESET_KEYFRAMES": tmp.name, "CAFEPRESET_VL_ANSWERS": str(answers)})
        env.start()
        self.addCleanup(env.stop)

    def _wait_long(self, job_id: str) -> dict:
        for _ in range(1200):
            body = self.client.get(f"/jobs/{job_id}").json()
            if body["status"] in ("done", "failed"):
                return body
            time.sleep(0.1)
        self.fail("작업이 시간 안에 끝나지 않았습니다")


@unittest.skipUnless(all(find_spec(m) for m in ("numpy", "shapely", "scipy", "PIL")), "C1·음향 패키지가 없음")
class PrecomputedTest(PrecomputedData):
    """VL 합치기 → C1 → 음향 → 점검을 실제 모듈로."""

    def test_flow_uses_real_modules(self) -> None:
        self.assertEqual(self.client.get("/precomputed").json(), {"stores": ["S03"]})
        store_id = self._create_store()
        job = self.client.post(f"/stores/{store_id}/precomputed", json={"id": "S03"}).json()
        done = self._wait_long(job["job_id"])
        self.assertEqual(done["status"], "done", done["error"])
        self.assertEqual(self.client.get(f"/stores/{store_id}").json()["precomputed"], "S03")
        self.assertEqual(self.client.get(f"/stores/{store_id}/space").json()["surfaces"]["floor"], "floor_wood")

        done = self._wait_long(self.client.post(f"/stores/{store_id}/chat", json={"message": "20석"}).json()["job_id"])
        self.assertEqual(done["status"], "done", done["error"])
        listed = self.client.get(f"/stores/{store_id}/candidates").json()
        self.assertEqual(listed["source"], "real")
        self.assertEqual([c["candidate_id"] for c in listed["candidates"]], ["a", "b", "c"])
        cand = listed["candidates"][0]
        self.assertGreater(cand["seats"], 0)

        sound = self.client.get(f"/stores/{store_id}/candidates/a/acoustic?occupancy=occ_peak").json()
        self.assertEqual(sound["heatmap"]["occupancy"], "occ_peak")
        options = sound["speaker_options"]
        self.assertEqual([(o["count"], len(o["speakers"])) for o in options], [(1, 1), (2, 2), (3, 3)])
        self.assertTrue(all(len(s["pos"]) == 3 for o in options for s in o["speakers"]))
        self.assertTrue(all(o["heatmap"]["values"] and o["seats"] for o in options))
        peak = sound["summary"]["rt60"]["occ_peak"]["mid"]
        if peak > sound["summary"]["rt60_limit"]:  # 흡음 안내의 "지금" 값은 화면의 울림 시간과 같아야 함
            self.assertEqual(sound["absorb_plan"]["rt60_before"], peak)
            self.assertLess(sound["absorb_plan"]["rt60_after"], peak)
        else:
            self.assertIsNone(sound["absorb_plan"])
        png = self.client.get(f"/stores/{store_id}/candidates/a/plan.png")
        self.assertEqual(png.content[:4], b"\x89PNG")
        empty = self.client.get(f"/stores/{store_id}/empty/acoustic").json()
        self.assertEqual((empty["heatmap"]["occupancy"], empty["summary"]["seat_count"]), ("occ_empty", 0))
        items = self.client.get(f"/stores/{store_id}/checkup?candidate_id=a").json()["items"]
        self.assertTrue(any(i["id"] == "egress_route" for i in items))

        # 3D 장면: viewer 가 읽는 형식. 빈 공실에는 가구가 없음
        empty_scene = self.client.get(f"/assets/c1view/app_{store_id}_empty_0.json").json()
        self.assertTrue(all(o["type"] in ("counter", "showcase") for o in empty_scene["objects"]))
        scene = self.client.get(f"/assets/c1view/app_{store_id}_a_1_1.json").json()
        styled = self.client.get("/api/c1/view", params={"scene": f"app_{store_id}_a_1_1_", "style": "white_minimal"})
        self.assertEqual(styled.status_code, 200)  # 새 viewer 가 부르는 주소 (이름 끝에 _ 가 붙기도 함)
        self.assertEqual(styled.json()["objects"], scene["objects"])
        self.assertEqual((scene["store_id"], scene["c1"]["style"]), (f"app_{store_id}_a_1_1", "white_minimal"))
        self.assertGreater(len(scene["objects"]), len(empty_scene["objects"]))
        self.assertEqual({w["id"] for w in scene["walls"]}, {w["id"] for w in self.client.get(f"/stores/{store_id}/space").json()["walls"]})

        # A.X 서버가 없으면(가짜) 배치를 바꾸지 않음
        body = {"message": "좌석 늘려 줘", "candidate_id": "a", "revision": cand["revision"], "base_version": cand["base_version"]}
        done = self._wait_long(self.client.post(f"/stores/{store_id}/chat", json=body).json()["job_id"])
        self.assertEqual(done["result"]["exec_result"]["applied"], [])
        self.assertEqual(self.client.get(f"/stores/{store_id}/candidates").json()["candidates"][0]["seats"], cand["seats"])


class FakeAX:
    """병수 AXClient 자리: 정해 둔 답을 차례로 돌려주고, 받은 입력을 적어 둠."""

    def __init__(self, *answers: dict) -> None:
        self.answers = list(answers)
        self.calls: list[tuple[str, list, str]] = []

    @staticmethod
    def sys_requirements(space_line: str) -> str:
        return f"TASK=requirements\n공간: {space_line}"

    @staticmethod
    def sys_modify(style, seats, objects, selected=None) -> str:
        return f"TASK=modify\n{style} {seats} {selected}\n" + ", ".join(f"{i}({d})" for i, d in objects)

    def ask(self, system: str, history: list, user: str) -> dict:
        self.calls.append((system, list(history), user))
        final = self.answers.pop(0)
        turn = [{"role": "user", "content": user}, {"role": "assistant", "content": json.dumps(final, ensure_ascii=False)}]
        return {"final": final, "history": list(history) + turn}


class Viewer3dTest(AppTestBase):
    def test_off_without_data(self) -> None:
        self.assertEqual(self.client.get("/view3d/status").json(), {"available": False})
        self.assertEqual(self.client.get("/viewer/index.html").status_code, 404)
        self.assertEqual(self.client.get("/assets/models/x.glb").status_code, 404)

    def test_serves_only_viewer_and_asset_folders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "assets" / "models").mkdir(parents=True)
            (Path(tmp) / "assets" / "models" / "a.glb").write_bytes(b"glb")
            (Path(tmp) / "assets" / "captures").mkdir()
            (Path(tmp) / "assets" / "captures" / "p.jpg").write_bytes(b"jpg")
            (Path(tmp) / "secret.txt").write_text("x", encoding="utf-8")
            with unittest.mock.patch.dict("os.environ", {"CAFEPRESET_VIEWER_DATA": tmp}):
                self.assertEqual(self.client.get("/view3d/status").json(), {"available": True})
                self.assertEqual(self.client.get("/viewer/main.js").status_code, 200)
                # main.js 가 부르는 모듈이 모두 나가야 3D 가 뜸
                main = (app_module.viewer3d.VIEWER_DIR / "main.js").read_text(encoding="utf-8")
                for name in re.findall(r"from '[.]/([A-Za-z0-9_.-]+)'", main):
                    res = self.client.get(f"/viewer/{name}")
                    self.assertEqual((res.status_code, res.headers.get("content-type", "")[:15]), (200, "text/javascript"), name)
                self.assertEqual(self.client.get("/assets/models/a.glb").content, b"glb")
                self.assertEqual(self.client.get("/assets/style_presets.json").status_code, 200)
                for url in ("/assets/captures/p.jpg", "/assets/models/%2e%2e/%2e%2e/secret.txt",
                            "/viewer/%2e%2e/c1/spec.py", "/viewer/c1_view.py"):
                    self.assertEqual(self.client.get(url).status_code, 404, url)


class GuideTest(unittest.TestCase):
    """범위 밖 말 안내 (혁준 capabilities_1210.json 기준)."""

    SPACE = {"openings": []}
    CANDIDATE = {"furniture": [
        {"id": "seat_single_0", "type": "seat_single", "model": "seat_single_wood_w", "size": [0.45, 0.45, 0.8]},
        {"id": "sofa_0", "type": "sofa", "model": "sofa_linen_w", "size": [1.8, 0.5, 0.8]},
        {"id": "table_2_0", "type": "table_2", "model": "table_2_oak_w", "size": [1.5, 0.7, 0.75]}]}

    def _screen(self, ops: list, space: dict | None = None, exists=lambda _m: True):
        return app_module.guide.screen(ops, space or self.SPACE, self.CANDIDATE, exists)

    def test_screen_keeps_only_what_works(self) -> None:
        bad = [{"op": "set_material", "target": "wall", "value": "wall_glass"},
               {"op": "resize", "target": "seat_single_0", "scale": 1.2},
               {"op": "replace", "target": "sofa_0", "with": "sofa_leather_m"},
               {"op": "replace", "target": "seat_single_0", "with": "table_2_oak_w"},
               {"op": "add", "type": "speaker"}, {"op": "add", "type": "plant", "near": "window"}]
        good = [{"op": "set_color", "target": "wall", "value": "sage_green"},
                {"op": "set_color", "target": "seat_single_0", "value": "terracotta"},
                {"op": "replace", "target": "seat_single_0", "with": "seat_single_leather_m"},
                {"op": "resize", "target": "table_2_0", "scale": 1.2},
                {"op": "add", "type": "rug", "near": "inner"}]
        keep, notes, _topic = self._screen(bad + good)
        self.assertEqual(keep, good)
        self.assertEqual(len(notes), len({*notes}))
        self.assertTrue(any("벽 전체를 유리로" in n for n in notes))
        painted = {"openings": [], "surfaces": {"wall_color": "sage_green", "wall_color_source": "user"}}
        keep, notes, topic = self._screen(good[:1], painted)
        self.assertEqual((keep, topic), ([], "wall"))
        self.assertIn("이미", notes[0])
        self.assertIn("파일", self._screen([good[2]], exists=lambda _m: False)[1][0])

    def test_unclear_answers_become_guides(self) -> None:
        guide = app_module.guide
        vague = {"intent": "clarify", "field": "value", "question": "조금 더 자세히 말씀해 주시겠어요?", "options": []}
        for message in ("벽을 유리로 바꿔 줘", "창문 만들어 줘", "바닥을 대리석으로", "의자를 크게"):
            intent, guided = guide.check_unclear(vague, message, None, None, self.CANDIDATE)
            self.assertTrue(guided, message)
            self.assertTrue("가능:" in intent["question"], message)
            self.assertNotIn("유리", "".join(intent["options"]))
        ask = {"intent": "clarify", "field": "value", "question": "어떤 걸로 바꿀까요?", "options": ["오크"]}
        intent, _guided = guide.check_unclear(ask, "다른 의자로 바꿔 줘", "seat_single_0", None, self.CANDIDATE)
        self.assertIn("가죽 의자로 바꿔 줘", intent["options"])
        self.assertIn("메탈 의자로 바꿔 줘", intent["options"])
        which, _guided = guide.check_unclear({**ask, "options": ["seat_single_0", "seat_single_1"]},
                                             "다른 의자로 바꿔 줘", "seat_single_0", None, self.CANDIDATE)
        self.assertIn("메탈 의자로 바꿔 줘", which["options"])
        self.assertEqual(guide.chair_target("다른 의자로 바꿔 줘", None, self.CANDIDATE), ("seat_single_0", None))
        self.assertEqual(guide.chair_target("다른 의자로 바꿔 줘", None, {"furniture": []}), (None, guide.NO_CHAIR))
        self.assertEqual(guide.chair_target("의자 색을 바꿔 줘", None, {"furniture": []}), (None, None))
        two = {"style": "vintage_industrial", "furniture": [
            {"id": "seat_single_0", "type": "seat_single", "model": "seat_single_bentwood_i"},
            {"id": "seat_single_1", "type": "seat_single", "model": "seat_single_bentwood_i"},
            {"id": "table_2_0", "type": "table_2"}]}
        swap = [{"op": "replace", "target": "seat_single_0", "with": "seat_single_metal_i"}]
        ops = guide.all_chairs(swap, "메탈로 바꿔 줘", two)
        self.assertEqual([op["target"] for op in ops], ["seat_single_0", "seat_single_1"])
        self.assertEqual(guide.all_chairs(swap, "이 의자만 메탈로", two), swap)
        texts, notes = guide.change_texts(ops + [{"op": "set_material", "target": "wall", "value": "wall_brick"}],
                                          {"surfaces": {}, "walls": []}, two)
        self.assertEqual(texts, ["벽을 벽돌로 바꿨어요.", "1인 의자 2개를 메탈 의자로 바꿨어요."])
        self.assertTrue(any("원래 벽돌 벽" in n for n in notes) and any("테이블에 딸린" in n for n in notes), notes)
        picked = guide.chosen_model("가죽으로 바꿔 줘", "seat_single_0", self.CANDIDATE)
        self.assertEqual(picked, {"op": "replace", "target": "seat_single_0", "with": "seat_single_leather_m"})
        self.assertIsNone(guide.chosen_model("바닥을 나무로 바꿔 줘", "seat_single_0", self.CANDIDATE))
        for said in ("가죽 의자로 바꿔 줘", "의자를 가죽으로 해 줘"):
            self.assertEqual(guide.chosen_model(said, "seat_single_0", self.CANDIDATE), picked, said)
        ask = {"intent": "clarify", "field": "value", "question": "어떤 재질로 할까요?", "options": ["벽돌", "유리"]}
        intent, guided = guide.check_unclear(ask, "벽 재질 바꿔 줘", None, None)
        self.assertEqual((guided, intent["options"]), (False, ["벽돌"]))
        self.assertTrue(guide.check_unclear(ask, "음", None, ask["question"])[1])  # 같은 되묻기 반복
        asked = {"intent": "clarify", "field": "target", "question": "어떤 걸 말씀하시는 건가요?", "options": []}
        self.assertEqual(guide.check_unclear(asked, "의자 조금 크게", "seat_single_0", None)[0]["question"], guide.SIZE_GUIDE)
        self.assertIn("러그 하나 안쪽에 놓아 줘", guide.check_unclear(asked, "러그 깔아 줘", None, None)[0]["options"])
        op = {"op": "set_color", "target": "seat_single_fabric_w", "value": "terracotta"}
        self.assertEqual(guide.fix_targets([op], self.CANDIDATE, "seat_single_0")[0]["target"], "seat_single_0")
        where = {"intent": "clarify", "field": "target", "question": "어느 곳에?", "options": ["table_2_0(2인 테이블, 안쪽)"]}
        self.assertEqual(guide.check_unclear(where, "이거 옮겨 줘", None, None)[0]["options"], [])


class AxInputTest(unittest.TestCase):
    def test_space_line(self) -> None:
        space = json.loads(app_module.EXAMPLE_SPACE_PATH.read_text(encoding="utf-8"))
        line = app_module.axlink.space_line(space)
        self.assertTrue(line.startswith("전용 "))
        self.assertIn("㎡(폭 ", line)
    def test_auto_without_server_is_mock(self) -> None:
        with unittest.mock.patch.dict("os.environ", {"CAFEPRESET_AX_URL": "http://127.0.0.1:9"}):
            self.assertIsNone(app_module.axlink.client("auto"))
            with self.assertRaises(RuntimeError):
                app_module.axlink.client("real")


class MoveWordsTest(unittest.TestCase):
    def test_normalize_and_direction(self) -> None:
        m = app_module.moves
        self.assertEqual(m.normalize("북쪽으로 옮겨"), "안쪽으로 옮겨")
        self.assertEqual(m.normalize("아래 벽으로 붙여줘"), "앞 벽으로 붙여줘")
        self.assertEqual(m.normalize("테이블 위치 바꿔"), "테이블 위치 바꿔")
        for text, key in (("북쪽 벽으로 붙여줘", "back"), ("왼쪽 벽으로 붙여줘", "left"),
                          ("아래 벽으로 붙여", "front"), ("벽으로 완전 붙여줘", None)):
            self.assertEqual(m.direction_of(text), key, text)
        self.assertTrue(m.is_wall_snap("벽에 붙이기"))
        self.assertFalse(m.is_wall_snap("벽에 붙은 의자 빼 줘"))
        self.assertFalse(m.is_wall_snap("왼쪽으로 옮겨"))

    def test_said_direction_wins_over_ax(self) -> None:
        m = app_module.moves
        wrong = {"intent": "modify", "ops": [{"op": "move", "target": "t", "dx": 0, "dy": -0.5}]}
        for text, want in (("북쪽으로 옮겨줘", (0, 0.5)), ("입구 쪽으로 옮겨줘", (0, -0.5)), ("왼쪽으로 50cm", (-0.5, 0))):
            op = m.follow_words(text, "t", wrong)["ops"][0]
            self.assertEqual((op["dx"], op["dy"]), want, text)
        for text in ("카운터 앞으로 옮겨", "조금 옮겨", "왼쪽으로 하나 앞으로 하나"):
            self.assertEqual(m.follow_words(text, "t", wrong), wrong, text)
        asked = {"intent": "clarify", "field": "direction", "question": "?"}
        self.assertEqual(m.follow_words("앞으로", "t", asked)["ops"][0]["dy"], -0.3)

    def test_sentences(self) -> None:
        m = app_module.moves
        self.assertEqual(m.moved_text(-0.3, 0), "왼쪽으로 30cm 옮겼어요.")
        self.assertEqual(m.moved_text(0, 1.2), "안쪽으로 1.2m 옮겼어요.")
        snap = {"direction": "left", "distance": 1.2, "stop": "wall", "reason": None}
        self.assertEqual(m.snap_texts(snap), ["왼쪽 벽에 붙였어요 (1.2m)."])
        self.assertEqual(m.snap_texts({**snap, "stop": "already", "distance": 0}), ["이미 왼쪽 벽에 붙어 있어요."])


class MoveTest(PrecomputedData):
    """벽에 붙이기와 화살표 버튼 (예시 S03 데이터, 가짜 A.X)."""

    def _ready(self) -> str:
        store_id = self._create_store()
        job = self.client.post(f"/stores/{store_id}/precomputed", json={"id": "S03"}).json()
        self.assertEqual(self._wait_long(job["job_id"])["status"], "done")
        job = self.client.post(f"/stores/{store_id}/recommend").json()
        self.assertEqual(self._wait_long(job["job_id"])["status"], "done")
        return store_id

    def _first(self, store_id: str) -> tuple[dict, dict]:
        cur = self.client.get(f"/stores/{store_id}/candidates").json()["candidates"][0]
        furniture = self.client.get(f"/stores/{store_id}/candidates/a").json()["furniture"]
        return cur, {f["id"]: f for f in furniture if f["type"] not in ("counter", "showcase", "rug", "pendant_light")}

    def test_arrow_button_moves_without_ax(self) -> None:
        store_id = self._ready()
        cur, items = self._first(store_id)
        done = None
        for target in items:  # 어느 쪽이든 되는 가구 하나
            for dx, dy in ((0.1, 0), (-0.1, 0), (0, 0.1), (0, -0.1)):
                cur, _ = self._first(store_id)
                body = {"target": target, "dx": dx, "dy": dy, "revision": cur["revision"], "base_version": cur["base_version"]}
                res = self.client.post(f"/stores/{store_id}/candidates/a/move", json=body)
                self.assertEqual(res.status_code, 200, res.text)
                done = self._wait_long(res.json()["job_id"])
                self.assertEqual(done["status"], "done", done["error"])
                if done["result"]["exec_result"]["applied"]:
                    break
            if done["result"]["exec_result"]["applied"]:
                break
        self.assertTrue(done["result"]["move_texts"][0].endswith("옮겼어요."), done["result"])
        stale = {**body, "revision": 0}
        self.assertEqual(self.client.post(f"/stores/{store_id}/candidates/a/move", json=stale).json()["error"]["code"], "stale")

    def test_hand_move_is_only_stopped_by_real_overlap(self) -> None:
        store_id = self._ready()
        space = self.client.get(f"/stores/{store_id}/space").json()
        candidate = self.client.get(f"/stores/{store_id}/candidates/a").json()
        _, items = self._first(store_id)
        modify = app_module.pipeline.modify
        moved = 0
        for dx, dy in ((1.0, 0), (0, -1.0), (-20, 0), (0, 20)):
            for target in items:
                _, new, result = modify(space, candidate, [{"op": "move", "target": target, "dx": dx, "dy": dy, "free": True}])
                self.assertEqual(len(new["seats"]), len(candidate["seats"]))
                if result["applied"]:
                    moved += 1
                    self.assertEqual(new["revision"], candidate["revision"] + 1)
                    c1 = app_module.pipeline._module(app_module.paths.LAYOUT, "modify")
                    boxes = {f["id"]: c1._box(f).buffer(-0.04) for f in new["furniture"] if f["type"] not in c1.LAYER}
                    before = {f["id"]: c1._box(f).buffer(-0.04) for f in candidate["furniture"] if f["type"] not in c1.LAYER}
                    hits = [o for o in boxes if o != target and boxes[target].intersects(boxes[o]) and not before[target].intersects(before[o])]
                    self.assertEqual(hits, [], (target, dx, dy))
                else:
                    self.assertEqual(new, candidate)
        self.assertGreater(moved, len(items))
        fixed = modify(space, candidate, [{"op": "move", "target": "counter_0", "dx": 1, "dy": 0, "free": True}])[2]
        self.assertEqual(fixed["applied"], [])

    def test_undo_and_redo(self) -> None:
        store_id = self._ready()
        url = f"/stores/{store_id}"
        self.assertEqual(self.client.post(f"{url}/undo").json()["error"]["code"], "not_ready")
        layout = lambda: self.client.get(f"{url}/candidates/a").json()["furniture"]  # noqa: E731
        first = layout()
        cur, _ = self._first(store_id)
        body = {"op": "set_seats", "delta": -2, "revision": cur["revision"], "base_version": cur["base_version"]}
        self._wait_long(self.client.post(f"{url}/candidates/a/edit", json=body).json()["job_id"])
        second = layout()
        self.assertNotEqual(first, second)
        revisions = [self._first(store_id)[0]["revision"]]
        for step, want, left in (("undo", first, (0, 1)), ("redo", second, (1, 0)), ("undo", first, (0, 1))):
            done = self.client.post(f"{url}/{step}").json()
            self.assertEqual((done["candidate_id"], done["undo"], done["redo"]), ("a", *left))
            self.assertEqual(layout(), want)
            cur = self._first(store_id)[0]
            self.assertFalse(cur["acoustic_stale"])
            revisions.append(cur["revision"])
        self.assertEqual(len(set(revisions)), 4)  # 번호는 다시 쓰지 않음

    def test_furniture_buttons_and_words_without_ax(self) -> None:
        """돌리기·하나 더·없애기·전체 배치·취소: 단추와 말 모두 A.X 없이 (가짜 A.X 로 확인)."""
        store_id = self._ready()
        _, items = self._first(store_id)
        table = next(i for i, f in items.items() if f["type"] in ("table_2", "table_4"))
        kind = items[table]["type"]

        def post(path: str, body: dict) -> dict:
            cur = self._first(store_id)[0]
            res = self.client.post(f"/stores/{store_id}/{path}", json={**body, "revision": cur["revision"], "base_version": cur["base_version"]})
            self.assertEqual(res.status_code, 200, res.text)
            done = self._wait_long(res.json()["job_id"])
            self.assertEqual(done["status"], "done", done["error"])
            return done["result"]

        def say(message: str, selected: str | None = None) -> dict:
            return post("chat", {"message": message, "selected_object": selected, "candidate_id": "a"})

        result = post("candidates/a/rotate", {"target": table, "angle": -90})
        if result["exec_result"]["applied"]:
            self.assertEqual(result["move_texts"], ["90° 돌렸어요."])
            before, after = items[table], self._first(store_id)[1][table]
            self.assertEqual((before.get("rot_z", 0) - after["rot_z"]) % 360, 90)
        else:
            self.assertTrue(result["exec_result"]["failed"][0]["message"])
        count = len(self._first(store_id)[1])
        result = post("candidates/a/edit", {"op": "add", "type": kind, "near": table})
        new = result["exec_result"]["applied"][0]["new_ids"]
        self.assertEqual(len(self._first(store_id)[1]), count + len(new))

        result = say("이거 없애 줘", new[0])
        self.assertEqual((result["ax"], result["exec_result"]["applied"][0]["target"]), ("direct", new[0]))
        self.assertNotIn(new[0], self._first(store_id)[1])
        self.assertTrue(say("되돌려 줘")["undone"])
        self.assertIn(new[0], self._first(store_id)[1])
        count = len(self._first(store_id)[1])
        for words in ("이거 없애지 마", "화분 추가하지 말아 줘", "돌리지 마세요", "전체 배치 바꾸지 마"):
            self.assertIn("그대로 뒀어요", say(words, new[0])["question"], words)
        self.assertEqual(len(self._first(store_id)[1]), count)
        self.assertTrue(say("가구 추가해 줘")["options"])
        self.assertIn("어느 쪽", say("이거 옮겨 줘", new[0])["question"])
        self.assertEqual(say("왼쪽", new[0])["intent"], "modify")

        result = post("candidates/a/edit", {"op": "relayout"})
        self.assertTrue(result["exec_result"]["applied"] or result["exec_result"]["failed"][0]["message"])

    def test_drawings_zip(self) -> None:
        import io
        import zipfile
        store_id = self._ready()
        res = self.client.get(f"/stores/{store_id}/candidates/a/drawings")
        self.assertEqual((res.status_code, res.headers["content-type"]), (200, "application/zip"))
        kinds = {n.rsplit(".", 1)[-1] for n in zipfile.ZipFile(io.BytesIO(res.content)).namelist()}
        self.assertLessEqual({"pdf", "png", "svg", "dxf"}, kinds)

    def test_wall_snap_goes_to_the_wall(self) -> None:
        store_id = self._ready()
        cur, items = self._first(store_id)
        space = self.client.get(f"/stores/{store_id}/space").json()
        candidate = self.client.get(f"/stores/{store_id}/candidates/a").json()
        snap_to_wall, units = app_module.pipeline.snap_to_wall, app_module.moves.UNIT
        target, key, want = next(
            (t, k, r) for t in items for k in units
            for r in [snap_to_wall(space, candidate, t, k, units)] if r["distance"] > 0.4)
        nearest = snap_to_wall(space, candidate, target, None, units)
        self.assertIn(nearest["direction"], units)
        self.assertIsNone(snap_to_wall(space, candidate, "counter_0", key, units))

        # A.X 는 기본 30cm 만 내거나 되묻는데, 앱이 벽까지 거리로 바꿈
        fake = FakeAX({"intent": "modify", "ops": [{"op": "move", "target": target, "dx": units[key][0] * 0.3, "dy": units[key][1] * 0.3}]})
        patch = unittest.mock.patch.object(app_module.axlink, "client", return_value=fake)
        patch.start()
        self.addCleanup(patch.stop)
        word = {"left": "왼쪽", "right": "오른쪽", "back": "위", "front": "아래"}[key]
        body = {"message": f"{word} 벽에 붙여줘", "selected_object": target, "candidate_id": "a",
                "revision": cur["revision"], "base_version": cur["base_version"]}
        done = self._wait_long(self.client.post(f"/stores/{store_id}/chat", json=body).json()["job_id"])
        self.assertEqual(done["status"], "done", done["error"])
        self.assertEqual(fake.calls, [])  # 고른 가구를 벽에 붙이는 말은 A.X 없이
        applied = done["result"]["exec_result"]["applied"][0]
        self.assertAlmostEqual(abs(applied["dx"]) + abs(applied["dy"]), want["distance"], places=2)
        self.assertIn(app_module.moves.NAME[key], done["result"]["move_texts"][0])


class View3dMoveTest(PrecomputedData):
    """혁준 viewer 가 부르는 /api/c1/move."""

    _ready, _first = MoveTest._ready, MoveTest._first

    def test_viewer_move_route(self) -> None:
        store_id = self._ready()
        _, items = self._first(store_id)
        scene = f"app_{store_id}_a_1_1_"
        res = None
        for target in items:
            for dx, dy in ((0.1, 0), (-0.1, 0), (0, 0.1), (0, -0.1)):
                res = self.client.post("/api/c1/move", json={"scene": scene, "target": target, "dx": dx, "dy": dy}).json()
                self.assertIn("applied", res, res)
                if res["applied"]:
                    break
            if res["applied"]:
                break
        self.assertTrue(res["applied"] and res["seats"] >= 0)
        for bad in ({"scene": f"app_{store_id}_empty_0", "target": "x"}, {"scene": "T1_a", "target": "x"}, {"scene": scene}):
            self.assertIsInstance(self.client.post("/api/c1/move", json=bad).json()["error"], str)


@unittest.skipUnless(all(find_spec(m) for m in ("numpy", "shapely", "scipy", "PIL")), "C1·음향 패키지가 없음")
class AxFlowTest(PrecomputedData):
    """A.X 답(가짜 연결 모듈) → C1 배치·수정 → 음향."""

    def test_ax_flow(self) -> None:
        fake = FakeAX(
            {"intent": "clarify", "target": None, "field": "seats", "question": "좌석은 몇 석 정도 생각하세요?", "options": ["20석"]},
            {"intent": "requirements", "purpose": {"stay": "long_work"}, "style": "recommend", "seats": 20},
            {"intent": "modify", "ops": [{"op": "set_seats", "delta": -2}]},
            {"intent": "modify", "ops": [{"op": "set_material", "target": "floor", "value": "floor_tile"}]},
            {"intent": "reject", "reason": "거절 문장"},
            {"intent": "modify", "ops": [{"op": "set_style", "mods": ["cozier"]}]},
            {"intent": "clarify", "target": None, "field": "direction", "question": "어느 쪽으로 옮길까요?", "options": []},
            {"intent": "reject", "reason": "거절 문장"},
            {"intent": "reject", "reason": "거절 문장"},
        )
        patch = unittest.mock.patch.object(app_module.axlink, "client", return_value=fake)
        patch.start()
        self.addCleanup(patch.stop)
        store_id = self._create_store()
        job = self.client.post(f"/stores/{store_id}/precomputed", json={"id": "S03"}).json()
        self.assertEqual(self._wait_long(job["job_id"])["status"], "done")
        self.assertEqual(self.client.get("/ax").json(), {"source": "real"})

        def say(message: str, selected: str | None = None) -> dict:
            body: dict = {"message": message, "selected_object": selected}
            listed = self.client.get(f"/stores/{store_id}/candidates").json()["candidates"]
            if listed:
                body.update({k: listed[0][k] for k in ("candidate_id", "revision", "base_version")})
            done = self._wait_long(self.client.post(f"/stores/{store_id}/chat", json=body).json()["job_id"])
            self.assertEqual(done["status"], "done", done["error"])
            return done["result"]

        self.assertEqual(say("카페 해 줘")["field"], "seats")
        self.assertEqual(say("20석")["intent"], "requirements")
        self.assertEqual(len(fake.calls[1][1]), 2)  # 앞 턴(사장님 말, 되묻기)을 같이 넘김
        before = self.client.get(f"/stores/{store_id}/candidates").json()["candidates"][0]

        result = say("두 자리 줄여 줘")
        self.assertEqual(fake.calls[2][1], [])  # 수정은 새 대화
        self.assertEqual(result["applied_names"], ["좌석 수 변경"])
        self.assertEqual(result["candidate"]["seats"], before["seats"] - 2)
        self.assertEqual(result["candidate"]["revision"], before["revision"] + 1)
        self.assertFalse(result["candidate"]["acoustic_stale"])

        result = say("바닥 타일로")
        self.assertEqual(result["changed_candidates"], ["a", "b", "c"])
        self.assertEqual(self.client.get(f"/stores/{store_id}/space").json()["surfaces"]["floor"], "floor_tile")
        listed = self.client.get(f"/stores/{store_id}/candidates").json()
        self.assertEqual({c["base_version"] for c in listed["candidates"]}, {listed["base_version"]})
        self.assertFalse(any(c["acoustic_stale"] for c in listed["candidates"]))

        self.assertEqual(say("카운터 없애 줘")["reason"], "거절 문장")
        self.assertEqual(len(fake.calls[4][1]), 4)  # 같은 후보의 앞 두 턴을 이어서 넘김
        result = say("아늑하게")
        self.assertTrue(any("분위기" in n for n in result["exec_result"]["notices"]))
        self.assertEqual(result["candidate"]["mods"], ["cozier"])

        say("더 좋은 걸로 바꿔 줘", "table_2_0")  # 새로 고름 → 앞 이야기를 지움
        self.assertEqual(fake.calls[6][1], [])
        say("원목", "table_2_1")  # 되묻는 중의 답은 이어 감
        self.assertEqual(len(fake.calls[7][1]), 2)
        say("더", "table_2_0")  # 되묻기가 아닌 뒤에 다른 가구 → 다시 새로
        self.assertEqual(fake.calls[8][1], [])


@unittest.skipUnless(all(find_spec(m) for m in ("numpy", "shapely", "scipy", "PIL")), "C1·음향 패키지가 없음")
class DemoSpaceTest(AppTestBase):
    """혁준 시험 공간 묶음(T2) 모양: 예시 공간 + C1 3안."""

    def setUp(self) -> None:
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        space = _load_test_space()
        zoned, cands, _notes = app_module.pipeline.make_candidates(space, None)
        folder = Path(self.tmp.name) / "T2"
        folder.mkdir()
        (folder / "space.json").write_text(json.dumps(app_module.pipeline._plain(zoned)), encoding="utf-8")
        for cid, cand in cands.items():
            (folder / f"candidate_{cid}.json").write_text(json.dumps(cand), encoding="utf-8")
        self.cands = cands
        env = unittest.mock.patch.dict("os.environ", {"CAFEPRESET_DEMO": self.tmp.name, "CAFEPRESET_DATA": ""})
        env.start()
        self.addCleanup(env.stop)

    def _job(self, response) -> None:
        job_id = response.json()["job_id"]
        for _ in range(600):
            job = self.client.get(f"/jobs/{job_id}").json()
            if job["status"] in ("done", "failed"):
                self.assertEqual(job["status"], "done", job)
                return
            time.sleep(0.1)
        self.fail("job timeout")

    def test_demo_space_keeps_user_finish(self) -> None:
        self.assertEqual(self.client.get("/precomputed").json(), {"stores": ["T2"]})
        store_id = self.client.post("/stores", json={"name": "t"}).json()["store_id"]
        self._job(self.client.post(f"/stores/{store_id}/precomputed", json={"id": "T2"}))
        self._job(self.client.post(f"/stores/{store_id}/recommend"))
        got = self.client.get(f"/stores/{store_id}/candidates/a").json()
        self.assertEqual([f["id"] for f in got["furniture"]], [f["id"] for f in self.cands["a"]["furniture"]])
        app_module._modify_real(store_id, "a", [{"op": "set_material", "target": "floor", "value": "floor_wood"},
                                                {"op": "set_material", "target": "wall", "value": "wall_brick"},
                                                {"op": "set_color", "target": "wall", "value": "sage_green"}], lambda _n: None)
        app_module._modify_real(store_id, "a", [{"op": "set_style", "value": "modern"}], lambda _n: None)
        store = app_module._stores[store_id]
        for which in ("a", "b", "empty"):  # 스타일을 바꾼 뒤에도, 다른 안에도 직접 바꾼 마감 유지
            candidate = None if which == "empty" else store["candidates"][which]
            over = app_module.viewer3d.scene(app_module._plan_space(store), candidate, "x")["finish_overrides"]
            self.assertEqual((over["floor"]["material"], over["wall"]["material"], over["wall"]["color"]),
                             ("floor_wood", "wall_brick", "sage_green"), which)


if __name__ == "__main__":
    unittest.main()
