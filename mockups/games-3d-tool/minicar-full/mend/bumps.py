"""구운 요철을 얹어 회색으로 찍기: blender -b --factory-startup -P mend/bumps.py -- <나올 png> r_이름..."""
import bpy, math, os, sys
from mathutils import Vector
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); out, *names = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.read_factory_settings(use_empty=True); s = bpy.context.scene
s.render.engine = 'CYCLES'; s.cycles.samples = 12; s.cycles.use_denoising = False; s.render.resolution_x, s.render.resolution_y = 1500, 420 * len(names); s.view_settings.view_transform = 'Standard'
w = bpy.data.worlds.new('w'); s.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (.6, .68, .8, 1); w.node_tree.nodes['Background'].inputs[1].default_value = .55
for r, k in enumerate(names):
    b = set(s.objects); bpy.ops.import_scene.gltf(filepath=f'{H}/form9/{k}.glb'); o = next(x for x in set(s.objects) - b if x.type == 'MESH'); m = bpy.data.materials.new(k); m.use_nodes = True; t = m.node_tree; i = t.nodes.new('ShaderNodeTexImage'); i.image = bpy.data.images.load(f'{H}/form9/{k}_n.png'); i.image.colorspace_settings.name = 'Non-Color'; n = t.nodes.new('ShaderNodeNormalMap'); t.links.new(i.outputs[0], n.inputs['Color']); p = t.nodes['Principled BSDF']; t.links.new(n.outputs[0], p.inputs['Normal']); p.inputs['Base Color'].default_value = (.5, .5, .5, 1); p.inputs['Roughness'].default_value = .45; o.data.materials.clear(); o.data.materials.append(m)
    for c, a in enumerate((-35, -90, 155)):
        q = o if c == 0 else o.copy(); c and s.collection.objects.link(q); q.parent = None; q.rotation_mode = 'XYZ'; q.rotation_euler = (math.radians(14), 0, 0); from mathutils import Matrix; q.matrix_world = Matrix.Translation((c * 1.15, 0, -r * .966)) @ Matrix.Rotation(math.radians(14), 4, 'X') @ Matrix.Rotation(math.radians(-a), 4, 'Z')
l = bpy.data.objects.new('l', bpy.data.lights.new('l', 'SUN')); l.data.energy = 3; l.rotation_euler = (math.radians(50), 0, math.radians(-35)); s.collection.objects.link(l)
cam = bpy.data.objects.new('c', bpy.data.cameras.new('c')); cam.data.type = 'ORTHO'; cam.data.ortho_scale = max(3.45, .966 * len(names)); s.collection.objects.link(cam); s.camera = cam; cam.location = (1.15, -20, -.483 * (len(names) - 1) + .05); cam.rotation_euler = (math.pi / 2, 0, 0); s.render.filepath = os.path.abspath(out); bpy.ops.render.render(write_still=True)
