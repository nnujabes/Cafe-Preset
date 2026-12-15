"""받은 가구 원본을 사양표 크기·원점·재질 슬롯에 맞춰 .glb로 내보냄 (CPU, 화면 없음).
쓰기: blender -b --factory-startup -P fit_models.py -- [자리 ...]
  입력  D:/cafe-preset/assets/models/raw/<원본>/*.gltf
  출력  D:/cafe-preset/assets/models/<자리>.glb, previews/<자리>.npz (확인 그림용 점)
규칙 (3D 재료 가이드 1-2절):
  - 단위 m, 박스 w(x)·d(y)·h(z)를 사양표에 맞춤. 원점 = 박스 바닥 가운데, 정면 = -y
  - 테이블은 상판 크기 + 높이 0.72
  - 재질 슬롯: body(바꿔 끼우는 곳), frame(그대로), emissive(빛), glass(유리)
  - 면 수: 의자·스툴 5천, 암체어·펜던트 1만, 나머지 2만 이하. 질감 1K
  - 내보내기 +Y up, Draco
"""
import glob
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

RAW = "D:/cafe-preset/assets/models/raw"
OUT = "D:/cafe-preset/assets/models"
MATS = "D:/cafe-preset/assets/materials"

# 자리: 원본 폴더, 목표 크기 (w, d, h), 재질 이름 -> 역할, 그 밖의 옵션
#  roles 키: 원본 재질 이름 또는 "obj:<물체 이름 앞부분>". 없는 재질은 body
#  face: 등받이를 +y로 돌려 정면을 -y로 (좌석류), rot: 먼저 z축으로 돌릴 각도
#  keep_z: 아래에서 이 높이(원본 m)까지만 남김 (펜던트 전선 자르기), only: 이 이름으로 끝나는 물체만
SPEC = {
    "seat_single_A": dict(src="seat_single_A", size=(0.45, 0.50, 0.80), tris=5000, face=True,
                          roles={"Material_65": "body", "Material_66": "frame", "Material_67": "frame"}),
    "seat_single_B": dict(src="seat_single_B", size=(0.45, 0.50, 0.80), tris=5000, face=True,
                          roles={"material_1": "body", "material": "frame"}),
    "armchair_A": dict(src="armchair_A", size=(0.75, 0.75, 0.80), tris=10000, face=True,
                       roles={"modern_arm_chair_01_pillow": "body", "modern_arm_chair_01_legs": "frame"}),
    "armchair_B": dict(src="armchair_B", size=(0.75, 0.75, 0.80), tris=10000, face=True, roles={}),
    "sofa_A": dict(src="sofa_A", size=(1.50, 0.80, 0.80), tris=20000, face=True, long_x=True, roles={}),
    "sofa_B": dict(src="sofa_B", size=(1.50, 0.80, 0.80), tris=20000, face=True, roles={}),
    "bar_stool_A": dict(src="bar_stool_A", size=(0.40, 0.40, 0.75), tris=5000, roles={}),
    "bar_stool_B": dict(src="bar_stool_B", size=(0.40, 0.40, 0.75), tris=5000, roles={}),
    "table_2_A": dict(src="table_A", size=(0.70, 0.70, 0.72), tris=20000,
                      roles={"obj:defaultMaterial.003": "body"}, default="frame"),
    "table_4_A": dict(src="table_A", size=(1.20, 0.80, 0.72), tris=20000,
                      roles={"obj:defaultMaterial.003": "body"}, default="frame"),
    "table_2_B": dict(src="table_2_B", size=(0.70, 0.70, 0.72), tris=20000,
                      roles={"obj:round_wooden_table_01_bolts": "frame"}),
    "table_4_B": dict(src="table_4_B", size=(1.20, 0.80, 0.72), tris=20000, roles={}),
    "bar_table_A": dict(src="bar_table_A", size=(1.20, 0.50, 1.05), tris=20000,
                        roles={"Table_wood_1": "body", "Old_Steel": "frame"}),
    "shelf_A": dict(src="shelf_A", size=(1.00, 0.35, 1.80), tris=20000, roles={}),
    "shelf_B": dict(src="shelf_B", size=(1.00, 0.35, 1.80), tris=20000,
                    roles={"vintage_cabinet_01_a": "body", "vintage_cabinet_01_b": "frame",
                           "vintage_cabinet_01_glass": "glass"}),
    "pendant_light_A": dict(src="pendant_light_A", size=(0.35, 0.35, 0.40), tris=10000, keep_z=0.45,
                            roles={"hanging_industrial_lamp": "body", "hanging_industrial_lamp_glass": "emissive"}),
    "pendant_light_B": dict(src="pendant_light_B", size=(0.35, 0.35, 0.40), tris=10000, keep_z=0.36,
                            roles={"modern_ceiling_lamp_01_glass": "body", "modern_ceiling_lamp_01": "frame",
                                   "modern_ceiling_globe": "emissive"}),
    "plant": dict(src="plant", size=(0.50, 0.50, 1.20), tris=20000, only="_d",
                  roles={"pachira_aquatica_01_bark": "frame", "pachira_aquatica_01_leaves": "body"}),
}
MAKE = ("bar_table_B", "counter", "showcase")  # 직접 만드는 것


# ---------- 공통 ----------
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def meshes():
    return [o for o in bpy.context.scene.objects if o.type == "MESH"]


def world_verts(objs):
    return np.array([tuple(o.matrix_world @ v.co) for o in objs for v in o.data.vertices])


def join_all():
    objs = meshes()
    for o in bpy.context.scene.objects:
        o.select_set(False)
    # 부모(빈 물체) 변환을 메시에 굳힘
    for o in objs:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = mw
    for o in [o for o in bpy.context.scene.objects if o.type != "MESH"]:
        bpy.data.objects.remove(o)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if len(objs) > 1:
        bpy.ops.object.join()
    return bpy.context.view_layer.objects.active


def tri_count(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


def set_roles(spec):
    """원본 재질을 역할 이름 재질로 바꿈. 물체 이름 규칙은 합치기 전에 적용."""
    roles, default = spec["roles"], spec.get("default", "body")
    by_obj = {k[4:]: v for k, v in roles.items() if k.startswith("obj:")}
    for o in meshes():
        role_o = next((v for k, v in by_obj.items() if o.name.startswith(k)), None)
        for s in o.material_slots:
            m = s.material
            if m is None:
                continue
            role = role_o or roles.get(m.name, default)
            key = f"{role}|{m.name}"
            nm = bpy.data.materials.get(key) or m.copy()
            nm.name = key
            s.material = nm
    # 역할마다 이름: body, body_2 ...
    count = {}
    for m in list(bpy.data.materials):
        if "|" in m.name and m.users:
            role = m.name.split("|")[0]
            count[role] = count.get(role, 0) + 1
            m.name = role if count[role] == 1 else f"{role}_{count[role]}"


def cut_above(o, z):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, z),
                           plane_no=(0, 0, 1), clear_outer=True)
    bm.to_mesh(o.data)
    bm.free()


def face_front(o, spec):
    """좌석류: 높은 부분(등받이)의 무게중심이 +y 쪽이 되게 z축으로 90도 단위 회전."""
    v = world_verts([o])
    if spec.get("long_x"):
        ext = v.max(0) - v.min(0)
        if ext[1] > ext[0]:
            o.data.transform(Matrix.Rotation(math.pi / 2, 4, "Z"))  # ops는 화면 없이 회전을 놓침
            v = world_verts([o])
    if not spec.get("face"):
        return
    zmin, zmax = v[:, 2].min(), v[:, 2].max()
    c = v[:, :2].mean(0)
    hi = v[v[:, 2] > zmin + 0.9 * (zmax - zmin)][:, :2].mean(0) - c
    ang = math.atan2(hi[1], hi[0])  # 등받이 방향
    if spec.get("long_x"):  # 긴 쪽은 x로 둔 채 0도·180도만
        turn = 0.0 if hi[1] >= 0 else math.pi
    else:
        turn = round((math.pi / 2 - ang) / (math.pi / 2)) * (math.pi / 2)
    if abs(turn) > 1e-6:
        o.data.transform(Matrix.Rotation(turn, 4, "Z"))


def fit_box(o, size):
    v = world_verts([o])
    mn, mx = v.min(0), v.max(0)
    ext = mx - mn
    s = [size[i] / ext[i] for i in range(3)]
    o.location = (-(mn[0] + mx[0]) / 2 * s[0], -(mn[1] + mx[1]) / 2 * s[1], -mn[2] * s[2])
    o.scale = s
    bpy.ops.object.transform_apply(location=True, scale=True)


def decimate(o, limit):
    n = tri_count(o)
    if n <= limit:
        return
    mod = o.modifiers.new("dec", "DECIMATE")
    mod.ratio = limit / n * 0.97
    bpy.ops.object.modifier_apply(modifier="dec")


def shrink_images(px=1024):
    for im in bpy.data.images:
        if im.size[0] > px or im.size[1] > px:
            r = px / max(im.size)
            im.scale(max(1, int(im.size[0] * r)), max(1, int(im.size[1] * r)))


def ensure_uv(o):
    if not o.data.uv_layers:
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(island_margin=0.02)
        bpy.ops.object.mode_set(mode="OBJECT")


def export(o, name):
    o.name = name
    o.data.name = name
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(filepath=f"{OUT}/{name}.glb", export_format="GLB", use_selection=True,
                              export_yup=True, export_apply=True, export_image_format="AUTO",
                              export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6)
    # 확인 그림용 점 (z-up, 재질 번호)
    pts, mids = [], []
    for p in o.data.polygons:
        pts.append(tuple(p.center))
        mids.append(p.material_index)
    np.savez_compressed(f"{OUT}/previews/{name}.npz", p=np.array(pts), m=np.array(mids),
                        names=np.array([s.material.name for s in o.material_slots]))


# ---------- 받은 모델 ----------
def fit_downloaded(name, spec, px=1024):
    reset()
    bpy.ops.import_scene.gltf(filepath=glob.glob(f"{RAW}/{spec['src']}/*.gltf")[0])
    if spec.get("only"):
        for o in meshes():
            if not o.name.endswith(spec["only"]):
                bpy.data.objects.remove(o)
    set_roles(spec)
    o = join_all()
    if spec.get("keep_z"):
        zmin = world_verts([o])[:, 2].min()
        cut_above(o, zmin + spec["keep_z"])
    face_front(o, spec)
    fit_box(o, spec["size"])
    decimate(o, spec["tris"])
    ensure_uv(o)
    shrink_images(px)
    export(o, name)
    return tri_count(o)


# ---------- 직접 만드는 것 ----------
def pbr(name, mat_dir, metal=False):
    """materials/<재질>/ 질감으로 원리 BSDF 재질."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    d = f"{MATS}/{mat_dir}"

    def tex(fn, non_color=True):
        if not os.path.exists(f"{d}/{fn}"):
            return None
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(f"{d}/{fn}")
        if non_color:
            n.image.colorspace_settings.name = "Non-Color"
        return n
    c = tex("color.jpg", False)
    if c:
        nt.links.new(c.outputs["Color"], b.inputs["Base Color"])
    r = tex("roughness.jpg")
    if r:
        nt.links.new(r.outputs["Color"], b.inputs["Roughness"])
    nm = tex("normal.jpg")
    if nm:
        nn = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(nm.outputs["Color"], nn.inputs["Color"])
        nt.links.new(nn.outputs["Normal"], b.inputs["Normal"])
    if metal:
        mt = tex("metalness.jpg")
        if mt:
            nt.links.new(mt.outputs["Color"], b.inputs["Metallic"])
        else:
            b.inputs["Metallic"].default_value = 1.0
    return m


def glass_mat():
    m = bpy.data.materials.new("glass")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.9, 0.95, 0.95, 1)
    b.inputs["Roughness"].default_value = 0.05
    b.inputs["Transmission Weight"].default_value = 1.0
    b.inputs["Alpha"].default_value = 0.3
    m.blend_method = "BLEND"
    return m


def box(x0, x1, y0, y1, z0, z1, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
    o = bpy.context.active_object
    o.scale = (x1 - x0, y1 - y0, z1 - z0)
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(mat)
    # 박스마다 m 단위 UV (질감이 늘어나지 않게)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.cube_project(cube_size=1.0, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    return o


def make(name, px=1024):
    reset()
    if name == "bar_table_B":  # 1.20×0.50×1.05, 월넛 상판 + 두꺼운 다리 + 발걸이
        body, frame = pbr("body", "walnut"), pbr("frame", "walnut")
        box(-0.60, 0.60, -0.25, 0.25, 1.00, 1.05, body)
        for sx in (-1, 1):
            for sy in (-1, 1):
                x, y = sx * 0.50, sy * 0.17
                box(x - 0.045, x + 0.045, y - 0.045, y + 0.045, 0.0, 1.00, frame)
        for sy in (-1, 1):
            box(-0.50, 0.50, sy * 0.17 - 0.02, sy * 0.17 + 0.02, 0.28, 0.32, frame)  # 발걸이
        box(-0.55, 0.55, -0.21, 0.21, 0.90, 1.00, frame)  # 상판 밑 테두리
    elif name == "counter":  # 2.40×0.70×1.05, 앞판(body) + 상판(frame), 늘려 써도 되게 단순 상자
        body, frame = pbr("body", "oak"), pbr("frame", "marble")
        box(-1.18, 1.18, -0.33, 0.35, 0.10, 1.01, body)
        box(-1.15, 1.15, -0.30, 0.33, 0.0, 0.10, pbr("frame_2", "metal", metal=True))  # 걸레받이
        box(-1.20, 1.20, -0.35, 0.35, 1.01, 1.05, frame)
    elif name == "showcase":  # 1.20×0.70×1.20, 아래 수납장 + 위 유리 진열장
        body, frame, g = pbr("body", "oak"), pbr("frame", "steel", metal=True), glass_mat()
        box(-0.60, 0.60, -0.35, 0.35, 0.0, 0.80, body)
        box(-0.60, 0.60, -0.35, 0.35, 0.80, 0.83, frame)  # 진열 바닥
        box(-0.58, 0.58, -0.33, 0.33, 0.83, 1.17, g)  # 유리 상자
        for sx in (-1, 1):
            for sy in (-1, 1):
                x, y = sx * 0.585, sy * 0.335
                box(x - 0.015, x + 0.015, y - 0.015, y + 0.015, 0.83, 1.17, frame)  # 모서리 기둥
        box(-0.60, 0.60, -0.35, 0.35, 1.17, 1.20, frame)  # 윗판
    objs = meshes()
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    o = bpy.context.active_object
    # 같은 이름 재질 슬롯 합치기
    bpy.ops.object.material_slot_remove_unused()
    shrink_images(px)
    export(o, name)
    return tri_count(o)


# ---------- 소품 (실제 크기 그대로, 원점·면 수·크기만) ----------
DECOR_RAW = f"{RAW}/decor"


def fit_decor(aid, px=1024, limit=20000):
    reset()
    bpy.ops.import_scene.gltf(filepath=glob.glob(f"{DECOR_RAW}/{aid}/*.gltf")[0])
    o = join_all()
    v = world_verts([o])
    mn, mx = v.min(0), v.max(0)
    o.data.transform(Matrix.Translation((-(mn[0] + mx[0]) / 2, -(mn[1] + mx[1]) / 2, -mn[2])))
    decimate(o, limit)
    shrink_images(px)
    os.makedirs(f"{OUT}/decor", exist_ok=True)
    export(o, f"decor/{aid}")
    return tri_count(o)


if __name__ == "__main__" and "decor" in sys.argv:
    os.makedirs(f"{OUT}/previews/decor", exist_ok=True)
    for aid in sorted(os.listdir(DECOR_RAW)):
        for px in (1024, 512, 256):
            tris = fit_decor(aid, px)
            kb = os.path.getsize(f"{OUT}/decor/{aid}.glb") / 1024
            if kb <= 2048:
                break
        print(f"FIT decor/{aid} tris={tris} kb={kb:.0f}", flush=True)
    sys.exit(0)

if __name__ == "__main__":
    os.makedirs(f"{OUT}/previews", exist_ok=True)
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    names = argv or list(SPEC) + list(MAKE)
    for n in names:
        for px in (1024, 512, 256):  # 2MB 넘으면 질감을 줄여 다시
            tris = make(n, px) if n in MAKE else fit_downloaded(n, SPEC[n], px)
            kb = os.path.getsize(f"{OUT}/{n}.glb") / 1024
            if kb <= 2048:
                break
        print(f"FIT {n} tris={tris} kb={kb:.0f}", flush=True)
