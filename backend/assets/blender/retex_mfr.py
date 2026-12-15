"""질감 없는 제조사 가구에 우리 재질(assets/materials)을 부품별로 입힘 (스타일 변형 _w·_m). 12.08
쓰기: blender -b --factory-startup -P retex_mfr.py -- jobs.json
"""
# 질감 없는 가구에 우리 재질을 부품별로 입힘. 부품 = 떨어진 덩어리. 다리(가늘고 낮음)·좌판(얇고 넓은 수평)·나머지
import bpy, bmesh, sys, json, os, math
a = sys.argv[sys.argv.index("--") + 1:]; jobs = json.load(open(a[0]))
M = 'D:/cafe-preset/assets/materials/'
def mat(name, tint=None, rep=1.0):
    key = f"{name}_{tint}"
    if key in bpy.data.materials: return bpy.data.materials[key]
    m = bpy.data.materials.new(key); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    if name == 'plain':
        b.inputs['Base Color'].default_value = tuple(int(tint[i:i+2], 16) / 255 for i in (0, 2, 4)) + (1,); b.inputs['Roughness'].default_value = 0.9
        return m
    meta = json.load(open(M + name + '/material.json'))
    def img(f, col):
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = bpy.data.images.load(M + name + '/' + f + '.jpg')
        t.image.colorspace_settings.name = 'sRGB' if col else 'Non-Color'
        mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (rep, rep, rep)
        tc = nt.nodes.new('ShaderNodeTexCoord'); nt.links.new(tc.outputs['UV'], mp.inputs['Vector']); nt.links.new(mp.outputs['Vector'], t.inputs['Vector'])
        return t
    c = img('color', True)
    if tint:
        mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'; mix.inputs['Factor'].default_value = 1.0
        mix.inputs['B'].default_value = tuple(int(tint[i:i+2], 16) / 255 for i in (0, 2, 4)) + (1,)
        nt.links.new(c.outputs['Color'], mix.inputs['A']); nt.links.new(mix.outputs['Result'], b.inputs['Base Color'])
    else: nt.links.new(c.outputs['Color'], b.inputs['Base Color'])
    if 'roughness' in meta['maps']: nt.links.new(img('roughness', False).outputs['Color'], b.inputs['Roughness'])
    if 'metalness' in meta['maps']: nt.links.new(img('metalness', False).outputs['Color'], b.inputs['Metallic'])
    if 'normal' in meta['maps']:
        n = nt.nodes.new('ShaderNodeNormalMap'); nt.links.new(img('normal', False).outputs['Color'], n.inputs['Color']); nt.links.new(n.outputs['Normal'], b.inputs['Normal'])
    return m
for src, dst, kind, S in jobs:   # kind: wood | upholstered | cabinet ; S: {wood, seat, uph, leg}
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src)
    objs = [o for o in bpy.data.objects if o.type == 'MESH']
    bpy.context.view_layer.objects.active = objs[0]
    for o in objs: o.select_set(True)
    if len(objs) > 1: bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.cube_project(cube_size=1.0); bpy.ops.object.mode_set(mode='OBJECT')
    me = o.data; bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
    H = max(v.co.z for v in bm.verts)
    # 떨어진 덩어리
    seen = set(); parts = []
    for f in bm.faces:
        if f.index in seen: continue
        st = [f]; comp = []; seen.add(f.index)
        while st:
            x = st.pop(); comp.append(x)
            for e in x.edges:
                for y in e.link_faces:
                    if y.index not in seen: seen.add(y.index); st.append(y)
        parts.append(comp)
    names = [S['wood'], S.get('seat', S['wood']), S.get('uph', S['wood']), S.get('leg', S['wood'])]
    me.materials.clear()
    for n in names: me.materials.append(mat(*n))
    cnt = [0, 0, 0, 0]
    for comp in parts:
        vs = [v.co for f in comp for v in f.verts]
        lo = [min(v[i] for v in vs) for i in range(3)]; hi = [max(v[i] for v in vs) for i in range(3)]
        dx, dy, dz = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
        if kind == 'upholstered':
            k = 3 if (min(dx, dy) < 0.09 and hi[2] < 0.5 * H) else 2
        elif kind == 'cabinet':
            k = 3 if (hi[2] < 0.3 * H and min(dx, dy) < 0.08) else 0
        else:
            k = 1 if (dx > 0.3 and dy > 0.25 and dz < 0.15 and 0.3 < (lo[2] + hi[2]) / 2 < 0.6 and kind == 'chair') else 0
        cnt[k] += 1
        for f in comp: f.material_index = k
    bm.to_mesh(me); bm.free()
    for im in bpy.data.images:
        if im.size[0] > 1024: im.scale(1024, max(1, int(im.size[1] * 1024 / im.size[0])))
    bpy.ops.export_scene.gltf(filepath=dst, export_format='GLB', export_image_format='JPEG', export_yup=True)
    print("OK", os.path.basename(dst), "parts", len(parts), "wood/seat/uph/leg", cnt)
