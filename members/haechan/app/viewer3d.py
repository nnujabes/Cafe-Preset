"""혁준 3D 보기(members/hyukjun/viewer)를 앱 안에서 띄우기.

- viewer 코드는 고치지 않고 그대로 내줌. 모델·질감은 `CAFEPRESET_VIEWER_DATA`(기본 D:/cafe-preset) 의 assets/
  (비우면 3D 보기를 끔). 그 폴더의 assets 밖(사진·모델 가중치 등)은 내주지 않음
- 장면은 파일로 쓰지 않고 요청받을 때 만듦: 공간 JSON + 후보 → viewer 가 읽는 형식(c1view JSON)
- 사장님이 말로 바꾼 마감·조명: viewer 는 스타일 값(style_presets.json)으로 그려서, 장면에 `app_styles`
  (스타일별로 바꾼 finish·light)를 담고 index.html 에 끼운 작은 스크립트가 그 값을 덮어씀
"""

import copy
import importlib
import json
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
    return path if path and path.suffix in (".html", ".js") else None


def asset_file(relative: str) -> Path | None:
    if relative in REPO_JSON:
        return _under(REPO_ASSETS, relative)
    root = data_dir()
    if root is None or relative.split("/", 1)[0] not in ASSET_SUBDIRS:
        return None
    return _under(root, relative)


def _module(path: Path, name: str) -> Any:
    if str(path) not in sys.path:
        sys.path.append(str(path))
    return importlib.import_module(name)


# viewer 가 스타일 값을 읽어 둔 객체를, 장면을 받을 때마다 그 장면의 app_styles 로 고침 (main.js 보다 먼저 실행)
OVERRIDE_JS = r"""<script>
(() => {
  const original = window.fetch.bind(window);
  let presets = null, base = null, wanted = {};
  const apply = () => {
    if (!presets) return;
    for (const [name, style] of Object.entries(presets.styles)) {
      const w = wanted[name] || {};
      style.finish = { ...base[name].finish, ...(w.finish || {}) };
      style.light = { ...base[name].light, ...(w.light || {}) };
    }
  };
  window.fetch = async (url, options) => {
    const res = await original(url, options);
    const path = String(url);
    if (!res.ok || !(path.endsWith("/style_presets.json") || /\/c1view\/app_[^/]*\.json$/.test(path))) return res;
    const data = await res.json();
    if (path.endsWith("/style_presets.json")) { presets = data; base = structuredClone(data.styles); }
    else wanted = data.app_styles || {};
    apply();
    res.json = async () => data;
    return res;
  };
})();
</script>
"""
TINTED = ("wall_paint", "wall_gypsum", "ceiling_gypsum", "ceiling_exposed")  # 색을 곱해 칠할 수 있는 질감
PAINT = {"wall": "wall_paint", "ceiling": "ceiling_gypsum"}


def index_html() -> str:
    text = (VIEWER_DIR / "index.html").read_text(encoding="utf-8")
    return text.replace("<head>", "<head>" + OVERRIDE_JS, 1)


def _presets() -> dict[str, Any]:
    return json.loads((REPO_ASSETS / "style_presets.json").read_text(encoding="utf-8"))


def style_overrides(finish: dict[str, Any], lighting: dict[str, Any]) -> dict[str, Any]:
    """스타일마다 바꿔 넣을 finish·light. finish = {"floor": {"material"?, "color"?}, …}"""
    out: dict[str, Any] = {}
    brightness, warmth = lighting.get("brightness") or 0, lighting.get("warmth") or 0
    for name, style in _presets()["styles"].items():
        changed: dict[str, Any] = {}
        for surface, user in finish.items():
            base = style["finish"][surface]
            material, color = user.get("material"), user.get("color")
            if material:  # 고른 재질: 스타일 전용 질감·색을 버리고 그 재질 그대로
                new = {"material": material, "color": color}
                tint = bool(color)
            else:  # 색만: 칠할 수 없는 재질(벽돌·목재 등)이면 페인트로 칠한 것으로 보임
                paint = surface in PAINT and base["material"] not in TINTED
                new = {"material": PAINT[surface], "color": color} if paint else {**base, "color": color}
                tint = surface == "floor"
            if tint:
                new["brighten"] = 1  # viewer 는 brighten 이 있으면 어떤 질감에도 색을 곱함
            changed[surface] = new
        entry: dict[str, Any] = {"finish": changed} if changed else {}
        if brightness or warmth:
            light = style["light"]
            scale = 1.35 ** brightness
            entry["light"] = {"kelvin": light["kelvin"] - 600 * warmth,
                              **{k: round(light[k] * scale, 3) for k in ("ambient", "sun", "pendant") if k in light}}
        if entry:
            out[name] = entry
    return out


def _plants(candidate: dict[str, Any]) -> list[dict[str, Any]]:
    """c1_view.to_objects 는 화분을 빼므로 여기서 더함 (viewer 에 화분 모델이 있음)."""
    return [{"id": f["id"], "of": f["id"], "type": "plant", "model": "plant", "center": f["center"], "size": f["size"],
             "rot_z": f.get("rot_z") or 0} for f in candidate["furniture"] if f["type"] == "plant"]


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
    finish = copy.deepcopy(finish or {})
    lighting = space.get("lighting") or {}
    palette = _presets()["colors"]
    for surface, user in finish.items():  # 빈 공실("spec" 보기)은 장면 값을 그대로 씀
        if user.get("color") in palette:
            hex_color = palette[user["color"]].lstrip("#")
            out["colors"] = {**out["colors"], surface: [int(hex_color[i:i + 2], 16) / 255 for i in (0, 2, 4)]}
        if user.get("material"):
            out["materials"][surface] = user["material"]
    if candidate is not None:
        out["objects"] += _plants(shown)
        out["equipment"], _notes = equipment.place(space, candidate)
        out["app_styles"] = style_overrides(finish, lighting)
    return out
