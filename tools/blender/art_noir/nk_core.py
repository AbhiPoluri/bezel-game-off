"""Noir kit core: a batched mesh builder, wall frames and the shared procedural materials.

Everything in the kit writes into a MeshBuilder (verts/faces/material slots/face attributes), and one
building becomes one object. No bpy.ops in loops: geometry goes in via from_pydata, so a whole city
builds in seconds and a single building can be exported to .glb as-is.
"""
import math
import bpy
from mathutils import Vector


def srgb(h, k=1.0):
    h = h.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255.0
        out.append((((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92) * k)
    return (*out, 1.0)


GEAR = {"still": "#7ee8dc", "drift": "#ffd21f", "rush": "#8f55ff", "redline": "#e01a2b"}

# Material slot names shared by every kit object (one global material per name).
MATS = ["brick", "stone", "glass", "iron", "bronze", "roof", "stucco", "copper", "wood",
        "neon_still", "neon_drift", "neon_rush", "neon_redline", "neon_amber", "bulb", "sheet",
        "lamp_glass", "brick_dark", "awning", "street", "canopy_glow", "paint", "chrome", "tail",
        "stone_cream", "terra_teal", "sandstone", "brick_bright", "neon_blue"]
MI = {n: i for i, n in enumerate(MATS)}

WIN_ATTRS = ("wlit", "wtemp", "wblind", "wsil")


class MeshBuilder:
    """Accumulates quads/polys with a material slot per face and optional per-face window attributes."""

    def __init__(self):
        self.v = []
        self.f = []
        self.m = []
        self.uv = []      # per face: list of (u,v) per corner, or None
        self.attr = []    # per face: tuple of WIN_ATTRS values

    def face(self, pts, mat, uv=None, attr=(0.0, 0.0, 0.0, 0.0)):
        base = len(self.v)
        self.v.extend(tuple(p) for p in pts)
        self.f.append(tuple(range(base, base + len(pts))))
        self.m.append(MI[mat] if isinstance(mat, str) else mat)
        self.uv.append(uv)
        self.attr.append(attr)

    def box(self, c0, c1, mat, skip=()):
        """Axis-aligned box from min corner c0 to max corner c1. skip: faces to omit ('-z','+z',...)."""
        x0, y0, z0 = c0
        x1, y1, z1 = c1
        P = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
             (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        F = {"-z": (0, 3, 2, 1), "+z": (4, 5, 6, 7), "-y": (0, 1, 5, 4),
             "+y": (2, 3, 7, 6), "-x": (3, 0, 4, 7), "+x": (1, 2, 6, 5)}
        for k, idx in F.items():
            if k not in skip:
                self.face([P[i] for i in idx], mat)

    def obox(self, corners8, mat, skip=()):
        """Box from 8 arbitrary corners in the same order as box()."""
        P = corners8
        F = {"-z": (0, 3, 2, 1), "+z": (4, 5, 6, 7), "-y": (0, 1, 5, 4),
             "+y": (2, 3, 7, 6), "-x": (3, 0, 4, 7), "+x": (1, 2, 6, 5)}
        for k, idx in F.items():
            if k not in skip:
                self.face([P[i] for i in idx], mat)

    def prism(self, poly, z0, z1, mat, cap_top=True, cap_bot=False, side_mat=None):
        """Vertical extrusion of a CCW 2D polygon."""
        n = len(poly)
        sm = side_mat or mat
        for i in range(n):
            a, b = poly[i], poly[(i + 1) % n]
            self.face([(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)], sm)
        if cap_top:
            self.face([(p[0], p[1], z1) for p in poly], mat)
        if cap_bot:
            self.face([(p[0], p[1], z0) for p in reversed(poly)], mat)

    def cylinder(self, cx, cy, r, z0, z1, mat, seg=16, cap_top=True, cap_bot=False, r_top=None):
        rt = r if r_top is None else r_top
        for i in range(seg):
            a0 = 2 * math.pi * i / seg
            a1 = 2 * math.pi * (i + 1) / seg
            self.face([(cx + r * math.cos(a0), cy + r * math.sin(a0), z0),
                       (cx + r * math.cos(a1), cy + r * math.sin(a1), z0),
                       (cx + rt * math.cos(a1), cy + rt * math.sin(a1), z1),
                       (cx + rt * math.cos(a0), cy + rt * math.sin(a0), z1)], mat)
        if cap_top and rt > 0:
            self.face([(cx + rt * math.cos(2 * math.pi * i / seg), cy + rt * math.sin(2 * math.pi * i / seg), z1)
                       for i in range(seg)], mat)
        if cap_bot:
            self.face([(cx + r * math.cos(-2 * math.pi * i / seg), cy + r * math.sin(-2 * math.pi * i / seg), z0)
                       for i in range(seg)], mat)

    def tube(self, pts, r, mat, seg=6, closed=False):
        """Round tube along a 3D polyline (neon, railings, pipes)."""
        pts = [Vector(p) for p in pts]
        n = len(pts)
        if n < 2:
            return
        rings = []
        up0 = Vector((0, 0, 1))
        for i in range(n):
            if closed:
                t = (pts[(i + 1) % n] - pts[i - 1])
            else:
                t = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)])
            t.normalize()
            up = up0 if abs(t.dot(up0)) < 0.95 else Vector((1, 0, 0))
            a = t.cross(up).normalized()
            b = t.cross(a).normalized()
            rings.append([pts[i] + r * (math.cos(2 * math.pi * k / seg) * a + math.sin(2 * math.pi * k / seg) * b)
                          for k in range(seg)])
        last = n if closed else n - 1
        for i in range(last):
            r0, r1 = rings[i], rings[(i + 1) % n]
            for k in range(seg):
                self.face([r0[k], r0[(k + 1) % seg], r1[(k + 1) % seg], r1[k]], mat)

    def merge(self, other):
        base = len(self.v)
        self.v.extend(other.v)
        self.f.extend(tuple(i + base for i in f) for f in other.f)
        self.m.extend(other.m)
        self.uv.extend(other.uv)
        self.attr.extend(other.attr)

    def to_object(self, name, collection=None, smooth=False):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        for n in MATS:
            me.materials.append(get_mat(n))
        me.polygons.foreach_set("material_index", self.m)
        if True:   # always present (windows' 0-1 UVs), so it stays the active/render layer
            uvl = me.uv_layers.new(name="UVMap")
            flat = []
            for f, u in zip(self.f, self.uv):
                if u is None:
                    flat.extend((0.0, 0.0) * len(f))
                else:
                    for c in u:
                        flat.extend(c)
            uvl.data.foreach_set("uv", flat)
        if any(a[0] or a[1] or a[2] or a[3] for a in self.attr):
            for k, key in enumerate(WIN_ATTRS):
                at = me.attributes.new(key, "FLOAT", "FACE")
                at.data.foreach_set("value", [a[k] for a in self.attr])
        if smooth:
            me.polygons.foreach_set("use_smooth", [True] * len(self.f))
        me.validate(clean_customdata=False)
        world_uv(me)
        ob = bpy.data.objects.new(name, me)
        (collection or bpy.context.scene.collection).objects.link(ob)
        return ob


def world_uv(me, name="WorldUV"):
    """Second UV layer: per-face box projection in metres (dominant normal axis picks the plane).
    PBR texture sets sample through it, and tangent-space normal maps get proper tangents from it.
    The same layer exports to .glb, so the game can use the same texture sets."""
    import numpy as np
    P = len(me.polygons)
    if P == 0:
        return
    co = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    nrm = np.empty(P * 3, dtype=np.float32)
    me.polygons.foreach_get("normal", nrm)
    nrm = np.abs(nrm.reshape(-1, 3))
    tot = np.empty(P, dtype=np.int32)
    me.polygons.foreach_get("loop_total", tot)
    lv = np.empty(len(me.loops), dtype=np.int32)
    me.loops.foreach_get("vertex_index", lv)
    axis = np.repeat(np.argmax(nrm, axis=1), tot)
    p = co[lv]
    u = np.where(axis == 0, p[:, 1], p[:, 0])
    v = np.where(axis == 2, p[:, 1], p[:, 2])
    layer = me.uv_layers.new(name=name)
    layer.data.foreach_set("uv", np.stack([u, v], axis=1).ravel())
    me.uv_layers["UVMap"].active_render = True
    me.uv_layers.active = me.uv_layers["UVMap"]


class Frame:
    """Local wall frame: a runs along the wall, d points out of the wall, z is up."""

    def __init__(self, origin, along, out):
        self.o = Vector(origin)
        self.a = Vector(along).normalized()
        self.d = Vector(out).normalized()
        self.z = Vector((0, 0, 1))

    def p(self, a, d, z):
        return tuple(self.o + self.a * a + self.d * d + self.z * z)

    def box(self, mb, a0, a1, d0, d1, z0, z1, mat, skip_back=True):
        # corners ordered like MeshBuilder.box with x->a, y->d
        P = [self.p(a0, d0, z0), self.p(a1, d0, z0), self.p(a1, d1, z0), self.p(a0, d1, z0),
             self.p(a0, d0, z1), self.p(a1, d0, z1), self.p(a1, d1, z1), self.p(a0, d1, z1)]
        # handedness: if a x d points down, flip winding by swapping a-ends
        if self.a.cross(self.d).z < 0:
            P = [P[1], P[0], P[3], P[2], P[5], P[4], P[7], P[6]]
            mb.obox(P, mat, skip=("-y",) if skip_back else ())
        else:
            mb.obox(P, mat, skip=("-y",) if skip_back else ())

    def quad(self, mb, a0, a1, d, z0, z1, mat, uv=None, attr=(0, 0, 0, 0)):
        pts = [self.p(a0, d, z0), self.p(a1, d, z0), self.p(a1, d, z1), self.p(a0, d, z1)]
        if self.a.cross(self.d).z < 0:
            pts = [pts[1], pts[0], pts[3], pts[2]]
            if uv:
                uv = [uv[1], uv[0], uv[3], uv[2]]
        mb.face(pts, mat, uv=uv, attr=attr)


# ---------------------------------------------------------------------------------------------
# Materials (procedural only)
# ---------------------------------------------------------------------------------------------
_MAT = {}


def get_mat(name):
    if name in _MAT:
        return _MAT[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    BUILDERS.get(name, _plain)(m, name)
    _MAT[name] = m
    return m


def _nodes(m):
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    out = [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0]
    return nt, out


def _bsdf(nt, out, col=None, rough=0.5, metal=0.0):
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    if col is not None:
        b.inputs["Base Color"].default_value = col
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    nt.links.new(b.outputs[0], out.inputs["Surface"])
    return b


def _math(nt, op, a, b=None, clamp=False):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    n.use_clamp = clamp
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def _mix(nt, fac, a, b, blend="MIX"):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "RGBA"
    n.blend_type = blend
    for sock, v in ((n.inputs[0], fac), (n.inputs[6], a), (n.inputs[7], b)):
        if isinstance(v, (int, float)):
            sock.default_value = v
        elif isinstance(v, tuple):
            sock.default_value = v
        else:
            nt.links.new(v, sock)
    return n.outputs[2]


def _wall_uv(nt):
    """World-space planar coordinates for axis-aligned walls: (along, z) picked by normal."""
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep_p = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sep_p.inputs[0])
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], sep_n.inputs[0])
    ax = _math(nt, "ABSOLUTE", sep_n.outputs[0])
    ay = _math(nt, "ABSOLUTE", sep_n.outputs[1])
    use_y = _math(nt, "GREATER_THAN", ax, ay)          # x-facing wall -> use world y as 'along'
    along = _mix_f(nt, use_y, sep_p.outputs[0], sep_p.outputs[1])
    az = _math(nt, "ABSOLUTE", sep_n.outputs[2])
    top = _math(nt, "GREATER_THAN", az, 0.7)
    vcoord = _mix_f(nt, top, sep_p.outputs[2], sep_p.outputs[1])
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(along, comb.inputs[0])
    nt.links.new(vcoord, comb.inputs[1])
    return comb.outputs[0], sep_p, geo


def _mix_f(nt, fac, a, b):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "FLOAT"
    for sock, v in ((n.inputs[0], fac), (n.inputs[2], a), (n.inputs[3], b)):
        if isinstance(v, (int, float)):
            sock.default_value = v
        else:
            nt.links.new(v, sock)
    return n.outputs[0]


def _noise(nt, vec, scale, detail=4.0, rough=0.55, out="Fac"):
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    if vec is not None:
        nt.links.new(vec, n.inputs["Vector"])
    return n.outputs[out]


def _ramp(nt, fac, stops):
    r = nt.nodes.new("ShaderNodeValToRGB")
    els = r.color_ramp.elements
    while len(els) > 2:
        els.remove(els[-1])
    for i, (pos, col) in enumerate(stops):
        e = els[i] if i < 2 else els.new(pos)
        e.position = pos
        e.color = col
    nt.links.new(fac, r.inputs[0])
    return r.outputs[0]


def _objrand(nt):
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    return oi.outputs["Random"]


def _bump(nt, height, strength, dist=0.02, normal=None):
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = strength
    b.inputs["Distance"].default_value = dist
    nt.links.new(height, b.inputs["Height"])
    if normal is not None:
        nt.links.new(normal, b.inputs["Normal"])
    return b.outputs[0]


def _streaks(nt, sep_p):
    """Vertical rain streaks / grime: noise stretched in z."""
    m = nt.nodes.new("ShaderNodeMapping")
    m.inputs["Scale"].default_value = (1.4, 1.4, 0.08)
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    for i in range(3):
        nt.links.new(sep_p.outputs[i], comb.inputs[i])
    nt.links.new(comb.outputs[0], m.inputs["Vector"])
    return _noise(nt, m.outputs[0], 3.0, 6.0, 0.6)


def _brick(m, name):
    nt, out = _nodes(m)
    uv, sep_p, geo = _wall_uv(nt)
    br = nt.nodes.new("ShaderNodeTexBrick")
    br.offset = 0.5
    nt.links.new(uv, br.inputs["Vector"])
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Brick Width"].default_value = 0.23
    br.inputs["Row Height"].default_value = 0.077
    br.inputs["Mortar Size"].default_value = 0.011
    br.inputs["Mortar Smooth"].default_value = 0.2
    br.inputs["Bias"].default_value = 0.0
    dark = name == "brick_dark"
    # palette shifts per building via object random
    rnd = _objrand(nt)
    if name == "brick_bright":
        c1 = _ramp(nt, rnd, [(0, srgb("#b04a2c")), (1, srgb("#c25a34"))])
        c2 = _ramp(nt, rnd, [(0, srgb("#8e3a24")), (1, srgb("#a6492c"))])
    elif dark:
        c1, c2 = _ramp(nt, rnd, [(0, srgb("#3a2723")), (1, srgb("#2b2a2e"))]), _ramp(nt, rnd, [(0, srgb("#4a2f27")), (1, srgb("#3a3535"))])
    else:
        c1 = _ramp(nt, rnd, [(0, srgb("#7a3524")), (0.5, srgb("#8c4a2e")), (1, srgb("#6b3a2e"))])
        c2 = _ramp(nt, rnd, [(0, srgb("#5e2a1e")), (0.5, srgb("#a35a38")), (1, srgb("#51302a"))])
    nt.links.new(c1, br.inputs["Color1"])
    nt.links.new(c2, br.inputs["Color2"])
    br.inputs["Mortar"].default_value = srgb("#8a8174") if not dark else srgb("#4a4641")
    grime = _streaks(nt, sep_p)
    col = _mix(nt, _math(nt, "MULTIPLY", grime, 0.55), br.outputs["Color"], srgb("#1c1512"), "MULTIPLY")
    b = _bsdf(nt, out, rough=0.78)
    nt.links.new(col, b.inputs["Base Color"])
    rough = _math(nt, "SUBTRACT", 0.85, _math(nt, "MULTIPLY", grime, 0.5))
    nt.links.new(rough, b.inputs["Roughness"])
    nt.links.new(_bump(nt, _math(nt, "SUBTRACT", 1.0, br.outputs["Fac"]), 0.35, 0.01), b.inputs["Normal"])


STONE_RAMPS = {
    "stone": [(0, srgb("#a89a84")), (0.5, srgb("#bfb29b")), (1, srgb("#8f8577"))],
    "stone_cream": [(0, srgb("#d9cdb4")), (0.5, srgb("#e6dcc6")), (1, srgb("#cfc0a2"))],
    "terra_teal": [(0, srgb("#7f9e9b")), (0.5, srgb("#93b1ad")), (1, srgb("#6d8d92"))],
    "sandstone": [(0, srgb("#b98a5a")), (0.5, srgb("#c99b68")), (1, srgb("#a8794e"))],
}


def _stone(m, name):
    nt, out = _nodes(m)
    uv, sep_p, geo = _wall_uv(nt)
    br = nt.nodes.new("ShaderNodeTexBrick")
    br.offset = 0.5
    nt.links.new(uv, br.inputs["Vector"])
    big = name in ("stone", "stone_cream", "sandstone")
    br.inputs["Brick Width"].default_value = 1.2 if big else 0.6
    br.inputs["Row Height"].default_value = 0.6 if big else 0.4
    br.inputs["Mortar Size"].default_value = 0.006
    rnd = _objrand(nt)
    base = _ramp(nt, rnd, STONE_RAMPS[name])
    nt.links.new(base, br.inputs["Color1"])
    nt.links.new(base, br.inputs["Color2"])
    br.inputs["Mortar"].default_value = srgb("#5d564c")
    n = _noise(nt, None, 6.0, 8.0, 0.6)
    grime = _streaks(nt, sep_p)
    col = _mix(nt, _math(nt, "MULTIPLY", n, 0.25), br.outputs["Color"], srgb("#6a6256"))
    col = _mix(nt, _math(nt, "MULTIPLY", grime, 0.6), col, srgb("#2a241e"), "MULTIPLY")
    b = _bsdf(nt, out, rough=0.38 if name == "terra_teal" else 0.62)
    nt.links.new(col, b.inputs["Base Color"])
    bev = nt.nodes.new("ShaderNodeBevel")
    bev.inputs["Radius"].default_value = 0.035
    bev.samples = 4
    nt.links.new(_bump(nt, _math(nt, "SUBTRACT", 1.0, br.outputs["Fac"]), 0.25, 0.01, bev.outputs[0]), b.inputs["Normal"])


def _stucco(m, name):
    nt, out = _nodes(m)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    n = _noise(nt, None, 14.0, 6.0, 0.7)
    grime = _streaks(nt, sep)
    rnd = _objrand(nt)
    base = _ramp(nt, rnd, [(0, srgb("#cfc4ae")), (0.5, srgb("#b9c2bd")), (1, srgb("#d8c8b0"))])
    col = _mix(nt, _math(nt, "MULTIPLY", grime, 0.5), base, srgb("#3a3430"), "MULTIPLY")
    b = _bsdf(nt, out, rough=0.55)
    nt.links.new(col, b.inputs["Base Color"])
    bev = nt.nodes.new("ShaderNodeBevel")
    bev.inputs["Radius"].default_value = 0.04
    bev.samples = 4
    nt.links.new(_bump(nt, n, 0.08, 0.01, bev.outputs[0]), b.inputs["Normal"])


def _window(m, name):
    """Window glass: glossy dark pane + driven interior glow (lit, colour temp, blinds, silhouettes)."""
    nt, out = _nodes(m)

    def attr(key):
        a = nt.nodes.new("ShaderNodeAttribute")
        a.attribute_type = "GEOMETRY"
        a.attribute_name = key
        return a.outputs["Fac"]

    lit, temp, blind, sil = attr("wlit"), attr("wtemp"), attr("wblind"), attr("wsil")
    uvn = nt.nodes.new("ShaderNodeUVMap")
    uvn.uv_map = "UVMap"
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(uvn.outputs[0], sep.inputs[0])
    u, v = sep.outputs[0], sep.outputs[1]
    # interior colour: tungsten -> warm white, rare greenish fluorescent at top of range
    col = _ramp(nt, temp, [(0.0, srgb("#ff8a3a")), (0.55, srgb("#ffb066")), (0.85, srgb("#ffe0b0")),
                            (1.0, srgb("#c8f0d0"))])
    # room light: brighter near the ceiling, a lamp hotspot
    grad = _math(nt, "ADD", 0.45, _math(nt, "MULTIPLY", v, 0.7))
    du = _math(nt, "SUBTRACT", u, _math(nt, "ADD", 0.3, _math(nt, "MULTIPLY", temp, 0.4)))
    dv = _math(nt, "SUBTRACT", v, 0.55)
    d2 = _math(nt, "ADD", _math(nt, "MULTIPLY", du, du), _math(nt, "MULTIPLY", dv, dv))
    hot = _math(nt, "MULTIPLY", _math(nt, "EXPONENT", _math(nt, "MULTIPLY", d2, -9.0)), 0.9)
    room = _math(nt, "ADD", grad, hot)
    # blinds: slats from the top down to (1-blind)
    slat = _math(nt, "SINE", _math(nt, "MULTIPLY", v, 150.0))
    slat = _math(nt, "ADD", 0.55, _math(nt, "MULTIPLY", slat, 0.45))
    in_bl = _math(nt, "GREATER_THAN", v, _math(nt, "SUBTRACT", 1.0, blind))
    room = _math(nt, "MULTIPLY", room, _mix_f(nt, in_bl, 1.0, slat))
    # silhouette (sil>0): person at u=c (head + torso), occasionally furniture block
    c = _math(nt, "ADD", 0.2, _math(nt, "MULTIPLY", sil, 0.6))
    du2 = _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", u, c))
    torso = _math(nt, "MULTIPLY", _math(nt, "LESS_THAN", du2, 0.13), _math(nt, "LESS_THAN", v, 0.52))
    hx = _math(nt, "SUBTRACT", u, c)
    hy = _math(nt, "SUBTRACT", v, 0.63)
    head = _math(nt, "LESS_THAN", _math(nt, "ADD", _math(nt, "MULTIPLY", hx, hx), _math(nt, "MULTIPLY", hy, hy)), 0.0064)
    shape = _math(nt, "MAXIMUM", torso, head)
    has_sil = _math(nt, "GREATER_THAN", sil, 0.01)
    shade = _math(nt, "SUBTRACT", 1.0, _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", shape, has_sil), 0.88))
    room = _math(nt, "MULTIPLY", room, shade)
    strength = _math(nt, "MULTIPLY", room, _math(nt, "MULTIPLY", lit, 2.6))
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(col, em.inputs["Color"])
    nt.links.new(strength, em.inputs["Strength"])
    gl = nt.nodes.new("ShaderNodeBsdfPrincipled")
    gl.inputs["Base Color"].default_value = srgb("#0b0d12")
    gl.inputs["Roughness"].default_value = 0.06
    gl.inputs["Specular IOR Level"].default_value = 0.8
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(gl.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    m["emission_sampling"] = "NONE"
    try:
        m.emission_sampling = "NONE"
    except Exception:
        pass


def _roof(m, name):
    nt, out = _nodes(m)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    n_small = _noise(nt, None, 40.0, 8.0, 0.7)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    nt.links.new(geo.outputs["Position"], mp.inputs["Vector"])
    puddle_n = _noise(nt, mp.outputs[0], 0.45, 4.0, 0.55)
    puddle = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", puddle_n, 0.53), 12.0, clamp=True)   # soft-edged
    wet_edge = _math(nt, "SMOOTH_MAX", puddle, _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", puddle_n, 0.45), 6.0)) if False else puddle
    # tar-paper strips: seams every ~0.9 m, laps every ~6 m
    seam = nt.nodes.new("ShaderNodeTexBrick")
    nt.links.new(geo.outputs["Position"], seam.inputs["Vector"])
    seam.inputs["Brick Width"].default_value = 6.0
    seam.inputs["Row Height"].default_value = 0.9
    seam.inputs["Mortar Size"].default_value = 0.025
    seam.inputs["Mortar Smooth"].default_value = 0.6
    base = _mix(nt, _math(nt, "MULTIPLY", n_small, 0.6), srgb("#2b2928"), srgb("#4f4a44"))
    base = _mix(nt, _math(nt, "MULTIPLY", seam.outputs["Fac"], 0.6), base, srgb("#141313"))
    col = _mix(nt, _math(nt, "MULTIPLY", puddle, 0.35), base, srgb("#0d0d0f"))
    b = _bsdf(nt, out, rough=0.7)
    nt.links.new(col, b.inputs["Base Color"])
    rough = _mix_f(nt, puddle, _math(nt, "ADD", 0.42, _math(nt, "MULTIPLY", n_small, 0.3)), 0.04)
    nt.links.new(rough, b.inputs["Roughness"])
    bump = _bump(nt, _math(nt, "SUBTRACT", n_small, _math(nt, "MULTIPLY", seam.outputs["Fac"], 0.8)), 0.5, 0.02)
    flat = nt.nodes.new("ShaderNodeNewGeometry").outputs["Normal"]
    nrm = nt.nodes.new("ShaderNodeMix")
    nrm.data_type = "VECTOR"
    nt.links.new(puddle, nrm.inputs[0])
    nt.links.new(bump, nrm.inputs[4])
    nt.links.new(flat, nrm.inputs[5])
    nt.links.new(nrm.outputs[1], b.inputs["Normal"])


def _street(m, name):
    nt, out = _nodes(m)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    n_small = _noise(nt, None, 25.0, 8.0, 0.7)
    puddle_n = _noise(nt, geo.outputs["Position"], 0.18, 4.0, 0.55)
    puddle = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", puddle_n, 0.5), 10.0, clamp=True)   # soft-edged
    base = _mix(nt, _math(nt, "MULTIPLY", n_small, 0.5), srgb("#1b1b1d"), srgb("#333033"))
    col = _mix(nt, _math(nt, "MULTIPLY", puddle, 0.4), base, srgb("#08080a"))
    b = _bsdf(nt, out, rough=0.4)
    nt.links.new(col, b.inputs["Base Color"])
    nt.links.new(_mix_f(nt, puddle, _math(nt, "ADD", 0.16, _math(nt, "MULTIPLY", n_small, 0.2)), 0.03), b.inputs["Roughness"])
    nt.links.new(_bump(nt, n_small, 0.2, 0.02), b.inputs["Normal"])


def _emit(col, k):
    def f(m, name):
        nt, out = _nodes(m)
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = col
        em.inputs["Strength"].default_value = k
        nt.links.new(em.outputs[0], out.inputs["Surface"])
        try:
            m.emission_sampling = "NONE"
        except Exception:
            pass
    return f


def _plain_factory(col, rough, metal=0.0, bevel=0.0, noise=0.0):
    def f(m, name):
        nt, out = _nodes(m)
        b = _bsdf(nt, out, col, rough, metal)
        if noise:
            n = _noise(nt, None, 8.0, 6.0, 0.6)
            c = _mix(nt, _math(nt, "MULTIPLY", n, noise), col, srgb("#000000"))
            nt.links.new(c, b.inputs["Base Color"])
            nt.links.new(_math(nt, "ADD", rough - 0.1, _math(nt, "MULTIPLY", n, 0.3)), b.inputs["Roughness"])
        if bevel:
            bev = nt.nodes.new("ShaderNodeBevel")
            bev.inputs["Radius"].default_value = bevel
            bev.samples = 4
            nt.links.new(bev.outputs[0], b.inputs["Normal"])
    return f


def _wood(m, name):
    nt, out = _nodes(m)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (6.0, 6.0, 0.15)
    nt.links.new(geo.outputs["Position"], mp.inputs["Vector"])
    n = _noise(nt, mp.outputs[0], 4.0, 6.0, 0.6)
    col = _ramp(nt, n, [(0.3, srgb("#2a1f18")), (0.7, srgb("#5a4331"))])
    b = _bsdf(nt, out, rough=0.7)
    nt.links.new(col, b.inputs["Base Color"])


def _plain(m, name):
    _plain_factory(srgb("#777777"), 0.5)(m, name)


BUILDERS = {
    "brick": _brick,
    "brick_dark": _brick,
    "stone": _stone,
    "stone_cream": _stone,
    "terra_teal": _stone,
    "sandstone": _stone,
    "brick_bright": _brick,
    "neon_blue": _emit(srgb("#6fb4ff"), 30.0),
    "stucco": _stucco,
    "glass": _window,
    "roof": _roof,
    "street": _street,
    "wood": _wood,
    "iron": _plain_factory(srgb("#16171a"), 0.45, 0.6, noise=0.4),
    "bronze": _plain_factory(srgb("#8a6238"), 0.42, 0.55, bevel=0.02, noise=0.5),
    "copper": _plain_factory(srgb("#3f7a6a"), 0.45, 0.3, bevel=0.03, noise=0.6),
    "sheet": _plain_factory(srgb("#1a1c22"), 0.35, 0.5, bevel=0.01),
    "awning": _plain_factory(srgb("#5a1a1c"), 0.6, 0.0, noise=0.4),
    "neon_still": _emit(srgb(GEAR["still"]), 30.0),
    "neon_drift": _emit(srgb(GEAR["drift"]), 22.0),
    "neon_rush": _emit(srgb(GEAR["rush"]), 40.0),
    "neon_redline": _emit(srgb(GEAR["redline"]), 40.0),
    "neon_amber": _emit(srgb("#ff9a3c"), 30.0),
    "bulb": _emit(srgb("#ffd59a"), 25.0),
    "lamp_glass": _emit(srgb("#ffc07a"), 18.0),
    "canopy_glow": _emit(srgb("#ffcf8a"), 6.0),
    "paint": _plain_factory(srgb("#2a0f12"), 0.18, 0.3),
    "chrome": _plain_factory(srgb("#c8c8c8"), 0.12, 1.0),
    "tail": _emit(srgb("#ff2a1a"), 12.0),
}
