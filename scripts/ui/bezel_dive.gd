class_name BezelDive
extends CanvasLayer
## The dive into a run (owner 2026-11-26, mockup t_dive): Levels hands over the ring at the screen's
## centre on the level's colour; this holds it there through the load (above the loading screen,
## the place's name in the ink glass), then the glass opens until it is the screen and shows the
## run. A thin rim of the colour flashes at the screen's edge and fades; the HUD fades in after.
## It lives on the tree's root, so it outlasts the scene change, and frees itself.
## While it holds (owner 2026-11-29: "just add an animated bezel" on the zoom when you select), the
## ring is the four gear colours, the pick's at the top, clicking round a quarter at a time as a watch
## bezel does; as the glass opens it goes back to ink.

const OPEN := 0.8   ## s: the glass growing to the screen
const RIM := 0.45   ## s: the edge flash, starting as the glass reaches the corners
const HUD_AT := 0.75

var col := Color.WHITE
var title := ""
var expect_load := true
var fx: BezelFx
var _name: Label
var _t := -1.0         ## the opening's clock (-1: holding)
var _held := 0.0
var _seen_load := false
var _r0 := 300.0
var _ratio := 0.85
var _hud: Node
var _hud_freed := false


## Start the dive's hold: the ring at the centre, outer radius `r_out` (inner r_out * ratio).
static func begin(tree: SceneTree, colour: Color, place: String, r_out: float, ratio: float, loads: bool) -> BezelDive:
	for n in tree.root.get_children():
		if n is BezelDive:
			n.queue_free()
	var d := BezelDive.new()
	d.col = colour
	d.title = place
	d._r0 = r_out
	d._ratio = ratio
	d.expect_load = loads
	tree.root.add_child(d)
	return d


func _ready() -> void:
	layer = 121  # (over the loading screen, 120)
	process_mode = Node.PROCESS_MODE_ALWAYS
	fx = BezelFx.new()
	add_child(fx)
	_name = Label.new()
	_name.text = title
	_name.add_theme_font_override("font", Fonts.ui(700))
	_name.add_theme_font_size_override("font_size", 34)
	_name.add_theme_color_override("font_color", Color.WHITE)
	_name.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_name.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_name)
	_layout(0.0)
	if Menu.instant:
		_finish()


func _vs() -> Vector2:
	return get_viewport().get_visible_rect().size


func _layout(k: float) -> void:
	var vs := _vs()
	fx.centre = vs * 0.5
	var r_in0 := _r0 * _ratio
	var r_in := lerpf(r_in0, fx.cover_r(fx.centre) + 2.0, k)
	fx.r_in = r_in
	fx.r_out = r_in / _ratio
	fx.field = col
	fx.ring_col = BezelFx.INK
	fx.accent = Color(col, 1.0 - k)
	# the turning bezel: in over the first beat of the hold, out over the first part of the opening
	var turn_a := minf(_held / 0.15, 1.0) if _t < 0.0 else maxf(1.0 - k * 4.0, 0.0)
	fx.segs = BANDS()  # (the four gear colours, as the title's bezel; owner 2026-11-29: "keep it the 4 colors")
	fx.seg_mix = turn_a
	fx.ticks_a = turn_a * 0.8
	fx.seg_start = _seg_start()
	# holding: the glass is ink with the name in it; opening: the world
	fx.glass = Color(BezelFx.INK, 0.0 if _t >= 0.0 else (1.0 if expect_load else minf(_held / 0.12, 1.0)))
	_name.modulate.a = 0.0 if _t >= 0.0 else minf(_held / 0.2, 1.0)
	_name.size = Vector2(r_in0 * 1.8, 50)
	_name.position = vs * 0.5 - Vector2(r_in0 * 0.9, 25)
	fx.apply()


const STEP := 0.7   ## s a quarter turn of the holding bezel
const TURN := 0.3   ## s of it spent turning (the rest, resting)


static func BANDS() -> Array:
	return [Tuning.band_color(0), Tuning.band_color(1), Tuning.band_color(2), Tuning.band_color(3)]


## The gear the pick's colour is (its quarter of the ring).
func _pick() -> int:
	var pick := 0
	var best := INF
	var b := BANDS()
	for i in b.size():
		var c: Color = b[i]
		var d := absf(c.r - col.r) + absf(c.g - col.g) + absf(c.b - col.b)
		if d < best:
			best = d
			pick = i
	return pick


## Where segment 0 starts (degrees, 0 right, clockwise): the pick's gear at the top to begin, then a
## quarter clockwise every STEP, eased.
func _seg_start() -> float:
	var pick := _pick()
	var phase := _held / STEP
	var k := clampf(fmod(phase, 1.0) * STEP / TURN, 0.0, 1.0)
	var turns := floorf(phase) + (1.0 - pow(1.0 - k, 3.0))
	return 225.0 - pick * 90.0 + turns * 90.0


func _process(dt: float) -> void:
	if _t < 0.0:
		_held += dt
		var ld := get_node_or_null(^"/root/Loading")
		var up := ld != null and bool(ld.call("is_up"))
		if up:
			_seen_load = true
		_find_hud()
		# (the load's done when the loading screen has come and gone; a load that never shows it opens
		# after a second; 25 s: give up and open anyway)
		var ready := (not up and (_seen_load or not expect_load or _held > 1.0)) or _held > 25.0
		if ready and _held > 0.05:
			_t = 0.0
		_layout(0.0)
		return
	_t += dt
	_find_hud()
	_layout(BezelFx.io(_t / OPEN))
	var rim := BezelFx.seg(_t, OPEN * 0.85, RIM)
	fx.rim_col = col
	fx.rim_w = 12.0 * (1.0 - rim) if _t > OPEN * 0.8 else 0.0
	if _t >= HUD_AT:
		_release_hud()
	if _t >= OPEN * 0.85 + RIM:
		_finish()


## Seek the opening to `t` s (captures): -1 holds.
func seek(t: float) -> void:
	if t < 0.0:
		_t = -1.0
		_held = 1.0
		_layout(0.0)
		return
	_t = maxf(t - 0.0001, 0.0)
	_process(0.0001)


func _find_hud() -> void:
	if _hud != null and is_instance_valid(_hud):
		return
	var cs := get_tree().current_scene
	if cs == null:
		return
	var lv: Node = cs if cs is Level else null
	if lv == null:
		var f := cs.find_children("*", "Level", true, false)
		lv = f[0] if not f.is_empty() else null
	if lv and is_instance_valid(lv.get("hud")):
		_hud = lv.get("hud")
		_hud.call("hold", "dive", true)


func _release_hud() -> void:
	if _hud_freed:
		return
	_hud_freed = true
	if _hud != null and is_instance_valid(_hud):
		_hud.call("hold", "dive", false)


func _finish() -> void:
	_release_hud()
	queue_free()


func _exit_tree() -> void:
	_release_hud()
