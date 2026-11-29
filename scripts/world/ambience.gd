class_name Ambience
extends Node3D
## The city's ambience (owner 2026-11-28: "fill the space, add ambience, make it feel more
## premium"): six layers, each presentation only (no collision, nothing the sim reads), each its
## own switch while they're being judged:
##   dust    fine grit in the sodium light round the runner; it streaks as you speed up
##   puffs   concrete dust kicked up on landings, slides, wall-run contacts and mantles
##   steam   plumes off roof plant, drifting on one city-wide wind
##   birds   small flocks wheeling over the tallest roofs; they scatter as you run past
##   clouds  a low cloud deck in the sky, lit from below by the city, drifting
##   fogsea  slow fog banks rolling through the streets under the rooftops
##   lamps   designed lighting: lamps on walls over the main line, aimed at it, and crown washes
##           on the tallest towers; the light itself in the world shader (bz_lamps)
##   cables  cables slung between buildings off the routes, a few with a hanging lamp
## Lamps and cables keep clear of the routes (the bot's lines, res://tests/<map>_routes.json).
## BEZEL_AMB: unset = all; "none" = none; or a comma list ("dust,birds").
## Built by Level for night cities (scripts/level.gd _setup_presentation); the map's roofs and
## roof plant come from MapBuilder (metas amb_roofs, amb_props).

const LAYERS := ["dust", "puffs", "steam", "birds", "clouds", "fogsea", "lamps", "cables"]

var level: Node
var player: Player
var atmos := {}
var sky_mat: ShaderMaterial
var env: Environment
var roofs: Array = []   ## [x, top, z, w, d] per roof
var props: Array = []   ## [x, top, z] per piece of roof plant
var quality := 1.0      ## 1 best .. 0.4 (Quality): thins the particle counts
var seed_ := 1
var route_main := PackedVector3Array()  ## the main line's waypoints in order (route lights)
var route_pts := PackedVector3Array()  ## the routes' waypoints (lamps and cables stay clear of them)
var look := ""          ## the world look: a liminal one keeps the city empty and still (no birds, no steam)

var wind := Vector3(1.0, 0.0, 0.35)
var _warm := Color(1.0, 0.72, 0.45)
var _rng := RandomNumberGenerator.new()
var _t := 0.0
var _slow_t := 0.0


## Layers cut after review, only on when BEZEL_AMB names them (fogsea: owner 2026-11-28, "off looks
## better").
const OFF_BY_DEFAULT := ["fogsea"]
static var max_lamps := 16  ## how many of the nearest lamps the world shaders light with (perf probes set it lower)


static func on(layer: String) -> bool:
	var e := OS.get_environment("BEZEL_AMB")
	if e == "" or e == "all":
		return not layer in OFF_BY_DEFAULT
	if e == "none":
		return false
	return layer in e.split(",")


func _ready() -> void:
	name = "Ambience"
	_rng.seed = seed_
	var a := _rng.randf() * TAU
	wind = Vector3(cos(a), 0.0, sin(a)) * _rng.randf_range(0.9, 1.6)
	if atmos.get("city_col") is Array:
		var cc: Array = atmos["city_col"]
		var c := Color(float(cc[0]), float(cc[1]), float(cc[2]))
		var m := maxf(c.r, maxf(c.g, c.b))
		if m > 0.01:
			_warm = Color(c.r / m, c.g / m, c.b / m).lerp(Color.WHITE, 0.35)
	if on("dust"):
		_build_dust()
	if on("puffs"):
		_build_puffs()
	var liminal := look.begins_with("liminal")
	if on("steam") and not liminal:
		_build_steam()
	if on("birds") and not liminal:
		_build_birds()
	if on("clouds") and sky_mat:
		sky_mat.set_shader_parameter("deck", 1.0 if liminal else 0.85)
		sky_mat.set_shader_parameter("deck_col", Color(0.1, 0.13, 0.13) if look == "liminal_night" else Color(0.8, 0.78, 0.82) if liminal else Color(_warm.r * 0.62, _warm.g * 0.5, _warm.b * 0.42))
		sky_mat.set_shader_parameter("deck_wind", Vector2(wind.x, wind.z))
	if on("fogsea"):
		_build_fogsea()
	if on("lamps") or on("cables"):
		await get_tree().physics_frame   # (the walls the fixtures snap to are in the space now)
	if on("lamps") and not liminal:
		_build_lamps()
	if on("cables"):
		_build_cables()
	_lights_init()
	if OS.has_environment("AMB_LOG"):
		print("AMB lights=%d cables=%s route_pts=%d" % [lights.size(), get_node_or_null("AmbCables") != null, route_pts.size()])


func _process(dt: float) -> void:
	if player == null or not is_instance_valid(player):
		return
	_t += dt
	_slow_t -= dt
	var slow := _slow_t <= 0.0
	if slow:
		_slow_t = 0.5
	if _dust:
		_dust_mat.set_shader_parameter("cam_vel", player.velocity)
		if slow:
			var w := String(level.get("weather")) if level else "clear"
			_dust.visible = not (w == "rain" or w == "snow")
	if on("puffs"):
		_puff_tick(dt)
	if slow and not _vents.is_empty():
		var pp := player.global_position
		for v in _vents:
			var e := v as CPUParticles3D
			var near := e.global_position.distance_squared_to(pp) < 240.0 * 240.0
			if e.emitting != near:
				e.emitting = near
	_lights_tick(dt)
	if _flocks.size() > 0:
		_birds_tick(dt)
	if not _sheets.is_empty():
		var cam := get_viewport().get_camera_3d()
		var cp := cam.global_position if cam else player.global_position
		for s in _sheets:
			(s as Node3D).global_position = Vector3(snappedf(cp.x, 8.0), (s as Node3D).global_position.y, snappedf(cp.z, 8.0))
		if slow and env:
			for s in _sheets:
				var m := (s as MeshInstance3D).material_override as ShaderMaterial
				m.set_shader_parameter("col", env.fog_light_color.lerp(_warm * 0.6, 0.25))


# --- dust ---------------------------------------------------------------------------------------

var _dust: CPUParticles3D
var _dust_mat: ShaderMaterial


func _build_dust() -> void:
	var p := CPUParticles3D.new()
	p.name = "AmbDust"
	p.amount = int(900 * quality)
	p.lifetime = 8.0
	p.preprocess = 8.0
	p.local_coords = false
	p.extra_cull_margin = 16384.0
	p.emission_shape = CPUParticles3D.EMISSION_SHAPE_BOX
	p.emission_box_extents = Vector3(15, 6, 15)
	p.direction = wind.normalized() + Vector3(0, 0.2, 0)
	p.spread = 60.0
	p.initial_velocity_min = 0.05
	p.initial_velocity_max = 0.3
	p.gravity = Vector3(0, -0.02, 0)
	var q := QuadMesh.new()
	q.size = Vector2(1, 1)
	_dust_mat = ShaderMaterial.new()
	_dust_mat.shader = preload("res://shaders/ambience_dust.gdshader")
	_dust_mat.set_shader_parameter("tint", Color(_warm, 0.9))
	q.material = _dust_mat
	p.mesh = q
	p.position = Vector3(0, 1.6, 0)
	player.add_child(p)
	_dust = p


# --- puffs --------------------------------------------------------------------------------------

var _puffs: Array[CPUParticles3D] = []
var _puff_i := 0
var _trail_t := 0.0


func _sprite_mat(c: Color, near := 2.0) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = preload("res://shaders/ambience_sprite.gdshader")
	m.set_shader_parameter("tint", c)
	m.set_shader_parameter("near_fade", near)
	return m


func _ramp(peak: float, at := 0.12) -> Gradient:
	var g := Gradient.new()
	g.set_color(0, Color(1, 1, 1, 0))
	g.set_color(1, Color(1, 1, 1, 0))
	g.add_point(at, Color(1, 1, 1, peak))
	return g


func _grow(a: float, b: float) -> Curve:
	var c := Curve.new()
	c.add_point(Vector2(0, a), 0, 0, Curve.TANGENT_LINEAR, Curve.TANGENT_LINEAR)
	c.add_point(Vector2(1, b), 0, 0, Curve.TANGENT_LINEAR, Curve.TANGENT_LINEAR)
	return c


func _build_puffs() -> void:
	var dust := Color(0.62, 0.58, 0.53).lerp(_warm, 0.25)
	for i in 8:
		var p := CPUParticles3D.new()
		p.name = "AmbPuff%d" % i
		p.one_shot = true
		p.emitting = false
		p.amount = 22
		p.lifetime = 0.95
		p.explosiveness = 0.92
		p.local_coords = false
		p.emission_shape = CPUParticles3D.EMISSION_SHAPE_RING
		p.emission_ring_axis = Vector3.UP
		p.emission_ring_radius = 0.35
		p.emission_ring_inner_radius = 0.1
		p.emission_ring_height = 0.05
		p.direction = Vector3.UP
		p.spread = 82.0
		p.flatness = 0.55
		p.initial_velocity_min = 0.8
		p.initial_velocity_max = 2.4
		p.damping_min = 2.5
		p.damping_max = 4.0
		p.gravity = Vector3(0, 0.3, 0) + wind * 0.25
		p.angle_min = 0.0
		p.angle_max = 360.0
		p.scale_amount_min = 0.35
		p.scale_amount_max = 0.7
		p.scale_amount_curve = _grow(0.45, 1.5)
		p.color_ramp = _ramp(0.42, 0.08)
		var q := QuadMesh.new()
		q.size = Vector2(1, 1)
		q.material = _sprite_mat(dust, 0.9)
		p.mesh = q
		add_child(p)
		_puffs.append(p)
	player.landed.connect(_on_landed)
	player.slide_started.connect(func(): _puff(_feet(), 1.0))
	player.jumped.connect(func(): if player.on_floor or player.move_state == Player.Move.GROUND: _puff(_feet(), 0.5))
	player.wall_started.connect(_on_wall)
	player.mantle_started.connect(func(_v: bool, _h: float):
		var f := -player.global_transform.basis.z
		_puff(player.global_position + Vector3(f.x, 0, f.z).normalized() * 0.55 + Vector3(0, _h, 0), 0.6))


func _feet() -> Vector3:
	return player.global_position + Vector3(0, 0.04, 0)


func _on_landed(impact: float) -> void:
	if impact > 2.5:
		_puff(_feet(), clampf(impact / 9.0, 0.45, 1.6))


func _on_wall(side: int) -> void:
	var n := player.wall_normal
	if n.length_squared() < 0.01:
		return
	_puff(player.global_position - n.normalized() * 0.35 + Vector3(0, 0.5, 0), 0.55 if side != 0 else 0.4)


func _puff(at: Vector3, k: float) -> void:
	if _puffs.is_empty():
		return
	var p := _puffs[_puff_i]
	_puff_i = (_puff_i + 1) % _puffs.size()
	p.global_position = at
	p.amount = clampi(int(14 + 16 * k), 8, 40)
	p.initial_velocity_max = 1.4 + 1.6 * k
	p.scale_amount_max = 0.45 + 0.35 * k
	p.restart()


func _puff_tick(dt: float) -> void:
	# a slide on the move leaves a low trail of dust
	if player.move_state == Player.Move.SLIDE and player.on_floor and player.hspeed > 4.0:
		_trail_t -= dt
		if _trail_t <= 0.0:
			_trail_t = 0.09
			_puff(_feet(), 0.35)
	else:
		_trail_t = 0.0


# --- steam --------------------------------------------------------------------------------------

var _vents: Array = []


func _build_steam() -> void:
	var srcs: Array = []
	for p in props:
		if float(p[1]) > 1.0:
			srcs.append(Vector3(float(p[0]), float(p[1]), float(p[2])))
	if srcs.size() < 6:
		for r in roofs:
			if float(r[1]) > 1.5 and float(r[3]) >= 7.0 and float(r[4]) >= 7.0:
				var sx := 1.0 if _rng.randf() < 0.5 else -1.0
				var sz := 1.0 if _rng.randf() < 0.5 else -1.0
				srcs.append(Vector3(float(r[0]) + sx * (float(r[3]) * 0.5 - 1.3), float(r[1]), float(r[2]) + sz * (float(r[4]) * 0.5 - 1.3)))
	# spread out: shuffled, then none within 30 m of another
	for i in range(srcs.size() - 1, 0, -1):
		var j := _rng.randi_range(0, i)
		var tmp = srcs[i]
		srcs[i] = srcs[j]
		srcs[j] = tmp
	var picked: Array = []
	var want := int(18 * quality)
	for s in srcs:
		var ok := true
		for q in picked:
			if (q as Vector3).distance_to(s) < 30.0:
				ok = false
				break
		if ok:
			picked.append(s)
			if picked.size() >= want:
				break
	var col := Color(0.86, 0.8, 0.72).lerp(_warm, 0.4)
	if OS.has_environment("AMB_DEBUG"):
		col = Color(1, 0, 1, 8.0)
	for s in picked:
		var p := CPUParticles3D.new()
		p.name = "AmbSteam"
		p.amount = 40
		p.lifetime = 8.0
		p.preprocess = 8.0
		p.local_coords = false
		p.emission_shape = CPUParticles3D.EMISSION_SHAPE_SPHERE
		p.emission_sphere_radius = 0.35
		p.direction = Vector3.UP
		p.spread = 10.0
		p.initial_velocity_min = 1.4
		p.initial_velocity_max = 2.2
		p.gravity = Vector3(0, 0.12, 0) + wind * 0.4
		p.damping_min = 0.05
		p.damping_max = 0.15
		p.angle_min = 0.0
		p.angle_max = 360.0
		p.angular_velocity_min = -12.0
		p.angular_velocity_max = 12.0
		p.scale_amount_min = 1.2
		p.scale_amount_max = 1.9
		p.scale_amount_curve = _grow(0.5, 4.0)
		p.color_ramp = _ramp(0.34, 0.15)
		var q := QuadMesh.new()
		q.size = Vector2(2.4, 2.4)
		q.material = _sprite_mat(col, 3.5)
		p.mesh = q
		add_child(p)
		p.global_position = (s as Vector3) + Vector3(0, 0.2, 0)
		_vents.append(p)


# --- birds --------------------------------------------------------------------------------------

var _flocks: Array = []   ## {mm, center, n, ang[], rad[], hgt[], spd[], ph[], scare, flee}


func _bird_mesh() -> ArrayMesh:
	var v := PackedVector3Array([
		# body (nose to -Z)
		Vector3(0, 0, -0.2), Vector3(0.045, 0, 0.02), Vector3(0, 0, 0.2),
		Vector3(0, 0, -0.2), Vector3(0, 0, 0.2), Vector3(-0.045, 0, 0.02),
		# wings
		Vector3(0.03, 0, -0.07), Vector3(0.42, 0.02, 0.02), Vector3(0.03, 0, 0.07),
		Vector3(-0.03, 0, -0.07), Vector3(-0.03, 0, 0.07), Vector3(-0.42, 0.02, 0.02),
	])
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = v
	var m := ArrayMesh.new()
	m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	var mat := ShaderMaterial.new()
	mat.shader = preload("res://shaders/ambience_bird.gdshader")
	mat.set_shader_parameter("col", Color(0.2, 0.16, 0.13) if not OS.has_environment("AMB_DEBUG") else Color(1, 0, 1))
	m.surface_set_material(0, mat)
	return m


func _build_birds() -> void:
	# over mid-height roofs, near where the routes run (the tallest towers put them out of sight)
	var tall := roofs.filter(func(r): return float(r[1]) > 6.0 and float(r[1]) < 30.0)
	tall.sort_custom(func(a, b): return float(a[1]) > float(b[1]))
	var centers: Array = []
	for r in tall:
		var c := Vector3(float(r[0]), float(r[1]), float(r[2]))
		var ok := true
		for q in centers:
			if Vector2((q as Vector3).x - c.x, (q as Vector3).z - c.z).length() < 70.0:
				ok = false
				break
		if ok:
			centers.append(c)
			if centers.size() >= 7:
				break
	var mesh := _bird_mesh()
	for c in centers:
		var n := int(_rng.randi_range(14, 26) * clampf(quality + 0.2, 0.5, 1.0))
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.use_custom_data = true
		mm.instance_count = n
		mm.mesh = mesh
		var mi := MultiMeshInstance3D.new()
		mi.name = "AmbFlock"
		mi.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF   # (moved every frame, in _process)
		mi.multimesh = mm
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.extra_cull_margin = 200.0
		add_child(mi)
		var f := {"mm": mm, "center": (c as Vector3) + Vector3(0, _rng.randf_range(9, 16), 0), "n": n,
			"ang": [], "rad": [], "hgt": [], "spd": [], "ph": [], "scare": 0.0, "flee": Vector3.ZERO}
		var dirn := 1.0 if _rng.randf() < 0.5 else -1.0
		for i in n:
			f["ang"].append(_rng.randf() * TAU)
			f["rad"].append(_rng.randf_range(8.0, 18.0))
			f["hgt"].append(_rng.randf_range(-3.0, 4.0))
			f["spd"].append(dirn * _rng.randf_range(0.45, 0.7))
			f["ph"].append(_rng.randf())
		_flocks.append(f)


func _birds_tick(dt: float) -> void:
	var pp := player.global_position
	for f in _flocks:
		var c: Vector3 = f["center"]
		var d := pp.distance_to(c)
		if d > 420.0:
			continue
		if d < 38.0 and player.hspeed > 3.0 and float(f["scare"]) < 0.5:
			f["scare"] = 1.0
			var away := c - pp
			away.y = 0.0
			f["flee"] = away.normalized() if away.length() > 0.1 else Vector3.RIGHT
		f["scare"] = maxf(float(f["scare"]) - dt / 9.0, 0.0)
		var s := smoothstep(0.0, 1.0, float(f["scare"]))
		var mm: MultiMesh = f["mm"]
		for i in int(f["n"]):
			var a: float = f["ang"][i] + float(f["spd"][i]) * dt * (1.0 + s * 1.6)
			f["ang"][i] = a
			var r: float = float(f["rad"][i]) * (1.0 + s * 1.4)
			var ph: float = f["ph"][i]
			var bob := sin(_t * 0.7 + ph * TAU) * 1.2
			var p := c + Vector3(cos(a) * r, float(f["hgt"][i]) + bob + s * 14.0, sin(a) * r) + (f["flee"] as Vector3) * s * 26.0
			var sg := signf(float(f["spd"][i]))
			var tan := Vector3(-sin(a), 0.0, cos(a)) * sg + Vector3(0, cos(_t * 0.7 + ph * TAU) * 0.08 + s * 0.35, 0)
			var b := Basis.looking_at(tan.normalized(), Vector3.UP)
			b = b * Basis(Vector3(0, 0, 1), -sg * 0.35)   # banked into the turn
			mm.set_instance_transform(i, Transform3D(b.scaled(Vector3.ONE * 1.7), p))
			var beat := 0.15 + 0.85 * maxf(s, maxf(0.0, sin(_t * 0.9 + ph * 11.0)) * 0.6)
			mm.set_instance_custom_data(i, Color(ph, beat, 0, 0))


# --- fog sea ------------------------------------------------------------------------------------

var _sheets: Array = []


func _build_fogsea() -> void:
	var floor_y := float(atmos.get("fog_floor", -6.0))
	var layers := [[floor_y - 1.0, 0.34, 0.0], [floor_y - 4.5, 0.3, 31.7], [floor_y - 9.0, 0.28, 77.3]]
	for L in layers:
		var pm := PlaneMesh.new()
		pm.size = Vector2(1400, 1400)
		var mi := MeshInstance3D.new()
		mi.name = "AmbFogSheet"
		mi.mesh = pm
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var m := ShaderMaterial.new()
		m.shader = preload("res://shaders/ambience_fog.gdshader")
		m.set_shader_parameter("density", float(L[1]))
		m.set_shader_parameter("seed", float(L[2]))
		m.set_shader_parameter("wind", Vector2(wind.x, wind.z) * 1.4)
		m.set_shader_parameter("col", env.fog_light_color if env else Color(0.45, 0.4, 0.36))
		mi.material_override = m
		mi.extra_cull_margin = 16384.0
		add_child(mi)
		mi.global_position = Vector3(0, float(L[0]), 0)
		_sheets.append(mi)


# --- set dressing: lamps and cables -------------------------------------------------------------

## The nearest route point's horizontal distance from p, among those within dy of p's height.
func _route_clear(p: Vector3, dy: float) -> float:
	var best := INF
	for r in route_pts:
		if absf(r.y - p.y) < dy:
			best = minf(best, Vector2(r.x - p.x, r.z - p.z).length())
	return best


## The city's lamps (owner 2026-11-28: "lighting is super important"; then "feels repetitive,
## needs variety, lighting needs to be moody"). A cast of light types, each with a job:
##   sodium   deep-orange wall packs over the main line, aimed at it, at an irregular rhythm
##            (16-38 m), sometimes in pairs: the way on is the warm light ahead
##   tube     cold fluorescent tubes: a wide flat spill, some along the line, some off it
##   failing  a sodium lamp that flickers or stutters; and now and then a dead fixture, no light
##   beacon   red aviation lights blinking slowly on the tallest crowns (no spill)
##   wash     cool light down the faces of a few landmark towers, from their tops
##   bulb     the cables' hanging bulbs: small warm pools
## The light itself is the world shaders' (bz_lamps in deadlock_core: the nearest 16, re-picked
## four times a second, their flicker written every frame).
var lights: Array = []   ## [pos, range, aim, cos edge, colour, intensity, kind (0 steady, 1 flicker, 2 stutter), phase]
var _ltex: ImageTexture
var _limg: Image
var _lt := 0.0
var _near: Array = []
## The lamps in the air (gta-lamp-haze branch, after ben3d.ca's GTA 6 frame breakdown: "nearly all local
## lights have volumetrics, including at long distance"): the nearest HAZE_N within HAZE_REACH m, a
## HAZE_N x 2 float texture (row 0 position + reach, row 1 colour x intensity x reach) that shaders/post_ink
## reads to add each lamp's light scattered in the city's haze along every view ray.
const HAZE_N := 48
const HAZE_REACH := 500.0
var _htex: ImageTexture
var _himg: Image
var _haze_on := not OS.has_environment("BEZEL_NO_HAZE")
const HAZE_FADE := 0.0045  ## per m: a lamp's light lost on the way to the eye (shaders/post_ink haze_fade)


## How many lamps light the haze (Settings video/haze: off 0, low 16, medium 32, high 48).
static func haze_lamps() -> int:
	if OS.has_environment("BEZEL_NO_HAZE"):
		return 0
	var st := (Engine.get_main_loop() as SceneTree).root.get_node_or_null(^"/root/Settings")
	var q := String(st.call("get_value", "video/haze")) if st else "high"
	return {"off": 0, "low": 16, "medium": 32, "high": 48}.get(q, 48)
const SODIUM := Color(1.0, 0.64, 0.34)
const TUBE := Color(0.72, 0.9, 1.0)
const WASH := Color(0.5, 0.72, 1.0)
const BULB := Color(1.0, 0.7, 0.4)


func _build_lamps() -> void:
	var main: PackedVector3Array = route_main if not route_main.is_empty() else route_pts
	var acc := 999.0
	var gap := _rng.randf_range(16.0, 38.0)
	var prev := Vector3.INF
	for p in main:
		if prev != Vector3.INF:
			acc += p.distance_to(prev)
		prev = p
		if acc < gap:
			continue
		var m := _wall_mount(p)
		if m.is_empty():
			continue
		var roll := _rng.randf()
		var sn := _snap(m[0], m[1], 1.25 if (roll >= 0.08 and roll < 0.3) else 0.35)
		if sn.is_empty():
			continue   # (no wall really there: never a lamp in the air)
		acc = 0.0
		gap = _rng.randf_range(16.0, 38.0)
		var mount: Vector3 = sn[0]
		var out: Vector3 = sn[1]
		var aim := (p + Vector3(0, 0.3, 0) - mount).normalized()
		if roll < 0.08:
			_fixture(mount, out, SODIUM, "dead")   # a dead one: the dark between
		elif roll < 0.3:
			lights.append([mount + out * 0.3, 18.0, Vector3(0, -1, 0), -0.2, TUBE, 1.5, 1 if _rng.randf() < 0.25 else 0, _rng.randf() * 100.0])
			_fixture(mount, out, TUBE, "tube")
		else:
			var kind := 0
			if _rng.randf() < 0.14:
				kind = 1 if _rng.randf() < 0.5 else 2
			lights.append([mount + out * 0.45, 26.0, aim, 0.35, SODIUM, 2.0, kind, _rng.randf() * 100.0])
			_fixture(mount, out, SODIUM, "pack")
			var along := out.cross(Vector3.UP).normalized() * _rng.randf_range(3.0, 5.0)
			if _rng.randf() < 0.25 and not _snap(mount + along, out, 0.35).is_empty():   # a pair along the same wall
				lights.append([mount + along + out * 0.45, 22.0, aim, 0.35, SODIUM, 1.6, 0, _rng.randf() * 100.0])
				_fixture(mount + along, out, SODIUM, "pack")
	# beacons on the tallest crowns, and cool washes down a few landmark towers
	var tall := roofs.filter(func(r): return float(r[1]) > 25.0 and float(r[3]) >= 8.0 and float(r[4]) >= 8.0)
	tall.sort_custom(func(a, b): return float(a[1]) > float(b[1]))
	var washed := 0
	for k in mini(tall.size(), 14):
		var r: Array = tall[k]
		var c := Vector3(float(r[0]), float(r[1]), float(r[2]))
		var bt := _roof_at(c + Vector3(float(r[3]) * 0.35 * (1 if k % 2 == 0 else -1), 0, float(r[4]) * 0.35))
		if bt != Vector3.INF:
			_beacon(bt + Vector3(0, 0.3, 0), k)
		if washed < 4 and (route_pts.is_empty() or _route_clear(c, 999.0) < 160.0) and _rng.randf() < 0.6:
			var out: Vector3 = [Vector3.RIGHT, Vector3.BACK, Vector3.LEFT, Vector3.FORWARD][_rng.randi_range(0, 3)]
			var half := Vector3(float(r[3]) * 0.5, 0, float(r[4]) * 0.5)
			var sw := _snap(Vector3(c.x, c.y - 0.6, c.z) + out * Vector3(half.x, 0, half.z).dot(out.abs()), out, 0.35)
			if sw.is_empty():
				continue
			var mount: Vector3 = sw[0]
			out = sw[1]
			lights.append([mount + out * 0.8, 60.0, (Vector3.DOWN * 0.92 + out * 0.15).normalized(), 0.7, WASH, 2.0, 0, 0.0])
			_fixture(mount, out, WASH, "pack")
			washed += 1


func _lights_init() -> void:
	if lights.is_empty():
		return
	_limg = Image.create(16, 3, false, Image.FORMAT_RGBAF)
	_ltex = ImageTexture.create_from_image(_limg)
	RenderingServer.global_shader_parameter_set("bz_lights", _ltex)
	if _haze_on:
		_himg = Image.create(HAZE_N, 2, false, Image.FORMAT_RGBAF)
		_htex = ImageTexture.create_from_image(_himg)
		RenderingServer.global_shader_parameter_set("bz_haze", _htex)
	_lights_tick(1.0)


## Where to hang a lamp for the route point p: the nearest wall (a roof's side) within 9 m whose
## roof is at least 5 m over p, not the roof p is on. [mount point on the wall, outward normal].
func _wall_mount(p: Vector3) -> Array:
	var best := []
	var bd := 9.0
	for r in roofs:
		var top := float(r[1])
		if top < p.y + 5.0:
			continue
		var hx := float(r[3]) * 0.5
		var hz := float(r[4]) * 0.5
		var cx := float(r[0])
		var cz := float(r[2])
		var qx := clampf(p.x, cx - hx, cx + hx)
		var qz := clampf(p.z, cz - hz, cz + hz)
		var d := Vector2(p.x - qx, p.z - qz).length()
		if d < 0.6 or d > bd:
			continue
		var out := Vector3(p.x - qx, 0, p.z - qz).normalized()
		out = Vector3(signf(out.x), 0, 0) if absf(out.x) > absf(out.z) else Vector3(0, 0, signf(out.z))
		var y := minf(p.y + _rng.randf_range(4.2, 6.5), top - 0.6)
		bd = d
		best = [Vector3(qx, y, qz), out]
	return best


var _house_mat: StandardMaterial3D


## A fixture: "pack" (a wall pack with a glowing lens and halo), "tube" (a long fluorescent tube
## on brackets), "dead" (a wall pack, unlit).
func _fixture(at: Vector3, out: Vector3, col: Color, kind: String) -> void:
	var root := Node3D.new()
	root.name = "AmbLamp"
	add_child(root)
	root.global_position = at
	root.look_at(at - out, Vector3.UP)   # local +Z out of the wall
	if _house_mat == null:
		_house_mat = StandardMaterial3D.new()
		_house_mat.albedo_color = Color(0.06, 0.062, 0.066)
	if kind == "tube":
		_tube_fixture(root, col)
		return
	var house := MeshInstance3D.new()
	var hb := BoxMesh.new()
	hb.size = Vector3(0.62, 0.22, 0.4)
	house.mesh = hb
	house.material_override = _house_mat
	house.position = Vector3(0, 0.06, 0.2)
	root.add_child(house)
	if kind == "dead":
		return
	var lens := MeshInstance3D.new()
	var lb := BoxMesh.new()
	lb.size = Vector3(0.52, 0.04, 0.3)
	lens.mesh = lb
	var lm := StandardMaterial3D.new()
	lm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	lm.albedo_color = col * 4.5
	lens.material_override = lm
	lens.position = Vector3(0, -0.07, 0.22)
	lens.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(lens)
	var halo := MeshInstance3D.new()
	var qm := QuadMesh.new()
	qm.size = Vector2(2.4, 2.4)
	halo.mesh = qm
	var hm := ShaderMaterial.new()
	hm.shader = preload("res://shaders/ambience_halo.gdshader")
	hm.set_shader_parameter("color", col)
	hm.set_shader_parameter("strength", 1.0)
	halo.material_override = hm
	halo.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	halo.position = Vector3(0, -0.12, 0.35)
	root.add_child(halo)
	_lens_of[lights.size() - 1] = [lm, hm, col * 4.5]


## A twin-tube fluorescent strip (8 ft, two T8 tubes), on two standoff brackets off the wall:
## a painted steel channel with ballast end caps, four lamp holders, the tubes (phosphor body,
## darker ends: shaders/ambience_tube.gdshader) and a long soft glow. Meshes shared by all of them.
static var _tube_parts := {}


func _tube_fixture(root: Node3D, col: Color) -> void:
	if OS.has_environment("AMB_LOG"):
		print("AMB tube at ", root.global_position, " out ", root.global_transform.basis.z)
	if _tube_parts.is_empty():
		var steel := StandardMaterial3D.new()
		steel.albedo_color = Color(0.62, 0.63, 0.62)
		steel.roughness = 0.55
		steel.metallic = 0.2
		var dark := StandardMaterial3D.new()
		dark.albedo_color = Color(0.1, 0.1, 0.11)
		var chan := BoxMesh.new()
		chan.size = Vector3(2.44, 0.075, 0.05)
		var lip := BoxMesh.new()
		lip.size = Vector3(2.44, 0.012, 0.03)
		var cap := BoxMesh.new()
		cap.size = Vector3(0.05, 0.1, 0.075)
		var holder := BoxMesh.new()
		holder.size = Vector3(0.022, 0.04, 0.05)
		var bracket := BoxMesh.new()
		bracket.size = Vector3(0.04, 0.05, 0.09)
		var tube := CylinderMesh.new()
		tube.top_radius = 0.0135
		tube.bottom_radius = 0.0135
		tube.height = 2.36
		tube.radial_segments = 10
		tube.rings = 1
		_tube_parts = {"steel": steel, "dark": dark, "chan": chan, "lip": lip, "cap": cap, "holder": holder, "bracket": bracket, "tube": tube}
	var P: Dictionary = _tube_parts
	var add := func(mesh: Mesh, mat: Material, pos: Vector3, rot := Vector3.ZERO) -> MeshInstance3D:
		var mi := MeshInstance3D.new()
		mi.mesh = mesh
		mi.material_override = mat
		mi.position = pos
		mi.rotation = rot
		root.add_child(mi)
		return mi
	# (local: x along the fixture, +z out of the wall, y up; the brackets stand it 9 cm off)
	for bx in [-0.8, 0.8]:
		add.call(P["bracket"], P["dark"], Vector3(bx, 0, 0.045))
	add.call(P["chan"], P["steel"], Vector3(0, 0, 0.115))
	add.call(P["lip"], P["steel"], Vector3(0, 0.042, 0.13))
	add.call(P["lip"], P["steel"], Vector3(0, -0.042, 0.13))
	for ex in [-1.195, 1.195]:
		add.call(P["cap"], P["steel"], Vector3(ex, 0, 0.13))
		for ty in [-0.022, 0.022]:
			add.call(P["holder"], P["dark"], Vector3(ex * 0.985, ty, 0.16))
	var tm := ShaderMaterial.new()
	tm.shader = preload("res://shaders/ambience_tube.gdshader")
	tm.set_shader_parameter("color", col)
	for ty in [-0.022, 0.022]:
		var t: MeshInstance3D = add.call(P["tube"], tm, Vector3(0, ty, 0.165), Vector3(0, 0, PI * 0.5))
		t.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var halo := MeshInstance3D.new()
	var qm := QuadMesh.new()
	qm.size = Vector2(4.2, 1.3)
	halo.mesh = qm
	var hm := ShaderMaterial.new()
	hm.shader = preload("res://shaders/ambience_halo.gdshader")
	hm.set_shader_parameter("color", col)
	hm.set_shader_parameter("strength", 0.55)
	halo.material_override = hm
	halo.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	halo.position = Vector3(0, 0, 0.25)
	root.add_child(halo)
	_lens_of[lights.size() - 1] = [tm, hm, col]


var _lens_of := {}   ## light index -> [lens material, halo material, lit colour] (flicker dims them too)


## A red aviation beacon: a small lamp that blinks slowly (no spill).
func _beacon(at: Vector3, k: int) -> void:
	var s := MeshInstance3D.new()
	var sp := SphereMesh.new()
	sp.radius = 0.25
	sp.height = 0.5
	sp.radial_segments = 8
	sp.rings = 4
	s.mesh = sp
	var m := ShaderMaterial.new()
	m.shader = preload("res://shaders/ambience_beacon.gdshader")
	m.set_shader_parameter("phase", float(k) * 0.37)
	s.material_override = m
	s.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(s)
	s.global_position = at


## Flicker: 1 a failing tube's buzz (fast dips), 2 a stutter (off for a beat now and then).
func _flicker(kind: int, ph: float) -> float:
	var t := _t + ph
	if kind == 1:
		var buzz := 0.85 + 0.15 * sin(t * 47.0) * sin(t * 13.0)
		return buzz * (0.15 if fmod(t * 0.7, 3.1) < 0.18 else 1.0)
	if kind == 2:
		var c := fmod(t, 5.3)
		return 0.0 if (c < 0.12 or (c > 0.25 and c < 0.32) or (c > 2.0 and c < 2.6)) else 1.0
	return 1.0


## Lamps in your gear's colour (owner 2026-11-28: "can we try making lights match your gear
## colour"): every lamp's light, lens, tube and halo eases to the band colour of the gear you're in
## (Level._band_col) as you shift, keeping a tenth of its own tint (sodium a touch warmer than a
## tube) and evened out in brightness, so a dark gear doesn't dim the city. Beacons stay red.
## BEZEL_GEAR_LAMPS=0: their own colours.
const GEAR_MIX := 1.0
var _gear := Color(-1, 0, 0)
var _gear_on := OS.get_environment("BEZEL_GEAR_LAMPS") != "0"


func _tint(c: Color) -> Color:
	if not _gear_on or _gear.r < 0.0:
		return c
	return c.lerp(_gear, GEAR_MIX)


## The lamp colour for a gear's band colour: saturated well past the band itself (the lamps mix
## with midnight's blue moonlight, which turned red to pink and yellow to off-white), normalised,
## and lifted, a little more for the warm ones (red, yellow) that the blue fights hardest.
## (owner: "redline is red and the yellow isn't yellow enough")
static func _gear_lamp(band: Color) -> Color:
	# full saturation at the band's own hue (hue kept: yellow stays yellow, not orange)
	var g := Color.from_hsv(band.h, 1.0, 1.0)
	var warm := clampf((g.r - g.b) * 1.2, 0.0, 1.0)   # reds and yellows
	return g * (1.35 + 0.35 * warm)


func _gear_tick(dt: float) -> bool:
	if not _gear_on or level == null:
		return false
	var band: Color = level.get("_band_col") if level.get("_band_col") != null else Color.WHITE
	var want := LightTune.gear_color(Dims.dim(), band)
	if _gear.r < 0.0:
		_gear = want
		return true
	var d := Vector3(want.r - _gear.r, want.g - _gear.g, want.b - _gear.b).length()
	if d < 0.002:
		return false
	_gear = _gear.lerp(want, 1.0 - exp(-dt * 12.0))
	return true


func _lights_tick(dt: float) -> void:
	if _ltex == null:
		return
	var regear := _gear_tick(dt)
	if regear:
		# every fixture's glow to the new colour (the flickering ones are redone below)
		for idx in _lens_of:
			var lm: Array = _lens_of[idx]
			var base: Color = lights[idx][4]
			var tc := _tint(base)
			if lm[0] is StandardMaterial3D:
				(lm[0] as StandardMaterial3D).albedo_color = tc * ((lm[2] as Color).get_luminance() / maxf(base.get_luminance(), 0.01))
			else:
				(lm[0] as ShaderMaterial).set_shader_parameter("color", tc)
			(lm[1] as ShaderMaterial).set_shader_parameter("color", tc)
	_lt -= dt
	if _lt <= 0.0:
		_lt = 0.25
		var cam := get_viewport().get_camera_3d()
		var cp: Vector3 = cam.global_position if cam else (player.global_position if player else Vector3.ZERO)
		var order := range(lights.size())
		order.sort_custom(func(a, b): return (lights[a][0] as Vector3).distance_to(cp) - float(lights[a][1]) < (lights[b][0] as Vector3).distance_to(cp) - float(lights[b][1]))
		_near = order.slice(0, mini(16, order.size()))
		if _himg:
			_haze_fill(cp, order)
	for k in _near.size():
		var idx: int = _near[k]
		var L: Array = lights[idx]
		var p: Vector3 = L[0]
		var a: Vector3 = L[2]
		var c: Color = _tint(L[4])
		var fl := _flicker(int(L[6]), float(L[7]))
		_limg.set_pixel(k, 0, Color(p.x, p.y, p.z, float(L[1]) * LightTune.f("lamp_reach", 1.0)))
		_limg.set_pixel(k, 1, Color(a.x, a.y, a.z, float(L[3])))
		_limg.set_pixel(k, 2, Color(c.r, c.g, c.b, float(L[5]) * fl * (1.5 if _gear_on else 1.0) * LightTune.f("lamp_strength", 1.0)))
		if int(L[6]) != 0 and _lens_of.has(idx):
			var lm: Array = _lens_of[idx]
			if lm[0] is StandardMaterial3D:
				(lm[0] as StandardMaterial3D).albedo_color = _tint(L[4]) * ((lm[2] as Color).get_luminance() / maxf((L[4] as Color).get_luminance(), 0.01)) * maxf(fl, 0.08)
			else:
				(lm[0] as ShaderMaterial).set_shader_parameter("level", maxf(fl, 0.06))
			(lm[1] as ShaderMaterial).set_shader_parameter("strength", fl)
	_ltex.update(_limg)
	RenderingServer.global_shader_parameter_set("bz_lights_n", Vector4(mini(_near.size(), max_lamps), 0, 0, 0))
	RenderingServer.global_shader_parameter_set("bz_lamp_flood", Vector4(LightTune.f("flood", 0.0), LightTune.f("flood_reach", 2.4), 0, 0))


## The haze list: the nearest lamps out to HAZE_REACH (order: the lamps nearest first), each with its
## flicker as it is now; bz_haze_n.x how many, .y the haze's strength.
func _haze_fill(cp: Vector3, order: Array) -> void:
	var n := 0
	var cap := haze_lamps()
	for idx in order:
		if n >= cap:
			break
		var L: Array = lights[idx]
		var p: Vector3 = L[0]
		if p.distance_to(cp) > HAZE_REACH:
			break
		var c: Color = _tint(L[4])
		_himg.set_pixel(n, 0, Color(p.x, p.y, p.z, float(L[1])))
		var k := float(L[5]) * _flicker(int(L[6]), float(L[7])) * float(L[1])  # (colour x intensity x reach: one multiply less a pixel)
		# (a: its light's fade on the way to the eye, worked out here once, not on every pixel)
		_himg.set_pixel(n, 1, Color(c.r * k, c.g * k, c.b * k, exp(-HAZE_FADE * p.distance_to(cp))))
		n += 1
	_htex.update(_himg)
	RenderingServer.global_shader_parameter_set("bz_haze_n", Vector4(n, LightTune.f("haze", 1.0), 0, 0))


func _exit_tree() -> void:
	if _htex != null:
		RenderingServer.global_shader_parameter_set("bz_haze_n", Vector4.ZERO)
	if _ltex != null:
		RenderingServer.global_shader_parameter_set("bz_lights_n", Vector4.ZERO)
		RenderingServer.global_shader_parameter_set("bz_lamp_flood", Vector4(0, 1, 0, 0))


func _build_cables() -> void:
	if route_pts.is_empty():
		return   # (no route lines to keep clear of: no cables, never one across a route)
	var tall := roofs.filter(func(r): return float(r[1]) > 6.0 and float(r[3]) >= 6.0 and float(r[4]) >= 6.0)
	var pairs: Array = []
	for i in tall.size():
		for j in range(i + 1, tall.size()):
			var a: Array = tall[i]
			var b: Array = tall[j]
			var d := Vector2(float(a[0]) - float(b[0]), float(a[2]) - float(b[2])).length()
			if d < 16.0 or d > 42.0:
				continue
			pairs.append([a, b])
	for i in range(pairs.size() - 1, 0, -1):
		var j := _rng.randi_range(0, i)
		var tmp = pairs[i]
		pairs[i] = pairs[j]
		pairs[j] = tmp
	var verts := PackedVector3Array()
	var bulbs: Array = []
	var made := 0
	var want := int(40 * quality + 6)
	for pr in pairs:
		var a: Array = pr[0]
		var b: Array = pr[1]
		# hung off each building's facing wall, a few metres under its roof
		var ca := Vector3(float(a[0]), 0, float(a[2]))
		var cb := Vector3(float(b[0]), 0, float(b[2]))
		var dir := (cb - ca).normalized()
		var sa := _snap(_wall_point(a, dir) + Vector3(0, float(a[1]) - _rng.randf_range(1.5, 6.0), 0), dir, 0.1)
		var sb := _snap(_wall_point(b, -dir) + Vector3(0, float(b[1]) - _rng.randf_range(1.5, 6.0), 0), -dir, 0.1)
		if sa.is_empty() or sb.is_empty():
			continue
		var pa: Vector3 = sa[0]
		var pb: Vector3 = sb[0]
		var mid := (pa + pb) * 0.5
		var sag := pa.distance_to(pb) * _rng.randf_range(0.06, 0.12)
		if not route_pts.is_empty():
			var low := minf(pa.y, pb.y) - sag
			if _route_clear(Vector3(mid.x, low, mid.z), 9.0) < 14.0 or _route_clear(pa, 9.0) < 10.0 or _route_clear(pb, 9.0) < 10.0:
				continue
		var n := 14
		var prev := pa
		for k in range(1, n + 1):
			var t := float(k) / n
			var q := pa.lerp(pb, t) - Vector3(0, sag * 4.0 * t * (1.0 - t), 0)
			_tube(verts, prev, q, 0.06)
			prev = q
		if _rng.randf() < 0.35:
			var bp := pa.lerp(pb, 0.5) - Vector3(0, sag + 0.5, 0)
			bulbs.append(bp)
			lights.append([bp, 12.0, Vector3.DOWN, -2.0, BULB, 1.0, 0, 0.0])
		made += 1
		if made >= want:
			break
	if verts.is_empty():
		return
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = verts
	var m := ArrayMesh.new()
	m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.015, 0.016, 0.018)
	mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	var mi := MeshInstance3D.new()
	mi.name = "AmbCables"
	mi.mesh = m
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mi)
	var bm := StandardMaterial3D.new()
	bm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	bm.albedo_color = Color(1.0, 0.8, 0.55) * 3.0
	for p in bulbs:
		var s := MeshInstance3D.new()
		var sp := SphereMesh.new()
		sp.radius = 0.16
		sp.height = 0.32
		sp.radial_segments = 8
		sp.rings = 4
		s.mesh = sp
		s.material_override = bm
		s.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(s)
		s.global_position = p
		var wire := MeshInstance3D.new()   # the drop from the cable
		var wm := BoxMesh.new()
		wm.size = Vector3(0.02, 0.5, 0.02)
		wire.mesh = wm
		wire.material_override = mat
		add_child(wire)
		wire.global_position = p + Vector3(0, 0.33, 0)


## Where a line from the roof's centre along dir leaves its footprint (a point on that wall).
func _wall_point(r: Array, dir: Vector3) -> Vector3:
	var hx := float(r[3]) * 0.5
	var hz := float(r[4]) * 0.5
	var tx := hx / maxf(absf(dir.x), 1e-4)
	var tz := hz / maxf(absf(dir.z), 1e-4)
	return Vector3(float(r[0]), 0, float(r[2])) + dir * minf(tx, tz) * 0.98


## A thin triangular tube from a to b (three faces).
func _tube(v: PackedVector3Array, a: Vector3, b: Vector3, r: float) -> void:
	var d := (b - a).normalized()
	var u := d.cross(Vector3.UP)
	if u.length_squared() < 1e-6:
		u = d.cross(Vector3.RIGHT)
	u = u.normalized()
	var w := d.cross(u).normalized()
	var o := [u * r, (-u * 0.5 + w * 0.866) * r, (-u * 0.5 - w * 0.866) * r]
	for i in 3:
		var o0: Vector3 = o[i]
		var o1: Vector3 = o[(i + 1) % 3]
		v.append_array([a + o0, b + o0, b + o1, a + o0, b + o1, a + o1])


## The real wall near mount facing out: a ray in from 2 m outside; the hit must face out (within
## ~35 degrees) and, for a fixture half_w wide, the wall must carry on both sides of it.
## [point on the wall, its outward normal (level)], or [] (nothing solid there: no fixture).
func _snap(mount: Vector3, out: Vector3, half_w: float) -> Array:
	var space := get_world_3d().direct_space_state
	var hit := _ray_in(space, mount, out)
	if hit.is_empty():
		return []
	var n: Vector3 = hit["normal"]
	n.y = 0.0
	if n.length() < 0.8 or n.normalized().dot(out) < 0.8:
		return []
	n = n.normalized()
	var at: Vector3 = hit["position"]
	if half_w > 0.15:
		var side := n.cross(Vector3.UP).normalized() * half_w
		for e in [at + side, at - side]:
			var h2 := _ray_in(space, e, n)
			if h2.is_empty() or (h2["position"] as Vector3).distance_to(e) > 0.25:
				return []
	return [at, n]


func _ray_in(space: PhysicsDirectSpaceState3D, at: Vector3, out: Vector3) -> Dictionary:
	var q := PhysicsRayQueryParameters3D.create(at + out * 2.0, at - out * 1.5, 0xFFFFFFFF & ~(1 << 9))
	return space.intersect_ray(q)


## The roof's top at p (a ray down from well above), or INF when there's no flat top there.
func _roof_at(p: Vector3) -> Vector3:
	var space := get_world_3d().direct_space_state
	var q := PhysicsRayQueryParameters3D.create(p + Vector3(0, 6, 0), p - Vector3(0, 4, 0), 0xFFFFFFFF & ~(1 << 9))
	var hit := space.intersect_ray(q)
	if hit.is_empty() or (hit["normal"] as Vector3).y < 0.85:
		return Vector3.INF
	return hit["position"]
