"""설계도(spec JSON) → Blender 장면 → 걷는 영상(EEVEE, mp4)

사용: blender -b --factory-startup -P build_scene.py -- <spec.json> <out.mp4> [--frames N] [--blend out.blend]
모든 메시는 월드 좌표로 만들고 물체 원점은 (0,0,0) → 재질의 Object 좌표 = 미터
"""
import json
import math
import sys
import time

import bmesh
import bpy
from mathutils import Euler, Vector

argv = sys.argv[sys.argv.index("--") + 1:]
SPEC, OUT = argv[0], argv[1]
MAXF = int(argv[argv.index("--frames") + 1]) if "--frames" in argv else None
BLEND = argv[argv.index("--blend") + 1] if "--blend" in argv else None
TEX_DIR = argv[argv.index("--textures") + 1] if "--textures" in argv else None  # v1.2: 실제 사진 질감(CC0 PBR) 폴더
TEX_RATIO = float(argv[argv.index("--tex-ratio") + 1]) if "--tex-ratio" in argv else 1.0  # 질감을 쓸 장면 비율 (장면마다 seed로 정함)
spec = json.load(open(SPEC, encoding="utf-8"))
W, D, H = spec["room"]["w"], spec["room"]["d"], spec["room"]["h"]
T = spec["walls"][0]["thickness"]
import random
R = random.Random(spec["seed"])
V2 = spec.get("version") == "v2"  # v2: 다각형 평면(ㄱ자), 모서리 상가, 벽 기둥
POLY = spec["room"].get("polygon") or [[0, 0], [W, 0], [W, D], [0, D]]


def in_poly(x, y, margin=0.0):
    """점이 평면 다각형 안이고 벽에서 margin 이상인지"""
    inside = False
    n = len(POLY)
    for i in range(n):
        (x1, y1), (x2, y2) = POLY[i], POLY[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
        if margin:
            ax, ay, bx, by = x2 - x1, y2 - y1, x - x1, y - y1
            t = max(0.0, min(1.0, (ax * bx + ay * by) / (ax * ax + ay * ay)))
            if math.hypot(bx - ax * t, by - ay * t) < margin:
                return False
    return inside


def offset_poly(poly, d):
    """직교 다각형(반시계)을 바깥으로 d 만큼 (변마다 평행 이동 후 이웃 변과 교점)"""
    n = len(poly)
    lines = []
    for i in range(n):
        (ax, ay), (bx, by) = poly[i], poly[(i + 1) % n]
        L = math.hypot(bx - ax, by - ay)
        ux, uy = (bx - ax) / L, (by - ay) / L
        lines.append((ax + uy * d, ay - ux * d, ux, uy))
    out = []
    for i in range(n):
        px, py, ux, uy = lines[i - 1]
        qx, qy, vx, vy = lines[i]
        det = -ux * vy + uy * vx
        s = (-(qx - px) * vy + (qy - py) * vx) / det
        out.append((px + s * ux, py + s * uy))
    return out


def ymax_at(x):
    """x 에서 다각형 안쪽의 y 범위 끝 (ㄱ자 덕트 길이)"""
    ys = [y1 for (x1, y1), (x2, y2) in zip(POLY, POLY[1:] + POLY[:1]) if y1 == y2 and min(x1, x2) < x < max(x1, x2)]
    return max(ys) if ys else D

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
col = bpy.data.collections.new("store")
scene.collection.children.link(col)


# ---------- 재질
def add_detail(nt, bsdf, base):
    """v1: 표면에 얼룩·결 (큰 얼룩 + 잔 결 + 요철). 무늬 없는 흰 벽이면 복원이 위치를 놓쳐서"""
    link = next((l for l in nt.links if l.to_socket == bsdf.inputs["Base Color"]), None)
    if link:
        src = link.from_socket
        nt.links.remove(link)
    else:
        rgb = nt.nodes.new("ShaderNodeRGB")
        rgb.outputs[0].default_value = (*base, 1)
        src = rgb.outputs[0]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    for scale, lo, detail in ((1.5, 0.80, 6.0), (35.0, 0.86, 3.0)):
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = scale
        nz.inputs["Detail"].default_value = detail
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.3
        ramp.color_ramp.elements[0].color = (lo, lo, lo, 1)
        ramp.color_ramp.elements[1].position = 0.7
        ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
        nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = 1.0
        nt.links.new(src, mix.inputs[6])
        nt.links.new(ramp.outputs["Color"], mix.inputs[7])
        src = mix.outputs[2]
    nt.links.new(src, bsdf.inputs["Base Color"])
    bz = nt.nodes.new("ShaderNodeTexNoise")
    bz.inputs["Scale"].default_value = 60.0
    nt.links.new(tc.outputs["Object"], bz.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.15
    nt.links.new(bz.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])


def node_mat(name, base, rough=0.6, metal=0.0, pattern=None, scale=(1, 1), mortar=(0.3, 0.3, 0.3), axis="xy",
             transmission=0.0, emission=None, detail=False):
    m = _node_mat(name, base, rough, metal, pattern, scale, mortar, axis, transmission, emission)
    if detail:
        add_detail(m.node_tree, m.node_tree.nodes["Principled BSDF"], base)
    return m


def _node_mat(name, base, rough, metal, pattern, scale, mortar, axis, transmission, emission):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if transmission:
        bsdf.inputs["Transmission Weight"].default_value = transmission
        bsdf.inputs["IOR"].default_value = 1.45
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1)
        bsdf.inputs["Emission Strength"].default_value = 3.0
    if pattern is None:
        bsdf.inputs["Base Color"].default_value = (*base, 1)
        return m
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    a, b = {"xy": (0, 1), "xz": (0, 2), "yz": (1, 2)}[axis]
    nt.links.new(sep.outputs[a], comb.inputs[0])
    nt.links.new(sep.outputs[b], comb.inputs[1])
    if pattern in ("brick", "tile", "plank"):
        br = nt.nodes.new("ShaderNodeTexBrick")
        br.inputs["Scale"].default_value = 1.0
        br.inputs["Brick Width"].default_value = scale[0]
        br.inputs["Row Height"].default_value = scale[1]
        br.inputs["Mortar Size"].default_value = 0.01 if pattern != "brick" else 0.012
        br.offset = 0.5 if pattern != "tile" else 0.0
        c1 = [min(1, x * 1.08) for x in base]
        c2 = [x * 0.88 for x in base]
        br.inputs["Color1"].default_value = (*c1, 1)
        br.inputs["Color2"].default_value = (*c2, 1)
        br.inputs["Mortar"].default_value = (*mortar, 1)
        nt.links.new(comb.outputs[0], br.inputs["Vector"])
        nt.links.new(br.outputs["Color"], bsdf.inputs["Base Color"])
    else:  # noise (콘크리트)
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 3.0
        nz.inputs["Detail"].default_value = 8.0
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (*[x * 0.7 for x in base], 1)
        ramp.color_ramp.elements[1].color = (*base, 1)
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return m


# v1.2 실제 사진 질감 (ambientCG CC0, 1K). 재질 ID → (질감 묶음, 한 장이 덮는 크기 m, 색 입히기)
TEX_SETS = {"paint": ("Plaster", "PaintedPlaster"), "brick": ("Bricks",), "tile": ("Tiles",), "woodwall": ("Planks",),
            "woodfloor": ("WoodFloor",), "concrete": ("Concrete",), "ceiling": ("OfficeCeiling",)}
# 이름을 정해 고르는 묶음 (12.03 해찬 리뷰): 데코타일 = 체크·석재무늬 비닐 타일, 석고 = 마감 안 한 석고보드
TEX_ONLY = {"deco": ("Tiles012", "Tiles013", "Tiles016", "Terrazzo004", "Terrazzo005", "Marble012"), "gypsum": ("Paper001",)}
TEX_OF = {"wall_paint": ("paint", 2.0, True), "wall_gypsum": ("gypsum", 1.0, "board"), "wall_brick": ("brick", 1.2, False),
          "wall_tile": ("tile", 1.0, False), "wall_wood": ("woodwall", 2.0, False), "floor_tile": ("tile", 1.2, False),
          "floor_wood": ("woodfloor", 2.0, False), "floor_decotile": ("deco", 1.8, False),
          "floor_concrete": ("concrete", 2.5, False), "ceiling_exposed": ("concrete", 2.5, True),
          "ceiling_gypsum": ("paint", 2.0, True), "ceiling_tex": ("ceiling", 1.2, False), "ceiling_wood": ("woodwall", 2.0, False)}
RT = random.Random(spec["seed"] * 13 + 7)
TEX_PICK = {}  # 질감 고르기는 따로 (다른 무작위 값은 v1.1과 같게)


# 카페에 어울리지 않는 질감 (12.03 눈으로 고름): 낡고 벗겨진 회벽, 석재 블록, 구멍 벽돌, 아스팔트 등
TEX_EXCLUDE = {"PaintedPlaster006", "PaintedPlaster016", "Plaster007", "Bricks063", "Bricks066", "Bricks075A", "Bricks076A",
               "Bricks078", "Bricks084", "Bricks088", "Bricks106A", "Bricks107A", "Bricks108A", "Bricks109A", "Bricks110A",
               "Concrete045", "Concrete046", "Concrete049", "OfficeCeiling004", "Planks039"}


def tex_files(group):
    import os
    have = [d for d in os.listdir(TEX_DIR) if os.path.isdir(os.path.join(TEX_DIR, d))]
    if group in TEX_ONLY:
        return sorted(d for d in have if d in TEX_ONLY[group])
    named = {d for v in TEX_ONLY.values() for d in v}  # 이름으로 쓰는 것은 접두어 묶음에서 뺌 (Tiles012 등)
    return sorted(d for d in have if d.startswith(TEX_SETS[group]) and d not in TEX_EXCLUDE and d not in named)


def tex_mat(kind, color, axis):
    """사진 질감 재질: 색·거칠기·법선 지도, Object 좌표(미터)를 벽 방향 평면으로 투영. 페인트류는 팔레트 색을 곱함."""
    import os
    group, size, tint = TEX_OF[kind]
    if kind not in TEX_PICK:  # 한 장면 안에서 같은 재질은 같은 질감 (벽마다 다른 벽돌이 되지 않게)
        TEX_PICK[kind] = RT.choice(tex_files(group))
    tid = TEX_PICK[kind]
    base = os.path.join(TEX_DIR, tid, f"{tid}_1K-JPG")
    m = bpy.data.materials.new(f"{kind}_{tid}")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / size, 1 / size, 1 / size)
    mp.inputs["Location"].default_value = (RT.random(), RT.random(), RT.random())
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    def img(suffix, noncolor):
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(f"{base}_{suffix}.jpg", check_existing=True)
        t.projection = "BOX"
        t.projection_blend = 0.15
        if noncolor:
            t.image.colorspace_settings.name = "Non-Color"
        nt.links.new(mp.outputs[0], t.inputs["Vector"])
        return t
    col_t = img("Color", False)
    src = col_t.outputs["Color"]
    hs = nt.nodes.new("ShaderNodeHueSaturation")
    nt.links.new(src, hs.inputs["Color"])
    if tint == "board":  # 마감 안 한 석고보드: 회백색 종이 면 + 1.2m 간격 세로 이음매·2.4m 높이 가로 이음매(흰 퍼티)
        hs.inputs["Saturation"].default_value = 0.0
        g = RT.uniform(0.70, 0.80)
        board = nt.nodes.new("ShaderNodeMix")
        board.data_type = "RGBA"
        board.blend_type = "MULTIPLY"
        board.inputs[0].default_value = 1.0
        nt.links.new(hs.outputs["Color"], board.inputs[6])
        board.inputs[7].default_value = (g, g * RT.uniform(0.98, 1.0), g * RT.uniform(0.96, 0.99), 1)
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Object"], sep.inputs[0])
        def band(coord, period, half, off):  # 이음매 가까이면 1
            a = nt.nodes.new("ShaderNodeMath"); a.operation = "ADD"; a.inputs[1].default_value = off
            nt.links.new(coord, a.inputs[0])
            w = nt.nodes.new("ShaderNodeMath"); w.operation = "PINGPONG"; w.inputs[1].default_value = period / 2
            nt.links.new(a.outputs[0], w.inputs[0])  # 0 = 이음매, period/2 = 판 가운데
            c = nt.nodes.new("ShaderNodeMath"); c.operation = "LESS_THAN"; c.inputs[1].default_value = half
            nt.links.new(w.outputs[0], c.inputs[0])
            return c.outputs[0]
        u = sep.outputs["X" if axis == "xz" else "Y"]
        vb = band(u, 1.2, 0.06, RT.uniform(0, 1.2))
        hb = band(sep.outputs["Z"], 2.4, 0.05, 0.0)
        mx = nt.nodes.new("ShaderNodeMath"); mx.operation = "MAXIMUM"
        nt.links.new(vb, mx.inputs[0]); nt.links.new(hb, mx.inputs[1])
        putty = nt.nodes.new("ShaderNodeMix")
        putty.data_type = "RGBA"
        pf = nt.nodes.new("ShaderNodeMath"); pf.operation = "MULTIPLY"; pf.inputs[1].default_value = 0.75
        nt.links.new(mx.outputs[0], pf.inputs[0]); nt.links.new(pf.outputs[0], putty.inputs[0])
        nt.links.new(board.outputs[2], putty.inputs[6])
        putty.inputs[7].default_value = (0.86, 0.86, 0.84, 1)
        src = putty.outputs[2]
    elif tint:  # 회색으로 바꾼 뒤 팔레트 색을 곱함 (페인트·석고·노출 천장)
        hs.inputs["Saturation"].default_value = 0.0
        hs.inputs["Value"].default_value = 1.35
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = 1.0
        nt.links.new(hs.outputs["Color"], mix.inputs[6])
        mix.inputs[7].default_value = (*color, 1)
        src = mix.outputs[2]
    else:  # 원래 색에 약간의 변화
        hs.inputs["Hue"].default_value = 0.5 + RT.uniform(-0.02, 0.02)
        hs.inputs["Value"].default_value = RT.uniform(0.85, 1.15)
        src = hs.outputs["Color"]
    # 큰 얼룩 (조명·오염 같은 넓은 밝기 변화)
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 1.2
    nz.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.85, 0.85, 0.85, 1)
    nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    mix2 = nt.nodes.new("ShaderNodeMix")
    mix2.data_type = "RGBA"
    mix2.blend_type = "MULTIPLY"
    mix2.inputs[0].default_value = 1.0
    nt.links.new(src, mix2.inputs[6])
    nt.links.new(ramp.outputs["Color"], mix2.inputs[7])
    nt.links.new(mix2.outputs[2], bsdf.inputs["Base Color"])
    rough_t = img("Roughness", True)
    nt.links.new(rough_t.outputs["Color"], bsdf.inputs["Roughness"])
    nrm_t = img("NormalGL", True)
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 1.0
    nt.links.new(nrm_t.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def surface_mat(kind, color, axis):
    m = _surface_mat_proc(kind, color, axis)  # 무작위 값 쓰는 순서를 v1.1과 같게 하려고 항상 먼저 만듦
    if TEX_DIR and kind in TEX_OF:
        return tex_mat(kind, color, axis)
    return m


def _surface_mat_proc(kind, color, axis):
    wood = [R.uniform(0.35, 0.6), R.uniform(0.22, 0.38), R.uniform(0.12, 0.22)]
    if kind == "floor_tile":
        return node_mat(kind, color, 0.35, pattern="tile", scale=(0.6, 0.6), mortar=(0.5, 0.5, 0.5), axis=axis, detail=True)
    if kind in ("floor_decotile", "floor_wood"):
        w = R.uniform(0.12, 0.2)
        return node_mat(kind, wood, 0.5, pattern="plank", scale=(R.uniform(0.9, 1.5), w), mortar=[x * 0.6 for x in wood], axis=axis, detail=True)
    if kind == "floor_epoxy":
        return node_mat(kind, color, 0.15, detail=True)
    if kind in ("floor_concrete", "ceiling_exposed"):
        return node_mat(kind, color, 0.9, pattern="noise", axis=axis, detail=True)
    if kind == "wall_brick":
        c = R.choice([[0.55, 0.25, 0.18], [0.85, 0.83, 0.8]])
        return node_mat(kind, c, 0.85, pattern="brick", scale=(0.21, 0.065), mortar=(0.6, 0.6, 0.58), axis=axis, detail=True)
    if kind == "wall_tile":
        s = R.uniform(0.1, 0.3)
        return node_mat(kind, color, 0.3, pattern="tile", scale=(s, s), mortar=(0.7, 0.7, 0.7), axis=axis, detail=True)
    if kind in ("wall_wood", "ceiling_wood"):
        w = R.uniform(0.1, 0.2)
        return node_mat(kind, wood, 0.6, pattern="plank", scale=(w, 2.4) if kind == "wall_wood" else (2.4, w),
                        mortar=[x * 0.5 for x in wood], axis=axis, detail=True)
    if kind == "ceiling_tex":
        return node_mat(kind, [0.9, 0.9, 0.88], 0.9, pattern="tile", scale=(0.6, 0.3), mortar=(0.55, 0.55, 0.55), axis=axis, detail=True)
    return node_mat(kind, color, 0.85, detail=True)  # paint, gypsum


MAT_CACHE = {}


def mat(key, **kw):
    if key not in MAT_CACHE:
        MAT_CACHE[key] = node_mat(key, **kw)
    return MAT_CACHE[key]


GLASS = node_mat("glass", (0.9, 0.95, 0.95), 0.03, transmission=1.0)
if V2:
    # v2 (12.03): EEVEE Next는 레이트레이싱이 꺼져 있으면 투과 유리 너머로 하늘(월드)만 그려서 바깥 인도·건물이 안 보임
    # (v1.1도 같음, v1.1은 그대로 둠). v2는 반투명(알파) 유리로 바깥이 보이게
    _gb = GLASS.node_tree.nodes["Principled BSDF"]
    _gb.inputs["Transmission Weight"].default_value = 0.0
    _gb.inputs["Alpha"].default_value = 0.12
    GLASS.surface_render_method = "BLENDED"
FRAME = node_mat("frame", (0.08, 0.08, 0.09), 0.4, metal=0.8)


# ---------- 메시
def box(name, x0, y0, z0, x1, y1, z1, material, rot_z=0.0, pivot=None):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector(((x0 + x1) / 2 + v.co.x * (x1 - x0), (y0 + y1) / 2 + v.co.y * (y1 - y0), (z0 + z1) / 2 + v.co.z * (z1 - z0)))
    if rot_z:
        px, py = pivot
        c, s = math.cos(math.radians(rot_z)), math.sin(math.radians(rot_z))
        for v in bm.verts:
            dx, dy = v.co.x - px, v.co.y - py
            v.co.x, v.co.y = px + c * dx - s * dy, py + s * dx + c * dy
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    me.materials.append(material)
    col.objects.link(ob)
    return ob


def cyl(name, x, y, z0, z1, r, material, verts=24):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=r, radius2=r, depth=z1 - z0)
    for v in bm.verts:
        v.co += Vector((x, y, (z0 + z1) / 2))
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    me.materials.append(material)
    col.objects.link(ob)
    return ob


def prism(name, pts, z0, z1, material):
    """다각형 기둥 (v2 바닥·천장)"""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    lo = [bm.verts.new((x, y, z0)) for x, y in pts]
    hi = [bm.verts.new((x, y, z1)) for x, y in pts]
    bm.faces.new(list(reversed(lo)))
    bm.faces.new(hi)
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    me.materials.append(material)
    col.objects.link(ob)
    return ob


# ---------- 바닥·천장·바깥
cols = spec["colors"]
mats = spec["materials"]
if V2:
    OUTER = offset_poly(POLY, T)
    prism("floor", OUTER, -0.05, 0, surface_mat(mats["floor"], cols["floor"], "xy"))
else:
    box("floor", -T, -T, -0.05, W + T, D + T, 0, surface_mat(mats["floor"], cols["floor"], "xy"))
ceil_mat = surface_mat(mats["ceiling"], cols["ceiling"] if mats["ceiling"] != "ceiling_exposed" else
                       R.choice([[0.15, 0.15, 0.16], [0.9, 0.9, 0.9], [0.5, 0.5, 0.52]]), "xy")
if V2:
    prism("ceiling", OUTER, H, H + 0.05, ceil_mat)
else:
    box("ceiling", -T, -T, H, W + T, D + T, H + 0.05, ceil_mat)
if mats["ceiling"] == "ceiling_exposed":  # 덕트·배관
    duct = mat("duct", base=(0.7, 0.7, 0.72), rough=0.3, metal=0.9)
    for k in range(R.randint(1, 3)):
        x = R.uniform(1, W - 1)
        dl = ymax_at(x) if V2 else D  # v2: ㄱ자 잘린 쪽은 덕트를 짧게
        cyl_ob = cyl(f"duct_{k}", 0, 0, -dl / 2, dl / 2, R.uniform(0.12, 0.25), duct)
        cyl_ob.rotation_euler = Euler((math.radians(90), 0, 0))
        cyl_ob.location = (x, dl / 2, H - 0.35)
ground = mat("ground", base=(0.35, 0.35, 0.36), rough=0.9)
box("outside_ground", -60, -60, -0.06, 60, -T, -0.01, ground)
box("sidewalk", -60, -3.0, -0.01, 60, -T, 0.0, mat("sidewalk", base=(0.6, 0.58, 0.55), rough=0.9, pattern="tile",
                                                    scale=(0.3, 0.3), mortar=(0.45, 0.45, 0.45)))
# 길 건너 건물: 유리 전면 너머로 하늘 대신 건물이 보이게 (가로로 빈틈없이, 창 무늬)
x = -20.0
k = 0
while x < W + 20:
    bw = R.uniform(6, 12)
    c = R.choice([[0.7, 0.68, 0.64], [0.55, 0.5, 0.45], [0.8, 0.8, 0.78], [0.45, 0.47, 0.5]])
    bm = node_mat(f"bldg_{k}", c, 0.8, pattern="tile", scale=(1.5, 1.2), mortar=[v * 0.5 for v in c], axis="xz")
    box(f"bldg_{k}", x, -18 - R.uniform(0, 3), 0, x + bw, -12, R.uniform(8, 20), bm)
    x += bw + R.uniform(0, 0.5)
    k += 1
if V2:
    # 옆·뒤 창 너머가 비지 않게 바닥면을 넓게 (방 바닥보다 낮게)
    box("ground_all", -60, -60, -0.09, 60, 60 + D, -0.07, ground)
    if spec.get("corner"):
        # 모서리 상가: 옆 도로 쪽에도 인도·길 건너 건물·가게 뒤 건물 (옆 유리 밖이 비지 않게)
        right = any(w["neighbor"] == "street" and w["p1"][0] == W and w["p2"][0] == W for w in spec["walls"][1:])
        sgn, edge = (1, W + T) if right else (-1, -T)
        sw = mat("sidewalk", base=(0.6, 0.58, 0.55), rough=0.9, pattern="tile", scale=(0.3, 0.3), mortar=(0.45, 0.45, 0.45))
        box("sidewalk_side", min(edge, edge + sgn * 2.8), -3.0, -0.01, max(edge, edge + sgn * 2.8), D + 30, 0.0, sw)
        y = -20.0
        while y < D + 30:
            bw = R.uniform(6, 12)
            c = R.choice([[0.7, 0.68, 0.64], [0.55, 0.5, 0.45], [0.8, 0.8, 0.78], [0.45, 0.47, 0.5]])
            bmt = node_mat(f"bldg_s{k}", c, 0.8, pattern="tile", scale=(1.5, 1.2), mortar=[v * 0.5 for v in c], axis="yz")
            x0, x1 = edge + sgn * 12, edge + sgn * (18 + R.uniform(0, 3))
            box(f"bldg_s{k}", min(x0, x1), y, 0, max(x0, x1), y + bw, R.uniform(8, 20), bmt)
            y += bw + R.uniform(0, 0.5)
            k += 1
        c = R.choice([[0.7, 0.68, 0.64], [0.55, 0.5, 0.45], [0.8, 0.8, 0.78]])
        bmt = node_mat("bldg_back", c, 0.8, pattern="tile", scale=(1.5, 1.2), mortar=[v * 0.5 for v in c], axis="yz")
        x0, x1 = (-20, W + T) if right else (-T, W + 20)
        box("bldg_back", x0, D + T + 0.01, 0, x1, D + 25, H + R.uniform(3, 12), bmt)

# ---------- 벽 (열린 곳은 비우고 나머지를 상자로)
wall_mats = {}
NW = len(spec["walls"])


def wdir(i):
    w = spec["walls"][i % NW]
    return (Vector((*w["p2"], 0)) - Vector((*w["p1"], 0))).normalized()


for wi, w in enumerate(spec["walls"]):
    p1, p2 = Vector((*w["p1"], 0)), Vector((*w["p2"], 0))
    u = (p2 - p1).normalized()
    n_out = Vector((u.y, -u.x, 0))  # 바깥 방향 (방이 왼쪽)
    L = (p2 - p1).length
    # 벽 끝을 두께만큼 늘려 바깥 모서리를 채움. v2: ㄱ자 안쪽(오목한) 모서리는 늘리면 방 안으로 튀어나와서 늘리지 않음
    ext0 = T if wdir(wi - 1).cross(u).z > 0 else 0.0
    ext1 = T if u.cross(wdir(wi + 1)).z > 0 else 0.0
    axis = "xz" if abs(u.x) > 0.5 else "yz"
    m = surface_mat(mats["wall"], cols["wall"], axis)
    ops = sorted([o for o in spec["openings"] if o["wall"] == w["id"] and o["type"] != "door" or
                  (o["wall"] == w["id"] and o["type"] == "door" and not o.get("is_entrance"))],
                 key=lambda o: o["offset"])
    cuts = [0.0]
    for o in ops:
        cuts += [o["offset"] - o["w"] / 2, o["offset"] + o["w"] / 2]
    cuts.append(L)

    def seg(a, b, z0, z1, tag):
        if b - a < 1e-3 or z1 - z0 < 1e-3:
            return
        q0 = p1 + u * (a - (ext0 if a == 0 else 0))
        q1 = p1 + u * (b + (ext1 if b == L else 0))
        r0 = q0
        r1 = q1 + n_out * T
        box(f"{w['id']}_{tag}", min(r0.x, r1.x), min(r0.y, r1.y), z0, max(r0.x, r1.x), max(r0.y, r1.y), z1, m)

    for i in range(0, len(cuts) - 1):
        a, b = cuts[i], cuts[i + 1]
        if i % 2 == 0:
            seg(a, b, 0, H, f"s{i}")
        else:
            o = ops[i // 2]
            seg(a, b, 0, o["sill"], f"lo{i}")
            seg(a, b, o["sill"] + o["h"], H, f"hi{i}")
            mid = p1 + u * o["offset"] + n_out * (T / 2)
            if o["type"] in ("window", "glass_front"):
                # 유리 + 틀(세로 기둥 약 1.2m 간격)
                q0, q1 = p1 + u * a + n_out * (T / 2 - 0.01), p1 + u * b + n_out * (T / 2 + 0.01)
                # v2: 모서리 상가는 유리 전면이 두 개, 입구 문은 그중 하나에만 (없는 유리는 한 장)
                door = next((x for x in spec["openings"] if x["type"] == "door" and x.get("is_entrance") and x["wall"] == w["id"]), None)
                if o["type"] == "glass_front" and door is None:
                    box(f"glass_{o['id']}", min(q0.x, q1.x), min(q0.y, q1.y), o["sill"], max(q0.x, q1.x), max(q0.y, q1.y),
                        o["sill"] + o["h"], GLASS)
                elif o["type"] == "glass_front":
                    d0, d1 = door["offset"] - door["w"] / 2, door["offset"] + door["w"] / 2
                    for (s0, s1, z0, z1) in [(a, d0, o["sill"], o["sill"] + o["h"]), (d1, b, o["sill"], o["sill"] + o["h"]),
                                             (d0, d1, door["h"], o["sill"] + o["h"])]:
                        e0, e1 = p1 + u * s0 + n_out * (T / 2 - 0.01), p1 + u * s1 + n_out * (T / 2 + 0.01)
                        if s1 - s0 > 0.02 and z1 - z0 > 0.02:
                            box(f"glass_{o['id']}_{s0:.1f}", min(e0.x, e1.x), min(e0.y, e1.y), z0, max(e0.x, e1.x), max(e0.y, e1.y), z1, GLASS)
                    if o["sill"] > 0:
                        pass
                    # 문틀
                    for s in (d0, d1):
                        e = p1 + u * s
                        box(f"doorframe_{s:.1f}", e.x - 0.03, e.y - 0.03, 0, e.x + 0.03, e.y + 0.03, door["h"], FRAME)
                    e0, e1 = p1 + u * d0, p1 + u * d1
                    hp = [e + n_out * s for e in (e0, e1) for s in (-0.03, 0.03)]  # 벽 두께 방향으로만 ±3cm (옆벽 입구도)
                    box("door_head", min(v.x for v in hp), min(v.y for v in hp), door["h"], max(v.x for v in hp), max(v.y for v in hp),
                        door["h"] + 0.06, FRAME)
                else:
                    box(f"glass_{o['id']}", min(q0.x, q1.x), min(q0.y, q1.y), o["sill"], max(q0.x, q1.x), max(q0.y, q1.y),
                        o["sill"] + o["h"], GLASS)
                n = max(1, int((b - a) / 1.2))
                for k in range(n + 1):
                    e = p1 + u * (a + (b - a) * k / n)
                    box(f"mullion_{o['id']}_{k}", e.x - 0.025, e.y - 0.025, o["sill"], e.x + 0.025, e.y + 0.025, o["sill"] + o["h"], FRAME)
                for z in (o["sill"], o["sill"] + o["h"]):
                    e0, e1 = p1 + u * a, p1 + u * b
                    box(f"transom_{o['id']}_{z:.2f}", min(e0.x, e1.x) - 0.02, min(e0.y, e1.y) - 0.02, z - 0.03,
                        max(e0.x, e1.x) + 0.02, max(e0.y, e1.y) + 0.02, z + 0.03, FRAME)
            elif o["type"] == "door":
                dm = mat("door_wood", base=(R.uniform(0.3, 0.6), 0.28, 0.18), rough=0.5)
                e0, e1 = p1 + u * a + n_out * (T / 2 - 0.02), p1 + u * b + n_out * (T / 2 + 0.02)
                box(f"{o['id']}_panel", min(e0.x, e1.x), min(e0.y, e1.y), 0, max(e0.x, e1.x), max(e0.y, e1.y), o["h"], dm)
                h = p1 + u * (a + 0.1) - n_out * 0.05 * 0
                cyl(f"{o['id']}_handle", h.x - n_out.x * 0.0, h.y, 1.0, 1.02, 0.02, FRAME)


# ---------- v2.1 가벽 (방 안에 따로 선 벽, 바깥 벽과 같은 재질)
for w in spec.get("inner_walls", []):
    (ax, ay), (bx, by) = w["p1"], w["p2"]
    t2 = w["thickness"] / 2
    along_x = abs(bx - ax) > abs(by - ay)
    m = surface_mat(mats["wall"], cols["wall"], "xz" if along_x else "yz")
    if along_x:
        box(w["id"], min(ax, bx), ay - t2, 0, max(ax, bx), ay + t2, w["h"], m)
    else:
        box(w["id"], ax - t2, min(ay, by), 0, ax + t2, max(ay, by), w["h"], m)


# ---------- v1: 벽 장식 (걸레받이, 액자·포스터, 메뉴판, 선반, 시계, 콘센트). 정답 라벨에는 넣지 않음
RD = random.Random(spec["seed"] * 7 + 1)


def poster_mat(k):
    m = bpy.data.materials.new(f"poster_{k}")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.5
    tc = nt.nodes.new("ShaderNodeTexCoord")
    kind = RD.choice(["voronoi", "wave", "checker", "noise", "brick"])
    tex = nt.nodes.new({"voronoi": "ShaderNodeTexVoronoi", "wave": "ShaderNodeTexWave", "checker": "ShaderNodeTexChecker",
                        "noise": "ShaderNodeTexNoise", "brick": "ShaderNodeTexBrick"}[kind])
    tex.inputs["Scale"].default_value = RD.uniform(3, 12)
    nt.links.new(tc.outputs["Object"], tex.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    for e in ramp.color_ramp.elements:
        e.color = (RD.random(), RD.random(), RD.random(), 1)
    ramp.color_ramp.elements.new(0.5).color = (RD.random(), RD.random(), RD.random(), 1)
    out = tex.outputs["Distance"] if kind == "voronoi" else tex.outputs["Fac"]
    nt.links.new(out, ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return m


def menu_mat(k):
    """어두운 판 위에 밝은 글줄처럼 보이는 짧은 막대들"""
    bg = (0.05, 0.06, 0.05) if RD.random() < 0.6 else (0.9, 0.88, 0.82)
    fg = (0.9, 0.9, 0.85) if bg[0] < 0.5 else (0.1, 0.1, 0.1)
    return node_mat(f"menu_{k}", bg, 0.7, pattern="brick", scale=(RD.uniform(0.08, 0.2), 0.05), mortar=fg, axis="xz")


wood_d = mat("decor_wood", base=(0.4, 0.27, 0.16), rough=0.5)
white_d = mat("decor_white", base=(0.93, 0.93, 0.9), rough=0.4)
base_m = mat("baseboard", base=RD.choice([(0.1, 0.1, 0.1), (0.85, 0.85, 0.83), (0.35, 0.25, 0.18)]), rough=0.5)
item_ms = [mat(f"item_{i}", base=(RD.random(), RD.random(), RD.random()), rough=0.5) for i in range(6)]
nk = 0
for w in spec["walls"]:
    p1, p2 = Vector((*w["p1"], 0)), Vector((*w["p2"], 0))
    u = (p2 - p1).normalized()
    n_in = Vector((-u.y, u.x, 0))  # 방 안쪽
    L = (p2 - p1).length
    holes = sorted((o["offset"] - o["w"] / 2 - 0.15, o["offset"] + o["w"] / 2 + 0.15) for o in spec["openings"] if o["wall"] == w["id"])
    for c in spec["columns"]:  # v2: 벽 기둥 자리는 장식 없이
        if c.get("attached") and c.get("wall") == w["id"]:
            s = (Vector((*c["center"], 0)) - p1).dot(u)
            half = (c["size"][0] if abs(u.x) > 0.5 else c["size"][1]) / 2
            holes.append((s - half - 0.05, s + half + 0.05))
    holes.sort()
    solid, s0 = [], 0.0
    for a, b in holes:
        solid.append((s0, a))
        s0 = max(s0, b)
    solid.append((s0, L))

    def panel(tag, a, b, z0, z1, depth, material):
        q0, q1 = p1 + u * a, p1 + u * b + n_in * depth
        box(f"dec_{tag}", min(q0.x, q1.x), min(q0.y, q1.y), z0, max(q0.x, q1.x), max(q0.y, q1.y), z1, material)

    for a, b in solid:
        if b - a < 0.3:
            continue
        panel(f"base_{nk}", a, b, 0, 0.08, 0.015, base_m)
        nk += 1
        s = a + RD.uniform(0.2, 0.8)
        while s < b - 0.5:
            kind = RD.choices(["poster", "menu", "shelf", "clock", "outlet", "none"], [4, 2, 2, 1, 2, 1])[0]
            if kind == "poster":
                pw, ph = RD.uniform(0.4, 1.1), RD.uniform(0.5, 1.2)
                pw = min(pw, b - s - 0.1)
                zc = RD.uniform(1.5, 1.9)
                panel(f"pf_{nk}", s - 0.03, s + pw + 0.03, zc - ph / 2 - 0.03, zc + ph / 2 + 0.03, 0.025, FRAME if RD.random() < 0.5 else wood_d)
                panel(f"p_{nk}", s, s + pw, zc - ph / 2, zc + ph / 2, 0.03, poster_mat(nk))
                s += pw
            elif kind == "menu":
                pw = min(RD.uniform(0.8, 1.6), b - s - 0.1)
                panel(f"m_{nk}", s, s + pw, 1.6, 1.6 + RD.uniform(0.5, 0.9), 0.03, menu_mat(nk))
                s += pw
            elif kind == "shelf":
                pw = min(RD.uniform(0.8, 1.5), b - s - 0.1)
                zs = RD.uniform(1.3, 1.8)
                panel(f"sh_{nk}", s, s + pw, zs, zs + 0.03, 0.22, wood_d)
                x = s + 0.05
                while x < s + pw - 0.15:
                    iw, ih = RD.uniform(0.06, 0.15), RD.uniform(0.08, 0.3)
                    panel(f"it_{nk}_{x:.2f}", x, x + iw, zs + 0.03, zs + 0.03 + ih, RD.uniform(0.06, 0.18), RD.choice(item_ms))
                    x += iw + RD.uniform(0.02, 0.12)
                s += pw
            elif kind == "clock":
                c = p1 + u * (s + 0.18) + n_in * 0.03
                ob = cyl(f"clk_{nk}", 0, 0, -0.02, 0.02, 0.17, RD.choice([white_d, FRAME]))
                ob.rotation_euler = Euler((math.radians(90), 0, math.atan2(u.y, u.x)))
                ob.location = (c.x, c.y, RD.uniform(2.0, 2.3))
                s += 0.36
            elif kind == "outlet":
                panel(f"o_{nk}", s, s + 0.08, 0.3, 0.42, 0.01, white_d)
                panel(f"sw_{nk}", s + 0.3, s + 0.38, 1.15, 1.27, 0.01, white_d) if RD.random() < 0.5 else None
                s += 0.4
            s += RD.uniform(0.3, 1.2)
            nk += 1

# ---------- 기둥
colm = surface_mat("wall_paint", cols["wall"], "xz")
att_mats = {}
for c in spec["columns"]:
    x, y = c["center"]
    s, s2 = c["size"][0], c["size"][1]
    if c.get("attached"):  # v2 벽 기둥: 벽 재질
        ax = "xz" if s >= s2 else "yz"
        if ax not in att_mats:
            att_mats[ax] = surface_mat(mats["wall"], cols["wall"], ax)
        box(c["id"], x - s / 2, y - s2 / 2, 0, x + s / 2, y + s2 / 2, H, att_mats[ax])
    elif c["round"]:
        cyl(c["id"], x, y, 0, H, s / 2, colm, 32)
    else:
        box(c["id"], x - s / 2, y - s2 / 2, 0, x + s / 2, y + s2 / 2, H, colm)


# ---------- 가구 (여러 상자로 단순 모양)
def furniture(o):
    x, y, _ = o["center"]
    w, d, h = o["size"]
    rot = o["rot_z"]
    m = o["model"]

    def b(tag, x0, y0, z0, x1, y1, z1, material):  # 가구 로컬(중심 기준, 앞쪽 -y) → 월드
        return box(f"{o['id']}_{tag}", x + x0, y + y0, z0, x + x1, y + y1, z1, material, rot, (x, y))

    wood = mat("f_wood", base=(0.45, 0.3, 0.18), rough=0.5)
    dark = mat("f_dark", base=(0.12, 0.12, 0.13), rough=0.4, metal=0.6)
    fab = mat("f_fab_" + m, base=(R.uniform(0.2, 0.7), R.uniform(0.2, 0.6), R.uniform(0.2, 0.6)), rough=0.9)
    top = wood if "wood" in m or "round" in m or "square" in m else mat("f_top", base=(0.85, 0.85, 0.82), rough=0.3)
    if o["type"] == "table":
        b("top", -w / 2, -d / 2, h - 0.04, w / 2, d / 2, h, top)
        if "round" in m or "bar" in m:
            b("leg", -0.04, -0.04, 0, 0.04, 0.04, h - 0.04, dark) if "round" in m else None
            if "bar" in m:
                for sx in (-w / 2 + 0.1, w / 2 - 0.1):
                    b(f"leg{sx:.1f}", sx - 0.03, -0.03, 0, sx + 0.03, 0.03, h - 0.04, dark)
        else:
            for sx in (-1, 1):
                for sy in (-1, 1):
                    lx, ly = sx * (w / 2 - 0.05), sy * (d / 2 - 0.05)
                    b(f"leg{sx}{sy}", lx - 0.025, ly - 0.025, 0, lx + 0.025, ly + 0.025, h - 0.04, dark)
    elif o["type"] == "chair":
        seat_h = 0.45 if "stool" not in m else 0.73
        cm = wood if "wood" in m else dark
        b("seat", -w / 2, -d / 2, seat_h - 0.04, w / 2, d / 2, seat_h, cm)
        for sx in (-1, 1):
            for sy in (-1, 1):
                lx, ly = sx * (w / 2 - 0.04), sy * (d / 2 - 0.04)
                b(f"leg{sx}{sy}", lx - 0.015, ly - 0.015, 0, lx + 0.015, ly + 0.015, seat_h - 0.04, dark)
        if "stool" not in m:
            b("back", -w / 2, d / 2 - 0.04, seat_h, w / 2, d / 2, h, cm)
    elif o["type"] == "sofa":
        sh = 0.42 if "bench" not in m else h
        b("base", -w / 2, -d / 2, 0, w / 2, d / 2, sh, fab)
        if "bench" not in m:
            b("back", -w / 2, d / 2 - 0.2, sh, w / 2, d / 2, h, fab)
            for sx in (-1, 1):
                b(f"arm{sx}", sx * w / 2 - (0.15 if sx > 0 else 0), -d / 2, sh, sx * w / 2 + (0 if sx > 0 else 0.15), d / 2, sh + 0.2, fab)
    elif o["type"] == "counter":
        body = wood if "wood" in m else mat("f_stone", base=(0.75, 0.74, 0.72), rough=0.25)
        b("body", -w / 2, -d / 2 + 0.05, 0, w / 2, d / 2, h - 0.04, body)
        b("top", -w / 2 - 0.03, -d / 2, h - 0.04, w / 2 + 0.03, d / 2 + 0.03, h, mat("f_top", base=(0.85, 0.85, 0.82), rough=0.3))
    elif o["type"] == "showcase":
        b("base", -w / 2, -d / 2, 0, w / 2, d / 2, 0.8, dark)
        b("glass", -w / 2, -d / 2, 0.8, w / 2, d / 2, h, GLASS)
        b("cake", -w / 4, -d / 4, 0.82, w / 4, d / 4, 0.92, mat("f_cake", base=(0.9, 0.7, 0.5), rough=0.6))
    elif o["type"] == "storage":
        if "shelf" in m:
            for sx in (-1, 1):
                b(f"side{sx}", sx * w / 2 - (0.02 if sx > 0 else 0), -d / 2, 0, sx * w / 2 + (0 if sx > 0 else 0.02), d / 2, h, wood)
            for k in range(5):
                z = 0.05 + k * (h - 0.1) / 4
                b(f"shelf{k}", -w / 2, -d / 2, z, w / 2, d / 2, z + 0.02, wood)
        else:
            b("body", -w / 2, -d / 2, 0, w / 2, d / 2, h, wood)


for o in spec["objects"]:
    furniture(o)

# ---------- 부착물
white = mat("fx_white", base=(0.92, 0.92, 0.9), rough=0.4)
red = mat("fx_red", base=(0.75, 0.05, 0.04), rough=0.4)
green = mat("fx_green", base=(0.05, 0.6, 0.2), rough=0.4, emission=(0.1, 0.9, 0.3))
metal = mat("fx_metal", base=(0.7, 0.7, 0.7), rough=0.3, metal=0.9)
for f in spec["fixtures"]:
    x, y, z = f["pos"]
    t = f["type"]
    if t == "sprinkler":
        cyl(f["id"], x, y, H - 0.06, H, 0.012, metal, 12)
        cyl(f["id"] + "_d", x, y, H - 0.07, H - 0.06, 0.03, metal, 12)
    elif t == "detector":
        cyl(f["id"], x, y, H - 0.04, H, 0.05, white)
    elif t == "extinguisher":
        cyl(f["id"], x, y, 0, 0.5, 0.075, red, 16)
    elif t == "exit_sign":
        if f.get("axis") == "y":  # v2: 옆벽 문 위
            box(f["id"], x - 0.03, y - 0.2, z - 0.08, x + 0.03, y + 0.2, z + 0.08, green)
        else:
            box(f["id"], x - 0.2, y - 0.03, z - 0.08, x + 0.2, y + 0.03, z + 0.08, green)
    elif t == "speaker":
        cyl(f["id"], x, y, H - 0.02, H, 0.1, white)
        cyl(f["id"] + "_g", x, y, H - 0.025, H - 0.02, 0.08, mat("fx_grille", base=(0.3, 0.3, 0.3), rough=0.6))
    elif t == "aircon":
        box(f["id"], x - 0.4, y - 0.4, H - 0.05, x + 0.4, y + 0.4, H, white)
        box(f["id"] + "_g", x - 0.25, y - 0.25, H - 0.055, x + 0.25, y + 0.25, H - 0.05, mat("fx_grille", base=(0.3, 0.3, 0.3), rough=0.6))
    elif t == "vent":
        box(f["id"], x - 0.15, y - 0.15, H - 0.01, x + 0.15, y + 0.15, H, mat("fx_vent", base=(0.6, 0.6, 0.6), rough=0.5))

# 헷갈리는 예: 매입 조명 (감지기와 비슷한 흰 원)
for k in range(R.randint(2, 6)):
    lx, ly = R.uniform(0.8, W - 0.8), R.uniform(0.8, D - 0.8)
    while V2 and not in_poly(lx, ly, 0.8):  # v2: 다각형 안에만
        lx, ly = R.uniform(0.8, W - 0.8), R.uniform(0.8, D - 0.8)
    cyl(f"downlight_{k}", lx, ly, H - 0.01, H, 0.06,
        mat("fx_lamp", base=(1, 1, 0.95), rough=0.2, emission=(1, 0.95, 0.85)))


# ---------- 조명
def kelvin_rgb(k):
    t = k / 100
    r = 255 if t <= 66 else 329.7 * (t - 60) ** -0.1332
    g = 99.47 * math.log(t) - 161.12 if t <= 66 else 288.1 * (t - 60) ** -0.0755
    b = 255 if t >= 66 else (0 if t <= 19 else 138.5 * math.log(t - 10) - 305.04)
    return tuple(max(0, min(255, c)) / 255 for c in (r, g, b))


li = spec["lights"]
lc = kelvin_rgb(li["kelvin"])
sc = li["scale"]


def light(name, typ, loc, energy, size=0.2, rot=(0, 0, 0)):
    ld = bpy.data.lights.new(name, typ)
    ld.energy = energy
    ld.color = lc
    if typ == "AREA":
        ld.size = size
    if typ == "SPOT":
        ld.spot_size = math.radians(60)
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    ob.rotation_euler = rot
    col.objects.link(ob)


step = 2.4
nx, ny = max(1, int(W / step)), max(1, int(D / step))
for i in range(nx):
    for j in range(ny):
        x, y = (i + 0.5) * W / nx, (j + 0.5) * D / ny
        if V2 and not in_poly(x, y, 0.3):  # v2: ㄱ자 잘린 곳에는 조명 없음
            continue
        if li["kind"] == "downlight":
            light(f"L{i}_{j}", "AREA", (x, y, H - 0.03), 60 * sc, 0.25)
        elif li["kind"] == "pendant":
            cyl(f"pend_{i}_{j}", x, y, H - 0.6, H, 0.005, FRAME, 6)
            cyl(f"shade_{i}_{j}", x, y, H - 0.75, H - 0.6, 0.15, mat("shade", base=(0.1, 0.1, 0.1), rough=0.5, metal=0.5))
            light(f"L{i}_{j}", "POINT", (x, y, H - 0.8), 50 * sc)
        else:
            light(f"L{i}_{j}", "SPOT", (x, y, H - 0.1), 120 * sc, rot=(math.radians(R.uniform(-25, 25)), math.radians(R.uniform(-25, 25)), 0))
if V2 and spec.get("cut"):  # ㄱ자: 앞쪽 띠 + 뒤쪽 팔에 하나씩
    cw_, cd_ = spec["cut"]["w"], spec["cut"]["d"]
    bx0, bx1 = (0, W - cw_) if spec["cut"]["side"] == "right" else (cw_, W)
    fills = [(0, 0, W, D - cd_), (bx0, D - cd_, bx1, D)]
else:
    fills = [(0, 0, W, D)]
for fi, (x0, y0, x1, y1) in enumerate(fills):
    fw, fd = x1 - x0, y1 - y0
    light("fill" if fi == 0 else f"fill{fi}", "AREA", ((x0 + x1) / 2, (y0 + y1) / 2, H - 0.05), 40 * sc * fw * fd / 20, max(fw, fd))

world = bpy.data.worlds.new("world")
scene.world = world
world.use_nodes = True
wn = world.node_tree
sky = wn.nodes.new("ShaderNodeTexSky")
sky.sky_type = "NISHITA"
sky.sun_elevation = math.radians({"day": R.uniform(30, 60), "cloudy": R.uniform(20, 50), "evening": R.uniform(6, 14)}[li["sky"]])
sky.sun_rotation = math.radians(R.uniform(0, 360))
sky.air_density = 1.0 if li["sky"] != "cloudy" else 3.0
wn.links.new(sky.outputs["Color"], wn.nodes["Background"].inputs["Color"])
wn.nodes["Background"].inputs["Strength"].default_value = {"day": 0.25, "cloudy": 0.15, "evening": 0.15}[li["sky"]]

# ---------- 카메라
cam_spec = spec["camera"]
cd = bpy.data.cameras.new("cam")
cd.lens_unit = "FOV"
cd.sensor_fit = "HORIZONTAL"
cd.angle = math.radians(cam_spec["hfov_deg"])
cd.clip_start = 0.05
cam = bpy.data.objects.new("cam", cd)
col.objects.link(cam)
scene.camera = cam
frames = cam_spec["frames"][:MAXF] if MAXF else cam_spec["frames"]
for fr in frames:
    f = fr["f"] + 1
    cam.location = fr["pos"]
    # Blender 카메라는 -Z를 봄: 수평(pitch 0)이면 X축 90°
    cam.rotation_euler = Euler((math.radians(90 + fr["pitch"]), math.radians(fr["roll"]), math.radians(fr["yaw"] - 90)), "XYZ")
    cam.keyframe_insert("location", frame=f)
    cam.keyframe_insert("rotation_euler", frame=f)
    scene.view_settings.exposure = fr["exposure"]
    scene.view_settings.keyframe_insert("exposure", frame=f)

# ---------- 렌더 설정
scene.render.engine = "BLENDER_EEVEE_NEXT"
scene.eevee.taa_render_samples = 16
try:
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.3
except AttributeError:
    pass
scene.render.resolution_x, scene.render.resolution_y = cam_spec["width"], cam_spec["height"]
scene.render.resolution_percentage = 100
scene.render.fps = cam_spec["fps"]
scene.frame_start, scene.frame_end = 1, len(frames)
scene.view_settings.view_transform = "AgX"
scene.render.image_settings.file_format = "FFMPEG"
scene.render.ffmpeg.format = "MPEG4"
scene.render.ffmpeg.codec = "H264"
scene.render.ffmpeg.constant_rate_factor = "HIGH"
scene.render.filepath = OUT

if BLEND:
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)
t0 = time.time()
bpy.ops.render.render(animation=True)
print(f"[render] {spec['store_id']} frames={len(frames)} sec={time.time() - t0:.1f}", flush=True)
