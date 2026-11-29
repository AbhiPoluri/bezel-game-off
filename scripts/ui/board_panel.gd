class_name BoardPanel
extends Control
## The level's leaderboard on the results screen: the top 10 in one column down the right side,
## you marked, and your place under them when you're further down (owner 2026-11-25: "and the
## leaderboard on the right side"). The first time you finish it asks for your name instead (Boards.pick_name). Offline
## (no API, or it can't be reached) it shows your own best and says so. Menu.open_results places it
## with one call (BoardPanel.place) in Menu.RESULTS_BOARD; it keeps to that rect.

const ROWS := 10

var level := ""
var ticks := 0
var _edit: LineEdit
var _note: Label


## Adds the board to `parent` in `rect` (Menu.RESULTS_BOARD).
static func place(parent: Control, lv: String, run_ticks: int, rect: Rect2) -> BoardPanel:
	var p := BoardPanel.new()
	p.level = lv
	p.ticks = run_ticks
	p.position = rect.position
	p.size = rect.size
	p.mouse_filter = Control.MOUSE_FILTER_IGNORE
	parent.add_child(p)
	return p


func _ready() -> void:
	Boards.board_changed.connect(_on_board)
	Boards.name_changed.connect(_build)
	if Boards.has_name() and Boards.board_for(level).is_empty():
		Boards.refresh_board(level)
	_build()


func _on_board(lv: String) -> void:
	if lv == level:
		_build()


func _clear() -> void:
	for c in get_children():
		remove_child(c)
		c.queue_free()
	_edit = null


func _lab(text: String, font: Font, sz: int, col: Color, pos: Vector2, ax := 0.0) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_override("font", font)
	l.add_theme_font_size_override("font_size", sz)
	l.add_theme_color_override("font_color", col)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(l)
	l.position = pos - Vector2(l.get_minimum_size().x * ax, 0)
	return l


func _rule(y: float) -> void:
	var r := ColorRect.new()
	r.color = Menu.RULE
	r.position = Vector2(0, y)
	r.size = Vector2(size.x, 1)
	r.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(r)


func _build() -> void:
	_clear()
	if not Boards.has_name() or Boards.needs_sign_in():
		_name_entry()
		return
	var b := Boards.board_for(level)
	var best := Boards.local_best(level)
	_lab("BOARD", Fonts.mono(500), 9, Menu.DIM, Vector2(0, 0))
	var right := ""
	if not Boards.online() or bool(b.get("offline", false)):
		right = "offline · your best %s" % RunStats.fmt(int(best.get("ticks", ticks)))
	elif b.is_empty():
		right = "loading…"
	else:
		var you = b.get("you")
		var total := int(b.get("total", 0))
		if you is Dictionary and you.get("rank") != null:
			right = "you #%d of %d · %s" % [int(you["rank"]), total, RunStats.fmt(int(you.get("ticks", ticks)))]
		elif Boards.busy(level):
			right = "sending…"
		else:
			right = "%d runner%s" % [total, "" if total == 1 else "s"]
	_lab(right, Fonts.ui(500), 11, Menu.SOFT, Vector2(size.x, -2), 1.0)
	_rule(17)
	var top: Array = b.get("top", [])
	if top.is_empty():
		var msg := "Be the first on this board." if not bool(b.get("offline", true)) and Boards.online() else \
			"The boards are out of reach. Your best is kept here and goes up when they're back." if Boards.online() else \
			"Boards are off in this build. Your best and its ghost are kept here."
		var l := _lab(msg, Fonts.ui(400), 11, Menu.SOFT, Vector2(0, 26))
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		l.custom_minimum_size.x = size.x
		l.size.x = size.x
		return
	var me := Boards.full_name()
	var you = b.get("you")
	var your_rank := int(you.get("rank", 0)) if you is Dictionary and you.get("rank") != null else 0
	var n := mini(top.size(), ROWS)
	var below := your_rank > n  # (you're on the board, further down: your row after a gap)
	var pitch := clampf((size.y - 30.0) / float(n + (2 if below else 0)), 20.0, 36.0)
	var y := 28.0
	for i in n:
		var e: Dictionary = top[i]
		_entry(int(e.get("rank", i + 1)), String(e.get("name", "")), int(e.get("ticks", 0)), String(e.get("name", "")) == me, y)
		y += pitch
	if below:
		_lab("···", Fonts.mono(400), 10, Menu.DIM, Vector2(0, y))
		y += pitch
		_entry(your_rank, me, int(you.get("ticks", ticks)), true, y)


## A row of the board: its place, the name (its tag small after it, room permitting), the time at
## the right; yours in white with the gear-1 bar before it.
func _entry(rank: int, nm: String, t: int, mine: bool, y: float) -> void:
	var col := Color.WHITE if mine else Menu.SOFT
	_lab("%02d" % rank, Fonts.mono(400), 11, Color.WHITE if mine else Menu.DIM, Vector2(0, y + 2))
	var tl := _lab(RunStats.fmt(t), Fonts.ui(500), 14, col, Vector2(size.x, y), 1.0)
	var room := size.x - 34.0 - tl.get_minimum_size().x - 12.0  # name (and tag) must end before the time
	var nl := _lab(nm.get_slice("#", 0), Fonts.ui(600 if mine else 500), 14, col, Vector2(34, y))
	var natural := nl.get_minimum_size().x  # (before clipping: a clipped label's minimum is 0)
	if natural > room:
		nl.clip_text = true
		nl.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	nl.size.x = minf(natural, room)
	if nm.contains("#"):
		var tg := _lab("#" + nm.get_slice("#", 1), Fonts.mono(400), 9, Menu.DIM, Vector2(38 + nl.size.x, y + 4))
		tg.visible = nl.size.x + 4.0 + tg.get_minimum_size().x <= room
	if mine:
		var bar := ColorRect.new()
		bar.color = Tuning.band_color(0)
		bar.position = Vector2(-10, y + 3)
		bar.size = Vector2(2, 14)
		bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
		add_child(bar)


## First finish: a name for the boards and a password that keeps it yours (owner 2026-11-22: "should
## add a password when u set ur name"). The same pair on another computer signs that one in.
var _pass: LineEdit


func _field(placeholder: String, y: float, secret := false) -> LineEdit:
	var e := LineEdit.new()
	e.position = Vector2(0, y)
	e.size = Vector2(size.x, 34)
	e.placeholder_text = placeholder
	e.secret = secret
	e.add_theme_font_override("font", Fonts.ui(400))
	e.add_theme_font_size_override("font_size", 17)
	e.add_theme_color_override("font_color", Color.WHITE)
	e.add_theme_color_override("font_placeholder_color", Color(1, 1, 1, 0.3))
	e.add_theme_color_override("caret_color", Color.WHITE)
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(1, 1, 1, 0.06)
	sb.border_color = Color(1, 1, 1, 0.35)
	sb.border_width_bottom = 2
	sb.content_margin_left = 10
	sb.content_margin_right = 10
	e.add_theme_stylebox_override("normal", sb)
	var sf := sb.duplicate() as StyleBoxFlat
	sf.border_color = Color.WHITE
	e.add_theme_stylebox_override("focus", sf)
	e.gui_input.connect(func(ev: InputEvent):
		if ev is InputEventKey and ev.pressed and (ev as InputEventKey).keycode == KEY_ESCAPE:
			e.release_focus()
			e.accept_event())
	add_child(e)
	return e


func _name_entry() -> void:
	_lab("BOARD", Fonts.mono(500), 9, Menu.DIM, Vector2(0, 0))
	var on := Boards.online()
	_lab("Your name for the boards" if on else "Pick a name", Fonts.ui(500), 11, Menu.SOFT, Vector2(size.x, -2), 1.0)
	_rule(17)
	_edit = _field("your name", 28)
	_edit.max_length = Boards.NAME_MAX
	_edit.text = Boards.display_name()
	var y := 70.0
	_pass = null
	if on:
		_pass = _field("password", y, true)
		_pass.max_length = 64
		_edit.text_submitted.connect(func(_t): _pass.grab_focus())
		_pass.text_submitted.connect(func(_t): _save(_edit.text))
		y += 42.0
	else:
		_edit.text_submitted.connect(_save)
	var go := _lab("Save", Fonts.ui(500), 16, Color.WHITE, Vector2(0, y + 4))
	go.mouse_filter = Control.MOUSE_FILTER_STOP
	go.gui_input.connect(func(e: InputEvent):
		if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
			_save(_edit.text))
	var u := ColorRect.new()
	u.color = Color.WHITE
	u.position = go.position + Vector2(0, go.get_minimum_size().y + 2)
	u.size = Vector2(go.get_minimum_size().x, 1)
	u.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(u)
	var tip := "New name: this password keeps it yours. Already have one: type its password to use it here." if on \
		else "Kept on this computer: the boards are off in this build."
	_note = _lab(tip, Fonts.ui(400), 11, Menu.SOFT, Vector2(0, y + 34))
	_note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_note.custom_minimum_size.x = size.x
	_note.size.x = size.x
	(_edit if _edit.text == "" or _pass == null else _pass).grab_focus.call_deferred()


func _save(t: String) -> void:
	if _pass == null:
		if not Boards.pick_name(t):
			if _note:
				_note.text = "Letters, numbers, a space or two: at least one character."
			return
		Boards.refresh_board(level)
		return
	if _note:
		_note.text = "Checking…"
	Boards.claim(t, _pass.text, func(err: String):
		if err == "":
			# signed in: name_changed rebuilds this as the board; the waiting bests go up
			if not Boards.busy(level):
				Boards.refresh_board(level)
		elif is_instance_valid(_note):
			_note.text = err)
