"""Core of the synthwave building kit: palette, footprint maths, the mesh builder, node helpers.

Everything is procedural and deterministic (seeded). Units are metres, Blender Z-up.
"""
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector


# --------------------------------------------------------------------------------------
# Palette
# --------------------------------------------------------------------------------------
def hex_to_linear(h):
    h = h.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92 for c in srgb)


PAL = {
    # Bezel's four gears
    "still": "#7ee8dc", "drift": "#ffd21f", "rush": "#8f55ff", "redline": "#e01a2b",
    # Neon set
    "pink": "#ff2a8a", "magenta": "#ff1fd2", "cyan": "#18e4ff", "blue": "#2f6bff",
    "violet": "#a640ff", "amber": "#ff9a2e", "white": "#ffe9f6",
}


def col(name_or_hex, a=1.0):
    h = PAL.get(name_or_hex, name_or_hex)
    return (*hex_to_linear(h), a)


# --------------------------------------------------------------------------------------
# Footprint polygons (2D, counter-clockwise)
# --------------------------------------------------------------------------------------
def rect(cx, cy, w, d):
    return [(cx - w / 2, cy - d / 2), (cx + w / 2, cy - d / 2), (cx + w / 2, cy + d / 2), (cx - w / 2, cy + d / 2)]


def chamfer(poly, c):
    """Cut every corner by c metres (c may be a list, one per corner)."""
    out = []
    n = len(poly)
    for i in range(n):
        ci = c[i] if isinstance(c, (list, tuple)) else c
        p = Vector(poly[i])
        a = Vector(poly[i - 1])
        b = Vector(poly[(i + 1) % n])
        if ci <= 0:
            out.append(tuple(p))
            continue
        da = (a - p)
        db = (b - p)
        ca = min(ci, da.length * 0.45)
        cb = min(ci, db.length * 0.45)
        out.append(tuple(p + da.normalized() * ca))
        out.append(tuple(p + db.normalized() * cb))
    return out


def offset(poly, d):
    """Miter offset of a simple CCW polygon (outward for d > 0)."""
    n = len(poly)
    out = []
    for i in range(n):
        p = Vector(poly[i])
        a = Vector(poly[i - 1])
        b = Vector(poly[(i + 1) % n])
        e1 = (p - a).normalized()
        e2 = (b - p).normalized()
        n1 = Vector((e1.y, -e1.x))
        n2 = Vector((e2.y, -e2.x))
        m = (n1 + n2)
        if m.length < 1e-6:
            m = n1
        m.normalize()
        k = d / max(0.25, m.dot(n1))
        out.append(tuple(p + m * k))
    return out


def scale_poly(poly, s, about=None):
    if about is None:
        about = centroid(poly)
    return [(about[0] + (x - about[0]) * s, about[1] + (y - about[1]) * s) for x, y in poly]


def translate(poly, dx, dy):
    return [(x + dx, y + dy) for x, y in poly]


def centroid(poly):
    return (sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))


def lshape(cx, cy, w, d, cut_w, cut_d):
    """L footprint: a w x d rectangle with the (+x,+y) corner notched out."""
    x0, y0, x1, y1 = cx - w / 2, cy - d / 2, cx + w / 2, cy + d / 2
    return [(x0, y0), (x1, y0), (x1, y1 - cut_d), (x1 - cut_w, y1 - cut_d), (x1 - cut_w, y1), (x0, y1)]


def ngon(cx, cy, r, n, rot=0.0):
    return [(cx + r * math.cos(rot + 2 * math.pi * i / n), cy + r * math.sin(rot + 2 * math.pi * i / n)) for i in range(n)]


def edges_of(poly):
    n = len(poly)
    for i in range(n):
        yield Vector(poly[i]), Vector(poly[(i + 1) % n])


# --------------------------------------------------------------------------------------
# Mesh builder: accumulates many parts into one object (one draw, one material table)
# --------------------------------------------------------------------------------------
NEON_SCALE = [1.0]  # global tube-radius multiplier for emissive tubes (distant shots need fatter neon)


class MB:
    def __init__(self, name):
        self.name = name
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new("UVMap")
        self.mats = []

    def mi(self, mat):
        if mat is None:
            return 0
        if mat not in self.mats:
            self.mats.append(mat)
        return self.mats.index(mat)

    # world-scale UV: u along the face's horizontal tangent, v = z (vertical faces); xy for flat ones
    def _uv_face(self, f, u_off=0.0):
        n = f.normal
        if abs(n.z) > 0.7:
            for l in f.loops:
                l[self.uv].uv = (l.vert.co.x, l.vert.co.y)
        else:
            t = Vector((-n.y, n.x, 0.0))
            if t.length < 1e-6:
                t = Vector((1, 0, 0))
            t.normalize()
            for l in f.loops:
                l[self.uv].uv = (l.vert.co.dot(t) + u_off, l.vert.co.z)

    def face(self, pts, mat, uv=None):
        vs = [self.bm.verts.new(p) for p in pts]
        try:
            f = self.bm.faces.new(vs)
        except ValueError:
            return None
        f.material_index = self.mi(mat)
        f.normal_update()
        if uv is None:
            self._uv_face(f)
        else:
            for l, q in zip(f.loops, uv):
                l[self.uv].uv = q
        return f

    def prism(self, poly, z0, z1, side, top=None, bottom=None, top_fn=None, perimeter_uv=True):
        """Extrude a 2D polygon. top_fn(x, y) -> z overrides the flat top (angled crowns)."""
        n = len(poly)
        tz = [top_fn(x, y) if top_fn else z1 for x, y in poly]
        u = 0.0
        for i in range(n):
            a, b = poly[i], poly[(i + 1) % n]
            L = math.dist(a, b)
            if L < 1e-5:
                continue
            pts = [(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], tz[(i + 1) % n]), (a[0], a[1], tz[i])]
            uv = [(u, z0), (u + L, z0), (u + L, tz[(i + 1) % n]), (u, tz[i])] if perimeter_uv else None
            self.face(pts, side, uv)
            u += L
        if top is not False:
            self.face([(x, y, z) for (x, y), z in zip(poly, tz)], top or side)
        if bottom:
            self.face([(x, y, z0) for x, y in reversed(poly)], bottom)

    def box(self, c, s, mat, rz=0.0, top=None):
        hx, hy = s[0] / 2, s[1] / 2
        ca, sa = math.cos(rz), math.sin(rz)
        poly = [(c[0] + x * ca - y * sa, c[1] + x * sa + y * ca) for x, y in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy))]
        self.prism(poly, c[2] - s[2] / 2, c[2] + s[2] / 2, mat, top=top, bottom=mat, perimeter_uv=False)

    def beam(self, p0, p1, w, h, mat, up=(0, 0, 1)):
        """Rectangular member from p0 to p1 (w across, h along 'up')."""
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        L = d.length
        if L < 1e-5:
            return
        x = d / L
        upv = Vector(up)
        if abs(x.dot(upv)) > 0.95:
            upv = Vector((1, 0, 0)) if abs(x.x) < 0.9 else Vector((0, 1, 0))
        y = upv.cross(x).normalized()
        z = x.cross(y)
        corners = []
        for sx in (0, L):
            for sy, sz in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
                corners.append(p0 + x * sx + y * sy + z * sz)
        a, b = corners[:4], corners[4:]
        for i in range(4):
            j = (i + 1) % 4
            self.face([a[i], a[j], b[j], b[i]][::-1], mat)
        self.face(a, mat)
        self.face(b[::-1], mat)

    def cyl(self, c, r, h, mat, segs=16, axis="Z", cap=True, r2=None):
        r2 = r if r2 is None else r2
        c = Vector(c)
        if axis == "Z":
            M = Matrix.Identity(3)
        elif axis == "X":
            M = Matrix.Rotation(math.pi / 2, 3, "Y")
        else:
            M = Matrix.Rotation(-math.pi / 2, 3, "X")
        bot = [c + M @ Vector((r * math.cos(2 * math.pi * i / segs), r * math.sin(2 * math.pi * i / segs), -h / 2)) for i in range(segs)]
        top = [c + M @ Vector((r2 * math.cos(2 * math.pi * i / segs), r2 * math.sin(2 * math.pi * i / segs), h / 2)) for i in range(segs)]
        circ = 2 * math.pi * r
        for i in range(segs):
            j = (i + 1) % segs
            u0, u1 = circ * i / segs, circ * (i + 1) / segs
            self.face([bot[i], bot[j], top[j], top[i]], mat, [(u0, 0), (u1, 0), (u1, h), (u0, h)])
        if cap:
            self.face(top, mat)
            self.face(bot[::-1], mat)

    def tube(self, pts, r, mat, segs=8):
        """Swept round tube through 3D points (for neon / cables / pipes) with mitred joints."""
        if mat is not None and mat.name.startswith("neon"):
            r *= NEON_SCALE[0]
        pts = [Vector(p) for p in pts]
        rings = []
        for i, p in enumerate(pts):
            if i == 0:
                t = (pts[1] - p).normalized()
            elif i == len(pts) - 1:
                t = (p - pts[i - 1]).normalized()
            else:
                t = ((p - pts[i - 1]).normalized() + (pts[i + 1] - p).normalized()).normalized()
            ref = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
            a = t.cross(ref).normalized()
            b = t.cross(a).normalized()
            rings.append([p + (a * math.cos(2 * math.pi * k / segs) + b * math.sin(2 * math.pi * k / segs)) * r for k in range(segs)])
        for i in range(len(rings) - 1):
            for k in range(segs):
                j = (k + 1) % segs
                self.face([rings[i][k], rings[i][j], rings[i + 1][j], rings[i + 1][k]], mat)
        self.face(rings[0][::-1], mat)
        self.face(rings[-1], mat)

    def build(self, collection=None, bevel=0.0, smooth=False):
        bmesh.ops.remove_doubles(self.bm, verts=self.bm.verts, dist=1e-5)
        me = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(self.name, me)
        (collection or bpy.context.scene.collection).objects.link(ob)
        if smooth:
            for p in me.polygons:
                p.use_smooth = True
        if bevel > 0:
            md = ob.modifiers.new("bevel", "BEVEL")
            md.width = bevel
            md.segments = 2
            md.limit_method = "ANGLE"
            md.angle_limit = math.radians(40)
            md.harden_normals = True
        return ob


def catenary(p0, p1, sag, n=14):
    p0, p1 = Vector(p0), Vector(p1)
    out = []
    for i in range(n + 1):
        t = i / n
        p = p0.lerp(p1, t)
        p.z -= sag * 4 * t * (1 - t)
        out.append(p)
    return out


# --------------------------------------------------------------------------------------
# Shader-node helper
# --------------------------------------------------------------------------------------
class NT:
    def __init__(self, nt):
        self.nt = nt
        self.x = -1600

    def n(self, kind, **props):
        node = self.nt.nodes.new(kind)
        node.location = (self.x, 0)
        self.x += 40
        for k, v in props.items():
            setattr(node, k, v)
        return node

    def _in(self, node, idx, v):
        sock = node.inputs[idx]
        if hasattr(v, "is_output") or isinstance(v, bpy.types.NodeSocket):
            self.nt.links.new(v, sock)
        else:
            sock.default_value = v

    def math(self, op, a, b=0.0, c=None, clamp=False):
        node = self.n("ShaderNodeMath", operation=op, use_clamp=clamp)
        self._in(node, 0, a)
        self._in(node, 1, b)
        if c is not None:
            self._in(node, 2, c)
        return node.outputs[0]

    def vmath(self, op, a, b=(0, 0, 0)):
        node = self.n("ShaderNodeVectorMath", operation=op)
        self._in(node, 0, a)
        self._in(node, 1, b)
        return node.outputs[1] if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else node.outputs[0]

    def mix(self, fac, a, b):
        node = self.n("ShaderNodeMix", data_type="RGBA")
        self._in(node, 0, fac)
        self._in(node, 6, a)
        self._in(node, 7, b)
        return node.outputs[2]

    def sep(self, v):
        node = self.n("ShaderNodeSeparateXYZ")
        self._in(node, 0, v)
        return node.outputs

    def comb(self, x, y, z):
        node = self.n("ShaderNodeCombineXYZ")
        for i, v in enumerate((x, y, z)):
            self._in(node, i, v)
        return node.outputs[0]

    def ramp(self, fac, stops, interp="LINEAR"):
        node = self.n("ShaderNodeValToRGB")
        cr = node.color_ramp
        cr.interpolation = interp
        while len(cr.elements) > 1:
            cr.elements.remove(cr.elements[-1])
        cr.elements[0].position = stops[0][0]
        cr.elements[0].color = stops[0][1]
        for pos, c in stops[1:]:
            e = cr.elements.new(pos)
            e.color = c
        self._in(node, 0, fac)
        return node.outputs[0]

    def noise(self, vec, scale, detail=2.0, rough=0.5, dims="3D", w=None):
        node = self.n("ShaderNodeTexNoise", noise_dimensions=dims)
        self._in(node, "Vector", vec)
        node.inputs["Scale"].default_value = scale
        node.inputs["Detail"].default_value = detail
        node.inputs["Roughness"].default_value = rough
        if w is not None:
            self._in(node, "W", w)
        return node.outputs

    def white(self, vec, dims="3D", w=None):
        node = self.n("ShaderNodeTexWhiteNoise", noise_dimensions=dims)
        self._in(node, "Vector", vec)
        if w is not None:
            self._in(node, "W", w)
        return node.outputs  # Value, Color

    def uv(self):
        node = self.n("ShaderNodeUVMap")
        node.uv_map = "UVMap"
        return node.outputs[0]

    def objinfo(self):
        return self.n("ShaderNodeObjectInfo").outputs

    def texco(self):
        return self.n("ShaderNodeTexCoord").outputs


def new_material(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for nd in list(nt.nodes):
        nt.nodes.remove(nd)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (400, 0)
    return m, NT(nt), out


def rng(seed):
    return random.Random(seed)
