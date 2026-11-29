class_name WatchPreview
extends SubViewport
## The watch itself, for the Locker and cases (mirrors GlovePreview: scripts/cosmetics/glove_preview.gd):
## the Bezel watch model (strap loop, lugs, metallic case, crown, ticked bezel with the four gear pips
## and live dial shader) in its own studio-lit world.
## turn: the live one in the detail panel slowly turns to show case, dial and strap; thumb(): pictures
## for the Locker grid and case reel, each watch rendered once and kept.

const BEZEL_STEP := deg_to_rad(40.0)

var turn := true
var _cam: Camera3D
var _watch: Node3D
var _case_mat: StandardMaterial3D
var _strap_mat: StandardMaterial3D
var _dial_mat: ShaderMaterial
var _pip_mats: Array[StandardMaterial3D] = []
var _neon_ring: MeshInstance3D
var _t := 0.0
var _watch_id := "~"

static var _maker: WatchPreview
static var _cache := {}  ## watch id -> ImageTexture
static var _queue: Array = []
static var _busy := false


func _init(px := Vector2i(360, 360)) -> void:
	size = px
	own_world_3d = true
	transparent_bg = true
	msaa_3d = Viewport.MSAA_4X
	render_target_update_mode = SubViewport.UPDATE_ALWAYS


func _ready() -> void:
	var root := Node3D.new()
	add_child(root)
	_watch = Node3D.new()
	root.add_child(_watch)
	_build_watch(_watch)
	_cam = Camera3D.new()
	_cam.fov = 30.0
	_cam.near = 0.01
	add_child(_cam)
	for l in [
		[Vector3(-32, 32, 0), Color(1.0, 0.98, 0.94), 1.6],
		[Vector3(18, -55, 0), Color(0.84, 0.91, 1.0), 0.75],
		[Vector3(-25, 160, 0), Color.WHITE, 1.1],
		[Vector3(-68, -10, 0), Color.WHITE, 0.55],
	]:
		var d := DirectionalLight3D.new()
		d.rotation_degrees = l[0]
		d.light_color = l[1]
		d.light_energy = l[2]
		add_child(d)
	var we := WorldEnvironment.new()
	var env := Environment.new()
	env.background_mode = Environment.BG_CLEAR_COLOR
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.62, 0.64, 0.68)
	env.ambient_light_energy = 0.65
	we.environment = env
	add_child(we)
	set_watch("" if _watch_id == "~" else _watch_id)
	_frame(-26.0, 16.0)


func _mat(col: Color, met := 0.0, rough := 0.5) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = col
	m.metallic = met
	m.roughness = rough
	return m


func _mesh(mesh: Mesh, mat: Material, parent: Node3D, pos := Vector3.ZERO, rot := Vector3.ZERO) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.material_override = mat
	mi.position = pos
	mi.rotation_degrees = rot
	parent.add_child(mi)
	return mi


func _build_watch(parent: Node3D) -> void:
	_case_mat = _mat(Cosmetics.DEFAULT_WATCH["case"], 0.88, 0.26)
	_strap_mat = _mat(Cosmetics.DEFAULT_WATCH["strap"], 0.1, 0.58)

	# Closed watch strap loop behind the case (oval band in YZ, face looks toward +Z).
	var band := _build_strap_mesh(0.029, 0.032, 0.020, 0.0042, 40)
	_mesh(band, _strap_mat, parent, Vector3(0.0, 0.0, -0.027))

	# Clasp / buckle bar at the rear of the band.
	var clasp := BoxMesh.new()
	clasp.size = Vector3(0.0225, 0.008, 0.0045)
	_mesh(clasp, _case_mat, parent, Vector3(0.0, 0.0, -0.0595))

	# Four sculpted lugs connecting the case to the band at 12 and 6 o'clock.
	for sy in [-1.0, 1.0]:
		for sx in [-1.0, 1.0]:
			var lug := BoxMesh.new()
			lug.size = Vector3(0.0048, 0.011, 0.0095)
			_mesh(lug, _case_mat, parent, Vector3(sx * 0.0112, sy * 0.0225, -0.0038), Vector3(sy * 14.0, 0.0, 0.0))

	# Watch case + stepped caseback.
	var case_mesh := CylinderMesh.new()
	case_mesh.top_radius = 0.0215
	case_mesh.bottom_radius = 0.0222
	case_mesh.height = 0.0115
	_mesh(case_mesh, _case_mat, parent, Vector3.ZERO, Vector3(90, 0, 0))

	var back_mesh := CylinderMesh.new()
	back_mesh.top_radius = 0.0195
	back_mesh.bottom_radius = 0.0178
	back_mesh.height = 0.0032
	_mesh(back_mesh, _case_mat, parent, Vector3(0, 0, -0.0068), Vector3(90, 0, 0))

	# 3 o'clock crown + subtle guards.
	var crown := CylinderMesh.new()
	crown.top_radius = 0.0032
	crown.bottom_radius = 0.0032
	crown.height = 0.0065
	_mesh(crown, _case_mat, parent, Vector3(0.0242, 0, 0), Vector3(0, 0, 90))
	for sy in [-1.0, 1.0]:
		var guard := BoxMesh.new()
		guard.size = Vector3(0.0045, 0.0028, 0.0072)
		_mesh(guard, _case_mat, parent, Vector3(0.0222, sy * 0.0044, 0.0))

	# Bezel ring, 60 ticks, 4 gear pips and 12 o'clock index triangle (matching Viewmodel._build_watch).
	var bezel := Node3D.new()
	bezel.position.z = 0.0058
	parent.add_child(bezel)
	var ring := TorusMesh.new()
	ring.inner_radius = 0.0176
	ring.outer_radius = 0.0235
	ring.rings = 48
	_mesh(ring, _case_mat, bezel, Vector3.ZERO, Vector3(90, 0, 0)).scale = Vector3(1, 0.45, 1)

	var tick_st := SurfaceTool.new()
	tick_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var major_box := BoxMesh.new()
	major_box.size = Vector3(0.001, 0.0022, 0.001)
	var minor_box := BoxMesh.new()
	minor_box.size = Vector3(0.0006, 0.0012, 0.001)
	for i in 60:
		var a := TAU * i / 60.0
		var pos := Vector3(sin(a), cos(a), 0) * 0.0205 + Vector3(0, 0, 0.0016)
		tick_st.append_from(major_box if i % 5 == 0 else minor_box, 0, Transform3D(Basis(Vector3.BACK, -a), pos))
	_mesh(tick_st.commit(), _mat(Color(0.92, 0.92, 0.9), 0.1, 0.35), bezel)

	_pip_mats.clear()
	for d in Tuning.dim_count():
		var a := d * BEZEL_STEP
		var pip := BoxMesh.new()
		pip.size = Vector3(0.0042, 0.0034, 0.0024)
		var m := _mat(Tuning.band_color(d))
		m.emission_enabled = true
		m.emission = Tuning.band_color(d)
		m.emission_energy_multiplier = 0.75
		_pip_mats.append(m)
		var pm := _mesh(pip, m, bezel, Vector3(sin(a), cos(a), 0) * 0.0205 + Vector3(0, 0, 0.002))
		pm.rotation.z = -a

	var idx := PrismMesh.new()
	idx.size = Vector3(0.004, 0.003, 0.002)
	_mesh(idx, _mat(Color(1, 1, 1)), parent, Vector3(0, 0.0255, 0.0042), Vector3(0, 0, 180))

	# Subtle glowing inner chapter ring shown on high-glow watches (Neon) so they read clearly in small cards.
	var nr := TorusMesh.new()
	nr.inner_radius = 0.0168
	nr.outer_radius = 0.0182
	nr.rings = 40
	var nmat := _mat(Tuning.band_color(0), 0.0, 0.2)
	nmat.emission_enabled = true
	nmat.emission = Tuning.band_color(0)
	nmat.emission_energy_multiplier = 2.0
	_neon_ring = _mesh(nr, nmat, parent, Vector3(0, 0, 0.0061), Vector3(90, 0, 0))
	_neon_ring.scale = Vector3(1, 0.35, 1)
	_neon_ring.visible = false

	# Live watch dial (exact game shader).
	var dial := QuadMesh.new()
	dial.size = Vector2(0.036, 0.036)
	_dial_mat = ShaderMaterial.new()
	_dial_mat.shader = preload("res://shaders/watch_dial.gdshader")
	var cols: Array[Color] = []
	for d in Tuning.dim_count():
		cols.append(Tuning.band_color(d))
	_dial_mat.set_shader_parameter("band_col", cols)
	_dial_mat.set_shader_parameter("cur_dim", 0)
	_dial_mat.set_shader_parameter("lap", 0.68)
	_dial_mat.set_shader_parameter("crack", 0.0)
	_mesh(dial, _dial_mat, parent, Vector3(0, 0, 0.0057))


## Closed rectangular-section strap band lying in the YZ plane, width along X.
static func _build_strap_mesh(ry: float, rz: float, width: float, thick: float, segs: int) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var hw := width * 0.5
	var ht := thick * 0.5
	var rings: Array = []
	for i in segs:
		var a := TAU * i / float(segs)
		var cy := sin(a) * ry
		var cz := cos(a) * rz
		var out := Vector3(0.0, sin(a) / ry, cos(a) / rz).normalized()
		# Slightly narrower toward the clasp (cos(a) < 0) like a real tapered watch strap.
		var w := hw * lerpf(0.84, 1.0, 0.5 + 0.5 * cos(a))
		rings.append([
			Vector3(-w, cy, cz) + out * ht,
			Vector3(w, cy, cz) + out * ht,
			Vector3(w, cy, cz) - out * ht,
			Vector3(-w, cy, cz) - out * ht,
		])
	for i in segs:
		var r0: Array = rings[i]
		var r1: Array = rings[(i + 1) % segs]
		for k in 4:
			var k1 := (k + 1) % 4
			var p0: Vector3 = r0[k]
			var p1: Vector3 = r0[k1]
			var p2: Vector3 = r1[k1]
			var p3: Vector3 = r1[k]
			st.add_vertex(p0)
			st.add_vertex(p2)
			st.add_vertex(p1)
			st.add_vertex(p0)
			st.add_vertex(p3)
			st.add_vertex(p2)
	st.generate_normals()
	return st.commit()


func set_watch(id: String) -> void:
	if id == _watch_id and _case_mat != null:
		return
	_watch_id = id
	if _case_mat == null:
		return
	var w: Dictionary = Cosmetics.ITEMS.get(id, Cosmetics.DEFAULT_WATCH) if id != "" else Cosmetics.DEFAULT_WATCH
	_case_mat.albedo_color = w["case"]
	_strap_mat.albedo_color = w["strap"]
	var dial_glow := float(w.get("dial", 1.0))
	_dial_mat.set_shader_parameter("glow_mul", dial_glow - 1.0)
	var is_neon := dial_glow > 1.2
	_dial_mat.set_shader_parameter("cur_dim", 3 if is_neon else 0)
	for m in _pip_mats:
		m.emission_energy_multiplier = 2.0 if is_neon else 0.75
	if _neon_ring:
		_neon_ring.visible = is_neon
		var nm := _neon_ring.material_override as StandardMaterial3D
		if nm:
			var c := Tuning.band_color(3)
			nm.albedo_color = c
			nm.emission = c


func _frame(yaw_deg: float, pitch_deg: float) -> void:
	var centre := Vector3(0.0, 0.0, -0.015)
	var dist := 0.148
	var b := Basis.from_euler(Vector3(deg_to_rad(-pitch_deg), deg_to_rad(yaw_deg), 0.0))
	var eye := centre + b * Vector3(0.0, 0.0, dist)
	_cam.look_at_from_position(eye, centre, Vector3.UP)


func _process(dt: float) -> void:
	if not turn or _watch == null:
		return
	_t += dt
	_frame(-22.0 + 54.0 * (0.5 - 0.5 * cos(_t * 0.85)), 14.0 + 8.0 * sin(_t * 0.55))
	if _dial_mat:
		_dial_mat.set_shader_parameter("lap", fposmod(0.62 + _t * 0.14, 1.0))


## A picture of watch `id` (filled in a frame or two later; the same texture after).
static func thumb(id: String) -> Texture2D:
	if _cache.has(id):
		return _cache[id]
	var img := Image.create(160, 160, false, Image.FORMAT_RGBA8)
	var tex := ImageTexture.create_from_image(img)
	_cache[id] = tex
	if DisplayServer.get_name() == "headless":
		return tex
	_queue.append(id)
	if _maker == null or not is_instance_valid(_maker):
		_maker = WatchPreview.new(Vector2i(160, 160))
		_maker.turn = false
		(Engine.get_main_loop() as SceneTree).root.add_child.call_deferred(_maker)
	if not _busy:
		_render_queue.call_deferred()
	return tex


static func _render_queue() -> void:
	if _busy:
		return
	_busy = true
	var tree := Engine.get_main_loop() as SceneTree
	while not _queue.is_empty():
		if _maker == null or not _maker.is_inside_tree() or _maker._case_mat == null:
			await tree.process_frame
			continue
		var id: String = _queue.pop_front()
		_maker.set_watch(id)
		_maker._frame(-28.0, 18.0)
		await RenderingServer.frame_post_draw
		await RenderingServer.frame_post_draw
		var img := _maker.get_texture().get_image()
		if img:
			(_cache[id] as ImageTexture).set_image(img)
	_busy = false
