"""Pure-NumPy Signed Distance Field (SDF) library + Surface Nets dual mesher.

Provides vectorized 3D SDF primitives, smooth-min / smooth-max CSG combinators,
recessed groove carving, Surface Nets all-quad isosurface extraction with
tangential Laplacian relaxation + Newton projection onto f(p) = 0, and
surface-conformal calibration target medallions.

Zero external dependencies beyond NumPy (works in both system Python and
Blender's bundled Python).
"""
import math
import numpy as np


# ==============================================================================
# 1. Vectorized SDF Primitives  (pts: ndarray shape (..., 3) -> ndarray (...))
# ==============================================================================
def _as_vec(v):
    return np.asarray(v, dtype=np.float32)


def sd_sphere(pts, center, radius):
    d = pts - _as_vec(center)
    return np.sqrt(np.sum(d * d, axis=-1)) - np.float32(radius)


def sd_ellipsoid(pts, center, radii):
    """Inigo Quilez accurate ellipsoid SDF approximation."""
    q = pts - _as_vec(center)
    r = _as_vec(radii)
    k0 = np.sqrt(np.sum((q / r) ** 2, axis=-1))
    k1 = np.sqrt(np.sum((q / (r * r)) ** 2, axis=-1))
    return np.where(k0 > 1e-8, k0 * (k0 - 1.0) / np.maximum(k1, 1e-8), -np.min(r))


def sd_capsule(pts, a, b, radius):
    a = _as_vec(a)
    b = _as_vec(b)
    pa = pts - a
    ba = b - a
    denom = float(np.dot(ba, ba))
    if denom < 1e-12:
        return np.sqrt(np.sum(pa * pa, axis=-1)) - np.float32(radius)
    h = np.clip(np.sum(pa * ba, axis=-1) / np.float32(denom), 0.0, 1.0)
    d = pa - h[..., None] * ba
    return np.sqrt(np.sum(d * d, axis=-1)) - np.float32(radius)


def sd_round_cone(pts, a, b, r1, r2):
    """Exact tapered capsule / round cone between endpoints a (radius r1) and b (radius r2)."""
    a = _as_vec(a)
    b = _as_vec(b)
    r1 = np.float32(r1)
    r2 = np.float32(r2)
    ba = b - a
    l2 = float(np.dot(ba, ba))
    if l2 < 1e-12:
        return sd_sphere(pts, a, max(float(r1), float(r2)))
    rr = r1 - r2
    a2 = np.float32(l2) - rr * rr
    il2 = np.float32(1.0 / l2)

    pa = pts - a
    y = np.sum(pa * ba, axis=-1)
    z = y - np.float32(l2)
    diff = pa * np.float32(l2) - ba * y[..., None]
    x2 = np.sum(diff * diff, axis=-1)
    y2 = y * y * np.float32(l2)
    z2 = z * z * np.float32(l2)

    k = np.sign(rr) * rr * rr * x2
    # Three regions: beyond cap b, beyond cap a, or lateral cone wall
    d_b = np.sqrt(np.maximum(x2 + z2, 0.0)) * il2 - r2
    d_a = np.sqrt(np.maximum(x2 + y2, 0.0)) * il2 - r1
    d_mid = (np.sqrt(np.maximum(x2 * a2 * il2, 0.0)) + y * rr) * il2 - r1

    cond_b = np.sign(z) * a2 * z2 > k
    cond_a = np.sign(y) * a2 * y2 < k
    return np.where(cond_b, d_b, np.where(cond_a, d_a, d_mid))


def sd_round_box(pts, center, half_extents, radius, rot_mat=None):
    q = pts - _as_vec(center)
    if rot_mat is not None:
        q = q @ np.asarray(rot_mat, dtype=np.float32)
    b = _as_vec(half_extents) - np.float32(radius)
    b = np.maximum(b, np.float32(1e-5))
    d = np.abs(q) - b
    outside = np.sqrt(np.sum(np.maximum(d, 0.0) ** 2, axis=-1))
    inside = np.minimum(np.max(d, axis=-1), 0.0)
    return outside + inside - np.float32(radius)


def sd_cylinder(pts, a, b, radius, bevel=0.0):
    """Exact capped cylinder between a and b, with optional edge rounding bevel."""
    a = _as_vec(a)
    b = _as_vec(b)
    ba = b - a
    h = float(np.linalg.norm(ba))
    if h < 1e-8:
        return sd_sphere(pts, a, radius)
    u = ba / np.float32(h)
    mid = (a + b) * np.float32(0.5)
    q = pts - mid
    y = np.sum(q * u, axis=-1)
    perp = q - y[..., None] * u
    r_dist = np.sqrt(np.sum(perp * perp, axis=-1))

    dx = r_dist - np.float32(radius - bevel)
    dy = np.abs(y) - np.float32(h * 0.5 - bevel)
    outside = np.sqrt(np.maximum(dx, 0.0) ** 2 + np.maximum(dy, 0.0) ** 2)
    inside = np.minimum(np.maximum(dx, dy), 0.0)
    return outside + inside - np.float32(bevel)


def sd_torus(pts, center, axis, major_r, minor_r):
    """Torus centered at `center`, ring plane perpendicular to `axis`."""
    ax = _as_vec(axis)
    ax = ax / np.float32(np.linalg.norm(ax) + 1e-12)
    q = pts - _as_vec(center)
    y = np.sum(q * ax, axis=-1)
    perp = q - y[..., None] * ax
    r_xy = np.sqrt(np.sum(perp * perp, axis=-1)) - np.float32(major_r)
    return np.sqrt(r_xy * r_xy + y * y) - np.float32(minor_r)


def sd_elliptic_torus(pts, center, rx, ry, minor_r, axis_z=True):
    """Horizontal elliptical ring around Z (useful for oval torso/thigh/elbow joint grooves)."""
    q = pts - _as_vec(center)
    # Approximate distance to ellipse (x/rx)^2 + (y/ry)^2 = 1 in XY plane
    ex = q[..., 0] / np.float32(rx)
    ey = q[..., 1] / np.float32(ry)
    k0 = np.sqrt(ex * ex + ey * ey)
    k1 = np.sqrt((q[..., 0] / np.float32(rx * rx)) ** 2 + (q[..., 1] / np.float32(ry * ry)) ** 2)
    d_xy = np.where(k0 > 1e-6, k0 * (k0 - 1.0) / np.maximum(k1, 1e-6), -min(rx, ry))
    dz = q[..., 2]
    return np.sqrt(d_xy * d_xy + dz * dz) - np.float32(minor_r)


def sd_plane(pts, origin, normal):
    n = _as_vec(normal)
    n = n / np.float32(np.linalg.norm(n) + 1e-12)
    return np.sum((pts - _as_vec(origin)) * n, axis=-1)


# ==============================================================================
# 2. Smooth CSG Combinators
# ==============================================================================
def smin(a, b, k):
    """Polynomial cubic/quadratic smooth union (Inigo Quilez)."""
    if k <= 1e-7:
        return np.minimum(a, b)
    kf = np.float32(k)
    h = np.maximum(kf - np.abs(a - b), np.float32(0.0)) / kf
    return np.minimum(a, b) - h * h * kf * np.float32(0.25)


def smax(a, b, k):
    """Smooth intersection (use smax(a, -b, k) for smooth subtraction)."""
    if k <= 1e-7:
        return np.maximum(a, b)
    return -smin(-a, -b, k)


def sd_groove(d_base, d_ring, depth, k=0.003):
    """Carve a C1-smooth bounded shallow groove of exact `depth` where d_ring < 0.

    Offsets d_base outward smoothly by up to `depth` inside the groove band without
    ever slicing through the solid interior (where d_base << -depth).
    """
    kf = np.float32(max(k, 1e-5))
    t = np.clip((kf - d_ring) / (np.float32(2.0) * kf), 0.0, 1.0)
    w = t * t * (np.float32(3.0) - np.float32(2.0) * t)
    return d_base + np.float32(depth) * w


# ==============================================================================
# 3. Analytic SDF Gradient & Newton Projection onto f(p) = 0
# ==============================================================================
def sdf_gradient(sdf_fn, pts, eps=5e-4):
    """Central-difference unit outward normal on an arbitrary (N, 3) array."""
    pts = np.asarray(pts, dtype=np.float32)
    e = np.float32(eps)
    n = pts.shape[0]
    g = np.empty((n, 3), dtype=np.float32)
    for axis in range(3):
        p_pos = pts.copy()
        p_neg = pts.copy()
        p_pos[:, axis] += e
        p_neg[:, axis] -= e
        g[:, axis] = (sdf_fn(p_pos) - sdf_fn(p_neg)) * np.float32(0.5 / eps)
    mag = np.sqrt(np.sum(g * g, axis=-1, keepdims=True))
    return g / np.maximum(mag, np.float32(1e-8))


def project_to_sdf(sdf_fn, verts, step_cap=0.004, iters=3, eps=4e-4):
    """Project vertices onto the exact f(p) = 0 isosurface via clamped Newton steps."""
    p = np.asarray(verts, dtype=np.float32).copy()
    e = np.float32(eps)
    cap = np.float32(step_cap)
    for _ in range(iters):
        f = sdf_fn(p)
        g = np.empty_like(p)
        for axis in range(3):
            p_pos = p.copy()
            p_neg = p.copy()
            p_pos[:, axis] += e
            p_neg[:, axis] -= e
            g[:, axis] = (sdf_fn(p_pos) - sdf_fn(p_neg)) * np.float32(0.5 / eps)
        g2 = np.sum(g * g, axis=-1)
        step = np.clip(f / np.maximum(g2, np.float32(1e-6)), -cap, cap)
        p -= step[:, None] * g
    return p


# ==============================================================================
# 4. Pure-NumPy Vectorized Surface Nets Mesher (Watertight All-Quad Dual Mesh)
# ==============================================================================
def _eval_grid_slabbed(sdf_fn, xs, ys, zs, slab_z=16):
    """Evaluate SDF on a 3D grid in Z slabs to keep peak memory small."""
    nx, ny, nz = len(xs), len(ys), len(zs)
    vol = np.empty((nx, ny, nz), dtype=np.float32)
    gx, gy = np.meshgrid(xs, ys, indexing="ij")
    xy_n = nx * ny
    gx_flat = gx.ravel()
    gy_flat = gy.ravel()
    for z0 in range(0, nz, slab_z):
        z1 = min(nz, z0 + slab_z)
        sz = z1 - z0
        pts = np.empty((xy_n * sz, 3), dtype=np.float32)
        pts[:, 0] = np.repeat(gx_flat, sz)
        pts[:, 1] = np.repeat(gy_flat, sz)
        pts[:, 2] = np.tile(zs[z0:z1], xy_n)
        vol[:, :, z0:z1] = sdf_fn(pts).reshape(nx, ny, sz)
    return vol


def _tangential_smooth(verts, quads, sdf_fn, iters=2, lam=0.45, step_cap=0.004):
    """Tangential Laplacian relaxation + exact Newton re-projection onto f(p) = 0.

    Removes Cartesian grid terracing while preserving zero volume shrinkage and
    keeping every vertex on the exact SDF surface.
    """
    v = verts.copy()
    n = len(v)
    if n == 0 or len(quads) == 0:
        return v
    q = np.asarray(quads, dtype=np.int32)
    # Collect undirected quad edges
    e0 = np.concatenate([q[:, 0], q[:, 1], q[:, 2], q[:, 3]])
    e1 = np.concatenate([q[:, 1], q[:, 2], q[:, 3], q[:, 0]])
    for _ in range(iters):
        acc = np.zeros_like(v)
        cnt = np.zeros(n, dtype=np.float32)
        np.add.at(acc, e0, v[e1])
        np.add.at(cnt, e0, 1.0)
        np.add.at(acc, e1, v[e0])
        np.add.at(cnt, e1, 1.0)
        avg = acc / np.maximum(cnt[:, None], np.float32(1.0))
        delta = avg - v
        # Project displacement into the local SDF tangent plane
        nrm = sdf_gradient(sdf_fn, v)
        nd = np.sum(delta * nrm, axis=-1, keepdims=True)
        tang = delta - nd * nrm
        v = v + np.float32(lam) * tang
        v = project_to_sdf(sdf_fn, v, step_cap=step_cap, iters=2)
    return v


def mesh_sdf(sdf_fn, bmin, bmax, h, newton_iters=3, smooth_iters=2):
    """Extract a clean, watertight, outward-oriented all-quad mesh from `sdf_fn`.

    Args:
        sdf_fn: callable (N, 3) -> (N,) signed distance (negative inside).
        bmin, bmax: 3-tuples defining the axis-aligned bounding box (meters).
        h: voxel spacing (meters).
        newton_iters: initial Newton projection iterations onto f(p)=0.
        smooth_iters: tangential Laplacian + re-projection passes.

    Returns:
        verts: (V, 3) float32 array
        quads: (Q, 4) int32 array (CCW outward winding)
        normals: (V, 3) float32 analytic SDF unit normals
    """
    pad = 2.0 * h
    xs = np.arange(bmin[0] - pad, bmax[0] + pad + h * 0.5, h, dtype=np.float32)
    ys = np.arange(bmin[1] - pad, bmax[1] + pad + h * 0.5, h, dtype=np.float32)
    zs = np.arange(bmin[2] - pad, bmax[2] + pad + h * 0.5, h, dtype=np.float32)
    nx, ny, nz = len(xs), len(ys), len(zs)

    vol = _eval_grid_slabbed(sdf_fn, xs, ys, zs)
    neg = vol < 0.0

    # Active cells: 8 corners have mixed sign
    c_all_neg = (
        neg[:-1, :-1, :-1] & neg[1:, :-1, :-1] & neg[:-1, 1:, :-1] & neg[1:, 1:, :-1] &
        neg[:-1, :-1, 1:]  & neg[1:, :-1, 1:]  & neg[:-1, 1:, 1:]  & neg[1:, 1:, 1:]
    )
    c_any_neg = (
        neg[:-1, :-1, :-1] | neg[1:, :-1, :-1] | neg[:-1, 1:, :-1] | neg[1:, 1:, :-1] |
        neg[:-1, :-1, 1:]  | neg[1:, :-1, 1:]  | neg[:-1, 1:, 1:]  | neg[1:, 1:, 1:]
    )
    active = c_any_neg & (~c_all_neg)
    ai, aj, ak = np.nonzero(active)
    n_verts = len(ai)
    if n_verts == 0:
        return np.zeros((0, 3), np.float32), np.zeros((0, 4), np.int32), np.zeros((0, 3), np.float32)

    cell_id = np.full((nx - 1, ny - 1, nz - 1), -1, dtype=np.int32)
    cell_id[ai, aj, ak] = np.arange(n_verts, dtype=np.int32)

    # Compute each active cell's dual vertex = average of sign-changing edge crossings
    # 8 corner coordinates in local [0,1]^3 cell space & their SDF values
    corners = (
        (0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0),
        (0, 0, 1), (1, 0, 1), (0, 1, 1), (1, 1, 1),
    )
    edges = (
        (0, 1), (2, 3), (4, 5), (6, 7),  # X edges
        (0, 2), (1, 3), (4, 6), (5, 7),  # Y edges
        (0, 4), (1, 5), (2, 6), (3, 7),  # Z edges
    )
    cvals = np.stack([vol[ai + dx, aj + dy, ak + dz] for dx, dy, dz in corners], axis=1)  # (V, 8)
    cpos = np.array(corners, dtype=np.float32)  # (8, 3)

    pos_sum = np.zeros((n_verts, 3), dtype=np.float32)
    cnt = np.zeros(n_verts, dtype=np.float32)
    for u, v in edges:
        vu = cvals[:, u]
        vv = cvals[:, v]
        cross = (vu < 0.0) != (vv < 0.0)
        if np.any(cross):
            t = np.clip(-vu[cross] / (vv[cross] - vu[cross] + np.float32(1e-12)), 0.0, 1.0)
            p_edge = cpos[u] + t[:, None] * (cpos[v] - cpos[u])
            pos_sum[cross] += p_edge
            cnt[cross] += 1.0

    local_p = pos_sum / np.maximum(cnt[:, None], np.float32(1.0))
    verts = np.empty((n_verts, 3), dtype=np.float32)
    verts[:, 0] = xs[ai] + local_p[:, 0] * np.float32(h)
    verts[:, 1] = ys[aj] + local_p[:, 1] * np.float32(h)
    verts[:, 2] = zs[ak] + local_p[:, 2] * np.float32(h)

    # Emit outward-oriented quads across every interior sign-changing grid edge
    quad_chunks = []

    # 1. X-edges: (i, j, k) -> (i+1, j, k), interior j in 1..ny-2, k in 1..nz-2
    s0 = neg[:-1, 1:-1, 1:-1]
    s1 = neg[1:, 1:-1, 1:-1]
    ei, ej, ek = np.nonzero(s0 != s1)
    if len(ei):
        ej1, ek1 = ej + 1, ek + 1
        c0 = cell_id[ei, ej1 - 1, ek1 - 1]
        c1 = cell_id[ei, ej1,     ek1 - 1]
        c2 = cell_id[ei, ej1,     ek1]
        c3 = cell_id[ei, ej1 - 1, ek1]
        out_pos = s0[ei, ej, ek]  # True => val0<0, val1>=0 => outward +X => [c0, c1, c2, c3]
        q = np.where(out_pos[:, None], np.stack([c0, c1, c2, c3], 1), np.stack([c0, c3, c2, c1], 1))
        quad_chunks.append(q)

    # 2. Y-edges: (i, j, k) -> (i, j+1, k), interior i in 1..nx-2, k in 1..nz-2
    s0 = neg[1:-1, :-1, 1:-1]
    s1 = neg[1:-1, 1:, 1:-1]
    ei, ej, ek = np.nonzero(s0 != s1)
    if len(ei):
        ei1, ek1 = ei + 1, ek + 1
        c0 = cell_id[ei1 - 1, ej, ek1 - 1]
        c1 = cell_id[ei1 - 1, ej, ek1]
        c2 = cell_id[ei1,     ej, ek1]
        c3 = cell_id[ei1,     ej, ek1 - 1]
        out_pos = s0[ei, ej, ek]  # outward +Y => [c0, c1, c2, c3]
        q = np.where(out_pos[:, None], np.stack([c0, c1, c2, c3], 1), np.stack([c0, c3, c2, c1], 1))
        quad_chunks.append(q)

    # 3. Z-edges: (i, j, k) -> (i, j, k+1), interior i in 1..nx-2, j in 1..ny-2
    s0 = neg[1:-1, 1:-1, :-1]
    s1 = neg[1:-1, 1:-1, 1:]
    ei, ej, ek = np.nonzero(s0 != s1)
    if len(ei):
        ei1, ej1 = ei + 1, ej + 1
        c0 = cell_id[ei1 - 1, ej1 - 1, ek]
        c1 = cell_id[ei1,     ej1 - 1, ek]
        c2 = cell_id[ei1,     ej1,     ek]
        c3 = cell_id[ei1 - 1, ej1,     ek]
        out_pos = s0[ei, ej, ek]  # outward +Z => [c0, c1, c2, c3]
        q = np.where(out_pos[:, None], np.stack([c0, c1, c2, c3], 1), np.stack([c0, c3, c2, c1], 1))
        quad_chunks.append(q)

    quads = np.concatenate(quad_chunks, axis=0) if quad_chunks else np.zeros((0, 4), np.int32)

    # Newton-project dual vertices onto f(p) = 0, then tangential relax
    if newton_iters > 0:
        verts = project_to_sdf(sdf_fn, verts, step_cap=0.45 * h, iters=newton_iters)
    if smooth_iters > 0:
        verts = _tangential_smooth(verts, quads, sdf_fn, iters=smooth_iters, lam=0.42, step_cap=0.45 * h)

    normals = sdf_gradient(sdf_fn, verts)
    return verts, quads, normals


# ==============================================================================
# 5. Surface-Conformal Calibration Target Medallion (Quartered Circle)
# ==============================================================================
def make_target_medallion(sdf_fn, anchor_hint, up_hint, radius,
                          col_a, col_b, ring_col, lift=0.0007, embed=0.0005, segs=16):
    """Build a crisp, watertight quartered-circle calibration medallion conformed to f(p) = 0.

    Returns:
        verts: (V, 3) float32
        faces: list of 3-tuples or 4-tuples of vertex indices
        face_colors: list of color key strings (one per face)
    """
    assert segs % 4 == 0, "segs must be divisible by 4 for crisp quartered circle"
    c0 = project_to_sdf(sdf_fn, np.array([anchor_hint], dtype=np.float32), step_cap=0.02, iters=8)[0]
    n0 = sdf_gradient(sdf_fn, c0[None, :])[0]

    up = np.asarray(up_hint, dtype=np.float32)
    up = up - np.dot(up, n0) * n0
    up_len = float(np.linalg.norm(up))
    if up_len < 1e-5:
        up = np.array([0.0, 0.0, 1.0], dtype=np.float32)
        up = up - np.dot(up, n0) * n0
        up_len = float(np.linalg.norm(up))
    v_ax = up / np.float32(up_len)
    u_ax = np.cross(v_ax, n0)
    u_ax = u_ax / np.float32(np.linalg.norm(u_ax) + 1e-12)

    r_in = radius * 0.84
    r_out = radius

    # Sample rings in tangent plane, project onto exact f(p) = 0, then offset along local SDF normal
    angles = np.linspace(0.0, 2.0 * math.pi, segs, endpoint=False, dtype=np.float32)
    cos_a = np.cos(angles)
    sin_a = np.sin(angles)

    pts_in = c0[None, :] + r_in * (cos_a[:, None] * u_ax[None, :] + sin_a[:, None] * v_ax[None, :])
    pts_out = c0[None, :] + r_out * (cos_a[:, None] * u_ax[None, :] + sin_a[:, None] * v_ax[None, :])

    all_base = np.vstack([c0[None, :], pts_in, pts_out])
    all_surf = project_to_sdf(sdf_fn, all_base, step_cap=radius * 0.5, iters=5)
    all_nrm = sdf_gradient(sdf_fn, all_surf)

    front = all_surf + np.float32(lift) * all_nrm
    # Back outer ring embedded slightly inside body so disc is solid with no open rim gap
    back_out = all_surf[1 + segs:] - np.float32(embed) * all_nrm[1 + segs:]
    verts = np.vstack([front, back_out]).astype(np.float32)

    # Vertex index layout:
    #   0                  : front center
    #   1 .. segs          : front inner ring (border between quarters and dark outer ring)
    #   1+segs .. 2*segs   : front outer ring
    #   1+2*segs .. 3*segs : back outer ring
    faces = []
    face_colors = []
    q_step = segs // 4
    for i in range(segs):
        j = (i + 1) % segs
        quadrant = i // q_step  # 0, 1, 2, 3
        ckey = col_a if (quadrant % 2 == 0) else col_b
        # Front pie triangle (CCW outward looking down -n0: u cross v = -n0, wait: u = v x n => u x v = -n =>
        # angle increases from u toward v, so (0, inner_j, inner_i) has normal (v x u) = +n0!)
        # Wait: let's verify: u_ax = v_ax x n0 => v_ax x n0 = u_ax => n0 x u_ax = v_ax => u_ax x v_ax = +n0!
        # Check: if n0 = +Z, v_ax = +Y, u_ax = v_ax x n0 = +Y x +Z = +X. Then u_ax x v_ax = +X x +Y = +Z = +n0!
        # So increasing angle (i -> j) is CCW when viewed from +n0!
        faces.append((0, 1 + i, 1 + j))
        face_colors.append(ckey)
        # Front dark outer border ring quad
        faces.append((1 + i, 1 + segs + i, 1 + segs + j, 1 + j))
        face_colors.append(ring_col)
        # Beveled side wall from front outer ring to embedded back outer ring
        faces.append((1 + segs + i, 1 + 2 * segs + i, 1 + 2 * segs + j, 1 + segs + j))
        face_colors.append(ring_col)

    return verts, faces, face_colors


# ==============================================================================
# 6. Surface-Conformal Crisp Seam Ring (Even-Width Recessed Elastomer Band)
# ==============================================================================
def make_seam_ring(sdf_fn, center, axis, band_width, col_key,
                   r_hint=0.08, protrude=0.0006, embed=0.0038, segs=28,
                   rough=0.78):
    """Build a crisp, even-width dark elastomer ring seated inside a concave SDF groove.

    Traces the exact f(p) = 0 perimeter in the plane through `center` perpendicular
    to `axis`, then builds a watertight 3-strip ring (upper bevel, outer even-width
    band, lower bevel) tucked `embed` meters inside the white shell so there are
    zero gaps and zero fuzzy vertex-color transitions.

    Returns:
        verts: (4*segs, 3) float32
        faces: list of 4-tuples (quads)
        face_colors: list of color keys
        rough: float
    """
    c = np.asarray(center, dtype=np.float32)
    ax = np.asarray(axis, dtype=np.float32)
    ax = ax / np.float32(np.linalg.norm(ax) + 1e-12)
    ref = np.array([1.0, 0.0, 0.0], dtype=np.float32) if abs(ax[0]) < 0.85 else np.array([0.0, 1.0, 0.0], dtype=np.float32)
    u = np.cross(ax, ref)
    u = u / np.float32(np.linalg.norm(u) + 1e-12)
    v = np.cross(ax, u)
    v = v / np.float32(np.linalg.norm(v) + 1e-12)

    angles = np.linspace(0.0, 2.0 * math.pi, segs, endpoint=False, dtype=np.float32)
    dirs = np.cos(angles)[:, None] * u[None, :] + np.sin(angles)[:, None] * v[None, :]  # (segs, 3)

    # Helper: trace exact f(p) = 0 radial profile in a plane shifted by dz along `axis`
    def _trace_plane(dz):
        c_p = c + np.float32(dz) * ax
        r = np.full(segs, float(r_hint), dtype=np.float32)
        for _ in range(16):
            pts = c_p[None, :] + r[:, None] * dirs
            f = sdf_fn(pts)
            eps = np.float32(4e-4)
            df = (sdf_fn(pts + eps * dirs) - sdf_fn(pts - eps * dirs)) / (np.float32(2.0) * eps)
            step = np.clip(f / np.where(np.abs(df) > 0.15, df, np.float32(1.0)), -0.018, 0.018)
            r = np.maximum(r - step, np.float32(0.002))
        return r

    hw = np.float32(band_width * 0.5)
    r_mid = _trace_plane(0.0)
    r_top = _trace_plane(float(hw))
    r_bot = _trace_plane(float(-hw))
    # Ensure outer edges clear both the local shell taper AND any decimated white chord across the groove
    r_out_top = np.maximum(r_top, r_mid) + np.float32(protrude)
    r_out_bot = np.maximum(r_bot, r_mid) + np.float32(protrude)
    r_in_top = np.maximum(np.minimum(r_top, r_mid) - np.float32(embed), np.float32(0.001))
    r_in_bot = np.maximum(np.minimum(r_bot, r_mid) - np.float32(embed), np.float32(0.001))

    c_top = c + hw * ax
    c_bot = c - hw * ax
    p_top_in  = c_top[None, :] + r_in_top[:, None]  * dirs
    p_top_out = c_top[None, :] + r_out_top[:, None] * dirs
    p_bot_out = c_bot[None, :] + r_out_bot[:, None] * dirs
    p_bot_in  = c_bot[None, :] + r_in_bot[:, None]  * dirs

    verts = np.vstack([p_top_in, p_top_out, p_bot_out, p_bot_in]).astype(np.float32)
    faces = []
    face_colors = []
    # Check winding: u x v = +ax; increasing angle goes u -> v; (top_out_i -> bot_out_i) is -ax,
    # (top_out_i -> top_out_j) is +tangent (+v at theta=0). (-ax) x (+v) = +u = +n_out!
    # So [top_out_i, bot_out_i, bot_out_j, top_out_j] faces strictly OUTWARD!
    for i in range(segs):
        j = (i + 1) % segs
        ti0, to0, bo0, bi0 = i, segs + i, 2 * segs + i, 3 * segs + i
        ti1, to1, bo1, bi1 = j, segs + j, 2 * segs + j, 3 * segs + j
        # Upper bevel lip
        faces.append((ti0, to0, to1, ti1))
        face_colors.append(col_key)
        # Outer cylindrical/conformal band
        faces.append((to0, bo0, bo1, to1))
        face_colors.append(col_key)
        # Lower bevel lip
        faces.append((bo0, bi0, bi1, bo1))
        face_colors.append(col_key)

    return verts, faces, face_colors, rough

