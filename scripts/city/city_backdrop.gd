class_name CityBackdrop
extends Node3D
## The city around a level (owner picked "haze + silhouettes"): fewer, bigger megastructures,
## each built from stacked tiers with setbacks, fins, a crown, sometimes a spire or a skybridge.
## One MultiMesh, no collision, near-black, so the fog layers them into silhouettes by distance.

@export var seed := 11
@export var structures := 150
@export var extent := Vector2(700, 900)  ## half-size x, z of the field
@export var center := Vector3(0, 0, -100)
@export var clear_half_width := 22.0  ## keep the route corridor (|x| < this) open...
@export var clear_z := Vector2(-220, 30)  ## ...between these z
@export var root_y := -200.0
## Or keep clear of a winding course (the procedural race): structures stay this far from every
## point of it (x, z).
@export var clear_path: PackedVector2Array = []
@export var clear_radius := 26.0
## Or keep clear of a rectangle (a city-first district, scripts/maps/map_builder.gd): nothing
## inside it or within clear_radius of it; "near" then means near the rectangle.
@export var clear_rect := Rect2()
## Near structures' tops: x the lowest, y the highest.
@export var near_top := Vector3(-30, 25, 0)
@export var near_dist := 120.0  ## m: structures nearer the clearing than this are "near" (near_top); further ones loom
@export var pylons := true  ## the pylon lines along the corridor (only for the corridor layout)
## Haze mode (shaders/backdrop_haze.gdshader): the masses fade into the level's own fog colour by
## distance and pool into it under haze_floor, instead of the unshaded near-black (which, in a pale
## haze, stands as black cut-outs). The level's fog colour is followed as the band changes.
@export var haze := false
@export var haze_floor := -6.0
## The abyss (x: fog floor y, y: depth to black): masses go black under it, and a dark floor
## closes the void below, its far reaches returning to haze at the horizon. (0, 0): none.
@export var abyss := Vector2.ZERO
@export var haze_gain := 1.75  ## the env's fog colour is darker than the fog reads on screen (scatter, sky): match it
## Optional architectural redesign variant ("", "candA", "candB", "candC", "candD").
## Empty string keeps the shipped backdrop 100% identical.
@export var variant := ""

var _xs: Array[Transform3D] = []
var _wedges: Array[Transform3D] = []
var _cyls: Array[Transform3D] = []
var _beacons: Array[Transform3D] = []
var _sites: Array = []  ## [x, z, w, d, top] of each structure's base tier
var _rng := RandomNumberGenerator.new()


func _box(c: Vector3, size: Vector3) -> void:
	_xs.append(Transform3D(Basis.from_scale(size), c))


func _box_rot(c: Vector3, size: Vector3, rot_deg: Vector3) -> void:
	var bs := Basis.from_euler(rot_deg * (PI / 180.0)) * Basis.from_scale(size)
	_xs.append(Transform3D(bs, c))


func _wedge(c: Vector3, size: Vector3, yaw_deg: float) -> void:
	var bs := Basis(Vector3.UP, deg_to_rad(yaw_deg)) * Basis.from_scale(size)
	_wedges.append(Transform3D(bs, c))


func _cyl(c: Vector3, radius: float, height: float) -> void:
	_cyls.append(Transform3D(Basis.from_scale(Vector3(radius * 2.0, height, radius * 2.0)), c))


func _beacon(c: Vector3, size: Vector3, yaw_deg := 0.0) -> void:
	var bs := Basis(Vector3.UP, deg_to_rad(yaw_deg)) * Basis.from_scale(size)
	_beacons.append(Transform3D(bs, c))


## Unit sloped-roof wedge prism (x, y, z in [-0.5, 0.5]): flat bottom at y=-0.5,
## vertical back at x=+0.5 up to y=+0.5, sloped roof from (-0.5, -0.5) up to (+0.5, +0.5).
static func _make_wedge_mesh() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var v0 := Vector3(-0.5, -0.5, 0.5)
	var v1 := Vector3(0.5, -0.5, 0.5)
	var v2 := Vector3(0.5, 0.5, 0.5)
	var v3 := Vector3(-0.5, -0.5, -0.5)
	var v4 := Vector3(0.5, -0.5, -0.5)
	var v5 := Vector3(0.5, 0.5, -0.5)
	var add_tri := func(a: Vector3, b: Vector3, c: Vector3) -> void:
		var n := (c - a).cross(b - a).normalized()
		st.set_normal(n); st.add_vertex(a)
		st.set_normal(n); st.add_vertex(b)
		st.set_normal(n); st.add_vertex(c)
	# Front (+Z) triangle
	add_tri.call(v0, v2, v1)
	# Back (-Z) triangle
	add_tri.call(v3, v4, v5)
	# Right (+X) vertical face
	add_tri.call(v1, v2, v5)
	add_tri.call(v1, v5, v4)
	# Sloped top face (facing -X, +Y)
	add_tri.call(v0, v3, v5)
	add_tri.call(v0, v5, v2)
	# Bottom (-Y) face
	add_tri.call(v0, v1, v4)
	add_tri.call(v0, v4, v3)
	return st.commit()


func _structure_candA(x: float, z: float, w: float, d: float, top: float) -> void:
	# Brutalist Ziggurats: massive broad stepped pyramids (4-5 terraces), deep overhanging
	# horizontal brow shelves, NO skinny spires, and warm terrace-edge light bands.
	var bw := w * _rng.randf_range(1.45, 2.05)
	var bd := d * _rng.randf_range(1.45, 2.05)
	var y0 := root_y
	var h_total := (top - root_y) * _rng.randf_range(0.88, 1.12)
	var tiers := _rng.randi_range(4, 5)
	var cw := bw
	var cdp := bd
	var ox := 0.0
	var oz := 0.0
	var bx_bias := _rng.randf_range(-0.18, 0.18)
	var bz_bias := _rng.randf_range(-0.18, 0.18)
	for t in tiers:
		var frac := 0.36 if t == 0 else (0.64 / float(tiers - 1))
		var h := h_total * frac
		_box(Vector3(x + ox, y0 + h * 0.5, z + oz), Vector3(cw, h, cdp))
		# Heavy projecting horizontal shadow-brow slab crowning each terrace
		_box(Vector3(x + ox, y0 + h - 1.4, z + oz), Vector3(cw + 4.8, 3.0, cdp + 4.8))
		if t >= 1 and y0 + h > haze_floor + 10.0 and _rng.randf() < 0.72:
			_beacon(Vector3(x + ox, y0 + h - 3.2, z + oz), Vector3(cw + 1.2, 1.4, cdp + 1.2))
		y0 += h
		var nw := cw * _rng.randf_range(0.66, 0.76)
		var nd := cdp * _rng.randf_range(0.66, 0.76)
		ox += (cw - nw) * bx_bias
		oz += (cdp - nd) * bz_bias
		cw = maxf(10.0, nw)
		cdp = maxf(10.0, nd)
	_box(Vector3(x + ox, y0 + 5.0, z + oz), Vector3(cw * 0.65, 10.0, cdp * 0.65))
	if y0 > haze_floor + 15.0:
		_beacon(Vector3(x + ox, y0 + 10.6, z + oz), Vector3(cw * 0.70, 1.6, cdp * 0.70))


func _structure_candB(x: float, z: float, w: float, d: float, top: float) -> void:
	# Exoskeleton Frames: recessed shafts inside massive proud corner megacolumns,
	# giant open-sky portal cages (28-56 m) clearly framed against the horizon sky!
	var cw := w * _rng.randf_range(0.95, 1.35)
	var cdp := d * _rng.randf_range(0.95, 1.35)
	var h_total := (top - root_y) * _rng.randf_range(0.82, 1.04)
	var roof_y := root_y + h_total
	var col := maxf(3.8, minf(cw, cdp) * 0.14)
	var core_w := cw * 0.64
	var core_d := cdp * 0.64
	if _rng.randf() < 0.48 and h_total > 110.0:
		var void_y0 := lerpf(haze_floor + 8.0, roof_y - 34.0, _rng.randf_range(0.25, 0.65))
		var void_h := _rng.randf_range(16.0, 30.0)
		var lo_h := maxf(10.0, void_y0 - root_y)
		_box(Vector3(x, root_y + lo_h * 0.5, z), Vector3(core_w, lo_h, core_d))
		var hi_y0 := void_y0 + void_h
		var hi_h := maxf(10.0, roof_y - hi_y0)
		_box(Vector3(x, hi_y0 + hi_h * 0.5, z), Vector3(core_w, hi_h, core_d))
	else:
		_box(Vector3(x, root_y + h_total * 0.5, z), Vector3(core_w, h_total, core_d))
	# 4 giant proud external corner megacolumns rising 26-54 m past roof_y into an open sky-frame!
	var cage_h := _rng.randf_range(26.0, 54.0)
	var col_h := h_total + cage_h
	for sx: float in [-1.0, 1.0]:
		for sz: float in [-1.0, 1.0]:
			_box(Vector3(x + sx * (cw * 0.5 - col * 0.5), root_y + col_h * 0.5, z + sz * (cdp * 0.5 - col * 0.5)),
				Vector3(col, col_h, col))
	var by := roof_y
	for _k in 4:
		if by < haze_floor - 15.0:
			break
		_box(Vector3(x, by, z + cdp * 0.5 - col * 0.5), Vector3(cw, 3.8, col))
		_box(Vector3(x, by, z - cdp * 0.5 + col * 0.5), Vector3(cw, 3.8, col))
		_box(Vector3(x + cw * 0.5 - col * 0.5, by, z), Vector3(col, 3.8, cdp))
		_box(Vector3(x - cw * 0.5 + col * 0.5, by, z), Vector3(col, 3.8, cdp))
		by -= 40.0
	for ly: float in [roof_y + cage_h * 0.52, roof_y + cage_h - 2.2]:
		_box(Vector3(x, ly, z + cdp * 0.5 - col * 0.5), Vector3(cw, 4.4, col))
		_box(Vector3(x, ly, z - cdp * 0.5 + col * 0.5), Vector3(cw, 4.4, col))
		_box(Vector3(x + cw * 0.5 - col * 0.5, ly, z), Vector3(col, 4.4, cdp))
		_box(Vector3(x - cw * 0.5 + col * 0.5, ly, z), Vector3(col, 4.4, cdp))
	if roof_y + cage_h > haze_floor + 20.0:
		_beacon(Vector3(x, roof_y + cage_h + 0.5, z + cdp * 0.5 - col * 0.5), Vector3(cw * 0.94, 1.8, col * 0.75))
		_beacon(Vector3(x, roof_y + cage_h + 0.5, z - cdp * 0.5 + col * 0.5), Vector3(cw * 0.94, 1.8, col * 0.75))


func _structure_candC(x: float, z: float, w: float, d: float, top: float) -> void:
	# Canted Brutalism: sharp tall sliced wedge blades & twin split monoliths framed cleanly inside view.
	var yaw := _rng.randf_range(0.0, 360.0)
	var rad := deg_to_rad(yaw)
	var ax := Vector3(cos(rad), 0.0, -sin(rad))
	var az := Vector3(sin(rad), 0.0, cos(rad))
	var h_total := (top - root_y) * _rng.randf_range(0.85, 1.12)
	if _rng.randf() < 0.52:
		var bw := w * _rng.randf_range(0.45, 0.65)
		var bd := d * _rng.randf_range(1.15, 1.65)
		var gap := maxf(8.0, bw * 0.55)
		for side: float in [-1.0, 1.0]:
			var bh := h_total * (1.0 if side < 0.0 else _rng.randf_range(0.68, 0.88))
			var wh := _rng.randf_range(26.0, 56.0)
			var body_h := maxf(20.0, bh - wh * 0.55)
			var p: Vector3 = Vector3(x, 0.0, z) + ax * (side * (bw * 0.5 + gap * 0.5))
			_box_rot(Vector3(p.x, root_y + body_h * 0.5, p.z), Vector3(bw, body_h, bd), Vector3(0.0, yaw, 0.0))
			var wyaw := yaw if side > 0.0 else yaw + 180.0
			_wedge(Vector3(p.x, root_y + body_h + wh * 0.5, p.z), Vector3(bw, wh, bd), wyaw)
			if root_y + body_h + wh > haze_floor + 20.0 and side < 0.0:
				var tip: Vector3 = p + ax * (side * bw * 0.45)
				_beacon(Vector3(tip.x, root_y + body_h + wh * 0.45, tip.z), Vector3(1.8, wh * 0.95, 2.2), yaw)
		for frac: float in [0.55, 0.78]:
			var by: float = root_y + h_total * 0.68 * frac
			if by > haze_floor:
				_box_rot(Vector3(x, by, z), Vector3(gap + bw * 0.6, 5.5, bd * 0.55), Vector3(0.0, yaw, 0.0))
	else:
		var bw := w * _rng.randf_range(0.95, 1.55)
		var bd := d * _rng.randf_range(0.65, 1.15)
		var wh := _rng.randf_range(32.0, 74.0)
		var body_h := maxf(25.0, h_total - wh * 0.55)
		_box_rot(Vector3(x, root_y + body_h * 0.5, z), Vector3(bw, body_h, bd), Vector3(0.0, yaw, 0.0))
		_wedge(Vector3(x, root_y + body_h + wh * 0.5, z), Vector3(bw, wh, bd), yaw)
		if root_y + body_h + wh > haze_floor + 18.0:
			var edge := Vector3(x, 0.0, z) + ax * (bw * 0.5 + 0.6)
			_beacon(Vector3(edge.x, root_y + body_h + wh * 0.3, edge.z), Vector3(1.6, wh * 1.1, bd * 0.22), yaw)
		if _rng.randf() < 0.45:
			var sw := bw * 0.55
			var swh := wh * 0.75
			var sbh := body_h * 0.72
			var sp := Vector3(x, 0.0, z) + az * (bd * 0.55)
			_box_rot(Vector3(sp.x, root_y + sbh * 0.5, sp.z), Vector3(sw, sbh, bd * 0.55), Vector3(0.0, yaw, 0.0))
			_wedge(Vector3(sp.x, root_y + sbh + swh * 0.5, sp.z), Vector3(sw, swh, bd * 0.55), yaw + 180.0)


func _structure_candD(x: float, z: float, w: float, d: float, top: float) -> void:
	# Civic Megastructures: giant ribbed cylindrical drums & flared mushroom heads cleanly inside view.
	var r_max := maxf(16.0, minf(w, d) * _rng.randf_range(0.58, 0.88))
	var h_total := (top - root_y) * _rng.randf_range(0.84, 1.08)
	var roof_y := root_y + h_total
	if _rng.randf() < 0.62:
		# Monumental ribbed cylindrical drum + flared cantilevered head on 6 splayed struts
		var r_shaft := r_max * 0.68
		var head_h := _rng.randf_range(22.0, 42.0)
		var shaft_h := maxf(25.0, h_total - head_h)
		_cyl(Vector3(x, root_y + shaft_h * 0.5, z), r_shaft, shaft_h)
		# Flared drum head + stepped cooling-tower ring shroud
		_cyl(Vector3(x, roof_y - head_h * 0.5, z), r_max, head_h)
		_cyl(Vector3(x, roof_y + 9.0, z), r_max * 0.62, 18.0)
		# 6 vertical structural fins around the shaft + splayed struts under the flared collar
		var over := r_max - r_shaft
		var drop_s := 18.0
		var sl := Vector2(over, drop_s).length()
		var pitch := rad_to_deg(atan2(drop_s, over))
		for k in 6:
			var a := TAU * float(k) / 6.0
			var rib_p := Vector3(x + cos(a) * (r_shaft + 1.4), root_y + shaft_h * 0.5, z + sin(a) * (r_shaft + 1.4))
			_box_rot(rib_p, Vector3(3.2, shaft_h, 3.6), Vector3(0.0, -rad_to_deg(a), 0.0))
			var mid := r_shaft + over * 0.5
			var sp := Vector3(x + cos(a) * mid, roof_y - head_h - drop_s * 0.5, z + sin(a) * mid)
			_box_rot(sp, Vector3(2.8, 2.8, sl), Vector3(-pitch, 90.0 - rad_to_deg(a), 0.0))
		if roof_y > haze_floor + 15.0:
			# Glowing warm collar ring right under the flared head
			_beacon(Vector3(x, roof_y - head_h + 2.2, z), Vector3(r_max * 2.02, 2.2, r_max * 2.02))
	else:
		# Twin colossal civic silos connected by an overhanging slab crown
		var r := r_max * 0.56
		var sep := r * 1.65
		var yaw := _rng.randf_range(0.0, 180.0)
		var rad := deg_to_rad(yaw)
		var ax := Vector3(cos(rad), 0.0, -sin(rad))
		for s: float in [-1.0, 1.0]:
			var p: Vector3 = Vector3(x, 0.0, z) + ax * (s * sep * 0.5)
			_cyl(Vector3(p.x, root_y + h_total * 0.5, p.z), r, h_total)
		# Heavy monumental bridge-crown slab resting across BOTH silos
		_box_rot(Vector3(x, roof_y + 7.5, z), Vector3(sep + r * 2.1, 15.0, r * 1.9), Vector3(0.0, yaw, 0.0))
		if roof_y > haze_floor + 15.0:
			_beacon(Vector3(x, roof_y + 1.2, z), Vector3(sep + r * 2.15, 2.0, r * 1.95), yaw)


func _structure_c_clustered(x: float, z: float, w: float, d: float, top: float, role: int, yaw: float) -> void:
	# Clustered varied-C skyline (C1..C4): distinct hero silhouettes, stepped wedges,
	# bridged twin monoliths, and flat-cut canted blades (never an even comb!).
	var rad := deg_to_rad(yaw)
	var ax := Vector3(cos(rad), 0.0, -sin(rad))
	var az := Vector3(sin(rad), 0.0, cos(rad))
	var h_total := (top - root_y)
	if role == 0:
		# Colossal cluster hero: bridged asymmetric twin wedge monoliths with wide sky slot
		var bw := w * _rng.randf_range(0.55, 0.78)
		var bd := d * _rng.randf_range(1.25, 1.75)
		var gap := maxf(11.0, bw * 0.62)
		for side: float in [-1.0, 1.0]:
			var bh := h_total * (1.08 if side < 0.0 else _rng.randf_range(0.72, 0.88))
			var wh := _rng.randf_range(34.0, 68.0)
			var body_h := maxf(24.0, bh - wh * 0.55)
			var p: Vector3 = Vector3(x, 0.0, z) + ax * (side * (bw * 0.5 + gap * 0.5))
			_box_rot(Vector3(p.x, root_y + body_h * 0.5, p.z), Vector3(bw, body_h, bd), Vector3(0.0, yaw, 0.0))
			_wedge(Vector3(p.x, root_y + body_h + wh * 0.5, p.z), Vector3(bw, wh, bd), yaw if side > 0.0 else yaw + 180.0)
		for frac: float in [0.48, 0.72]:
			var by: float = root_y + h_total * 0.72 * frac
			if by > haze_floor:
				_box_rot(Vector3(x, by, z), Vector3(gap + bw * 0.7, 6.5, bd * 0.55), Vector3(0.0, yaw, 0.0))
		if variant in ["C1", "C3"]:
			var tip: Vector3 = Vector3(x, 0.0, z) - ax * (bw + gap * 0.5 + 0.8)
			_beacon(Vector3(tip.x, root_y + h_total * 0.85, tip.z), Vector3(2.2, 48.0, 3.0), yaw)
	elif role == 1:
		# Stepped-wedge brutalist monolith (2 broad setback tiers + crisp diagonal cap)
		var bw := w * _rng.randf_range(1.15, 1.65)
		var bd := d * _rng.randf_range(0.85, 1.25)
		var h1 := h_total * 0.58
		var h2 := h_total * 0.26
		var wh := maxf(18.0, h_total * 0.16)
		_box_rot(Vector3(x, root_y + h1 * 0.5, z), Vector3(bw, h1, bd), Vector3(0.0, yaw, 0.0))
		var p2: Vector3 = Vector3(x, 0.0, z) + ax * (bw * 0.14)
		_box_rot(Vector3(p2.x, root_y + h1 + h2 * 0.5, p2.z), Vector3(bw * 0.72, h2, bd * 0.84), Vector3(0.0, yaw, 0.0))
		_wedge(Vector3(p2.x, root_y + h1 + h2 + wh * 0.5, p2.z), Vector3(bw * 0.72, wh, bd * 0.84), yaw)
	elif role == 2:
		# Flat-cut massive upright monolith + cantilevered shoulder wedge
		var bw := w * _rng.randf_range(1.05, 1.55)
		var bd := d * _rng.randf_range(0.95, 1.40)
		_box_rot(Vector3(x, root_y + h_total * 0.5, z), Vector3(bw, h_total, bd), Vector3(0.0, yaw, 0.0))
		_box_rot(Vector3(x, root_y + h_total - 2.2, z), Vector3(bw + 4.0, 4.4, bd + 4.0), Vector3(0.0, yaw, 0.0))
		var sp: Vector3 = Vector3(x, 0.0, z) + az * (bd * 0.45)
		var sh := h_total * 0.72
		_box_rot(Vector3(sp.x, root_y + sh * 0.5, sp.z), Vector3(bw * 0.55, sh, bd * 0.55), Vector3(0.0, yaw, 0.0))
		_wedge(Vector3(sp.x, root_y + sh + 16.0, sp.z), Vector3(bw * 0.55, 32.0, bd * 0.55), yaw + 90.0)
	else:
		# Low-to-mid sharp angled shoulder blade framing the cluster base
		var bw := w * _rng.randf_range(0.85, 1.35)
		var bd := d * _rng.randf_range(0.55, 0.95)
		var wh := _rng.randf_range(22.0, 48.0)
		var body_h := maxf(20.0, h_total - wh * 0.5)
		_box_rot(Vector3(x, root_y + body_h * 0.5, z), Vector3(bw, body_h, bd), Vector3(0.0, yaw, 0.0))
		_wedge(Vector3(x, root_y + body_h + wh * 0.5, z), Vector3(bw, wh, bd), yaw)


func _structure_c_v4(x: float, z: float, w: float, d: float, top: float, fam: int, yaw: float) -> void:
	# Round 4 12-family brutalist horizon skyline: every cluster mixes unmistakable silhouettes
	# (hollow_frame, split_twin, inverted_ziggurat, cantilever_L, tapering_obelisk, sawtooth_block,
	# canted_drum, jenga_stack, podium_offset_tower, stepped_wedge, tri_wing, canted_blade).
	var rad := deg_to_rad(yaw)
	var ax := Vector3(cos(rad), 0.0, -sin(rad))
	var az := Vector3(sin(rad), 0.0, cos(rad))
	var h_total := maxf(40.0, top - root_y)
	var vis_y0 := maxf(root_y + 40.0, haze_floor)
	var vis_h := maxf(30.0, top - vis_y0)
	match fam % 12:
		0:  # hollow_frame: monumental portal with huge open sky window punched through its torso
			var bw := w * _rng.randf_range(1.15, 1.55)
			var bd := d * _rng.randf_range(0.60, 0.90)
			var plinth_y := vis_y0 + vis_h * 0.16
			var lintel_h := maxf(16.0, vis_h * 0.24)
			var lintel_bot := maxf(plinth_y + 22.0, top - lintel_h)
			var void_h := lintel_bot - plinth_y
			var pw := bw * 0.24
			_box_rot(Vector3(x, (root_y + plinth_y) * 0.5, z), Vector3(bw, plinth_y - root_y, bd), Vector3(0.0, yaw, 0.0))
			for side: float in [-1.0, 1.0]:
				var p: Vector3 = Vector3(x, 0.0, z) + ax * (side * (bw * 0.5 - pw * 0.5))
				_box_rot(Vector3(p.x, plinth_y + void_h * 0.5, p.z), Vector3(pw, void_h + 2.0, bd), Vector3(0.0, yaw, 0.0))
			_box_rot(Vector3(x, lintel_bot + lintel_h * 0.5, z), Vector3(bw, lintel_h, bd), Vector3(0.0, yaw, 0.0))
			_wedge(Vector3(x, top + 12.0, z), Vector3(bw, 24.0, bd), yaw)
		1:  # split_twin: unequal paired shafts + wide open sky gap + 2 sky-bridges
			var bw := w * _rng.randf_range(0.45, 0.65)
			var bd := d * _rng.randf_range(0.95, 1.35)
			var gap := maxf(14.0, bw * 0.72)
			for side: float in [-1.0, 1.0]:
				var bh := h_total * (1.06 if side < 0.0 else 0.78)
				var wh := _rng.randf_range(24.0, 46.0)
				var body_h := maxf(24.0, bh - wh * 0.5)
				var p: Vector3 = Vector3(x, 0.0, z) + ax * (side * (bw * 0.5 + gap * 0.5))
				_box_rot(Vector3(p.x, root_y + body_h * 0.5, p.z), Vector3(bw, body_h, bd), Vector3(0.0, yaw, 0.0))
				_wedge(Vector3(p.x, root_y + body_h + wh * 0.5, p.z), Vector3(bw, wh, bd), yaw if side > 0.0 else yaw + 180.0)
			for frac: float in [0.46, 0.74]:
				var by: float = vis_y0 + vis_h * 0.72 * frac
				_box_rot(Vector3(x, by, z), Vector3(gap + bw * 0.7, 7.0, bd * 0.55), Vector3(0.0, yaw, 0.0))
		2:  # inverted_ziggurat: narrow lower trunk flaring wide into stepped upper crown + V-struts
			var bw := w * _rng.randf_range(1.25, 1.65)
			var bd := d * _rng.randf_range(1.05, 1.35)
			var t1_y := vis_y0 + vis_h * 0.36
			var t2_y := vis_y0 + vis_h * 0.66
			_box_rot(Vector3(x, (root_y + t1_y) * 0.5, z), Vector3(bw * 0.44, t1_y - root_y + 2.0, bd * 0.44), Vector3(0.0, yaw, 0.0))
			_box_rot(Vector3(x, (t1_y + t2_y) * 0.5, z), Vector3(bw * 0.74, t2_y - t1_y + 2.0, bd * 0.74), Vector3(0.0, yaw, 0.0))
			_box_rot(Vector3(x, (t2_y + top) * 0.5, z), Vector3(bw, top - t2_y, bd), Vector3(0.0, yaw, 0.0))
			for side: float in [-1.0, 1.0]:
				var sp: Vector3 = Vector3(x, 0.0, z) + ax * (side * bw * 0.32)
				_box_rot(Vector3(sp.x, (t1_y + t2_y) * 0.5, sp.z), Vector3(bw * 0.36, 4.5, bd * 0.38), Vector3(0.0, yaw, side * 48.0))
		3:  # cantilever_L: heavy offset spine + huge overhanging hammerhead + knee strut
			var bw := w * _rng.randf_range(1.20, 1.65)
			var bd := d * _rng.randf_range(0.80, 1.10)
			var head_h := maxf(22.0, vis_h * 0.34)
			var cy0 := top - head_h
			var sw := bw * 0.38
			var sp: Vector3 = Vector3(x, 0.0, z) - ax * ((bw - sw) * 0.5)
			_box_rot(Vector3(sp.x, (root_y + cy0) * 0.5, sp.z), Vector3(sw, cy0 - root_y + 2.0, bd * 0.84), Vector3(0.0, yaw, 0.0))
			_box_rot(Vector3(x, cy0 + head_h * 0.5, z), Vector3(bw, head_h, bd), Vector3(0.0, yaw, 0.0))
			_wedge(Vector3(x, top + 11.0, z), Vector3(bw, 22.0, bd), yaw)
			var stp: Vector3 = Vector3(x, 0.0, z) + ax * (bw * 0.08)
			_box_rot(Vector3(stp.x, cy0 - head_h * 0.45, stp.z), Vector3(bw * 0.58, 5.0, bd * 0.48), Vector3(0.0, yaw, 42.0))
		4:  # tapering_obelisk: 3 steeply narrowing tiers + tall pointed needle spire
			var bw := w * _rng.randf_range(1.0, 1.35)
			var bd := d * _rng.randf_range(1.0, 1.35)
			var y1 := vis_y0 + vis_h * 0.32
			var y2 := vis_y0 + vis_h * 0.65
			var y3 := top - maxf(24.0, vis_h * 0.20)
			_box_rot(Vector3(x, (root_y + y1) * 0.5, z), Vector3(bw, y1 - root_y + 2.0, bd), Vector3(0.0, yaw, 0.0))
			_box_rot(Vector3(x, (y1 + y2) * 0.5, z), Vector3(bw * 0.66, y2 - y1 + 2.0, bd * 0.66), Vector3(0.0, yaw, 0.0))
			_box_rot(Vector3(x, (y2 + y3) * 0.5, z), Vector3(bw * 0.38, y3 - y2 + 2.0, bd * 0.38), Vector3(0.0, yaw, 0.0))
			var sp_h := maxf(34.0, top - y3 + 22.0)
			_wedge(Vector3(x, y3 + sp_h * 0.5, z), Vector3(bw * 0.38, sp_h, bd * 0.38), yaw)
			_box_rot(Vector3(x, y3 + sp_h * 0.65, z), Vector3(3.2, sp_h * 1.25, 3.2), Vector3(0.0, yaw, 0.0))
		5:  # sawtooth_block: wide brutalist block crowned with 3-4 sharp triangular sawtooth peaks
			var bw := w * _rng.randf_range(1.55, 2.15)
			var bd := d * _rng.randf_range(0.85, 1.15)
			var tooth_h := _rng.randf_range(24.0, 40.0)
			var body_h := maxf(24.0, h_total - tooth_h * 0.65)
			_box_rot(Vector3(x, root_y + body_h * 0.5, z), Vector3(bw, body_h, bd), Vector3(0.0, yaw, 0.0))
			var nt := 4 if bw >= 62.0 else 3
			var tw := bw / float(nt)
			for ti in nt:
				var tp: Vector3 = Vector3(x, 0.0, z) + ax * (-bw * 0.5 + (float(ti) + 0.5) * tw)
				_wedge(Vector3(tp.x, root_y + body_h + tooth_h * 0.5, tp.z), Vector3(tw, tooth_h, bd), yaw)
		6:  # canted_drum: monumental stepped cylindrical megastructure + tall vertical blade fin
			var r1 := minf(w, d) * _rng.randf_range(0.55, 0.78)
			var h1 := (vis_y0 - root_y) + vis_h * 0.66
			_cyl(Vector3(x, root_y + h1 * 0.5, z), r1, h1)
			var r2 := r1 * 0.70
			var h2 := maxf(18.0, h_total - h1 + 2.0)
			var p2: Vector3 = Vector3(x, 0.0, z) + ax * (r1 * 0.18)
			_cyl(Vector3(p2.x, root_y + h1 + h2 * 0.5, p2.z), r2, h2)
			var fp: Vector3 = Vector3(x, 0.0, z) - ax * (r1 * 0.78)
			var fh := h_total + 24.0
			_box_rot(Vector3(fp.x, root_y + fh * 0.5, fp.z), Vector3(maxf(5.0, r1 * 0.34), fh, r1 * 0.85), Vector3(0.0, yaw, 0.0))
		7:  # jenga_stack: 4 alternating horizontally cantilevered offset megastructure tiers
			var bw := w * _rng.randf_range(1.15, 1.50)
			var bd := d * _rng.randf_range(0.95, 1.25)
			var base_y := vis_y0 + vis_h * 0.14
			_box_rot(Vector3(x, (root_y + base_y) * 0.5, z), Vector3(bw * 0.78, base_y - root_y + 2.0, bd * 0.78), Vector3(0.0, yaw, 0.0))
			var th := maxf(14.0, (top - base_y) / 4.0)
			for ti in 4:
				var side: float = 1.0 if (ti % 2 == 0) else -1.0
				var jp: Vector3 = Vector3(x, 0.0, z) + ax * (side * bw * 0.18)
				_box_rot(Vector3(jp.x, base_y + (float(ti) + 0.5) * th, jp.z), Vector3(bw * 0.76, th + 0.6, bd * 0.80), Vector3(0.0, yaw, 0.0))
		8:  # podium_offset_tower: broad low podium + ultra-slim tall offset corner spire
			var bw := w * _rng.randf_range(1.40, 1.85)
			var bd := d * _rng.randf_range(1.15, 1.50)
			var pod_y := vis_y0 + vis_h * 0.32
			_box_rot(Vector3(x, (root_y + pod_y) * 0.5, z), Vector3(bw, pod_y - root_y, bd), Vector3(0.0, yaw, 0.0))
			var sp: Vector3 = Vector3(x, 0.0, z) + ax * (bw * 0.28)
			var sh := (top + 26.0) - pod_y
			_box_rot(Vector3(sp.x, pod_y + sh * 0.5, sp.z), Vector3(bw * 0.34, sh + 2.0, bd * 0.42), Vector3(0.0, yaw, 0.0))
			_wedge(Vector3(sp.x, top + 26.0 + 14.0, sp.z), Vector3(bw * 0.34, 28.0, bd * 0.42), yaw)
		9:  # stepped_wedge: 3 stair-stepped setbacks climbing one side + diagonal wedge cap
			var bw := w * _rng.randf_range(1.25, 1.65)
			var bd := d * _rng.randf_range(0.85, 1.15)
			var y0s := vis_y0 + vis_h * 0.24
			_box_rot(Vector3(x, (root_y + y0s) * 0.5, z), Vector3(bw, y0s - root_y + 2.0, bd), Vector3(0.0, yaw, 0.0))
			var th := maxf(14.0, (top - y0s) / 3.0)
			var lw := bw
			var lp := Vector3(x, 0.0, z)
			for ti in 3:
				lw = bw * (0.78 - float(ti) * 0.20)
				lp = Vector3(x, 0.0, z) + ax * ((bw - lw) * 0.48)
				_box_rot(Vector3(lp.x, y0s + (float(ti) + 0.5) * th, lp.z), Vector3(lw, th + 1.0, bd * 0.90), Vector3(0.0, yaw, 0.0))
			_wedge(Vector3(lp.x, top + 14.0, lp.z), Vector3(lw, 28.0, bd * 0.90), yaw)
		10: # tri_wing: central cylinder + 3 radiating staggered wing fins at 0/120/240 deg
			var rad_m := minf(w, d) * _rng.randf_range(0.68, 0.92)
			_cyl(Vector3(x, root_y + h_total * 0.5, z), rad_m * 0.34, h_total)
			var hfs := [1.04, 0.84, 0.66]
			for wi in 3:
				var a_deg := yaw + float(wi) * 120.0
				var ar := deg_to_rad(a_deg)
				var wh_i := (vis_y0 - root_y) + vis_h * float(hfs[wi])
				var wp := Vector3(x + cos(ar) * rad_m * 0.56, root_y + wh_i * 0.5, z - sin(ar) * rad_m * 0.56)
				_box_rot(wp, Vector3(rad_m * 0.88, wh_i, rad_m * 0.32), Vector3(0.0, a_deg, 0.0))
		_:  # canted_blade: signature steep C monolith + sharp wedge peak
			var bw := w * _rng.randf_range(0.95, 1.35)
			var bd := d * _rng.randf_range(0.55, 0.85)
			var wh := _rng.randf_range(34.0, 60.0)
			var body_h := maxf(24.0, h_total - wh * 0.5)
			_box_rot(Vector3(x, root_y + body_h * 0.5, z), Vector3(bw, body_h, bd), Vector3(0.0, yaw, 0.0))
			_wedge(Vector3(x, root_y + body_h + wh * 0.5, z), Vector3(bw, wh, bd), yaw)


func _structure(x: float, z: float, w: float, d: float, top: float) -> void:
	match variant:
		"candA":
			_structure_candA(x, z, w, d, top)
			return
		"candB":
			_structure_candB(x, z, w, d, top)
			return
		"candC":
			_structure_candC(x, z, w, d, top)
			return
		"candD":
			_structure_candD(x, z, w, d, top)
			return
	# Base tier, then setbacks.
	var y0 := root_y
	var tiers := _rng.randi_range(1, 3)
	var h_total := top - root_y
	var cw := w
	var cdp := d
	for t in tiers:
		var h := h_total * (0.55 if t == 0 else 0.45 / float(tiers)) if tiers > 1 else h_total
		_box(Vector3(x, y0 + h * 0.5, z), Vector3(cw, h, cdp))
		# Fins up the faces of this tier.
		if _rng.randf() < 0.6:
			var fins := _rng.randi_range(2, 5)
			for f in fins:
				var fx := x + lerpf(-cw * 0.4, cw * 0.4, (f + 0.5) / fins)
				_box(Vector3(fx, y0 + h * 0.5, z + cdp * 0.5 + 1.0), Vector3(1.2, h, 2.0))
		y0 += h
		cw *= _rng.randf_range(0.55, 0.8)
		cdp *= _rng.randf_range(0.55, 0.8)
	# A crown: a wide thin cap overhanging the top.
	if _rng.randf() < 0.5:
		_box(Vector3(x, y0 + 1.5, z), Vector3(cw * 1.5, 3.0, cdp * 1.5))
	if _rng.randf() < 0.3:
		var sh := _rng.randf_range(40, 160)
		_box(Vector3(x, y0 + sh * 0.5, z), Vector3(1.5, sh, 1.5))  # spire
	if _rng.randf() < 0.18:
		var by := lerpf(root_y, top, _rng.randf_range(0.5, 0.85))
		var dir := 1.0 if _rng.randf() < 0.5 else -1.0
		var bl := _rng.randf_range(40, 90)
		var bx := x + dir * (w * 0.5 + bl * 0.5)
		# Not across the route: a skybridge reaching into the corridor hung over it as a black slab.
		var in_z := z > clear_z.x - 10.0 and z < clear_z.y + 10.0
		# (Haze mode: a bridge out of one mass ends in the air, nothing at its far end: no floating.)
		if not haze and not (in_z and absf(bx) - bl * 0.5 < clear_half_width):
			_box(Vector3(bx, by, z), Vector3(bl, 6.0, 8.0))  # skybridge


## An art style's shader for the masses (same uniforms as backdrop_haze: floor_y, haze_gain,
## abyss_depth, detail_tex); null keeps the default.
var shader_override: Shader = null


func _ready() -> void:
	var is_c_dir := variant in ["C1", "C2", "C3", "C4"]
	var is_c_v4 := variant == "C_v4"
	var v_salt := 0
	match variant:
		"candA": v_salt = 1013
		"candB": v_salt = 2027
		"candC": v_salt = 3037
		"candD": v_salt = 4049
		"C1", "C2", "C3", "C4": v_salt = 5113  # identical skyline geometry across C1-C4!
		"C_v4": v_salt = 6131                  # Round 4 12-family vocabulary skyline!
	_rng.seed = seed + v_salt
	var tries := 0
	var made := 0
	var want_structures := structures
	var field_ext := extent
	if variant != "":
		# Keep candidate backdrop towers strictly inside the camera's far clip range (no far-clip
		# slicing of distant tower bases!) while framing dramatic silhouettes across the horizon.
		field_ext = Vector2(minf(extent.x, clear_rect.size.x * 0.5 + 230.0), minf(extent.y, clear_rect.size.y * 0.5 + 230.0))
	if variant == "candA":
		want_structures = int(structures * 0.86)
	elif variant == "candB":
		want_structures = int(structures * 0.92)
	elif variant == "candC":
		want_structures = int(structures * 0.96)
	elif variant == "candD":
		want_structures = int(structures * 0.84)
	if (is_c_dir or is_c_v4) and clear_rect.has_area():
		# Clustered skyline (Round 3 C1-C4 & Round 4 C_v4): 6 distinct architectural clusters
		# separated by real sky gaps, strictly inside camera.far (600 m) -> zero far-clip slicing!
		var n_clusters := 6
		var base_ang := _rng.randf_range(0.0, TAU)
		var rx := clear_rect.size.x * 0.5
		var rz := clear_rect.size.y * 0.5
		var max_rad := minf(rx, rz) + 108.0
		var last_fam := -1
		for ci in n_clusters:
			var ang := base_ang + (TAU * float(ci) / float(n_clusters)) + _rng.randf_range(-0.20, 0.20)
			var c_yaw := rad_to_deg(ang) + _rng.randf_range(-25.0, 25.0)
			# Place 1 hero + 5-7 clustered companions along/around this sector, leaving gaps between sectors
			var members := _rng.randi_range(6, 9)
			for mi in members:
				var spread_a := ang + _rng.randf_range(-0.24, 0.24)
				var d_rad := _rng.randf_range(clear_radius + 14.0, 96.0)
				var off := Vector2(cos(spread_a) * (rx + d_rad), sin(spread_a) * (rz + d_rad))
				if off.length() > max_rad:
					off = off.normalized() * max_rad
				var sx_c := center.x + off.x
				var sz_c := center.z + off.y
				var dx_c := maxf(maxf(clear_rect.position.x - sx_c, sx_c - clear_rect.end.x), 0.0)
				var dz_c := maxf(maxf(clear_rect.position.y - sz_c, sz_c - clear_rect.end.y), 0.0)
				var w_c := _rng.randf_range(34.0, 64.0) if mi == 0 else _rng.randf_range(22.0, 48.0)
				var d_c := _rng.randf_range(34.0, 64.0) if mi == 0 else _rng.randf_range(22.0, 48.0)
				if Vector2(dx_c, dz_c).length() - maxf(w_c, d_c) * 0.7 < clear_radius:
					continue
				var top_c: float
				var role: int
				if mi == 0:
					top_c = _rng.randf_range(155.0, 210.0)
					role = 0 if (ci % 2 == 0) else 1
				elif mi <= 2:
					top_c = _rng.randf_range(100.0, 155.0)
					role = 1 if (mi == 1) else 2
				else:
					top_c = _rng.randf_range(25.0, 98.0)
					role = 3 if _rng.randf() < 0.65 else 2
				if is_c_v4:
					# Cycle through all 12 vocabulary families with no adjacent repeats
					var fam := (ci * 2 + mi + _rng.randi_range(0, 3)) % 12
					if fam == last_fam:
						fam = (fam + 1) % 12
					last_fam = fam
					_structure_c_v4(sx_c, sz_c, w_c, d_c, top_c, fam, c_yaw + _rng.randf_range(-18.0, 18.0))
				else:
					_structure_c_clustered(sx_c, sz_c, w_c, d_c, top_c, role, c_yaw + _rng.randf_range(-18.0, 18.0))
				_sites.append([sx_c, sz_c, w_c, d_c, top_c])
				made += 1
		# A few low near-ring shoulders in the gaps so the abyss edge never reads empty
		for gi in 14:
			var ga := _rng.randf_range(0.0, TAU)
			var gd := _rng.randf_range(clear_radius + 16.0, 82.0)
			var goff := Vector2(cos(ga) * (rx + gd), sin(ga) * (rz + gd))
			if goff.length() > max_rad:
				goff = goff.normalized() * max_rad
			var gx := center.x + goff.x
			var gz := center.z + goff.y
			var dx_g := maxf(maxf(clear_rect.position.x - gx, gx - clear_rect.end.x), 0.0)
			var dz_g := maxf(maxf(clear_rect.position.y - gz, gz - clear_rect.end.y), 0.0)
			if Vector2(dx_g, dz_g).length() - 28.0 < clear_radius:
				continue
			if is_c_v4:
				_structure_c_v4(gx, gz, _rng.randf_range(22.0, 38.0), _rng.randf_range(22.0, 38.0),
					_rng.randf_range(near_top.x, near_top.y + 18.0), (gi * 5 + 2) % 12, _rng.randf_range(0.0, 360.0))
			else:
				_structure_c_clustered(gx, gz, _rng.randf_range(22.0, 38.0), _rng.randf_range(22.0, 38.0),
					_rng.randf_range(near_top.x, near_top.y + 18.0), 3, _rng.randf_range(0.0, 360.0))
			made += 1
		want_structures = 0  # skip uniform loop
	while made < want_structures and tries < want_structures * 8:
		tries += 1
		var x := center.x + _rng.randf_range(-field_ext.x, field_ext.x)
		var z := center.z + _rng.randf_range(-field_ext.y, field_ext.y)
		var w := _rng.randf_range(24, 70)
		var d := _rng.randf_range(24, 70)
		var rect_d := INF
		if clear_rect.has_area():
			var dx := maxf(maxf(clear_rect.position.x - x, x - clear_rect.end.x), 0.0)
			var dz := maxf(maxf(clear_rect.position.y - z, z - clear_rect.end.y), 0.0)
			rect_d = Vector2(dx, dz).length() - maxf(w, d) * 0.7
			if rect_d < clear_radius:
				continue
		elif clear_path.is_empty():
			if absf(x) - w * 0.7 < clear_half_width and z > clear_z.x - 40 and z < clear_z.y + 40:
				continue
		else:
			var near := false
			for q in clear_path:
				if Vector2(x, z).distance_to(q) < clear_radius + maxf(w, d) * 0.7:
					near = true
					break
			if near:
				continue
		var dist := Vector2(x - center.x, z - center.z).length()
		if clear_rect.has_area():
			dist = rect_d
		elif not clear_path.is_empty():
			dist = INF
			for q in clear_path:
				dist = minf(dist, Vector2(x, z).distance_to(q))
		# Near ones stay under or around the rooftops so you see over them; far ones loom.
		var top := _rng.randf_range(near_top.x, near_top.y) if dist < near_dist else _rng.randf_range(60, 260) + dist * 0.15
		if variant != "" and dist >= near_dist:
			if variant == "candA":
				top = minf(225.0, _rng.randf_range(65, 195) + dist * 0.08)
			elif variant == "candB":
				top = minf(195.0, _rng.randf_range(70, 175) + dist * 0.07)
			elif variant == "candC":
				top = minf(235.0, _rng.randf_range(80, 205) + dist * 0.08)
			elif variant == "candD":
				top = minf(215.0, _rng.randf_range(65, 185) + dist * 0.08)
		_structure(x, z, w, d, top)
		_sites.append([x, z, w, d, top])
		made += 1
	if not haze:
		_power_lines()  # (haze mode: cables would draw dark, unfogged, as lines floating in the haze)
	var mat := ShaderMaterial.new()
	mat.shader = preload("res://shaders/backdrop_haze.gdshader") if haze else preload("res://shaders/city_tower.gdshader")
	if shader_override:
		mat.shader = shader_override  # an art style's own backdrop (ArtHook, manifest "backdrop_shader")
	mat.set_shader_parameter("detail_tex", preload("res://assets/textures/concrete_panels.png"))
	if haze:
		mat.set_shader_parameter("floor_y", haze_floor)
		mat.set_shader_parameter("haze_gain", haze_gain)
		if abyss != Vector2.ZERO:
			mat.set_shader_parameter("floor_y", abyss.x)
			mat.set_shader_parameter("abyss_depth", abyss.y)
		match variant:
			"candA":
				mat.set_shader_parameter("base", Color(0.11, 0.075, 0.05, 1.0))
				mat.set_shader_parameter("haze_gain", haze_gain * 0.72)
				mat.set_shader_parameter("floor_band", 6.8)
			"candB":
				mat.set_shader_parameter("base", Color(0.024, 0.036, 0.056, 1.0))
				mat.set_shader_parameter("haze_gain", haze_gain * 0.68)
				mat.set_shader_parameter("floor_band", 5.0)
			"candC":
				mat.set_shader_parameter("base", Color(0.085, 0.095, 0.125, 1.0))
				mat.set_shader_parameter("haze_gain", haze_gain * 1.12)
				mat.set_shader_parameter("floor_band", 3.6)
			"C_v4":
				mat.set_shader_parameter("base", Color(0.085, 0.095, 0.125, 1.0))
				mat.set_shader_parameter("haze_gain", haze_gain * 1.12)
				mat.set_shader_parameter("floor_band", 3.6)
				mat.set_shader_parameter("recess_bands", 1.0)
			"candD":
				mat.set_shader_parameter("base", Color(0.155, 0.145, 0.125, 1.0))
				mat.set_shader_parameter("haze_gain", haze_gain * 0.88)
				mat.set_shader_parameter("floor_band", 9.5)
			"C1":
				mat.set_shader_parameter("base", Color(0.045, 0.085, 0.155, 1.0))
				mat.set_shader_parameter("haze_gain", haze_gain * 0.82)
				mat.set_shader_parameter("floor_band", 4.2)
			"C2":
				mat.set_shader_parameter("base", Color(0.095, 0.105, 0.125, 1.0))
				mat.set_shader_parameter("haze_gain", haze_gain * 0.92)
				mat.set_shader_parameter("floor_band", 5.2)
			"C3":
				mat.set_shader_parameter("base", Color(0.032, 0.040, 0.050, 1.0))
				mat.set_shader_parameter("haze_gain", haze_gain * 1.18)
				mat.set_shader_parameter("floor_band", 4.5)
			"C4":
				mat.set_shader_parameter("base", Color(0.28, 0.24, 0.22, 1.0))
				mat.set_shader_parameter("haze_gain", haze_gain * 0.95)
				mat.set_shader_parameter("floor_band", 5.0)
	var add_mm := func(mesh_res: Mesh, xforms: Array[Transform3D], m_mat: Material, nm: String) -> void:
		if xforms.is_empty():
			return
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = mesh_res
		mm.instance_count = xforms.size()
		for i in xforms.size():
			mm.set_instance_transform(i, xforms[i])
		var mmi := MultiMeshInstance3D.new()
		mmi.name = nm
		mmi.multimesh = mm
		mmi.material_override = m_mat
		mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(mmi)
	add_mm.call(BoxMesh.new(), _xs, mat, "BackdropBoxes")
	if not _wedges.is_empty():
		add_mm.call(_make_wedge_mesh(), _wedges, mat, "BackdropWedges")
	if not _cyls.is_empty():
		var cm := CylinderMesh.new()
		cm.top_radius = 0.5
		cm.bottom_radius = 0.5
		cm.height = 1.0
		cm.radial_segments = 16
		cm.rings = 1
		add_mm.call(cm, _cyls, mat, "BackdropCyls")
	if not _beacons.is_empty():
		var bmat := ShaderMaterial.new()
		bmat.shader = preload("res://shaders/backdrop_haze.gdshader")
		bmat.set_shader_parameter("detail_tex", preload("res://assets/textures/concrete_panels.png"))
		bmat.set_shader_parameter("floor_y", abyss.x if abyss != Vector2.ZERO else haze_floor)
		bmat.set_shader_parameter("abyss_depth", abyss.y if abyss != Vector2.ZERO else 0.0)
		bmat.set_shader_parameter("haze_gain", haze_gain)
		bmat.set_shader_parameter("max_haze", 0.55)
		bmat.set_shader_parameter("density_scale", 0.45)
		match variant:
			"candA": bmat.set_shader_parameter("base", Color(1.0, 0.58, 0.18, 1.0))
			"candB": bmat.set_shader_parameter("base", Color(0.55, 0.90, 0.95, 1.0))
			"candC": bmat.set_shader_parameter("base", Color(1.0, 0.78, 0.36, 1.0))
			"candD": bmat.set_shader_parameter("base", Color(1.0, 0.68, 0.28, 1.0))
			"C1": bmat.set_shader_parameter("base", Color(1.0, 0.58, 0.18, 1.0))
			"C3": bmat.set_shader_parameter("base", Color(0.95, 0.97, 1.0, 1.0))
			_: bmat.set_shader_parameter("base", Color(1.0, 0.65, 0.25, 1.0))
		var bmesh: Mesh = BoxMesh.new()
		if variant == "candD":
			var bcm := CylinderMesh.new()
			bcm.top_radius = 0.5; bcm.bottom_radius = 0.5; bcm.height = 1.0; bcm.radial_segments = 16; bcm.rings = 1
			bmesh = bcm
		add_mm.call(bmesh, _beacons, bmat, "BackdropBeacons")
	if haze and abyss != Vector2.ZERO:
		var pl := MeshInstance3D.new()
		pl.name = "abyss_floor"
		var pm := PlaneMesh.new()
		pm.size = Vector2(9000, 9000)
		pl.mesh = pm
		pl.position = Vector3(center.x, abyss.x - abyss.y * 1.6, center.z)
		pl.material_override = mat
		pl.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(pl)


## Owner: "pipes and power lines and stuff like that". Pylons stand on the lower roofs near the
## route with conductors running pylon to pylon; cable bundles hang between neighbouring towers.
const PYLON_ARMS := [Vector2(5.25, 13.33), Vector2(4.25, 17.65), Vector2(3.25, 21.73)]  ## insulator ends (x, y), power_pylon.glb


func _power_lines() -> void:
	var cables: Array = []
	# Tower-to-tower bundles, across the haze.
	for i in _sites.size():
		var a: Array = _sites[i]
		var best := -1
		var best_d := 1e9
		for j in _sites.size():
			if j == i:
				continue
			var b: Array = _sites[j]
			var d := Vector2(b[0] - a[0], b[1] - a[1]).length()
			if d > 60.0 and d < 220.0 and d < best_d and _rng.randf() < 0.6:
				best = j
				best_d = d
		if best < 0 or _rng.randf() < 0.35:
			continue
		var b2: Array = _sites[best]
		var lo := maxf(root_y + 120.0, -60.0)
		var hi := minf(float(a[4]), float(b2[4])) - 8.0
		if hi < lo:
			continue
		var h := _rng.randf_range(lo, hi)
		var dir := Vector3(b2[0] - a[0], 0, b2[1] - a[1]).normalized()
		var pa := Vector3(a[0], h, a[1]) + dir * minf(a[2], a[3]) * 0.5
		var pb := Vector3(b2[0], h + _rng.randf_range(-6, 6), b2[1]) - dir * minf(b2[2], b2[3]) * 0.5
		cables.append({"a": pa, "b": pb, "sag": best_d * _rng.randf_range(0.05, 0.12), "r": 0.22,
			"n": _rng.randi_range(2, 5), "spread": Vector3(0, 1.4, 0)})
	# A pylon line over the low roofs beside the route, both sides.
	var path := "res://assets/props/city/power_pylon.glb"
	if pylons and ResourceLoader.exists(path):
		var pylon: PackedScene = load(path)
		# Two lines either side of the route, each pylon on its own block rising out of the haze.
		for side in [-1.0, 1.0]:
			var prev: Node3D = null
			var z := clear_z.y + 60.0
			while z > clear_z.x - 140.0:
				var x: float = side * (42.0 + _rng.randf_range(-6.0, 6.0))
				var top := _rng.randf_range(-14.0, 2.0)
				_box(Vector3(x, (root_y + top) * 0.5, z), Vector3(16, top - root_y, 16))
				var pn: Node3D = pylon.instantiate()
				CityDeco._matte(pn)
				pn.scale = Vector3.ONE * 1.3
				pn.position = Vector3(x, top, z)
				add_child(pn)
				if prev != null:
					var d := (pn.position - prev.position) * Vector3(1, 0, 1)
					var yaw := atan2(d.x, d.z)
					pn.rotation.y = yaw
					if prev.rotation.y == 0.0:
						prev.rotation.y = yaw
					for arm in PYLON_ARMS:
						for sx in [-1.0, 1.0]:
							var la: Vector3 = prev.transform * Vector3(sx * arm.x, arm.y, 0)
							var lb: Vector3 = pn.transform * Vector3(sx * arm.x, arm.y, 0)
							cables.append({"a": la, "b": lb, "sag": la.distance_to(lb) * 0.05, "r": 0.07, "n": 1})
				prev = pn
				z -= _rng.randf_range(50.0, 65.0)
	var lines := CityLines.new()
	lines.cables = cables
	add_child(lines)

