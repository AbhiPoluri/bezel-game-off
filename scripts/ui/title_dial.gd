class_name TitleDial
extends Control
## The title screen's watch: board A "Tachymeter" (owner's pick 2026-11-14) built as a real 3D
## watch. The menu options are engraved on a black ceramic bezel 40° apart, each beside its band
## pip; Q/E turns the bezel (with the dial face under it: the owner's "the whole bezel should
## turn") and whatever sits under the fixed 12 o'clock index is selected. The face is the 0–26 m/s
## tachymeter with the four band arcs, the selected option's band lit, and its centre shows the
## selection (route card, route list, settings, quit).
##
## Everything is built here, procedurally: lathed case and bezel (knurled edge), lugs, crown,
## strap, engraved glyph meshes (Inter), a domed crystal. It renders in its own world in a
## transparent SubViewport over the blurred city, so it keeps moving while the tree is paused.
## The face is a 2D SubViewport (the tachymeter drawing, in Inter / Martian Mono) used as the
## dial's texture, so the type stays crisp and sits on the watch. Lit low-key: a warm bone key
## from the upper left that drifts slowly, a cool fill, and a rim light in the selected band.

const INK := Color("#050506")
const FACE := Color("#08090a")
const BONE := Color("#e6e4de")
const CON := Color("#8a8d91")
const GR := Color("#2a2c30")
const DIM := Color("#55585e")
const EDGES := [0.0, 10.0, 14.0, 18.0, 26.0]  ## band edges on the scale (design system §5)
const DIAL_ROWS := 4  ## route rows that fit inside the dial (the list scrolls)
## 3D scale: the old 2D dial's face radius (356 units @1080) is the 3D face radius.
const R_FACE := 0.80
const R_TEXT := 0.884  ## where the options are engraved (393 units)
const R_BEZEL := 0.972

## [label, band] per option.
var options: Array = []
var sel := 0
## Centre content, filled by the menu.
var start_info := {}   ## caption, name, best, stats
var routes: Array = []  ## [{code, name, time, rank}]
var routes_caption := ""
var route_sel := 0
var settings_lines: Array = []  ## [[name, summary]] for the Settings centre
var _route_first := 0
var _rot := 0.0  ## current dial angle (degrees), eases to _target()
var _spin := 0   ## clicks turned so far, unwrapped: the bezel keeps going the way you turn it
var _t := 0.0
var _intro := 0.0  ## 0..1 settle-in when the title opens

var _vp: SubViewport
var _view: TextureRect
var _face_vp: SubViewport
var _face: Face
var _watch: Node3D
var _ring: Node3D
var _glyphs: Array = []  ## per option: [MeshInstance3D, ...]
var _pips: Array[MeshInstance3D] = []
var _key: SpotLight3D
var _rim: OmniLight3D
var _rim2: OmniLight3D
var _cam: Camera3D


func _opt_angle(i: int) -> float:
	var b: int = options[i][1]
	return (_ang(EDGES[b]) + _ang(EDGES[b + 1])) * 0.5


func _target() -> float:
	var n := maxi(options.size(), 1)
	return -(_opt_angle(sel) + 360.0 * floorf(float(_spin) / n))


static func _ang(v: float) -> float:
	return -135.0 + 270.0 * v / 26.0


func accent() -> Color:
	return Tuning.band_color(options[sel][1]) if options.size() > 0 else Color.WHITE


func turn(dir: int) -> void:
	_spin += dir
	sel = wrapi(_spin, 0, options.size())
	_restyle()
	refresh()


## What's under a click (owner 2026-11-20: "allow clicking on menu items on the watch screen"), at
## `at` in this control's coordinates: {"kind": "option", "i"} on the engraved ring,
## {"kind": "face", "fx", "fy"} on the dial face (in the Face drawing's 1080p units), or {}.
## The watch's local x / y axes are projected to the screen, so its tilt is accounted for.
const FACE_UNITS := 393.0 / R_TEXT  ## Face drawing units per watch unit (R_TEXT is 393 units)


func pick(at: Vector2) -> Dictionary:
	if _cam == null or _watch == null or _vp == null:
		return {}
	var k := size / Vector2(_vp.size)
	var to_screen := func(local: Vector3) -> Vector2:
		return _cam.unproject_position(_watch.global_transform * local) * k
	var c: Vector2 = to_screen.call(Vector3.ZERO)
	var ex: Vector2 = to_screen.call(Vector3(0.5, 0, 0)) - c
	var ey: Vector2 = to_screen.call(Vector3(0, 0.5, 0)) - c
	var det := ex.x * ey.y - ex.y * ey.x
	if absf(det) < 1e-6:
		return {}
	var dv := at - c
	var a := (dv.x * ey.y - dv.y * ey.x) / det * 0.5   # watch-local x
	var b := (ex.x * dv.y - ex.y * dv.x) / det * 0.5   # watch-local y (up)
	var r := Vector2(a, b).length()
	if r < R_FACE:
		return {"kind": "face", "fx": Face.CX + a * FACE_UNITS, "fy": Face.CY - b * FACE_UNITS}
	if r > R_BEZEL + 0.08:
		return {}
	var ang := rad_to_deg(atan2(a, b))  # clockwise from 12
	var best := -1
	var bd := 40.0
	for i in options.size():
		var dd := absf(wrapf(_opt_angle(i) + _rot - ang, -180.0, 180.0))
		if dd < bd:
			bd = dd
			best = i
	return {"kind": "option", "i": best} if best >= 0 else {}


## The route row under face point fy (the routes page), or -1.
func route_row_at(fy: float) -> int:
	var shown := mini(DIAL_ROWS, routes.size())
	for j in shown:
		var y := Face.CY - 40.0 + j * 52.0
		if absf(fy - (y - 4.0)) < 24.0:
			return _route_first + j
	return -1


## The settings line under face point fy (the settings page), or -1.
func settings_row_at(fy: float) -> int:
	for i in settings_lines.size():
		if absf(fy - (Face.CY - 74.0 + i * 46.0 - 4.0)) < 22.0:
			return i
	return -1


## Redraw the face (selection or route list changed).
func refresh() -> void:
	if _face:
		_face.queue_redraw()


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	process_mode = Node.PROCESS_MODE_ALWAYS
	_spin = sel
	_rot = _target()
	_build_face()
	_build_world()
	_restyle()
	resized.connect(_fit)
	get_window().size_changed.connect(_fit)
	_fit()


func _fit() -> void:
	if _vp == null:
		return
	# Render at the window's real pixel size, so the watch is as sharp as the 2D type.
	var px := Vector2(get_window().size)
	var vis := get_viewport().get_visible_rect().size
	if size.x > 0.0 and vis.x > 0.0:
		px = size * px.x / vis.x
	_vp.size = Vector2i(maxi(int(px.x), 64), maxi(int(px.y), 64))


func _process(dt: float) -> void:
	_t += dt
	_intro = minf(_intro + dt / 1.4, 1.0)
	var target := _target()
	if absf(_rot - target) > 0.01:
		_rot = lerpf(_rot, target, 1.0 - exp(-22.0 * dt))  # a quick detent, like the wrist bezel
		_face.queue_redraw()
	if _ring:
		_ring.rotation.z = deg_to_rad(-_rot)
	if _watch:
		# Face on, held still (owner: "stop tilting it"); it only eases in on the first open.
		var e := 1.0 - pow(1.0 - _intro, 3.0)
		_watch.rotation = Vector3.ZERO
		_watch.position.z = -0.6 * (1.0 - e)
	if _key:
		_key.rotation_degrees = Vector3(2.0 * sin(_t * 0.13), 3.0 * sin(_t * 0.09 + 0.5), 0)
	if _rim and options.size() > 0:
		_rim.light_color = _rim.light_color.lerp(accent(), 1.0 - exp(-6.0 * dt))
		_rim2.light_color = _rim.light_color
		for i in _pips.size():
			var m := _pips[i].material_override as StandardMaterial3D
			var want := 2.6 if i == sel else 0.55
			m.emission_energy_multiplier = lerpf(m.emission_energy_multiplier, want, 1.0 - exp(-10.0 * dt))


# ======================================================================================
# The face: a 2D drawing used as the dial's texture
# ======================================================================================

func _build_face() -> void:
	_face_vp = SubViewport.new()
	# About the face's size on screen (≈ 0.65 of the window's height), a little over: sharp type
	# without mipmaps (a viewport texture has none).
	var px := clampi(roundi(get_window().size.y * 0.78), 512, 1700)
	_face_vp.size = Vector2i(px, px)
	_face_vp.transparent_bg = false
	_face_vp.disable_3d = true
	_face_vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	_face_vp.canvas_item_default_texture_filter = Viewport.DEFAULT_CANVAS_ITEM_TEXTURE_FILTER_LINEAR
	add_child(_face_vp)
	_face = Face.new()
	_face.d = self
	_face.size = Vector2(px, px)
	_face_vp.add_child(_face)


## The tachymeter and the centre, in the old 2D dial's 1080p units (centre CX, CY; face radius 356).
class Face extends Control:
	const CX := 960.0
	const CY := 548.0
	const R0 := 356.0
	var d: TitleDial
	var _s := 1.0
	var _mono_cache := {}

	func _p(r: float, a: float) -> Vector2:
		var t := deg_to_rad(a)
		return Vector2(CX + r * sin(t), CY - r * cos(t))

	func _tt(v: Vector2) -> Vector2:
		return (v - Vector2(CX - R0, CY - R0)) * _s

	func _tick(r0: float, r1: float, a: float, col: Color, w: float) -> void:
		draw_line(_tt(_p(r0, a)), _tt(_p(r1, a)), col, maxf(w * _s, 1.0), true)

	func _circle(r: float, col: Color, w: float) -> void:
		draw_arc(_tt(Vector2(CX, CY)), r * _s, 0, TAU, 256, col, maxf(w * _s, 1.0), true)

	func _arc(r: float, a0: float, a1: float, col: Color, w: float) -> void:
		draw_arc(_tt(Vector2(CX, CY)), r * _s, deg_to_rad(a0 - 90.0), deg_to_rad(a1 - 90.0), 96, col, w * _s, true)

	func _mono(weight := 500, spacing := 2) -> Font:
		var key := "%d_%d" % [weight, spacing]
		if not _mono_cache.has(key):
			var fv := FontVariation.new()
			fv.base_font = Fonts.mono(weight)
			fv.spacing_glyph = spacing
			_mono_cache[key] = fv
		return _mono_cache[key]

	func _text(pos: Vector2, s: String, font: Font, size_: float, col: Color, ax := 0.5) -> void:
		var px := int(round(size_ * _s))
		var w := font.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x
		draw_string(font, _tt(pos) - Vector2(w * ax, 0), s, HORIZONTAL_ALIGNMENT_LEFT, -1, px, col)

	func _rule(y: float, half: float) -> void:
		draw_line(_tt(Vector2(CX - half, y)), _tt(Vector2(CX + half, y)), GR, maxf(_s, 1.0))

	func _draw() -> void:
		_s = size.x / (2.0 * R0)
		draw_rect(Rect2(Vector2.ZERO, size), FACE)
		# A faint sunray brush from the centre: the light catches it as the watch breathes.
		for i in 180:
			var a := i * 2.0
			_tick(40.0, R0, a + d._rot, Color(1, 1, 1, 0.018 if i % 2 else 0.009), 1.4)
		var rot := d._rot
		var rs := R0 - 18.0
		for v in 261:
			var a := TitleDial._ang(v / 10.0) + rot
			var maj := v % 10 == 0
			var mid := v % 5 == 0
			_tick(rs - (22.0 if maj else 14.0 if mid else 8.0), rs, a, BONE if maj else DIM, 2.2 if maj else 1.0)
		var m := _mono(500, 1)
		for v in range(0, 27, 2):
			var p := _p(rs - 40.0, TitleDial._ang(v) + rot)
			_text(p + Vector2(0, 5), str(v), m, 14, CON)
		var on_band: int = d.options[d.sel][1] if d.options.size() > 0 else -1
		for i in 4:
			var on := i == on_band
			_arc(rs + 9.0, TitleDial._ang(EDGES[i]) + rot + (0.8 if i > 0 else 0.0), TitleDial._ang(EDGES[i + 1]) + rot - (0.8 if i < 3 else 0.0),
				Color(Tuning.band_color(i), 1.0 if on else 0.35), 7.0 if on else 4.0)
		_text(_p(rs - 68.0, 180 + rot) + Vector2(0, 4), "M/S", _mono(500, 2), 11, DIM)
		_circle(rs - 84.0, GR, 1.0)
		for i in 60:
			_tick(rs - 84.0, rs - 84.0 - (5.0 if i % 5 else 10.0), i * 6.0 + rot, Color("#3a3c41") if i % 5 else Color("#6a6d73"), 1.0)
		_light()
		if d.options.is_empty():
			return
		match String(d.options[d.sel][0]):
			"Start": _centre_start()
			"Routes": _centre_routes()
			"Settings": _centre_settings()
			"Quit": _centre_quit()

	## The key light's falloff across the face (upper left, warm) and the rehaut's shadow round
	## the rim, painted in: the face itself is unshaded.
	func _light() -> void:
		var c := _tt(Vector2(CX, CY))
		var r := R0 * _s
		var k := c + Vector2(-0.45, -0.55) * r
		for i in 24:
			var f := 1.0 - i / 24.0
			draw_circle(k, r * (0.25 + 1.1 * f), Color(1.0, 0.92, 0.82, 0.006), true, -1.0, true)
		for i in 14:
			var w := (14 - i) * 1.6 * _s
			draw_arc(c, r - w * 0.5, 0, TAU, 192, Color(0, 0, 0, 0.07), w, true)

	func _centre_start() -> void:
		var info := d.start_info
		_text(Vector2(CX, CY - 96), String(info.get("caption", "")).to_upper(), _mono(500, 2), 15, CON)
		_rule(CY - 72, 150)
		_text(Vector2(CX, CY - 6), info.get("name", ""), Fonts.ui(500), 54, Color.WHITE)
		_text(Vector2(CX, CY + 46), info.get("best", ""), Fonts.ui(400), 24, BONE)
		_rule(CY + 78, 150)
		_text(Vector2(CX, CY + 108), String(info.get("stats", "")).to_upper(), _mono(500, 1), 12, CON)
		_text(Vector2(CX, CY + 150), Pad.prompt("Enter to run"), Fonts.ui(500), 14, d.accent())

	func _centre_routes() -> void:
		var w := 300.0
		_text(Vector2(CX, CY - 100), d.routes_caption.to_upper(), _mono(500, 2), 15, CON)
		var n := d.routes.size()
		if d.route_sel < d._route_first:
			d._route_first = d.route_sel
		elif d.route_sel >= d._route_first + DIAL_ROWS:
			d._route_first = d.route_sel - DIAL_ROWS + 1
		d._route_first = clampi(d._route_first, 0, maxi(n - DIAL_ROWS, 0))
		var shown := mini(DIAL_ROWS, n)
		if n > DIAL_ROWS:
			_text(Vector2(CX, CY - 80), "%d–%d of %d" % [d._route_first + 1, d._route_first + shown, n], _mono(500, 1), 12, CON)
		for j in shown:
			var i := d._route_first + j
			var r: Dictionary = d.routes[i]
			var y := CY - 40.0 + j * 52.0
			var on := i == d.route_sel
			_rule(y - 30.0, w * 0.5 + 20.0)
			if on:
				draw_rect(Rect2(_tt(Vector2(CX - w * 0.5 - 34.0, y - 18.0)), Vector2(4, 22) * _s), d.accent())
			_text(Vector2(CX - w * 0.5 - 14.0, y), r["code"], _mono(500, 0), 14, CON, 0.0)
			_text(Vector2(CX - w * 0.5 + 22.0, y), r["name"], Fonts.ui(600 if on else 400), 24, Color.WHITE if on else Color("#a9acb1"), 0.0)
			_text(Vector2(CX + w * 0.5 - 4.0, y), r["time"], Fonts.ui(400), 18, Color.WHITE if on else CON, 1.0)
			_text(Vector2(CX + w * 0.5 + 18.0, y), r["rank"], Fonts.ui(600), 18, Color.WHITE, 1.0)
		var yb := CY - 40.0 + shown * 52.0 - 30.0
		_rule(yb, w * 0.5 + 20.0)
		var saved_on: bool = d.route_sel < n and bool(d.routes[d.route_sel].get("saved", false))
		_text(Vector2(CX, yb + 46.0), Pad.prompt("W / S browse · Enter run" + (" · X remove" if saved_on else "")), Fonts.ui(500), 14, d.accent())

	func _centre_settings() -> void:
		var w := 300.0
		_text(Vector2(CX, CY - 130), "SETTINGS", _mono(500, 2), 15, CON)
		var lines := d.settings_lines
		for i in lines.size():
			var y := CY - 74.0 + i * 46.0
			_rule(y - 28.0, w * 0.5 + 20.0)
			_text(Vector2(CX - w * 0.5 - 14.0, y), lines[i][0], Fonts.ui(500), 22, Color.WHITE, 0.0)
			_text(Vector2(CX + w * 0.5 + 18.0, y), lines[i][1], Fonts.ui(400), 16, CON, 1.0)
		var yb := CY - 74.0 + lines.size() * 46.0 - 28.0
		_rule(yb, w * 0.5 + 20.0)
		_text(Vector2(CX, yb + 46.0), Pad.prompt("Enter to open"), Fonts.ui(500), 14, d.accent())

	func _centre_quit() -> void:
		_text(Vector2(CX, CY - 96), "LEAVE THE ROUTE", _mono(500, 2), 15, CON)
		_rule(CY - 72, 150)
		_text(Vector2(CX, CY - 6), "Quit", Fonts.ui(500), 54, Color.WHITE)
		_rule(CY + 78, 150)
		_text(Vector2(CX, CY + 150), Pad.prompt("Enter to quit"), Fonts.ui(500), 14, d.accent())


# ======================================================================================
# The watch, in its own world
# ======================================================================================

func _build_world() -> void:
	_vp = SubViewport.new()
	_vp.own_world_3d = true
	_vp.transparent_bg = true
	_vp.msaa_3d = Viewport.MSAA_4X
	_vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	add_child(_vp)
	_view = TextureRect.new()
	_view.set_anchors_preset(Control.PRESET_FULL_RECT)
	_view.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_view.stretch_mode = TextureRect.STRETCH_SCALE
	_view.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_view.texture = _vp.get_texture()
	add_child(_view)

	var env := Environment.new()
	env.background_mode = Environment.BG_CLEAR_COLOR
	env.sky = Sky.new()
	var sky_mat := ShaderMaterial.new()
	sky_mat.shader = _studio_sky()
	env.sky.sky_material = sky_mat
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color("#9aa6c0")
	env.ambient_light_energy = 0.06
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	env.tonemap_exposure = 1.0
	var we := WorldEnvironment.new()
	we.environment = env
	_vp.add_child(we)

	_cam = Camera3D.new()
	_cam.fov = 21.0
	_cam.position = Vector3(0.0, -0.02, 5.6)  # (owner: "move the dial closer so it's bigger")
	_cam.near = 0.5
	_cam.far = 30.0
	_vp.add_child(_cam)
	_cam.current = true

	_key = SpotLight3D.new()
	_key.light_color = Color("#ffe6c8")
	_key.light_energy = 3.2
	_key.spot_range = 14.0
	_key.spot_angle = 26.0
	_key.spot_angle_attenuation = 1.6
	_key.shadow_enabled = false  # (the face is unshaded, so shadows only ever showed as acne)
	# Close to the lens (up and left of it), so its mirror lands on the bezel and the crystal:
	# a warm sheen across the ceramic and one glint on the glass, upper left.
	var key_arm := Node3D.new()
	key_arm.position = Vector3(-1.6, 2.0, 6.0)
	_vp.add_child(key_arm)
	key_arm.look_at_from_position(key_arm.position, Vector3(0.1, -0.1, 0), Vector3.UP)
	key_arm.add_child(_key)
	# A high warm kicker from the side models the case flank and the strap.
	var kick := SpotLight3D.new()
	kick.light_color = Color("#ffd9ae")
	kick.light_energy = 3.5
	kick.spot_range = 12.0
	kick.spot_angle = 30.0
	kick.position = Vector3(-3.4, 3.2, 2.2)
	_vp.add_child(kick)
	kick.look_at_from_position(kick.position, Vector3(0, 0, 0), Vector3.UP)
	var fill := DirectionalLight3D.new()
	fill.light_color = Color("#7f93c4")
	fill.light_energy = 0.12
	fill.rotation_degrees = Vector3(-10, 35, 0)
	_vp.add_child(fill)
	_rim = OmniLight3D.new()
	_rim.position = Vector3(2.0, -1.2, -0.9)
	_rim.omni_range = 4.2
	_rim.light_energy = 5.0
	_rim.light_color = accent()
	_vp.add_child(_rim)
	_rim2 = OmniLight3D.new()
	_rim2.position = Vector3(-1.8, 1.6, -0.7)
	_rim2.omni_range = 3.0
	_rim2.light_energy = 1.6
	_rim2.light_color = accent()
	_vp.add_child(_rim2)

	_watch = Node3D.new()
	_vp.add_child(_watch)
	_build_watch()


func _build_watch() -> void:
	var steel := _mat(Color("#4a4e55"), 1.0, 0.32)
	var steel_dark := _mat(Color("#2b2e33"), 1.0, 0.42)
	var ceramic := _mat(Color("#0a0b0d"), 0.0, 0.2)
	ceramic.metallic_specular = 0.8
	var rubber := _mat(Color("#16181b"), 0.0, 0.42)
	rubber.metallic_specular = 0.45

	# Case: a lathed tonneau of brushed steel with a polished chamfer.
	_add(_lathe([Vector2(1.072, -0.02), Vector2(1.07, -0.08), Vector2(1.035, -0.165), Vector2(0.94, -0.21), Vector2(0.0, -0.21)], 160), steel_dark)
	_add(_lathe([Vector2(1.03, 0.05), Vector2(1.058, 0.025), Vector2(1.072, -0.02)], 160), steel)
	_add(_lathe([Vector2(R_BEZEL - 0.004, 0.05), Vector2(1.03, 0.05)], 160), steel)
	# The rehaut (the inner wall from the face up to the crystal), engraved with minute ticks.
	_add(_lathe([Vector2(R_FACE, 0.0), Vector2(R_FACE, 0.07)], 160), _mat(Color("#121316"), 0.6, 0.4))
	# The strap, tucked under the case and curving away off frame.
	for sy in [1.0, -1.0]:
		var strap := MeshInstance3D.new()
		strap.mesh = _strap(sy)
		strap.material_override = rubber
		_watch.add_child(strap)
	# Crown at 3 o'clock, with a guard either side.
	var crown := MeshInstance3D.new()
	crown.mesh = _lathe([Vector2(0.0, 0.13), Vector2(0.08, 0.13), Vector2(0.092, 0.11), Vector2(0.092, 0.02), Vector2(0.085, 0.0), Vector2(0.0, 0.0)], 96, 0.008, 24)
	crown.material_override = steel
	crown.position = Vector3(1.045, 0.0, -0.08)
	crown.rotation = Vector3(0, deg_to_rad(90.0), 0)
	_watch.add_child(crown)
	var cap := MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = 0.03
	cm.bottom_radius = 0.03
	cm.height = 0.01
	cap.mesh = cm
	cap.material_override = _emit(Tuning.band_color(0), 0.8)
	cap.position = Vector3(1.18, 0, -0.08)
	cap.rotation = Vector3(0, 0, deg_to_rad(90.0))
	_watch.add_child(cap)

	# The face (the tachymeter drawing) and the fixed 12 o'clock index.
	var face := MeshInstance3D.new()
	face.mesh = _disk(R_FACE, 128)
	var fm := StandardMaterial3D.new()
	# Unshaded: the type has to read at any tilt. The light on it is painted into the drawing
	# (a falloff from the key's side and the rehaut's shadow) and the crystal carries the sheen.
	# (An emission texture from a viewport read back flat white in Compatibility.)
	fm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	fm.albedo_texture = _face_vp.get_texture()
	fm.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR  # (a viewport texture has no mipmaps)
	face.material_override = fm
	_watch.add_child(face)
	var index := MeshInstance3D.new()
	index.mesh = _wedge()
	index.material_override = _emit(Color.WHITE, 0.6)
	index.position = Vector3(0, 0, 0.0)
	_watch.add_child(index)

	# The bezel turns as one piece: ceramic ring, knurled edge, engraved minutes and options.
	_ring = Node3D.new()
	_watch.add_child(_ring)
	var z0 := 0.05
	var top := 0.13
	_ring_add(_lathe([Vector2(R_FACE + 0.005, 0.07), Vector2(R_FACE + 0.012, top - 0.012), Vector2(R_FACE + 0.03, top)], 240), ceramic)
	_ring_add(_lathe([Vector2(R_FACE + 0.03, top), Vector2(R_BEZEL - 0.03, top)], 240), ceramic)
	_ring_add(_lathe([Vector2(R_BEZEL - 0.03, top), Vector2(R_BEZEL - 0.006, top - 0.014), Vector2(R_BEZEL, top - 0.03)], 240), steel)
	# The knurled grip: 120 grooves round the edge.
	_ring_add(_lathe([Vector2(R_BEZEL, top - 0.03), Vector2(R_BEZEL, z0)], 720, 0.012, 120), steel)
	_ring_add(_lathe([Vector2(R_BEZEL, z0), Vector2(R_FACE + 0.005, z0)], 120), steel_dark)
	var minute := _mat(Color("#55585e"), 0.0, 0.5)
	var minute_maj := _mat(Color("#7a7d83"), 0.0, 0.5)
	var d := 0
	while d < 360:
		var clear := true
		for i in options.size():
			if absf(wrapf(float(d) - _opt_angle(i), -180.0, 180.0)) < 26.0:
				clear = false
		if clear:
			var major := d % 15 == 0
			var t := MeshInstance3D.new()
			var bm := BoxMesh.new()
			bm.size = Vector3(0.006 if major else 0.004, 0.034 if major else 0.02, 0.004)
			t.mesh = bm
			t.material_override = minute_maj if major else minute
			var rr := R_FACE + 0.05 + bm.size.y * 0.5
			var a := deg_to_rad(float(d))
			t.position = Vector3(rr * sin(a), rr * cos(a), top + 0.001)
			t.rotation.z = -a
			_ring.add_child(t)
		d += 5
	for i in options.size():
		_glyphs.append(_engrave(String(options[i][0]).to_upper(), _opt_angle(i), top))
		var pip := MeshInstance3D.new()
		var pm := BoxMesh.new()
		pm.size = Vector3(0.03, 0.03, 0.006)
		pip.mesh = pm
		pip.material_override = _emit(Tuning.band_color(options[i][1]), 0.55)
		_pips.append(pip)
		_ring.add_child(pip)
	_place_pips(top)

	# The crystal: a low dome, nearly invisible but for the highlights it throws.
	var glass := MeshInstance3D.new()
	glass.mesh = _dome(R_FACE + 0.03, top + 0.005, 0.06, 96)
	var gm := StandardMaterial3D.new()
	gm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	gm.albedo_color = Color(0.85, 0.9, 1.0, 0.03)
	gm.roughness = 0.02
	gm.metallic_specular = 1.0
	gm.cull_mode = BaseMaterial3D.CULL_BACK
	glass.material_override = gm
	glass.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_watch.add_child(glass)


## Engraved, filled glyphs round the ring, centred on angle `a` (degrees, clockwise from 12).
func _engrave(s: String, a: float, top: float) -> Array:
	var out := []
	var font := Fonts.ui(700)
	var fs := 64
	var em := 0.05  ## glyph em height in metres (≈ 22 px @1080 on the old dial)
	var px := em / fs
	var spacing := 0.009
	var advs: Array[float] = []
	var total := 0.0
	for ch in s:
		var adv := font.get_string_size(ch, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x * px
		advs.append(adv)
		total += adv + spacing
	total -= spacing
	var ang := deg_to_rad(a) - total * 0.5 / R_TEXT
	for i in s.length():
		var mid := ang + advs[i] * 0.5 / R_TEXT
		# Label3D, not TextMesh: Inter is a variable font and its overlapping contours don't
		# triangulate. Shaded, so the key light rakes across the letters with the ceramic.
		var g := Label3D.new()
		g.text = s[i]
		g.font = font
		g.font_size = fs
		g.pixel_size = px
		g.shaded = false  # filled engraving, like lume paint: it reads at any angle
		g.double_sided = false
		g.alpha_cut = Label3D.ALPHA_CUT_OPAQUE_PREPASS
		g.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
		g.outline_size = 0
		g.position = Vector3(R_TEXT * sin(mid), R_TEXT * cos(mid), top + 0.0008)
		g.rotation.z = -mid
		g.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_ring.add_child(g)
		out.append(g)
		ang += (advs[i] + spacing) / R_TEXT
	return out


func _place_pips(top: float) -> void:
	for i in _pips.size():
		var s := String(options[i][0])
		var half := (s.length() * 0.036) * 0.5 / R_TEXT
		var g: Array = _glyphs[i]
		if g.size() > 0:
			var first: Label3D = g[0]
			half = deg_to_rad(_opt_angle(i)) - atan2(first.position.x, first.position.y)
		var a := deg_to_rad(_opt_angle(i)) - half - 0.05
		_pips[i].position = Vector3(R_TEXT * sin(a), R_TEXT * cos(a), top + 0.002)
		_pips[i].rotation.z = -a


func _restyle() -> void:
	for i in _glyphs.size():
		for g: Label3D in _glyphs[i]:
			g.modulate = Color.WHITE if i == sel else Color("#43464c")


func _add(mesh: Mesh, m: Material) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.material_override = m
	_watch.add_child(mi)
	return mi


func _ring_add(mesh: Mesh, m: Material) -> void:
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.material_override = m
	_ring.add_child(mi)


static func _mat(c: Color, metal: float, rough: float) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = c
	m.metallic = metal
	m.roughness = rough
	return m


static func _emit(c: Color, e: float) -> StandardMaterial3D:
	var m := _mat(c, 0.0, 0.5)
	m.emission_enabled = true
	m.emission = c
	m.emission_energy_multiplier = e
	return m


## Revolve a profile of (radius, z) points round the z axis (the watch faces +z). Each profile
## segment is its own hard-edged band. `knurl` > 0 cuts `grooves` V grooves that deep into the
## radius (the bezel's grip, the crown's).
static func _lathe(profile: Array, segs: int, knurl := 0.0, grooves := 0) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for k in profile.size() - 1:
		var p0: Vector2 = profile[k]
		var p1: Vector2 = profile[k + 1]
		var t := (p1 - p0).normalized()
		var n2 := Vector2(-t.y, t.x)  # outward for a profile running inner-bottom → top → outer
		var cut := knurl > 0.0 and grooves > 0 and absf(n2.y) < 0.5
		for i in segs:
			var a0 := TAU * i / segs
			var a1 := TAU * (i + 1) / segs
			var q := []  # [a0 p0, a0 p1, a1 p0, a1 p1]
			for a in [a0, a1]:
				var r_off := 0.0
				if cut:
					var ph := fposmod(a * grooves / TAU, 1.0)
					r_off = -knurl * (1.0 - absf(ph * 2.0 - 1.0))
				for p: Vector2 in [p0, p1]:
					var r := p.x + r_off
					q.append([Vector3(r * sin(a), r * cos(a), p.y), Vector3(n2.x * sin(a), n2.x * cos(a), n2.y).normalized()])
			if cut:
				# a groove's flank: one flat normal per facet, leaning with it
				var am := (a0 + a1) * 0.5
				var fn: Vector3 = (q[2][0] - q[0][0]).cross(Vector3(0, 0, 1)).normalized()
				if fn.dot(Vector3(sin(am), cos(am), 0)) < 0.0:
					fn = -fn
				for e in q:
					e[1] = fn
			for tri in [[0, 1, 2], [1, 3, 2]]:  # clockwise seen from the normal's side (Godot's front)
				for j in tri:
					st.set_normal(q[j][1])
					st.add_vertex(q[j][0])
	return st.commit()


## A rubber strap leaving from under the case at y = ±0.92 and bending away from the camera, off frame:
## a swept box section with chamfered edges and a raised centre rib.
static func _strap(sy: float) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	# cross-section (x, z) round the band, clockwise seen down the strap
	var sec := [Vector2(-0.33, -0.035), Vector2(-0.35, 0.0), Vector2(-0.33, 0.035), Vector2(-0.08, 0.045), Vector2(0.0, 0.05),
		Vector2(0.08, 0.045), Vector2(0.33, 0.035), Vector2(0.35, 0.0), Vector2(0.33, -0.035)]
	var n := 24
	var frames := []
	for i in n + 1:
		var u := float(i) / n * 2.6
		# path: out of the lugs, then bending back
		var y := 0.92 + u
		var z := -0.13 - 0.16 * u * u
		var tan_ := Vector3(0, 1.0, -0.32 * u).normalized()
		var nrm := Vector3(0, 0.32 * u, 1.0).normalized()
		frames.append([Vector3(0, y * sy, z), Vector3(0, tan_.y * sy, tan_.z), nrm * Vector3(1, sy, 1)])
	for i in n:
		for k in sec.size() - 1:
			var q := []
			for f in [frames[i], frames[i + 1]]:
				for c in [sec[k], sec[k + 1]]:
					q.append(f[0] + Vector3(c.x, 0, 0) + (f[2] as Vector3) * c.y)
			var nn := ((q[1] - q[0]) as Vector3).cross(q[2] - q[0]).normalized()
			var mid: Vector3 = (q[0] + q[3]) * 0.5 - (frames[i][0] as Vector3)
			if nn.dot(mid) < 0.0:
				nn = -nn
			# clockwise as seen from the normal's side
			var tris := [[0, 1, 2], [1, 3, 2]]
			var tn := ((q[1] - q[0]) as Vector3).cross(q[2] - q[0])
			if tn.dot(nn) > 0.0:
				tris = [[0, 2, 1], [1, 2, 3]]
			for t in tris:
				for j in t:
					st.set_normal(nn)
					st.add_vertex(q[j])
	return st.commit()


static func _disk(r: float, segs: int) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var uv := func(p: Vector2) -> Vector2: return Vector2(p.x / r * 0.5 + 0.5, 0.5 - p.y / r * 0.5)
	for i in segs:
		var a0 := TAU * i / segs
		var a1 := TAU * (i + 1) / segs
		var pts := [Vector2.ZERO, Vector2(sin(a0), cos(a0)) * r, Vector2(sin(a1), cos(a1)) * r]
		for p: Vector2 in pts:
			st.set_normal(Vector3(0, 0, 1))
			st.set_uv(uv.call(p))
			st.add_vertex(Vector3(p.x, p.y, 0.0))
	return st.commit()


static func _dome(r: float, z: float, h: float, segs: int) -> ArrayMesh:
	var prof := []
	for k in 9:
		var f := 1.0 - k / 8.0
		prof.append(Vector2(r * f, z + h * (1.0 - f * f)))
	prof.reverse()  # centre → rim, the lathe's inner → outer order
	return _lathe(prof, segs)


## The fixed index: a white wedge at the face's edge at 12, pointing out at the bezel.
static func _wedge() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var z := 0.003
	var a := Vector3(0, R_FACE - 0.004, z)
	var b := Vector3(-0.026, R_FACE - 0.058, z)
	var c := Vector3(0.026, R_FACE - 0.058, z)
	for p in [a, c, b]:
		st.set_normal(Vector3(0, 0, 1))
		st.add_vertex(p)
	return st.commit()


func _studio_sky() -> Shader:
	var s := Shader.new()
	s.code = """
shader_type sky;
// A black studio with two soft boxes and a strip: what the steel and ceramic reflect.
float box(vec3 d, vec3 c, vec2 size, float soft) {
	vec3 up = abs(c.y) > 0.9 ? vec3(1.0, 0.0, 0.0) : vec3(0.0, 1.0, 0.0);
	vec3 x = normalize(cross(up, c));
	vec3 y = cross(c, x);
	float f = dot(d, c);
	if (f <= 0.0) return 0.0;
	vec2 p = vec2(dot(d, x), dot(d, y)) / f;
	vec2 q = smoothstep(size, size - soft, abs(p));
	return q.x * q.y;
}
void sky() {
	vec3 d = EYEDIR;
	vec3 col = vec3(0.004, 0.005, 0.007);
	col += vec3(1.0, 0.9, 0.78) * 2.6 * box(d, normalize(vec3(-0.5, 0.6, 0.6)), vec2(0.55, 0.32), 0.25);
	col += vec3(0.6, 0.7, 0.95) * 0.9 * box(d, normalize(vec3(0.75, 0.15, 0.4)), vec2(0.06, 0.8), 0.04);
	col += vec3(0.8, 0.8, 0.85) * 0.35 * box(d, normalize(vec3(0.1, -0.9, 0.3)), vec2(0.9, 0.2), 0.5);
	col += vec3(0.02, 0.025, 0.035) * smoothstep(-0.2, 0.4, d.y);
	// a big dim panel just above the lens: the ceramic's long soft sheen
	col += vec3(0.6, 0.58, 0.56) * 0.3 * box(d, normalize(vec3(-0.22, 0.3, 0.93)), vec2(0.42, 0.14), 0.35);
	COLOR = col;
}
"""
	return s
