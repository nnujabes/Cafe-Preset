"""주소 입력·재질 선택·영상 업로드 화면용 FastAPI 앱."""

from pathlib import Path
import threading
import time
from typing import Any

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

import lookup_mock

BASE_DIR = Path(__file__).resolve().parent
INPUT_HTML_PATH = BASE_DIR / "static" / "input.html"
MATERIAL_HTML_PATH = BASE_DIR / "static" / "material.html"
UPLOAD_HTML_PATH = BASE_DIR / "static" / "upload.html"

# 영상 올린 뒤 서버 단계 (가짜). 화면의 "업로드" 단계는 브라우저가 따로 보여 줌
PIPELINE_STEPS = ("vision", "reconstruct", "acoustic")
VIDEO_SUFFIXES = (".mp4", ".mov", ".m4v", ".webm")
READ_CHUNK = 1024 * 1024

# ID 명세 v1.10 §1.4 마감 재질, §1.9 부착물 (옛 값 floor_epoxy 는 floor_concrete 로 읽음)
SURFACE_MATERIALS: dict[str, tuple[str, ...]] = {
    "floor": ("floor_tile", "floor_decotile", "floor_wood", "floor_concrete"),
    "wall": ("wall_paint", "wall_gypsum", "wall_brick", "wall_tile", "wall_glass", "wall_wood"),
    "ceiling": ("ceiling_exposed", "ceiling_tex", "ceiling_gypsum", "ceiling_wood"),
}
LEGACY_MATERIALS = {"floor_epoxy": "floor_concrete"}
FIXTURES = ("sprinkler", "detector", "extinguisher", "exit_sign", "aircon", "vent")

app = FastAPI(title="Cafe-Preset Address Input")
app.state.lookup_delay = 1.5
app.state.pipeline_delay = 2.0

_lock = threading.Lock()
_stores: dict[str, dict[str, Any]] = {}
_jobs: dict[str, dict[str, Any]] = {}
_store_seq = 0
_job_seq = 0


class ApiError(Exception):
    """표준 오류 응답을 위한 예외."""

    def __init__(self, status_code: int, code: str, detail: str) -> None:
        self.status_code = status_code
        self.code = code
        self.detail = detail


class StoreCreateRequest(BaseModel):
    name: str


class StoreInputRequest(BaseModel):
    address: str
    user_input: dict[str, Any] | None = None


class StoreMaterialsRequest(BaseModel):
    surfaces: dict[str, str | None]
    fixtures: list[str] = []


@app.exception_handler(ApiError)
async def handle_api_error(_request: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "detail": exc.detail}},
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    detail = "요청 값이 올바르지 않아요"
    errors = exc.errors()
    if errors:
        detail = errors[0].get("msg", detail)
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "bad_input", "detail": detail}},
    )


def _run_lookup_job(job_id: str, address: str, delay: float) -> None:
    with _lock:
        _jobs[job_id]["status"] = "running"

    try:
        result = lookup_mock.lookup(address, delay=delay)
    except Exception as exc:  # noqa: BLE001
        with _lock:
            _jobs[job_id]["status"] = "failed"
            _jobs[job_id]["error"] = str(exc) or "조회 오류"
        return

    with _lock:
        _jobs[job_id]["status"] = "done"
        _jobs[job_id]["result"] = result


def _run_pipeline_job(job_id: str, filename: str, delay: float) -> None:
    for step in PIPELINE_STEPS:
        with _lock:
            _jobs[job_id]["status"] = "running"
            _jobs[job_id]["step"] = step
        time.sleep(delay)
        # 시험용: 파일 이름에 "오류"가 있으면 3D 복원에서 멈춤
        if step == "reconstruct" and "오류" in filename:
            with _lock:
                _jobs[job_id]["status"] = "failed"
                _jobs[job_id]["error"] = "3D 복원 오류"
            return

    with _lock:
        _jobs[job_id]["status"] = "done"
        _jobs[job_id]["result"] = {"warnings": []}


@app.get("/")
def read_index() -> FileResponse:
    return FileResponse(INPUT_HTML_PATH)


@app.get("/material")
def read_material() -> FileResponse:
    return FileResponse(MATERIAL_HTML_PATH)


@app.get("/upload")
def read_upload() -> FileResponse:
    return FileResponse(UPLOAD_HTML_PATH)


@app.post("/stores")
def create_store(payload: StoreCreateRequest) -> dict[str, str]:
    global _store_seq
    name = payload.name.strip()
    if not name:
        raise ApiError(422, "bad_input", "매장 이름을 입력해 주세요")

    with _lock:
        _store_seq += 1
        store_id = f"s{_store_seq}"
        _stores[store_id] = {
            "store_id": store_id,
            "name": name,
            "address": None,
            "user_input": None,
            "materials": None,
            "video": None,
        }
    return {"store_id": store_id}


@app.put("/stores/{store_id}/input")
def put_store_input(store_id: str, payload: StoreInputRequest) -> dict[str, str]:
    global _job_seq
    address = payload.address.strip()
    if not address:
        raise ApiError(422, "bad_input", "주소를 입력해 주세요")

    with _lock:
        store = _stores.get(store_id)
        if store is None:
            raise ApiError(404, "not_found", "매장을 찾을 수 없어요")

        store["address"] = address
        store["user_input"] = payload.user_input

        _job_seq += 1
        job_id = f"j{_job_seq}"
        _jobs[job_id] = {
            "status": "queued",
            "step": "building",
            "result": None,
            "error": None,
        }

    delay = float(getattr(app.state, "lookup_delay", 1.5))
    worker = threading.Thread(
        target=_run_lookup_job,
        args=(job_id, address, delay),
        daemon=True,
    )
    worker.start()

    return {"address": address, "job_id": job_id}


@app.put("/stores/{store_id}/materials")
def put_store_materials(store_id: str, payload: StoreMaterialsRequest) -> dict[str, Any]:
    if set(payload.surfaces) != set(SURFACE_MATERIALS):
        raise ApiError(422, "bad_input", "바닥, 벽, 천장을 모두 보내 주세요")

    surfaces: dict[str, str | None] = {}
    for surface, value in payload.surfaces.items():
        value = LEGACY_MATERIALS.get(value, value) if value else None
        if value is not None and value not in SURFACE_MATERIALS[surface]:
            raise ApiError(422, "bad_input", f"{surface} 재질 값이 목록에 없어요: {value}")
        surfaces[surface] = value

    fixtures: list[str] = []
    for fixture in payload.fixtures:
        if fixture not in FIXTURES:
            raise ApiError(422, "bad_input", f"부착물 값이 목록에 없어요: {fixture}")
        if fixture not in fixtures:
            fixtures.append(fixture)

    materials = {"surfaces": surfaces, "fixtures": fixtures}
    with _lock:
        store = _stores.get(store_id)
        if store is None:
            raise ApiError(404, "not_found", "매장을 찾을 수 없어요")
        store["materials"] = materials
    return materials


@app.post("/stores/{store_id}/video")
async def post_store_video(store_id: str, file: UploadFile = File(...)) -> dict[str, Any]:
    global _job_seq
    with _lock:
        if store_id not in _stores:
            raise ApiError(404, "not_found", "매장을 찾을 수 없어요")

    filename = file.filename or ""
    is_video = (file.content_type or "").startswith("video/") or filename.lower().endswith(VIDEO_SUFFIXES)
    if not is_video:
        raise ApiError(422, "bad_input", "영상 파일만 올릴 수 있어요")

    # 가짜 단계: 내용은 저장하지 않고 크기만 셈
    size = 0
    while chunk := await file.read(READ_CHUNK):
        size += len(chunk)
    if size == 0:
        raise ApiError(422, "bad_input", "빈 파일이에요")

    with _lock:
        _stores[store_id]["video"] = {"filename": filename, "size": size}
        _job_seq += 1
        job_id = f"j{_job_seq}"
        _jobs[job_id] = {
            "status": "queued",
            "step": PIPELINE_STEPS[0],
            "result": None,
            "error": None,
        }

    delay = float(getattr(app.state, "pipeline_delay", 2.0))
    threading.Thread(
        target=_run_pipeline_job, args=(job_id, filename, delay), daemon=True
    ).start()
    return {"job_id": job_id, "size": size}


@app.get("/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    with _lock:
        job = _jobs.get(job_id)
        if job is None:
            raise ApiError(404, "not_found", "작업을 찾을 수 없어요")
        return {
            "status": job["status"],
            "step": job["step"],
            "result": job["result"],
            "error": job["error"],
        }
