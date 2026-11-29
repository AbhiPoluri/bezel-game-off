extends RefCounted
## Escape's result (mockup: qa/out/mockups/escape.html, option 3A), drawn with the menu's own parts in its
## results mode (R retries, Esc settings), the shape of Endless's results:
##   left   the place · Escape · not on the boards; one word, Escaped or Caught; the number that matters
##          (m ahead at the line, or m from the end); Time, Closest it got, Shifts (and the pace it ended at)
##   right  the gap over the run (its colour your gear), your shifts ticked under it, where it closed in
##   then   Next city (in a city) or Retry; Levels · Menu.

const ME := Color("#7ee8dc")


static func results(m: Menu, info: Dictionary) -> void:
	m._results = info
	m._open(Menu.Mode.RESULTS)
	_draw(m, info)


static func _fmt(secs: float) -> String:
	return "%d:%05.2f" % [int(secs / 60.0), fmod(secs, 60.0)]


static func _m(v: float) -> String:
	return "%d m" % roundi(maxf(v, 0.0))


static func _draw(m: Menu, info: Dictionary) -> void:
	var L: float = Menu.L
	var esc := bool(info.get("escaped", false))
	m._lab("%s · Escape · not on the boards" % m._route_name(), Fonts.ui(600), 12, Menu.SOFT, Vector2(L, 92))
	m._lab("Escaped" if esc else "Caught", Fonts.ui(300), 110, Color.WHITE, Vector2(L - 8, 104))
	var line := ("%s ahead at the line" % _m(info.get("gap", 0.0))) if esc else ("%s from the end" % _m(info.get("left", 0.0)))
	var prev: Dictionary = info.get("prev", {})
	var nb := bool(info.get("new_best", false))
	if nb and not prev.is_empty():
		line += " · your best"
	elif not prev.is_empty():
		line += " · best: " + (("got away in %s" % _fmt(float(prev.get("secs", 0.0)))) if bool(prev.get("escaped", false)) else ("caught %s from the end" % _m(prev.get("left", 0.0))))
	m._lab(line, Fonts.ui(500), 13, ME if nb and not prev.is_empty() else Menu.SOFT, Vector2(L, 252))
	var y := 290.0
	var secs := float(info.get("secs", 0.0))
	y = _trow(m, "Time", _fmt(secs), L, y)
	y = _trow(m, "Closest it got", _m(info.get("closest", 0.0)) if esc else "It caught you", L, y)
	var n := int(info.get("shifts", 0))
	y = _trow(m, "Shifts", "%d · it ended at %.1f m/s" % [n, float(info.get("pace", 0.0))], L, y)
	_trace(m, info, Rect2(760, 128, 400, 200))
	# what next: Next city (in a city) or Retry; Levels · Menu
	var yb := 568.0
	var x := 600.0
	var first: Label
	if m._in_city():
		first = m._row_big("Next city", m._start_route.bind(m._city_index()), Vector2(x, yb))
		var rt: Label = m._row_big("Retry", m._restart, Vector2(x + first.get_minimum_size().x + 48, yb))
		rt.add_theme_color_override("font_color", Menu.SOFT)
	else:
		first = m._row_big("Retry", m._restart, Vector2(x, yb))
	var lx := 600.0
	for lk in [["Levels", m._open_routes.bind(Menu.Mode.RESULTS)], ["Menu", m.to_title]]:
		var l: Label = m._row(String(lk[0]), lk[1], Vector2(lx, yb + 50), true)
		l.add_theme_font_size_override("font_size", 15)
		(m._rows[m._rows.size() - 1]["dash"] as Control).size.x = l.get_minimum_size().x
		(m._rows[m._rows.size() - 1]["dash"] as Control).position.y = yb + 50 + l.get_minimum_size().y + 1
		lx += l.get_minimum_size().x + 26.0
	m._select(0)
	m._footer("A / D · Browse      Enter · Select      R · Retry      Esc · Settings")


static func _trow(m: Menu, k: String, v: String, x: float, y: float) -> float:
	m._lab(k, Fonts.ui(500), 13, Menu.SOFT, Vector2(x, y + 12))
	m._lab(v, Fonts.ui(500), 14, Color.WHITE, Vector2(x + 380, y + 11), 1.0)
	m._rule(x, y, 380)
	m._rule(x, y + 42, 380)
	return y + 42


## The gap over the run: a line coloured by your gear, the wall the floor at 0, your shifts ticked under it.
static func _trace(m: Menu, info: Dictionary, r: Rect2) -> void:
	var tr: Array = info.get("trace", [])
	m._lab("THE GAP", Fonts.mono(500), 9, Menu.DIM, r.position + Vector2(0, -18))
	var c := Control.new()
	c.position = r.position
	c.size = r.size
	c.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var secs := maxf(float(info.get("secs", 0.0)), 1.0)
	var shifts: Array = info.get("shift_ts", [])
	c.draw.connect(func():
		var w := r.size.x
		var h := r.size.y - 22.0
		var top := 10.0
		for p in tr:
			top = maxf(top, float(p[1]))
		top = ceilf(top / 10.0) * 10.0
		c.draw_line(Vector2(0, h), Vector2(w, h), Color(1, 1, 1, 0.3), 1.0)
		c.draw_string(Fonts.ui(500), Vector2(w + 6, h + 4), "0", HORIZONTAL_ALIGNMENT_LEFT, -1, 10, Menu.DIM)
		c.draw_string(Fonts.ui(500), Vector2(w + 6, 4), "%d m" % int(top), HORIZONTAL_ALIGNMENT_LEFT, -1, 10, Menu.DIM)
		for i in range(1, tr.size()):
			var a: Array = tr[i - 1]
			var b: Array = tr[i]
			var pa := Vector2(float(a[0]) / secs * w, h - clampf(float(a[1]) / top, 0.0, 1.0) * h)
			var pb := Vector2(float(b[0]) / secs * w, h - clampf(float(b[1]) / top, 0.0, 1.0) * h)
			c.draw_line(pa, pb, Tuning.band_color(int(b[2])), 2.0, true)
		for st in shifts:
			var sx := float(st) / secs * w
			c.draw_line(Vector2(sx, h + 4), Vector2(sx, h + 10), Color(1, 1, 1, 0.45), 1.0)
		c.draw_string(Fonts.ui(500), Vector2(0, h + 22), "0:00", HORIZONTAL_ALIGNMENT_LEFT, -1, 10, Menu.DIM)
		c.draw_string(Fonts.ui(500), Vector2(w * 0.5 - 50, h + 22), "ticks: your shifts", HORIZONTAL_ALIGNMENT_LEFT, -1, 10, Menu.DIM)
		c.draw_string(Fonts.ui(500), Vector2(w - 34, h + 22), "%d:%02d" % [int(secs / 60.0), int(fmod(secs, 60.0))], HORIZONTAL_ALIGNMENT_LEFT, -1, 10, Menu.DIM))
	m._root.add_child(c)
