"""카페프리셋 앱 (시험): 주소 → 영상 → 분석 진행 → 사장님 입력 → 점검 목록.

기준: docs/api.md v0.1. 영상 분석은 아직 가짜 작업이고 결과는 예시 공간 JSON 복사본.
건축물대장은 키(환경변수)가 있으면 실제 조회, 없으면 가짜 조회.
"""

import copy
import json
import os
from pathlib import Path
import sys
import threading
import time
from typing import Any, Callable

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

import lookup_mock

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parents[2]
STATIC_DIR = BASE_DIR / "static"
EXAMPLE_SPACE_PATH = REPO_ROOT / "docs" / "schemas" / "space" / "examples" / "space_S03.json"

# 남의 모듈은 import 만 (고치지 않음)
for _sub in ("members/yappang/bld", "members/yappang/checkup"):
    _p = str(REPO_ROOT / _sub)
    if _p not in sys.path:
        sys.path.append(_p)
import building  # noqa: E402  병수 건축물대장 조회
import checkup  # noqa: E402  병수 점검 로직 v1

PAGES = {
    "/": "input.html",
    "/upload": "upload.html",
    "/details": "details.html",
    "/checkup": "checkup.html",
    "/material": "material.html",  # 혁준 답 기다림 (API 8장 10번), 흐름에서는 뺌
}

# API 5.2 영상 분석 단계
ANALYZE_STEPS = ("quality", "recon", "detect", "vl", "merge")
VIDEO_SUFFIXES = (".mp4", ".mov", ".m4v", ".webm")
READ_CHUNK = 1024 * 1024
MAX_VIDEO_MB = 500  # 임시 값 (API 8장 3번 "정할 것")

# 점검 결과 형식 v0.4 2.3 사장님 입력 (district 는 문자열)
USER_INPUT_VALUES: dict[str, tuple[str, ...] | None] = {
    "toilet": ("in_unit", "shared", "none", "unknown"),
    "kitchen_partition": ("yes", "no", "planned", "unknown"),
    "water_supply": ("public", "other", "unknown"),
    "entrance_step": ("none", "yes", "unknown"),
    "district": None,
}

# ID 명세 v1.10 §1.4 마감 재질, §1.9 부착물 (옛 값 floor_epoxy 는 floor_concrete 로 읽음)
SURFACE_MATERIALS: dict[str, tuple[str, ...]] = {
    "floor": ("floor_tile", "floor_decotile", "floor_wood", "floor_concrete"),
    "wall": ("wall_paint", "wall_gypsum", "wall_brick", "wall_tile", "wall_glass", "wall_wood"),
    "ceiling": ("ceiling_exposed", "ceiling_tex", "ceiling_gypsum", "ceiling_wood"),
}
LEGACY_MATERIALS = {"floor_epoxy": "floor_concrete"}
FIXTURES = ("sprinkler", "detector", "extinguisher", "exit_sign", "aircon", "vent")

KEY_NAMES = ("JUSO_API_KEY", "BLD_API_KEY")

app = FastAPI(title="Cafe-Preset App")
app.state.lookup_delay = 1.5  # 가짜 조회 대기
app.state.analyze_delay = 2.0  # 가짜 분석 단계마다 대기
# auto: 키 환경변수 둘 다 있으면 실제, 아니면 가짜 / real / mock
app.state.lookup_mode = os.environ.get("CAFEPRESET_LOOKUP", "auto")

_lock = threading.Lock()
_stores: dict[str, dict[str, Any]] = {}
_jobs: dict[str, dict[str, Any]] = {}
_seq = {"store": 0, "job": 0}


class ApiError(Exception):
    """표준 오류 응답 {"error": {"code", "detail"}}."""

    def __init__(self, status_code: int, code: str, detail: str) -> None:
        self.status_code = status_code
        self.code = code
        self.detail = detail


class StoreCreateRequest(BaseModel):
    name: str


class LookupOptions(BaseModel):
    dong: str | None = None
    ho: str | None = None
    floor: int | None = None
    pick: int = 0


class StoreInputRequest(BaseModel):
    address: str | None = None
    lookup: LookupOptions | None = None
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
async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = exc.errors()
    detail = errors[0].get("msg", "요청 값이 올바르지 않아요") if errors else "요청 값이 올바르지 않아요"
    return JSONResponse(status_code=422, content={"error": {"code": "bad_input", "detail": detail}})


# ---------- 공통 ----------

def _get_store(store_id: str) -> dict[str, Any]:
    store = _stores.get(store_id)
    if store is None:
        raise ApiError(404, "not_found", "매장을 찾을 수 없어요")
    return store


def _new_job(step: str) -> str:
    _seq["job"] += 1
    job_id = f"j{_seq['job']}"
    _jobs[job_id] = {"status": "queued", "step": step, "result": None, "error": None}
    return job_id


def _start(target: Callable[..., None], *args: Any) -> None:
    threading.Thread(target=target, args=args, daemon=True).start()


def lookup_source() -> str:
    """지금 쓰는 건축물대장 조회: "real" 또는 "mock". 키 값은 읽지 않고 있는지만 봄."""
    mode = getattr(app.state, "lookup_mode", "auto")
    if mode in ("real", "mock"):
        return mode
    return "real" if all(os.environ.get(k) for k in KEY_NAMES) else "mock"


def _call_lookup(address: str, opts: LookupOptions) -> dict[str, Any]:
    kwargs = {"dong": opts.dong, "ho": opts.ho, "floor": opts.floor, "pick": opts.pick}
    if lookup_source() == "real":
        env = {k: os.environ[k] for k in KEY_NAMES if os.environ.get(k)}
        client = building.Client(env=env) if len(env) == len(KEY_NAMES) else None
        return building.lookup(address, client=client, **kwargs)
    return lookup_mock.lookup(address, delay=float(app.state.lookup_delay), **kwargs)


def _run_lookup_job(job_id: str, store_id: str, address: str, opts: LookupOptions) -> None:
    with _lock:
        _jobs[job_id]["status"] = "running"
    try:
        result = _call_lookup(address, opts)
    except Exception as exc:  # noqa: BLE001
        with _lock:
            _jobs[job_id].update(status="failed", error=str(exc) or "조회 오류")
        return
    with _lock:
        _jobs[job_id].update(status="done", result=result)
        _stores[store_id]["building"] = result.get("building")


def _run_analyze_job(job_id: str, store_id: str, filename: str, delay: float) -> None:
    for step in ANALYZE_STEPS:
        with _lock:
            _jobs[job_id].update(status="running", step=step)
        time.sleep(delay)
        # 시험용: 파일 이름에 "오류"가 있으면 3D 복원(recon)에서 멈춤
        if step == "recon" and "오류" in filename:
            with _lock:
                _jobs[job_id].update(status="failed", error="recon: 3D 복원 오류 (가짜)")
                _stores[store_id]["state"] = "failed"
            return

    space = json.loads(EXAMPLE_SPACE_PATH.read_text(encoding="utf-8"))
    with _lock:
        _stores[store_id]["space"] = space
        _stores[store_id]["state"] = "space_ready"
        _jobs[job_id].update(status="done", result={"space": space, "example": EXAMPLE_SPACE_PATH.name})


def _clean_user_input(raw: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, value in raw.items():
        if key not in USER_INPUT_VALUES:
            raise ApiError(422, "bad_input", f"user_input 키가 목록에 없어요: {key}")
        allowed = USER_INPUT_VALUES[key]
        if value is None:
            clean[key] = None
        elif allowed is None:
            if not isinstance(value, str):
                raise ApiError(422, "bad_input", f"{key} 는 문자열이어야 해요")
            clean[key] = value.strip() or None
        elif value not in allowed:
            raise ApiError(422, "bad_input", f"{key} 값이 목록에 없어요: {value}")
        else:
            clean[key] = value
    return clean


def _store_view(store: dict[str, Any]) -> dict[str, Any]:
    return {
        "store_id": store["store_id"],
        "name": store["name"],
        "state": store["state"],
        "address": store["address"],
        "building": store["building"],
        "user_input": store["user_input"],
        "video": store["video"],
        "analyze_job_id": store["analyze_job_id"],
        "lookup_source": lookup_source(),
    }


# ---------- 화면 ----------

def _page(name: str) -> Callable[[], FileResponse]:
    def handler() -> FileResponse:
        return FileResponse(STATIC_DIR / name)
    return handler


for _route, _file in PAGES.items():
    app.add_api_route(_route, _page(_file), methods=["GET"], include_in_schema=False)


# ---------- 매장·주소·입력 ----------

@app.post("/stores")
def create_store(payload: StoreCreateRequest) -> dict[str, str]:
    name = payload.name.strip()
    if not name:
        raise ApiError(422, "bad_input", "매장 이름을 입력해 주세요")
    with _lock:
        _seq["store"] += 1
        store_id = f"s{_seq['store']}"
        _stores[store_id] = {
            "store_id": store_id,
            "name": name,
            "state": "created",
            "address": None,
            "building": None,
            "user_input": {key: None for key in USER_INPUT_VALUES},
            "materials": None,
            "video": None,
            "analyze_job_id": None,
            "space": None,
        }
    return {"store_id": store_id}


@app.get("/stores/{store_id}")
def get_store(store_id: str) -> dict[str, Any]:
    with _lock:
        return _store_view(_get_store(store_id))


@app.put("/stores/{store_id}/input")
def put_store_input(store_id: str, payload: StoreInputRequest) -> dict[str, Any]:
    """주소를 보내면 건축물대장 조회 작업, user_input 만 보내면 저장만 (분석 중에도 됨)."""
    if payload.address is None and payload.user_input is None:
        raise ApiError(422, "bad_input", "address 나 user_input 을 보내 주세요")
    address = payload.address.strip() if payload.address is not None else None
    if address == "":
        raise ApiError(422, "bad_input", "주소를 입력해 주세요")
    user_input = _clean_user_input(payload.user_input) if payload.user_input is not None else None

    job_id = None
    with _lock:
        store = _get_store(store_id)
        if user_input:
            store["user_input"].update(user_input)
        if address:
            store["address"] = address
            job_id = _new_job("building")
        merged = dict(store["user_input"])
    if job_id:
        _start(_run_lookup_job, job_id, store_id, address, payload.lookup or LookupOptions())
    return {"address": address, "job_id": job_id, "user_input": merged}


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
        _get_store(store_id)["materials"] = materials
    return materials


# ---------- 영상·분석 ----------

@app.post("/stores/{store_id}/video")
async def post_store_video(store_id: str, file: UploadFile = File(...)) -> dict[str, Any]:
    with _lock:
        _get_store(store_id)
    filename = file.filename or ""
    is_video = (file.content_type or "").startswith("video/") or filename.lower().endswith(VIDEO_SUFFIXES)
    if not is_video:
        raise ApiError(422, "bad_input", "영상 파일만 올릴 수 있어요")

    # 지금은 내용을 저장하지 않고 크기만 셈
    limit = MAX_VIDEO_MB * 1024 * 1024
    size = 0
    while chunk := await file.read(READ_CHUNK):
        size += len(chunk)
        if size > limit:
            raise ApiError(422, "bad_input", f"영상이 너무 커요 ({MAX_VIDEO_MB}MB까지)")
    if size == 0:
        raise ApiError(422, "bad_input", "빈 파일이에요")

    with _lock:
        store = _get_store(store_id)
        store["video"] = {"filename": filename, "size": size}
        store["state"] = "uploaded"
        store["space"] = None
    return {"state": "uploaded", "filename": filename, "size": size}


@app.post("/stores/{store_id}/analyze")
def post_store_analyze(store_id: str) -> dict[str, str]:
    with _lock:
        store = _get_store(store_id)
        if store["video"] is None:
            raise ApiError(409, "not_ready", "영상을 먼저 올려 주세요")
        if store["state"] == "analyzing":
            raise ApiError(409, "busy", "이미 분석 중이에요")
        job_id = _new_job(ANALYZE_STEPS[0])
        store["analyze_job_id"] = job_id
        store["state"] = "analyzing"
        filename = store["video"]["filename"]
    _start(_run_analyze_job, job_id, store_id, filename, float(app.state.analyze_delay))
    return {"job_id": job_id}


@app.get("/stores/{store_id}/space")
def get_store_space(store_id: str) -> dict[str, Any]:
    with _lock:
        store = _get_store(store_id)
        if store["space"] is None:
            raise ApiError(409, "not_ready", "분석이 아직 안 끝났어요")
        return store["space"]


# ---------- 점검 ----------

@app.get("/stores/{store_id}/checkup")
def get_store_checkup(store_id: str) -> dict[str, Any]:
    """공간 JSON(지금은 예시) + 사장님 입력 + 건축물대장 값으로 병수 점검 로직을 돌림."""
    with _lock:
        store = _get_store(store_id)
        if store["space"] is None:
            raise ApiError(409, "not_ready", "분석이 아직 안 끝났어요")
        space = copy.deepcopy(store["space"])
        space["user_input"] = dict(store["user_input"])
        if store["building"] is not None:
            space["building"] = dict(store["building"])
    try:
        return checkup.run(space)
    except Exception as exc:  # noqa: BLE001
        raise ApiError(500, "module_failed", f"checkup: {exc}") from exc


# ---------- 작업 ----------

@app.get("/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    with _lock:
        job = _jobs.get(job_id)
        if job is None:
            raise ApiError(404, "not_found", "작업을 찾을 수 없어요")
        return {k: job[k] for k in ("status", "step", "result", "error")}
