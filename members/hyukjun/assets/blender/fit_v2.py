"""스타일 키트 모델(12.07, 화이트 미니멀·빈티지 인더스트리얼·모던) 맞추기. CPU, 화면 없음.
쓰기: blender -b --factory-startup -P fit_v2.py -- [id ...]
  입력  D:/cafe-preset/assets/models/raw/v2/<원본>/**/*.gltf (출처는 ASSETS.csv)
  출력  D:/cafe-preset/assets/models/v2/<id>.glb, previews/v2/<id>.npz
규칙은 fit_models.py와 같음 (m, 원점 = 바닥 가운데, 정면 -y, +Y up, Draco, 2MB 이하).
  - 원본 재질은 그대로 둠(frame). 보기 페이지는 body만 바꿔 끼우므로 색이 바뀌지 않음
  - size: 박스 (w, d, h)에 맞춤. uni: 비율은 그대로 두고 한 변만 맞춤 ("w" 또는 "h", 값 m)
  - pick: 세트 파일에서 한 덩어리만 남김 (떨어진 조각을 묶은 뒤 size 비율에 가장 가까운 것)
  - keep: 펜던트 전선 자르기. 아래에서 (가로 × keep) 높이까지만 남김
  - face / long_x: fit_models.face_front 와 같음
id: {스타일 글자 w·i·m·a(공통)}_{종류}_{이름}
"""
import glob
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fit_models as F  # noqa: E402

RAW = "D:/cafe-preset/assets/models/raw/v2"
OUT = "D:/cafe-preset/assets/models"

S = dict(tris=8000, face=True)      # 의자류
SOFA = dict(tris=20000, face=True, long_x=True)
P = dict(tris=10000)                # 펜던트
SPEC = {
    # 화이트 미니멀
    "w_chair_scandi": dict(src="scandinavian_design_chair", size=(0.50, 0.52, 0.80), **S),
    "w_chair_boucle": dict(src="modern_boucle_wooden_chair", size=(0.50, 0.55, 0.80), **S),
    "w_chair_japanese": dict(src="japanese_wooden_chair", size=(0.55, 0.52, 0.75), **S),
    "w_armchair_boucle": dict(src="chair_boucle", size=(0.75, 0.72, 0.72), tris=12000, face=True),
    "w_sofa_grey": dict(src="sofa_1__3dx", size=(1.80, 0.85, 0.80), **SOFA),
    "w_sofa_white": dict(src="scandinavian_corner_sofa", size=(2.00, 0.85, 0.75), **SOFA),
    "w_bench_cushion": dict(src="bench_with_cushion_low-poly", size=(1.40, 0.40, 0.45), tris=5000, long_x=True),
    "w_table_tulip": dict(src="saarinen_tulip_marble_table", size=(0.80, 0.80, 0.73), tris=12000),
    "w_table_round_wood": dict(src="bar_table", size=(0.70, 0.70, 0.73), tris=5000),
    "w_table_cloud_low": dict(src="kumo_white_coffee_table", size=(1.00, 0.85, 0.40), tris=8000, long_x=True),
    "w_stool_low": dict(src="stool_white_black_2in1", size=(0.38, 0.38, 0.45), tris=5000, pick=True),
    "w_shelf_tall": dict(src="minimalism_shelf__rack__estante__repisa", size=(0.80, 0.30, 1.90), tris=5000, long_x=True),
    "w_shelf_low": dict(src="minimalism_shelf__rack__estante__repisa_2", size=(1.60, 0.35, 0.62), tris=5000, long_x=True),
    "w_wall_shelf_decor": dict(src="shelf_decorative_set", uni=("w", 1.20), tris=20000, long_x=True),
    "w_pendant_cone": dict(src="pendente_mantra_30467", size=(0.30, 0.30, 0.42), keep=1.4, **P),
    "w_olive_tree": dict(src="simple_stylized_olive_tree", uni=("h", 1.80), tris=20000),
    "w_vase_dried": dict(src="flowers_in_a_vase", uni=("h", 0.55), tris=8000),
    "w_espresso": dict(src="coffee_machine", uni=("w", 0.70), tris=20000, long_x=True),
    # 빈티지 인더스트리얼
    "i_chair_tolix": dict(src="sheet_metal_frame_tolix_style_chairs", size=(0.45, 0.50, 0.85), pick=True, **S),
    "i_stool_tolix": dict(src="industrial_stool", size=(0.40, 0.40, 0.75), tris=5000),
    "i_stool_crank": dict(src="metal_industrial_bar_stool", size=(0.40, 0.40, 0.75), tris=8000),
    "i_armchair_chesterfield": dict(src="armchair_chesterfield", size=(0.90, 0.85, 0.78), pick=True, tris=12000, face=True),
    "i_armchair_old": dict(src="old_armchair", size=(0.75, 0.75, 0.95), tris=12000, face=True),
    "i_sofa_chesterfield": dict(src="vintage_brown_leather_chesterfield_sofa", size=(2.00, 0.90, 0.75), **SOFA),
    "i_table_coffee": dict(src="industrial_coffee_table", size=(1.10, 0.60, 0.42), tris=12000, long_x=True),
    "i_table_4_iron": dict(src="industrial_table", size=(1.40, 0.80, 0.75), tris=8000, long_x=True),
    "i_shelf_cubic": dict(src="modular_cubic_shelf_system", size=(1.20, 0.38, 1.20), tris=20000, long_x=True),
    "i_shelf_wall": dict(src="industrial_modular_wall_shelving", size=(1.20, 0.30, 1.50), tris=20000, long_x=True),
    "i_bookcase": dict(src="open_back_bookcase", size=(1.40, 0.40, 2.10), tris=20000, long_x=True),
    "i_wall_shelf_jars": dict(src="pantry_shelf", uni=("w", 1.40), tris=20000, long_x=True),
    "i_pendant_cage": dict(src="cage_lamp", size=(0.25, 0.25, 0.40), keep=1.6, **P),
    "i_pendant_bulb": dict(src="edison_light_bulb", uni=("h", 0.18), pick=True, **P),
    "i_chalkboard": dict(src="chalkboard_sign_v1", size=(0.60, 0.45, 1.00), pick=True, tris=5000),
    "i_crate": dict(src="military_supply_crate", uni=("w", 0.80), tris=12000, long_x=True),
    "i_bar_cart": dict(src="bar_cart", size=(0.80, 0.45, 0.85), tris=20000, long_x=True),
    "i_espresso": dict(src="la_marzocco", uni=("w", 0.75), tris=20000, long_x=True),
    # 모던
    "m_armchair_lounge": dict(src="lounge_chair_curved_wood_cognac_leather", size=(0.85, 0.85, 0.95), tris=12000, face=True),
    "m_chair_shell": dict(src="dublin_chair", size=(0.50, 0.55, 0.82), pick=True, **S),
    "m_chair_walnut": dict(src="mid-century_modern_chair", size=(0.50, 0.52, 0.78), **S),
    "m_chair_upholstered": dict(src="dining_chair", size=(0.47, 0.55, 0.95), **S),
    "m_chair_leather": dict(src="leather_dining_chair", size=(0.48, 0.55, 0.84), **S),
    "m_sofa_leather": dict(src="sofa_game_ready__2k_pbr", size=(2.00, 0.90, 0.78), **SOFA),
    "m_sofa_charcoal": dict(src="low_poly_modern_sofa_free_model", size=(2.20, 0.95, 0.80), **SOFA),
    "m_booth": dict(src="low_poly_bar_table_and_booths_set", size=(1.40, 0.70, 1.05), pick=True, **SOFA),
    "m_stool_black": dict(src="adjustable_bar_stool", size=(0.42, 0.42, 0.75), tris=8000),
    "m_table_marble_brass": dict(src="round_side_coffee_table_marble_top", size=(0.70, 0.70, 0.73), tris=12000),
    "m_pendant_drum": dict(src="bar_ceiling_light_-_2048px2", size=(0.38, 0.38, 0.30), keep=0.8, **P),
    "m_pendant_line_wood": dict(src="pendente_mantra_30500", size=(1.20, 0.08, 0.10), keep=0.12, long_x=True, **P),
    "m_pendant_line_brass": dict(src="luminaria_mantra_6127", size=(1.20, 0.10, 0.30), long_x=True, **P),
    "m_sideboard_walnut": dict(src="low_mid-century_walnut_sideboard", size=(1.60, 0.45, 0.70), tris=20000, long_x=True),
    "m_sideboard_teak": dict(src="mid_century_teak_sideboard_credenza", size=(1.80, 0.45, 0.75), tris=20000, long_x=True),
    "m_monstera": dict(src="monstera_in_geometric_concrete_pot", uni=("h", 1.30), tris=20000),
    "m_espresso": dict(src="commercial_coffee_machine", uni=("w", 0.80), tris=20000, long_x=True),
    # 공통 장비
    "a_cake_display": dict(src="canarian_cafe_-_cake_display", uni=("w", 1.20), tris=20000, long_x=True),
    "a_fridge_display": dict(src="canarian_cafe_-_refrigerated_display", uni=("h", 1.90), tris=20000),
    "a_grinder": dict(src="canarian_cafe_-_coffee_grinder", uni=("h", 0.50), tris=8000),
    "a_pos": dict(src="canarian_cafe_-cash_register", uni=("w", 0.40), tris=8000, long_x=True),
    "a_cake": dict(src="cheese_cake", uni=("w", 0.22), tris=5000),
}


def pick_one(spec):
    """세트에서 한 덩어리: 겹치는 물체끼리 묶고, 목표 비율(w:d:h)에 가장 가까운 묶음을 남김."""
    F.join_all()
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="LOOSE")
    bpy.ops.object.mode_set(mode="OBJECT")
    objs = F.meshes()
    box = []
    for o in objs:
        v = F.world_verts([o])
        box.append((v.min(0), v.max(0)))
    allv = np.array([b for bb in box for b in bb])
    pad = 0.01 * (allv.max(0) - allv.min(0)).max()
    par = list(range(len(objs)))

    def root(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    order = sorted(range(len(objs)), key=lambda i: box[i][0][0])
    for a_i, a in enumerate(order):  # x로 정렬해서 겹칠 수 있는 것만 비교
        for b in order[a_i + 1:]:
            if box[b][0][0] > box[a][1][0] + pad:
                break
            if all(box[a][0][k] - pad <= box[b][1][k] and box[b][0][k] - pad <= box[a][1][k] for k in (1, 2)):
                par[root(a)] = root(b)
    groups = {}
    for i in range(len(objs)):
        groups.setdefault(root(i), []).append(i)
    want = np.array(spec["size"]) if "size" in spec else None

    def score(ids):
        mn = np.min([box[i][0] for i in ids], 0)
        mx = np.max([box[i][1] for i in ids], 0)
        ext = mx - mn
        if want is None:
            return -ext.prod()  # 비율이 없으면 가장 큰 것
        r = ext / ext[2]
        w = want / want[2]
        # 가로·세로는 돌아가 있을 수 있음
        return min(abs(np.log(r[0] / w[0])) + abs(np.log(r[1] / w[1])),
                   abs(np.log(r[0] / w[1])) + abs(np.log(r[1] / w[0])))
    best = min((g for g in groups.values() if len(g) and sum(len(objs[i].data.vertices) for i in g) > 50), key=score)
    keep = {objs[i].name for i in best}
    for o in objs:
        if o.name not in keep:
            bpy.data.objects.remove(o)


def fit(name, spec, px=1024):
    F.reset()
    bpy.ops.import_scene.gltf(filepath=glob.glob(f"{RAW}/{spec['src']}/**/*.gltf", recursive=True)[0])
    F.set_roles(dict(roles={}, default="frame"))
    if spec.get("pick"):
        pick_one(spec)
    o = F.join_all()
    if spec.get("keep"):
        v = F.world_verts([o])
        w = max(v[:, 0].max() - v[:, 0].min(), v[:, 1].max() - v[:, 1].min())
        F.cut_above(o, v[:, 2].min() + spec["keep"] * w)
    F.face_front(o, spec)
    if "size" in spec:
        F.fit_box(o, spec["size"])
    else:
        v = F.world_verts([o])
        mn, mx = v.min(0), v.max(0)
        k, val = spec["uni"]
        s = val / (mx - mn)[0 if k == "w" else 2]
        o.data.transform(Matrix.Scale(s, 4) @ Matrix.Translation((-(mn[0] + mx[0]) / 2, -(mn[1] + mx[1]) / 2, -mn[2])))
    F.decimate(o, spec.get("tris", 20000))
    F.ensure_uv(o)
    F.shrink_images(px)
    F.export(o, f"v2/{name}")
    v = F.world_verts([o])
    return F.tri_count(o), np.round(v.max(0) - v.min(0), 2)


if __name__ == "__main__":
    os.makedirs(f"{OUT}/v2", exist_ok=True)
    os.makedirs(f"{OUT}/previews/v2", exist_ok=True)
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for n in argv or list(SPEC):
        try:
            for px in (1024, 512, 256):
                tris, ext = fit(n, SPEC[n], px)
                kb = os.path.getsize(f"{OUT}/v2/{n}.glb") / 1024
                if kb <= 2048:
                    break
            print(f"FIT {n} tris={tris} kb={kb:.0f} size={list(ext)}", flush=True)
        except Exception as e:  # 하나가 실패해도 나머지는 계속
            print(f"FAIL {n} {type(e).__name__}: {e}", flush=True)
