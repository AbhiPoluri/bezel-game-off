class_name TitleRing
extends Control
## The title (owner 2026-11-22: "revamp the main menu, its too complex and kinda annoying": the watch
## look and not knowing what to pick bugged them; then a sketch: the menu down the left, and at the
## right edge a huge watch bezel, cut off by the screen, coloured in quarters; "remove the arrow": no index
## mark). Each menu item owns a quarter in its gear's colour; picking one turns the bezel so that
## quarter faces the menu. Hover or arrows pick, a click or Enter goes. Drawn flat.

const LIST_X := 96.0
const LIST_Y := 150.0
const ROW_H := 62.0
## (owner 2026-11-29: How to play joined the list; with the Gauntlet too, nine rows close up to fit above the keys)
func _row_h() -> float:
	return minf(ROW_H, 496.0 / maxf(options.size(), 1.0))

const INK := Color("#08090a")
const BONE := Color("#e6e4de")
const GAP_DEG := 1.6

## [{id, label, band, title, line, detail, action, tag}], top to bottom; quarter i is the item's.
var options: Array = []
var sel := 0
var _show: Array[float] = []
var _rot := 0.0           ## the bezel's turn (degrees), easing to _target()
var _spin := 0            ## quarters turned, unwrapped: the bezel goes the way you move
var _intro := 0.0
var _t := 0.0
var _last_mouse := Vector2.INF
## The menu's transitions (scripts/ui/menu.gd, BezelFx): the overlay draws the bezel while it moves,
## so this one hides; the list slides by list_off; a lifted ring (leaving) stops picking.
var bezel_a := 1.0
var list_off := 0.0
var live := true

signal hovered(i: int)


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_show.resize(options.size())
	for i in options.size():
		_show[i] = 1.0 if i == sel else 0.0
	_spin = _band(sel)
	_rot = _target()


func refresh() -> void:
	queue_redraw()


## Follow a pick the short way round: the ring turns to the pick's gear.
func set_sel(i: int) -> void:
	var d := wrapi(_band(i) - wrapi(_spin, 0, SECTIONS), -SECTIONS / 2, SECTIONS - SECTIONS / 2)
	_spin += d
	sel = i


## Item i's gear (0 to 3): its section of the ring.
func _band(i: int) -> int:
	if i < 0 or i >= options.size():
		return 0
	return clampi(int(options[i].get("band", 0)), 0, SECTIONS - 1)


## The ring's four sections, one per gear (owner 2026-11-29 "just use 4 sections"; before, a
## section per item, which ran to nine with How to play and needed repeated, darkened colours).
const SECTIONS := 4


func _seg() -> float:
	return 360.0 / SECTIONS


## Gear q's middle sits at 180 + seg (q + 1/2) before the turn; the turn brings the pick's gear to
## 180 (facing the menu).
func _target() -> float:
	return -_seg() * (_spin + 0.5)


func _bezel() -> Array:
	var h := size.y
	return [Vector2(size.x + h * 0.02, h * 0.5), h * 0.74, h * 0.47]   # centre, outer, inner


func row_rect(i: int) -> Rect2:
	return Rect2(LIST_X - 24.0, LIST_Y + _row_h() * i - 8.0, 460.0, _row_h() - 6.0)


## What's at `at` (local): a menu row's index, -2 for the bezel, -1 for nothing.
func pick(at: Vector2) -> int:
	for i in options.size():
		if row_rect(i).has_point(at):
			return i
	var b := _bezel()
	var r := at.distance_to(b[0])
	if r <= float(b[1]) and r >= float(b[2]):
		return -2
	return -1


func _process(dt: float) -> void:
	_t += dt
	_intro = minf(_intro + dt / 0.35, 1.0)
	if not live:
		queue_redraw()
		return
	if _show.size() != options.size():
		_show.resize(options.size())
	for i in options.size():
		_show[i] = move_toward(_show[i], 1.0 if i == sel else 0.0, dt / 0.12)
	_rot = lerpf(_rot, _target(), 1.0 - exp(-dt * 12.0))
	var m := get_local_mouse_position()
	if _last_mouse != Vector2.INF and m.distance_to(_last_mouse) > 0.5:
		var i := pick(m)
		if i >= 0 and i != sel:
			hovered.emit(i)
	_last_mouse = m
	queue_redraw()


func _draw() -> void:
	var k := 1.0 - pow(1.0 - _intro, 3.0)
	if bezel_a > 0.01:
		_draw_bezel(k * bezel_a)
	draw_set_transform(Vector2(list_off, 0.0))
	_draw_list(k)
	draw_set_transform(Vector2.ZERO)


func _draw_bezel(k: float) -> void:
	var b := _bezel()
	var c: Vector2 = b[0]
	var ro: float = float(b[1]) + (1.0 - k) * 60.0
	var ri: float = b[2]
	var mid := (ro + ri) * 0.5
	for q in SECTIONS:
		var cc := _col(q)  # (every gear its true colour: the ring turns the pick's to the menu)
		cc.a = k
		var sg := _seg()
		var a0 := deg_to_rad(180.0 + sg * q + GAP_DEG + _rot)
		var a1 := deg_to_rad(180.0 + sg * (q + 1) - GAP_DEG + _rot)
		draw_arc(c, mid, a0, a1, 96, cc, ro - ri, true)
	# bezel detail: a knurled outer edge and minute marks inside, turning with it
	for m in 120:
		var a := deg_to_rad(3.0 * m + _rot)
		var dir := Vector2.from_angle(a)
		draw_line(c + dir * (ro - 10.0), c + dir * (ro - 1.0), Color(INK, 0.35 * k), 2.0)
		var long := m % 5 == 0
		draw_line(c + dir * (ri + 4.0), c + dir * (ri + (22.0 if long else 11.0)), Color(INK, (0.55 if long else 0.3) * k), 3.0 if long else 2.0)
	draw_arc(c, ri - 3.0, 0.0, TAU, 160, Color(BONE, 0.18 * k), 2.0, true)
	draw_arc(c, ro + 3.0, 0.0, TAU, 160, Color(BONE, 0.12 * k), 2.0, true)


func _draw_list(k: float) -> void:
	for i in options.size():
		var o: Dictionary = options[i]
		var s: float = _show[i] if i < _show.size() else 0.0
		var col: Color = _col(int(o.get("band", i)))
		var y := LIST_Y + _row_h() * i
		var x := LIST_X + 14.0 * s
		# the picked row: its colour bar at the left
		if s > 0.01:
			draw_rect(Rect2(LIST_X - 24.0, y + 4.0, 5.0, 34.0), Color(col, s * k))
		var f := Fonts.ui(800)
		var fs := 34
		var txt := String(o.get("label", "")).to_upper()
		draw_string(f, Vector2(x, y + 34.0), txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color(Color.WHITE, lerpf(0.42, 1.0, s) * k))
		var tag := String(o.get("tag", ""))
		if tag != "":
			var tw := f.get_string_size(txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
			var tf := Fonts.ui(800)
			var t2 := tag.to_upper()
			var w2 := tf.get_string_size(t2, HORIZONTAL_ALIGNMENT_LEFT, -1, 12).x
			var box := Rect2(Vector2(x + tw + 16.0, y + 12.0), Vector2(w2 + 18.0, 22.0))
			draw_rect(box, Color(col, k))
			draw_string(tf, Vector2(box.position.x + 9.0, box.position.y + 16.0), t2, HORIZONTAL_ALIGNMENT_LEFT, -1, 12, INK)
	# (owner 2026-11-24: no explanation under the list when you hover; the list says enough)


## Left-aligned text wrapped to `width`; returns the y under it.
func _wrapped(text: String, f: Font, fs: int, col: Color, y: float, width: float) -> float:
	if text == "":
		return y
	var lines := PackedStringArray()
	var cur := ""
	for word in text.split(" "):
		var t := word if cur == "" else cur + " " + word
		if f.get_string_size(t, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x > width and cur != "":
			lines.append(cur)
			cur = word
		else:
			cur = t
	if cur != "":
		lines.append(cur)
	var lh := fs * 1.35
	for ln in lines:
		y += lh
		draw_string(f, Vector2(LIST_X, y - fs * 0.3), ln, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, col)
	return y


## The bezel's segment colours as drawn now (the overlay takes the ring over in a transition) and
## where segment 0 starts (degrees).
func seg_colours() -> Array:
	var out := []
	for q in SECTIONS:
		out.append(_col(q))
	return out


func seg_start() -> float:
	return 180.0 + _rot


## Skip the bezel's own opening (a transition brought it in).
func no_intro() -> void:
	_intro = 1.0


## The y under the description (the menu puts the seed box there for Cities).
func below() -> float:
	return LIST_Y + _row_h() * options.size() + 136.0


## An item's colour: its gear band, or (band -1, Settings) a quiet concrete grey: four gear colours,
## five items (owner 2026-11-22: two teal sections read as one).
static func _col(band: int) -> Color:
	return Color("#8a8d91") if band < 0 else Tuning.band_color(band)
