"""주소 입력 앱 단위 테스트."""

import time
import unittest

from fastapi.testclient import TestClient

import app as app_module


class AddressInputAppTest(unittest.TestCase):
    def setUp(self) -> None:
        app_module.app.state.lookup_delay = 0.0
        self.client = TestClient(app_module.app)

    def _create_store(self, name: str = "테스트 카페") -> str:
        res = self.client.post("/stores", json={"name": name})
        self.assertEqual(res.status_code, 200)
        return res.json()["store_id"]

    def _wait_for_job(self, job_id: str) -> dict:
        for _ in range(50):
            res = self.client.get(f"/jobs/{job_id}")
            self.assertEqual(res.status_code, 200)
            body = res.json()
            if body["status"] in ("done", "failed"):
                return body
            time.sleep(0.01)
        self.fail(f"작업 {job_id} 이 시간 안에 끝나지 않았습니다")

    def test_index_serves_html(self) -> None:
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("허가 판단이 아닌 사전 점검이에요", res.text)

    def test_default_lookup_returns_building(self) -> None:
        store_id = self._create_store()
        address = "서울 강남구 테헤란로 1 상가동 101호"
        put_res = self.client.put(
            f"/stores/{store_id}/input",
            json={"address": address, "user_input": {"note": "1층"}},
        )
        self.assertEqual(put_res.status_code, 200)
        data = put_res.json()
        self.assertEqual(data["address"], address)
        self.assertTrue(data["job_id"])

        job = self._wait_for_job(data["job_id"])
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["step"], "building")
        self.assertIsNone(job["error"])

        building = job["result"]["building"]
        self.assertEqual(
            building,
            {
                "address": address,
                "use": "제2종근린생활시설",
                "floor": 1,
                "area_registered_m2": 42.5,
                "violation": False,
            },
        )
        self.assertEqual(job["result"]["notes"], [])

    def test_general_building_lookup(self) -> None:
        store_id = self._create_store()
        address = "서울 마포구 일반건축물 12"
        put_res = self.client.put(
            f"/stores/{store_id}/input", json={"address": address}
        )
        job = self._wait_for_job(put_res.json()["job_id"])
        self.assertEqual(job["status"], "done")
        self.assertIsNotNone(job["result"]["building"])
        self.assertEqual(
            job["result"]["notes"],
            ["일반건축물은 호별 대장이 없어 층 전체 면적이 나왔어요"],
        )

    def test_multiple_units_lookup(self) -> None:
        store_id = self._create_store()
        put_res = self.client.put(
            f"/stores/{store_id}/input", json={"address": "서울 종로구 여러호실"}
        )
        job = self._wait_for_job(put_res.json()["job_id"])
        self.assertEqual(job["status"], "done")
        self.assertIsNone(job["result"]["building"])
        self.assertEqual(
            job["result"]["candidates"],
            {"units": ["101호", "102호", "103호"]},
        )
        self.assertEqual(
            job["result"]["notes"],
            ["호실이 여럿이에요. 하나를 골라 주세요"],
        )

    def test_not_found_address_lookup(self) -> None:
        store_id = self._create_store()
        put_res = self.client.put(
            f"/stores/{store_id}/input", json={"address": "서울 못찾음 99"}
        )
        job = self._wait_for_job(put_res.json()["job_id"])
        self.assertEqual(job["status"], "done")
        self.assertIsNone(job["result"]["building"])
        self.assertIsNone(job["result"]["candidates"])
        self.assertEqual(job["result"]["notes"], ["주소를 찾지 못했어요"])

    def test_error_lookup(self) -> None:
        store_id = self._create_store()
        put_res = self.client.put(
            f"/stores/{store_id}/input", json={"address": "서울 오류 테스트"}
        )
        job = self._wait_for_job(put_res.json()["job_id"])
        self.assertEqual(job["status"], "failed")
        self.assertEqual(job["error"], "조회 오류")

    def test_empty_address_returns_422_bad_input(self) -> None:
        store_id = self._create_store()
        res = self.client.put(f"/stores/{store_id}/input", json={"address": "   "})
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["error"]["code"], "bad_input")

    def test_missing_store_or_job_returns_404_not_found(self) -> None:
        store_res = self.client.put(
            "/stores/missing-store/input", json={"address": "서울 강남구 테헤란로 1"}
        )
        self.assertEqual(store_res.status_code, 404)
        self.assertEqual(store_res.json()["error"]["code"], "not_found")

        job_res = self.client.get("/jobs/missing-job")
        self.assertEqual(job_res.status_code, 404)
        self.assertEqual(job_res.json()["error"]["code"], "not_found")

    def test_material_page_serves_html(self) -> None:
        res = self.client.get("/material")
        self.assertEqual(res.status_code, 200)
        self.assertIn("매장 마감 재질 선택", res.text)
        self.assertIn("floor_concrete", res.text)
        self.assertNotIn("floor_epoxy", res.text)

    def test_save_materials(self) -> None:
        store_id = self._create_store()
        res = self.client.put(
            f"/stores/{store_id}/materials",
            json={
                "surfaces": {"floor": "floor_epoxy", "wall": "wall_brick", "ceiling": None},
                "fixtures": ["aircon", "vent", "aircon"],
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(
            res.json(),
            {
                "surfaces": {"floor": "floor_concrete", "wall": "wall_brick", "ceiling": None},
                "fixtures": ["aircon", "vent"],
            },
        )

    def test_save_materials_rejects_bad_values(self) -> None:
        store_id = self._create_store()
        bad_bodies = [
            {"surfaces": {"floor": "wall_paint", "wall": None, "ceiling": None}},
            {"surfaces": {"floor": None, "wall": None}},
            {"surfaces": {"floor": None, "wall": None, "ceiling": None}, "fixtures": ["speaker"]},
        ]
        for body in bad_bodies:
            res = self.client.put(f"/stores/{store_id}/materials", json=body)
            self.assertEqual(res.status_code, 422, body)
            self.assertEqual(res.json()["error"]["code"], "bad_input")

        missing = self.client.put(
            "/stores/missing-store/materials",
            json={"surfaces": {"floor": None, "wall": None, "ceiling": None}},
        )
        self.assertEqual(missing.status_code, 404)

    def test_upload_page_serves_html(self) -> None:
        res = self.client.get("/upload")
        self.assertEqual(res.status_code, 200)
        self.assertIn("매장 영상 올리기", res.text)

    def test_video_upload_runs_pipeline(self) -> None:
        app_module.app.state.pipeline_delay = 0.0
        store_id = self._create_store()
        res = self.client.post(
            f"/stores/{store_id}/video",
            files={"file": ("store.mp4", b"\x00" * 2048, "video/mp4")},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["size"], 2048)
        job = self._wait_for_job(res.json()["job_id"])
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["step"], "acoustic")

    def test_video_upload_failure_and_bad_files(self) -> None:
        app_module.app.state.pipeline_delay = 0.0
        store_id = self._create_store()
        res = self.client.post(
            f"/stores/{store_id}/video",
            files={"file": ("오류.mp4", b"\x00" * 16, "video/mp4")},
        )
        job = self._wait_for_job(res.json()["job_id"])
        self.assertEqual(job["status"], "failed")
        self.assertEqual(job["step"], "reconstruct")

        for name, body, ctype in [("menu.pdf", b"x", "application/pdf"), ("empty.mp4", b"", "video/mp4")]:
            bad = self.client.post(f"/stores/{store_id}/video", files={"file": (name, body, ctype)})
            self.assertEqual(bad.status_code, 422, name)
            self.assertEqual(bad.json()["error"]["code"], "bad_input")

        missing = self.client.post(
            "/stores/missing-store/video",
            files={"file": ("store.mp4", b"\x00", "video/mp4")},
        )
        self.assertEqual(missing.status_code, 404)


if __name__ == "__main__":
    unittest.main()
