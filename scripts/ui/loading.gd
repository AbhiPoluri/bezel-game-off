extends CanvasLayer
## The loading screen (owner 2026-11-20: "we need a loading screen for when u load a level even if
## its only needed for a few seconds"). An autoload (Loading), so it stays up across the scene
## change: begin() puts it up and waits a frame so it's drawn before the load blocks; the level
## calls finish() once its first frames and the shader warm-up are done, and it fades out.
## Quiet v2 style: near-black, the route's name in Inter, a thin line sweeping under it in the
## band colours.

const INK := Color("#050506")
const SOFT := Color(0.62, 0.63, 0.66)
const BANDS := [Color("#7ee8dc"), Color("#ffd21f"), Color("#8f55ff"), Color("#e01a2b")]
const FADE := 0.35
const MIN_UP := 0.6  ## s: never flash on and off

var _root: Control
var _name: Label
var _cap: Label
var _bar: Control
var _t := 0.0
var _up_at := 0.0
var _fading := false
var _alpha := 0.0
var painter := Callable()  ## draws over the screen (a 1v1's match card, scripts/net/versus.gd); cleared once the screen's down
var _over: Control


func _ready() -> void:
	layer = 120
	process_mode = Node.PROCESS_MODE_ALWAYS
	_root = Control.new()
	_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	_root.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(_root)
	var bg := ColorRect.new()
	bg.color = INK
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	_root.add_child(bg)
	_cap = _label(Fonts.mono(400), 13, SOFT)
	_cap.text = "LOADING"
	_name = _label(Fonts.ui(600), 44, Color.WHITE)
	_bar = Control.new()
	_bar.draw.connect(_draw_bar)
	_root.add_child(_bar)
	_over = Control.new()
	_over.set_anchors_preset(Control.PRESET_FULL_RECT)
	_over.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_over.draw.connect(func(): if painter.is_valid(): painter.call(_over))
	_root.add_child(_over)
	_root.resized.connect(_layout)
	_layout()
	_root.visible = false


func _label(f: Font, size: int, col: Color) -> Label:
	var l := Label.new()
	l.add_theme_font_override("font", f)
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", col)
	_root.add_child(l)
	return l


func _layout() -> void:
	var s := _root.size
	var x := s.x * 0.09
	var y := s.y * 0.74
	_cap.position = Vector2(x, y - 74.0)
	_name.position = Vector2(x - 2.0, y - 56.0)
	_bar.position = Vector2(x, y + 14.0)
	_bar.size = Vector2(minf(420.0, s.x * 0.4), 2.0)


## Put the screen up for `title` (a route's name), drawn before this returns.
func begin(title: String) -> void:
	_name.text = title
	_over.queue_redraw()
	_cap.text = "LOADING"
	_root.visible = true
	_fading = false
	_alpha = 1.0
	_root.modulate.a = 1.0
	_up_at = Time.get_ticks_msec() / 1000.0
	var at := _up_at
	# (a load that never reports in, a missing map, still lets you go after 20 s)
	get_tree().create_timer(20.0, true, false, true).timeout.connect(func(): if _up_at == at: finish())
	await get_tree().process_frame
	await get_tree().process_frame


## The level is ready: fade out (after MIN_UP, so a fast load doesn't flicker).
var finished_ms := 0  ## when finish() was last called (tests/perf_web.gd times play from it)


func finish() -> void:
	finished_ms = Time.get_ticks_msec()
	if preload("res://scripts/shader_warm.gd").logging():
		print("LOADING finish at %d ms" % finished_ms)
	if not _root.visible:
		return
	var wait := MIN_UP - (Time.get_ticks_msec() / 1000.0 - _up_at)
	if wait > 0.0:
		await get_tree().create_timer(wait, true, false, true).timeout
	_fading = true


func is_up() -> bool:
	return _root.visible


func _process(dt: float) -> void:
	if not _root.visible:
		return
	_t += dt
	if _fading:
		_alpha = move_toward(_alpha, 0.0, dt / FADE)
		_root.modulate.a = _alpha
		if _alpha <= 0.0:
			_root.visible = false
			_fading = false
			painter = Callable()
	_bar.queue_redraw()
	if painter.is_valid():
		_over.queue_redraw()


## A faint track and a short segment sweeping along it, its colour stepping through the bands.
func _draw_bar() -> void:
	var w := _bar.size.x
	_bar.draw_rect(Rect2(0, 0, w, 2.0), Color(1, 1, 1, 0.08))
	var k := fmod(_t * 0.7, 1.0)
	var seg := w * 0.22
	var x0 := (w + seg) * (k * k * (3.0 - 2.0 * k)) - seg
	var col: Color = BANDS[int(_t * 0.7) % BANDS.size()]
	_bar.draw_rect(Rect2(maxf(x0, 0.0), 0, clampf(seg + minf(x0, 0.0), 0.0, w - maxf(x0, 0.0)), 2.0), col)
