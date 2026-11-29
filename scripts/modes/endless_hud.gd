extends Control
## Endless's HUD (mockup: qa/out/mockups/endless.html, option A). On the game's HUD layer:
##   - top-left, where a run's time is: the distance; under it, small, the time and your best (a new
##     stage shows there for a moment, in its gear's colour);
##   - Redline or bust: on the speed rail, a red tick at the line speed and a red hairline under the
##     rail that's the meter; it thickens while it drains. Nothing else is added.

const Gen := preload("res://scripts/modes/endless_gen.gd")
const Store := preload("res://scripts/modes/endless_store.gd")
const RAIL_W := 280.0  ## hud.gd's rail
const RAIL_TAIL := 4.0

var endless: Node
var _dist: Label
var _sub: Label
var _meter: Control
var _best := 0.0
var _stage := 0
var _stage_t := 0.0
var _last := ""


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	# (on a CanvasLayer the anchors don't size it: the screen's size, kept as the window changes)
	size = get_viewport_rect().size
	get_viewport().size_changed.connect(func(): size = get_viewport_rect().size)
	var h := get_parent()
	if h is Hud:
		# (the distance takes the time's place; the time moves to the line under it)
		(h as Hud)._timer.visible = false
		(h as Hud)._split.visible = false
	_dist = _text(Fonts.ui(300), 32, Color.WHITE, Vector2(Hud.M, 22))
	_sub = _text(Fonts.ui(500), 12, Hud.BONE, Vector2(Hud.M, 64))
	_meter = Control.new()
	_meter.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_meter.anchor_top = 1.0
	_meter.anchor_bottom = 1.0
	_meter.position = Vector2(Hud.M, -50)
	_meter.size = Vector2(RAIL_W, 14)
	_meter.draw.connect(_draw_meter)
	add_child(_meter)
	_best = Store.best(Store.key(bool(endless.get("redline")), bool(endless.get("daily")), String(endless.get("daily_date"))))


func _text(f: Font, size: int, col: Color, pos: Vector2) -> Label:
	var l := Label.new()
	l.add_theme_font_override("font", f)
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", col)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	Hud._shadow(l)
	l.position = pos
	add_child(l)
	return l


func _process(dt: float) -> void:
	if endless == null:
		return
	var d := float(endless.get("best_d"))
	var txt := Store.fmt_m(d)
	if txt != _last:
		_last = txt
		_dist.text = txt
	var st := Gen.stage_at(d)
	if st != _stage:
		_stage = st
		_stage_t = 2.5 if st > 0 else 0.0
	_stage_t = maxf(_stage_t - dt, 0.0)
	var secs: float = endless.call("run_secs")
	var tm := "%d:%05.2f" % [int(secs / 60.0), fmod(secs, 60.0)]
	if _stage_t > 0.0:
		_sub.text = "%s  ·  stage %d" % [tm, _stage + 1]
		_sub.add_theme_color_override("font_color", Tuning.band_color(mini(_stage, 3)).lightened(0.2))
	else:
		_sub.text = tm + ("  ·  best %s" % Store.fmt_m(_best) if _best > 0.0 else "")
		_sub.add_theme_color_override("font_color", Hud.BONE)
	if endless.get("meter") != null:
		_meter.queue_redraw()


func _draw_meter() -> void:
	var mt = endless.get("meter") if endless else null
	if mt == null:
		return
	var n := Tuning.dim_count()
	var vmax := Tuning.band_max(n - 1)
	if n >= 2:
		vmax = minf(vmax, Tuning.band_max(n - 2) + RAIL_TAIL)
	var red := Tuning.band_color(3)
	var lx := clampf(float(mt.line) / maxf(vmax, 0.01), 0.0, 1.0) * RAIL_W
	_meter.draw_rect(Rect2(lx - 0.5, -6, 1, 12), red)
	var v := clampf(float(mt.value), 0.0, 1.0)
	var draining := bool(mt.draining)
	var h := 4.0 if draining else 2.0
	_meter.draw_rect(Rect2(0, 8, RAIL_W, h), Color(red, 0.22))
	_meter.draw_rect(Rect2(0, 8, RAIL_W * v, h), red.lightened(0.15) if draining else red)
