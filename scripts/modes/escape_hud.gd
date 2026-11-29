extends Control
## Escape's HUD (mockup: qa/out/mockups/escape.html, option 2A), on the game's HUD layer:
##   - bottom centre, between the speed and the rank (low on screen reads as behind you): the gap in
##     metres, shown only once it matters (under SHOW m) and for a moment after it wakes; "behind" under it;
##   - at a shift, the moment it costs: the line under the number says "faster · 11.3 m/s" in the gear's
##     colour for a beat (with the number, however far it is), the edges flash, a stutter plays;
##   - the screen's edges: glitch cells in the four gear colours creep in from the sides and the bottom as
##     it closes (cells, not the bleed's smooth wash, which means "shift up"); caught, they flood the screen.

const SHOW := 45.0  ## m: the gap's shown under this
const BUMP := 1.8  ## s the "faster" line stays

const EDGE := """
shader_type canvas_item;
uniform float amount = 0.0;
uniform float pulse = 0.0;
uniform float flood = 0.0;
uniform vec4 c0 : source_color;
uniform vec4 c1 : source_color;
uniform vec4 c2 : source_color;
uniform vec4 c3 : source_color;
float h(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
void fragment() {
	vec2 uv = UV;
	// distance in from the nearest edge (sides and bottom; the top much less)
	float e = min(min(uv.x, 1.0 - uv.x) * 1.15, min(1.0 - uv.y, uv.y * 2.2));
	vec2 blk = floor(FRAGCOORD.xy / 14.0);
	float tick = floor(TIME * 10.0);
	float r = h(blk + tick * 0.71);
	float reach = 0.02 + 0.12 * amount + 0.05 * pulse + 1.2 * flood;
	float edge = smoothstep(reach, reach * 0.15, e + (r - 0.5) * 0.05);
	float on = step(0.52 - 0.3 * flood, r) * edge;
	float k = h(blk * 1.3 + floor(TIME * 2.0));
	vec3 col = k < 0.25 ? c0.rgb : (k < 0.5 ? c1.rgb : (k < 0.75 ? c2.rgb : c3.rgb));
	float a = on * (0.2 + 0.32 * amount + 0.45 * flood) * clamp(amount * 1.4 + pulse + flood * 2.0, 0.0, 1.0);
	// (a dark weight under the cells once it's close: the screen feels its mass)
	float shade = smoothstep(0.18, 0.0, e) * 0.35 * amount + flood * 0.6;
	COLOR = vec4(mix(vec3(0.0), col, a / max(a + shade, 0.001)), clamp(a + shade, 0.0, 0.95));
}
"""

var run: Node  ## escape_run.gd
var _edge: ColorRect
var _mat: ShaderMaterial
var _num: Label
var _sub: Label
var _a := 0.0
var _bump_t := 0.0
var _bump_txt := ""
var _bump_col := Color.WHITE
var _pulse := 0.0
var _flood := 0.0
var _flooding := false
var _woke_t := 0.0
var _was_waiting := true
var _done := false
var _last := ""


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	size = get_viewport_rect().size
	get_viewport().size_changed.connect(_fit)
	_edge = ColorRect.new()
	_edge.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_mat = ShaderMaterial.new()
	var sh := Shader.new()
	sh.code = EDGE
	_mat.shader = sh
	for i in 4:
		_mat.set_shader_parameter("c%d" % i, Tuning.band_color(i))
	_edge.material = _mat
	add_child(_edge)
	_num = _text(Fonts.ui(300), 30)
	_sub = _text(Fonts.ui(600), 12)
	_fit()
	reset()


func _text(f: Font, sz: int) -> Label:
	var l := Label.new()
	l.add_theme_font_override("font", f)
	l.add_theme_font_size_override("font_size", sz)
	l.add_theme_color_override("font_color", Color.WHITE)
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	Hud._shadow(l)
	add_child(l)
	return l


func _fit() -> void:
	size = get_viewport_rect().size
	_edge.position = Vector2.ZERO
	_edge.size = size
	# (between the speed, bottom left, and the rank dial, bottom right; over the hand that turns the bezel
	# when you shift, which comes up just under it)
	_num.position = Vector2(size.x * 0.5 - 160.0, size.y - 214.0)
	_num.size = Vector2(320, 40)
	_sub.position = Vector2(size.x * 0.5 - 160.0, size.y - 174.0)
	_sub.size = Vector2(320, 18)


func reset() -> void:
	_a = 0.0
	_bump_t = 0.0
	_pulse = 0.0
	_flood = 0.0
	_flooding = false
	_woke_t = 0.0
	_was_waiting = true
	_done = false
	_last = ""
	if _num:
		_num.modulate.a = 0.0
		_sub.modulate.a = 0.0
		_mat.set_shader_parameter("amount", 0.0)
		_mat.set_shader_parameter("pulse", 0.0)
		_mat.set_shader_parameter("flood", 0.0)


## A shift: the moment it costs (its new pace, in the colour of the gear you went to).
func bump(pace: float, gear: int) -> void:
	_bump_t = BUMP
	_bump_txt = "faster · %.1f m/s" % pace
	_bump_col = Tuning.band_color(gear).lightened(0.15)
	_pulse = 1.0


func caught() -> void:
	_flooding = true
	_done = true


func escaped() -> void:
	_done = true


func _process(dt: float) -> void:
	if run == null:
		return
	var ch = run.get("chase")
	var waiting: bool = int(ch.state) == 0
	var rolling: bool = int(ch.state) == 1
	var gap: float = ch.gap()
	if _was_waiting and rolling:
		_woke_t = 2.0  # (it's awake: the number shows a moment, however far)
	_was_waiting = waiting
	_woke_t = maxf(_woke_t - dt, 0.0)
	_bump_t = maxf(_bump_t - dt, 0.0)
	_pulse = maxf(_pulse - dt * 2.2, 0.0)
	if _flooding:
		_flood = minf(_flood + dt * 1.6, 1.0)
	var practice := bool(run.get("level").get("practice"))
	var show := not _done and not practice and (waiting and bool(run.call("timing")) or rolling and (gap < SHOW or _bump_t > 0.0 or _woke_t > 0.0))
	_a = move_toward(_a, 1.0 if show else 0.0, dt * 4.0)
	var txt := ""
	if waiting:
		txt = "head start"
		_num.text = ""
	else:
		var near := clampf(inverse_lerp(18.0, 4.0, gap), 0.0, 1.0)
		var t := "%d m" % maxi(int(gap), 0)
		if t != _last:
			_last = t
			_num.text = t
		_num.add_theme_color_override("font_color", Color.WHITE.lerp(Tuning.band_color(3).lightened(0.25), near))
		txt = _bump_txt if _bump_t > 0.0 else "behind"
	_sub.text = txt
	_sub.add_theme_color_override("font_color", _bump_col if _bump_t > 0.0 and not waiting else Color(Hud.BONE, 0.8))
	_num.modulate.a = _a
	_sub.modulate.a = _a
	var amount := 0.0
	if rolling and not practice:
		amount = clampf(inverse_lerp(SHOW, 3.0, gap), 0.0, 1.0)
	_mat.set_shader_parameter("amount", amount if not _done or _flooding else 0.0)
	_mat.set_shader_parameter("pulse", _pulse)
	_mat.set_shader_parameter("flood", _flood)
