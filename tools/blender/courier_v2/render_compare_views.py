"""Render identical-camera textured studio views of any courier GLB + baked atlas for A/B comparison.

Usage:
  blender -b -P tools/blender/courier_v2/render_compare_views.py -- <glb> <out_dir> <tex_dir>
"""
import os
import sys
import bpy
import bmesh
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
GLB, OUT = argv[0], argv[1]
TEX = argv[2] if len(argv) > 2 else ""
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.abspath(GLB))
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]


def tex_node(nt, name, non_color):
    n = nt.nodes.new("ShaderNodeTexImage")
    n.image = bpy.data.images.load(os.path.join(TEX, name + ".png"), check_existing=True)
    n.image.colorspace_settings.name = "Non-Color" if non_color else "sRGB"
    n.image.alpha_mode = "CHANNEL_PACKED"
    return n


def S(socks, nm):
    return [x for x in socks if x.name == nm and x.enabled][0]


def mix(nt, kind, fac, a, b, blend="MIX"):
    n = nt.nodes.new("ShaderNodeMix"); n.data_type = kind; n.blend_type = blend
    for sock, v in (("Factor", fac), ("A", a), ("B", b)):
        if isinstance(v, bpy.types.NodeSocket):
            nt.links.new(v, S(n.inputs, sock))
        else:
            S(n.inputs, sock).default_value = v
    return S(n.outputs, "Result")


def mmath(nt, op, a, b):
    n = nt.nodes.new("ShaderNodeMath"); n.operation = op
    for i, v in enumerate((a, b)):
        if isinstance(v, bpy.types.NodeSocket):
            nt.links.new(v, n.inputs[i])
        else:
            n.inputs[i].default_value = v
    return n.outputs[0]


if TEX and os.path.exists(os.path.join(TEX, "courier_detail.png")):
    for o in meshes:
        for slot in o.material_slots:
            m = slot.material
            visor = "visor" in m.name
            m = m.copy(); slot.material = m
            nt = m.node_tree
            bsdf = [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"][0]
            vc = nt.nodes.new("ShaderNodeVertexColor")
            det = tex_node(nt, "courier_detail", True)
            nor = tex_node(nt, "courier_normal", True)
            orm = tex_node(nt, "courier_orm", True)
            sd = nt.nodes.new("ShaderNodeSeparateColor"); nt.links.new(det.outputs["Color"], sd.inputs[0])
            so = nt.nodes.new("ShaderNodeSeparateColor"); nt.links.new(orm.outputs["Color"], so.inputs[0])
            if visor:
                rgb = nt.nodes.new("ShaderNodeRGB"); rgb.outputs[0].default_value = (0.006, 0.008, 0.013, 1)
                base = rgb.outputs[0]
            else:
                base = vc.outputs["Color"]
            mot = mmath(nt, "MULTIPLY_ADD", sd.outputs["Red"], 0.2); mot.node.inputs[2].default_value = 0.9
            b1 = mix(nt, "RGBA", 1.0, base, (1, 1, 1, 1), "MULTIPLY")
            mc = nt.nodes.new("ShaderNodeCombineColor")
            for i in range(3):
                nt.links.new(mot, mc.inputs[i])
            nt.links.new(mc.outputs[0], S(b1.node.inputs, "B"))
            tgt = mix(nt, "RGBA", so.outputs["Blue"], (0.50, 0.475, 0.44, 1), (0.055, 0.06, 0.075, 1))
            fac_n = mmath(nt, "MULTIPLY_ADD", so.outputs["Blue"], -0.2); fac_n.node.inputs[2].default_value = 0.55
            wf = mmath(nt, "MULTIPLY", sd.outputs["Green"], fac_n)
            b2 = mix(nt, "RGBA", wf, b1, tgt)
            b3 = mix(nt, "RGBA", 1.0, b2, (1, 1, 1, 1), "MULTIPLY")
            ac = nt.nodes.new("ShaderNodeCombineColor")
            for i in range(3):
                nt.links.new(so.outputs["Red"], ac.inputs[i])
            nt.links.new(ac.outputs[0], S(b3.node.inputs, "B"))
            nt.links.new(b3, bsdf.inputs["Base Color"])
            nt.links.new(so.outputs["Green"], bsdf.inputs["Roughness"])
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nt.links.new(nor.outputs["Color"], nm.inputs["Color"])
            geo = nt.nodes.new("ShaderNodeNewGeometry")
            r = so.outputs["Green"]
            shell = mmath(nt, "MULTIPLY", mmath(nt, "GREATER_THAN", r, 0.32), mmath(nt, "LESS_THAN", r, 0.55))
            shell = mmath(nt, "MULTIPLY", shell, mmath(nt, "SUBTRACT", 1.0, so.outputs["Blue"]))
            nmix = mix(nt, "VECTOR", mmath(nt, "MULTIPLY", shell, 0.7), nm.outputs["Normal"], geo.outputs["Normal"])
            nt.links.new(nmix, bsdf.inputs["Normal"])
            nt.links.new(base, bsdf.inputs["Emission Color"])
            nt.links.new(mmath(nt, "MULTIPLY", sd.outputs["Blue"], 1.5), bsdf.inputs["Emission Strength"])
            # Metallic sheen on gleaming chrome pistons (roughness < 0.22 and not visor)
            if not visor:
                is_chrome = mmath(nt, "LESS_THAN", r, 0.22)
                nt.links.new(mmath(nt, "MULTIPLY", is_chrome, 0.85), bsdf.inputs["Metallic"])
            else:
                bsdf.inputs["Metallic"].default_value = 0.0
            bsdf.inputs["Coat Weight"].default_value = 0.0

sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
sc.view_settings.view_transform = "AgX"
w = bpy.data.worlds.new("StudioWorld")
sc.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.085, 0.095, 0.12, 1.0)
bm_fl = bmesh.new()
bmesh.ops.create_circle(bm_fl, cap_ends=True, radius=1.8, segments=64)
me_fl = bpy.data.meshes.new("floor")
bm_fl.to_mesh(me_fl)
bm_fl.free()
fl = bpy.data.objects.new("floor", me_fl)
sc.collection.objects.link(fl)
fm = bpy.data.materials.new("floor_mat")
fm.use_nodes = True
fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.035, 0.04, 0.05, 1)
me_fl.materials.append(fm)

for n, loc, e, sz, col in (
    ("key",  (2.4, -3.2, 3.0),  520, 1.8, (1.00, 0.99, 0.96)),
    ("fill", (-2.6, -2.0, 1.8), 185, 2.2, (0.82, 0.90, 1.00)),
    ("rim",  (-1.0, 3.0, 2.6),  480, 1.5, (0.95, 0.98, 1.00)),
):
    ld = bpy.data.lights.new(n, "AREA")
    ld.energy, ld.size, ld.color = e, sz, col
    lo = bpy.data.objects.new(n, ld)
    lo.location = loc
    lo.rotation_mode = "QUATERNION"
    lo.rotation_quaternion = (Vector((0, 0, 0.95)) - Vector(loc)).to_track_quat("-Z", "Y")
    sc.collection.objects.link(lo)

cd = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cd)
sc.collection.objects.link(cam)
sc.camera = cam


def shoot(fname, loc, tgt, ortho=False, lens=75, res=(720, 1080)):
    sc.render.resolution_x, sc.render.resolution_y = res
    cd.type = "ORTHO" if ortho else "PERSP"
    cd.ortho_scale = 2.05
    cd.lens = lens
    cd.clip_start = 0.01
    cam.location = loc
    cam.rotation_mode = "QUATERNION"
    cam.rotation_quaternion = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y")
    sc.render.filepath = os.path.join(OUT, fname)
    bpy.ops.render.render(write_still=True)


shoot("front.png",   (0.0, -4.0, 0.90),  (0, 0, 0.90), ortho=True)
shoot("side.png",    (-4.0, 0.0, 0.90),  (0, 0, 0.90), ortho=True)
shoot("3q.png",      (-2.2, -3.0, 1.15), (0, 0, 0.90), lens=72)
shoot("3q_back.png", (2.2, 3.0, 1.22),   (0, 0, 0.95), lens=72)
shoot("hand_out.png",(0.56, -0.44, 0.90),(0.19, -0.01, 0.81), lens=82, res=(720, 720))
for o in meshes:
    o.hide_render = o.name.split(".")[0] not in ("arm_l",)
shoot("hand_palm.png", (-0.05, -0.12, 0.80), (0.19, -0.005, 0.80), lens=60, res=(720, 720))
for o in meshes:
    o.hide_render = False
shoot("forearm.png", (0.62, -0.50, 1.06), (0.19, 0.0, 0.98), lens=70, res=(720, 720))
shoot("knee.png",    (-0.45, -0.75, 0.62),(0.09, 0.0, 0.47), lens=80, res=(720, 720))
shoot("shoes.png",   (-0.62, -0.82, 0.24),(0.0, -0.04, 0.12), lens=75, res=(720, 540))
print("COMPARE RENDERS DONE:", OUT)
