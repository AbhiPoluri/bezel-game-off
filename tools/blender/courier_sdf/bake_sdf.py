"""Cycles METAL texture atlas bake for courier_sdf (white crash-test dummy).

Produces the three maps expected by shaders/courier.gdshader:
  courier_detail.png  R = subtle plastic mottle (0.47..0.53), G = 0 (clean, no wear), B = 0 (ZERO glow)
  courier_normal.png  tangent-space normal (OpenGL +Y up) baked from hi-res SDF sculpts
  courier_orm.png     R = short-range AO (accentuates shallow SDF joint grooves & finger webs),
                      G = roughness (0.46 satin-matte plastic, 0.78 joint seams, 0.88 rubber soles),
                      B = 0 (no fabric weave), A = grip mask (shoe outsoles)
"""
import math
import os
import bpy
import numpy as np

# Higher texel density on first-person hands/arms and look-down legs/shoes.
GROUP_SCALE = {"arm_l": 1.45, "arm_r": 1.45, "leg_l": 1.20, "leg_r": 1.20, "body": 0.65, "head": 0.60}


def _new_img(name, size, alpha=False):
    img = bpy.data.images.new(name, size, size, alpha=alpha, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    return img


def _set_target(lo_objs, img):
    for o in lo_objs:
        for m in o.data.materials:
            nt = m.node_tree
            n = nt.nodes.get("BAKE_TARGET")
            if n is None:
                n = nt.nodes.new("ShaderNodeTexImage")
                n.name = "BAKE_TARGET"
            n.image = img
            for x in nt.nodes:
                x.select = False
            n.select = True
            nt.nodes.active = n


def uv_mask(obj, size):
    me = obj.data
    uv = me.uv_layers[0].data
    m = np.zeros((size, size), dtype=bool)
    for p in me.polygons:
        t = np.array([uv[i].uv for i in p.loop_indices], dtype=np.float64) * size
        if len(t) != 3:
            continue
        x0, y0 = np.floor(t.min(axis=0)).astype(int)
        x1, y1 = np.ceil(t.max(axis=0)).astype(int)
        x0, y0 = max(x0, 0), max(y0, 0)
        x1, y1 = min(x1, size - 1), min(y1, size - 1)
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        (ax, ay), (bx, by), (cx, cy) = t
        d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(d) < 1e-12:
            continue
        l1 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / d
        l2 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / d
        inside = (l1 >= -0.02) & (l2 >= -0.02) & (1.0 - l1 - l2 >= -0.02)
        m[y0:y1 + 1, x0:x1 + 1] |= inside
    return m


def unwrap(final_meshes):
    bpy.ops.object.select_all(action="DESELECT")
    for o in final_meshes:
        o.select_set(True)
        while o.data.uv_layers:
            o.data.uv_layers.remove(o.data.uv_layers[0])
        o.data.uv_layers.new(name="UVMap")
    bpy.context.view_layer.objects.active = final_meshes[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(
        angle_limit=math.radians(58), island_margin=0.0, area_weight=0.0,
        correct_aspect=True, scale_to_bounds=False,
    )
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")
    for o in final_meshes:
        s = GROUP_SCALE.get(o.name, 1.0) ** 0.5
        uv = o.data.uv_layers[0].data
        buf = np.empty(len(uv) * 2, dtype=np.float32)
        uv.foreach_get("uv", buf)
        buf = buf.reshape(-1, 2) * s
        uv.foreach_set("uv", buf.ravel())
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(
        rotate=True, scale=True, margin_method="FRACTION", margin=0.006, shape_method="CONCAVE",
    )
    bpy.ops.object.mode_set(mode="OBJECT")


def _make_hi_bake_material():
    m = bpy.data.materials.new("sdf_bake_hi")
    m.use_nodes = True
    nt = m.node_tree
    nodes, links = nt.nodes, nt.links
    for n in list(nodes):
        nodes.remove(n)

    out = nodes.new("ShaderNodeOutputMaterial")
    mat_vc = nodes.new("ShaderNodeVertexColor"); mat_vc.layer_name = "Mat"
    grip_vc = nodes.new("ShaderNodeVertexColor"); grip_vc.layer_name = "Grip"
    tex = nodes.new("ShaderNodeTexCoord")

    # Ultra-subtle matte plastic mottle around 0.50 (zero wear, zero glow)
    nz = nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 28.0
    nz.inputs["Detail"].default_value = 2.0
    links.new(tex.outputs["Object"], nz.inputs["Vector"])
    menc = nodes.new("ShaderNodeMapRange")
    menc.inputs["From Min"].default_value = 0.0
    menc.inputs["From Max"].default_value = 1.0
    menc.inputs["To Min"].default_value = 0.47
    menc.inputs["To Max"].default_value = 0.53
    links.new(nz.outputs["Fac"], menc.inputs["Value"])

    det = nodes.new("ShaderNodeCombineColor")
    links.new(menc.outputs["Result"], det.inputs[0])
    det.inputs[1].default_value = 0.0  # wear = 0 (clean laboratory dummy)
    det.inputs[2].default_value = 0.0  # glow = 0 (never glows)

    bsdf = nodes.new("ShaderNodeBsdfDiffuse")
    emit = nodes.new("ShaderNodeEmission")
    links.new(emit.outputs[0], out.inputs["Surface"])

    return m, {
        "out": out,
        "emit": emit,
        "bsdf": bsdf,
        "detail": det.outputs["Color"],
        "mat": mat_vc.outputs["Color"],
        "grip": grip_vc.outputs["Color"],
    }


def run(final_meshes, hires_parts, out_dir, size=2048, out_size=1024):
    os.makedirs(out_dir, exist_ok=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons.get("cycles")
    try:
        prefs.preferences.compute_device_type = "METAL"
        prefs.preferences.get_devices()
        for d in prefs.preferences.devices:
            d.use = True
        sc.cycles.device = "GPU"
    except Exception as e:
        print("bake_sdf: GPU unavailable, using CPU:", e)
    sc.cycles.use_denoising = False
    if sc.world is None:
        sc.world = bpy.data.worlds.new("BakeWorld")
    sc.world.light_settings.distance = 0.032  # short-range AO for shallow SDF grooves & finger webs

    # Triangulate game meshes before UV unwrap so tangent basis matches Godot's import
    for o in final_meshes:
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        tm = o.modifiers.new("Tri", "TRIANGULATE")
        tm.quad_method = "FIXED"
        tm.keep_custom_normals = True
        bpy.ops.object.modifier_move_to_index(modifier="Tri", index=0)
        bpy.ops.object.modifier_apply(modifier="Tri")
    unwrap(final_meshes)

    bake_mat, N = _make_hi_bake_material()
    nt = bake_mat.node_tree
    hi_all = [o for objs in hires_parts.values() for o in objs]
    for o in hi_all:
        o.data.materials.clear()
        o.data.materials.append(bake_mat)
        for p in o.data.polygons:
            p.material_index = 0

    saved = {o.name: list(o.data.materials) for o in final_meshes}
    tgt_mat = bpy.data.materials.new("sdf_bake_target")
    tgt_mat.use_nodes = True
    for o in final_meshes:
        o["_mat_idx"] = [p.material_index for p in o.data.polygons]
        o.data.materials.clear()
        o.data.materials.append(tgt_mat)

    group_of = {o.name: o for o in final_meshes}
    owner = np.full((size, size), -1, dtype=np.int16)
    for gi, lo in enumerate(group_of.values()):
        owner[uv_mask(lo, size)] = gi
    for _ in range(16):
        grow = owner.copy()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            sh = np.roll(owner, (dy, dx), axis=(0, 1))
            fill = (grow < 0) & (sh >= 0)
            grow[fill] = sh[fill]
        owner = grow

    img = _new_img("bake_tmp", size, alpha=True)
    _set_target(final_meshes, img)
    for o in final_meshes:
        o.visible_diffuse = o.visible_glossy = o.visible_shadow = o.visible_transmission = False

    def bake_pass(ptype, samples, setup):
        setup()
        sc.cycles.samples = samples
        acc = np.zeros((size, size, 4), dtype=np.float32)
        for gi, (g, lo) in enumerate(group_of.items()):
            his = hires_parts.get(g, [])
            for o in bpy.data.objects:
                o.hide_render = not (o in his or o is lo)
            bpy.ops.object.select_all(action="DESELECT")
            for o in his:
                o.select_set(True)
            lo.select_set(True)
            bpy.context.view_layer.objects.active = lo
            kw = dict(
                type=ptype, use_selected_to_active=True, cage_extrusion=0.0030,
                max_ray_distance=0.008, margin=16, margin_type="EXTEND",
                use_clear=True, target="IMAGE_TEXTURES",
            )
            if ptype == "NORMAL":
                kw.update(normal_space="TANGENT", normal_r="POS_X", normal_g="POS_Y", normal_b="POS_Z")
            bpy.ops.object.bake(**kw)
            a = np.empty(size * size * 4, dtype=np.float32)
            img.pixels.foreach_get(a)
            a = a.reshape(size, size, 4)
            sel = owner == gi
            acc[sel] = a[sel]
        for o in bpy.data.objects:
            o.hide_render = False
        return acc

    def emit_from(sock):
        def f():
            nt.links.new(sock, N["emit"].inputs["Color"])
            nt.links.new(N["emit"].outputs[0], N["out"].inputs["Surface"])
        return f

    def bsdf_out():
        nt.links.new(N["bsdf"].outputs[0], N["out"].inputs["Surface"])

    detail = bake_pass("EMIT", 8, emit_from(N["detail"]))
    mats = bake_pass("EMIT", 4, emit_from(N["mat"]))
    grip = bake_pass("EMIT", 4, emit_from(N["grip"]))
    normal = bake_pass("NORMAL", 16, bsdf_out)
    ao = bake_pass("AO", 96, bsdf_out)

    empty = owner < 0
    detail[empty] = (0.5, 0.0, 0.0, 1.0)
    mats[empty] = (0.48, 0.0, 0.0, 1.0)
    grip[empty] = (0.0, 0.0, 0.0, 1.0)
    normal[empty] = (0.5, 0.5, 1.0, 1.0)
    ao[empty] = 1.0

    for o in final_meshes:
        o.visible_diffuse = o.visible_glossy = o.visible_shadow = o.visible_transmission = True
        o.data.materials.clear()
        for m in saved[o.name]:
            o.data.materials.append(m)
        for p, i in zip(o.data.polygons, o["_mat_idx"]):
            p.material_index = i
        del o["_mat_idx"]

    def down(a):
        f = size // out_size
        if f <= 1:
            return a
        return a.reshape(out_size, f, out_size, f, a.shape[-1]).mean(axis=(1, 3))

    def save(name, rgba):
        rgba = down(rgba)
        n = rgba.shape[0]
        im = bpy.data.images.new(name, n, n, alpha=True)
        im.colorspace_settings.name = "Non-Color"
        im.pixels.foreach_set(np.clip(rgba, 0.0, 1.0).astype(np.float32).ravel())
        im.filepath_raw = os.path.join(out_dir, name + ".png")
        im.file_format = "PNG"
        sc.render.image_settings.color_depth = "8"
        im.save()
        bpy.data.images.remove(im)
        print("bake_sdf: wrote", os.path.join(out_dir, name + ".png"), n)

    # Soft, clean AO so joint grooves & finger webs pop without dirtying white plastic
    ao_c = 1.0 - (1.0 - ao[..., 0]) * 0.78
    # Enforce zero wear and zero glow explicitly
    d_rgba = np.dstack([
        detail[..., 0],
        np.zeros_like(ao_c),
        np.zeros_like(ao_c),
        np.ones_like(ao_c),
    ])
    n_rgba = np.dstack([normal[..., 0], normal[..., 1], normal[..., 2], np.ones_like(ao_c)])
    o_rgba = np.dstack([
        ao_c,
        np.clip(mats[..., 0], 0.30, 0.95),
        np.zeros_like(ao_c),  # fabric = 0 (smooth plastic, no cloth weave)
        grip[..., 0],
    ])
    save("courier_detail", d_rgba)
    save("courier_normal", n_rgba)
    save("courier_orm", o_rgba)
    bpy.data.images.remove(img)
    sc.render.engine = "BLENDER_EEVEE"
