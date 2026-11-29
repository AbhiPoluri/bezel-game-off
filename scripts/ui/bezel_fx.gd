class_name BezelFx
extends Control
## The bezel overlay behind the menus' text (owner 2026-11-26, the flood / dive / pause mockups:
## "everything comes out of the bezel ring or goes back into it; the colour is the meaning of the
## choice; the ring's glass is a window onto the world; going back drains the colour"). One full-screen
## shader (shaders/bezel_fx.gdshader) draws the field, the flood, the ring and the glass; a second
## layer draws the ring's marks (minute ticks, a notch per level, the glass's coloured edge) and the
## screen-edge flash. The menu (scripts/ui/menu.gd) and the dive (scripts/ui/bezel_dive.gd) set the
## fields below every frame of a transition; a pick's flood runs here on its own clock.
## Canvas units throughout (the 1280x720 base, expanded).

const INK := Color("#0a0c10")

var centre := Vector2(640, 360)
var r_out := 300.0
var r_in := 255.0
var field := Color(0, 0, 0, 0)
var flood_col := Color(0, 0, 0, 0)
var flood_c := Vector2.ZERO
var flood_r := 0.0
var ring_col := INK
var segs: Array = []         ## Colors, one per segment (at most 8); empty: the plain ring
var seg_start := 180.0       ## where segment 0 starts (degrees, 0 right, clockwise)
var seg_gap := 1.6
var seg_mix := 0.0           ## 0: ring_col, 1: the segments
var glass := Color(0, 0, 0, 0)
var ticks_a := 0.0           ## the minute ticks round the outside (ink)
var notch_n := 0             ## one notch per level round the rim; the pick's at the top, long, in its colour
var notch_pick := 0
var notch_col := Color.WHITE
var notch_a := 0.0
var accent := Color(0, 0, 0, 0)  ## a thin line round the glass's edge
var dots: Array = []         ## [angle (degrees, 0 right, clockwise), Color]: a dot on the ring each (a lobby's players)
var sweep := false           ## a slow lit arc going round the ring (1v1: searching)
var sweep_col := Color.WHITE
var win := Rect2()           ## a window cut in the field onto the world (Settings' live window)
var rim_w := 0.0             ## the screen-edge flash (canvas px)
var rim_col := Color.WHITE

var _rect: ColorRect
var _mat: ShaderMaterial
var _deco: Control
var _fl_t := -1.0
var _fl_len := 0.65


func _init() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	process_mode = Node.PROCESS_MODE_ALWAYS
	_rect = ColorRect.new()
	_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_mat = ShaderMaterial.new()
	_mat.shader = preload("res://shaders/bezel_fx.gdshader")
	_rect.material = _mat
	add_child(_rect)
	_deco = Control.new()
	_deco.set_anchors_preset(Control.PRESET_FULL_RECT)
	_deco.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_deco.draw.connect(_draw_deco)
	add_child(_deco)


## The farthest a circle from `c` has to grow to cover the screen.
func cover_r(c: Vector2) -> float:
	var s := _sz()
	var r := 0.0
	for k in [Vector2.ZERO, Vector2(s.x, 0), Vector2(0, s.y), s]:
		r = maxf(r, c.distance_to(k))
	return r + 4.0


## A new colour floods out of `from` over the field (a pick on Levels). A flood still going lands
## first, so the field is always one colour under the new one.
func flood(col: Color, from: Vector2, dur := 0.65) -> void:
	if _fl_t >= 0.0:
		field = flood_col
	flood_col = col
	flood_c = from
	_fl_len = dur
	_fl_t = 0.0
	flood_r = 0.0
	if Menu.instant:
		land_flood()


func flooding() -> bool:
	return _fl_t >= 0.0


func land_flood() -> void:
	if _fl_t >= 0.0:
		field = flood_col
	_fl_t = -1.0
	flood_r = 0.0


## Put the flood at `t` seconds in (captures).
func seek_flood(t: float) -> void:
	if _fl_t < 0.0:
		return
	_fl_t = t
	_flood_step(0.0)


func _flood_step(dt: float) -> void:
	if _fl_t < 0.0:
		return
	_fl_t += dt
	var k := clampf(_fl_t / _fl_len, 0.0, 1.0)
	flood_r = io(k) * cover_r(flood_c)
	if k >= 1.0:
		land_flood()


func _process(dt: float) -> void:
	if not visible:
		return
	_flood_step(dt)
	apply()


## Push the fields to the shader and redraw the marks.
func apply() -> void:
	_mat.set_shader_parameter("size", _sz())
	_mat.set_shader_parameter("centre", centre)
	_mat.set_shader_parameter("r_out", r_out)
	_mat.set_shader_parameter("r_in", r_in)
	_mat.set_shader_parameter("field", field)
	_mat.set_shader_parameter("flood_col", flood_col)
	_mat.set_shader_parameter("flood_c", flood_c)
	_mat.set_shader_parameter("flood_r", flood_r)
	_mat.set_shader_parameter("ring_col", ring_col)
	var cols := PackedColorArray()
	for i in 8:
		cols.append(segs[i] if i < segs.size() else Color(0, 0, 0, 0))
	_mat.set_shader_parameter("seg_cols", cols)
	_mat.set_shader_parameter("seg_n", mini(segs.size(), 8))
	_mat.set_shader_parameter("seg_start", seg_start)
	_mat.set_shader_parameter("seg_gap", seg_gap)
	_mat.set_shader_parameter("seg_mix", seg_mix)
	_mat.set_shader_parameter("glass", glass)
	_mat.set_shader_parameter("win", Vector4(win.position.x, win.position.y, win.size.x, win.size.y))
	_deco.queue_redraw()


func _draw_deco() -> void:
	var c := centre
	var w := r_out - r_in
	if ticks_a > 0.01:
		for m in 120:
			var big := m % 5 == 0
			var dir := Vector2.from_angle(deg_to_rad(3.0 * m))
			var a := r_out + 5.0
			var b := r_out + (15.0 if big else 9.0)
			_deco.draw_line(c + dir * a, c + dir * b, Color(INK, (0.6 if big else 0.35) * ticks_a), 1.8 if big else 1.0, true)
	if notch_a > 0.01 and notch_n > 0:
		var n := mini(notch_n, 60)
		for i in n:
			var on := i == notch_pick
			var dir := Vector2.from_angle(deg_to_rad(-90.0 + (i - notch_pick) * 360.0 / n))
			var a := r_in + w * 0.14
			var b := r_out - w * 0.14
			_deco.draw_line(c + dir * a, c + dir * b, Color(notch_col, notch_a) if on else Color(1, 1, 1, 0.3 * notch_a), 8.0 if on else 2.5, true)
	if accent.a > 0.01:
		_deco.draw_arc(c, r_in - 4.0, 0.0, TAU, 180, accent, 2.5, true)
	var mid := r_in + w * 0.5
	if sweep:
		# (one turn every 2.4 s, from the clock: a rebuild doesn't restart it; a fading tail behind)
		var a0 := fmod(Time.get_ticks_msec() / 2400.0, 1.0) * TAU
		for k in 16:
			var a := a0 - k * 0.045
			_deco.draw_arc(c, mid, a - 0.047, a, 4, Color(sweep_col, 0.9 * (1.0 - k / 16.0)), w * 0.3, true)
	for d in dots:
		var dp := c + Vector2.from_angle(deg_to_rad(float(d[0]))) * mid
		_deco.draw_circle(dp, w * 0.2 + 2.0, INK)
		_deco.draw_circle(dp, w * 0.2, d[1])
	if rim_w > 0.2:
		var s := _sz()
		_deco.draw_rect(Rect2(Vector2.ZERO, Vector2(s.x, rim_w)), rim_col)
		_deco.draw_rect(Rect2(0, s.y - rim_w, s.x, rim_w), rim_col)
		_deco.draw_rect(Rect2(0, 0, rim_w, s.y), rim_col)
		_deco.draw_rect(Rect2(s.x - rim_w, 0, rim_w, s.y), rim_col)


func _sz() -> Vector2:
	return get_viewport_rect().size if is_inside_tree() else size


## Ease in-out (cubic) and ease out (cubic), as the mockups.
static func io(x: float) -> float:
	x = clampf(x, 0.0, 1.0)
	return 4.0 * x * x * x if x < 0.5 else 1.0 - pow(-2.0 * x + 2.0, 3.0) / 2.0


static func oc(x: float) -> float:
	x = clampf(x, 0.0, 1.0)
	return 1.0 - pow(1.0 - x, 3.0)


## How far `t` is through a part starting at `a` lasting `d` (0..1).
static func seg(t: float, a: float, d: float) -> float:
	return clampf((t - a) / d, 0.0, 1.0)
