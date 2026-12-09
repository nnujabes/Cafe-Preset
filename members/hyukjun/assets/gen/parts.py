"""GPT 이미지 가구를 Blender로 짜는 부품 (12.09). CPU, 화면 없음.
좌표: m, z 위, 원점 = 바닥 가운데, 앞 = -y (의자 등받이는 +y). 출력은 build.py가 glb로.
재질은 우리 CC0 질감(D:/cafe-preset/gen/tex, make_tex.py) 또는 단색 값(FLAT)."""
import json
import math
import os

import bmesh
import bpy
from mathutils import Vector

TEX = "D:/cafe-preset/gen/tex"
# 단색: rgb(0–255), metallic, roughness, 기타
FLAT = {
    "white_steel": ((238, 238, 234), 0.3, 0.42, {}),
    "black_steel": ((24, 24, 26), 0.55, 0.5, {}),
    "white_enamel": ((242, 241, 236), 0.0, 0.3, {}),
    "white_lacquer": ((240, 239, 235), 0.0, 0.35, {}),
    "cream": ((234, 228, 214), 0.0, 0.55, {}),
    "leather_black": ((30, 29, 28), 0.0, 0.42, {}),
    "plinth_black": ((16, 16, 17), 0.0, 0.6, {}),
    "rubber": ((20, 20, 20), 0.0, 0.8, {}),
    "chrome": ((232, 232, 232), 1.0, 0.08, {}),
    "screen": ((12, 14, 16), 0.0, 0.08, {}),
    "beans": ((58, 34, 20), 0.0, 0.6, {}),
    "glass": ((245, 248, 248), 0.0, 0.04, {"transmission": 1.0}),
    "glass_opal": ((250, 250, 247), 0.0, 0.25, {"emit": 0.25}),
    "bulb": ((255, 196, 120), 0.0, 0.2, {"emit": 3.0}),
    "fridge_light": ((235, 240, 245), 0.0, 0.5, {"emit": 0.6}),
    "red": ((150, 30, 28), 0.0, 0.4, {}),
}
METAL = {"steel", "galvanized", "iron", "brass", "chrome"}
_mats = {}


def lin(c):
    c = c / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def mat(name):
    if name in _mats:
        return _mats[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    if name in FLAT:
        rgb, metal, rough, ex = FLAT[name]
        b.inputs["Base Color"].default_value = (*[lin(v) for v in rgb], 1)
        b.inputs["Metallic"].default_value = metal
        b.inputs["Roughness"].default_value = rough
        if ex.get("transmission"):
            b.inputs["Transmission Weight"].default_value = ex["transmission"]
        if ex.get("emit"):
            b.inputs["Emission Color"].default_value = (*[lin(v) for v in rgb], 1)
            b.inputs["Emission Strength"].default_value = ex["emit"]
    else:
        d = f"{TEX}/{name}"

        def img(f, color):
            n = nt.nodes.new("ShaderNodeTexImage")
            n.image = bpy.data.images.load(f"{d}/{f}.jpg", check_existing=True)
            if not color:
                n.image.colorspace_settings.name = "Non-Color"
            return n
        c = img("color", True)
        nt.links.new(c.outputs["Color"], b.inputs["Base Color"])
        if os.path.exists(f"{d}/roughness.jpg"):
            r = img("roughness", False)
            nt.links.new(r.outputs["Color"], b.inputs["Roughness"])
        if os.path.exists(f"{d}/normal.jpg"):
            n = img("normal", False)
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nt.links.new(n.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
        if os.path.exists(f"{d}/opacity.jpg"):
            o = img("opacity", False)
            nt.links.new(o.outputs["Color"], b.inputs["Alpha"])
            m.blend_method = "CLIP"
        b.inputs["Metallic"].default_value = 1.0 if name in METAL else 0.0
    _mats[name] = m
    return m


def rep_of(name):
    p = f"{TEX}/{name}/tex.json"
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8")).get("repeat_per_m") or 1.0
    return 1.0


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _mats.clear()


def _set(o, m):
    o.data.materials.clear()
    o.data.materials.append(mat(m))
    o["m"] = m
    return o


def _bevel(o, w, seg=2):
    if w > 0:
        b = o.modifiers.new("b", "BEVEL")
        b.width = w
        b.segments = seg
        b.limit_method = "ANGLE"
    return o


def box(c, s, m, bev=0.004, seg=2, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=c, rotation=rot)
    o = bpy.context.active_object
    o.scale = s
    bpy.ops.object.transform_apply(scale=True)
    return _bevel(_set(o, m), min(bev, min(s) / 2 - 1e-4), seg)


def cushion(c, s, m, r=None, seg=4):
    """부드러운 방석: 큰 모깎기."""
    r = r if r is not None else min(s) * 0.35
    return box(c, s, m, r, seg)


def cyl(c, r, h, m, r2=None, seg=32, bev=0.0):
    """c = 바닥 가운데 (x, y, z0)."""
    bpy.ops.mesh.primitive_cone_add(vertices=seg, radius1=r, radius2=r if r2 is None else r2, depth=h,
                                    location=(c[0], c[1], c[2] + h / 2))
    return _bevel(_set(bpy.context.active_object, m), bev, 2)


def rod(p0, p1, r, m, r1=None, seg=14, sq=False):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    if sq:
        bpy.ops.mesh.primitive_cube_add(size=1, location=(p0 + p1) / 2)
        o = bpy.context.active_object
        o.scale = (2 * r, 2 * r, d.length)
    else:
        bpy.ops.mesh.primitive_cone_add(vertices=seg, radius1=r, radius2=r if r1 is None else r1, depth=d.length,
                                        location=(p0 + p1) / 2)
        o = bpy.context.active_object
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    _set(o, m)
    return _bevel(o, min(0.002, r * 0.2), 1) if sq else o


def tube(pts, r, m, closed=False, smooth=True, res=10):
    cu = bpy.data.curves.new("t", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = r
    cu.bevel_resolution = 3
    cu.resolution_u = res
    cu.use_fill_caps = True
    if smooth:
        sp = cu.splines.new("BEZIER")
        sp.bezier_points.add(len(pts) - 1)
        for bp, p in zip(sp.bezier_points, pts):
            bp.co = p
            bp.handle_left_type = bp.handle_right_type = "AUTO"
    else:
        sp = cu.splines.new("POLY")
        sp.points.add(len(pts) - 1)
        for q, p in zip(sp.points, pts):
            q.co = (*p, 1)
    sp.use_cyclic_u = closed
    o = bpy.data.objects.new("t", cu)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(mat(m))
    o["m"] = m
    return o


def ring(c, R, r, m):
    bpy.ops.mesh.primitive_torus_add(major_radius=R, minor_radius=r, location=c, major_segments=48, minor_segments=10)
    return _set(bpy.context.active_object, m)


def lathe(prof, m, c=(0, 0, 0), seg=48, smooth=True):
    """prof = [(r, z), ...] 위·아래 끝 r=0 이면 닫힘. z는 c[2]부터."""
    me = bpy.data.meshes.new("l")
    bm = bmesh.new()
    rings = []
    for r, z in prof:
        if r < 1e-6:
            rings.append([bm.verts.new((c[0], c[1], c[2] + z))])
        else:
            rings.append([bm.verts.new((c[0] + r * math.cos(2 * math.pi * k / seg), c[1] + r * math.sin(2 * math.pi * k / seg),
                                        c[2] + z)) for k in range(seg)])
    for a, b in zip(rings, rings[1:]):
        for k in range(seg):
            k2 = (k + 1) % seg
            if len(a) == 1 and len(b) == 1:
                continue
            if len(a) == 1:
                bm.faces.new((a[0], b[k2], b[k]))
            elif len(b) == 1:
                bm.faces.new((a[k], a[k2], b[0]))
            else:
                bm.faces.new((a[k], a[k2], b[k2], b[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new("l", me)
    bpy.context.collection.objects.link(o)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    return _set(o, m)


def arc(c, R, t, z0, h, m, a0, a1, hfun=None, n=40, bev=None):
    """원호 벽 (둥근 등받이·통 의자 몸통). 각도 a0→a1 (도, 0 = +x, 90 = +y 뒤). hfun(a도) → 높이."""
    me = bpy.data.meshes.new("a")
    bm = bmesh.new()
    cols = []
    for k in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * k / n)
        hh = hfun(math.degrees(a)) if hfun else h
        ca, sa = math.cos(a), math.sin(a)
        ri, ro = R - t / 2, R + t / 2
        cols.append([bm.verts.new((c[0] + ri * ca, c[1] + ri * sa, z0)), bm.verts.new((c[0] + ro * ca, c[1] + ro * sa, z0)),
                     bm.verts.new((c[0] + ro * ca, c[1] + ro * sa, z0 + hh)), bm.verts.new((c[0] + ri * ca, c[1] + ri * sa, z0 + hh))])
    for a, b in zip(cols, cols[1:]):
        for i in range(4):
            j = (i + 1) % 4
            bm.faces.new((a[i], b[i], b[j], a[j]))
    bm.faces.new(cols[0][::-1])
    bm.faces.new(cols[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new("a", me)
    bpy.context.collection.objects.link(o)
    _set(o, m)
    return _bevel(o, t * 0.4 if bev is None else bev, 3)


def sphere(c, r, m, sz=1.0):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=c, segments=16, ring_count=8)
    o = bpy.context.active_object
    o.scale = (1, 1, sz)
    bpy.ops.object.transform_apply(scale=True)
    return _set(o, m)


# ---------- 마무리 ----------
def _boxuv(o):
    me = o.data
    if not me.uv_layers:
        me.uv_layers.new(name="UV")
    uv = me.uv_layers[0].data
    rep = {}
    for i, s in enumerate(o.material_slots):
        rep[i] = rep_of(s.material.name) if s.material else 1.0
    for p in me.polygons:
        n = p.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        k = rep.get(p.material_index, 1.0)
        for li in p.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            if ax == 0:
                u, w = v.y, v.z
            elif ax == 1:
                u, w = v.x, v.z
            else:
                u, w = v.y, v.x  # 윗면: 나뭇결이 x(긴 쪽)를 따라
            uv[li].uv = (u * k, w * k)


def finish(name, out, front_flip=False):
    """모두 메시로 바꾸고 합침 → 바닥 가운데 원점 → 상자 UV → glb."""
    bpy.ops.object.select_all(action="SELECT")
    bpy.context.view_layer.objects.active = bpy.context.selected_objects[0]
    bpy.ops.object.convert(target="MESH")
    bpy.ops.object.join()
    o = bpy.context.active_object
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    vs = [v.co for v in o.data.vertices]
    mn = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
    mx = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
    off = Vector(((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z))
    for v in o.data.vertices:
        v.co -= off
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=1e-5)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(32))
    _boxuv(o)
    o.name = o.data.name = name
    tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
    os.makedirs(out, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=f"{out}/{name}.glb", export_format="GLB", use_selection=True, export_yup=True,
                              export_apply=True, export_image_format="AUTO",
                              export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6)
    return o, tris, tuple(round(x, 3) for x in (mx - mn))
