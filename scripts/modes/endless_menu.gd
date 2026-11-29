extends RefCounted
## Endless's screens, drawn with the menu's own parts (scripts/ui/menu.gd calls these; the mockup and
## the choice: qa/out/mockups/endless.html):
##   - Levels: an "Endless" row in All (and Cities), after Back to back; its panel picks the mode
##     (Endless or Redline or bust), shows your best and place, and one Run.
##   - Daily: two tabs, City and Endless (Q / E); Daily Endless is the day's seed for everyone, your
##     best today, your place, days in a row, the day's board.
##   - Results: the distance in place of the time, how it ended, your best, the board; New city
##     (a fresh course) or Retry (the same one), Levels, Menu. The Daily: Retry.

const E := preload("res://scripts/modes/endless.gd")
const Store := preload("res://scripts/modes/endless_store.gd")
const Gen := preload("res://scripts/modes/endless_gen.gd")
const Redline := preload("res://scripts/modes/endless_redline.gd")

const ROW := "endless:run"  ## the Levels row's path
const ME := Color("#7ee8dc")  ## you, on a board (the boards' own: Versus.ME)

static var daily_tab := "city"  ## the Daily screen's tab: "city" or "endless"
static var _asked := {}  ## board key -> ms it was last asked for


static func row() -> Dictionary:
	return {"name": "Endless", "path": ROW, "bands": [0, 1, 2, 3],
		"line": "The city builds ahead as you run. Your distance is your score."}


## The Levels row's right side: your best in the mode picked.
static func row_stat() -> String:
	var b := Store.best(Store.key(E.redline, false, ""))
	return Store.fmt_m(b) if b > 0.0 else "—"


static func step_mode(d: int) -> void:
	E.redline = not E.redline


## A board, asked for at most once a minute; redraw() when it's in.
static func _board(k: String, redraw: Callable) -> Dictionary:
	if Time.get_ticks_msec() - int(_asked.get(k, -100000)) > 60000:
		_asked[k] = Time.get_ticks_msec()
		Store.fetch_board(k, redraw)
	return Store.boards.get(k, {})


## Levels: the panel for the Endless row.
static func place_panel(m: Menu, px: float, py: float, pw: float, focus: bool) -> void:
	var x := px + 26.0
	var w := pw - 52.0
	var y := py + 22.0
	m._lab("Endless", Fonts.ui(600), 26, Color.WHITE, Vector2(x, y))
	y += 40.0
	var d: Label = m._lab("The city builds ahead as you run. Your distance is your score.", Fonts.ui(400), 13, Menu.SOFT, Vector2(x, y))
	d.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	d.custom_minimum_size.x = w
	d.size.x = w
	y += d.get_minimum_size().y + 12.0
	y += m._chip_row("Mode", [[false, "Endless"], [true, "Redline or bust"]], E.redline, Vector2(x, y), w, func(v):
		E.redline = v
		m._build_routes(), focus) + 2.0
	if E.redline:
		m._lab("Stay over %d m/s. Slow down and the meter drains." % int(Redline.LINE[0] + 0.5), Fonts.ui(500), 12, Menu.DIM, Vector2(x, y))
	y += 28.0
	m._rule_at(x, y, w)
	y += 14.0
	var k := Store.key(E.redline, false, "")
	var best := Store.best(k)
	m._lab("YOUR BEST", Fonts.mono(500), 9, Menu.DIM, Vector2(x, y))
	m._lab(Store.fmt_m(best) if best > 0.0 else "—", Fonts.ui(300), 24, Color.WHITE, Vector2(x, y + 14))
	var bd := _board(k, func():
		if m.mode == Menu.Mode.ROUTES and m._route_sel < m._routes.size() and String(m._routes[m._route_sel]["path"]) == ROW:
			m._build_routes())
	m._lab("PLACE", Fonts.mono(500), 9, Menu.DIM, Vector2(x + 174, y))
	var me = bd.get("me")
	if me is Dictionary:
		var pl: Label = m._lab("#%d" % int(me["rank"]), Fonts.ui(300), 24, Color.WHITE, Vector2(x + 174, y + 14))
		m._lab("of %d" % int(bd.get("total", 0)), Fonts.ui(500), 13, Menu.DIM, Vector2(x + 174 + pl.get_minimum_size().x + 6, y + 25))
	else:
		m._lab("—" if not bool(bd.get("offline", false)) else "offline", Fonts.ui(300), 24 if not bool(bd.get("offline", false)) else 14,
			Color.WHITE if not bool(bd.get("offline", false)) else Menu.DIM, Vector2(x + 174, y + 14 if not bool(bd.get("offline", false)) else y + 22))
	var top: Array = bd.get("top", [])
	if not top.is_empty():
		m._lab("#1 %s  %s" % [String(top[0].get("name", "")).get_slice("#", 0), Store.fmt_m(float(top[0].get("dist", 0.0)))],
			Fonts.ui(500), 12, Menu.DIM, Vector2(x + 320, y + 25))
	y += 64.0
	var go: Label = m._row_big("Run Redline or bust" if E.redline else "Run Endless", start.bind(m, E.redline, false), Vector2(x, y))
	go.add_theme_font_size_override("font_size", 22)
	(m._rows[m._rows.size() - 1]["dash"] as Control).position.y = y + go.get_minimum_size().y + 2.0
	(m._rows[m._rows.size() - 1]["dash"] as Control).size.x = go.get_minimum_size().x
	m._select(m._rows.size() - 1)


## Into Endless (from Levels, the Daily screen or the results), behind the loading screen.
static func start(m: Menu, red: bool, day: bool) -> void:
	var title := "Daily Endless" if day else ("Redline or bust" if red else "Endless")
	var ld := m.get_node_or_null("/root/Loading")
	if ld:
		await ld.begin(title)
	m.get_tree().paused = false
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	E.redline = red and not day
	E.daily = day
	E.seed = 0
	E.daily_date = Store.pacific_date() if day else ""
	m.get_tree().change_scene_to_file.call_deferred("res://scenes/endless.tscn")


# ---- Daily ------------------------------------------------------------------------------------

## The Daily screen's head: the title and the City / Endless tabs. With Endless picked it draws the
## whole Endless page and returns true (the menu's own Daily city page is skipped).
static func daily_head(m: Menu) -> bool:
	# (the flood family: "Daily · Esc back", the City / Endless tabs under it, as Levels' head)
	var past: bool = String(m.get("_daily_view")) != "" and daily_tab == "city"
	m._fl_head("Daily", "Esc back to today" if past else "Esc back to menu", [["city", "City"], ["endless", "Endless"]], daily_tab, func(id: String):
		daily_tab = id
		m.set("_daily_view", "")
		m.open_daily())
	if daily_tab != "endless":
		return false
	_daily_endless(m)
	return true


static func step_tab(d: int) -> void:
	daily_tab = "endless" if daily_tab == "city" else "city"


static func _daily_endless(m: Menu) -> void:
	var d := Store.daily
	if Time.get_ticks_msec() - int(_asked.get("daily", -100000)) > 60000:  # (once a minute at most: offline answers at once)
		_asked["daily"] = Time.get_ticks_msec()
		Store.fetch_daily(func():
			if m.mode == Menu.Mode.DAILY and daily_tab == "endless":
				m.open_daily())
	var date := Store.pacific_date()
	var dt := Time.get_datetime_dict_from_unix_time(int(Time.get_unix_time_from_datetime_string(date + "T12:00:00")))
	const DAYS := ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
	const MONTHS := ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
	var when := "%s %d %s" % [DAYS[int(dt["weekday"])], int(dt["day"]), MONTHS[int(dt["month"]) - 1]]
	var left := ""
	if d.get("ends_at") != null and String(d.get("date", "")) == date:
		var s := int((float(d["ends_at"]) - Time.get_unix_time_from_system() * 1000.0) / 1000.0)
		left = " · a new course any moment" if s <= 0 else (" · new course in %d h %02d min" % [s / 3600, (s % 3600) / 60] if s >= 3600 else " · new course in %d min" % maxi(s / 60, 1))
	var x := 43.0
	var vs: Vector2 = m._vs()
	# (concept 3: the time to the next course huge, the board as bars on the right; the plate turns
	# through cities, as the Endless row's does)
	m._lab(when + left, Fonts.ui(500), 13, m._inkc(0.72), Vector2(x, 104))
	if d.get("ends_at") != null and String(d.get("date", "")) == date:
		m._lab("NEW COURSE IN", Fonts.mono(500), 9, m._inkc(0.6), Vector2(x, 130))
		m.set("_dl_end", float(d["ends_at"]))
		m.set("_dl_clock", m._lab(m._dl_text(), Fonts.ui(700), 110, Menu.INK, Vector2(x - 5, 142)))
	else:
		m._lab("Today's course", Fonts.ui(700), 64, Menu.INK, Vector2(x - 3, 150))
	m._lab("Everyone runs the same course today. Your distance is your score.", Fonts.ui(500), 14, m._inkc(0.8), Vector2(x, 290))
	m._fl_plate(Rect2(x, 328, 470, vs.y - 328 - 86), ROW)
	var me = d.get("me") if String(d.get("date", "")) == date else null
	var mine := maxf(Store.day_best(date), float(me["dist"]) if me is Dictionary else 0.0)
	var rx := 580.0
	var rw: float = vs.x - rx - 43.0
	m._lab("TODAY'S BOARD", Fonts.mono(500), 9, m._inkc(0.6), Vector2(rx, 104))
	var bd: Dictionary = Store.boards.get("daily:" + date, {})
	var tops: Array = bd.get("top", [])
	var by := 124.0
	if tops.is_empty():
		var e: Label = m._lab("Nobody yet. Be the first." if not d.is_empty() else "The board's out of reach right now. Your runs count here.", Fonts.ui(500), 14, m._inkc(0.75), Vector2(rx, by))
		e.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		e.custom_minimum_size.x = rw
		e.size.x = rw
		by += 40.0
	else:
		by = m._fl_bars(tops.slice(0, 10), bd.get("me"), rx, by, rw, func(r): return Store.fmt_m(float(r.get("dist", 0.0))))
	if not d.is_empty():
		m._lab("%d ran it today · it resets at midnight Pacific" % int(d.get("total", 0)), Fonts.ui(500), 11, m._inkc(0.62), Vector2(rx, by + 4))
	var stats := [["YOUR BEST TODAY", Store.fmt_m(mine) if mine > 0.0 else "—"],
		["PLACE", ("#%d" % int(me["rank"])) if me is Dictionary else "—", ("of %d" % int(d.get("total", 0))) if me is Dictionary else ""],
		["DAYS IN A ROW", str(Store.streak_days(date))]]
	var y: float = m._fl_stats(stats, rx, by + 30.0, 40.0)
	if not (me is Dictionary):
		var b: Node = (Engine.get_main_loop() as SceneTree).root.get_node_or_null(^"Boards")
		var signed: bool = b != null and bool(b.call("signed_in"))
		m._lab("Run it to get on the board." if signed else "Sign in (Account) so your distance goes on the day's board.", Fonts.ui(500), 12, m._inkc(0.72), Vector2(rx + 420.0, by + 48.0))
	m._big_row("Run today's Endless", start.bind(m, false, true), rx + 18.0, y + 4.0, 50.0)
	m._select(m._rows.size() - 1)
	m._footer("Enter · Run      Q / E · City or Endless      Esc · Back")


## A distance board's rows from y: top n, you in colour (and under them if you're further down).
static func _board_rows(m: Menu, bd: Dictionary, x: float, y: float, w: float, n: int, empty: String) -> void:
	var tops: Array = bd.get("top", [])
	if tops.is_empty():
		var e: Label = m._lab(empty, Fonts.ui(500), 13, Menu.SOFT, Vector2(x, y + 2))
		e.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		e.custom_minimum_size.x = w
		e.size.x = w
		return
	var b: Node = (Engine.get_main_loop() as SceneTree).root.get_node_or_null(^"Boards")
	var my_name := String(b.call("full_name")) if b else ""
	var shown := false
	for i in mini(tops.size(), n):
		var e: Dictionary = tops[i]
		var ry := y + i * 30
		var mine := String(e.get("name", "")) == my_name
		shown = shown or mine
		var col := ME if mine else Color.WHITE
		m._lab("%d" % int(e.get("rank", i + 1)), Fonts.mono(500), 13, col if mine else Menu.DIM, Vector2(x, ry))
		m._lab("You" if mine else String(e.get("name", "")).get_slice("#", 0), Fonts.ui(600 if mine else 500), 15, col, Vector2(x + 34, ry - 2))
		m._lab(Store.fmt_m(float(e.get("dist", 0.0))), Fonts.mono(500), 13, col, Vector2(x + w, ry), 1.0)
	var me = bd.get("me")
	if me is Dictionary and not shown:
		var ry2 := y + mini(tops.size(), n) * 30 + 6
		m._lab("%d" % int(me["rank"]), Fonts.mono(500), 13, ME, Vector2(x, ry2))
		m._lab("You", Fonts.ui(600), 15, ME, Vector2(x + 34, ry2 - 2))
		m._lab(Store.fmt_m(float(me["dist"])), Fonts.mono(500), 13, ME, Vector2(x + w, ry2), 1.0)


# ---- Results ----------------------------------------------------------------------------------

const ENDS := {"fell": "You fell", "stalled": "You stopped making ground", "redline": "Under the line too long"}


## The run's over (endless.gd): the results, in the menu's results mode (R retries, Esc settings).
static func results(m: Menu, info: Dictionary) -> void:
	var inf := info.duplicate()
	inf["endless"] = true
	m._results = inf
	m._open(Menu.Mode.RESULTS)
	_draw_results(m, inf)


static func _draw_results(m: Menu, info: Dictionary) -> void:
	var L: float = Menu.L
	var mode_name := "Daily Endless" if info.get("daily", false) else ("Redline or bust" if info.get("redline", false) else "Endless")
	var head := "%s · %s" % [mode_name, ENDS.get(String(info.get("reason", "")), "Over")]
	if info.get("practice", false):
		head += " · Practice: back to a spot, so this run isn't kept"
	m._lab(head, Fonts.ui(600), 12, Color(0.75, 0.95, 1.0) if info.get("practice", false) else Menu.SOFT, Vector2(L, 92))
	var dist := float(info.get("dist", 0.0))
	m._lab(Store.fmt_m(dist), Fonts.ui(300), 110, Color.WHITE, Vector2(L - 8, 104))
	var prev := float(info.get("prev_best", 0.0))
	var bl := ""
	if dist > prev + 0.05 and prev > 0.0:
		bl = "New best · +%s" % Store.fmt_m(dist - prev)
	elif prev <= 0.0:
		bl = "Your first run"
	else:
		bl = "Your best %s" % Store.fmt_m(prev)
	m._lab(bl, Fonts.ui(500), 13, ME if dist > prev + 0.05 and prev > 0.0 else Menu.SOFT, Vector2(L, 252))
	var y := 290.0
	var secs := float(info.get("secs", 0.0))
	y = _trow(m, "Time", "%d:%05.2f" % [int(secs / 60.0), fmod(secs, 60.0)], L, y)
	y = _trow(m, "Stage", "%d" % (int(info.get("stage", 0)) + 1), L, y)
	# the board
	var k := Store.key(bool(info.get("redline", false)), bool(info.get("daily", false)), String(info.get("date", "")))
	var x := 760.0
	var w := 400.0
	m._lab("BOARD · " + mode_name.to_upper(), Fonts.mono(500), 9, Menu.DIM, Vector2(x, 110))
	m._rule(x, 126, w)
	var bd := _board(k, func():
		if m.mode == Menu.Mode.RESULTS and bool(m._results.get("endless", false)):
			m._open(Menu.Mode.RESULTS)
			_draw_results(m, m._results))
	_board_rows(m, bd, x, 138.0, w, 8, "Loading…" if bd.is_empty() else ("Nobody yet." if not bool(bd.get("offline", false)) else "The boards are out of reach. Your best is kept here."))
	# what next: New city (a fresh course) or Retry (this one); the Daily: Retry
	var yb := 568.0
	var first: Label
	if not info.get("daily", false):
		var e: Node = (Engine.get_main_loop() as SceneTree).root.get_node_or_null(^"Endless")
		first = m._row_big("New city", func():
			m.get_tree().paused = false
			if e:
				e.call("new_course"), Vector2(600, yb))
		var rt: Label = m._row_big("Retry", m._restart, Vector2(600 + first.get_minimum_size().x + 48, yb))
		rt.add_theme_color_override("font_color", Menu.SOFT)
	else:
		first = m._row_big("Retry", m._restart, Vector2(600, yb))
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
