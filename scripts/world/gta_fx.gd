class_name GtaFx
extends Node
## Three more from ben3d.ca's GTA 6 frame breakdown, each its own switch for judging (owner
## 2026-11-30: "try 1 2 3, maybe isolate so I can individually judge"); all drawn in shaders/post_ink:
##   pools  coloured glass tints the light under it (GTA): the see-through gear floors throw a soft
##          pool of their gear's colour on what's under them
##   glare  the camera/film treatment's flares: a star and a long streak on lamps you look at
##   adapt  exposure that eases as your eyes would: up in a dark alley, down under the lamps
## BEZEL_FX=pools,glare,adapt picks them at launch (none: the haze alone); F8 steps through
## haze only > + pools > + glare > + adapt > all three, a note in the corner saying which.

const POOLS_N := 16  ## (only pieces whose light can reach the screen)
const GLARE_N := 16
const POOL_DEPTH := 14.0  ## (shaders/post_ink pool_depth)
const STEPS := [[], ["pools"], ["glare"], ["adapt"], ["pools", "glare", "adapt"]]

static var on: Array = []
static var _env_read := false

var level: Node
var _boxes: Array = []  ## [AABB, dim]
var _pimg: Image
var _ptex: ImageTexture
var _gimg: Image
var _gtex: ImageTexture
var _gt := 0.0
var _t := 0.0
var _exposure := 1.0
var _target := 1.0
var _amb: Array = []
var _note: Label
var _note_t := 0.0
## The FPS readout (owner 2026-11-30: "add fps indicator"): fps, the frame's ms (a 0.5 s average), the
## quality level and the 3D's render scale, top right; F3 hides and shows it.
## Settings video/fps: off / fps / ms (fps and the frame time) / full (and the 1% low, the quality, the
## 3D scale and the draw calls). In the HUD's type: the number as its timer is (Inter light), the rest
## in its small bone labels; one row in the top right corner, at the timer's height (owner 2026-11-30:
## "fps counter doesnt match other ui and needs adjustable info").
const FPS_LEVELS := ["off", "fps", "ms", "full"]
const BONE := Color("#e6e4de")
static var fps_level := "fps"
var _fps: HBoxContainer
var _fps_col: VBoxContainer  ## (top right in play; bottom right while a menu's open, clear of its top-right chips)
var _fps_in_menu := false
var _fps_num: Label
var _fps_cap: Label
var _fps_rest: Label
var _fps_acc := 0.0
var _fps_n := 0
var _fps_worst: Array[float] = []  ## the frame times in this half second (the 1% low)
var _step := 0


static var _forced := false  ## (BEZEL_FX, or F8 pressed: the settings don't pick until the next launch)


static func _read_env() -> void:
	if _env_read:
		return
	_env_read = true
	if OS.has_environment("BEZEL_FX"):
		_forced = true
		for k in OS.get_environment("BEZEL_FX").split(",", false):
			on.append(k.strip_edges())


func _on_setting(k: String) -> void:
	if k.begins_with("video/"):
		_from_settings()


## Settings > Graphics: which of the three are on, and the fps readout.
func _from_settings() -> void:
	if not _forced:
		on = []
		for k in ["pools", "glare", "adapt"]:
			if bool(Settings.get_value("video/fx_" + k)):
				on.append(k)
	var v = Settings.get_value("video/fps")
	fps_level = ("fps" if v else "off") if v is bool else String(v)  # (a save from when it was on/off)
	if not fps_level in FPS_LEVELS:
		fps_level = "fps"
	if _fps:
		_fps.visible = fps_level != "off"
		_fps_rest.visible = fps_level in ["ms", "full"]


func _ready() -> void:
	_read_env()
	process_mode = Node.PROCESS_MODE_ALWAYS
	_pimg = Image.create(POOLS_N, 3, false, Image.FORMAT_RGBAF)
	_ptex = ImageTexture.create_from_image(_pimg)
	RenderingServer.global_shader_parameter_set("bz_pools", _ptex)
	_gimg = Image.create(GLARE_N, 2, false, Image.FORMAT_RGBAF)
	_gtex = ImageTexture.create_from_image(_gimg)
	RenderingServer.global_shader_parameter_set("bz_glare", _gtex)
	var ui := CanvasLayer.new()
	ui.layer = 90
	add_child(ui)
	_note = Label.new()
	_note.position = Vector2(20, 96)
	_note.add_theme_font_size_override("font_size", 15)
	_note.add_theme_color_override("font_outline_color", Color.BLACK)
	_note.add_theme_constant_override("outline_size", 6)
	_note.visible = false
	ui.add_child(_note)
	# the number and its label in a row, the rest on a line under them (clear of the key hints along the top)
	var col := VBoxContainer.new()
	col.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	col.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	col.position = Vector2(-40, 22)
	col.add_theme_constant_override("separation", 0)
	col.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ui.add_child(col)
	_fps_col = col
	_fps = HBoxContainer.new()
	_fps.alignment = BoxContainer.ALIGNMENT_END
	_fps.size_flags_horizontal = Control.SIZE_SHRINK_END
	_fps.add_theme_constant_override("separation", 6)
	_fps.mouse_filter = Control.MOUSE_FILTER_IGNORE
	col.add_child(_fps)
	_fps_num = _fps_label(Fonts.ui(300), 24, Color.WHITE)
	_fps_cap = _fps_label(Fonts.ui(500), 10, BONE)
	_fps_cap.text = "FPS"
	_fps_rest = Label.new()
	_fps_rest.add_theme_font_override("font", Fonts.ui(500))
	_fps_rest.add_theme_font_size_override("font_size", 10)
	_fps_rest.add_theme_color_override("font_color", BONE)
	_fps_rest.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_fps_rest.size_flags_horizontal = Control.SIZE_SHRINK_END
	_fps_rest.mouse_filter = Control.MOUSE_FILTER_IGNORE
	col.add_child(_fps_rest)
	_fps.visible = fps_level != "off"
	_fps_rest.visible = fps_level in ["ms", "full"]
	_collect.call_deferred()
	_from_settings()
	Settings.changed.connect(_on_setting)  # (a method: a lambda on an autoload's signal outlives the level)


## Every gear piece's box (a multimesh's instances one by one), once: they don't move.
func _collect() -> void:
	for dl in level.find_children("*", "DimLayer", true, false):
		var d := int(dl.get("dim"))
		if d < 0:
			continue
		for b in dl.get("_bodies"):
			if b is MultiMeshInstance3D:
				var mm := (b as MultiMeshInstance3D).multimesh
				if mm == null or mm.mesh == null:
					continue
				var ma := mm.mesh.get_aabb()
				var gt := (b as Node3D).global_transform
				for i in mm.instance_count:
					_boxes.append([gt * mm.get_instance_transform(i) * ma, d])
			elif b is GeometryInstance3D and b.has_method("get_aabb"):
				_boxes.append([(b as Node3D).global_transform * b.call("get_aabb"), d])


func _fps_label(f: Font, size: int, col: Color) -> Label:
	var l := Label.new()
	l.add_theme_font_override("font", f)
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", col)
	l.vertical_alignment = VERTICAL_ALIGNMENT_BOTTOM
	l.size_flags_vertical = Control.SIZE_SHRINK_END
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_fps.add_child(l)
	return l


func _unhandled_input(e: InputEvent) -> void:
	if e is InputEventKey and e.pressed and not e.echo and (e as InputEventKey).physical_keycode == KEY_F3:
		Settings.set_value("video/fps", FPS_LEVELS[(FPS_LEVELS.find(fps_level) + 1) % FPS_LEVELS.size()])
	if e is InputEventKey and e.pressed and not e.echo and (e as InputEventKey).physical_keycode == KEY_F8:
		_forced = true
		_step = (_step + 1) % STEPS.size()
		on = (STEPS[_step] as Array).duplicate()
		_note.text = "FX: haze" + ("" if on.is_empty() else " + " + " + ".join(on)) + "   (F8 next)"
		_note.visible = true
		_note_t = 3.0


func _process(dt: float) -> void:
	_fps_acc += dt
	_fps_n += 1
	_fps_worst.append(dt)
	if _fps_col:
		var lv := get_parent()
		var mn = lv.get("menu") if lv else null
		var in_menu: bool = mn != null and is_instance_valid(mn) and bool(mn.call("is_open"))
		if in_menu != _fps_in_menu:
			# (owner 2026-11-30 audit: in a menu the counter sat on Levels' Race / Your best and the title's name)
			_fps_in_menu = in_menu
			var a := 1.0 if in_menu else 0.0
			var y := -46.0 if in_menu else 22.0  # (over the title ring's Quit, which sits in that corner)
			_fps_col.anchor_left = 1.0
			_fps_col.anchor_right = 1.0
			_fps_col.anchor_top = a
			_fps_col.anchor_bottom = a
			_fps_col.grow_horizontal = Control.GROW_DIRECTION_BEGIN
			_fps_col.grow_vertical = Control.GROW_DIRECTION_BEGIN if in_menu else Control.GROW_DIRECTION_END
			_fps_col.offset_left = -40.0
			_fps_col.offset_right = -40.0
			_fps_col.offset_top = y
			_fps_col.offset_bottom = y
			_fps_col.reset_size()
	if _fps_acc >= 0.5 and _fps:
		var ms := _fps_acc / _fps_n * 1000.0
		_fps_num.text = str(roundi(1000.0 / ms))
		var bits: Array[String] = []
		if fps_level in ["ms", "full"]:
			bits.append("%.1f ms" % ms)
		if fps_level == "full":
			_fps_worst.sort()
			var low: float = _fps_worst[maxi(int(_fps_worst.size() * 0.99) - 1, 0)]
			var q := get_node_or_null(^"/root/Quality")
			bits.append("1%% low %d" % roundi(1.0 / maxf(low, 1e-4)))
			bits.append("%s · 3D %d%%" % [String(q.call("level_name")) if q else "", roundi(get_tree().root.scaling_3d_scale * 100.0)])
			bits.append("%d draws" % RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME))
		_fps_rest.text = "   ".join(bits)
		_fps_rest.visible = not bits.is_empty() and _fps.visible
		_fps_acc = 0.0
		_fps_n = 0
		_fps_worst.clear()
	if _note_t > 0.0:
		_note_t -= dt
		_note.visible = _note_t > 0.0
	var cam := get_viewport().get_camera_3d()
	if cam == null:
		return
	var cp := cam.global_position
	_gt -= dt
	if _gt <= 0.0:
		_gt = 0.1
		_fill_glare(cam)
	_t -= dt
	if _t <= 0.0:
		_t = 0.2
		_fill_pools(cam)
		# exposure: what light reaches the eye here (the lamps near, how open the sky is), eased
		_target = _exposure_for(cp) if on.has("adapt") else 1.0
	_exposure = lerpf(_exposure, _target, 1.0 - exp(-dt / 1.4))
	RenderingServer.global_shader_parameter_set("bz_fx", Vector4(
		1.0 if on.has("pools") else 0.0, 1.0 if on.has("glare") else 0.0, _exposure, 0.0))


## The see-through pieces (any gear but yours) whose light can reach the screen: the space under each,
## POOL_DEPTH down and its soft edge out, inside the camera's view; the POOLS_N nearest of those within
## 140 m. Row 0 the box's low corner, row 1 its high corner, row 2 the gear's colour; bz_pools_n.y the
## highest underside (nothing above it can be lit: the shader skips those pixels).
func _fill_pools(cam: Camera3D) -> void:
	var n := 0
	var top := -1e9
	if on.has("pools") and not _boxes.is_empty():
		var cp := cam.global_position
		var planes := cam.get_frustum()
		var cur := Dims.dim()
		var near := []
		for bx in _boxes:
			if int(bx[1]) == cur:
				continue
			var ab: AABB = bx[0]
			var dd := ab.get_center().distance_to(cp)
			if dd > 140.0:
				continue
			var lit := AABB(ab.position - Vector3(3.5, POOL_DEPTH, 3.5), Vector3(ab.size.x + 7.0, POOL_DEPTH + 0.1, ab.size.z + 7.0))
			if not _in_view(lit, planes):
				continue
			near.append([dd, bx])
		near.sort_custom(func(a, b): return a[0] < b[0])
		for e in near:
			if n >= POOLS_N:
				break
			var ab: AABB = e[1][0]
			var col := Tuning.band_color(int(e[1][1]))
			_pimg.set_pixel(n, 0, Color(ab.position.x, ab.position.y, ab.position.z, 1.0))
			_pimg.set_pixel(n, 1, Color(ab.end.x, ab.end.y, ab.end.z, 1.0))
			_pimg.set_pixel(n, 2, col)
			top = maxf(top, ab.position.y)
			n += 1
		_ptex.update(_pimg)
	RenderingServer.global_shader_parameter_set("bz_pools_n", Vector4(n, top, 0, 0))


## Some of the box is inside every one of the camera's planes (they face out).
static func _in_view(ab: AABB, planes: Array[Plane]) -> bool:
	for pl in planes:
		var out := true
		for k in 8:
			if pl.distance_to(ab.get_endpoint(k)) <= 0.0:
				out = false
				break
		if out:
			return false
	return true


## The lamps for the glare: the nearest on screen that nothing stands in front of (a ray from the eye
## to each, through what's solid in your gear; a hit within 1.5 m of the lamp is its own fixture).
## Row 0 position, row 1 colour x intensity x its flicker now.
func _fill_glare(cam: Camera3D) -> void:
	var n := 0
	if on.has("glare"):
		if _amb.is_empty():
			_amb = level.find_children("*", "Ambience", true, false)
		var cp := cam.global_position
		var space := cam.get_world_3d().direct_space_state
		var mask := Dims.mask_for(Dims.dim())
		var cand := []
		for amb in _amb:
			for L in amb.get("lights"):
				var p: Vector3 = L[0]
				var d := p.distance_to(cp)
				if d < 320.0 and not cam.is_position_behind(p) and cam.is_position_in_frustum(p):
					cand.append([d, L, amb])
		cand.sort_custom(func(a, b): return a[0] < b[0])
		for e in cand:
			if n >= GLARE_N:
				break
			var L: Array = e[1]
			var p: Vector3 = L[0]
			var q := PhysicsRayQueryParameters3D.create(cp, p, mask)
			var hit := space.intersect_ray(q)
			if not hit.is_empty() and (hit["position"] as Vector3).distance_to(p) > 1.5:
				continue
			var amb: Node = e[2]
			var c: Color = amb.call("_tint", L[4])
			var k := float(L[5]) * float(amb.call("_flicker", int(L[6]), float(L[7])))
			_gimg.set_pixel(n, 0, Color(p.x, p.y, p.z, 1.0))
			_gimg.set_pixel(n, 1, Color(c.r * k, c.g * k, c.b * k, 1.0))
			n += 1
		_gtex.update(_gimg)
	RenderingServer.global_shader_parameter_set("bz_glare_n", Vector4(n, 0, 0, 0))


## How bright it is where you are: the lamps' light at the eye, and the open sky (rays up that
## find nothing within 40 m). Darker than usual opens up (to 1.45), brighter stops down (to 0.72).
func _exposure_for(cp: Vector3) -> float:
	var lit := 0.0
	if _amb.is_empty():
		_amb = level.find_children("*", "Ambience", true, false)
	for amb in _amb:
		for L in amb.get("lights"):
			var d := (L[0] as Vector3).distance_to(cp)
			var r := float(L[1])
			if d < r:
				lit += float(L[5]) * pow(1.0 - d / r, 2.0)
	var space := get_viewport().get_camera_3d().get_world_3d().direct_space_state
	var open := 0.0
	for dir in [Vector3.UP, Vector3(0.5, 1, 0), Vector3(-0.5, 1, 0), Vector3(0, 1, 0.5), Vector3(0, 1, -0.5)]:
		var q := PhysicsRayQueryParameters3D.create(cp, cp + (dir as Vector3).normalized() * 40.0)
		if space.intersect_ray(q).is_empty():
			open += 0.2
	var lum := 0.18 + lit * 0.35 + open * 0.22
	return clampf(0.4 / lum, 0.72, 1.45)
