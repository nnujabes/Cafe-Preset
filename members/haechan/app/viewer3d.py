"""혁준 3D 보기(members/hyukjun/viewer)를 앱 안에서 띄우기.

- viewer 코드는 고치지 않고 그대로 내줌. 모델·질감은 `CAFEPRESET_VIEWER_DATA`(기본 D:/cafe-preset) 의 assets/
  (비우면 3D 보기를 끔). 그 폴더의 assets 밖(사진·모델 가중치 등)은 내주지 않음
- 장면은 파일로 쓰지 않고 요청받을 때 만듦: 공간 JSON + 후보 → viewer 가 읽는 형식(c1view JSON)
- 사장님이 말로 바꾼 마감·조명: 혁준 viewer 가 읽는 `finish_overrides`·`c1_lighting` 을 장면에 담음
"""

import copy
import importlib
import os
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
VIEWER_DIR = REPO_ROOT / "members" / "hyukjun" / "viewer"
REPO_ASSETS = REPO_ROOT / "members" / "hyukjun" / "assets"
REPO_JSON = ("style_presets.json", "materials_map.json")  # 기준은 저장소 (viewer serve.py 와 같음)
DEFAULT_DATA = "D:/cafe-preset"
ASSET_SUBDIRS = ("models", "materials", "textures")
FIXED_TYPES = ("counter", "showcase")
# 3D 보기에만 쓰는 값 (c1_view.VIEW_ONLY 와 같음)
COLORS = {"wall": [0.85, 0.82, 0.76], "floor": [0.62, 0.64, 0.66], "ceiling": [0.9, 0.9, 0.9]}
LIGHTS = {"kind": "downlight", "kelvin": 4000, "scale": 0.55, "sky": "day"}


def data_dir() -> Path | None:
    value = os.environ.get("CAFEPRESET_VIEWER_DATA", DEFAULT_DATA)
    if not value:
        return None
    path = Path(value) / "assets"
    return path if (path / "models").is_dir() else None


def available() -> bool:
    return data_dir() is not None and (VIEWER_DIR / "index.html").is_file()


def _under(root: Path, relative: str) -> Path | None:
    """root 아래 파일만 (밖으로 나가는 경로는 None)."""
    path = (root / relative).resolve()
    return path if path.is_relative_to(root.resolve()) and path.is_file() else None


def viewer_file(relative: str) -> Path | None:
    path = _under(VIEWER_DIR, relative or "index.html")
    return path if path and path.suffix in (".html", ".js", ".mjs") else None


def asset_file(relative: str) -> Path | None:
    if relative in REPO_JSON:
        return _under(REPO_ASSETS, relative)
    root = data_dir()
    if root is None or relative.split("/", 1)[0] not in ASSET_SUBDIRS:
        return None
    return _under(root, relative)


def model_exists(model: str) -> bool:
    """가구 모델 파일이 이 PC 에 있는지 (없는 것을 그리라고 하면 viewer 가 장면 전체를 못 그림)."""
    root = data_dir()
    return root is None or (root / "models" / "v3" / f"{model}.glb").is_file()


def _module(path: Path, name: str) -> Any:
    if str(path) not in sys.path:
        sys.path.append(str(path))
    return importlib.import_module(name)


def scene(space: dict[str, Any], candidate: dict[str, Any] | None, scene_id: str,
          finish: dict[str, Any] | None = None) -> dict[str, Any]:
    """공간 JSON + 후보(없으면 빈 공실) → viewer 장면."""
    c1_view = _module(VIEWER_DIR, "c1_view")
    equipment = _module(REPO_ROOT / "members" / "hyukjun" / "c1", "equipment")
    zones = _module(REPO_ROOT / "members" / "hyukjun" / "c1", "zones")

    room = space["room"]
    xs = [p[0] for p in room["polygon"]]
    ys = [p[1] for p in room["polygon"]]
    height = room["ceiling_h"]
    surfaces = space.get("surfaces") or {}
    wall_materials = [w.get("material") for w in space["walls"] if w.get("material") not in (None, "other", "wall_glass")]
    wall = max(set(wall_materials), key=wall_materials.count) if wall_materials else "wall_paint"

    def material(value: str | None, default: str) -> str:
        return default if value in (None, "other") else value

    if candidate is None:  # 빈 공실: 고정 물체만
        furniture = [{**o, "seats": 0} for o in space.get("objects", []) if o["type"] in FIXED_TYPES]
        shown = {"candidate_id": "empty", "style": "white_minimal", "furniture": furniture}
    else:
        shown = {**candidate, "furniture": [{"top_size": None, **f} for f in candidate["furniture"]]}

    out: dict[str, Any] = {
        "store_id": scene_id,
        "seed": 0,
        "version": "v2",
        "plan": "rect" if len(room["polygon"]) == 4 else "L",
        "room": {"w": round(max(xs) - min(xs), 2), "d": round(max(ys) - min(ys), 2), "h": height, "polygon": room["polygon"]},
        "materials": {"floor": material(surfaces.get("floor"), "floor_concrete"), "wall": wall,
                      "ceiling": material(surfaces.get("ceiling"), "ceiling_gypsum")},
        "colors": COLORS,
        "walls": [{"id": w["id"], "p1": w["p1"], "p2": w["p2"], "h": w.get("h") or height,
                   "thickness": w.get("thickness") or 0.1, "neighbor": w.get("neighbor") or "unit"} for w in space["walls"]],
        "openings": [{"sill": 0.0, **o} for o in space.get("openings", [])],
        "columns": [{**c, "h": c.get("h") or height} for c in space.get("columns", [])],
        "objects": c1_view.to_objects(shown, zones.room_poly(space)),
        "partitions": shown.get("partitions") or [],
        "equipment": [],
        "fixtures": [f for f in space.get("fixtures", []) if f.get("pos")],
        "lights": LIGHTS,
        "c1": {"candidate": shown["candidate_id"], "style": shown["style"]},  # 있으면 소품 없이 그림
    }
    # 형식: {"floor": {"material"?, "color"?}, "wall": …, "ceiling": …} (스타일 값보다 우선)
    out["finish_overrides"] = copy.deepcopy(finish or {})
    out["c1_lighting"] = copy.deepcopy(space.get("lighting") or {})
    if candidate is not None:
        out["equipment"], _notes = equipment.place(space, candidate)
    return out
