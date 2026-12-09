"""GPT 이미지 가구 65개 → glb (12.09). CPU, 화면 없음 (미리보기만 EEVEE).
쓰기: blender -b --factory-startup -P build.py -- [모델 ID ...]   (없으면 전부)
출력: D:/cafe-preset/assets/models/v3/<ID>.glb, D:/cafe-preset/gen/preview/<ID>.png, D:/cafe-preset/gen/log/<ID>.json"""
import json
import math
import os
import sys
import time
import traceback

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import parts as P  # noqa: E402
from models import M  # noqa: E402

OUT = "D:/cafe-preset/assets/models/v3"
PRE = "D:/cafe-preset/gen/preview"


def preview(o, name):
    from mathutils import Vector
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 24
    sc.cycles.use_denoising = True
    sc.render.resolution_x = sc.render.resolution_y = 512
    sc.render.film_transparent = False
    w = bpy.data.worlds.new("w")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 1.1
    sc.world = w
    dims = o.dimensions
    r = max(dims) * 0.95 + 0.15
    c = Vector((0, 0, dims.z / 2))
    az, el = math.radians(-32), math.radians(20)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.lens = 55
    cam.location = c + Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))) * r * 2.1
    cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(cam)
    sc.camera = cam
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 2.5
    sun.rotation_euler = (math.radians(40), 0, math.radians(-30))
    sc.collection.objects.link(sun)
    bpy.ops.mesh.primitive_plane_add(size=20)
    fl = bpy.context.active_object
    m = bpy.data.materials.new("floor")
    m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (1, 1, 1, 1)
    fl.data.materials.append(m)
    os.makedirs(PRE, exist_ok=True)
    sc.render.filepath = f"{PRE}/{name}.png"
    bpy.ops.render.render(write_still=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ids = argv or list(M)
    os.makedirs("D:/cafe-preset/gen/log", exist_ok=True)
    log = {}
    for name in ids:
        t0 = time.time()
        try:
            P.reset()
            M[name]()
            o, tris, size = P.finish(name, OUT)
            kb = os.path.getsize(f"{OUT}/{name}.glb") // 1024
            preview(o, name)
            log[name] = {"tris": tris, "size": size, "kb": kb, "s": round(time.time() - t0, 1)}
            print("OK", name, tris, size, kb, flush=True)
        except Exception:
            log[name] = {"error": traceback.format_exc()[-600:]}
            print("FAIL", name, traceback.format_exc()[-600:], flush=True)
        json.dump(log[name], open(f"D:/cafe-preset/gen/log/{name}.json", "w", encoding="utf-8"), ensure_ascii=False)


main()
