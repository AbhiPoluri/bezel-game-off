extends Node3D
## The Gauntlet's kiosk lessons (owner 2026-11-21: "when u walk to a kiosk and look at it a hologram
## pops up explaining what its for, then when u click on it it begins ... popups on ur screen, the
## cadence walking u through"). One lesson per wing (map "lessons", tools/gauntlet/build_gauntlet.py):
##   {"<wing>": {"title", "desc", "kiosk": [x, y, z] (the projector's top), "open": bool,
##              "steps": [{"at": "start" | <trigger name>, "text", "keys"}], "done": text}}
## Walk up to a kiosk and look at it: its hologram rises (the lesson's name and what it teaches).
## Click (or Enter / F): the lesson begins, the wing's gate (blocks with "gate": <wing>) opens and
## Cadence's cards walk you through, a step per trigger you reach. The end of the wing (level.gd
## _wing_done) closes the gate behind you; the kiosk then shows it done.

const REACH := 4.6          ## m: how close a kiosk notices you
const LOOK := 0.86          ## cos of the angle off your view it still counts as looked at
const TEAL := Color(0.55, 0.95, 0.9)
const HOLO_H := 1.45        ## m above the projector the panel's middle floats
const PANEL := Vector2(3.4, 1.9)  ## m (owner: "make it larger and nicer and easier to read")
const PX := 0.0032          ## Label3D pixel size: a 100 px glyph is 0.32 m
const CARD_SECS := 9.0
const IDLE := 0.55          ## a hologram's brightness while you're not looking at it
const CARD_MIN := 1.5       ## s a card stays before a newer one replaces it (only the newest waits)
var _card_queue: Array = [] ## [text, keys, step] waiting their turn

var lessons: Dictionary = {}
var intro: Array = []       ## Cadence's talk-through as you arrive (map "intro_lines": [{text, list?}])
var level: Level
var active := ""            ## the lesson running ("" none)
var _holos := {}            ## wing -> {root, panel, title, desc, prompt, show}
var _focus := ""
var _card: CanvasLayer
var _card_box: PanelContainer
var _card_text: Label
var _card_keys: HBoxContainer   ## the keycaps (owner: "make the corresponding button stand out more and correspond to the current bind")
var _card_keys_spec := ""
var _card_step: Label
var _card_t := -1.0
var _holo_mat: ShaderMaterial
var _card_sticky := false


var final_on := false       ## the final Gauntlet is running (retries and falls go back to its start line)


func _ready() -> void:
	level = get_parent() as Level
	level.trigger_crossed.connect(_on_trigger)
	level.restarted.connect(func(): if final_on: _go_final.call_deferred())
	if level.player:
		level.player.died.connect(func(_r): if final_on: _go_final.call_deferred())
	_holo_mat = ShaderMaterial.new()
	var sh := Shader.new()
	sh.code = """shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never;
uniform vec4 col : source_color = vec4(0.55, 0.95, 0.9, 1.0);
uniform float alpha = 0.0;
uniform float glass = 1.0;  // 1: the panel (dark tinted glass); 0: the beam (light only)
void fragment() {
	float scan = 0.92 + 0.08 * sin(UV.y * 220.0 - TIME * 5.0);
	float d = min(min(UV.x, 1.0 - UV.x), min(UV.y, 1.0 - UV.y));
	float frame = 1.0 - smoothstep(0.004, 0.01, d);
	float corner = step(min(UV.x, 1.0 - UV.x), 0.06) * step(min(UV.y, 1.0 - UV.y), 0.1) * (1.0 - smoothstep(0.012, 0.02, d));
	vec3 glass_col = vec3(0.02, 0.05, 0.06) * scan;
	vec3 c = mix(glass_col, col.rgb, max(frame, corner));
	float a = mix(0.82, 1.0, max(frame, corner));
	if (glass < 0.5) { c = col.rgb; a = 0.18 * (1.0 - UV.y); }
	ALBEDO = c;
	ALPHA = a * alpha;
}"""
	_holo_mat.shader = sh
	for wing in lessons:
		_make_holo(String(wing), lessons[wing])
	_make_card()
	_make_guides()
	_make_pointer()
	_make_brief()
	for g in get_tree().get_nodes_in_group("gate"):
		if level.is_ancestor_of(g):
			_set_gate(g, true)


func _make_holo(wing: String, l: Dictionary) -> void:
	var root := Node3D.new()
	var k: Array = l.get("kiosk", [0, 0, 0])
	root.position = Vector3(float(k[0]), float(k[1]) + HOLO_H, float(k[2]))
	add_child(root)
	# the beam up from the lens, and the panel
	var beam := MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = 0.35
	cm.bottom_radius = 0.1
	cm.height = HOLO_H * 1.1
	cm.radial_segments = 20
	beam.mesh = cm
	beam.position.y = -HOLO_H * 0.5
	beam.material_override = _holo_mat.duplicate()
	(beam.material_override as ShaderMaterial).set_shader_parameter("glass", 0.0)
	root.add_child(beam)
	var panel := MeshInstance3D.new()
	var q := QuadMesh.new()
	q.size = PANEL
	panel.mesh = q
	panel.material_override = _holo_mat.duplicate()
	root.add_child(panel)
	var tt := String(l.get("title", wing)).to_upper()
	if l.has("num"):
		tt = "%d  %s" % [int(l["num"]), tt]   # (owner: "number the tutorials")
	var title := _label3d(tt, 110, Vector3(0, 0.52, 0.02), Fonts.ui(700), Color.WHITE)
	var desc := _label3d(String(l.get("desc", "")), 52, Vector3(0, 0.02, 0.02), Fonts.ui(500), Color(0.88, 0.95, 0.96))
	desc.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	desc.width = (PANEL.x - 0.4) / PX
	var prompt := _label3d("", 50, Vector3(0, -0.6, 0.02), Fonts.ui(700), TEAL)
	for lb in [title, desc, prompt]:
		root.add_child(lb)
	root.scale = Vector3.ONE * 0.001
	root.visible = false
	_holos[wing] = {"root": root, "panel": panel, "beam": beam, "title": title, "desc": desc, "prompt": prompt, "show": 0.0}


func _label3d(text: String, px: int, pos: Vector3, font: Font, col: Color) -> Label3D:
	var lb := Label3D.new()
	lb.text = text
	lb.font = font
	lb.font_size = px
	lb.pixel_size = PX
	lb.modulate = col
	lb.outline_size = 0
	lb.render_priority = 2
	lb.shaded = false
	lb.double_sided = true
	lb.no_depth_test = false
	lb.position = pos
	return lb


func _process(delta: float) -> void:
	var p := level.player
	var cam := get_viewport().get_camera_3d()
	if p == null or cam == null:
		return
	var eye := cam.global_position
	var fwd := -cam.global_transform.basis.z
	var best := ""
	var best_d := INF
	for wing in _holos:
		var h: Dictionary = _holos[wing]
		var root: Node3D = h["root"]
		var at: Vector3 = root.global_position
		var flat := Vector2(at.x - p.global_position.x, at.z - p.global_position.z).length()
		var to := (at - Vector3(0, HOLO_H * 0.6, 0) - eye).normalized()
		if flat < REACH and fwd.dot(to) > LOOK and flat < best_d:
			best = wing
			best_d = flat
	_focus = best
	for wing in _holos:
		var h: Dictionary = _holos[wing]
		# (owner: "have all the holograms on always": every one stays up; the one you look at is
		# full and a touch larger, the rest dimmed)
		var want := 1.0 if wing == _focus else 0.0
		h["show"] = move_toward(float(h["show"]), want, delta * (5.0 if want > 0.0 else 3.5))
		var s: float = h["show"]
		var root: Node3D = h["root"]
		root.visible = true
		var e := lerpf(IDLE, 1.0, 1.0 - pow(1.0 - s, 3.0))
		root.scale = Vector3.ONE * lerpf(0.92, 1.0, s)
		# face the runner (yaw only)
		var look := p.global_position - root.global_position
		root.rotation.y = atan2(look.x, look.z)
		for m in [h["panel"], h["beam"]]:
			((m as MeshInstance3D).material_override as ShaderMaterial).set_shader_parameter("alpha", 0.9 * e)
		for k in ["title", "desc", "prompt"]:
			(h[k] as Label3D).modulate.a = e
		(h["prompt"] as Label3D).text = _prompt(wing)
	if _card_t >= CARD_MIN and not _card_queue.is_empty():
		var c: Array = _card_queue.pop_front()
		_put_card(c[0], c[1], c[2], c[3])
	if _card_t >= 0.0:
		_card_t += delta
		if _card_sticky:  # (a step's card stays up until the next step: what to do now is always there)
			_card_box.modulate.a = clampf(_card_t / 0.2, 0.0, 1.0)
		else:
			_card_box.modulate.a = clampf(_card_t / 0.2, 0.0, 1.0) * clampf((CARD_SECS - _card_t) / 0.6, 0.0, 1.0)
			if _card_t > CARD_SECS:
				_card_t = -1.0
				_card_box.visible = false
	_tick_type(delta)
	_tick_guides(delta, p, cam)
	_tick_brief(p)


func _prompt(wing: String) -> String:
	var l: Dictionary = lessons[wing]
	if not bool(l.get("open", false)):
		return "COMING SOON"
	if active == wing:
		return "IN PROGRESS"
	var pad := get_node_or_null(^"/root/Pad")
	var how := "CLICK" if pad == null or not bool(pad.get("using_pad")) else "PRESS " + _key_name("use").to_upper()
	if Level.wings_done().has(wing):
		return "DONE  ·  %s TO RUN AGAIN" % how
	return "%s TO START" % how


func _input(event: InputEvent) -> void:
	if _intro_i >= 0 and _focus == "":
		var nxt: bool = (event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT) \
			or (event is InputEventKey and event.pressed and not event.echo and (event as InputEventKey).physical_keycode in [KEY_ENTER, KEY_KP_ENTER])
		if nxt and not get_tree().paused:
			_intro_advance()
			get_viewport().set_input_as_handled()
			return
	if _focus == "" or active == _focus or not bool((lessons[_focus] as Dictionary).get("open", false)):
		return
	var go: bool = (event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT
			and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED) \
		or (event is InputEventKey and event.pressed and not event.echo and (event as InputEventKey).physical_keycode in [KEY_ENTER, KEY_KP_ENTER]) \
		or (InputMap.has_action("use") and event.is_action_pressed("use"))   # F, or X on a controller
	if go and not get_tree().paused:
		start(_focus)
		get_viewport().set_input_as_handled()


## Begin a lesson: its gate opens and Cadence's first card comes up. The final Gauntlet instead takes
## you to its own course's start, with the clock reset to wait for the start line.
func start(wing: String) -> void:
	active = wing
	_card_queue.clear()
	_card_t = -1.0
	_cur = -1
	_intro_i = -1
	_said.clear()
	if _brief_box and _brief_box.visible:
		_brief_close()
	if bool((lessons[wing] as Dictionary).get("final", false)):
		final_on = true
		_go_final()
		_step("start")
		return
	for g in get_tree().get_nodes_in_group("gate"):
		if String(g.get_meta("gate", "")) == wing:
			_set_gate(g, false)
	_step("start")


func _on_trigger(name: String) -> void:
	if active == "":
		return
	if name == "done_" + active:
		var l: Dictionary = lessons[active]
		_show_card(String(l.get("done", "Done.")), "", _lesson_tag(active), false)
		for g in get_tree().get_nodes_in_group("gate"):
			if String(g.get_meta("gate", "")) == active:
				_set_gate(g, true)
		active = ""
		_cur = -1
		return
	_step(name)


func _step(at: String) -> void:
	var steps: Array = (lessons[active] as Dictionary).get("steps", [])
	for i in steps.size():
		var s: Dictionary = steps[i]
		if String(s.get("at", "")) == at:
			_cur = i
			_show_card(String(s.get("text", "")), String(s.get("keys", "")), "%s  ·  %d/%d" % [_lesson_tag(active), i + 1, steps.size()], true)
			return


## To the final course's start pad, the run clock zeroed and waiting for the start line.
func _go_final() -> void:
	var l: Dictionary = lessons.get("final", {})
	var sp: Array = l.get("spawn", [0, 0, 0])
	var p := level.player
	Dims.reset(0)
	p.reset_full(Vector3(float(sp[0]), float(sp[1]), float(sp[2])), float(l.get("yaw", 0.0)), 0)
	for t in level.triggers:
		t.reset()
	level.run_ticks = 0
	level.running = true
	level.stats.reset()
	level.set("_timing", false)
	level.set("_await_move", false)
	level.set("_await_start", true)


func _set_gate(g: Node, closed: bool) -> void:
	if g is CSGShape3D:
		(g as CSGShape3D).use_collision = closed
	(g as Node3D).visible = closed


## The keycaps for a step: "move_forward+jump" (together), "crouch>jump" (one, then the other).
## Each action shows what it's bound to now, on the device in use (scripts/ui/pad.gd names()).
func _build_keys(spec: String) -> void:
	_card_keys_spec = spec
	for c in _card_keys.get_children():
		c.queue_free()
	_card_keys.visible = spec != ""
	if spec == "":
		return
	var steps := spec.split(">")
	for si in steps.size():
		if si > 0:
			_card_keys.add_child(_sep("then"))
		var together := steps[si].split("+")
		for ti in together.size():
			if ti > 0:
				_card_keys.add_child(_sep("+"))
			_card_keys.add_child(_cap(_key_name(together[ti])))


func _key_name(action: String) -> String:
	var pad := get_node_or_null(^"/root/Pad")
	if pad == null:
		return action
	var names: Array = pad.call("names", action)
	return String(names[0]) if not names.is_empty() else action


func _cap(text: String) -> PanelContainer:
	var pc := PanelContainer.new()
	var sb := StyleBoxFlat.new()
	sb.bg_color = TEAL
	sb.set_corner_radius_all(4)
	sb.border_color = TEAL.lightened(0.4)
	sb.border_width_bottom = 3            # a keycap's lip
	sb.content_margin_left = 10
	sb.content_margin_right = 10
	sb.content_margin_top = 2
	sb.content_margin_bottom = 2
	pc.add_theme_stylebox_override("panel", sb)
	var l := Label.new()
	l.text = text.to_upper()
	l.add_theme_font_override("font", Fonts.ui(800))
	l.add_theme_font_size_override("font_size", 18)
	l.add_theme_color_override("font_color", Color(0.03, 0.04, 0.05))
	pc.add_child(l)
	return pc


func _sep(text: String) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_override("font", Fonts.ui(500))
	l.add_theme_font_size_override("font_size", 14)
	l.add_theme_color_override("font_color", Color(1, 1, 1, 0.6))
	l.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	return l


# ---- Cadence's card -------------------------------------------------------------------------------

func _make_card() -> void:
	_card = CanvasLayer.new()
	_card.layer = 20
	add_child(_card)
	_card_box = PanelContainer.new()
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.03, 0.035, 0.045, 0.82)
	sb.border_color = TEAL
	sb.border_width_left = 3
	sb.content_margin_left = 18
	sb.content_margin_right = 18
	sb.content_margin_top = 12
	sb.content_margin_bottom = 14
	_card_box.add_theme_stylebox_override("panel", sb)
	_card_box.anchor_left = 0.5
	_card_box.anchor_right = 0.5
	_card_box.anchor_top = 0.0
	_card_box.anchor_bottom = 0.0
	_card_box.offset_left = -400
	_card_box.offset_right = 400
	_card_box.offset_top = 86
	_card_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_card.add_child(_card_box)
	# (owner: "make it like cadence talking to u": her mark beside the line while she talks)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 16)
	_card_box.add_child(row)
	_face = Portrait.new()
	_face.custom_minimum_size = Vector2(76, 92)
	_face.size_flags_vertical = Control.SIZE_SHRINK_BEGIN
	row.add_child(_face)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 6)
	v.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(v)
	var head := HBoxContainer.new()
	v.add_child(head)
	var who := Label.new()
	who.text = "CADENCE"
	who.add_theme_font_override("font", Fonts.ui(700))
	who.add_theme_font_size_override("font_size", 13)
	who.add_theme_color_override("font_color", TEAL)
	who.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	head.add_child(who)
	_card_step = Label.new()
	_card_step.add_theme_font_override("font", Fonts.mono(500))
	_card_step.add_theme_font_size_override("font_size", 10)
	_card_step.add_theme_color_override("font_color", Color(1, 1, 1, 0.5))
	head.add_child(_card_step)
	_card_text = Label.new()
	_card_text.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_card_text.visible_characters_behavior = TextServer.VC_CHARS_AFTER_SHAPING   # (typed out, the words don't jump lines)
	_card_text.add_theme_font_override("font", Fonts.ui(500))
	_card_text.add_theme_font_size_override("font_size", 22)
	_card_text.add_theme_color_override("font_color", Color.WHITE)
	v.add_child(_card_text)
	_card_keys = HBoxContainer.new()
	_card_keys.add_theme_constant_override("separation", 8)
	v.add_child(_card_keys)
	_aside = Label.new()
	_aside.add_theme_font_override("font", Fonts.ui(600))
	_aside.add_theme_font_size_override("font_size", 18)
	_aside.add_theme_color_override("font_color", TEAL)
	_aside.visible = false
	v.add_child(_aside)
	_blip = AudioStreamPlayer.new()
	_blip.stream = load("res://assets/audio/cadence_blip.wav")
	_blip.volume_db = -6.0
	_blip.max_polyphony = 3
	add_child(_blip)
	_key = AudioStreamPlayer.new()
	_key.stream = load("res://assets/audio/cadence_key.wav")
	_key.volume_db = -4.0
	add_child(_key)
	var pad := get_node_or_null(^"/root/Pad")
	if pad:
		pad.device_changed.connect(func(_p): _build_keys(_card_keys_spec))
	_card_box.visible = false


## Cards queue: each gets CARD_MIN seconds before the next one in line (the first step's trigger
## sits just inside the door, a moment after the kiosk's card).
func _show_card(text: String, keys: String, step: String, sticky := false) -> void:
	if text == "":
		return
	if _card_t >= 0.0 and _card_t < CARD_MIN:
		_card_queue = [[text, keys, step, sticky]]   # (only the newest: you've already passed the older one's spot)
		return
	_put_card(text, keys, step, sticky)


func _put_card(text: String, keys: String, step: String, sticky := false) -> void:
	_card_sticky = sticky
	_typed = 0.0
	_card_text.visible_characters = 0
	_aside.visible = false
	_face.speak("dispatch")
	_key.play()
	_card_text.text = text
	_build_keys(keys)
	_card_step.text = step
	_card_box.visible = true
	_card_box.modulate.a = 0.0
	_card_t = 0.0


# ---- Guidance (owner 2026-11-22: "make the gauntlet more guided ... arrows and stuff") -------------
# Over every kiosk an arrow bobs (a tick once its lesson is done). A lesson's trail of floor chevrons
# (map lessons[wing].trail, tools/gauntlet/build_gauntlet.py) shows while it runs, a wave running
# along it toward the doorway and down the wing; each step's marks (a pulsing bar where to act,
# arrows up a wall to climb or along one to run) show from that step until the next. Off screen, an
# arrow at the screen's edge points the way to the step's mark (or the doorway, from the hub).

const GUIDE_COL := Color(0.02, 0.62, 0.6)   ## deeper than TEAL: it has to read on a white floor
const BEACON_Y := 3.2                        ## m over a kiosk's top: above its hologram
var _cur := -1                               ## the step whose marks are up
var _guide_shader: Shader
var _trails := {}                            ## wing -> MultiMeshInstance3D
var _marks := {}                             ## wing -> Array, per step: Node3D or null
var _beacons := {}                           ## wing -> {root, arrow, check}
var _ptr: Control
var _ptr_at := Vector2.ZERO
var _ptr_ang := 0.0
var _ptr_on := false
var _t := 0.0


func _lesson_tag(wing: String) -> String:
	var l: Dictionary = lessons.get(wing, {})
	var t := String(l.get("title", wing)).to_upper()
	return ("%d · %s" % [int(l["num"]), t]) if l.has("num") else t


static func _poly(pts: PackedVector2Array) -> ArrayMesh:
	var tri := Geometry2D.triangulate_polygon(pts)
	var v := PackedVector3Array()
	var nm := PackedVector3Array()
	for i in tri:
		v.append(Vector3(pts[i].x, pts[i].y, 0.0))
		nm.append(Vector3.BACK)
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = v
	arr[Mesh.ARRAY_NORMAL] = nm
	var m := ArrayMesh.new()
	m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	return m


## A chevron pointing +y in its own xy plane, about 1 m wide.
static func _chev_mesh() -> ArrayMesh:
	return _poly(PackedVector2Array([Vector2(-0.5, -0.27), Vector2(0.0, 0.28), Vector2(0.5, -0.27),
		Vector2(0.28, -0.27), Vector2(0.0, 0.03), Vector2(-0.28, -0.27)]))


static func _check_mesh() -> ArrayMesh:
	return _poly(PackedVector2Array([Vector2(-0.45, 0.12), Vector2(-0.15, -0.18), Vector2(0.42, 0.5),
		Vector2(0.54, 0.38), Vector2(-0.15, -0.34), Vector2(-0.57, 0.0)]))


static func _bar_mesh() -> ArrayMesh:
	return _poly(PackedVector2Array([Vector2(-0.5, -0.14), Vector2(0.5, -0.14), Vector2(0.5, 0.14), Vector2(-0.5, 0.14)]))


## mode 0: a trail (a wave runs along it by INSTANCE_CUSTOM.r, its distance); 1: a pulsing mark; 2: steady.
func _guide_mat(mode: int) -> ShaderMaterial:
	if _guide_shader == null:
		_guide_shader = Shader.new()
		_guide_shader.code = """shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never, shadows_disabled;
uniform vec4 col : source_color = vec4(0.02, 0.62, 0.6, 1.0);
uniform int mode = 0;
varying float d;
void vertex() { d = INSTANCE_CUSTOM.r; }
void fragment() {
	float a = 0.95;
	if (mode == 0) {
		float p = fract(d * 0.045 - TIME * 0.55);
		a = 0.55 + 0.45 * smoothstep(0.65, 1.0, p);
	} else if (mode == 1) {
		a = 0.55 + 0.45 * (0.5 + 0.5 * sin(TIME * 6.0));
	}
	ALBEDO = col.rgb;
	ALPHA = a;
}"""
	var m := ShaderMaterial.new()
	m.shader = _guide_shader
	m.set_shader_parameter("col", GUIDE_COL)
	m.set_shader_parameter("mode", mode)
	return m


## One MultiMesh of `mesh` at each [pos, dir, normal, size, distance] (dir: the shape's +y).
func _mm(mesh: Mesh, items: Array, mat: ShaderMaterial) -> MultiMeshInstance3D:
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.mesh = mesh
	mm.instance_count = items.size()
	for i in items.size():
		var it: Array = items[i]
		var dir: Vector3 = (it[1] as Vector3).normalized()
		var n: Vector3 = (it[2] as Vector3).normalized()
		var sz: Vector2 = it[3]
		var right := dir.cross(n).normalized()
		mm.set_instance_transform(i, Transform3D(Basis(right * sz.x, dir * sz.y, n), it[0]))
		mm.set_instance_custom_data(i, Color(float(it[4]), 0, 0, 0))
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi


static func _v3(a: Variant) -> Vector3:
	var x: Array = a
	return Vector3(float(x[0]), float(x[1]), float(x[2]))


func _make_guides() -> void:
	var chev := _chev_mesh()
	var bar := _bar_mesh()
	var trail_mat := _guide_mat(0)
	var pulse_mat := _guide_mat(1)
	var steady_mat := _guide_mat(2)
	for wing in lessons:
		var l: Dictionary = lessons[wing]
		# the kiosk's beacon: an arrow down at it, a tick once it's done
		var k: Array = l.get("kiosk", [0, 0, 0])
		var root := Node3D.new()
		root.position = Vector3(float(k[0]), float(k[1]) + BEACON_Y, float(k[2]))
		add_child(root)
		var arrow := _mm(chev, [[Vector3.ZERO, Vector3.DOWN, Vector3.BACK, Vector2(0.9, 0.9), 0.0],
			[Vector3(0, 0.42, 0), Vector3.DOWN, Vector3.BACK, Vector2(0.9, 0.9), 0.0]], pulse_mat)
		var check := _mm(_check_mesh(), [[Vector3.ZERO, Vector3.UP, Vector3.BACK, Vector2(0.8, 0.8), 0.0]], steady_mat)
		root.add_child(arrow)
		root.add_child(check)
		_beacons[wing] = {"root": root, "arrow": arrow, "check": check}
		# the trail
		var tr: Array = l.get("trail", [])
		if not tr.is_empty():
			var items := []
			for c in tr:
				var a: Array = c
				items.append([Vector3(a[0], a[1], a[2]), Vector3(a[3], a[4], a[5]), Vector3(a[6], a[7], a[8]), Vector2(1.1, 0.9), float(a[9])])
			var mi := _mm(chev, items, trail_mat)
			mi.visible = false
			add_child(mi)
			_trails[wing] = mi
		# each step's marks
		var per := []
		for st in l.get("steps", []):
			var marks: Array = (st as Dictionary).get("marks", [])
			if marks.is_empty():
				per.append(null)
				continue
			var holder := Node3D.new()
			holder.visible = false
			var chevs := []
			var bars := []
			for mk in marks:
				var md: Dictionary = mk
				var pos := _v3(md["pos"])
				var dir := _v3(md["dir"])
				var n := _v3(md["n"])
				match String(md.get("kind", "bar")):
					"bar":   # act here: a bar across the floor, two chevrons running up to it
						bars.append([pos, dir, n, Vector2(6.0, 1.8), 0.0])
						chevs.append([pos - dir * 0.9, dir, n, Vector2(1.6, 1.2), 0.0])
						chevs.append([pos - dir * 1.7, dir, n, Vector2(1.6, 1.2), 0.0])
					"up":    # climb this: arrows up the face
						for j in 3:
							chevs.append([pos + Vector3.UP * (0.7 * j), Vector3.UP, n, Vector2(1.8, 1.3), 0.0])
					_:       # "side": run this wall
						chevs.append([pos, dir, n, Vector2(1.6, 1.4), 0.0])
			if not bars.is_empty():
				holder.add_child(_mm(bar, bars, pulse_mat))
			if not chevs.is_empty():
				holder.add_child(_mm(chev, chevs, pulse_mat))
			add_child(holder)
			per.append(holder)
		_marks[wing] = per


func _tick_guides(delta: float, p: Player, cam: Camera3D) -> void:
	_t += delta
	var done := Level.wings_done()
	for wing in _beacons:
		var b: Dictionary = _beacons[wing]
		var root: Node3D = b["root"]
		var l: Dictionary = lessons[wing]
		var open := bool(l.get("open", false))
		var is_done := done.has(wing)
		root.visible = active == "" and open
		(b["arrow"] as Node3D).visible = not is_done
		(b["check"] as Node3D).visible = is_done
		root.position.y = float((l.get("kiosk", [0, 0, 0]) as Array)[1]) + BEACON_Y + (0.0 if is_done else 0.18 * sin(_t * 3.0))
		var look := p.global_position - root.global_position
		root.rotation.y = atan2(look.x, look.z)
	for wing in _trails:
		(_trails[wing] as Node3D).visible = wing == active
	for wing in _marks:
		var per: Array = _marks[wing]
		for i in per.size():
			if per[i] != null:
				(per[i] as Node3D).visible = wing == active and i == _cur
	# the edge arrow: toward this step's mark, or the doorway while you're still in the hub
	_ptr_on = false
	var target := Vector3.INF
	if active != "" and lessons.has(active):
		var l: Dictionary = lessons[active]
		var steps: Array = l.get("steps", [])
		if _cur >= 0 and _cur < steps.size() and not ((steps[_cur] as Dictionary).get("marks", []) as Array).is_empty():
			target = _v3(((steps[_cur] as Dictionary)["marks"] as Array)[0]["pos"])
		elif l.has("door") and Vector2(p.global_position.x, p.global_position.z).length() < 15.5:
			target = _v3(l["door"])
	if target != Vector3.INF and cam:
		var vs := get_viewport().get_visible_rect().size
		var sp := cam.unproject_position(target)
		var behind := cam.is_position_behind(target)
		var margin := 70.0
		var inside := not behind and sp.x > margin and sp.x < vs.x - margin and sp.y > margin and sp.y < vs.y - margin
		if not inside:
			var c := vs * 0.5
			var d := sp - c
			if behind:
				d = -d
			if d.length() < 1.0:
				d = Vector2(0, 1)
			# onto the screen's edge, inset
			var half := c - Vector2(margin, margin)
			var k := minf(half.x / maxf(absf(d.x), 0.001), half.y / maxf(absf(d.y), 0.001))
			_ptr_at = c + d * k
			_ptr_ang = d.angle()
			_ptr_on = true
	_ptr.queue_redraw()


func _make_pointer() -> void:
	_ptr = Control.new()
	_ptr.set_anchors_preset(Control.PRESET_FULL_RECT)
	_ptr.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_card.add_child(_ptr)
	_ptr.draw.connect(func() -> void:
		if not _ptr_on:
			return
		var a := 0.6 + 0.4 * (0.5 + 0.5 * sin(_t * 6.0))
		var tf := Transform2D(_ptr_ang, _ptr_at)
		var pts := PackedVector2Array([Vector2(22, 0), Vector2(-14, -18), Vector2(-6, 0), Vector2(-14, 18)])
		var out := PackedVector2Array()
		for q in pts:
			out.append(tf * q)
		_ptr.draw_colored_polygon(out, Color(TEAL, a)))


# ---- Cadence talking (owner 2026-11-22: "on entry needs a breakdown so they know what to do and
# number the tutorials", then "make it like cadence talking to u") ---------------------------------
# Her lines type out on her channel: the channel keys up, a blip per syllable, her mark beside them.
# As you arrive she talks you through the place a line at a time (map "intro_lines"); the numbered
# lessons come up beside her when she gets to them. Nothing pauses: click / Enter moves her on (or
# finishes the line she's typing); looking at a kiosk and clicking starts it as ever. In a lesson
# she answers what you do: a clean vault, a wall-run, a fall.

const TYPE_CPS := 46.0       ## characters a second she "says"
var _face: Portrait
var _aside: Label
var _aside_t := -1.0
var _blip: AudioStreamPlayer
var _key: AudioStreamPlayer
var _typed := 0.0
var _rng := RandomNumberGenerator.new()

var _intro_i := -1           ## the intro line up (-1: not started or over)
var _intro_hold := 0.0       ## s the finished line has stayed up
var _brief: CanvasLayer
var _brief_box: PanelContainer
var _brief_list: VBoxContainer
var _brief_hiding := -1.0
var _brief_pending := true
var _brief_after := -1.0     ## s left up once she's done talking

var _said := {}              ## reactions already said in this lesson run
var _react_t := 0.0
var _last_fall := ""


func _tick_type(delta: float) -> void:
	var n := _card_text.get_total_character_count()
	if _card_box.visible and _card_text.visible_characters >= 0 and _card_text.visible_characters < n:
		var before := int(_typed)
		_typed += delta * TYPE_CPS
		var now := mini(int(_typed), n)
		for i in range(before, now):
			# a blip at each syllable-ish: every third letter, not on spaces or punctuation
			var ch := _card_text.text.substr(i, 1)
			if i % 3 == 0 and ch.strip_edges() != "" and ".,:;!?'".find(ch) < 0:
				_blip.pitch_scale = _rng.randf_range(0.86, 1.18)
				_blip.play()
		_card_text.visible_characters = now
		if now >= n:
			_card_text.visible_characters = -1
	if _aside_t >= 0.0:
		_aside_t += delta
		_aside.modulate.a = clampf((3.2 - _aside_t) / 0.6, 0.0, 1.0)
		if _aside_t > 3.2:
			_aside_t = -1.0
			_aside.visible = false
	_react_t = maxf(_react_t - delta, 0.0)


func _typing() -> bool:
	return _card_box.visible and _card_text.visible_characters >= 0 and _card_text.visible_characters < _card_text.get_total_character_count()


## A word from her under the line that's up (a reaction): it keys the channel, two blips.
func _say_aside(text: String) -> void:
	if not _card_box.visible:
		_put_card(text, "", _lesson_tag(active) if active != "" else "", false)
		return
	_aside.text = text
	_aside.visible = true
	_aside.modulate.a = 1.0
	_aside_t = 0.0
	_face.speak("dispatch")
	_key.play()
	for i in 2:
		get_tree().create_timer(0.06 + i * 0.09).timeout.connect(func() -> void:
			_blip.pitch_scale = _rng.randf_range(0.9, 1.15)
			_blip.play())


const REACT := {
	"vault": ["Nice.", "Over you go."],
	"climb": ["Up you go.", "Good climb."],
	"slide": ["Stay low.", "Nice slide."],
	"long jump": ["That's it. Slide, then jump.", "There you go."],
	"wall": ["You're on the wall. Keep holding forward.", "Stay on it."],
	"perfect": ["Right on time.", "Good timing."],
	"pop": ["You popped out. Nice.", "There you go."],
	"fall": ["Try again.", "Not quite. Go again.", "Close. Again.", "Shake it off. Go again."],
}


func _react(kind: String) -> void:
	if active == "" or final_on or _react_t > 0.0:
		return
	if kind != "fall" and _said.has(kind):
		return
	_said[kind] = true
	var opts: Array = REACT[kind]
	var line := String(opts[_rng.randi_range(0, opts.size() - 1)])
	if kind == "fall":
		while opts.size() > 1 and line == _last_fall:
			line = String(opts[_rng.randi_range(0, opts.size() - 1)])
		_last_fall = line
	_react_t = 2.5
	_say_aside(line)


func _hook_player() -> void:
	var pl := level.player
	if pl == null:
		return
	pl.mantle_started.connect(func(vault: bool, _h: float) -> void: _react("vault" if vault else "climb"))
	pl.slide_started.connect(func() -> void:
		if active == "legs" and _cur >= 3:
			_react("slide"))
	pl.wall_started.connect(func(side: int) -> void:
		if side != 0 and active == "walls":
			_react("wall"))
	pl.tech.connect(func(n: String) -> void:
		if n.contains("long jump"):
			_react("long jump")
		elif n.contains("perfect shift"):
			_react("perfect")
		elif n.contains("pop"):
			_react("pop"))
	pl.died.connect(func(_r: String) -> void: _react("fall"))


# ---- her talk-through, and the numbered lessons beside it

func _make_brief() -> void:
	_rng.randomize()
	_hook_player()
	_brief = CanvasLayer.new()
	_brief.layer = 21
	add_child(_brief)
	_brief_box = PanelContainer.new()
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.03, 0.035, 0.045, 0.86)
	sb.border_color = TEAL
	sb.border_width_left = 3
	sb.content_margin_left = 22
	sb.content_margin_right = 22
	sb.content_margin_top = 14
	sb.content_margin_bottom = 16
	_brief_box.add_theme_stylebox_override("panel", sb)
	_brief_box.anchor_left = 0.5
	_brief_box.anchor_right = 0.5
	_brief_box.anchor_top = 0.0
	_brief_box.anchor_bottom = 0.0
	_brief_box.grow_horizontal = Control.GROW_DIRECTION_BOTH
	_brief_box.offset_top = 260
	_brief_box.custom_minimum_size = Vector2(520, 0)
	_brief_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_brief.add_child(_brief_box)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 4)
	_brief_box.add_child(v)
	v.add_child(_brief_label("LESSONS", Fonts.ui(700), 13, TEAL))
	_brief_list = VBoxContainer.new()
	_brief_list.add_theme_constant_override("separation", 2)
	v.add_child(_brief_list)
	_brief_box.visible = false


func _brief_label(text: String, font: Font, size: int, col: Color, wrap := false) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_override("font", font)
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", col)
	if wrap:
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	return l


func _brief_fill() -> void:
	for c in _brief_list.get_children():
		c.queue_free()
	var done := Level.wings_done()
	var rows := []
	for wing in lessons:
		var l: Dictionary = lessons[wing]
		if bool(l.get("open", false)):
			rows.append([int(l.get("num", 99)), wing, l])
	rows.sort_custom(func(a: Array, b: Array) -> bool: return int(a[0]) < int(b[0]))
	for r in rows:
		var l: Dictionary = r[2]
		var h := HBoxContainer.new()
		h.add_theme_constant_override("separation", 12)
		var num := _brief_label(str(r[0]), Fonts.mono(700), 17, TEAL)
		num.custom_minimum_size.x = 22
		h.add_child(num)
		var nm := _brief_label(String(l.get("title", r[1])), Fonts.ui(700), 17, Color.WHITE)
		nm.custom_minimum_size.x = 140
		h.add_child(nm)
		var what := _brief_label(String(l.get("short", "")), Fonts.ui(500), 16, Color(1, 1, 1, 0.72))
		what.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		h.add_child(what)
		h.add_child(_brief_label("DONE" if done.has(String(r[1])) else "", Fonts.ui(700), 12, TEAL))
		_brief_list.add_child(h)


func _intro_line(i: int) -> void:
	_intro_i = i
	_intro_hold = 0.0
	if i >= intro.size():
		_intro_i = -1
		_card_sticky = false
		_card_t = maxf(_card_t, CARD_SECS - 3.0)   # (the last line lingers a moment, then goes)
		_brief_after = 8.0
		return
	var ln: Dictionary = intro[i]
	_put_card(String(ln.get("text", "")), "", "", true)
	if bool(ln.get("list", false)) and not _brief_box.visible:
		_brief_fill()
		_brief_box.visible = true
		_brief_box.modulate.a = 0.0
		_brief_hiding = -1.0


func _tick_brief(_p: Player) -> void:
	var dt := get_process_delta_time()
	if _brief_pending:
		var ld := get_node_or_null(^"/root/Loading")
		var loading := ld != null and bool(ld.call("is_up"))
		if not get_tree().paused and not loading and active == "" and not final_on:
			_brief_pending = false
			if not intro.is_empty():
				_intro_line(0)
	if _intro_i >= 0 and not get_tree().paused and not _typing():
		_intro_hold += dt
		var ln := String((intro[_intro_i] as Dictionary).get("text", ""))
		if _intro_hold > 1.4 + ln.length() / 30.0:
			_intro_line(_intro_i + 1)
	if not _brief_box.visible:
		return
	if _brief_after >= 0.0:
		_brief_after -= dt
		if _brief_after < 0.0:
			_brief_close()
	if _brief_hiding >= 0.0:
		_brief_hiding += dt
		_brief_box.modulate.a = clampf(1.0 - _brief_hiding / 0.25, 0.0, 1.0)
		if _brief_hiding > 0.25:
			_brief_box.visible = false
		return
	_brief_box.modulate.a = minf(_brief_box.modulate.a + dt * 4.0, 1.0)


## Click / Enter while she's talking you in: finish her line, or on to the next.
func _intro_advance() -> void:
	if _typing():
		_card_text.visible_characters = -1
	else:
		_intro_line(_intro_i + 1)


func _brief_close() -> void:
	if _brief_box.visible and _brief_hiding < 0.0:
		_brief_hiding = 0.0
	_brief_after = -1.0
