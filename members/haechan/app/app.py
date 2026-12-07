"""주소 입력 화면용 FastAPI 앱."""

from pathlib import Path
import threading
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

import lookup_mock

BASE_DIR = Path(__file__).resolve().parent
INPUT_HTML_PATH = BASE_DIR / "static" / "input.html"

app = FastAPI(title="Cafe-Preset Address Input")
app.state.lookup_delay = 1.5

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


@app.get("/")
def read_index() -> FileResponse:
    return FileResponse(INPUT_HTML_PATH)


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
