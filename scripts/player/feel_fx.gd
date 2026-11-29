class_name FeelFx
extends Node3D
## Movement feel, presentation only (never touches the sim): dust and sparks under a slide,
## a dust ring on hard landings, a puff on jumps, grit off the wall on a wall-run, speed streaks
## in the air around you, and the sounds of all of it (footsteps, wind with speed, the slide
## scrape, landing thumps). Colours stay in the world's greys (design system: band colour only
## means a band); sparks are the one warm white, bright enough to catch the glow.

const DUST := Color(0.78, 0.77, 0.74)
const SPARK := Color(1.7, 1.25, 0.75)  # HDR: past the glow threshold
const STREAK := Color(0.85, 0.88, 0.92)

var player: Player
@export var streak_min := 11.0  ## speed where the air streaks start
var _slide_dust: CPUParticles3D
var _slide_sparks: CPUParticles3D
var _wall_grit: CPUParticles3D
var _streaks: CPUParticles3D
var _bursts: Array[CPUParticles3D] = []
var _burst_i := 0
var _wind: AudioStreamPlayer
var _scrape: AudioStreamPlayer
var _steps: Array[AudioStreamPlayer] = []
var _step_i := 0
var _thump: AudioStreamPlayer


func _ready() -> void:
	top_level = true
	_slide_dust = _emitter(48, 0.7, _soft_mesh(0.22, DUST, 0.32))
	_slide_dust.spread = 28.0
	_slide_dust.initial_velocity_min = 1.0
	_slide_dust.initial_velocity_max = 2.6
	_slide_dust.gravity = Vector3(0, 0.6, 0)
	_slide_dust.damping_min = 8.0
	_slide_dust.damping_max = 14.0
	_slide_dust.scale_amount_min = 0.6
	_slide_dust.scale_amount_max = 1.6
	_slide_dust.scale_amount_curve = _curve([Vector2(0, 0.4), Vector2(0.3, 1.0), Vector2(1, 1.4)])
	_slide_dust.color_ramp = _fade()
	_slide_dust.emission_shape = CPUParticles3D.EMISSION_SHAPE_BOX
	_slide_dust.emission_box_extents = Vector3(0.25, 0.02, 0.25)

	_slide_sparks = _emitter(28, 0.22, _streak_mesh(0.005, 0.07, SPARK, true))
	_slide_sparks.spread = 18.0
	_slide_sparks.initial_velocity_min = 3.0
	_slide_sparks.initial_velocity_max = 7.0
	_slide_sparks.gravity = Vector3(0, -12, 0)
	_slide_sparks.damping_min = 6.0
	_slide_sparks.damping_max = 12.0
	_slide_sparks.particle_flag_align_y = true
	_slide_sparks.color_ramp = _fade()

	_wall_grit = _emitter(36, 0.5, _soft_mesh(0.16, DUST, 0.5))
	_wall_grit.spread = 35.0
	_wall_grit.initial_velocity_min = 0.6
	_wall_grit.initial_velocity_max = 1.8
	_wall_grit.gravity = Vector3(0, -3, 0)
	_wall_grit.damping_min = 6.0
	_wall_grit.damping_max = 10.0
	_wall_grit.color_ramp = _fade()
	_wall_grit.emission_shape = CPUParticles3D.EMISSION_SHAPE_SPHERE
	_wall_grit.emission_sphere_radius = 0.25

	# Speed streaks: thin lines in a ring round your direction of travel, drifting back past
	# you, so the air itself shows the speed. Off below ~11 m/s, full by ~18.
	_streaks = _emitter(70, 0.45, _streak_mesh(0.006, 0.9, STREAK, false))
	_streaks.emission_shape = CPUParticles3D.EMISSION_SHAPE_RING
	_streaks.emission_ring_radius = 3.0
	_streaks.emission_ring_inner_radius = 1.5
	_streaks.emission_ring_height = 0.5
	_streaks.spread = 0.0
	_streaks.gravity = Vector3.ZERO
	_streaks.particle_flag_align_y = true
	_streaks.color_ramp = _fade(true)

	for i in 4:
		var b := _emitter(26, 0.75, _soft_mesh(0.24, DUST, 0.38))
		b.one_shot = true
		b.explosiveness = 0.95
		b.emission_shape = CPUParticles3D.EMISSION_SHAPE_RING
		b.emission_ring_axis = Vector3.UP
		b.emission_ring_radius = 0.35
		b.emission_ring_inner_radius = 0.2
		b.emission_ring_height = 0.02
		b.direction = Vector3(1, 0.15, 0)
		b.spread = 180.0
		b.flatness = 0.85
		b.initial_velocity_min = 1.2
		b.initial_velocity_max = 3.2
		b.damping_min = 3.0
		b.damping_max = 5.0
		b.gravity = Vector3(0, 0.3, 0)
		b.scale_amount_curve = _curve([Vector2(0, 0.5), Vector2(1, 1.6)])
		b.color_ramp = _fade()
		_bursts.append(b)

	_wind = _audio("wind.wav", -60.0, true)
	# Owner: "the wind whoosh should be more backgrounded and muffled". The Wind bus (low-pass at
	# 650 Hz) is in default_bus_layout.tres, made at startup. (It was added at runtime first,
	# and the owner heard all audio break on the web build after that change.)
	if AudioServer.get_bus_index(&"Wind") != -1:
		_wind.bus = &"Wind"
	_wind.play()
	_scrape = _audio("slide.wav", -60.0, true)
	_scrape.play()
	# Recorded footsteps (CC0, docs/CREDITS.md): three short, matched takes (owner: six mixed
	# takes sounded disjointed), picked at random per step.
	for i in 3:
		_steps.append(_audio("step_%d.wav" % (i + 1), -17.0))
	_thump = _audio("land.wav", -12.0)

	player.stepped.connect(_on_step)
	player.landed.connect(_on_landed)
	player.jumped.connect(_on_jumped)
	player.slide_started.connect(func(): _burst(_feet(), 0.6))


## Footsteps follow the world body's feet when it plays clips (a foot coming down on the
## ground, BodyRig.foot_planted); otherwise the camera bob's step timer (player.stepped). The
## body is added after this node, so it's picked up here on the first frame it exists.
var _steps_from_body := false


func _hook_body_steps() -> void:
	for c in player.get_children():
		if c is BodyRig and (c as BodyRig).clip_mode:
			(c as BodyRig).foot_planted.connect(func(_side: int, speed: float): _on_step(speed))
			if player.stepped.is_connected(_on_step):
				player.stepped.disconnect(_on_step)
			_steps_from_body = true
			return


func _process(dt: float) -> void:
	if player == null:
		return
	if not _steps_from_body:
		_hook_body_steps()
	var v := player.velocity
	var hv := Vector3(v.x, 0, v.z)
	var speed := hv.length()
	var dir := hv / speed if speed > 0.1 else -player.global_transform.basis.z
	var sliding := player.move_state == Player.Move.SLIDE and player.on_floor and speed > 2.0
	var feet := _feet()

	# Slide: you go feet first, so the heels are a metre ahead of the camera. Dust and sparks
	# come off them carried forward with you, then drag and fall behind along the bottom of the
	# frame.
	var side := dir.cross(Vector3.UP)
	_slide_dust.emitting = sliding
	_slide_dust.global_position = feet + dir * 1.15
	_slide_dust.direction = (dir * 0.75 + Vector3.UP * 0.55).normalized()
	_slide_dust.initial_velocity_min = speed * 0.35
	_slide_dust.initial_velocity_max = speed * 0.6
	_slide_sparks.emitting = sliding and speed > 8.5
	_slide_sparks.global_position = feet + dir * 1.6 + side * (0.18 if Engine.get_process_frames() % 2 == 0 else -0.18)
	_slide_sparks.direction = (dir * 0.8 + Vector3.UP * 0.45).normalized()
	_slide_sparks.initial_velocity_min = speed * 0.7
	_slide_sparks.initial_velocity_max = speed * 1.0 + 2.0

	# Wall-run: grit off the wall at hand height.
	var walling := player.move_state == Player.Move.WALLRUN
	_wall_grit.emitting = walling
	if walling:
		_wall_grit.global_position = player.global_position + Vector3.UP * 1.1 - player.wall_normal * 0.4 + dir * 1.3
		_wall_grit.direction = (player.wall_normal * 0.5 + dir * 0.7 + Vector3.UP * 0.1).normalized()
		_wall_grit.initial_velocity_min = speed * 0.4
		_wall_grit.initial_velocity_max = speed * 0.7

	# Streaks: spawn ahead in a ring round the direction of travel, drift back past the camera.
	var k := clampf((speed - streak_min) / 7.0, 0.0, 1.0)
	_streaks.emitting = k > 0.02
	if _streaks.emitting:
		var eye := player.camera.global_position if player.camera else player.global_position
		_streaks.global_position = eye + dir * (6.0 + speed * 0.12)
		_streaks.emission_ring_axis = dir
		_streaks.direction = -dir
		_streaks.initial_velocity_min = speed * 0.9
		_streaks.initial_velocity_max = speed * 1.3
		var m := _streaks.mesh.surface_get_material(0) as StandardMaterial3D
		m.albedo_color.a = 0.32 * k

	# Sound: wind rises with speed (and in the air), the scrape follows the slide.
	var wind_k := clampf((speed - 4.0) / 16.0, 0.0, 1.0)
	if not player.on_floor:
		wind_k = minf(wind_k + 0.12, 1.0)
	_wind.volume_db = lerpf(_wind.volume_db, linear_to_db(maxf(wind_k * 0.11, 0.0001)), 1.0 - exp(-6.0 * dt))  # owner: too loud
	_wind.pitch_scale = lerpf(_wind.pitch_scale, 0.75 + wind_k * 0.3, 1.0 - exp(-4.0 * dt))
	var scrape_k := clampf(speed / 14.0, 0.25, 1.0) if sliding else 0.0
	_scrape.volume_db = lerpf(_scrape.volume_db, linear_to_db(maxf(scrape_k * 0.16, 0.0001)), 1.0 - exp(-18.0 * dt))  # owner: too loud
	_scrape.pitch_scale = 0.85 + scrape_k * 0.35


func _feet() -> Vector3:
	return player.global_position + Vector3.UP * 0.05


func _on_step(speed: float) -> void:
	var k := randi() % _steps.size()
	if k == _step_i:
		k = (k + 1) % _steps.size()  # never the same take twice running
	_step_i = k
	var a := _steps[k]
	a.pitch_scale = randf_range(0.97, 1.03)
	a.volume_db = -26.0 + clampf(speed / 14.0, 0.0, 1.0) * 4.0
	a.play()
	if speed > 9.0:
		_burst(_feet(), 0.18)


func _on_landed(impact: float) -> void:
	var k := clampf((impact - 4.0) / 10.0, 0.0, 1.0)
	if k <= 0.0:
		_on_step(4.0)
		return
	_burst(_feet(), 0.35 + k * 0.65)
	_thump.volume_db = -22.0 + k * 8.0
	_thump.pitch_scale = 1.1 - k * 0.25
	_thump.play()


func _on_jumped() -> void:
	_burst(_feet(), 0.25)


func _burst(at: Vector3, strength: float) -> void:
	var b := _bursts[_burst_i]
	_burst_i = (_burst_i + 1) % _bursts.size()
	b.global_position = at
	b.initial_velocity_max = 1.6 + 2.4 * strength
	b.restart()


## Every emitter fires once right in front of cam (behind the loading screen; level.gd calls it).
## Their particles compile their shaders the first time they draw: the speed streaks and the first
## fast footstep's dust stalled a city run 105-150 ms each (owner 2026-11-21: "hitching a lot").
static var _warmed_particles := false

func warm(cam: Camera3D, frames := 12) -> void:
	if cam == null or _warmed_particles:
		return
	_warmed_particles = true
	var all: Array[CPUParticles3D] = [_slide_dust, _slide_sparks, _wall_grit, _streaks]
	var at := cam.global_position - cam.global_transform.basis.z * 4.0
	for e in all:
		if e:
			e.global_position = at
			e.emitting = true
			e.restart()
	# the footstep bursts exactly as a step fires them (_burst), one after another
	for b in _bursts.size():
		_burst(at, 0.18)
		await get_tree().process_frame
	for i in frames:
		await get_tree().process_frame
	for e in all:
		if e:
			e.emitting = false
			e.restart()
			e.emitting = false


# ======================================================================================
# Builders
# ======================================================================================

func _emitter(n: int, life: float, mesh: Mesh) -> CPUParticles3D:
	var p := CPUParticles3D.new()
	p.amount = n
	p.lifetime = life
	p.local_coords = false
	p.emitting = false
	p.mesh = mesh
	p.randomness = 0.5
	p.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(p)
	return p


## A soft round puff: a camera-facing quad with a radial falloff.
func _soft_mesh(size: float, col: Color, alpha: float) -> QuadMesh:
	var q := QuadMesh.new()
	q.size = Vector2(size, size)
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.vertex_color_use_as_albedo = true
	m.albedo_color = Color(col, alpha)
	m.albedo_texture = _puff_tex()
	# Mixed alpha drew the first puffs of a slide as a solid black disc in the Compatibility
	# renderer; additive can't go dark, and dust lit by the haze reads right as a lightening.
	m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	m.no_depth_test = false
	q.material = m
	return q


## A soft white disc, built as an image up front. (A GradientTexture2D renders late: the first
## puffs of a slide drew as solid black discs before it was ready.)
static var _puff: ImageTexture


static func _puff_tex() -> ImageTexture:
	if _puff:
		return _puff
	var n := 64
	var img := Image.create(n, n, false, Image.FORMAT_RGBA8)
	for y in n:
		for x in n:
			var d := Vector2(x + 0.5 - n * 0.5, y + 0.5 - n * 0.5).length() / (n * 0.5)
			var a := clampf(1.0 - d, 0.0, 1.0)
			img.set_pixel(x, y, Color(1, 1, 1, a * a * (3.0 - 2.0 * a)))
	_puff = ImageTexture.create_from_image(img)
	return _puff


## A thin line along the particle's Y (aligned to its velocity): two crossed quads so it reads
## from any side.
func _streak_mesh(w: float, l: float, col: Color, additive: bool) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for axis in [Vector3.RIGHT, Vector3.BACK]:
		var a: Vector3 = axis * w * 0.5
		var top := Vector3(0, l * 0.5, 0)
		var quad := [-a - top, a - top, a + top, -a - top, a + top, -a + top]
		for v in quad:
			st.add_vertex(v)
	var mesh := st.commit()
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.cull_mode = BaseMaterial3D.CULL_DISABLED
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.vertex_color_use_as_albedo = true
	m.albedo_color = col if additive else Color(col, 0.0)
	if additive:
		m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	mesh.surface_set_material(0, m)
	return mesh


func _fade(both_ends := false) -> Gradient:
	var g := Gradient.new()
	if both_ends:
		g.offsets = PackedFloat32Array([0.0, 0.25, 0.75, 1.0])
		g.colors = PackedColorArray([Color(1, 1, 1, 0), Color(1, 1, 1, 1), Color(1, 1, 1, 1), Color(1, 1, 1, 0)])
	else:
		g.offsets = PackedFloat32Array([0.0, 0.15, 1.0])
		g.colors = PackedColorArray([Color(1, 1, 1, 0.0), Color(1, 1, 1, 1), Color(1, 1, 1, 0)])
	return g


func _curve(pts: Array) -> Curve:
	var c := Curve.new()
	c.max_value = 2.0
	for p in pts:
		c.add_point(p)
	return c


func _audio(file: String, db: float, loop := false) -> AudioStreamPlayer:
	var a := AudioStreamPlayer.new()
	var path := "res://assets/audio/" + file
	if ResourceLoader.exists(path):
		var w: AudioStream = load(path)
		if loop and w is AudioStreamWAV:
			w = w.duplicate()
			w.loop_mode = AudioStreamWAV.LOOP_FORWARD
			w.loop_begin = 0
			w.loop_end = w.data.size() / 2  # 16-bit mono
		a.stream = w
	a.volume_db = db
	add_child(a)
	return a
