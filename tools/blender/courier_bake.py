"""Texture bake for the courier (called by build_courier_hero.py when COURIER_BAKE is set).

One shared UV atlas for the six game meshes. Hands, forearms, legs and shoes get more texels
(the player sees them all the time in first person); the head and chest get fewer. Baked from
the hi-res Sub-D parts onto the game parts (selected-to-active, one view group at a time so a
leg never bakes onto an arm):

  courier_detail.png  R    mottle: x0.9..x1.1 (0.5 = x1), a faint variation on the shell plates.
                      G    edge wear: rubbed convex edges of the shell and undersuit.
                      B    glow mask: the band accents (Still, Drift, Rush, Redline).
                      (Hue is not baked: the shader takes it from the vertex colours, whose
                      boundaries stay crisp where a 1024 atlas would stair-step them.)
  courier_normal.png  RGB  tangent-space normal (OpenGL, +Y up, as Godot reads it): panel
                           gaps, grooves and a very low surface ripple on the shell.
  courier_orm.png     R    ambient occlusion (short range: gaps and seams, not the pose).
                      G    roughness: satin shell, matte undersuit, glossy visor.
                      B    fabric mask (where the shader lays a fine woven detail).
                      A    grip mask (palms, finger pads, soles: knurled rubber detail).

Fine detail (the weave and the knurl) is far below the atlas's texel size, so it is drawn by
the shader as a tiling pattern under these masks (shaders/courier.gdshader).
"""
import math
import os

import bpy
import numpy as np
from mathutils import Vector

# UV area per view group, relative to an even texel density. First-person pieces up.
GROUP_SCALE = {"arm_l": 1.45, "arm_r": 1.45, "leg_l": 1.2, "leg_r": 1.2, "body": 0.62, "head": 0.55}

# kind -> (roughness, glow, fabric, grip)
KIND = {
    "shell":  (0.36, 0.0, 0.0, 0.0),
    "trim":   (0.48, 0.0, 0.0, 0.0),   # concrete / secondary plates
    "fabric": (0.86, 0.0, 1.0, 0.0),
    "gap":    (0.92, 0.0, 0.0, 0.0),
    "metal":  (0.30, 0.0, 0.0, 0.0),
    "chrome": (0.14, 0.0, 0.0, 0.0),
    "accent": (0.30, 1.0, 0.0, 0.0),
    "visor":  (0.04, 0.0, 0.0, 0.0),
    "grip":   (0.95, 0.0, 0.0, 1.0),
}
PALETTE_KIND = {
    "bone": "shell", "bone_hi": "shell", "concrete": "trim", "ink": "fabric", "graphite": "fabric",
    "ink_deep": "gap", "gunmetal": "metal", "chrome": "chrome",
    "still": "accent", "drift": "accent", "rush": "accent", "redline": "accent",
}
VISOR_UV_SCALE = 2.5  # extra texel length for the visor's islands
VISOR_RGB = (0.006, 0.008, 0.013)  # linear; a hair of blue so it isn't a dead hole


def _nearest_key(rgb, colors):
    best, bd = None, 1e9
    for k, c in colors.items():
        d = sum((a - b) ** 2 for a, b in zip(rgb, c))
        if d < bd:
            best, bd = k, d
    return best


def classify_hi(obj, colors, wrist_z):
    """Write a per-corner "Mat" attribute (roughness, glow, fabric, grip) on a hi-res part,
    and recolour the visor's corners to its real colour."""
    me = obj.data
    col = me.color_attributes["Col"]
    mat_attr = me.color_attributes.new(name="Mat", type="FLOAT_COLOR", domain="CORNER")
    grip_attr = me.color_attributes.new(name="Grip", type="FLOAT_COLOR", domain="CORNER")
    name = obj.name.lower()
    is_hand = "hand" in name
    is_shoe = any(s in name for s in ("shoe", "sole", "sneak", "midsole", "outsole", "toe", "heel"))
    side = 1.0 if ("left" in name or name.endswith("_l")) else -1.0
    mw = obj.matrix_world
    for p in me.polygons:
        li = p.loop_indices[0]
        rgb = tuple(col.data[li].color[:3])
        mat = me.materials[p.material_index] if me.materials else None
        if mat is not None and "visor" in mat.name:
            kind = "visor"
        else:
            kind = PALETTE_KIND.get(_nearest_key(rgb, colors), "shell")
        c = mw @ p.center
        n = (mw.to_3x3() @ p.normal).normalized()
        # Palms and finger pads face the body's centre line (the dorsal side faces out, +sx).
        # Only the dark glove: the white finger shells stay smooth plastic.
        if is_hand and c.z < wrist_z - 0.004 and n.x * side < -0.35 and kind in ("fabric", "gap"):
            kind = "grip"
        # Soles: the down-facing skin of the shoe.
        if c.z < 0.045 and n.z < -0.55 and (is_shoe or "leg" in name or "foot" in name):
            kind = "grip"
        r, gl, fa, gr = KIND[kind]
        for li in p.loop_indices:
            mat_attr.data[li].color = (r, gl, fa, 1.0)
            grip_attr.data[li].color = (gr, gr, gr, 1.0)
            if kind == "visor":
                col.data[li].color = (*VISOR_RGB, 1.0)
    return obj


def _sock(sockets, name):
    """The enabled socket called name (Mix nodes keep one hidden socket per data type)."""
    return [x for x in sockets if x.name == name and x.enabled][0]


def _bake_material(name):
    """Hi-res bake material. Its Emission output is switched per pass; its BSDF normal carries
    a faint ripple on the shell for the normal bake."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nodes, links = nt.nodes, nt.links
    for n in list(nodes):
        nodes.remove(n)
    out = nodes.new("ShaderNodeOutputMaterial")
    col = nodes.new("ShaderNodeVertexColor"); col.layer_name = "Col"
    mat = nodes.new("ShaderNodeVertexColor"); mat.layer_name = "Mat"
    grip = nodes.new("ShaderNodeVertexColor"); grip.layer_name = "Grip"
    sep = nodes.new("ShaderNodeSeparateColor"); links.new(mat.outputs["Color"], sep.inputs[0])
    # shell weight: smooth plates are where roughness is low and nothing else is set
    tex = nodes.new("ShaderNodeTexCoord")
    # Mottling: two octaves of very low-contrast noise in object space.
    nz = nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 26.0
    nz.inputs["Detail"].default_value = 3.0
    links.new(tex.outputs["Object"], nz.inputs["Vector"])
    # Edge finder: the Bevel node's rounded normal against the true one.
    bev = nodes.new("ShaderNodeBevel"); bev.samples = 8; bev.inputs["Radius"].default_value = 0.0035
    geo = nodes.new("ShaderNodeNewGeometry")
    dot = nodes.new("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
    links.new(bev.outputs["Normal"], dot.inputs[0]); links.new(geo.outputs["Normal"], dot.inputs[1])
    edge = nodes.new("ShaderNodeMapRange")  # 1 at edges
    edge.inputs["From Min"].default_value = 0.995; edge.inputs["From Max"].default_value = 0.93
    links.new(dot.outputs["Value"], edge.inputs["Value"])
    # Break the wear up so it reads as rubbed, not as a uniform outline.
    wn = nodes.new("ShaderNodeTexNoise"); wn.inputs["Scale"].default_value = 70.0
    wn.inputs["Detail"].default_value = 6.0
    links.new(tex.outputs["Object"], wn.inputs["Vector"])
    wr = nodes.new("ShaderNodeMapRange")
    wr.inputs["From Min"].default_value = 0.42; wr.inputs["From Max"].default_value = 0.62
    links.new(wn.outputs["Fac"], wr.inputs["Value"])
    wear = nodes.new("ShaderNodeMath"); wear.operation = "MULTIPLY"; wear.use_clamp = True
    links.new(edge.outputs["Result"], wear.inputs[0]); links.new(wr.outputs["Result"], wear.inputs[1])
    # Shell mask: roughness channel < 0.5 and not accent/visor/metal -> use attribute ranges.
    # (shell 0.36, trim 0.48: both get mottling and wear; metal 0.30/accent 0.30/visor 0.04 don't.)
    sh_lo = nodes.new("ShaderNodeMath"); sh_lo.operation = "GREATER_THAN"; sh_lo.inputs[1].default_value = 0.33
    links.new(sep.outputs["Red"], sh_lo.inputs[0])
    sh_hi = nodes.new("ShaderNodeMath"); sh_hi.operation = "LESS_THAN"; sh_hi.inputs[1].default_value = 0.6
    links.new(sep.outputs["Red"], sh_hi.inputs[0])
    shell = nodes.new("ShaderNodeMath"); shell.operation = "MULTIPLY"
    links.new(sh_lo.outputs[0], shell.inputs[0]); links.new(sh_hi.outputs[0], shell.inputs[1])
    fab = sep.outputs["Blue"]

    # Mottle: x(0.955..1.03) on the shell plates only.
    mot = nodes.new("ShaderNodeMapRange")
    mot.inputs["To Min"].default_value = 0.955; mot.inputs["To Max"].default_value = 1.03
    links.new(nz.outputs["Fac"], mot.inputs["Value"])
    mot_sh = nodes.new("ShaderNodeMix"); mot_sh.data_type = "FLOAT"
    links.new(shell.outputs[0], _sock(mot_sh.inputs, "Factor"))
    _sock(mot_sh.inputs, "A").default_value = 1.0
    links.new(mot.outputs["Result"], _sock(mot_sh.inputs, "B"))

    # Normal: ripple on the shell (very low) so the satin highlight isn't perfectly CG-flat.
    rip = nodes.new("ShaderNodeTexNoise"); rip.inputs["Scale"].default_value = 55.0
    rip.inputs["Detail"].default_value = 2.0
    links.new(tex.outputs["Object"], rip.inputs["Vector"])
    bump = nodes.new("ShaderNodeBump"); bump.inputs["Distance"].default_value = 0.0004
    rs = nodes.new("ShaderNodeMath"); rs.operation = "MULTIPLY"; rs.inputs[1].default_value = 0.06
    links.new(shell.outputs[0], rs.inputs[0])
    links.new(rs.outputs[0], bump.inputs["Strength"])
    links.new(rip.outputs["Fac"], bump.inputs["Height"])
    bsdf = nodes.new("ShaderNodeBsdfDiffuse")
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    emit = nodes.new("ShaderNodeEmission")
    # Detail: R mottle (0.5 = x1.0, range x0.9..x1.1), G edge wear (shell and undersuit),
    # B glow mask. Hue stays in the vertex colours, whose boundaries are crisp at any distance.
    menc = nodes.new("ShaderNodeMapRange")
    menc.inputs["From Min"].default_value = 0.9; menc.inputs["From Max"].default_value = 1.1
    links.new(_sock(mot_sh.outputs, "Result"), menc.inputs["Value"])
    wk = nodes.new("ShaderNodeMath"); wk.operation = "ADD"; wk.use_clamp = True
    links.new(shell.outputs[0], wk.inputs[0]); links.new(fab, wk.inputs[1])
    wt = nodes.new("ShaderNodeMath"); wt.operation = "MULTIPLY"; wt.use_clamp = True
    links.new(wear.outputs[0], wt.inputs[0]); links.new(wk.outputs[0], wt.inputs[1])
    det = nodes.new("ShaderNodeCombineColor")
    links.new(menc.outputs["Result"], det.inputs[0])
    links.new(wt.outputs[0], det.inputs[1])
    links.new(sep.outputs["Green"], det.inputs[2])
    links.new(emit.outputs[0], out.inputs["Surface"])
    return m, {"out": out, "emit": emit, "bsdf": bsdf, "detail": det.outputs["Color"],
               "mat": mat.outputs["Color"], "grip": grip.outputs["Color"]}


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
    """Texels covered by obj's UV triangles (the mesh is triangulated)."""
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
        inside = (l1 >= -0.02) & (l2 >= -0.02) & (1 - l1 - l2 >= -0.02)
        m[y0:y1 + 1, x0:x1 + 1] |= inside
    return m


def unwrap(final_meshes):
    """Smart-project each game mesh, even out texel density across all six, scale the
    first-person groups up, and pack them into one 0..1 atlas."""
    bpy.ops.object.select_all(action="DESELECT")
    for o in final_meshes:
        o.select_set(True)
        while o.data.uv_layers:
            o.data.uv_layers.remove(o.data.uv_layers[0])
        o.data.uv_layers.new(name="UVMap")
    bpy.context.view_layer.objects.active = final_meshes[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(58), island_margin=0.0, area_weight=0.0,
                             correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")
    for o in final_meshes:
        s = GROUP_SCALE.get(o.name, 1.0) ** 0.5  # area factor -> length factor
        uv = o.data.uv_layers[0].data
        buf = np.empty(len(uv) * 2, dtype=np.float32)
        uv.foreach_get("uv", buf)
        buf = buf.reshape(-1, 2) * s
        # The visor is a coarse overlay whose smooth curvature lives in the normal map: give it
        # more texels than the rest of the head so the glass reads smooth.
        for p in o.data.polygons:
            m = o.data.materials[p.material_index] if o.data.materials else None
            if m is not None and "visor" in m.name:
                for li in p.loop_indices:
                    buf[li] *= VISOR_UV_SCALE
        uv.foreach_set("uv", buf.ravel())
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION", margin=0.006,
                            shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")


def run(final_meshes, hires_parts, colors, wrist_z, out_dir, size=2048, out_size=1024):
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
    except Exception as e:  # CPU is fine, just slower
        print("bake: GPU unavailable:", e)
    sc.cycles.use_denoising = False
    if sc.world is None:
        sc.world = bpy.data.worlds.new("BakeWorld")
    sc.world.light_settings.distance = 0.035  # AO reach: gaps and seams, not the whole pose

    # Game meshes: triangulate so the shipped tangent basis is the baked one.
    for o in final_meshes:
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        tm = o.modifiers.new("Tri", "TRIANGULATE")
        tm.quad_method = "FIXED"
        tm.keep_custom_normals = True
        # The armature modifier must stay last and unapplied.
        bpy.ops.object.modifier_move_to_index(modifier="Tri", index=0)
        bpy.ops.object.modifier_apply(modifier="Tri")
    unwrap(final_meshes)

    bake_mat, N = _bake_material("courier_bake_hi")
    nt = bake_mat.node_tree
    hi_all = [o for objs in hires_parts.values() for o in objs]
    for o in hi_all:
        classify_hi(o, colors, wrist_z)
        o.data.materials.clear()
        o.data.materials.append(bake_mat)
        for p in o.data.polygons:
            p.material_index = 0
    # Each game mesh gets a throwaway material slot holding the bake target node.
    saved = {o.name: list(o.data.materials) for o in final_meshes}
    tgt_mat = bpy.data.materials.new("courier_bake_target")
    tgt_mat.use_nodes = True
    for o in final_meshes:
        idx = [p.material_index for p in o.data.polygons]
        o["_mat_idx"] = idx
        o.data.materials.clear()
        o.data.materials.append(tgt_mat)

    group_of = {o.name: o for o in final_meshes}
    # Which group owns each texel: its own islands first, then grown outward over the margin,
    # so one group's bake margin never paints over another group's islands.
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
    np.save(os.path.join(out_dir, "_owner.npy"), owner) if os.environ.get("COURIER_BAKE_DEBUG") else None

    img = _new_img("bake_tmp", size, alpha=True)
    _set_target(final_meshes, img)
    for o in final_meshes:  # the game meshes must not shadow or occlude the hi-res surface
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
            kw = dict(type=ptype, use_selected_to_active=True, cage_extrusion=0.0025,
                      max_ray_distance=0.007, margin=16, margin_type="EXTEND", use_clear=True,
                      target="IMAGE_TEXTURES")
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

    detail = bake_pass("EMIT", 16, emit_from(N["detail"]))
    mats = bake_pass("EMIT", 4, emit_from(N["mat"]))
    grip = bake_pass("EMIT", 4, emit_from(N["grip"]))
    normal = bake_pass("NORMAL", 16, bsdf_out)
    ao = bake_pass("AO", 128, bsdf_out)
    empty = owner < 0
    detail[empty] = (0.5, 0.0, 0.0, 1.0)
    normal[empty] = (0.5, 0.5, 1.0, 1.0)
    ao[empty] = 1.0
    for o in final_meshes:
        o.visible_diffuse = o.visible_glossy = o.visible_shadow = o.visible_transmission = True

    # Restore the game meshes' own materials.
    for o in final_meshes:
        o.data.materials.clear()
        for m in saved[o.name]:
            o.data.materials.append(m)
        for p, i in zip(o.data.polygons, o["_mat_idx"]):
            p.material_index = i
        del o["_mat_idx"]

    def srgb(x):
        x = np.clip(x, 0.0, 1.0)
        return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055)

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
        im.pixels.foreach_set(np.clip(rgba, 0, 1).astype(np.float32).ravel())
        im.filepath_raw = os.path.join(out_dir, name + ".png")
        im.file_format = "PNG"
        sc.render.image_settings.color_depth = "8"
        im.save()
        print("bake: wrote", im.filepath_raw, n)

    # AO: keep it soft so gaps darken without blotching the plates.
    ao_c = 1.0 - (1.0 - ao[..., 0]) * 0.85
    d_rgba = np.dstack([detail[..., 0], detail[..., 1], detail[..., 2], np.ones_like(ao_c)])
    n_rgba = np.dstack([normal[..., 0], normal[..., 1], normal[..., 2], np.ones_like(ao_c)])
    o_rgba = np.dstack([ao_c, mats[..., 0], mats[..., 2], grip[..., 0]])
    save("courier_detail", d_rgba)
    save("courier_normal", n_rgba)
    save("courier_orm", o_rgba)
    bpy.data.images.remove(img)
    sc.render.engine = "BLENDER_EEVEE"
