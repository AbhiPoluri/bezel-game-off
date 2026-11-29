class_name ReplayView
extends Node3D
## Replays of runs (owner 2026-11-22: "a replay of the race after each round in a 3rd person cam of
## both to watch the paths each took"; default chase cam, you pick whom it follows): ghosts played
## together on the run clock in the city they ran, each leaving a coloured trail of its line.
## Cameras: chase (behind the followed runner; the default), wide (both in frame), overhead (both
## whole lines from above). The world shows the followed runner's gear. Keys: Tab switches the
## runner, C the camera, Space pauses, Left/Right skip 5 s, 1-4 the speed, Esc leaves (closed).
## Used after a 1v1 round and from the results screen (your best and the board's #1).
## After a 1v1 round (camera_only: owner 2026-11-22, "the only thing people get control of in replay
## phase should be camera controls; other replay can have everything") it plays through at 1x for
## both players and ends by itself (closed, a beat after the last finish): only Tab and C work.

signal closed

const SPEEDS := [0.5, 1.0, 2.0, 4.0]
const CAMS := ["Chase", "Wide", "Overhead"]
const TRAIL_W := 0.14

var level: Level
## [{name, ghost (GhostCodec dict), color}]
var runners: Array = []
static var showing := 0  ## replays open now: the menu doesn't take a freed mouse for a pause then
var _counted := false
var camera_only := false  ## the 1v1 replay: the camera's yours, the clock isn't
## Each runner in the colour of the gear it's in, its line too (owner 2026-11-23: "in a replay change
## player ghost color to their gear unless ur in 1v1"); off in 1v1, where the colours say who's who.
var by_gear := true
var follow := 0
var cam_mode := 0
## Turning the camera yourself (owner 2026-11-22: "cant rotate manually"): drag (or the right
## stick) swings it round the runner, the wheel zooms; C (a new camera) puts it back.
var orbit := 0.0  ## rad round the runner, on top of the camera's own angle
var tilt := 0.0  ## higher (+) or lower (-)
var zoom := 1.0
var _dragging := false
var speed_i := 1
var paused := false
var t := 0.0  ## run ticks
var _end := 1.0
var _figs: Array[GhostRunner] = []
var _trails: Array[MeshInstance3D] = []
var _wide_trails: Array[MeshInstance3D] = []  ## the same lines, thick, for the overhead camera
var _cam: Camera3D
var _hud: CanvasLayer
var _ui: Control
var _gear := -1
var _bounds := AABB()
var _restore := {}
var _last_t := 0.0
var _last_view := Vector2i(-1, -1)  ## (follow, cam_mode) last frame
var _quick := 0.0  ## s left of a fast glide (a new runner or camera)


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	var p := level.player
	_restore = {"manual": p.manual, "visible": p.visible, "hud": level.hud.visible if level.hud else false,
		"vm": level.viewmodel.visible if level.viewmodel else false, "mouse": Input.mouse_mode, "timing": level._timing,
		"running": level.running}
	p.manual = true
	p.visible = false
	p.velocity = Vector3.ZERO
	if level.hud:
		level.hud.visible = false
	if level.viewmodel:
		level.viewmodel.visible = false
	level._timing = false
	showing += 1
	_counted = true
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	var first := true
	for i in runners.size():
		var r: Dictionary = runners[i]
		var g: Dictionary = r["ghost"]
		_end = maxf(_end, float(g.get("ticks", 0)))
		var fig := GhostRunner.new()
		fig.tint = r.get("color", Color.WHITE)
		fig.tag_line = i
		level.add_child(fig)
		fig.set_tag(String(r.get("name", "")))
		if String(r.get("name", "")) == "You":
			fig.set_cosmetics({"glove": Cosmetics.equipped.get("glove", ""), "hat": Cosmetics.equipped.get("hat", "")})
		# (in a replay the runner always shows: a ghost's near-camera fade is for first person)
		var gm: ShaderMaterial = fig.get("_mat")
		if gm:
			gm.set_shader_parameter("near_fade", 0.0)
			gm.set_shader_parameter("far_fade", 0.01)
			gm.set_shader_parameter("alpha", 0.8)
		_figs.append(fig)
		if by_gear:
			fig.tint = Tuning.band_color(GhostCodec.gear_of(int((g.get("state", PackedByteArray()) as PackedByteArray)[0]))) \
					if not (g.get("state", PackedByteArray()) as PackedByteArray).is_empty() else fig.tint
		var tr := _trail(g, fig.tint, TRAIL_W)
		_trail_style(tr, r)
		level.add_child(tr)
		_trails.append(tr)
		var wt := _trail(g, fig.tint, 1.1)
		_trail_style(wt, r)
		wt.visible = false
		level.add_child(wt)
		_wide_trails.append(wt)
		for q in (g.get("pos", PackedVector3Array()) as PackedVector3Array):
			if first:
				_bounds = AABB(q, Vector3.ZERO)
				first = false
			else:
				_bounds = _bounds.expand(q)
	_cam = Camera3D.new()
	_cam.fov = 70.0
	_cam.far = 2000.0
	level.add_child(_cam)
	_cam.make_current()
	_build_ui()
	_place_cam(1.0)


## A ribbon along the ghost's line, a hair above where it ran; the shader shows it up to the clock.
## Your own line ("You") in your trail (scripts/cosmetics), if you've one on.
func _trail_style(tr: MeshInstance3D, r: Dictionary) -> void:
	var tl: Dictionary = Cosmetics.trail()
	var mat := tr.material_override as ShaderMaterial
	if mat == null or tl.is_empty() or String(r.get("name", "")) != "You":
		return
	mat.set_shader_parameter("style", int(tl["style"]))
	mat.set_shader_parameter("col_a", tl["a"])
	mat.set_shader_parameter("col_b", tl["b"])


func _trail(g: Dictionary, c: Color, width: float) -> MeshInstance3D:
	var pos: PackedVector3Array = g.get("pos", PackedVector3Array())
	var st: PackedByteArray = g.get("state", PackedByteArray())
	var step := int(g.get("step", GhostCodec.STEP))
	var cols := PackedColorArray()  # (each stretch in its gear's colour, or the runner's colour)
	var v := PackedVector3Array()
	var uv := PackedVector2Array()
	var idx := PackedInt32Array()
	for i in pos.size():
		var a := pos[maxi(i - 1, 0)]
		var b := pos[mini(i + 1, pos.size() - 1)]
		var d := Vector3(b.x - a.x, 0, b.z - a.z)
		var side := Vector3.RIGHT if d.length() < 0.001 else d.normalized().cross(Vector3.UP) * width
		var p := pos[i] + Vector3.UP * 0.06
		v.append(p - side)
		v.append(p + side)
		var vc := Tuning.band_color(GhostCodec.gear_of(int(st[i]))) if by_gear and i < st.size() else c
		cols.append(vc.srgb_to_linear())
		cols.append(vc.srgb_to_linear())
		var tk := float(i * step)
		uv.append(Vector2(tk, 0))
		uv.append(Vector2(tk, 1))
		if i > 0 and pos[i].distance_to(pos[i - 1]) < 8.0:  # (a respawn jump: no ribbon across it)
			var o := (i - 1) * 2
			idx.append_array(PackedInt32Array([o, o + 1, o + 2, o + 1, o + 3, o + 2]))
	var mi := MeshInstance3D.new()
	if idx.is_empty():
		return mi
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = v
	arr[Mesh.ARRAY_TEX_UV] = uv
	arr[Mesh.ARRAY_COLOR] = cols
	arr[Mesh.ARRAY_INDEX] = idx
	var m := ArrayMesh.new()
	m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	mi.mesh = m
	var sh := Shader.new()
	sh.code = """shader_type spatial;
render_mode unshaded, cull_disabled, shadows_disabled;
uniform vec4 col : source_color = vec4(1.0);
uniform float now = 0.0;
// a trail cosmetic (scripts/cosmetics; your own line): 0 the gear colours, 1 ember, 2 dash, 3 ribbon, 4 pixel
uniform int style = 0;
uniform vec4 col_a : source_color = vec4(1.0);
uniform vec4 col_b : source_color = vec4(1.0);
void fragment() {
	if (UV.x > now) { discard; }
	float age = clamp((now - UV.x) / 1200.0, 0.0, 1.0);
	vec3 c = COLOR.rgb;
	float a = mix(0.95, 0.55, age);
	float head = 1.0 - clamp((now - UV.x) / 240.0, 0.0, 1.0);  // the last two seconds
	if (style == 1) {  // ember: hot at the head, cooling back along the line
		c = mix(col_b.rgb, col_a.rgb, head) * (1.0 + 1.2 * head);
	} else if (style == 2) {  // dash: road marking
		if (fract(UV.x / 36.0) > 0.62) { discard; }
		c = mix(col_b.rgb, col_a.rgb, 0.5 + 0.5 * head) * 1.3;
	} else if (style == 3) {  // ribbon: white edges, a coloured core, a slow twist
		float across = abs(UV.y - 0.5) * 2.0;
		float tw = 0.55 + 0.25 * sin(UV.x * 0.02);
		c = across > tw ? col_a.rgb : col_b.rgb;
	} else if (style == 4) {  // pixel: square blocks at a beat, fading back
		if (fract(UV.x / 24.0) > 0.5) { discard; }
		c = mix(col_b.rgb, col_a.rgb, step(0.5, fract(UV.x / 48.0)));
		a *= mix(0.5, 1.0, 1.0 - age);
	}
	ALBEDO = c;
	ALPHA = a;
}"""
	var mat := ShaderMaterial.new()
	mat.shader = sh
	mat.set_shader_parameter("col", c)
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi


func _process(dt: float) -> void:
	if not paused:
		t = minf(t + dt * 120.0 * float(SPEEDS[speed_i]), _end + 120.0)
	if camera_only and t >= _end + 120.0:
		close()  # (the 1v1 replay ends on its own, a second after the last finish)
		return
	for i in runners.size():
		var g: Dictionary = runners[i]["ghost"]
		_figs[i].want_visible = true
		var gs := GhostCodec.sample(g, minf(t, float(g.get("ticks", 0))))
		if by_gear and not gs.is_empty():
			_figs[i].set_tint(Tuning.band_color(GhostCodec.gear_of(int(gs["state"]))))
		_figs[i].show_at(gs, _cam, dt)
		for tr in [_trails[i], _wide_trails[i]]:
			if (tr as MeshInstance3D).material_override:
				((tr as MeshInstance3D).material_override as ShaderMaterial).set_shader_parameter("now", t)
		_trails[i].visible = cam_mode != 2
		_wide_trails[i].visible = cam_mode == 2
	# the world in the followed runner's gear
	var s := _sample(follow)
	if not s.is_empty():
		var gear := GhostCodec.gear_of(int(s["state"]))
		if gear != _gear:
			_gear = gear
			Dims.reset(gear)
	# a skip (the clock jumped) cuts straight there; a new runner or camera glides over quickly
	var view := Vector2i(follow, cam_mode)
	if view != _last_view:
		_quick = 0.5
		_last_view = view
	_quick = maxf(_quick - dt, 0.0)
	var sx := Input.get_joy_axis(0, JOY_AXIS_RIGHT_X)
	var sy := Input.get_joy_axis(0, JOY_AXIS_RIGHT_Y)
	var turning := _dragging
	if absf(sx) > 0.2 or absf(sy) > 0.2:
		orbit -= sx * dt * 2.6
		tilt = clampf(tilt + sy * dt * 1.6, -0.6, 1.2)
		turning = true
	var k := 1.0 - exp(-dt * (20.0 if turning else 14.0 if _quick > 0.0 else 6.0))
	if absf(t - _last_t) > 240.0:
		k = 1.0
	_last_t = t
	_place_cam(k)
	_ui.queue_redraw()


func _sample(i: int) -> Dictionary:
	if i < 0 or i >= runners.size():
		return {}
	var g: Dictionary = runners[i]["ghost"]
	return GhostCodec.sample(g, minf(t, float(g.get("ticks", 0))))


func _place_cam(k: float) -> void:
	var s := _sample(follow)
	if s.is_empty():
		return
	var p: Vector3 = s["pos"]
	var yaw: float = s["yaw"]
	var want := Transform3D()
	match cam_mode:
		0:  # chase: behind and above the followed runner; if a wall's there, higher, then right above
			var fwd := Vector3(-sin(yaw + orbit), 0, -cos(yaw + orbit))
			var aim := p + Vector3.UP * 1.3
			var best := aim + Vector3.UP * 2.0
			var best_f := -1.0
			var up := tilt * 4.0
			for off in [Vector3(0, 2.4 + up, 0) - fwd * 5.5 * zoom, Vector3(0, 4.5 + up, 0) - fwd * 3.5 * zoom, Vector3(0, 6.5 + up, 0) - fwd * 1.0]:
				var f := _clear(aim, aim + off)
				if f > best_f:
					best_f = f
					best = aim + off * maxf(f - 0.03, 0.12)
				if f >= 0.85:
					break
			want = Transform3D(Basis.IDENTITY, best).looking_at(aim, Vector3.UP)
		1:  # wide: both in frame
			var o := _sample(1 - follow) if runners.size() > 1 else s
			var q: Vector3 = o.get("pos", p)
			var mid := (p + q) * 0.5 + Vector3.UP * 1.0
			var sep := p.distance_to(q)
			var fwd := Vector3(-sin(yaw + orbit), 0, -cos(yaw + orbit))
			var at := mid - fwd * (8.0 + sep * 0.6) * zoom + Vector3.UP * (5.0 + sep * 0.45 + tilt * 8.0) * zoom
			want = Transform3D(Basis.IDENTITY, at).looking_at(mid, Vector3.UP)
		_:  # overhead: straight down on both whole lines, framed to fit
			var c := _bounds.get_center()
			var half := maxf(_bounds.size.x * 0.5 / (_cam.get_viewport().get_visible_rect().size.aspect() if _cam.get_viewport() else 1.78), _bounds.size.z * 0.5)
			var h := half / tan(deg_to_rad(_cam.fov * 0.5)) * 1.15 + 20.0
			var at := Vector3(c.x, _bounds.end.y + h * zoom, c.z)
			want = Transform3D(Basis.IDENTITY, at).looking_at(Vector3(c.x, _bounds.position.y, c.z), Vector3.FORWARD.rotated(Vector3.UP, orbit))
	_cam.global_transform = _cam.global_transform.interpolate_with(want, clampf(k, 0.0, 1.0))


## How far (0..1) a camera-sized ball gets from `from` toward `to` before it meets the shown world.
func _clear(from: Vector3, to: Vector3) -> float:
	var q := PhysicsShapeQueryParameters3D.new()
	var ball := SphereShape3D.new()
	ball.radius = 0.35
	q.shape = ball
	q.transform = Transform3D(Basis.IDENTITY, from)
	q.motion = to - from
	q.collision_mask = Dims.mask_for(maxi(_gear, 0))  # (the shown gear's pieces, and the common ones)
	var frac := get_world_3d().direct_space_state.cast_motion(q)
	return frac[0] if frac.size() == 2 else 1.0


func _input(e: InputEvent) -> void:
	if not (e is InputEventKey and e.pressed and not e.echo):
		return
	var k := (e as InputEventKey).physical_keycode
	if camera_only and not (k in [KEY_TAB, KEY_E, KEY_Q, KEY_C]):
		if k == KEY_ESCAPE:
			get_viewport().set_input_as_handled()  # (no leaving early: the round's replay runs out)
		return
	match k:
		KEY_TAB, KEY_E, KEY_Q:
			follow = (follow + 1) % maxi(runners.size(), 1)
		KEY_C:
			cam_mode = (cam_mode + 1) % CAMS.size()
			orbit = 0.0
			tilt = 0.0
			zoom = 1.0
		KEY_SPACE, KEY_P:
			paused = not paused
		KEY_LEFT, KEY_A:
			t = maxf(t - 600.0, 0.0)
		KEY_RIGHT, KEY_D:
			t = minf(t + 600.0, _end)
		KEY_1, KEY_2, KEY_3, KEY_4:
			speed_i = k - KEY_1
		KEY_R, KEY_HOME:
			t = 0.0
		KEY_ESCAPE:
			close()
		_:
			return
	get_viewport().set_input_as_handled()


func _uncount() -> void:
	if _counted:
		_counted = false
		showing = maxi(showing - 1, 0)


func _exit_tree() -> void:
	_uncount()  # (gone with its scene, never closed)


func close() -> void:
	var p := level.player
	p.manual = _restore["manual"]
	p.visible = _restore["visible"]
	if level.hud:
		level.hud.visible = _restore["hud"]
	if level.viewmodel:
		level.viewmodel.visible = _restore["vm"]
	level._timing = _restore["timing"]
	Dims.reset(0)
	p.camera.make_current()
	for n in _figs + _trails + _wide_trails:
		n.queue_free()
	_cam.queue_free()
	_hud.queue_free()
	Input.mouse_mode = _restore["mouse"]
	_uncount()
	closed.emit()
	queue_free()


# ---- the overlay: who's who and their clocks, the scrub bar, the keys ------------------------------

func _build_ui() -> void:
	_hud = CanvasLayer.new()
	_hud.layer = 30
	add_child(_hud)
	_ui = Control.new()
	_ui.set_anchors_preset(Control.PRESET_FULL_RECT)
	_ui.mouse_filter = Control.MOUSE_FILTER_STOP
	_hud.add_child(_ui)
	_ui.draw.connect(_draw_ui)
	_ui.gui_input.connect(func(e: InputEvent):
		if e is InputEventMouseButton:
			var mb := e as InputEventMouseButton
			if mb.button_index in [MOUSE_BUTTON_LEFT, MOUSE_BUTTON_RIGHT]:
				_dragging = mb.pressed
				# (a click on the scrub bar jumps there instead)
				var bar := _bar_rect()
				if mb.pressed and mb.button_index == MOUSE_BUTTON_LEFT and not camera_only and bar.grow(10.0).has_point(mb.position):
					t = clampf((mb.position.x - bar.position.x) / bar.size.x, 0.0, 1.0) * _end
					_dragging = false
			elif mb.pressed and mb.button_index == MOUSE_BUTTON_WHEEL_UP:
				zoom = clampf(zoom * 0.9, 0.45, 2.5)
			elif mb.pressed and mb.button_index == MOUSE_BUTTON_WHEEL_DOWN:
				zoom = clampf(zoom * 1.1, 0.45, 2.5)
		elif e is InputEventMouseMotion and _dragging:
			var rel := (e as InputEventMouseMotion).relative
			orbit -= rel.x * 0.008
			tilt = clampf(tilt + rel.y * 0.005, -0.6, 1.2))


func _bar_rect() -> Rect2:
	var vs := _ui.size
	return Rect2(Vector2(vs.x * 0.2, vs.y - 74.0), Vector2(vs.x * 0.6, 4.0))


func _draw_ui() -> void:
	var vs := _ui.size
	var f := Fonts.ui(700)
	var fm := Fonts.mono(500)
	_ui.draw_string(Fonts.mono(500), Vector2(48, 44), "REPLAY · %s CAM · %sx%s" % [String(CAMS[cam_mode]).to_upper(), str(SPEEDS[speed_i]), "  (PAUSED)" if paused else ""],
		HORIZONTAL_ALIGNMENT_LEFT, -1, 11, Color(1, 1, 1, 0.7))
	for i in runners.size():
		var r: Dictionary = runners[i]
		var g: Dictionary = r["ghost"]
		var y := 76.0 + 30.0 * i
		var c: Color = _figs[i].tint if by_gear else r.get("color", Color.WHITE)
		var done := t >= float(g.get("ticks", 0))
		_ui.draw_rect(Rect2(48, y - 14, 4, 18), c)
		var nm := String(r.get("name", ""))
		_ui.draw_string(f, Vector2(62, y), nm, HORIZONTAL_ALIGNMENT_LEFT, -1, 17, Color.WHITE if i == follow else Color(1, 1, 1, 0.6))
		var clock := RunStats.fmt(int(minf(t, float(g.get("ticks", 0)))))
		var w := f.get_string_size(nm, HORIZONTAL_ALIGNMENT_LEFT, -1, 17).x
		_ui.draw_string(fm, Vector2(62 + w + 14, y), clock + ("  FINISHED" if done else ""), HORIZONTAL_ALIGNMENT_LEFT, -1, 13, c if done else Color(1, 1, 1, 0.75))
		if i == follow:
			_ui.draw_string(fm, Vector2(30, y), "▸", HORIZONTAL_ALIGNMENT_LEFT, -1, 13, Color.WHITE)
	var bar := _bar_rect()
	_ui.draw_rect(bar, Color(1, 1, 1, 0.18))
	_ui.draw_rect(Rect2(bar.position, Vector2(bar.size.x * clampf(t / _end, 0.0, 1.0), bar.size.y)), Color.WHITE)
	for i in runners.size():
		var g: Dictionary = runners[i]["ghost"]
		var fx := bar.position.x + bar.size.x * clampf(float(g.get("ticks", 0)) / _end, 0.0, 1.0)
		_ui.draw_rect(Rect2(fx - 1, bar.position.y - 6, 2, 16), runners[i].get("color", Color.WHITE))
	var keys := "Drag · turn   Scroll · zoom   Tab · follow the other   C · camera" if camera_only else \
		"Drag · turn   Scroll · zoom   Tab · follow   C · camera   Space · pause   ← → · 5 s   1–4 · speed   R · restart   Esc · back"
	var kw := fm.get_string_size(keys, HORIZONTAL_ALIGNMENT_LEFT, -1, 11).x
	_ui.draw_string(fm, Vector2((vs.x - kw) * 0.5, vs.y - 40.0), keys, HORIZONTAL_ALIGNMENT_LEFT, -1, 11, Color(1, 1, 1, 0.65))
