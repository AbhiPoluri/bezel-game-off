class_name PhotoMode
extends Node
## Photo mode (owner 2026-11-23: "photo mode sure"): from the pause menu, the run frozen where it is
## and a free camera to frame it. Mouse looks, WASD flies (Space up, Ctrl / C down, Shift faster),
## the wheel zooms, Q / E tilt, H hides the help, Enter or a click takes the picture (saved to the
## Pictures folder, or downloaded in the browser), Esc goes back to the pause menu. Nothing in the
## run moves while it's up.

signal closed

const SPEED := 6.0  ## m/s flying (x4 with Shift)
const REACH := 60.0  ## m from where you paused: the camera stays near the run

var level: Level
var _cam: Camera3D
var _yaw := 0.0
var _pitch := 0.0
var _roll := 0.0
var _home := Vector3.ZERO
var _restore := {}
var _ui: CanvasLayer
var _help: Control  ## the title and the keys, wrapping to the screen's width
var _flow: HFlowContainer
var _note: Label
var _note_t := 0.0
var _shooting := false
static var showing := false  ## up now: the menu doesn't take a freed mouse for a pause


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	showing = true
	var pc: Camera3D = level.get_viewport().get_camera_3d()
	_cam = Camera3D.new()
	_cam.fov = pc.fov if pc else 80.0
	_cam.far = pc.far if pc else 2000.0
	_cam.near = 0.05
	level.add_child(_cam)
	if pc:
		_cam.global_transform = pc.global_transform
	var e := _cam.global_basis.get_euler()
	_yaw = e.y
	_pitch = e.x
	_home = _cam.global_position
	_cam.make_current()
	_restore = {"hud": level.hud.visible if level.hud else false, "vm": level.viewmodel.visible if level.viewmodel else false,
		"player": level.player.visible, "cam": pc}
	if level.hud:
		level.hud.visible = false
	if level.viewmodel:
		level.viewmodel.visible = false
	# your whole runner (owner 2026-11-24: "u cant see urself in photomode only ur legs"): from the
	# eye only the legs are drawn; here the head, body, arms and hat are too
	var body := level.player.get_node_or_null("Body")
	if body and body.has_method("set_seen"):
		body.set_seen(true)
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	_ui = CanvasLayer.new()
	_ui.layer = 20
	add_child(_ui)
	# (owner 2026-11-29: "in photo mode the top ui doesnt fit in the screen": it was one 185-character
	# line; now the keys are caps, as the menus' footers, flowing onto more lines when the screen's narrow)
	var box := VBoxContainer.new()
	box.position = Vector2(40, 24)
	box.add_theme_constant_override("separation", 8)
	_ui.add_child(box)
	_help = box
	var title := Label.new()
	title.text = "Photo mode"
	title.add_theme_font_override("font", Fonts.ui(700))
	title.add_theme_font_size_override("font_size", 16)
	title.add_theme_color_override("font_color", Color.WHITE)
	box.add_child(title)
	_flow = HFlowContainer.new()
	_flow.add_theme_constant_override("h_separation", 18)
	_flow.add_theme_constant_override("v_separation", 6)
	box.add_child(_flow)
	for kk in [["Mouse", "look"], ["WASD", "fly"], ["Space / Ctrl", "up, down"], ["Shift", "faster"], ["Wheel", "zoom"],
			["Q / E", "tilt"], ["Enter / click", "take it"], ["H", "hide this"], ["Esc", "back"]]:
		_flow.add_child(_key(kk[0], kk[1]))
	_note = Label.new()
	_note.add_theme_font_override("font", Fonts.ui(600))
	_note.add_theme_font_size_override("font_size", 14)
	_note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_ui.add_child(_note)
	get_viewport().size_changed.connect(_fit)
	_fit()
	_fit.call_deferred()  # (once the caps have their sizes)


## One key: its name in a box, what it does beside it.
func _key(k: String, what: String) -> Control:
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 6)
	var cap := PanelContainer.new()
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0, 0, 0, 0.35)
	sb.border_color = Color(1, 1, 1, 0.45)
	sb.set_border_width_all(1)
	sb.set_corner_radius_all(3)
	sb.content_margin_left = 6
	sb.content_margin_right = 6
	sb.content_margin_top = 1
	sb.content_margin_bottom = 1
	cap.add_theme_stylebox_override("panel", sb)
	var kl := Label.new()
	kl.text = k
	kl.add_theme_font_override("font", Fonts.ui(600))
	kl.add_theme_font_size_override("font_size", 12)
	kl.add_theme_color_override("font_color", Color.WHITE)
	cap.add_child(kl)
	row.add_child(cap)
	var dl := Label.new()
	dl.text = what
	dl.add_theme_font_override("font", Fonts.ui(500))
	dl.add_theme_font_size_override("font_size", 12)
	dl.add_theme_color_override("font_color", Color(1, 1, 1, 0.75))
	row.add_child(dl)
	return row


## The keys wrap to the visible width; the saved note sits under them.
func _fit() -> void:
	if not is_instance_valid(_flow):
		return
	var w := get_viewport().get_visible_rect().size.x - 80.0
	_flow.custom_minimum_size.x = w
	_help.size.x = w
	_help.reset_size()
	_note.custom_minimum_size.x = w
	_note.size.x = w
	_note.position = Vector2(40, 24 + _help.get_combined_minimum_size().y + 10)


func close() -> void:
	var pc: Camera3D = _restore.get("cam")
	if is_instance_valid(pc):
		pc.make_current()
	if level.hud:
		level.hud.visible = _restore.get("hud", true)
	if level.viewmodel:
		level.viewmodel.visible = _restore.get("vm", true)
	var body := level.player.get_node_or_null("Body")
	if body and body.has_method("set_seen"):
		body.set_seen(false)
	_cam.queue_free()
	showing = false
	closed.emit()
	queue_free()


func _input(e: InputEvent) -> void:
	if _shooting:
		return
	if e is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		var s := 0.0022 * float(Settings.get_value("controls/sensitivity"))
		_yaw -= (e as InputEventMouseMotion).relative.x * s
		_pitch = clampf(_pitch - (e as InputEventMouseMotion).relative.y * s * (-1.0 if bool(Settings.get_value("controls/invert_y")) else 1.0), -1.5, 1.5)
		get_viewport().set_input_as_handled()
	elif e is InputEventMouseButton and e.pressed:
		match (e as InputEventMouseButton).button_index:
			MOUSE_BUTTON_WHEEL_UP: _cam.fov = clampf(_cam.fov - 3.0, 15.0, 110.0)
			MOUSE_BUTTON_WHEEL_DOWN: _cam.fov = clampf(_cam.fov + 3.0, 15.0, 110.0)
			MOUSE_BUTTON_LEFT:
				if Input.mouse_mode != Input.MOUSE_MODE_CAPTURED:
					Input.mouse_mode = Input.MOUSE_MODE_CAPTURED  # (the browser let the mouse go: a click takes it back)
				else:
					_shoot()
		get_viewport().set_input_as_handled()
	elif e is InputEventKey and e.pressed and not e.echo:
		match (e as InputEventKey).physical_keycode:
			KEY_ESCAPE: close()
			KEY_ENTER, KEY_KP_ENTER: _shoot()
			KEY_H: _help.visible = not _help.visible
		get_viewport().set_input_as_handled()
	elif e is InputEventKey:
		get_viewport().set_input_as_handled()  # (held keys: the run's frozen, nothing else takes them)


func _process(dt: float) -> void:
	if _note_t > 0.0:
		_note_t -= dt
		_note.modulate.a = clampf(_note_t, 0.0, 1.0)
	var v := Vector3.ZERO
	if Input.is_physical_key_pressed(KEY_W): v.z -= 1
	if Input.is_physical_key_pressed(KEY_S): v.z += 1
	if Input.is_physical_key_pressed(KEY_A): v.x -= 1
	if Input.is_physical_key_pressed(KEY_D): v.x += 1
	if Input.is_physical_key_pressed(KEY_SPACE): v.y += 1
	if Input.is_physical_key_pressed(KEY_CTRL) or Input.is_physical_key_pressed(KEY_C): v.y -= 1
	if Input.is_physical_key_pressed(KEY_Q): _roll = clampf(_roll + dt * 0.8, -0.6, 0.6)
	if Input.is_physical_key_pressed(KEY_E): _roll = clampf(_roll - dt * 0.8, -0.6, 0.6)
	var sp := SPEED * (4.0 if Input.is_physical_key_pressed(KEY_SHIFT) else 1.0)
	var b := Basis.from_euler(Vector3(_pitch, _yaw, 0.0))
	var p := _cam.global_position + (b.x * v.x + Vector3.UP * v.y + b.z * v.z) * sp * dt
	# (it stays near where you paused, so it's the run's picture, not a tour of the city)
	if p.distance_to(_home) > REACH:
		p = _home + (p - _home).normalized() * REACH
	_cam.global_transform = Transform3D(Basis.from_euler(Vector3(_pitch, _yaw, _roll)), p)


## The picture, without the help line: saved to user://photos (and downloaded on the web).
func _shoot() -> void:
	_shooting = true
	_ui.visible = false
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	var img := get_viewport().get_texture().get_image()
	_ui.visible = true
	_shooting = false
	var name := "bezel_%s.png" % Time.get_datetime_string_from_system().replace(":", "-").replace("T", "_")
	DirAccess.make_dir_recursive_absolute("user://photos")
	var path := "user://photos/" + name
	img.save_png(path)
	var where := ProjectSettings.globalize_path("user://photos")
	if OS.has_feature("web"):
		JavaScriptBridge.download_buffer(img.save_png_to_buffer(), name, "image/png")
		where = "your downloads"
	_note.text = "Saved %s to %s" % [name, where]
	_note_t = 3.0
