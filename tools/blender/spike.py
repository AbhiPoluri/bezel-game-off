# Blender -> glb pipeline spike: a 3-bone chain pointing +X (Blender world), a box per bone,
# each weighted 100% to its bone. Run: blender -b -P tools/blender/spike.py -- out.glb
import bpy, sys
from mathutils import Vector
out = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.read_factory_settings(use_empty=True)
arm_data = bpy.data.armatures.new("rig")
arm = bpy.data.objects.new("rig", arm_data)
bpy.context.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
prev = None
for i in range(3):
    b = arm_data.edit_bones.new("b%d" % i)
    b.head = Vector((i * 0.3, 0, 1))
    b.tail = Vector(((i + 1) * 0.3, 0, 1))
    b.roll = 0
    if prev: b.parent = prev; b.use_connect = True
    prev = b
bpy.ops.object.mode_set(mode="OBJECT")
for i in range(3):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(i * 0.3 + 0.15, 0, 1))
    o = bpy.context.active_object
    o.name = "box%d" % i
    o.scale = (0.14, 0.08, 0.05)
    bpy.ops.object.transform_apply(scale=True)
    vg = o.vertex_groups.new(name="b%d" % i)
    vg.add([v.index for v in o.data.vertices], 1.0, "REPLACE")
    o.parent = arm
    m = o.modifiers.new("arm", "ARMATURE"); m.object = arm
# a marker on Blender -Y (Blender's "front" view looks along +Y, so front faces -Y)
bpy.ops.mesh.primitive_cube_add(size=0.1, location=(0, -0.5, 1))
bpy.context.active_object.name = "front_marker_negY"
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_yup=True, export_skins=True, export_animations=False)
print("WROTE", out)
