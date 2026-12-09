"""제조사 3D 파일(Carl Hansen·TON) 맞춤: 단위(mm·cm·inch) → m, 바닥 z=0, 가운데 정렬, 앞 −y. 12.08
쓰기: blender -b --factory-startup -P fit_mfr.py -- jobs.json   (jobs = [[원본, 결과 glb, 방향], ...])
"""
import bpy, sys, math, mathutils, json
a = sys.argv[sys.argv.index("--") + 1:]; jobs = json.load(open(a[0]))
for src, dst, orient in jobs:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    try:
        if src.lower().endswith('.glb'): bpy.ops.import_scene.gltf(filepath=src)
        else: bpy.ops.wm.obj_import(filepath=src)
    except Exception as e: print("FAIL", src, e); continue
    objs = [o for o in bpy.data.objects if o.type == 'MESH']
    if not objs: print("FAIL empty", src); continue
    bpy.context.view_layer.objects.active = objs[0]
    for o in objs: o.select_set(True)
    if len(objs) > 1: bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    vs = [v.co.copy() for v in o.data.vertices]
    lo = [min(v[i] for v in vs) for i in range(3)]; hi = [max(v[i] for v in vs) for i in range(3)]
    m = max(h - l for l, h in zip(lo, hi))
    s = 0.001 if m > 600 else 0.01 if m > 6 else 1.0
    if (hi[2] - lo[2]) * s < 0.4: s *= 2.54  # inch file (height < 40 cm)
    cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    rot = 0
    if orient:
        top = [v for v in vs if v.z > lo[2] + 0.85 * (hi[2] - lo[2])]
        bx = sum(v.x for v in top) / len(top) - cx; by = sum(v.y for v in top) / len(top) - cy
        rot = math.pi / 2 - math.atan2(by, bx)
        rot = round(rot / (math.pi / 2)) * (math.pi / 2)  # 90° 단위
    M = mathutils.Matrix.Rotation(rot, 4, 'Z') @ mathutils.Matrix.Scale(s, 4) @ mathutils.Matrix.Translation((-cx, -cy, -lo[2]))
    o.data.transform(M)
    for mat in o.data.materials:
        if mat and mat.use_nodes:
            b = mat.node_tree.nodes.get("Principled BSDF")
            if b and b.inputs["Base Color"].is_linked: pass
    if len(o.data.polygons) > 50000:
        d = o.modifiers.new("dec", 'DECIMATE'); d.ratio = 50000 / len(o.data.polygons)
        bpy.ops.object.modifier_apply(modifier="dec")
    vs = [v.co for v in o.data.vertices]
    dims = [round(max(v[i] for v in vs) - min(v[i] for v in vs), 3) for i in range(3)]
    for im in bpy.data.images:
        if im.size[0] > 1024: im.scale(1024, max(1, int(im.size[1] * 1024 / im.size[0])))
    bpy.ops.export_scene.gltf(filepath=dst, export_format='GLB', export_image_format='JPEG', export_yup=True)
    print("OK", dst.split('/')[-1], dims, "faces", len(o.data.polygons), "rot", round(math.degrees(rot)))
