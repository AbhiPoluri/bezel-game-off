"""Render identical-camera studio JPEG views of any character GLB (+ optional baked atlas)
for side-by-side comparison of default courier.glb, courier_v2.glb, and courier_sdf.glb.

Usage:
  /opt/homebrew/bin/blender -b -P tools/blender/courier_sdf/render_compare_sdf.py -- \\
      <glb_path> <out_dir> [tex_dir] [--sdf]
"""
import os
import sys
import bpy
import bmesh
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
GLB = argv[0]
OUT = argv[1]
TEX = argv[2] if len(argv) > 2 and not argv[2].startswith("--") else ""
IS_SDF = "--sdf" in argv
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
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = kind
    n.blend_type = blend
    for sock, v in (("Factor", fac), ("A", a), ("B", b)):
        if isinstance(v, bpy.types.NodeSocket):
            nt.links.new(v, S(n.inputs, sock))
        else:
            S(n.inputs, sock).default_value = v
    return S(n.outputs, "Result")


def mmath(nt, op, a, b):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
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
            m = m.copy()
            slot.material = m
            nt = m.node_tree
            bsdf = [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"][0]
            vc = nt.nodes.new("ShaderNodeVertexColor")
            det = tex_node(nt, "courier_detail", True)
            nor = tex_node(nt, "courier_normal", True)
            orm = tex_node(nt, "courier_orm", True)
            sd = nt.nodes.new("ShaderNodeSeparateColor")
            nt.links.new(det.outputs["Color"], sd.inputs[0])
            so = nt.nodes.new("ShaderNodeSeparateColor")
            nt.links.new(orm.outputs["Color"], so.inputs[0])

            if visor:
                rgb = nt.nodes.new("ShaderNodeRGB")
                rgb.outputs[0].default_value = (0.006, 0.008, 0.013, 1.0)
                base = rgb.outputs[0]
            else:
                base = vc.outputs["Color"]

            # Mottle
            mot = mmath(nt, "MULTIPLY_ADD", sd.outputs["Red"], 0.2)
            mot.node.inputs[2].default_value = 0.9
            mc = nt.nodes.new("ShaderNodeCombineColor")
            for i in range(3):
                nt.links.new(mot, mc.inputs[i])
            b1 = mix(nt, "RGBA", 1.0, base, mc.outputs[0], "MULTIPLY")

            if IS_SDF:
                # Matte-to-satin laboratory plastic: AO only, zero wear, zero glow
                ac = nt.nodes.new("ShaderNodeCombineColor")
                for i in range(3):
                    nt.links.new(so.outputs["Red"], ac.inputs[i])
                b3 = mix(nt, "RGBA", 1.0, b1, ac.outputs[0], "MULTIPLY")
                nt.links.new(b3, bsdf.inputs["Base Color"])
                nt.links.new(so.outputs["Green"], bsdf.inputs["Roughness"])
                nm = nt.nodes.new("ShaderNodeNormalMap")
                nt.links.new(nor.outputs["Color"], nm.inputs["Color"])
                nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
                bsdf.inputs["Metallic"].default_value = 0.0
                bsdf.inputs["Emission Strength"].default_value = 0.0
                if "Coat Weight" in bsdf.inputs:
                    bsdf.inputs["Coat Weight"].default_value = 0.04
            else:
                tgt = mix(nt, "RGBA", so.outputs["Blue"], (0.50, 0.475, 0.44, 1), (0.055, 0.06, 0.075, 1))
                fac_n = mmath(nt, "MULTIPLY_ADD", so.outputs["Blue"], -0.2)
                fac_n.node.inputs[2].default_value = 0.55
                wf = mmath(nt, "MULTIPLY", sd.outputs["Green"], fac_n)
                b2 = mix(nt, "RGBA", wf, b1, tgt)
                ac = nt.nodes.new("ShaderNodeCombineColor")
                for i in range(3):
                    nt.links.new(so.outputs["Red"], ac.inputs[i])
                b3 = mix(nt, "RGBA", 1.0, b2, ac.outputs[0], "MULTIPLY")
                nt.links.new(b3, bsdf.inputs["Base Color"])
                nt.links.new(so.outputs["Green"], bsdf.inputs["Roughness"])
                nm = nt.nodes.new("ShaderNodeNormalMap")
                nt.links.new(nor.outputs["Color"], nm.inputs["Color"])
                nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
                nt.links.new(base, bsdf.inputs["Emission Color"])
                nt.links.new(mmath(nt, "MULTIPLY", sd.outputs["Blue"], 1.2), bsdf.inputs["Emission Strength"])
                bsdf.inputs["Metallic"].default_value = 0.0
                if "Coat Weight" in bsdf.inputs:
                    bsdf.inputs["Coat Weight"].default_value = 0.0

sc_b = bpy.context.scene
sc_b.render.engine = "BLENDER_EEVEE"
sc_b.view_settings.view_transform = "AgX"
sc_b.render.image_settings.file_format = "JPEG"
sc_b.render.image_settings.quality = 88

w = bpy.data.worlds.new("StudioWorld")
sc_b.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.075, 0.085, 0.105, 1.0)

bm_fl = bmesh.new()
bmesh.ops.create_circle(bm_fl, cap_ends=True, radius=1.8, segments=48)
me_fl = bpy.data.meshes.new("floor")
bm_fl.to_mesh(me_fl)
bm_fl.free()
m_fl = bpy.data.materials.new("floor_mat")
m_fl.use_nodes = True
m_fl.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.032, 0.036, 0.045, 1.0)
m_fl.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.88
me_fl.materials.append(m_fl)
fl = bpy.data.objects.new("floor", me_fl)
fl.location = (0, 0, -0.001)
sc_b.collection.objects.link(fl)

for n, loc, e, sz, col in (
    ("key",  (2.4, -3.2, 3.0),  500, 1.8, (1.00, 0.99, 0.96)),
    ("fill", (-2.6, -2.0, 1.8), 180, 2.2, (0.82, 0.90, 1.00)),
    ("rim",  (-1.0,  3.0, 2.6), 440, 1.5, (0.95, 0.98, 1.00)),
):
    ld = bpy.data.lights.new(n, "AREA")
    ld.energy, ld.size, ld.color = e, sz, col
    lo = bpy.data.objects.new(n, ld)
    lo.location = loc
    lo.rotation_mode = "QUATERNION"
    lo.rotation_quaternion = (Vector((0, 0, 0.95)) - Vector(loc)).to_track_quat("-Z", "Y")
    sc_b.collection.objects.link(lo)

cd = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cd)
sc_b.collection.objects.link(cam)
sc_b.camera = cam


def shoot(fname, loc, tgt, ortho=False, ortho_scale=2.05, lens=75, res=(540, 820)):
    sc_b.render.resolution_x, sc_b.render.resolution_y = res
    cd.type = "ORTHO" if ortho else "PERSP"
    cd.clip_start = 0.01
    if ortho:
        cd.ortho_scale = ortho_scale
    else:
        cd.lens = lens
    cam.location = loc
    cam.rotation_mode = "QUATERNION"
    cam.rotation_quaternion = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y")
    sc_b.render.filepath = os.path.join(OUT, fname)
    bpy.ops.render.render(write_still=True)


shoot("front.jpg",      (0.0, -4.0, 0.88), (0, 0, 0.88), ortho=True)
shoot("side.jpg",       (4.0,  0.0, 0.88), (0, 0, 0.88), ortho=True)
shoot("back.jpg",       (0.0,  4.0, 0.88), (0, 0, 0.88), ortho=True)
shoot("3q.jpg",         (-2.2, -3.0, 1.12), (0, 0, 0.88), lens=72)
shoot("head_chest.jpg", (-0.78, -1.25, 1.44), (0, 0, 1.38), lens=80, res=(540, 540))
shoot("hand_watch.jpg", (0.56, -0.44, 0.88), (0.19, -0.01, 0.81), lens=82, res=(540, 540))
shoot("shoes.jpg",      (-0.60, -0.78, 0.22), (0, -0.04, 0.10), lens=75, res=(540, 440))
print("COMPARE RENDERS DONE:", OUT)
