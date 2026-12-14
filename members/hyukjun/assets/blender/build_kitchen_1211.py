"""Create missing equipment and glass tables; inspect exported GLBs from four sides.

blender -b --factory-startup -P build_kitchen_1211.py -- --out D:/... [--only name]
CPU Cycles only. Does not overwrite the user-provided v3 pack.
"""
import argparse
import json
import math
import pathlib
import sys

import bpy
from mathutils import Vector


SIZES = {
    'table_fridge': (1.2, .65, .85), 'ice_maker': (.6, .65, .85),
    'bar_sink': (.6, .65, .85), 'hand_sink': (.45, .65, .85),
    'water_station': (.6, .65, .85), 'blender_station': (.6, .65, .85),
    'fridge_4door': (1.26, .8, 1.9), 'sink_2': (1.2, .6, .85),
    'storage_shelf': (1.2, .45, 1.8), 'work_oven': (.9, .7, .85),
    'dishwasher': (.6, .6, .85), 'freezer': (.7, .75, 1.9),
    'waste_bin': (.4, .5, .7), 'wall_shelf': (2.4, .3, .6),
    **{f'table_2_glass_{s}': (.6, .6, .75) for s in 'wim'},
}
M = {}


def material(name, color, metal=0, rough=.4, glass=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    node = m.node_tree.nodes.get('Principled BSDF')
    node.inputs['Base Color'].default_value = (*color, 1)
    node.inputs['Metallic'].default_value = metal
    node.inputs['Roughness'].default_value = rough
    if glass:
        node.inputs['Transmission Weight'].default_value = .96
        node.inputs['IOR'].default_value = 1.46
    return m


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    M.clear()
    for name, color, metal, rough in [
        ('steel', (.54, .58, .6), .85, .27), ('dark_steel', (.22, .25, .27), .8, .32),
        ('black', (.015, .02, .025), .15, .35), ('white', (.82, .84, .81), .05, .32),
        ('brass', (.48, .29, .08), .85, .24), ('oak', (.44, .26, .11), 0, .4),
        ('blue', (.03, .2, .27), .2, .16), ('paper', (.63, .44, .25), 0, .8)]:
        M[name] = material(name, color, metal, rough)
    M['glass'] = material('glass', (.83, .95, .96), rough=.035, glass=True)


def finish_obj(o, name, mat):
    o.name = name
    o.data.materials.append(M[mat])
    return o


def box(name, center, size, mat='steel', bevel=.006):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    o = bpy.context.object
    o.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        mod = o.modifiers.new('soft_edges', 'BEVEL')
        mod.width = min(bevel, min(size) / 3)
        mod.segments = 3
        o.modifiers.new('normals', 'WEIGHTED_NORMAL')
    return finish_obj(o, name, mat)


def cyl(name, center, radius, height, mat='steel'):
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=radius, depth=height, location=center)
    o = bpy.context.object
    for p in o.data.polygons:
        p.use_smooth = len(p.vertices) == 4
    return finish_obj(o, name, mat)


def pipe(name, pts, radius=.012, mat='steel'):
    curve = bpy.data.curves.new(name, 'CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth = radius
    curve.bevel_resolution = 3
    sp = curve.splines.new('POLY')
    sp.points.add(len(pts) - 1)
    for p, v in zip(sp.points, pts):
        p.co = (*v, 1)
    o = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(M[mat])
    return o


def legs(w, d, h=.12, mat='dark_steel'):
    for x in (-w / 2 + .055, w / 2 - .055):
        for y in (-d / 2 + .055, d / 2 - .055):
            cyl('adjustable_leg', (x, y, h / 2), .022, h, mat)


def handle(x, y, z, length=.25):
    pipe('door_handle', [(x, y + .015, z - length / 2), (x, y, z - length / 2),
                         (x, y, z + length / 2), (x, y + .015, z + length / 2)], .009)


def cabinet(w, d, h, doors=1, top=True):
    legs(w, d)
    box('cabinet', (0, .008, (h + .12) / 2), (w - .015, d - .032, h - .12))
    for i in range(doors):
        x = -w / 2 + (i + .5) * w / doors
        box('door', (x, -d / 2 + .019, (h + .14) / 2), (w / doors - .018, .025, h - .18))
        handle(x + w / doors / 2 - .055, -d / 2 + .006, h * .57)
    if top:
        box('worktop', (0, 0, h - .018), (w, d, .036))


def sink(w, d, h, bowls):
    legs(w, d, h - .1)
    box('lower_shelf', (0, 0, .2), (w - .07, d - .07, .022))
    bowlw = (w - .12) / bowls - .035
    bd = d * .58
    # A continuous top surface with actual openings, rather than a flat painted bowl.
    box('rear_drainboard', (0, d / 2 - .065, h - .015), (w, .13, .03))
    box('front_rim', (0, -d / 2 + .045, h - .015), (w, .09, .03))
    for i in range(bowls + 1):
        x = -w / 2 + .025 + i * (w - .05) / bowls
        box('side_rim', (x, -.02, h - .015), (.05, d - .12, .03))
    for i in range(bowls):
        x = (i - (bowls - 1) / 2) * (w - .05) / bowls
        box('basin_bottom', (x, -.025, h - .19), (bowlw, bd, .014), 'dark_steel')
        for sx in (-1, 1):
            box('basin_side', (x + sx * bowlw / 2, -.025, h - .1), (.012, bd, .18))
        for sy in (-1, 1):
            box('basin_side', (x, -.025 + sy * bd / 2, h - .1), (bowlw, .012, .18))
        cyl('drain', (x, -.025, h - .179), .028, .003, 'black')
        pts = [(x, d / 2 - .08, h), (x, d / 2 - .08, h + .14)]
        for k in range(13):
            a = k * math.pi / 12
            pts.append((x, d / 2 - .15 + .07 * math.cos(a), h + .14 + .07 * math.sin(a)))
        pts.append((x, d / 2 - .22, h + .1))
        pipe('faucet', pts)
        cyl('tap_base', (x, d / 2 - .08, h + .007), .026, .014)


def build(name, size):
    w, d, h = size
    if name.startswith('table_2_glass_'):
        frame = {'w': 'oak', 'i': 'black', 'm': 'steel'}[name[-1]]
        box('glass_top', (0, 0, h - .008), (w, d, .016), 'glass', .005)
        for x in (-w / 2 + .07, w / 2 - .07):
            for y in (-d / 2 + .07, d / 2 - .07):
                box('table_leg', (x, y, (h - .018) / 2), (.026, .026, h - .018), frame)
                cyl('rubber_support', (x, y, h - .02), .019, .008, 'black')
        for sy in (-1, 1):
            box('top_frame', (0, sy * (d / 2 - .07), h - .045), (w - .11, .022, .035), frame)
        for sx in (-1, 1):
            box('top_frame', (sx * (w / 2 - .07), 0, h - .045), (.022, d - .11, .035), frame)
    elif name in ('bar_sink', 'hand_sink', 'sink_2'):
        sink(w, d, h, 2 if name == 'sink_2' else 1)
        if name == 'bar_sink':
            box('pitcher_rinser', (w * .28, d * .3, h + .005), (.1, .1, .018), 'black')
    elif name in ('storage_shelf', 'wall_shelf'):
        for x in (-w / 2 + .018, w / 2 - .018):
            for y in (-d / 2 + .018, d / 2 - .018):
                box('shelf_post', (x, y, h / 2), (.036, .036, h))
        for i in range(4 if name == 'storage_shelf' else 2):
            z = .05 + i * (h - .08) / (3 if name == 'storage_shelf' else 1)
            box('shelf_tray', (0, 0, z), (w, d, .025))
            for x in (-w * .28, w * .08):
                box('coffee_package', (x, .02, z + .09), (.12, min(d * .5, .18), .15), 'paper')
    elif name == 'waste_bin':
        box('bin_body', (0, 0, h * .47), (w - .01, d - .01, h * .94))
        box('closed_lid', (0, 0, h - .018), (w, d, .036), 'black')
        box('foot_pedal', (0, -d / 2 + .025, .04), (w * .4, .04, .025), 'black')
    else:
        cabinet(w, d, h, 2 if name == 'table_fridge' else 1, name not in ('fridge_4door', 'freezer'))
        if name == 'fridge_4door':
            for x in (-w / 4, w / 4):
                for z in (h * .3, h * .73):
                    box('insulated_door', (x, -d / 2 + .016, z), (w / 2 - .025, .028, h * .4))
                    handle(x + w * .17, -d / 2 + .005, z, .3)
        if name in ('fridge_4door', 'freezer', 'table_fridge', 'ice_maker', 'dishwasher'):
            for i in range(7):
                box('vent_slot', (-w * .28 + i * w * .09, -d / 2 + .002, .18), (.008, .003, .07), 'black', 0)
            box('digital_control', (-w * .25, -d / 2 + .002, h - .08), (.09, .004, .03), 'blue')
        if name == 'work_oven':
            box('oven_window_frame', (0, -d / 2 + .001, h * .55), (w * .72, .004, h * .47), 'black')
            box('oven_window', (0, -d / 2 - .002, h * .55), (w * .61, .003, h * .35), 'glass')
        if name == 'water_station':
            box('water_dispenser', (-w * .22, 0, h + .22), (w * .4, d * .6, .44), 'white')
            cyl('hot_water_tank', (w * .22, .02, h + .2), w * .19, .4)
            pipe('spout', [(w * .22, -.08, h + .15), (w * .22, -.22, h + .15)], .014, 'black')
        if name == 'blender_station':
            for x in (-w * .24, w * .24):
                box('blender_motor', (x, 0, h + .065), (.19, .2, .13), 'black')
                cyl('blender_jar', (x, 0, h + .26), .075, .26, 'glass')
                cyl('jar_lid', (x, 0, h + .4), .083, .025, 'black')


def export(name, out):
    meshes = []
    for o in list(bpy.context.scene.objects):
        if o.type in ('MESH', 'CURVE'):
            bpy.context.view_layer.objects.active = o
            o.select_set(True)
            bpy.ops.object.convert(target='MESH')
            for mod in list(o.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            meshes.append(o)
            o.select_set(False)
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    # Keep individual named parts/materials for GLB inspection.
    bpy.ops.export_scene.gltf(filepath=str(out / (name + '.glb')), export_format='GLB',
                              use_selection=True, export_yup=True, export_apply=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out / (name + '.blend')))


def four_views(name, out):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(out / (name + '.glb')))
    # Imported GLB is Y-up in data, Blender importer restores Z-up.
    pts = [o.matrix_world @ Vector(v) for o in bpy.context.scene.objects if o.type == 'MESH' for v in o.bound_box]
    mn = Vector(tuple(min(p[i] for p in pts) for i in range(3)))
    mx = Vector(tuple(max(p[i] for p in pts) for i in range(3)))
    dims = mx - mn
    center = (mn + mx) / 2
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 12
    sc.cycles.use_denoising = True
    sc.render.threads_mode = 'FIXED'
    sc.render.threads = 4
    sc.render.resolution_x = sc.render.resolution_y = 384
    sc.render.resolution_percentage = 100
    world = bpy.data.worlds.new('studio')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs[0].default_value = (.65, .7, .75, 1)
    world.node_tree.nodes['Background'].inputs[1].default_value = .45
    sc.world = world
    bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, -.004))
    floor = material('studio_floor', (.62, .64, .66), rough=.7)
    bpy.context.object.data.materials.append(floor)
    radius = max(dims)
    for location, energy, scale in [((-3, -4, 6), 650, 4), ((3, 1, 4), 450, 3), ((-2, 4, 3), 350, 3)]:
        data = bpy.data.lights.new('softbox', 'AREA')
        data.energy, data.shape, data.size = energy, 'DISK', scale
        obj = bpy.data.objects.new('softbox', data)
        sc.collection.objects.link(obj)
        obj.location = Vector(location) * max(.6, radius)
        obj.rotation_euler = (center - obj.location).to_track_quat('-Z', 'Y').to_euler()
    camera = bpy.data.objects.new('camera', bpy.data.cameras.new('camera'))
    sc.collection.objects.link(camera)
    camera.data.type = 'ORTHO'
    camera.data.ortho_scale = max(dims.z, dims.x, dims.y) * 1.28
    sc.camera = camera
    previews = out / 'four_views'
    previews.mkdir(exist_ok=True)
    for side, direction in [('front', (0, -1, .18)), ('back', (0, 1, .18)),
                            ('left', (-1, 0, .18)), ('right', (1, 0, .18))]:
        camera.location = center + Vector(direction) * (radius * 3 + 1)
        camera.rotation_euler = (center - camera.location).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = str(previews / f'{name}_{side}.png')
        bpy.ops.render.render(write_still=True)
    return {'size_mesh': list(dims), 'bottom': mn.z,
            'mesh_parts': len([o for o in sc.objects if o.type == 'MESH']) - 1,
            'views': [f'four_views/{name}_{side}.png' for side in ('front', 'back', 'left', 'right')]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', required=True)
    parser.add_argument('--only', nargs='*')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    records = {}
    for name in args.only or SIZES:
        reset()
        build(name, SIZES[name])
        export(name, out)
        records[name] = {'body_size': SIZES[name], **four_views(name, out)}
        (out / 'manifest.json').write_text(json.dumps(records, indent=2), encoding='utf-8')
        print('MODEL_DONE', name, flush=True)


if __name__ == '__main__':
    main()
