"""카페프리셋 앱 (시험): 주소 → 영상 → 분석 진행 → 사장님 입력 → 점검 목록.

기준: docs/api.md v0.1. 영상 분석은 아직 가짜 작업이고 결과는 예시 공간 JSON 복사본.
건축물대장은 키(환경변수)가 있으면 실제 조회, 없으면 가짜 조회.
"""

import copy
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import threading
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Callable, Literal

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

import axlink
import guide
import moves
import lawsearch_mock
import lookup_mock
import pipeline
import video_pipeline
import plan_mock
import viewer3d

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parents[2]
STATIC_DIR = BASE_DIR / "static"
EXAMPLE_SPACE_PATH = REPO_ROOT / "docs" / "schemas" / "space" / "examples" / "space_S03.json"
ID_SPEC_PATH = REPO_ROOT / "docs" / "id_spec" / "cafepreset_id_spec.json"

# 남의 모듈은 import 만 (고치지 않음)
for _sub in ("members/yappang/bld", "members/yappang/checkup"):
    _p = str(REPO_ROOT / _sub)
    if _p not in sys.path:
        sys.path.append(_p)
import building  # noqa: E402  병수 건축물대장 조회
import checkup  # noqa: E402  병수 점검 로직 v1

# 병수 법령 검색 (이슈 #64, #65): members/yappang/lawsearch/law_search.py
LAWSEARCH_DIR = REPO_ROOT / "members" / "yappang" / "lawsearch"
LAW_DATA_DIR = REPO_ROOT / "data" / "M5"  # git 제외. 조문 파일과 KURE 모델은 따로 받음
LAW_DATA_FILES = (LAW_DATA_DIR / "chunks.jsonl", LAW_DATA_DIR / "models" / "KURE-v1")
LAW_IMPORT_ERROR: str | None = None
try:
    if str(LAWSEARCH_DIR) not in sys.path:
        sys.path.append(str(LAWSEARCH_DIR))
    import law_search as lawsearch  # noqa: E402
except Exception as _exc:  # noqa: BLE001
    lawsearch = None
    LAW_IMPORT_ERROR = f"{type(_exc).__name__}: {_exc}"
if os.environ.get("CAFEPRESET_LAWSEARCH") == "real" and lawsearch is None:
    raise RuntimeError(f"CAFEPRESET_LAWSEARCH=real 인데 law_search 를 불러오지 못했어요 ({LAW_IMPORT_ERROR})")

PAGES = {
    "/": "home.html",
    "/address": "upload.html",  # 주소 + 영상
    "/upload": "upload.html",  # 영상만 (같은 파일, 주소 칸을 감춤)
    "/plan": "plan.html",  # 스타일 3안, 3D·음향·대화, 법령·점검 박스
}

# API 5.2 영상 분석 단계
ANALYZE_STEPS = ("quality", "recon", "detect", "vl", "merge")
# API 5.2 후보 만들기·수정 단계. 계산 없는 답(clarify·answer·reject)은 llm 만
PLAN_STEPS = ("llm", "layout", "acoustic", "checkup")
CHAT_MESSAGE_MAX = 500  # 임시 값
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

# 재질·부착물 선택지는 ID 명세 json 그대로 (v1.10·v2.0(#61) 같음: 바닥 4종, 에폭시는 legacy_ids 로 콘크리트)
ID_SPEC = json.loads(ID_SPEC_PATH.read_text(encoding="utf-8"))
SURFACE_NAMES: dict[str, dict[str, str]] = ID_SPEC["surface_materials"]
FIXTURE_NAMES: dict[str, str] = ID_SPEC["fixtures"]  # 부착물 6종 + speaker
OTHER_MATERIAL = "other"  # 목록 밖 재질 (공간 스키마 surfaces·walls[].material 에 허용)
SURFACE_MATERIALS: dict[str, tuple[str, ...]] = {k: tuple(v) for k, v in SURFACE_NAMES.items()}
# v2.0 legacy_ids 에는 스타일·가구 모델 옛 ID 도 들어 있음 → 재질로 가는 것만 씀
LEGACY_MATERIALS: dict[str, str] = {
    old: new for old, new in ID_SPEC.get("legacy_ids", {}).items()
    if any(new in ids for ids in SURFACE_MATERIALS.values())
}
FIXTURES = tuple(k for k in FIXTURE_NAMES if k != "speaker")
# VL 이 찾아도 사장님이 꼭 눌러 확인하는 부착물 (해찬 12.08, VL 재학습 계획 5번):
# 천장의 작은 부착물은 놓침·헛잡음이 많아 점수만으로 믿기 어려움
CHECK_FIXTURES = ("detector", "sprinkler")

# 사장님이 고쳤는지 표시 (공간 스키마 v1.9, #70):
# surfaces.floor_source·ceiling_source, walls[].material_source, fixtures[].source, 값 "vl" | "user"
EDIT_SOURCE_KEY = "source"  # 앱 응답(GET/PUT /space/surfaces)에서 쓰는 키
SOURCE_VL = "vl"
SOURCE_USER = "user"
SURFACE_SOURCE_FIELD = "{surface}_source"  # surfaces 안
WALL_SOURCE_FIELD = "material_source"  # walls[] 안
FIXTURE_SOURCE_FIELD = "source"  # fixtures[] 안
# 재질 확인 화면에서 저장(PUT)하면 모든 면에 적음: 고친 것 "user", VL 그대로 "vl"

KEY_NAMES = ("JUSO_API_KEY", "BLD_API_KEY")

@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    _start(_warmup_law)  # 법령 검색 모델은 서버 켤 때 뒤에서 한 번 올림
    yield


app = FastAPI(title="Cafe-Preset App", lifespan=_lifespan)
app.state.lookup_delay = 1.5  # 가짜 조회 대기
app.state.analyze_delay = 2.0  # 가짜 분석 단계마다 대기
app.state.chat_delay = 0.6  # 가짜 대화 단계마다 대기
# auto: 키 환경변수 둘 다 있으면 실제, 아니면 가짜 / real / mock
app.state.lookup_mode = os.environ.get("CAFEPRESET_LOOKUP", "auto")
# 법령 검색 auto: 병수 모듈·조문 파일·모델·sentence-transformers 가 다 있으면 실제, 아니면 가짜 / real / mock
app.state.lawsearch_mode = os.environ.get("CAFEPRESET_LAWSEARCH", "auto")
# 대화(A.X) auto: llama-server 가 켜져 있으면 실제, 아니면 가짜 / real / mock
app.state.ax_mode = os.environ.get("CAFEPRESET_AX", "auto")
app.state.lawsearch_warmup_delay = 1.0  # 가짜 준비 시간
app.state.lawsearch_warmup_error = None  # 실제 모듈 준비 실패 이유 (있으면 검색 때 500)

_lock = threading.Lock()
_stores: dict[str, dict[str, Any]] = {}
_jobs: dict[str, dict[str, Any]] = {}
_seq = {"store": 0, "job": 0}


REASON_ORDER = "order"  # not_ready: 순서가 맞지 않음 (분석 전에 점검 등)
REASON_WARMING = "warming"  # not_ready: 모듈이 켜지는 중 (법령 검색 등)


class ApiError(Exception):
    """표준 오류 응답 {"error": {"code", "reason", "detail"}} (API 문서 v0.3 5.4).

    reason 은 같은 code 에 경우가 둘 이상일 때만: not_ready 의 order(순서)·warming(켜지는 중).
    사장님께 보일 문장은 화면이 code·reason 으로 고름 (static/messages.js, 이슈 #79).
    """

    def __init__(self, status_code: int, code: str, detail: str, reason: str | None = None) -> None:
        self.status_code = status_code
        self.code = code
        self.detail = detail
        self.reason = reason


class ChatRequest(BaseModel):
    message: str
    candidate_id: str | None = None
    revision: int | None = None
    base_version: int | None = None
    selected_object: str | None = None


class PrecomputedRequest(BaseModel):
    id: str  # 미리 복원해 둔 매장 ID (GET /precomputed)


class MoveRequest(BaseModel):
    target: str
    dx: float = Field(0, ge=-50, le=50)
    dy: float = Field(0, ge=-50, le=50)
    revision: int
    base_version: int


class EditRequest(BaseModel):
    """버튼 하나 = 명령 하나. A.X 를 거치지 않음."""
    op: Literal["set_seats", "add", "remove", "replace", "relayout"]
    target: str | None = None  # remove, replace
    type: Literal["table_2", "table_4", "seat_single", "armchair", "sofa", "plant", "shelf"] | None = None  # add
    near: str | None = None  # add: 이 가구 옆에 ("하나 더")
    model: str | None = None  # add, replace: 왼쪽 제품 목록에서 고른 것
    delta: int | None = Field(None, ge=-10, le=10)  # set_seats
    revision: int
    base_version: int


class RotateRequest(BaseModel):
    target: str
    angle: int = Field(90, ge=-270, le=270)
    revision: int
    base_version: int


class LawSearchRequest(BaseModel):
    query: str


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


class FixtureEdits(BaseModel):
    remove: list[str] = []  # 없는데 잘못 찾은 것 (fixtures[].id)
    add: list[str] = []  # 놓친 것 (부착물 종류)
    confirm: list[str] = []  # 사장님이 "있어요"로 확인한 것 (fixtures[].id) → source user


class SurfaceEditRequest(BaseModel):
    floor: str | None = None
    ceiling: str | None = None
    walls: dict[str, str] = {}  # walls[].id → 재질
    fixtures: FixtureEdits = FixtureEdits()


@app.exception_handler(ApiError)
async def handle_api_error(_request: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "reason": exc.reason, "detail": exc.detail}},
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = exc.errors()
    detail = errors[0].get("msg", "요청 값이 올바르지 않아요") if errors else "요청 값이 올바르지 않아요"
    return JSONResponse(status_code=422, content={"error": {"code": "bad_input", "reason": None, "detail": detail}})


# ---------- 공통 ----------

def _get_store(store_id: str) -> dict[str, Any]:
    store = _stores.get(store_id)
    if store is None:
        raise ApiError(404, "not_found", "매장을 찾을 수 없어요")
    return store


def _new_job(step: str) -> str:
    _seq["job"] += 1
    job_id = f"j{_seq['job']}"
    _jobs[job_id] = {"status": "queued", "step": step, "result": None, "error": None, "user_message": None,
                     "step_at": time.monotonic(), "progress": None, "preview": False}
    return job_id


def _set_step(job_id: str, step: str) -> None:
    """작업이 다음 단계로 넘어감. 화면이 단계별 %를 내도록 시작 시각을 적음."""
    with _lock:
        _jobs[job_id].update(status="running", step=step, step_at=time.monotonic(), progress=None)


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
        _set_step(job_id, step)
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


def _run_video_job(job_id: str, store_id: str, video_path: str) -> None:
    """올린 영상을 실제 모델로 처리: 3D 복원 → SpatialLM → VL → 합치기."""
    def on_progress(pct: int) -> None:
        with _lock:
            _jobs[job_id]["progress"] = pct

    def on_space(space: dict[str, Any]) -> None:
        with _lock:
            _stores[store_id]["preview_space"] = space
            _jobs[job_id]["preview"] = True

    try:
        new_id = video_pipeline.new_store_id()
        video_pipeline.run(Path(video_path), new_id, lambda step: _set_step(job_id, step), on_progress, on_space)
        _set_step(job_id, "merge")
        space, info = pipeline.build_space(new_id)
    except BaseException as exc:  # noqa: BLE001  vl_to_space 는 SystemExit 도 냄
        with _lock:
            _jobs[job_id].update(status="failed", error=f"영상 분석: {exc}")
            _stores[store_id]["state"] = "failed"
        return
    with _lock:
        store = _stores[store_id]
        store["space"] = space
        store["precomputed"] = new_id  # 이후 화면은 미리 복원한 매장과 같은 길
        store["state"] = "space_ready"
        _jobs[job_id].update(status="done", result={"space": space, "precomputed": new_id, "info": info})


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
        "precomputed": store["precomputed"],
        "lookup_source": lookup_source(),
    }


# ---------- 화면 ----------

# 12.15: 고친 화면이 바로 보이게 브라우저가 매번 새로 확인하도록
NO_CACHE = {"Cache-Control": "no-cache"}

@app.get("/static/messages.js", include_in_schema=False)
def messages_js() -> FileResponse:
    """화면 공통 사장님용 오류·진행 문장 (이슈 #79, ID 명세 v2.2 예정)."""
    return FileResponse(STATIC_DIR / "messages.js", media_type="text/javascript", headers=NO_CACHE)


@app.get("/static/view3d.js", include_in_schema=False)
def view3d_js() -> FileResponse:
    """혁준 viewer 를 틀 안에 띄우는 공통 코드 (진행 화면·추천 화면)."""
    return FileResponse(STATIC_DIR / "view3d.js", media_type="text/javascript", headers=NO_CACHE)


@app.get("/static/build3d.js", include_in_schema=False)
def build3d_js() -> FileResponse:
    """진행 화면의 매장이 만들어지는 그림."""
    return FileResponse(STATIC_DIR / "build3d.js", media_type="text/javascript", headers=NO_CACHE)


@app.get("/static/theme.css", include_in_schema=False)
def theme_css() -> FileResponse:
    """모든 화면이 함께 쓰는 색·테두리."""
    return FileResponse(STATIC_DIR / "theme.css", media_type="text/css", headers=NO_CACHE)


# 12.15: 앱 아이콘 (G2, 정육면체 위 김 나는 컵). 정해 둔 파일만 내줌
ICON_FILES = {
    "icon.svg": "image/svg+xml",
    "icon-small.svg": "image/svg+xml",
    "favicon.ico": "image/x-icon",
    "icon-180.png": "image/png",
    "icon-192.png": "image/png",
    "icon-512.png": "image/png",
}


@app.get("/static/icon/{name}", include_in_schema=False)
def icon_file(name: str) -> Response:
    if name not in ICON_FILES:
        return Response(status_code=404)
    return FileResponse(STATIC_DIR / "icon" / name, media_type=ICON_FILES[name])


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    return FileResponse(STATIC_DIR / "icon" / "favicon.ico", media_type="image/x-icon")


def _page(name: str) -> Callable[[], FileResponse]:
    def handler() -> FileResponse:
        return FileResponse(STATIC_DIR / name, headers=NO_CACHE)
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
            "video": None,
            "analyze_job_id": None,
            "space": None,
            "space_edits": {},
            "candidates": {},  # 후보 id → 배치 후보 JSON (지금 것)
            "acoustic": {},  # 후보 id → 음향을 계산한 때의 후보 (낡음 판단용)
            "chat_history": [],
            "chat_job_id": None,
            "ax_chat": {},  # A.X 대화 기록: 단계(requirements, modify:a …) → {"history", "first"}
            "precomputed": None,  # 미리 복원해 둔 매장 ID. 있으면 배치·음향을 실제로 계산
            "plan_space": None,  # C1 이 구역을 채운 공간 JSON (실제 계산용)
            "undo": [],  # 바꾸기 전 배치 (실행 취소). 새로 추천받거나 재질을 직접 고치면 비움
            "redo": [],
            "mods": {},  # 후보 id → 말로 더한 분위기 (3D 조명·색에 씀)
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


# ---------- 영상·분석 ----------

@app.post("/stores/{store_id}/video")
async def post_store_video(store_id: str, file: UploadFile = File(...)) -> dict[str, Any]:
    with _lock:
        _get_store(store_id)
    filename = file.filename or ""
    is_video = (file.content_type or "").startswith("video/") or filename.lower().endswith(VIDEO_SUFFIXES)
    if not is_video:
        raise ApiError(422, "bad_input", "영상 파일만 올릴 수 있어요")

    # 실제 분석(CAFEPRESET_RECON=real)일 때만 파일로 저장, 아니면 크기만 셈
    limit = MAX_VIDEO_MB * 1024 * 1024
    size = 0
    saved = None
    if video_pipeline.enabled():
        folder = video_pipeline.work_root() / "_올린영상"
        folder.mkdir(parents=True, exist_ok=True)
        suffix = Path(filename).suffix.lower()
        saved = folder / f"{store_id}{suffix if suffix in VIDEO_SUFFIXES else '.mp4'}"
    with open(saved or os.devnull, "wb") as out:
        while chunk := await file.read(READ_CHUNK):
            size += len(chunk)
            if size > limit:
                raise ApiError(422, "bad_input", f"영상이 너무 커요 ({MAX_VIDEO_MB}MB까지)")
            out.write(chunk)
    if size == 0:
        raise ApiError(422, "bad_input", "빈 파일이에요")

    with _lock:
        store = _get_store(store_id)
        store["video"] = {"filename": filename, "size": size}
        store["video_path"] = str(saved) if saved else None
        store["state"] = "uploaded"
        store["space"] = None
        store["space_edits"] = {}
        store["candidates"] = {}
        store["acoustic"] = {}
        store["precomputed"] = None
        store["plan_space"] = None
        store["ax_chat"] = {}
        store["mods"] = {}
        store["undo"], store["redo"] = [], []
    return {"state": "uploaded", "filename": filename, "size": size}


@app.post("/stores/{store_id}/analyze")
def post_store_analyze(store_id: str) -> dict[str, str]:
    with _lock:
        store = _get_store(store_id)
        if store["video"] is None:
            raise ApiError(409, "not_ready", "영상을 먼저 올려 주세요", REASON_ORDER)
        if store["state"] == "analyzing":
            raise ApiError(409, "busy", "이미 분석 중이에요")
        job_id = _new_job(ANALYZE_STEPS[0])
        store["analyze_job_id"] = job_id
        store["state"] = "analyzing"
        store["preview_space"] = None
        filename = store["video"]["filename"]
        video_path = store.get("video_path")
    if video_pipeline.enabled() and video_path:
        _start(_run_video_job, job_id, store_id, video_path)
    else:
        _start(_run_analyze_job, job_id, store_id, filename, float(app.state.analyze_delay))
    return {"job_id": job_id}


# ---------- 미리 복원해 둔 매장 (3D 복원·VL 답은 미리 계산, 합치기부터 실제) ----------

def _run_precomputed_job(job_id: str, store_id: str, demo_id: str) -> None:
    try:
        with _lock:
            _jobs[job_id].update(status="running", step="vl")
        space, info = pipeline.build_space(demo_id)
    except BaseException as exc:  # noqa: BLE001  vl_to_space 는 SystemExit 도 냄
        with _lock:
            _jobs[job_id].update(status="failed", error=f"vl_to_space: {exc}")
            _stores[store_id]["state"] = "failed"
        return
    with _lock:
        store = _stores[store_id]
        store["space"] = space
        store["state"] = "space_ready"
        _jobs[job_id].update(status="done", step="merge", result={"space": space, "precomputed": demo_id, "info": info})


@app.get("/precomputed")
def get_precomputed() -> dict[str, list[str]]:
    return {"stores": pipeline.list_stores()}


@app.post("/stores/{store_id}/precomputed")
def post_precomputed(store_id: str, payload: PrecomputedRequest) -> dict[str, str]:
    """영상 대신 미리 복원해 둔 매장을 고름. 단계 vl → merge 는 지금 계산."""
    if payload.id not in pipeline.list_stores():
        raise ApiError(404, "not_found", f"없는 매장이에요: {payload.id}")
    with _lock:
        store = _get_store(store_id)
        if store["state"] == "analyzing" or store["chat_job_id"] is not None:
            raise ApiError(409, "busy", "다른 작업을 하는 중이에요")
        job_id = _new_job("vl")
        store.update(video=None, space=None, space_edits={}, candidates={}, acoustic={}, plan_space=None, ax_chat={}, mods={}, undo=[], redo=[],
                     precomputed=payload.id, analyze_job_id=job_id, state="analyzing")
    _start(_run_precomputed_job, job_id, store_id, payload.id)
    return {"job_id": job_id}


@app.get("/stores/{store_id}/space")
def get_store_space(store_id: str) -> dict[str, Any]:
    with _lock:
        store = _get_store(store_id)
        if store["space"] is None:
            raise ApiError(409, "not_ready", "분석이 아직 안 끝났어요", REASON_ORDER)
        return store["space"]


# ---------- 재질·부착물 확인·수정 (혁준 12.07: VL 결과를 보여 주고 틀린 것만 고침) ----------

def _material_value(surface: str, value: str) -> str:
    value = LEGACY_MATERIALS.get(value, value)
    if value != OTHER_MATERIAL and value not in SURFACE_MATERIALS[surface]:
        raise ApiError(422, "bad_input", f"{surface} 재질 값이 목록에 없어요: {value}")
    return value


def _surfaces_view(store: dict[str, Any]) -> dict[str, Any]:
    space = store["space"]
    edits = store["space_edits"]

    def src(path: str) -> str:
        return edits.get(path, SOURCE_VL)

    surfaces = space.get("surfaces") or {}
    return {
        "floor": {"value": surfaces.get("floor"), "conf": surfaces.get("floor_conf"), EDIT_SOURCE_KEY: src("surfaces.floor")},
        "ceiling": {"value": surfaces.get("ceiling"), "conf": surfaces.get("ceiling_conf"), EDIT_SOURCE_KEY: src("surfaces.ceiling")},
        "walls": [
            {"id": w["id"], "value": w.get("material"), "conf": w.get("conf"), "neighbor": w.get("neighbor"),
             EDIT_SOURCE_KEY: src(f"walls.{w['id']}.material")}
            for w in space.get("walls", [])
        ],
        "fixtures": [
            {"id": f["id"], "type": f["type"], "conf": f.get("conf"), "views": f.get("views"), "visible": f.get("visible"),
             EDIT_SOURCE_KEY: src(f"fixtures.{f['id']}"),
             "needs_check": f["type"] in CHECK_FIXTURES and src(f"fixtures.{f['id']}") == SOURCE_VL}
            for f in space.get("fixtures", [])
        ],
        "removed_fixtures": sorted(k.split(".", 1)[1] for k, v in edits.items() if k.startswith("fixtures.") and v == "removed"),
        "options": {
            "floor": SURFACE_NAMES["floor"],
            "wall": SURFACE_NAMES["wall"],
            "ceiling": SURFACE_NAMES["ceiling"],
            "fixtures": FIXTURE_NAMES,
            "other": OTHER_MATERIAL,
        },
    }


def _space_ready_store(store_id: str) -> dict[str, Any]:
    store = _get_store(store_id)
    if store["space"] is None:
        raise ApiError(409, "not_ready", "분석이 아직 안 끝났어요", REASON_ORDER)
    return store


@app.get("/stores/{store_id}/space/surfaces")
def get_space_surfaces(store_id: str) -> dict[str, Any]:
    with _lock:
        return _surfaces_view(_space_ready_store(store_id))


def _write_sources(space: dict[str, Any], edits: dict[str, str]) -> None:
    """고쳤는지 표시를 공간 JSON 칸에 적음 (공간 스키마 v1.9 이름)."""
    for surface in ("floor", "ceiling"):
        space["surfaces"][SURFACE_SOURCE_FIELD.format(surface=surface)] = edits.get(f"surfaces.{surface}", SOURCE_VL)
    for wall in space.get("walls", []):
        wall[WALL_SOURCE_FIELD] = edits.get(f"walls.{wall['id']}.material", SOURCE_VL)
    for fixture in space.get("fixtures", []):
        fixture[FIXTURE_SOURCE_FIELD] = edits.get(f"fixtures.{fixture['id']}", SOURCE_VL)


@app.put("/stores/{store_id}/space/surfaces")
def put_space_surfaces(store_id: str, payload: SurfaceEditRequest) -> dict[str, Any]:
    """틀린 것만 보냄. 고친 값은 공간 JSON 같은 칸을 덮어씀 (주소는 임시, API 8장 '정할 것')."""
    with _lock:
        store = _space_ready_store(store_id)
        space = copy.deepcopy(store["space"])
        edits = dict(store["space_edits"])

        for surface in ("floor", "ceiling"):
            value = getattr(payload, surface)
            if value is not None:
                value = _material_value(surface, value)
                if space["surfaces"].get(surface) != value:
                    space["surfaces"][surface] = value
                    edits[f"surfaces.{surface}"] = SOURCE_USER

        walls = {w["id"]: w for w in space.get("walls", [])}
        for wall_id, value in payload.walls.items():
            if wall_id not in walls:
                raise ApiError(422, "bad_input", f"없는 벽이에요: {wall_id}")
            value = _material_value("wall", value)
            if walls[wall_id].get("material") != value:
                walls[wall_id]["material"] = value
                edits[f"walls.{wall_id}.material"] = SOURCE_USER

        fixtures = space.get("fixtures", [])
        ids = {f["id"] for f in fixtures}
        for fixture_id in [*payload.fixtures.remove, *payload.fixtures.confirm]:
            if fixture_id not in ids:
                raise ApiError(422, "bad_input", f"없는 부착물이에요: {fixture_id}")
        both = set(payload.fixtures.remove) & set(payload.fixtures.confirm)
        if both:
            raise ApiError(422, "bad_input", f"지우기와 확인에 같이 있어요: {sorted(both)}")
        for fixture_type in payload.fixtures.add:
            if fixture_type not in FIXTURE_NAMES:
                raise ApiError(422, "bad_input", f"부착물 값이 목록에 없어요: {fixture_type}")
        fixtures = [f for f in fixtures if f["id"] not in payload.fixtures.remove]
        for fixture_id in payload.fixtures.remove:
            edits[f"fixtures.{fixture_id}"] = "removed"
        for fixture_id in payload.fixtures.confirm:
            edits[f"fixtures.{fixture_id}"] = SOURCE_USER
        for fixture_type in payload.fixtures.add:
            n = 0
            while f"{fixture_type}_{n}" in ids:
                n += 1
            new_id = f"{fixture_type}_{n}"
            ids.add(new_id)
            # 위치는 모름: 공간 스키마 v1.9 는 source 가 user 면 pos·views·visible·conf 가 null 이어도 됨
            fixtures.append({"id": new_id, "type": fixture_type, "pos": None, "views": None, "visible": None, "conf": None})
            edits[f"fixtures.{new_id}"] = SOURCE_USER
        space["fixtures"] = fixtures
        _write_sources(space, edits)

        store["space"] = space
        store["space_edits"] = edits
        store["undo"], store["redo"] = [], []
        return _surfaces_view(store)


# ---------- 점검 ----------

@app.get("/stores/{store_id}/checkup")
def get_store_checkup(store_id: str, candidate_id: str | None = None) -> dict[str, Any]:
    """공간 JSON + 사장님 입력 + 건축물대장 값(+ 고른 후보)으로 병수 점검 로직을 돌림."""
    with _lock:
        store = _get_store(store_id)
        if store["space"] is None:
            raise ApiError(409, "not_ready", "분석이 아직 안 끝났어요", REASON_ORDER)
        space = copy.deepcopy(store["space"])
        space["user_input"] = dict(store["user_input"])
        if store["building"] is not None:
            space["building"] = dict(store["building"])
        candidates, acoustic, real = [], None, store["precomputed"] is not None
        if candidate_id is not None:
            candidates = [copy.deepcopy(_candidate(store, candidate_id))]
            done = store["acoustic"].get(candidate_id)
    try:
        if candidates and real and done:
            acoustic = {candidate_id: pipeline.make_acoustic(space, done, "occ_weekday")["summary"]}
        result = checkup.run(space, candidates, acoustic)
        result["explain"] = axlink.explain_checkup_items(result)
        return result
    except Exception as exc:  # noqa: BLE001
        raise ApiError(500, "module_failed", f"checkup: {exc}") from exc


# ---------- 법령 검색 (이슈 #64) ----------

LAW_QUERY_MAX = 200  # 임시 값


def law_files_ready() -> bool:
    """실제 검색에 필요한 파일·패키지가 있는지만 봄 (모델은 읽지 않음)."""
    return all(p.exists() for p in LAW_DATA_FILES) and importlib.util.find_spec("sentence_transformers") is not None


def law_module() -> Any:
    """지금 쓰는 법령 검색 모듈: 병수 law_search 또는 가짜."""
    mode = getattr(app.state, "lawsearch_mode", "auto")
    if mode == "mock":
        return lawsearch_mock
    if mode == "auto":
        return lawsearch if lawsearch is not None and law_files_ready() else lawsearch_mock
    if lawsearch is None:
        raise ApiError(500, "module_failed", f"law_search 를 불러오지 못했어요 ({LAW_IMPORT_ERROR})")
    return lawsearch


def _warmup_law() -> None:
    try:
        mod = law_module()
        if mod is lawsearch_mock:
            mod.warmup(delay=float(app.state.lawsearch_warmup_delay))
        else:
            mod.warmup()
    except Exception as exc:  # noqa: BLE001
        app.state.lawsearch_warmup_error = f"{type(exc).__name__}: {exc}"
        print(f"lawsearch warmup 실패: {app.state.lawsearch_warmup_error}")


@app.post("/stores/{store_id}/law/search")
def post_law_search(store_id: str, payload: LawSearchRequest) -> dict[str, Any]:
    """질문과 가까운 조문을 최대 5개 찾아 그대로 돌려줌. 답을 만들거나 판단하지 않음."""
    with _lock:
        _get_store(store_id)
    query = payload.query.strip()
    if not query:
        raise ApiError(422, "bad_input", "query 가 비어 있어요")
    if len(query) > LAW_QUERY_MAX:
        raise ApiError(422, "bad_input", f"query 는 {LAW_QUERY_MAX}자까지예요")
    mod = law_module()
    if mod is not lawsearch_mock and app.state.lawsearch_warmup_error:
        raise ApiError(500, "module_failed", f"lawsearch 준비 실패: {app.state.lawsearch_warmup_error}")
    # 준비 전에 search() 를 부르면 끝날 때까지 기다리므로 먼저 ready() 를 봄 (병수 #64)
    if not mod.ready():
        raise ApiError(409, "not_ready", "법령 검색을 준비하고 있어요", REASON_WARMING)
    try:
        result = mod.search(query)
    except Exception as exc:  # noqa: BLE001
        raise ApiError(500, "module_failed", f"lawsearch: {exc}") from exc
    result["results"] = list(result.get("results") or [])[:lawsearch_mock.MAX_RESULTS]
    result["source"] = "mock" if mod is lawsearch_mock else "real"
    return result


# ---------- 후보·음향·대화 (API 4장, 지금은 가짜: plan_mock) ----------

def _space_version(store: dict[str, Any]) -> int:
    return int(store["space"]["meta"]["version"])


def _acoustic_stale(store: dict[str, Any], cid: str) -> bool:
    """음향을 계산한 때의 (후보 id, revision, base_version)이 지금 후보와 다르면 낡음 (API 4.3)."""
    done = store["acoustic"].get(cid)
    cur = store["candidates"][cid]
    return done is None or (done["revision"], done["base_version"]) != (cur["revision"], cur["base_version"])


def _plan_space(store: dict[str, Any]) -> dict[str, Any]:
    """배치·음향·그림에 쓰는 공간: C1 이 채운 구역·카운터 + 지금 재질(사장님이 고친 것 포함)."""
    now = {k: store["space"][k] for k in ("meta", "walls", "surfaces", "fixtures", "lighting", "building") if k in store["space"]}
    return {**(store["plan_space"] or store["space"]), **now}


def _acoustic_of(store: dict[str, Any], done: dict[str, Any], occupancy: str) -> dict[str, Any]:
    if store["precomputed"]:
        return pipeline.make_acoustic(_plan_space(store), done, occupancy)
    return plan_mock.make_acoustic(done, occupancy)


def _candidate_summary(store: dict[str, Any], cid: str) -> dict[str, Any]:
    c = store["candidates"][cid]
    done = store["acoustic"].get(cid)
    acoustic = _acoustic_of(store, done, "occ_weekday")["summary"] if done else None
    return {
        "candidate_id": cid,
        "style": c["style"],
        "style_name": plan_mock.ID_SPEC["styles"].get(c["style"], c["style"]),
        "revision": c["revision"],
        "base_version": c["base_version"],
        "seats": c["metrics"]["seats"],
        "min_aisle_m": c["metrics"]["min_aisle_m"],
        "rt60_mid": acoustic["rt60"]["occ_weekday"]["mid"] if acoustic else None,
        "rt60_limit": acoustic["rt60_limit"] if acoustic else None,
        "warnings": plan_mock.acoustic_warning_texts(acoustic) if acoustic else [],
        "acoustic_stale": _acoustic_stale(store, cid),
        "mods": store["mods"].get(cid, []),
    }


def _plan_store(store_id: str) -> dict[str, Any]:
    store = _space_ready_store(store_id)
    if not store["candidates"]:
        raise ApiError(409, "not_ready", "후보가 아직 없어요 (대화로 만들기)", REASON_ORDER)
    return store


def _candidate(store: dict[str, Any], cid: str) -> dict[str, Any]:
    if cid not in store["candidates"]:
        raise ApiError(404, "not_found", f"없는 후보예요: {cid}")
    return store["candidates"][cid]


@app.get("/stores/{store_id}/candidates")
def get_candidates(store_id: str) -> dict[str, Any]:
    """후보 요약. 분석 뒤 아직 대화로 만들지 않았으면 빈 목록."""
    with _lock:
        store = _space_ready_store(store_id)
        return {"base_version": _space_version(store),
                "source": "real" if store["precomputed"] else "mock",
                "undo": len(store["undo"]), "redo": len(store["redo"]),
                "candidates": [_candidate_summary(store, cid) for cid in sorted(store["candidates"])]}


@app.get("/stores/{store_id}/candidates/{cid}")
def get_candidate(store_id: str, cid: str) -> dict[str, Any]:
    with _lock:
        return copy.deepcopy(_candidate(_plan_store(store_id), cid))


@app.get("/stores/{store_id}/candidates/{cid}/objects")
def get_candidate_objects(store_id: str, cid: str) -> dict[str, Any]:
    """화면에서 가구를 고를 때 쓰는 이름·고정 여부·같이 움직이는 묶음."""
    with _lock:
        store = _plan_store(store_id)
        candidate = copy.deepcopy(_candidate(store, cid))
        space = copy.deepcopy(_plan_space(store))
        real = store["precomputed"] is not None
    objects = axlink.screen_objects(space, candidate)
    groups: dict[str, list[str]] = {}
    if real:
        try:
            groups = pipeline.move_groups(space, candidate)
        except Exception as exc:  # noqa: BLE001  묶음을 못 구해도 고르기는 됨
            print(f"묶음 계산 실패 ({cid}): {exc}")
    for obj in objects:
        obj["group"] = groups.get(obj["id"], [obj["id"]])
    return {"objects": objects}


@app.get("/stores/{store_id}/candidates/{cid}/acoustic")
def get_candidate_acoustic(store_id: str, cid: str, occupancy: str = "occ_weekday") -> dict[str, Any]:
    """음향 요약 + 히트맵 (음향 스키마 그대로) + 경고 문장 + 낡음 표시."""
    if occupancy not in plan_mock.OCCUPANCIES:
        raise ApiError(422, "bad_input", f"occupancy 값이 목록에 없어요: {occupancy}")
    with _lock:
        store = _plan_store(store_id)
        _candidate(store, cid)
        done = store["acoustic"].get(cid)
        if done is None:
            raise ApiError(409, "not_ready", "음향을 아직 계산하지 않았어요", REASON_ORDER)
        stale = _acoustic_stale(store, cid)
    try:
        out = _acoustic_of(store, done, occupancy)
        # 화면 안내용: 스키마의 요약·히트맵과 따로 둠. 예시 매장은 실제 계산이 아니라 비움
        real = store["precomputed"] is not None
        out["speaker_options"] = pipeline.make_speaker_options(_plan_space(store), done, occupancy) if real else []
        out["absorb_plan"] = pipeline.make_absorb_plan(_plan_space(store), done, occupancy) if real else None
    except Exception as exc:  # noqa: BLE001
        raise ApiError(500, "module_failed", f"acoustic: {exc}") from exc
    out["warning_texts"] = plan_mock.acoustic_warning_texts(out["summary"])
    out["stale"] = stale
    return out


@app.get("/stores/{store_id}/empty/acoustic")
def get_empty_acoustic(store_id: str) -> dict[str, Any]:
    """빈 공실(가구 없음) 음향. 미리 복원해 둔 매장만 실제 계산."""
    with _lock:
        store = _space_ready_store(store_id)
        if not store["precomputed"]:
            raise ApiError(404, "not_found", "예시 매장은 빈 공실 음향이 없어요")
        space = copy.deepcopy(store["space"])
    try:
        out = pipeline.make_empty_acoustic(space)
    except Exception as exc:  # noqa: BLE001
        raise ApiError(500, "module_failed", f"acoustic: {exc}") from exc
    out["warning_texts"] = plan_mock.acoustic_warning_texts(out["summary"])
    return out


@app.get("/stores/{store_id}/candidates/{cid}/plan.png")
def get_candidate_plan(store_id: str, cid: str) -> Response:
    """위에서 본 배치 그림. 실제 계산한 후보만 (가짜 후보는 그림이 없음)."""
    with _lock:
        store = _plan_store(store_id)
        candidate = copy.deepcopy(_candidate(store, cid))
        if not store["precomputed"]:
            raise ApiError(404, "not_found", "가짜 후보는 그림이 없어요")
        space = copy.deepcopy(_plan_space(store))
    try:
        png = pipeline.plan_png(space, candidate)
    except Exception as exc:  # noqa: BLE001
        raise ApiError(500, "module_failed", f"plan: {exc}") from exc
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "no-store"})


@app.get("/stores/{store_id}/candidates/{cid}/drawings")
def get_candidate_drawings(store_id: str, cid: str) -> Response:
    """지금 배치(고친 것까지)의 A3 평면도 묶음: PDF·PNG·SVG·DXF."""
    with _lock:
        store = _plan_store(store_id)
        candidate = copy.deepcopy(_candidate(store, cid))
        if not store["precomputed"]:
            raise ApiError(404, "not_found", "예시 매장은 도면이 없어요")
        space = copy.deepcopy(_plan_space(store))
        name = store.get("name") or store_id
    try:
        data = pipeline.drawings_zip(space, candidate, name)
    except Exception as exc:  # noqa: BLE001
        raise ApiError(500, "module_failed", f"drawings: {exc}") from exc
    return Response(content=data, media_type="application/zip",
                    headers={"Cache-Control": "no-store", "Content-Disposition": f'attachment; filename="cafe_plan_{cid}.zip"'})


AX_MORE = {"intent": "clarify", "target": None, "field": "value", "question": "조금 더 자세히 말씀해 주시겠어요?", "options": []}


def _understand(store: dict[str, Any], payload: ChatRequest) -> tuple[dict[str, Any], str]:
    """사장님 말 → intent JSON. 반환: (intent, "real" | "mock"). A.X 호출은 잠금 밖에서."""
    ax = axlink.client(app.state.ax_mode)
    with _lock:
        has = bool(store["candidates"])
        if ax is not None:
            stage = f"modify:{payload.candidate_id}" if has else "requirements"
            chat = store["ax_chat"].get(stage)
            if chat is None:  # 후보(스타일)마다 대화를 따로 이어 감
                first = None
                if has:
                    cand = store["candidates"][payload.candidate_id]
                    first = (cand["style"], cand["metrics"]["seats"])  # "현재" 줄은 첫 턴 값 (ID 명세 2.1)
                chat = {"history": [], "first": first}
            # 다른 가구를 새로 고르면 앞 가구 이야기를 지움 (A.X 가 기록을 보고 앞 가구를 옮김).
            # 되묻는 중에는 그 답이므로 남김
            selected = payload.selected_object
            if has and selected and selected != chat.get("selected") and chat.get("last") != "clarify":
                chat = {**chat, "history": []}
            chat = {**chat, "selected": selected}
            if has:
                cand = store["candidates"][payload.candidate_id]
                objects = axlink.object_list(_plan_space(store), cand)
                system = ax.sys_modify(*chat["first"], objects, selected=payload.selected_object)
            else:
                system = ax.sys_requirements(axlink.space_line(store["space"]))
            history = list(chat["history"])
    if ax is None:
        return plan_mock.understand(payload.message, has, payload.selected_object), "mock"
    answer = ax.ask(system, history, payload.message)
    intent = answer["final"]
    # 다른 말을 했는데 앞의 명령이 그대로 나오면 앞 대화에 끌려간 것: 기록 없이 한 번 더 물음
    if (history and isinstance(intent, dict) and intent.get("ops") and intent.get("ops") == chat.get("ops")
            and payload.message != chat.get("message") and not guide.AGAIN.search(payload.message)):
        answer = ax.ask(system, [], payload.message)
        intent = answer["final"]
    wrong_stage = "requirements" if has else "modify"
    if not isinstance(intent, dict) or intent.get("intent") in (None, wrong_stage):
        intent = dict(AX_MORE)
    with _lock:
        store["ax_chat"][stage] = {**chat, "last": intent.get("intent"), "ops": intent.get("ops"), "message": payload.message,
                                   "history": answer["history"][-axlink.HISTORY_MAX[stage.split(":")[0]]:]}
    return intent, "real"


def _make_layout(store_id: str, intent: dict[str, Any], step: Callable[[str], None]) -> dict[str, Any]:
    """요구사항 → 후보 a·b·c → 음향. 반환: 결과에 더할 것."""
    step("layout")
    out: dict[str, Any] = {}
    with _lock:
        store = _stores[store_id]
        real = store["precomputed"] is not None
        demo_id = store["precomputed"]
        if real:  # 전용면적 → C1 의 27㎡ 판단, 면적 차이 경고
            store["space"] = pipeline.with_building(store["space"], store["building"])
        space = copy.deepcopy(store["space"])
    ready = pipeline.demo_candidates(demo_id) if real and not intent else None
    if ready:
        zoned, cands, out["notes"] = space, ready, ["시험 공간에 같이 온 검증 3안이에요."]
    elif real:  # 혁준 C1 + 스피커 자동 배치 (계산은 잠금 밖에서)
        purpose = intent.get("purpose") or {}
        seats = intent.get("seats") or purpose.get("seats")
        # 화면이 스타일 3개를 고르게 하므로 후보는 늘 세 스타일 (말한 스타일은 요구사항에 남음)
        zoned, cands, out["notes"] = pipeline.make_candidates(space, seats, "recommend", purpose)
    else:
        zoned, cands = None, plan_mock.make_candidates(space["meta"].get("store_id", store_id), space["meta"]["version"])
    with _lock:
        store["plan_space"], store["candidates"] = zoned, cands
        store["ax_chat"] = {}  # 다음부터는 스타일별 수정 대화
        store["mods"] = {}
        store["undo"], store["redo"] = [], []
    step("acoustic")
    with _lock:
        store["acoustic"] = {cid: copy.deepcopy(c) for cid, c in store["candidates"].items()}
    step("checkup")
    with _lock:
        out["candidates"] = [_candidate_summary(store, cid) for cid in sorted(store["candidates"])]
    return out


def _recompute_acoustic(store_id: str, now_space: dict[str, Any], targets: dict[str, Any]) -> None:
    """변경된 후보들의 음향을 계산해 store['acoustic'] 에 저장."""
    for other_id, target in targets.items():
        try:
            pipeline.make_acoustic(now_space, target, "occ_weekday")
        except Exception as exc:  # noqa: BLE001  음향이 실패해도 배치는 남기고 음향만 낡음
            print(f"acoustic 다시 계산 실패 ({other_id}): {exc}")
            continue
        with _lock:
            store = _stores.get(store_id)
            if store is not None:
                store["acoustic"][other_id] = target


UNDO_MAX = 30
UNDO_SPACE = ("walls", "surfaces", "lighting")  # 배치 화면에서 바뀌는 공간 값


def _snapshot(store: dict[str, Any], cid: str) -> dict[str, Any]:
    """되돌릴 때 쓸 지금 배치. cid 는 바꾼 후보 (되돌리면 화면이 그 후보로 감)."""
    return copy.deepcopy({"cid": cid, "space": {k: store["space"][k] for k in UNDO_SPACE if k in store["space"]},
                          **{k: store[k] for k in ("space_edits", "plan_space", "candidates", "mods")}})


def _restore(store: dict[str, Any], snap: dict[str, Any]) -> None:
    """기억한 배치로 바꿈. 번호(version·revision)는 되돌리지 않고 올림: 옛 번호를 다시 쓰면 3D·음향이 다른 배치와 헷갈림."""
    snap = copy.deepcopy(snap)
    version = _space_version(store)
    if snap["space"] != {k: store["space"][k] for k in UNDO_SPACE if k in store["space"]}:
        version += 1
    kept = {k: v for k, v in store["space"].items() if k not in UNDO_SPACE}
    store["space"] = {**kept, **snap["space"], "meta": {**store["space"]["meta"], "version": version}}
    store["space_edits"], store["mods"], store["plan_space"] = snap["space_edits"], snap["mods"], snap["plan_space"]
    if store["plan_space"]:
        store["plan_space"]["meta"] = {**store["plan_space"]["meta"], "version": version}
    numbers = ("revision", "base_version")
    for cid, old in snap["candidates"].items():
        now = store["candidates"][cid]
        same = {k: v for k, v in old.items() if k not in numbers} == {k: v for k, v in now.items() if k not in numbers}
        old.update(revision=now["revision"] + (not same), base_version=version)
    store["candidates"] = snap["candidates"]
    store["acoustic"] = copy.deepcopy(store["candidates"])  # 음향은 볼 때 이 배치로 계산
    store["ax_chat"].pop(f"modify:{snap['cid']}", None)  # 되돌린 말을 이어서 듣지 않게
    store["last_question"] = None


def _step_back(store_id: str, take: str, keep: str, in_chat: bool = False) -> dict[str, Any]:
    with _lock:
        store = _plan_store(store_id)
        if store["chat_job_id"] is not None and not in_chat:
            raise ApiError(409, "busy", "앞의 작업을 아직 처리하고 있어요")
        if not store[take]:
            raise ApiError(409, "not_ready", "되돌릴 것이 없어요" if take == "undo" else "다시 실행할 것이 없어요")
        snap = store[take].pop()
        store[keep].append(_snapshot(store, snap["cid"]))
        _restore(store, snap)
        return {"candidate_id": snap["cid"], "undo": len(store["undo"]), "redo": len(store["redo"])}


@app.post("/stores/{store_id}/undo")
def post_undo(store_id: str) -> dict[str, Any]:
    """배치 화면의 마지막 변경을 취소 (버튼·3D 끌기·말로 수정 모두)."""
    return _step_back(store_id, "undo", "redo")


@app.post("/stores/{store_id}/redo")
def post_redo(store_id: str) -> dict[str, Any]:
    """취소한 변경을 다시 실행."""
    return _step_back(store_id, "redo", "undo")


def _modify_real(store_id: str, cid: str, ops: list[dict[str, Any]], step: Callable[[str], None],
                 defer_acoustic: bool = False) -> dict[str, Any]:
    """C1 수정 실행 → 바뀐 후보 음향 다시 (API 4.2). 점검은 배치 화면이 지금 후보로 다시 부름."""
    step("layout")
    with _lock:
        store = _stores[store_id]
        space = copy.deepcopy(_plan_space(store))
        candidate = copy.deepcopy(store["candidates"][cid])
        if ops and ops[0].get("op") == "relayout":  # 앞에 보여 준 전체 배치는 다시 안 보여 줌
            ops = [{**ops[0], "seen": [copy.deepcopy(s["candidates"][cid]) for s in store["undo"] if s["cid"] == cid and s.get("relayout")][-3:]}]
    version = space["meta"]["version"]
    new_space, new_candidate, exec_result = pipeline.modify(space, candidate, ops)
    exec_result["failed"] = guide.friendly([{**f, "message": f.get("message") or "그 변경은 할 수 없어요."}
                                            for f in exec_result["failed"]])
    space_changed = new_space["meta"]["version"] != version
    changed = [cid] if new_candidate["revision"] != candidate["revision"] else []
    with _lock:
        if changed or space_changed or any(op.get("mods") for op in exec_result["applied"]):
            store["undo"] = [*store["undo"], _snapshot(store, cid)][-UNDO_MAX:]
            store["undo"][-1]["relayout"] = any(op["op"] == "relayout" for op in exec_result["applied"])
            store["redo"] = []
        if space_changed:  # 재질·조명·색: 공간이 바뀌면 모든 후보 음향을 다시 (API 4.2 4번)
            before = store["space"]
            for surface in ("floor", "ceiling"):
                if (new_space["surfaces"].get(surface) != before["surfaces"].get(surface)
                        or new_space["surfaces"].get(SURFACE_SOURCE_FIELD.format(surface=surface)) == SOURCE_USER):
                    store["space_edits"][f"surfaces.{surface}"] = SOURCE_USER
            old_walls = {w["id"]: w.get("material") for w in before.get("walls", [])}
            for wall in new_space["walls"]:
                if wall.get("material") != old_walls.get(wall["id"]) or wall.get(WALL_SOURCE_FIELD) == SOURCE_USER:
                    store["space_edits"][f"walls.{wall['id']}.material"] = SOURCE_USER
            store["space"] = {**before, **{k: new_space[k] for k in ("meta", "walls", "surfaces", "lighting") if k in new_space}}
            _write_sources(store["space"], store["space_edits"])
            store["plan_space"] = new_space
        if changed:
            store["candidates"][cid] = new_candidate
        if space_changed:
            for other in store["candidates"].values():
                other["base_version"] = new_space["meta"]["version"]
            changed = sorted(store["candidates"])
        targets = {c: copy.deepcopy(store["candidates"][c]) for c in changed}
        now_space = copy.deepcopy(_plan_space(store))
    if defer_acoustic:
        if targets:
            _start(_recompute_acoustic, store_id, now_space, targets)
    else:
        step("acoustic")
        _recompute_acoustic(store_id, now_space, targets)
    step("checkup")
    with _lock:
        texts, told = guide.change_texts(exec_result["applied"], space, candidate)
        exec_result["notices"].extend(told)
        # 문장으로 말한 것은 "바꾼 것: …" 목록에서 뺌
        said = {"set_material"} | ({"replace"} if any(op["op"] == "replace" for op in exec_result["applied"]) else set())
        op_names = {"rotate": "회전", "relayout": "전체 배치"}
        names = list(dict.fromkeys(
            op_names.get(op["op"]) or axlink.SPEC["ops"][op["op"]]["name"]
            for op in exec_result["applied"]
            if not (texts and op["op"] in said)
        ))
        added = [m for op in exec_result["applied"] for m in op.get("mods") or []]
        if added:
            store["mods"][cid] = list(dict.fromkeys(store["mods"].get(cid, []) + added))
            exec_result["notices"].append("분위기는 3D 보기의 조명·색에 반영해요.")
        return {"exec_result": exec_result, "applied_names": names, "change_texts": texts, "changed_candidates": changed,
                "candidate": _candidate_summary(store, cid)}


def _move_texts(exec_result: dict[str, Any]) -> list[str]:
    out = []
    for op in exec_result["applied"]:
        if op["op"] == "move":
            t = moves.moved_text(op.get("dx", 0), op.get("dy", 0))
            if t:
                out.append(t)
        elif op["op"] == "rotate":
            ang = abs(round(op.get("deg", 90)))
            out.append("180° 뒤집었어요." if ang == 180 else f"{ang}° 돌렸어요.")
        elif op["op"] == "relayout":
            out.append("전체 배치를 다른 안으로 바꿨어요.")
    return out


def _wall_snap(store_id: str, payload: ChatRequest, intent: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """"벽에 붙여": A.X 가 정한 이동 거리(30cm) 대신 벽까지 거리를 계산. 반환: (intent, 계산 결과 또는 None)."""
    if not moves.is_wall_snap(payload.message):
        return intent, None
    ops = intent.get("ops") or []
    moving = [op for op in ops if op.get("op") == "move"]
    if intent["intent"] == "modify" and len(moving) != len(ops):
        return intent, None  # 옮기기가 아닌 말
    if intent["intent"] not in ("modify", "clarify", "reject"):
        return intent, None
    target = payload.selected_object or (moving[0].get("target") if moving else None)
    if not target:
        return intent, None
    with _lock:
        store = _stores[store_id]
        space = copy.deepcopy(_plan_space(store))
        candidate = copy.deepcopy(store["candidates"][payload.candidate_id])
    direction = moves.direction_of(payload.message)
    snap = pipeline.snap_to_wall(space, candidate, target, direction, moves.UNIT)
    if snap is None:  # 고정 물체 등: C1 이 사유를 말하게 넘김
        return {"intent": "modify", "ops": [{"op": "move", "target": target, "dx": 0.3, "dy": 0}]}, None
    ops = [{"op": "move", "target": target, "dx": snap["dx"], "dy": snap["dy"]}] if snap["distance"] > 0 else []
    return {"intent": "modify", "ops": ops}, snap


def _run_move_job(job_id: str, store_id: str, cid: str, op: dict[str, Any], delay: float) -> None:
    def step(name: str) -> None:
        with _lock:
            _jobs[job_id].update(status="running", step=name)
        time.sleep(delay)

    try:
        result = {"intent": "modify", **_modify_real(store_id, cid, [op], step, defer_acoustic=True)}
        result["move_texts"] = _move_texts(result["exec_result"])
        with _lock:
            _jobs[job_id].update(status="done", result=result)
    except Exception as exc:  # noqa: BLE001
        with _lock:
            _jobs[job_id].update(status="failed", error=f"move: {exc}")
    finally:
        with _lock:
            _stores[store_id]["chat_job_id"] = None


@app.post("/stores/{store_id}/candidates/{cid}/move")
def post_move(store_id: str, cid: str, payload: MoveRequest) -> dict[str, str]:
    """화살표·도면·3D 끌기: A.X 없이 바로 옮김. 겹칠 때만 막음. 미리 복원해 둔 매장만."""
    with _lock:
        store = _plan_store(store_id)
        cur = _candidate(store, cid)
        if store["precomputed"] is None:
            raise ApiError(409, "read_only", "예시 매장은 버튼으로 옮길 수 없어요")
        if store["chat_job_id"] is not None:
            raise ApiError(409, "busy", "앞의 말을 아직 처리하고 있어요")
        if (payload.revision, payload.base_version) != (cur["revision"], cur["base_version"]):
            raise ApiError(409, "stale", f"후보 {cid} 가 이미 바뀌었어요 (지금 revision {cur['revision']})")
        job_id = _new_job("layout")
        store["chat_job_id"] = job_id
    op = {"op": "move", "target": payload.target, "dx": payload.dx, "dy": payload.dy, "free": True}
    _start(_run_move_job, job_id, store_id, cid, op, float(app.state.chat_delay))
    return {"job_id": job_id}


@app.get("/products")
def get_products() -> dict[str, Any]:
    """가구 종류마다 고를 수 있는 제품 (세 스타일 모두). 왼쪽 칸의 목록."""
    return pipeline.products()


@app.post("/stores/{store_id}/candidates/{cid}/edit")
def post_edit(store_id: str, cid: str, payload: EditRequest) -> dict[str, str]:
    """좌석 늘리기·줄이기, 가구 추가·없애기 버튼. 실행과 응답은 /move 와 같음."""
    op: dict[str, Any] = {"op": payload.op}
    if payload.op == "set_seats" and payload.delta:
        op["delta"] = payload.delta
    elif payload.op == "remove" and payload.target:
        op["target"] = payload.target
    elif payload.op == "add" and payload.type:
        op.update(type=payload.type, count=1, near=payload.near)
        if payload.model:
            op["model"] = payload.model
    elif payload.op == "replace" and payload.target and payload.type and payload.model:
        pass  # 고른 가구의 종류를 봐야 해서 아래에서 정함
    elif payload.op == "relayout":
        pass
    else:
        raise ApiError(422, "bad_input", "바꿀 내용이 비어 있어요")
    with _lock:
        store = _plan_store(store_id)
        cur = _candidate(store, cid)
        if store["precomputed"] is None:
            raise ApiError(409, "read_only", "예시 매장은 버튼으로 바꿀 수 없어요")
        if store["chat_job_id"] is not None:
            raise ApiError(409, "busy", "앞의 작업을 아직 처리하고 있어요")
        if (payload.revision, payload.base_version) != (cur["revision"], cur["base_version"]):
            raise ApiError(409, "stale", f"후보 {cid} 가 이미 바뀌었어요 (지금 revision {cur['revision']})")
        if payload.op == "replace":
            op = guide.swap_op(payload.target, payload.type, payload.model, cur)
        job_id = _new_job("layout")
        store["chat_job_id"] = job_id
    _start(_run_move_job, job_id, store_id, cid, op, float(app.state.chat_delay))
    return {"job_id": job_id}


@app.post("/stores/{store_id}/candidates/{cid}/rotate")
def post_rotate(store_id: str, cid: str, payload: RotateRequest) -> dict[str, str]:
    """90도 회전 버튼: C1 이 돌림 (위에서 봐 반시계 +). 닿으면 조금 비켜서 돌리고, 통로가 좁아지면 알림만."""
    with _lock:
        store = _plan_store(store_id)
        cur = _candidate(store, cid)
        if store["precomputed"] is None:
            raise ApiError(409, "read_only", "예시 매장은 버튼으로 돌릴 수 없어요")
        if store["chat_job_id"] is not None:
            raise ApiError(409, "busy", "앞의 작업을 아직 처리하고 있어요")
        if (payload.revision, payload.base_version) != (cur["revision"], cur["base_version"]):
            raise ApiError(409, "stale", f"후보 {cid} 가 이미 바뀌었어요 (지금 revision {cur['revision']})")
        job_id = _new_job("layout")
        store["chat_job_id"] = job_id
    op = {"op": "rotate", "target": payload.target, "deg": payload.angle}
    _start(_run_move_job, job_id, store_id, cid, op, float(app.state.chat_delay))
    return {"job_id": job_id}


def _screen(store: dict[str, Any], payload: ChatRequest, intent: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """지금 가진 에셋으로 못 하는 것은 안내로 바꿈. 반환: (intent, 실행 결과에 덧붙일 알림)."""
    notes: list[str] = []
    guided = False
    stage = f"modify:{payload.candidate_id}"
    with _lock:
        previous = store.get("last_question")
        selected, no_chair = guide.chair_target(payload.message, payload.selected_object,
                                                store["candidates"][payload.candidate_id])
        picked = guide.chosen_model(payload.message, selected, store["candidates"][payload.candidate_id])
        if no_chair:
            intent = {"intent": "clarify", "field": "value", "question": no_chair, "options": []}
            guided = True
        elif picked:
            intent = {"intent": "modify", "ops": [picked]}
        if intent["intent"] == "modify" and not no_chair:
            candidate = store["candidates"][payload.candidate_id]
            ops = guide.fix_targets(intent.get("ops") or [], candidate, payload.selected_object)
            ops = guide.all_chairs(ops, payload.message, candidate)
            ops, notes, topic = guide.screen(ops, _plan_space(store), candidate, viewer3d.model_exists)
            if notes and not ops:
                intent, notes, guided = guide.guided(" ".join(notes), topic), [], True
                same = re.search(r"이미 (.+?) (재질|색)이에요", intent["question"])  # 방금 말한 것을 다시 권하지 않음
                intent["options"] = [o for o in intent["options"]
                                     if o != payload.message and not (same and same.group(1) in o)]
            else:
                intent = {**intent, "ops": ops}
        elif intent["intent"] in ("clarify", "reject") and not no_chair:
            intent, guided = guide.check_unclear(intent, payload.message, selected, previous,
                                                 store["candidates"][payload.candidate_id])
        store["last_question"] = intent.get("question") if intent["intent"] == "clarify" else None
        if guided and stage in store["ax_chat"]:  # 못 하는 말은 A.X 대화 기록에서 지움 (다음 말에 다시 나오지 않게)
            store["ax_chat"][stage] = {**store["ax_chat"][stage], "history": [], "last": None, "ops": None}
    return intent, notes


def _direct(store_id: str, payload: ChatRequest, said: dict[str, Any], step: Callable[[str], None]) -> dict[str, Any]:
    """뜻이 분명한 가구 말: A.X 없이 바로. 12.14 실제 시험에서 A.X 가 돌리기·옆에 추가·전체 배치를 못 하고 "20m"를 2m 로 냄."""
    cid = payload.candidate_id
    with _lock:
        store = _stores[store_id]
        store["last_question"] = said["question"] if said["kind"] == "ask" else None
        if said["kind"] == "ask":
            return {"intent": "clarify", "target": payload.selected_object, "field": "value", "question": said["question"], "options": said["options"]}
        empty = said["kind"] == "undo" and not store["undo"]
    if empty:
        return {"intent": "clarify", "field": "value", "question": "되돌릴 것이 없어요.", "options": []}
    if said["kind"] == "undo":
        back = _step_back(store_id, "undo", "redo", in_chat=True)
        with _lock:
            cand = _candidate_summary(store, back["candidate_id"])
        return {"intent": "modify", "exec_result": {"applied": [], "failed": [], "notices": []}, "applied_names": [], "undone": True,
                "changed_candidates": [back["candidate_id"]], "candidate": cand, "move_texts": ["방금 바꾼 것을 취소했어요."]}
    ops = said["ops"] if said["kind"] == "ops" else [{"op": "relayout"}]
    if all(op["op"] == "move" and not op["dx"] and not op["dy"] for op in ops):
        return {"intent": "clarify", "field": "value", "question": "이미 그쪽 벽에 붙어 있어요.", "options": []}
    result = {"intent": "modify", "ops": said.get("ops") or [], **_modify_real(store_id, cid, ops, step, defer_acoustic=True)}
    result["move_texts"] = _move_texts(result["exec_result"])
    result["exec_result"]["notices"] += [f"'{x}'은(는) 따로 한 번 더 말씀해 주세요." for x in said.get("left") or []]
    return result


def _run_chat_job(job_id: str, store_id: str, payload: ChatRequest, delay: float) -> None:
    def step(name: str) -> None:
        with _lock:
            _jobs[job_id].update(status="running", step=name)
        time.sleep(delay)

    try:
        step("llm")
        with _lock:
            store = _stores[store_id]
            said = None
            if store["candidates"] and store["precomputed"] and not moves.is_wall_snap(payload.message):
                words = moves.normalize(payload.message)
                if (store.get("last_question") or "").startswith("어느 쪽으로 옮길까요") and moves.direction_of(words) and len(words) <= 6:
                    words = f"{moves.NAME[moves.direction_of(words)]}으로 조금 옮겨 줘"  # 되물은 것에 "왼쪽"처럼 짧게 답한 때
                said = pipeline.furniture_words(_plan_space(store), store["candidates"][payload.candidate_id], words, payload.selected_object)
        if said:
            result = {**_direct(store_id, payload, said, step), "ax": "direct"}
            with _lock:
                store["chat_history"].append({"user": payload.message, "intent": result["intent"]})
                _jobs[job_id].update(status="done", result=result)
            return
        # "북쪽·아래" 같은 말은 도면 기준 방향말로 바꿔 A.X 에 넘김
        if store["candidates"] and store["precomputed"] and payload.selected_object and re.fullmatch(
                r"(?:이거|이것|이 가구)?(?:를|을)? ?(?:왼쪽|오른쪽|안쪽|앞|가까운)? ?벽(?:에|으로|쪽으로)? ?(?:딱|바짝)? ?붙여 ?(?:줘|주세요|줄래)?[.!?]*",
                moves.normalize(payload.message)):
            intent, source = {"intent": "modify", "ops": []}, "direct"  # 고른 가구를 벽에: 거리는 앱이 재므로 A.X 없이
        else:
            intent, source = _understand(store, payload.model_copy(update={"message": moves.normalize(payload.message)}))
        snap, notes = None, []
        if store["candidates"] and store["precomputed"]:
            intent, snap = _wall_snap(store_id, payload, intent)
            if snap is None:
                intent = moves.follow_words(payload.message, payload.selected_object, intent)
            if intent.get("intent") == "clarify" and intent.get("field") == "direction":
                intent = {**intent, "question": moves.GUIDE, "options": moves.GUIDE_OPTIONS}
            elif source in ("real", "direct") or snap:
                intent, notes = _screen(store, payload, intent)
        result: dict[str, Any] = {**intent, "ax": source}
        if intent["intent"] == "requirements":
            result.update(_make_layout(store_id, intent, step))
        elif intent["intent"] == "modify" and store["precomputed"] and (source in ("real", "direct") or snap):
            result.update(_modify_real(store_id, payload.candidate_id, intent.get("ops") or [], step))
            result["exec_result"]["notices"] += notes
            result["move_texts"] = moves.snap_texts(snap) if snap else _move_texts(result["exec_result"])
            if snap:  # 벽까지 계산한 값이라 "막혀서" 알림은 뺌
                result["exec_result"]["notices"] = [n for n in result["exec_result"]["notices"] if not n.startswith("막혀서")]
        elif intent["intent"] == "modify" and store["precomputed"]:
            # 가짜 A.X 는 말을 알아듣지 못함: 실제 배치를 가짜로 바꾸지 않음
            cand = store["candidates"][payload.candidate_id]
            result["exec_result"] = {"candidate_id": payload.candidate_id, "applied": [], "failed": [], "changed": {},
                                     "notices": ["A.X 서버가 꺼져 있어서 배치를 바꾸지 않았어요."],
                                     "new_revision": cand["revision"]}
            result["changed_candidates"] = []
        elif intent["intent"] == "modify":
            step("layout")
            with _lock:
                cid = payload.candidate_id
                new, exec_result = plan_mock.modify(store["candidates"][cid], payload.message)
                store["candidates"][cid] = new
            step("acoustic")
            if "음향실패" not in payload.message:  # 시험용: 음향 계산 실패 → 배치는 남고 음향만 낡음 (API 4.2)
                with _lock:
                    store["acoustic"][cid] = copy.deepcopy(new)
            step("checkup")
            with _lock:
                result.update(exec_result=exec_result, changed_candidates=[cid],
                              candidate=_candidate_summary(store, cid))
        with _lock:
            store["chat_history"].append({"user": payload.message, "intent": intent["intent"]})
            _jobs[job_id].update(status="done", result=result)
    except Exception as exc:  # noqa: BLE001
        with _lock:
            _jobs[job_id].update(status="failed", error=f"chat: {exc}")
    finally:
        with _lock:
            _stores[store_id]["chat_job_id"] = None


def _run_recommend_job(job_id: str, store_id: str, delay: float) -> None:
    def step(name: str) -> None:
        _set_step(job_id, name)
        time.sleep(delay)

    try:
        result = {"intent": "requirements", **_make_layout(store_id, {}, step)}
        with _lock:
            _jobs[job_id].update(status="done", result=result)
    except Exception as exc:  # noqa: BLE001
        with _lock:
            _jobs[job_id].update(status="failed", error=f"recommend: {exc}", user_message=pipeline.infeasible_text(exc))
    finally:
        with _lock:
            _stores[store_id]["chat_job_id"] = None


@app.post("/stores/{store_id}/recommend")
def post_recommend(store_id: str) -> dict[str, str]:
    """말 없이 바로 스타일 3안 (좌석 수·손님은 C1 기본값). 만드는 중에 다시 부르면 같은 job_id."""
    with _lock:
        store = _space_ready_store(store_id)
        running = store["chat_job_id"]
        if running is not None:
            if running == store.get("recommend_job_id"):
                return {"job_id": running}
            raise ApiError(409, "busy", "앞의 말을 아직 처리하고 있어요")
        if store["candidates"]:
            raise ApiError(409, "stale", "후보가 이미 있어요")
        job_id = _new_job("layout")
        store["chat_job_id"] = store["recommend_job_id"] = job_id
    _start(_run_recommend_job, job_id, store_id, float(app.state.chat_delay))
    return {"job_id": job_id}


@app.get("/ax")
def get_ax() -> dict[str, str]:
    """지금 말을 알아듣는 쪽: real(llama-server) 또는 mock."""
    try:
        return {"source": "mock" if axlink.client(app.state.ax_mode) is None else "real"}
    except Exception as exc:  # noqa: BLE001
        raise ApiError(500, "module_failed", f"ax: {exc}") from exc


@app.post("/stores/{store_id}/chat")
def post_chat(store_id: str, payload: ChatRequest) -> dict[str, str]:
    """사장님 말 한 번. 바로 job_id 를 주고 단계(PLAN_STEPS)를 /jobs 로 봄 (API 4장)."""
    message = payload.message.strip()
    if not message:
        raise ApiError(422, "bad_input", "message 가 비어 있어요")
    if len(message) > CHAT_MESSAGE_MAX:
        raise ApiError(422, "bad_input", f"message 는 {CHAT_MESSAGE_MAX}자까지예요")
    with _lock:
        store = _space_ready_store(store_id)
        if store["chat_job_id"] is not None:
            raise ApiError(409, "busy", "앞의 말을 아직 처리하고 있어요")
        if store["candidates"]:
            cid = payload.candidate_id
            if cid is None:
                raise ApiError(422, "bad_input", "후보가 있으면 candidate_id 를 보내 주세요")
            cur = _candidate(store, cid)
            # API 4.2 1번: 보던 후보가 그사이 바뀌었으면 A.X 를 부르지 않고 stale
            if (payload.revision, payload.base_version) != (cur["revision"], cur["base_version"]):
                raise ApiError(409, "stale", f"후보 {cid} 가 이미 바뀌었어요 (지금 revision {cur['revision']})")
        job_id = _new_job("llm")
        store["chat_job_id"] = job_id
    _start(_run_chat_job, job_id, store_id, payload.model_copy(update={"message": message}), float(app.state.chat_delay))
    return {"job_id": job_id}


# ---------- 3D 보기 (혁준 viewer 를 그대로 띄움) ----------

SCENE_RE = re.compile(r"app_(s\d+)_(empty|[abc])(?:_\w+)?\.json")
HOME_SCENE_RE = re.compile(r"home_([abc])\.json")  # 12.15 홈 화면 배경: S108 세 스타일을 미리 저장한 장면 (static/home)


@app.get("/view3d/status")
def get_view3d_status() -> dict[str, bool]:
    return {"available": viewer3d.available()}


@app.get("/assets/c1view/{name}", include_in_schema=False)
def get_view3d_scene(name: str) -> dict[str, Any]:
    """viewer 가 읽는 장면: app_<매장>_<empty|a|b|c>[_아무 표시].json, 홈 화면은 home_<a|b|c>.json"""
    home = HOME_SCENE_RE.fullmatch(name)
    if home:
        return json.loads((STATIC_DIR / "home" / f"scene_{home.group(1)}.json").read_text(encoding="utf-8"))
    match = SCENE_RE.fullmatch(name)
    if not match:
        raise ApiError(404, "not_found", "없는 장면이에요")
    store_id, which = match.groups()
    with _lock:
        early = _stores.get(store_id, {}).get("preview_space")
        if which == "empty" and early and not _stores[store_id]["precomputed"]:  # 분석 중: 재질을 찾기 전 빈 매장
            candidate, space = None, copy.deepcopy(early)
        else:
            store = _space_ready_store(store_id)
            if not store["precomputed"]:
                raise ApiError(404, "not_found", "예시 매장은 3D 장면이 없어요")
            candidate = None if which == "empty" else copy.deepcopy(_candidate(store, which))
            space = copy.deepcopy(_plan_space(store))
    try:
        return viewer3d.scene(space, candidate, name[:-5])
    except Exception as exc:  # noqa: BLE001
        raise ApiError(500, "module_failed", f"view3d: {exc}") from exc


@app.get("/api/c1/view", include_in_schema=False)
def get_view3d_styled(scene: str, style: str = "") -> dict[str, Any]:
    """12.14 viewer 가 스타일이 있는 장면을 읽는 주소. 앱은 후보마다 스타일이 하나라 같은 장면을 줌."""
    return get_view3d_scene(f"{scene}.json")


@app.post("/api/c1/move", include_in_schema=False)
def post_view3d_move(body: dict[str, Any]) -> dict[str, Any]:
    """혁준 viewer 의 3D 옮기기가 부르는 주소 (serve.py 와 같은 모양). 앱 매장의 후보를 C1 으로 고침."""
    match = SCENE_RE.fullmatch(f"{body.get('scene')}.json")
    if not match or match.group(2) == "empty":
        return {"error": "빈 공실은 옮길 가구가 없어요."}
    store_id, cid = match.groups()
    try:
        op = {"op": "move", "target": str(body["target"]), "dx": float(body.get("dx", 0)), "dy": float(body.get("dy", 0))}
    except (KeyError, TypeError, ValueError):
        return {"error": "옮길 가구와 거리를 알 수 없어요."}
    with _lock:
        store = _stores.get(store_id)
        if store is None or store["precomputed"] is None or cid not in store["candidates"]:
            return {"error": "이 장면은 옮길 수 없어요."}
        if store["chat_job_id"] is not None:
            return {"error": "앞의 말을 아직 처리하고 있어요."}
        store["chat_job_id"] = _new_job("layout")
    try:
        result = _modify_real(store_id, cid, [op], lambda _name: None)
    except Exception as exc:  # noqa: BLE001
        print(f"3D 옮기기 실패: {exc}")
        return {"error": "옮기지 못했어요."}
    finally:
        with _lock:
            _jobs.pop(store["chat_job_id"], None)
            store["chat_job_id"] = None
    return {**result["exec_result"], "seats": result["candidate"]["seats"], "move_texts": _move_texts(result["exec_result"])}


def _file_or_404(path: Path | None) -> FileResponse:
    if path is None:
        raise ApiError(404, "not_found", "파일이 없어요")
    media = {".js": "text/javascript", ".mjs": "text/javascript", ".html": "text/html", ".glb": "model/gltf-binary"}.get(path.suffix)
    return FileResponse(path, media_type=media, headers={"Cache-Control": "no-cache"})


@app.get("/viewer/{relative:path}", include_in_schema=False)
def get_viewer_file(relative: str) -> FileResponse:
    return _file_or_404(viewer3d.viewer_file(relative) if viewer3d.available() else None)


@app.get("/assets/{relative:path}", include_in_schema=False)
def get_viewer_asset(relative: str) -> FileResponse:
    return _file_or_404(viewer3d.asset_file(relative))


# ---------- 작업 ----------

@app.get("/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    with _lock:
        job = _jobs.get(job_id)
        if job is None:
            raise ApiError(404, "not_found", "작업을 찾을 수 없어요")
        return {**{k: job[k] for k in ("status", "step", "result", "error", "user_message", "progress", "preview")},
                "step_sec": round(time.monotonic() - job["step_at"], 1)}
