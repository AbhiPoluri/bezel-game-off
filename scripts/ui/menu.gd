class_name Menu
extends CanvasLayer
## Title, pause, routes and results: the v2 mockups (qa/out/ui_mockup_v2/Pause, LevelSelect,
## Results) in the design system's type (docs/DESIGN_SYSTEM.md §3, §4, §6). Quiet: Inter, white
## and bone on the blurred, darkened frozen frame; band colour only in the band bars. Rows slide
## 8 px in 120 ms; nothing fades longer than 150 ms. The tree is paused while a screen is up.

enum Mode { NONE, TITLE, PAUSE, ROUTES, RESULTS, CARD, VERSUS, ACCOUNT, COOP, REPLAYS, DAILY, LOCKER, GUIDE }

const BONE := Color("#e6e4de")
const Mutators := preload("res://scripts/modes/mutators.gd")  ## twists: the Levels panel's ‹ Twist › row
const Escape := preload("res://scripts/modes/escape.gd")  ## Escape: the Challenge row's last chip, its own result
const EscapeMenu := preload("res://scripts/modes/escape_menu.gd")
const EscapeRun := preload("res://scripts/modes/escape_run.gd")
const DIM := Color(1, 1, 1, 0.55)
const SOFT := Color(1, 1, 1, 0.75)
const CONCRETE := Color("#8a8d91")
const RULE := Color(1, 1, 1, 0.14)
const L := 120.0  ## left edge of menus at the 720 base (v2)
const ROUTES_FILE := "res://data/routes.json"
const ROUTE_ROWS := 6  ## route rows that fit between the header and the footer (the list scrolls)
const RESULTS_BOARD := Rect2(760, 110, 400, 426)  ## the results screen's leaderboard (BoardPanel): the right side, down to the stats' foot

static var booted := false
## Tests and captures: transitions land at once (tests/ui_audit.gd sets it; tests/capture_bezel.gd seeks).
static var instant := false
const INK := Color("#0a0c10")  ## the flood screens' type and the bezel (owner 2026-11-26)

var level: Level
var mode := Mode.NONE
var _back: ColorRect
var _blur: ShaderMaterial
var _root: Control
var _rows: Array = []  ## [{node: Label, act: Callable, dash: Control, horiz: bool}]
var _sel := 0
var _routes: Array = []
## The generated cities behind the "City" entry (routes.json "menu": "city"): one is picked at
## random each time (owner 2026-11-20: "a few tutorial maps and our new generated ones chosen at
## random"). Entries with "menu": "tutorial" are listed; the rest are kept but hidden.
var _city_pool: Array = []
const RANDOM_CITY := "random:city"
const B2B_SET := "b2b:set"  ## Solo's Back to back row (scripts/modes/back_to_back.gd)
const Challenges := preload("res://scripts/modes/challenges.gd")  ## the Locker's This week
const EndlessMenu := preload("res://scripts/modes/endless_menu.gd")  ## Endless's row, panel, Daily tab, results
## Cities the player kept (owner: "add an option to save a city"): their paths, listed as their
## own routes above the random City entry.
const SAVED_CITIES := "user://saved_cities.json"
var _seed_pool: Array = []  ## every city a seed can open: the pool (the parked ones stay shut: 8272's route is broken, 2026-11-29)
var _seed_edit: LineEdit
var _seed_msg: Label
var _menu_routes: Array = []  ## routes.json's listed entries (before the saved cities)
static var _last_city := ""
var _route_sel := 0
var _route_first := 0  ## first route row shown (the list scrolls)
var _board_asked := {}  ## Levels: when each place's board was last asked for (ms)
static var _route_tab := "all"  ## the Levels tab: all, cities, saved, routes
var _route_opt := 0  ## which of the picked place's choices A / D changes (Tab steps)
var _routes_from := Mode.TITLE
var _was_captured := false
var _results := {}
var _dial: TitleRing
var _covered := false
var _card_lines: Array = []
var _card_i := 0
var _card_done: Callable
var _click: AudioStreamPlayer
## The settings screen, while it's up over the title or pause (the mode stays TITLE or PAUSE, so
## the music cue and the pause duck don't change under it).
var _settings: SettingsScreen
var _footer_lab: Label
var _footer_raw := ""
var _title_keys := []  ## [label, its keyboard text] for the title's key hints
## The bezel overlay (scripts/ui/bezel_fx.gd) between the backdrop and the screen's words, and the
## transition playing on it: a function of its time, run from _process (seekable for captures).
var _fx: BezelFx
var _tr_name := ""
var _tr_t := 0.0
var _tr_len := 0.0
var _tr_fn := Callable()
var _tr_done := Callable()
var _tr_cancel := Callable()
var _lifted: Control  ## the last screen's words, lifted out to leave while the new one comes in
var _ink := false  ## Levels: ink on the picked colour (the shared parts draw in ink)
const PICK_FLOOD := 0.26  ## a new pick's colour floods in this fast (the title flood stays slow)
var _lv_pick := "-"  ## the place last built on Levels (a new pick floods and nudges)
var _lv_col := Color(0, 0, 0, 0)
var _lv_rows: Array = []  ## Levels: each visible row's group (the stagger moves them)
var _lv_rest: Control  ## ...and everything else
var _pz_rows: Array = []  ## Pause: each row's group
var _pz_rest: Control
## The Levels glass (owner 2026-11-26: "not the stock world image"): a city's model (CityModel), Random
## city's turning through cities, or (routes, Back to back, Endless) the world behind.
var _gview: Control
var _gv_path := ""  ## what the glass shows: a city's path, RANDOM_CITY, or "" (the world)
var _gv_want := {}  ## a model asked for and not drawn yet: {path, col, marks}
var _gv_rand_t := 0.0
var _gv_a := 1.0
const GV_TURN := 2.5  ## s: Random city's next city
var _quiet_build := false  ## a transition builds the screen: no pick nudge of its own
var _diving := false  ## Run pressed: the Levels screen is leaving
var _dive_next := {}  ## the dive to hand over at the load: {col, r_out, ratio}
## The flood family past Levels (owner 2026-11-26: "make the same rework for daily coop 1v1 locker and
## settings"): each of those screens is a field in its title-ring colour with its words in ink and the
## ink ring at the right (_fl_geo), its glass showing something of that screen. Their old white-on-dark
## parts are redrawn in ink: _lab, _rule, _row, _select and _small_link map whites to ink while
## `_retone` is on, and _retone_tree does the rest (rects, outlines, boxes) once a screen is built.
var _retone := false
var _rg: Array = []  ## the ring's place on the screen that's up: [centre, r_out, r_in] (Levels too)
var _rc := Color(0, 0, 0, 0)  ## ...and its colour
var _fl_cols := {}  ## title item id -> its colour on the title ring (read when the title opens)
var _gv_on := false  ## a flood screen shows a model (_gv_set), as Levels' glass does
var _gv_rect := Rect2()  ## ...in this framed plate (empty: in the ring's glass)
var _fl_hints: Control  ## the key hints at the bottom left (a footer, drawn as Levels' keys)
var _hints_x := 43.0


func _ready() -> void:
	layer = 10
	process_mode = Node.PROCESS_MODE_ALWAYS
	add_to_group(&"bz_menu")  # (scripts/ui/quality.gd: the menus' own frame cap)
	Pad.device_changed.connect(_on_device)
	var all: Array = Level.routes_list()
	if not all.is_empty():
		var tagged := all.any(func(r): return (r as Dictionary).has("menu"))
		_menu_routes = all.filter(func(r): return String(r.get("menu", "")) == "tutorial") if tagged else all
		_seed_pool = all.filter(func(r): return String(r.get("menu", "")) == "city")
		_city_pool = all.filter(func(r): return String(r.get("menu", "")) == "city")
	_make_route_list()
	# (methods, not lambdas: a lambda on an autoload's signal outlived its level's menu)
	Versus.changed.connect(_on_versus_changed)
	Client.update_ready.connect(_on_update_ready)
	Client.webrtc_changed.connect(_on_webrtc_changed)
	Versus.online_changed.connect(_on_online_changed)
	Replays.changed.connect(_on_replays_changed)
	Boards.daily_changed.connect(_on_daily_changed)
	Coop.changed.connect(_on_coop_changed)
	Boards.save_synced.connect(_on_save_synced)
	Boards.account_changed.connect(_on_account_changed)
	Boards.board_changed.connect(func(lv: String):
		if mode == Mode.ROUTES and _route_sel < _routes.size() and String(_routes[_route_sel]["path"]) == lv:
			_build_routes())
	_back = ColorRect.new()
	_back.set_anchors_preset(Control.PRESET_FULL_RECT)
	_blur = ShaderMaterial.new()
	_blur.shader = preload("res://shaders/menu_blur.gdshader")
	_back.material = _blur
	# (it only draws: as a STOP control it swallowed every click on the title watch before the
	# menu's input saw it; owner: "make the watch clickable")
	_back.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_back)
	_fx = BezelFx.new()
	_fx.visible = false
	add_child(_fx)
	_gview = Control.new()  # (the Levels glass's city model: scripts/ui/city_model.gd)
	_gview.set_anchors_preset(Control.PRESET_FULL_RECT)
	_gview.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_gview)
	_root = Control.new()
	_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_root)
	_click = AudioStreamPlayer.new()
	if ResourceLoader.exists("res://assets/audio/ui_tick.wav"):
		_click.stream = load("res://assets/audio/ui_tick.wav")  # the title bezel's detent
	_click.volume_db = -24.0
	add_child(_click)
	_close()


## Hide the world behind the menu completely (black), e.g. while the level warms its shaders by
## looking from every checkpoint; uncover fades it back in.
## Counted: two warm-ups can cover at once (the route's hops and a lazy boot's title, Level), and the
## world shows again only when both are done.
var _cover_n := 0


func cover(on: bool) -> void:
	_cover_n = maxi(_cover_n + (1 if on else -1), 0)
	if not on and _cover_n > 0:
		return
	_covered = on
	if on:
		_blur.set_shader_parameter("dim", 0.0)
	elif mode == Mode.TITLE:
		var tw := create_tween()
		tw.set_pause_mode(Tween.TWEEN_PAUSE_PROCESS)
		tw.tween_method(func(v): _blur.set_shader_parameter("dim", v), 0.0, 0.36, 0.4)


func is_open() -> bool:
	return mode != Mode.NONE


# ======================================================================================
# Screens
# ======================================================================================

## Back to the title from a run (owner 2026-11-20: "theres no main menu button in game and in the
## end level screen"): the run resets behind it, held like at boot until Start.
func to_title() -> void:
	print("TRACE to_title from %s (%s)" % [level.route_path(), level.weather])
	if Versus.active():
		Versus.leave()  # (leaving a 1v1 from the pause menu)
	level._at_title = true
	level.restart()
	print("TRACE to_title restarted")
	open_title()
	print("TRACE to_title title open")


var _title_at := 0  ## when the title opened (ms): clicks this soon after are the last screen's


func open_title() -> void:
	BackToBack.stop()  # (the title ends a back-to-back set)
	_open(Mode.TITLE)
	_title_at = Time.get_ticks_msec()
	_settings = null
	_blur.set_shader_parameter("dim", 0.0 if _covered else 0.36)
	_blur.set_shader_parameter("desat", 0.55)
	_blur.set_shader_parameter("vignette", 0.75)
	# (owner 2026-11-22: "revamp the main menu, its too complex", then a sketch: the menu down the
	# left, a huge bezel at the right edge that turns to the pick; scripts/ui/title_ring.gd)
	_dial = TitleRing.new()
	_dial.set_anchors_preset(Control.PRESET_FULL_RECT)
	_dial.options = _title_options()
	for o in _dial.options:
		_fl_cols[String(o["id"])] = TitleRing._col(int(o.get("band", 0)))
	# a new player starts on the Gauntlet (only there for them); after a lesson, on Solo
	_dial.sel = clampi(_title_pick, 0, _dial.options.size() - 1) if _title_pick >= 0 else 0  # (new: the Gauntlet; after: Solo)
	_dial.hovered.connect(_title_select)
	_root.add_child(_dial)
	_lab("Bezel", Fonts.ui(600), 20, Color.WHITE, Vector2(48, 30))
	_lab("GAME OFF 2026 · SHIFT", Fonts.mono(500), 9, CONCRETE, Vector2(48, 58))
	var kx := 48.0
	_title_keys.clear()
	for k in [["W / S", "pick"], ["Enter", "go"]]:
		var key := _lab(Pad.prompt(k[0]), Fonts.mono(500), 9, Color.WHITE, Vector2(kx + 4, 686))
		_title_keys.append([key, k[0], null, null])
		var box := ReferenceRect.new()
		box.border_color = CONCRETE
		box.editor_only = false
		box.border_width = 1.0
		box.position = Vector2(kx, 685)
		box.size = Vector2(key.get_minimum_size().x + 8, key.get_minimum_size().y + 2)
		box.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_root.add_child(box)
		kx += box.size.x + 6
		var desc := _lab(k[1], Fonts.ui(400), 10, BONE, Vector2(kx, 686))
		kx += desc.get_minimum_size().x + 18
		_title_keys[-1][2] = box
		_title_keys[-1][3] = desc
	var vs := get_viewport().get_visible_rect().size
	# the account (owner 2026-11-22: "allow logins on the main menu so you can sync data")
	var acct := _lab(("%s  ·  account" % Boards.display_name()) if bool(Boards.call("_can_sync")) else "Sign in to sync", Fonts.ui(600), 13,
		Color.WHITE, Vector2(vs.x - 48.0, 34), 1.0)
	acct.mouse_filter = Control.MOUSE_FILTER_STOP
	acct.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	acct.gui_input.connect(func(e):
		if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
			open_account())
	_lab("Tab", Fonts.mono(500), 9, CONCRETE, Vector2(vs.x - 48.0, 54), 1.0)
	if Client.newer > 0 and Client.launcher() != "":
		# (the desktop client: a newer release is out; owner 2026-11-22, "auto detects and updates")
		var up := _lab("Update ready. Press U to restart and get it.", Fonts.ui(600), 13, Tuning.band_color(0),
			Vector2(vs.x - 48.0, 84), 1.0)
		up.mouse_filter = Control.MOUSE_FILTER_STOP
		up.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
		up.gui_input.connect(func(e):
			if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
				Client.restart())
	if not OS.has_feature("web"):
		var q := _lab("Quit", Fonts.ui(600), 13, BONE, Vector2(vs.x - 48.0 - 30.0, 684))
		q.mouse_filter = Control.MOUSE_FILTER_STOP
		q.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
		q.gui_input.connect(func(e):
			if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
				Client.quit_clean())
	_title_select(_dial.sel, true)


var _title_pick := -1  ## the item last picked, kept across Settings and back (-1: the default)


## The title's items (TitleRing): what each is, in plain words (owner: "unclear what to pick"; Cities
## dropped 2026-11-22, Play's list has the random city and the seed box).
func _on_versus_changed() -> void:
	if mode == Mode.VERSUS:
		if Versus.phase == "lobby" and get_viewport().gui_get_focus_owner() is LineEdit:
			return  # (typing a custom amount or a seed: a poll mustn't wipe the box)
		open_versus()
	elif mode == Mode.ACCOUNT:
		open_account()  # (the 1v1 record arrived)


func _on_update_ready() -> void:
	if mode == Mode.TITLE:
		open_title()


## Desktop co-op's library arrived (or couldn't): the Co-op screen follows.
func _on_webrtc_changed() -> void:
	if mode == Mode.COOP and not Coop.playing():
		open_coop()


func _on_coop_changed() -> void:
	if mode == Mode.COOP and Coop.in_lobby() and get_viewport().gui_get_focus_owner() is LineEdit:
		return  # (typing a seed or an amount in the lobby: a poll mustn't wipe the box)
	if mode == Mode.COOP:
		if Coop.playing() and level.route_path() == String(Coop.session.get("level", "")):
			resume()  # (in, and already in the session's level: run)
		elif not Coop.playing():
			open_coop()


## The account's saved cities and lessons arrived (Boards.sync_save): the lists follow.
func _on_save_synced() -> void:
	_make_route_list()
	if mode == Mode.ACCOUNT:
		open_account()  # ("Synced just now")
		return
	if mode == Mode.ROUTES:
		_build_routes()
	elif mode == Mode.TITLE and _dial and is_instance_valid(_dial):
		_dial.options = _title_options()
		_dial.refresh()


func _on_account_changed() -> void:
	if mode == Mode.ROUTES:
		_build_routes()
	elif mode == Mode.ACCOUNT:
		open_account()


func _title_options() -> Array:
	var bests := RunStats.load_bests()
	var ob: Dictionary = bests.get("res://levels/overpass.tscn", {})
	var ot := int(ob.get("ticks", 0))
	var orank := int(ob.get("rank", -1))
	var n_done := Level.wings_done().size()
	var n_saved := saved_cities().size()
	var go := Pad.prompt("Enter").to_upper()
	# (the Gauntlet only for someone new, owner 2026-11-23: "only show gauntlet on main menu if new";
	# after a lesson it's in Solo with the levels)
	return _ring_colours(([
		{"id": "gauntlet", "label": "Gauntlet", "band": 0, "title": "The Gauntlet",
			"line": "Learn the moves, one short lesson at a time.",
			"detail": "", "action": "%s TO START" % go, "tag": "Start here"},
	] if n_done == 0 else []) + [
		# (owner 2026-11-29: a written tutorial, the Gauntlet's alternative: scripts/ui/guide_screen.gd)
		{"id": "guide", "label": "How to play", "band": -1, "title": "How to play",
			"line": "Controls, moves, gears and modes, written down. Read it instead of the Gauntlet, or after.",
			"detail": "", "action": "%s TO READ" % go},
		{"id": "play", "label": "Solo", "band": 1, "title": "Levels",
			"line": "Pick a level: Overpass, a random city, your saved cities, or type a seed.",
			"detail": ("%d saved %s" % [n_saved, "city" if n_saved == 1 else "cities"]) if n_saved > 0 else "",
			"action": "%s TO CHOOSE" % go},
		{"id": "daily", "label": "Daily", "band": 0, "title": "Daily city",
			"line": "One city for everyone today, with its own board. A new one at midnight Pacific.",
			"detail": _daily_detail(), "action": "%s TO OPEN" % go},
		{"id": "coop", "label": "Co-op", "band": 2, "title": "Co-op",
			"line": "Run a level with a friend, as many times as you like. You see each other running live.",
			"detail": "", "action": "%s TO OPEN" % go},
		{"id": "versus", "label": "1v1", "band": 3, "title": "1v1",
			"line": "Race someone through three cities, best of three. Find a match, or play a friend with a room code.",
			"detail": "", "action": "%s TO RACE" % go},
		{"id": "locker", "label": "Locker", "band": -1, "title": "Locker",
			"line": "Gloves, hats, watches and trails. Cases come from playing.",
			"detail": ("%d case%s to open" % [Cosmetics.cases, "" if Cosmetics.cases == 1 else "s"]) if Cosmetics.cases > 0 else "", "action": "%s TO OPEN" % go},
		{"id": "settings", "label": "Settings", "band": -1, "title": "Settings",
			"line": "Controls, sound and video.", "detail": "", "action": "%s TO OPEN" % go},
	] + ([] if OS.has_feature("web") else [
		# (the desktop builds: owner 2026-11-22, "need an exit button on the desktop client")
		{"id": "quit", "label": "Quit", "band": -1, "title": "Quit",
			"line": "Close Bezel. Your times and saves are kept.", "detail": "", "action": "%s TO QUIT" % go},
	]))


## The title bezel's sections (owner 2026-11-25: "fix the section colors on the main menu"): every
## section a gear colour, and no two sections side by side alike (the bezel is a ring, so the last
## meets the first). The modes keep their own colours; Locker, Settings and Quit (band -1) take the
## first gear colour their neighbours don't have, in the order yellow, cyan, violet, red.
static func _ring_colours(items: Array) -> Array:
	var n := items.size()
	for i in n:
		if int(items[i].get("band", -1)) >= 0:
			continue
		var prev := int(items[(i - 1 + n) % n].get("band", -1))
		var next := int(items[(i + 1) % n].get("band", -1))
		for b in [1, 0, 2, 3]:
			if b != prev and b != next:
				items[i]["band"] = b
				break
	return items


func _title_select(i: int, quiet := false) -> void:
	if _dial == null:
		return
	if i != _dial.sel and not quiet and _click.stream:
		_click.play()
	_dial.set_sel(i)
	_title_pick = i
	_dial.refresh()


func _route_of(path: String) -> int:
	for i in _routes.size():
		if String(_routes[i]["path"]) == path:
			return i
	return -1


func _title_accept() -> void:
	match String(_dial.options[_dial.sel]["id"]):
		"gauntlet": _start_route(_route_of("res://data/maps/gauntlet.json"))
		"play": _title_to_levels()   # (owner: "play should open a menu to choose from saved and other levels")
		"versus": _title_flood(open_versus)  # (the flood family: each floods out of its quarter of the ring)
		"coop": _title_flood(open_coop)
		"daily": _title_flood(open_daily)
		"quit": Client.quit_clean()
		"settings": _title_flood(open_settings)
		"locker": _title_flood(open_locker)
		"guide": _title_flood(open_guide)


## A click: on a menu row, it goes (hovering already picked it); on the bezel, the picked one goes.
func _title_click(at: Vector2) -> void:
	var i := _dial.pick(at)
	if i == -2:
		_title_accept()
	elif i >= 0:
		_title_select(i)
		_title_accept()


## Up/down (W/S, or Q/E, left/right) move down the list; Enter goes.
func _title_input(k: int) -> void:
	if k == KEY_TAB:
		open_account()
		return
	if k == KEY_U and Client.newer > 0:
		Client.restart()
		return
	if k in [KEY_S, KEY_DOWN, KEY_E, KEY_D, KEY_RIGHT]:
		_turn(1)
	elif k in [KEY_W, KEY_UP, KEY_Q, KEY_A, KEY_LEFT]:
		_turn(-1)
	elif k in [KEY_ENTER, KEY_KP_ENTER, KEY_SPACE]:
		_title_accept()


func _turn(dir: int) -> void:
	_title_select(wrapi(_dial.sel + dir, 0, _dial.options.size()))


## A story card between routes (owner: exposition goes between levels): a near-black frame, one
## line at a time with its speaker's portrait, a key to advance; then `done` runs. Esc skips.
func open_card(lines: Array, done: Callable) -> void:
	_card_lines = lines
	_card_i = 0
	_card_done = done
	_open(Mode.CARD)
	_blur.set_shader_parameter("dim", 0.06)
	_blur.set_shader_parameter("desat", 1.0)
	_blur.set_shader_parameter("vignette", 0.6)
	_show_card_line()


func _show_card_line() -> void:
	_clear_root()
	var line: Array = _card_lines[_card_i]
	var voice := String(line[0]).to_lower()
	var text := String(line[1])
	# Laid out on the 1280x720 base, centred in whatever the screen's shape is (the stretch
	# aspect is "expand": wider or taller screens get more canvas, not black bars).
	var vs := get_viewport().get_visible_rect().size
	var o := ((vs - Vector2(1280, 720)) * 0.5).max(Vector2.ZERO)
	var p := Portrait.new()
	p.position = o + Vector2(300, 250)
	p.size = Vector2(150, 170)
	_root.add_child(p)
	p.speak("wren" if voice == "wren" else "dispatch")
	var x := o.x + 480.0
	if voice == "wren":
		_lab("— wren", Fonts.mono(400), 12, Color("#f2e7c9", 0.75), Vector2(x, o.y + 262))
		var l := _lab(text.to_lower(), Fonts.mono(400), 20, Color("#f2e7c9"), Vector2(x, o.y + 286))
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		l.custom_minimum_size.x = 520
		l.size.x = 520
	else:
		var tag := _lab("DISPATCH", Fonts.ui(700), 11, Color("#050506"), Vector2(x + 6, o.y + 262))
		var plate := ColorRect.new()
		plate.color = Color.WHITE
		plate.position = Vector2(x, o.y + 260)
		plate.size = Vector2(tag.get_minimum_size().x + 12, tag.get_minimum_size().y + 2)
		_root.add_child(plate)
		_root.move_child(plate, tag.get_index())
		var l := _lab(text, Fonts.ui(400), 22, Color.WHITE, Vector2(x, o.y + 286))
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		l.custom_minimum_size.x = 520
		l.size.x = 520
	_footer("Space · continue      Esc · skip")
	var dots := ""
	for i in _card_lines.size():
		dots += "●  " if i == _card_i else "○  "
	_lab(dots.strip_edges(), Fonts.ui(400), 10, SOFT, Vector2(vs.x - 120, vs.y - 56), 1.0)


func _card_next(skip := false) -> void:
	_card_i += 1
	if skip or _card_i >= _card_lines.size():
		_close()
		get_tree().paused = false
		if _card_done.is_valid():
			_card_done.call()
		return
	_show_card_line()


## Settings, over the title or the pause screen; Esc goes back to where it came from.
## (the flood family, owner 2026-11-26: a field in Settings' colour, the rows in ink, the ink ring's glass
## onto the live world behind, so a look or a filter shows in it as it's changed; from the pause, the
## colour floods out of the pause's ring as it moves over)
func open_settings(page := 0) -> void:
	var from := mode
	var from_pause := from == Mode.PAUSE and _fx.visible and _settings == null
	var pz := [_fx.centre, _fx.r_out, _fx.r_in, _fx.segs.duplicate(), _fx.seg_start]
	_tr_stop()
	_clear_root()
	_dial = null
	_gv_on = false
	_back.visible = true
	var back: Callable = open_pause
	if from == Mode.TITLE:
		back = _levels_to_title
	elif from == Mode.RESULTS:
		back = func() -> void: open_results(_results)
	_settings = SettingsScreen.new(self, back, page)
	_settings.open()
	if from_pause and not instant:
		_pause_to_settings(pz)


## Settings' overlay (SettingsScreen.build, every rebuild; concept 3): a bone field, a strip of Settings'
## colour down the left for the pages, and a tall window cut in the field at the right onto the world
## behind (the title's city, or the run paused), live: a look, a filter or the quality shows in it.
func _fl_settings(_page: int) -> void:
	var vs := _vs()
	_fl_scene(BONE, Vector2(110, vs.y * 0.5))
	_ink_plate(Vector2.ZERO, Vector2(220, vs.y), _fl_colour("settings"), 0)
	_hints_x = 267.0
	var wr := Rect2(vs.x - 380.0, 74.0, 347.0, vs.y - 148.0)
	_fx.win = wr
	_fx.apply()
	var fr := _ink_plate(wr.position - Vector2(8, 8), wr.size + Vector2(16, 16), Color(0, 0, 0, 0), 2, INK)
	(fr.get_theme_stylebox("panel") as StyleBoxFlat).set_border_width_all(8)
	_lab("LIVE · " + ("YOUR RUN, PAUSED" if mode == Mode.PAUSE else ("THE CITY BEHIND THE MENU" if mode == Mode.TITLE else "THE WORLD BEHIND")), Fonts.mono(500), 9, _inkc(0.6), Vector2(wr.position.x, wr.end.y + 14))
	if _tr_name == "":
		_look(0.0, 1.0, 0.0, 0.0)  # (the window shows the world as it is)


## Pause -> Settings: the ring leaves the pause's place for Settings', its gear colours going to ink,
## and Settings' colour floods out of it over the pause's ink.
func _pause_to_settings(pz: Array) -> void:
	var g := _rg
	var col := _rc
	_fx.land_flood()
	_fx.segs = pz[3]
	_fx.seg_start = pz[4]
	_fx.flood_col = col
	_play("settings_in", 0.75, func(t: float):
		var f := BezelFx.io(BezelFx.seg(t, 0.0, 0.55))
		_fx.centre = (pz[0] as Vector2).lerp(g[0], f)
		_fx.r_out = lerpf(pz[1], g[1], f)
		_fx.r_in = lerpf(pz[2], g[2], f)
		_fx.seg_mix = 1.0 - BezelFx.seg(t, 0.1, 0.35)
		_fx.field = col if f >= 1.0 else INK
		_fx.flood_c = _fx.centre
		_fx.flood_r = 0.0 if f >= 1.0 else lerpf(_fx.r_in, _fx.cover_r(_fx.centre), f)
		var mk := BezelFx.seg(t, 0.45, 0.3)
		_fx.ticks_a = mk
		_fx.notch_a = mk
		_fx.accent = Color(_rc, mk)
		_look(0.0, lerpf(0.72, 0.86, f), lerpf(0.5, 0.12, f), 0.0)
		_fl_enter(t - 0.3)
		_fx.apply(), func():
			_fx.field = _rc
			_fx.flood_r = 0.0
			_fx.seg_mix = 0.0)


func open_pause() -> void:
	# The pause (owner 2026-11-26, mockup transitions "pause2"): the run slides into a huge glass cut
	# off by the right edge, frozen and a little grey; the bezel in the four gear colours, the one you
	# were in lit and turned to face the menu; on the left the place, "Paused", the run in one line,
	# then the whole menu big.
	var was := mode
	_open(Mode.PAUSE)
	_settings = null
	var vs := _vs()
	var band := clampi(Dims.dim(), 0, 3)
	var bcol := Tuning.band_color(band)
	_pz_rows.clear()
	var base := _root
	_pz_rest = _group()
	_root = _pz_rest
	var st := level.stats
	var rk: Array = RunStats.RANKS[st.live_rank(level.player.flow)]
	_lab("%s  ·  %s %s" % [_route_name(), rk[0], rk[1]], Fonts.ui(600), 15, Color("#9aa2ad"), Vector2(80, 66))
	_lab("Paused", Fonts.ui(700), 64, Color.WHITE, Vector2(77, 84))
	# the run, in one line
	var best := RunStats.best_for(level.route_path())
	var info := [["Time", RunStats.fmt(level.run_ticks), Color.WHITE]]
	var cps := level.checkpoint_progress()
	if cps.y > 0:
		info.append(["Checkpoint", "%d / %d" % [cps.x, cps.y], Color.WHITE])
	info.append(["Best", RunStats.fmt(best) if best > 0 else "—", Color.WHITE])
	var pace := _pace()
	if pace != INF:
		info.append(["Pace", ("−%.2f" % absf(pace)) if pace < 0.0 else "+%.2f" % pace, bcol if pace <= 0.0 else Color("#c9ced6")])
	var ix := 82.0
	for it in info:
		var kl := _lab(String(it[0]), Fonts.ui(600), 16, Color("#7d858f"), Vector2(ix, 168))
		ix += kl.get_minimum_size().x + 7.0
		var vl := _lab(String(it[1]), Fonts.ui(600), 16, it[2], Vector2(ix, 168))
		ix += vl.get_minimum_size().x + 20.0
	_key_hints([["Esc", "resume"], ["R", "restart"], ["Enter", "select"]], Vector2(80, vs.y - 47), Color("#b9c0c9"))
	_root = base
	var rows := [["Resume", resume.bind(true)], ["Restart", _restart]]
	# (no Last checkpoint: owner 2026-11-30, "last checkpoint button is useless")
	if not Versus.in_round():
		rows.append(["Photo mode", open_photo])  # (owner 2026-11-23: "photo mode sure")
	var save_ref := []
	if _in_city():
		rows.append([_save_label(), _toggle_save.bind(save_ref)])
	var quiet := []  ## the ways out, quieter
	if Coop.playing():
		# (co-op: the level's the session's; leaving it ends the session. Owner 2026-11-24: "the pause
		# menu in a coop game as the host is a mess": the list stays short; the code, the lock and each
		# friend (watch, remove) are in the Co-op panel)
		var ko_on: bool = Coop.ko.active()
		if Coop.is_host() and not Coop.connected().is_empty() and not Coop.racing() and not ko_on:
			rows.append(["Start a race", func():
				resume()
				Coop.start_race()])
		if Coop.spectating() and not Coop.ko.me_out():
			rows.append(["Stop watching", func():
				resume()
				Coop.end_spectate()
				if not Coop.racing():
					level.restart()])
		if ko_on and Coop.ko.am_boss():
			rows.append(["End knockout", func():
				resume()
				Coop.ko.end_game()])
		if not ko_on:
			rows.append(["Change level", func():
				_coop_switch = true
				_open_routes(Mode.PAUSE)])
		rows.append_array([["Settings", open_settings],
			["Leave co-op", func():
				Coop.leave()
				to_title()]])
		quiet.append("Leave co-op")
	else:
		rows.append_array([["Levels", _open_routes.bind(Mode.PAUSE)], ["Settings", open_settings], ["Main menu", to_title]])
		quiet.append("Main menu")
	if not OS.has_feature("web"):
		rows.append(["Quit game", func(): Client.quit_clean()])
		quiet.append("Quit game")
	var top := 214.0
	var step := clampf((vs.y - 74.0 - top) / rows.size(), 30.0, 45.0)
	var fs := int(round(step * 0.56))
	var fs_on := int(round(step * 0.78))
	var y := top
	for r in rows:
		var rc := _group(Vector2(0, y))
		_pz_rows.append(rc)
		_root = rc
		var lab := _prow(String(r[0]), r[1], step, fs, fs_on, Color("#6d747e") if quiet.has(r[0]) else Color("#aab1bb"), bcol)
		_root = base
		if r[0] == _save_label() and _in_city():
			save_ref.append(lab)
		y += step
	if Coop.playing():
		_root = _pz_rest
		_coop_panel(330.0, top + 4.0, minf(_pz_geo()[0].x - _pz_geo()[1] - 360.0, 300.0))
		_root = base
	_select(0)
	_pz_scene(was == Mode.NONE)


## The pause's rows: big, the picked one bigger and bold (no dot: owner 2026-11-30). Inside the
## row's group at (0, 0); `step` tall.
func _prow(text: String, act: Callable, step: float, fs: int, fs_on: int, col: Color, dot_col: Color) -> Label:
	var l := _lab(text, Fonts.ui(500), fs, col, Vector2(80, 0))
	l.mouse_filter = Control.MOUSE_FILTER_STOP
	var dot := Panel.new()
	var sb := StyleBoxFlat.new()
	sb.bg_color = dot_col
	sb.set_corner_radius_all(6)
	dot.add_theme_stylebox_override("panel", sb)
	dot.size = Vector2(12, 12)
	dot.position = Vector2(80 - 23, step * 0.5 - 6.0)
	dot.mouse_filter = Control.MOUSE_FILTER_IGNORE
	dot.visible = false
	_root.add_child(dot)
	l.gui_input.connect(_row_hit.bind(_rows.size()))
	_rows.append({"node": l, "act": act, "dash": dot, "horiz": false, "x": 80.0, "big": true, "fs": fs, "fs_on": fs_on, "col": col, "step": step})
	return l


## Pace against your best at the last checkpoint passed (s, negative: ahead), or INF when there's
## nothing to compare.
func _pace() -> float:
	var mine: Array = level.stats.cp_ticks
	var theirs := RunStats.best_splits_for(level.route_path())
	var i := mini(mine.size(), theirs.size()) - 1
	if i < 0:
		return INF
	return (float(mine[i]) - float(theirs[i])) / 120.0


## The overlay for the pause: ink round a huge glass at the right, the bezel in the four gear
## colours (the one you were in lit, facing the menu). `enter`: the run slides into the glass.
func _pz_scene(enter: bool) -> void:
	var g := _pz_geo()
	var vs := _vs()
	var band := clampi(Dims.dim(), 0, 3)
	_back.visible = true
	_fx.visible = true
	_fx.size = vs
	_fx.field = INK
	_fx.flood_r = 0.0
	_fx.ring_col = INK
	_fx.glass = Color(0, 0, 0, 0)
	_fx.ticks_a = 0.0
	_fx.notch_a = 0.0
	_fx.accent = Color(0, 0, 0, 0)
	var segs := []
	for i in 4:
		var c := Tuning.band_color(i)
		segs.append(c if i == band else Color(c, 0.33))
	_fx.segs = segs
	_fx.seg_start = 135.0 - 90.0 * band
	_fx.seg_mix = 1.0
	_blur.set_shader_parameter("amount", 1.0)
	var c0 := vs * 0.5
	var r_cov := _fx.cover_r(c0) / 0.91 + 6.0
	var set_k := func(k: float) -> void:
		_fx.centre = c0.lerp(g[0], k)
		_fx.r_out = lerpf(r_cov, g[1], k)
		_fx.r_in = _fx.r_out * 0.91
		_look(0.0, lerpf(1.0, 0.72, k), lerpf(0.0, 0.5, k), 0.0)
		_fx.apply()
	if not enter:
		set_k.call(1.0)
		return
	_play("pause", 1.15, func(t: float):
		set_k.call(BezelFx.io(BezelFx.seg(t, 0.0, 0.6)))
		if is_instance_valid(_pz_rest):
			var h := BezelFx.oc(BezelFx.seg(t, 0.25, 0.42))
			_pz_rest.modulate.a = h
			_pz_rest.position.x = -20.0 * (1.0 - h)
		for i in _pz_rows.size():
			var rc: Control = _pz_rows[i]
			if is_instance_valid(rc):
				var e := BezelFx.oc(BezelFx.seg(t, 0.4 + i * 0.045, 0.42))
				rc.modulate.a = e
				rc.position.x = -27.0 * (1.0 - e))


## The pause menu's Co-op panel: the code (copy, and the host's lock), then each friend: watch them,
## and the host can remove them.
func _coop_panel(x: float, y: float, w := 360.0) -> void:
	_lab("Co-op · %s%s" % [Coop.code(), "  · locked" if Coop.locked() else ""], Fonts.ui(600), 10, SOFT, Vector2(x, y))
	_rule(x, y + 27, w)
	var cy := y + 28.0
	var lx := x + w
	lx -= _small_link("Copy code", Vector2(lx, y - 1), func(): DisplayServer.clipboard_set(Coop.code())) + 16.0
	if Coop.is_host():
		_small_link("Unlock" if Coop.locked() else "Lock", Vector2(lx, y - 1), func():
			Coop.set_locked(not Coop.locked())
			open_pause())
	var friends: Array = Coop.connected()
	if friends.is_empty():
		_lab("No one else here yet. Send them the code.", Fonts.ui(500), 12, DIM, Vector2(x, cy + 13))
		return
	for p in friends:
		var who: String = p.name
		_lab(who, Fonts.ui(600), 14, Color.WHITE, Vector2(x, cy + 11))
		var rx := x + w
		if Coop.is_host():
			rx -= _small_link("Remove", Vector2(rx, cy + 13), func():
				Coop.remove(who)
				open_pause()) + 16.0
		_small_link("Watch", Vector2(rx, cy + 13), func():
			resume()
			Coop.spectate(who))
		_rule(x, cy + 44, w)
		cy += 44.0


## A quiet clickable word, right-aligned on at.x. Returns its width.
func _small_link(text: String, at: Vector2, act: Callable) -> float:
	var l := _lab(text, Fonts.ui(600), 12, SOFT, at, 1.0)
	l.mouse_filter = Control.MOUSE_FILTER_STOP
	l.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	var c_on := _tone(Color.WHITE)
	var c_off := _tone(SOFT)
	l.mouse_entered.connect(func(): l.add_theme_color_override("font_color", c_on))
	l.mouse_exited.connect(func(): l.add_theme_color_override("font_color", c_off))
	l.gui_input.connect(func(e):
		if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
			get_viewport().set_input_as_handled()
			act.call())
	return l.get_minimum_size().x


func _open_routes(from: Mode) -> void:
	_routes_from = from
	_open(Mode.ROUTES)
	_lv_pick = "-"
	_route_sel = clampi(_route_index(), 0, maxi(_routes.size() - 1, 0))
	_build_routes()
	# (every row's model starts being made now, the ones near the pick first: a hover finds it ready)
	var near := _routes.duplicate()
	near.sort_custom(func(a, b): return absi(_routes.find(a) - _route_sel) < absi(_routes.find(b) - _route_sel))
	var asked := 0
	for r in near:
		var pth := String(r.get("path", ""))
		if asked < CityModel.KEEP - 1 and CityModel.can_draw(pth) and CityModel.file_for(pth) != "":  # (a downloaded city's waits for its hover)
			CityModel.texture(get_tree(), pth, _lv_colour(r), true)
			asked += 1


func _build_routes() -> void:
	# The Levels screen, the flood (owner 2026-11-26, mockup ui_lab/levels/c_flood): the whole screen
	# a flat field in the picked place's colour; on the right a big ink bezel whose glass shows the
	# world behind, the place's number in it; on the left the list in ink, the pick big and bold, then
	# what it is and its choices; Run as a black slab bottom right; the ghosts top right, the tabs top
	# left, the keys bottom left. (Before: owner 2026-11-23 "level pick ui is getting bad": tabs over
	# the list, a panel for the picked place with its own choices; all kept, re-laid out.)
	_clear_root()
	_ink = true
	_lv_rows.clear()
	var base := _root
	var vs := _vs()
	var bests := RunStats.load_bests()
	var tabs := _route_tabs()
	if not tabs.any(func(tb): return tb[0] == _route_tab):
		_route_tab = "all"
	var rows := _tab_rows()
	if not rows.has(_route_sel) and not rows.is_empty():
		_route_sel = rows[0]
	var pr: Dictionary = _routes[_route_sel] if not rows.is_empty() and _route_sel < _routes.size() else {}
	var col := _lv_colour(pr)
	var path := String(pr.get("path", ""))
	_ink_k = 1.0 if col.get_luminance() > 0.5 else 1.45
	var newpick := path != _lv_pick
	_lv_pick = path
	_lv_scene(col, rows.size(), maxi(rows.find(_route_sel), 0))
	_gv_set(path, col)
	var g := _lv_geo()
	_lv_rest = _group()
	var list := _group()
	_root = _lv_rest
	# the head: where you are and the way back, the tabs
	var back_to := "Esc back to pause" if _routes_from == Mode.PAUSE else ("Esc back to the results" if _routes_from == Mode.RESULTS else "Esc back to menu")
	if _coop_pick or _coop_switch:
		back_to = "Pick the level for co-op  ·  Esc back"
	var hl := _lab("Levels", Fonts.ui(600), 12, INK, Vector2(43, 34))
	_lab("·  " + back_to, Fonts.ui(400), 12, _inkc(0.65), Vector2(43 + hl.get_minimum_size().x + 6, 34))
	var tx := 43.0
	for tb in tabs:
		var on: bool = tb[0] == _route_tab
		var tl := _lab(String(tb[1]), Fonts.ui(600 if on else 500), 13, INK if on else _inkc(0.55), Vector2(tx, 60))
		if on:
			var u := ColorRect.new()
			u.color = INK
			u.position = Vector2(tx, 81)
			u.size = Vector2(tl.get_minimum_size().x, 2)
			u.mouse_filter = Control.MOUSE_FILTER_IGNORE
			_root.add_child(u)
		var hit_t := Control.new()
		hit_t.position = Vector2(tx - 6, 54)
		hit_t.size = Vector2(tl.get_minimum_size().x + 12, 32)
		hit_t.mouse_filter = Control.MOUSE_FILTER_STOP
		hit_t.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
		var tid: String = tb[0]
		hit_t.gui_input.connect(func(e):
			if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
				get_viewport().set_input_as_handled()
				_set_tab(tid))
		_root.add_child(hit_t)
		tx += tl.get_minimum_size().x + 18.0
	# the list: a window that keeps the selection in view
	var n := rows.size()
	var at := rows.find(_route_sel)
	if at < _route_first:
		_route_first = at
	elif at >= _route_first + ROUTE_ROWS:
		_route_first = at - ROUTE_ROWS + 1
	_route_first = clampi(_route_first, 0, maxi(n - ROUTE_ROWS, 0))
	if n > ROUTE_ROWS:
		_lab("%d–%d of %d" % [_route_first + 1, mini(_route_first + ROUTE_ROWS, n), n], Fonts.ui(500), 11, _inkc(0.55), Vector2(tx + 8, 62))
	var list_w := minf(g[0].x - g[1] - 70.0, 520.0)
	var y := 120.0
	_root = list
	for j in range(_route_first, mini(_route_first + ROUTE_ROWS, n)):
		var i: int = rows[j]
		var r: Dictionary = _routes[i]
		var on := i == _route_sel
		var h := 73.0 if on else 43.0
		var rc := _group(Vector2(0, y))
		_lv_rows.append(rc)
		_root = rc
		var name_l := _lab(_route_label(r), Fonts.ui(700 if on else 600), 50 if on else 23, INK if on else _inkc(0.45), Vector2(43, 0))
		name_l.position.y = (h - name_l.get_minimum_size().y) * 0.5
		if on:
			name_l.add_theme_constant_override("outline_size", 0)
		# (saved and cleared after the name, with the time: owner 2026-11-24, "saved cities don't say
		# saved or cleared anymore")
		var bits := []
		if bool(r.get("saved", false)):
			bits.append("Saved")
		var pth := String(r["path"])
		var right := _route_stat(r, bests)
		var cleared := pth != RANDOM_CITY and pth != B2B_SET and pth != EndlessMenu.ROW and Boards.best_anywhere(pth, int(bests.get(pth, {}).get("ticks", 0))) > 0
		if cleared:
			bits.append("Cleared")
		if not on and String(right[0]) not in ["", "—"]:
			bits.append(String(right[0]) + (" · %s" % right[1] if String(right[1]) != "" else ""))
		if not bits.is_empty():
			var tg := _lab("  ·  ".join(bits), Fonts.ui(600), 11, _inkc(0.72 if on else 0.55),
				Vector2(43 + name_l.get_minimum_size().x + 12.0, 0))
			tg.position.y = name_l.position.y + name_l.get_minimum_size().y * 0.5 - tg.get_minimum_size().y * 0.5 + (6.0 if on else 1.0)
		var hit := Control.new()
		hit.position = Vector2(43, 0)
		hit.size = Vector2(list_w, h)
		hit.mouse_filter = Control.MOUSE_FILTER_STOP
		hit.gui_input.connect(_route_hit.bind(i))
		_root.add_child(hit)
		if on and newpick and _tr_name == "" and not instant and not _quiet_build:
			# (the pick nudges in from the left)
			rc.position.x = -12.0
			rc.modulate.a = 0.7
			var tw := rc.create_tween().set_parallel()
			tw.set_pause_mode(Tween.TWEEN_PAUSE_PROCESS)
			tw.tween_property(rc, "position:x", 0.0, 0.14).set_trans(Tween.TRANS_CUBIC).set_ease(Tween.EASE_OUT)
			tw.tween_property(rc, "modulate:a", 1.0, 0.14)
		_root = list
		y += h
	_root = _lv_rest
	if rows.is_empty():
		_lab("Nothing here yet.", Fonts.ui(500), 16, _inkc(0.7), Vector2(43, 130))
	elif _route_sel < _routes.size():
		_place_panel(_routes[_route_sel], bests, newpick)
	# the ghosts, top right (the same switches as Settings, World)
	var gx := vs.x - 43.0
	for gh in [["video/ghosts", "The #1"], ["video/ghost_mine", "Your best"]]:
		var gk: String = gh[0]
		gx -= _ink_chip(String(gh[1]), bool(Settings.get_value(gk)), Vector2(gx, 30), func():
			Settings.set_value(gk, not bool(Settings.get_value(gk)))
			_build_routes(), true) + 6.0
	_lab("Race", Fonts.ui(500), 12, _inkc(0.65), Vector2(gx - 4, 34), 1.0)
	# the keys, bottom left
	var keys := [["W / S", "place"], ["A / D", "change"], ["Tab", "next choice"], ["Enter", "run"], ["Esc", "back"]]
	if not pr.is_empty() and bool(pr.get("saved", false)):
		keys.append(["X", "remove"])
	_key_hints(keys, Vector2(43, vs.y - 47), INK)
	_root = base
	if _tr_fn.is_valid():
		_tr_fn.call(minf(_tr_t, _tr_len))  # (a rebuild mid-transition keeps its place)


## A dark full-screen backing for a screen of its own (the HUD and the run behind stay out of the way).
func _shade() -> void:
	if _retone:
		return  # (a flood screen: the field is its backing)
	var sh := ColorRect.new()
	sh.color = Color(0.02, 0.025, 0.035, 0.86)
	sh.size = get_viewport().get_visible_rect().size
	sh.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(sh)
	_root.move_child(sh, 0)


## The Levels tabs: [id, label]. Saved cities are in Cities, after Random city and Back to back
## (owner 2026-11-23: "put the saved in the lists with the cities").
func _route_tabs() -> Array:
	return [["all", "All"], ["cities", "Cities"], ["routes", "Routes"]]


func _route_kind(r: Dictionary) -> String:
	var p := String(r["path"])
	if bool(r.get("saved", false)) or p == RANDOM_CITY or p == B2B_SET or p == EndlessMenu.ROW:
		return "cities"
	return "routes"


## The _routes indices the current tab shows (no Back to back while picking a co-op level).
func _tab_rows() -> Array:
	var out := []
	for i in _routes.size():
		var r: Dictionary = _routes[i]
		if String(r["path"]) in [B2B_SET, EndlessMenu.ROW] and (_coop_pick or _coop_switch):
			continue
		if _route_tab == "all" or _route_kind(r) == _route_tab:
			out.append(i)
	return out


func _set_tab(id: String) -> void:
	_route_tab = id
	_route_first = 0
	var rows := _tab_rows()
	if not rows.has(_route_sel) and not rows.is_empty():
		_route_sel = rows[0]
	_build_routes()


func _route_label(r: Dictionary) -> String:
	if String(r["path"]) == RANDOM_CITY:
		return "Random city"
	return String(r["name"]).replace(" · saved", "")


## A row's right side: [time or count, rank letter].
func _route_stat(r: Dictionary, bests: Dictionary) -> Array:
	var p := String(r["path"])
	if p == RANDOM_CITY:
		return ["%d / %d" % [_city_cleared(), _city_pool.size()], ""]
	if p == EndlessMenu.ROW:
		return [EndlessMenu.row_stat(), ""]
	if p == B2B_SET:
		var ns := BackToBack.sets().size()
		return ["%d saved" % ns if ns > 0 else "—", ""]
	var b: Dictionary = bests.get(p, {})
	var t := Boards.best_anywhere(p, int(b.get("ticks", 0)))  # (this computer's or the account's)
	var rk := int(b.get("rank", -1))
	return [RunStats.fmt(t) if t > 0 else "—", RunStats.RANKS[rk][0] if rk >= 0 else ""]


## A chip you can click (selected: filled). Returns its width.
func _chip(text: String, on: bool, at: Vector2, act: Callable, focus := false) -> float:
	if _ink:
		var iw := _ink_chip(text, on, at, act)
		if focus and not on:
			var fb := ReferenceRect.new()
			fb.editor_only = false
			fb.border_color = INK
			fb.border_width = 1.0
			fb.position = at
			fb.size = Vector2(iw, 22)
			fb.mouse_filter = Control.MOUSE_FILTER_IGNORE
			_root.add_child(fb)
		return iw
	var l := _lab(text, Fonts.ui(600 if on else 500), 12, Color(0.04, 0.05, 0.07) if on else SOFT, at + Vector2(9, 3))
	var w := l.get_minimum_size().x + 18.0
	var bg := ColorRect.new()
	bg.color = Color.WHITE if on else Color(1, 1, 1, 0.0)
	bg.position = at
	bg.size = Vector2(w, 22)
	bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(bg)
	_root.move_child(bg, l.get_index())
	var box := ReferenceRect.new()
	box.editor_only = false
	box.border_color = Color(1, 1, 1, 0.9 if (on or focus) else 0.22)
	box.border_width = 1.0
	box.position = at
	box.size = Vector2(w, 22)
	box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(box)
	var hit := Control.new()
	hit.position = at
	hit.size = Vector2(w, 22)
	hit.mouse_filter = Control.MOUSE_FILTER_STOP
	hit.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	hit.gui_input.connect(func(e):
		if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
			get_viewport().set_input_as_handled()
			act.call())
	_root.add_child(hit)
	return w


## One choice as a quiet ‹ value › row (Style, Twist, Challenge, Cities): its label, the value, clicks
## on either half step it (A / D when it's in focus). Returns the height used.
func _picker_row(label: String, value: String, key: String, x: float, y: float, focus: bool) -> float:
	_lab(label.to_upper(), Fonts.mono(500), 9, Color.WHITE if focus else DIM, Vector2(x, y + 5))
	var tv := "‹  %s  ›" % value
	var tw := Fonts.ui(600).get_string_size(tv, HORIZONTAL_ALIGNMENT_LEFT, -1, 15).x + 6.0
	_picker_click(Rect2(x + 96, y - 2, tw * 0.5, 24), -1, tv, func(dd): _opt_step(key, dd))
	_picker_click(Rect2(x + 96 + tw * 0.5, y - 2, tw * 0.5, 24), 1, "", func(dd): _opt_step(key, dd))
	return 34.0


## A row of chips, wrapping inside `w`; returns the height used.
func _chip_row(label: String, opts: Array, cur: Variant, at: Vector2, w: float, pick: Callable, focus: bool) -> float:
	_lab(label.to_upper(), Fonts.mono(500), 9, (INK if focus else _inkc(0.6)) if _ink else (Color.WHITE if focus else DIM), at)
	var x := at.x
	var y := at.y + 16.0
	for o in opts:
		var text: String = o[1]
		var tw := Fonts.ui(600).get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, 12).x + 18.0
		if x > at.x and x + tw > at.x + w:
			x = at.x
			y += 28.0
		var val = o[0]
		x += _chip(text, typeof(o[0]) == typeof(cur) and o[0] == cur, Vector2(x, y), func(): pick.call(val)) + 7.0
	return y + 22.0 - at.y


## The choices a place has, in order (Tab steps through them, A / D changes the one in focus).
func _place_opts(r: Dictionary) -> Array:
	var p := String(r["path"])
	if p == RANDOM_CITY:
		return ["style", "limit"]
	if p == B2B_SET:
		if BackToBack.sets().is_empty():
			return ["count", "style", "limit"]
		return ["set", "limit"] if _b2b_pick >= 0 else ["set", "count", "style", "limit"]
	if p.contains("gauntlet"):
		return []  # (lessons: no challenge)
	if p == EndlessMenu.ROW:
		return ["endless_mode"]
	return ["limit"]  # (owner 2026-11-24: "remove the twist option for now": twists are easter-egg cities)


func _opt_step(key: String, d: int) -> void:
	match key:
		"set":
			_b2b_pick = wrapi(_b2b_pick + 1 + d, 0, mini(BackToBack.sets().size(), 3) + 1) - 1
			_build_routes()
		"style": _step_style(d)
		"count": _step_count(d)
		"limit": _step_limit(d)
		"endless_mode":
			EndlessMenu.step_mode(d)
			_build_routes()
		"twist":
			if _route_sel < _routes.size():
				Mutators.step(d if d != 0 else 1, String(_routes[_route_sel]["path"]))
				if Mutators.pick != "":
					Escape.pick = false  # (a twist or Escape, never both)
			_build_routes()


## The picked place, under the list: what it is, its choices in a line (Tab steps, A / D changes),
## the board; its number in the bezel's glass; one Run slab bottom right.
func _place_panel(r: Dictionary, bests: Dictionary, newpick := false) -> void:
	var vs := _vs()
	var g := _lv_geo()
	var x := 43.0
	var w := minf(g[0].x - g[1] - x - 34.0, 470.0)
	var y := 120.0 + (ROUTE_ROWS - 1) * 43.0 + 73.0 + 22.0
	var p := String(r["path"])
	var opts := _place_opts(r)
	_route_opt = clampi(_route_opt, 0, maxi(opts.size() - 1, 0))
	var endless := p == EndlessMenu.ROW
	_glass_words(_glass_text(r, bests), g, newpick)
	# what it is
	var line := String(r.get("line", ""))
	if p == RANDOM_CITY:
		line = "A different city every run, picked from all %d. Clear one and it counts here." % _city_pool.size()
	elif p == B2B_SET:
		line = "Random cities one after another on one clock." + ("" if not BackToBack.sets().is_empty() else " Save a set from its results to run it again.")
	elif endless:
		line = "The city builds ahead as you run. Your distance is your score."
	elif bool(r.get("saved", false)) and line == "":
		line = "A city you saved."
	if bool(r.get("saved", false)) or p.contains("/city_"):
		var tags := _city_chips(p)
		if not tags.is_empty():
			_tag_chips(tags, Vector2(x, y))
			y += 28.0
	if line != "":
		var d := _lab(line, Fonts.ui(400), 14, _inkc(0.78), Vector2(x, y))
		d.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		d.custom_minimum_size.x = w
		d.size.x = w
		y += d.get_minimum_size().y + 12.0
	# the choices, in a line (the set's chips on their own line first)
	var ox := x
	for k in opts.size():
		var key: String = opts[k]
		var focus := k == _route_opt and opts.size() > 1
		if key == "set":
			var so := [[-1, "New set"]]
			var rs := BackToBack.sets()
			for si in mini(rs.size(), 3):
				so.append([si, "%s  %s" % [_set_name(rs[si].get("cities", [])), RunStats.fmt(int(rs[si].get("best", 0)))]])
			y += _chip_row("Set", so, _b2b_pick, Vector2(x, y), w, func(v):
				_b2b_pick = v
				_build_routes(), focus) + 10.0
			continue
		var lab := ""
		var val := ""
		match key:
			"style":
				lab = "Style"
				val = "Any style" if _city_style == "" else _city_style
			"count":
				lab = "Cities"
				val = "%d cities" % BackToBack.count
			"twist":
				lab = "Twist"
				val = Mutators.label(Mutators.pick if Mutators.allowed(Mutators.pick, p) else "")
			"limit":
				lab = "Challenge"
				val = "Off" if ShiftLimit.cap == 0 else "%d shifts" % ShiftLimit.cap
				if _escape_here(p) and Escape.pick:
					val = "Escape"
			"endless_mode":
				lab = "Mode"
				val = "Redline or bust" if EndlessMenu.E.redline else "Endless"
		var ow := _opt_width(lab, val)
		if ox > x and ox + ow > x + w:
			ox = x
			y += 30.0
		ox += _opt_inline(lab, val, key, ox, y, focus) + 26.0
	if p == RANDOM_CITY:
		if ox > x and ox + 150.0 > x + w:
			ox = x
			y += 30.0
		_seed_inline(ox, y)
	if not opts.is_empty() or p == RANDOM_CITY:
		y += 34.0
	if endless and EndlessMenu.E.redline:
		_lab("Stay over %d m/s. Slow down and the meter drains." % int(EndlessMenu.Redline.LINE[0] + 0.5), Fonts.ui(500), 12, _inkc(0.65), Vector2(x, y - 4))
		y += 20.0
	# your standing: the board (your best is in the glass)
	var stand := _stand_line(r)
	if _escape_here(p) and Escape.pick:
		stand = _escape_stand(p, stand).trim_prefix("  ·  ")
	if stand != "":
		var stl := _lab(stand, Fonts.ui(500), 12, _inkc(0.65), Vector2(x, y))
		y += stl.get_minimum_size().y + 4.0
	if bool(r.get("saved", false)):
		_ink_link("Remove from saved", Vector2(x, y + 2), _unsave.bind(p))
	# (no Run button: the row is the button, Enter or a click runs it; owner 2026-11-26 "get rid of
	# the run the blank")


## The board line for a place (asked for when it's picked, once a minute at most).
func _stand_line(r: Dictionary) -> String:
	var p := String(r["path"])
	if p == RANDOM_CITY or p == B2B_SET:
		return ""
	if p == EndlessMenu.ROW:
		var k := EndlessMenu.Store.key(EndlessMenu.E.redline, false, "")
		var bd := EndlessMenu._board(k, func():
			if mode == Mode.ROUTES and _route_sel < _routes.size() and String(_routes[_route_sel]["path"]) == EndlessMenu.ROW:
				_build_routes())
		var top: Array = bd.get("top", [])
		var out := ""
		var me = bd.get("me")
		if me is Dictionary:
			out = "Board: you #%d of %d" % [int(me["rank"]), int(bd.get("total", 0))]
		elif bool(bd.get("offline", false)):
			out = "Board: out of reach right now"
		if not top.is_empty():
			out += ("  ·  " if out != "" else "Board: ") + "#1 %s %s" % [String(top[0].get("name", "")).get_slice("#", 0), EndlessMenu.Store.fmt_m(float(top[0].get("dist", 0.0)))]
		return out
	if not Boards.online():
		return ""
	var bd := Boards.board_for(p)
	if (bd.is_empty() or Time.get_ticks_msec() - int(_board_asked.get(p, -100000)) > 60000) and Boards.has_name():
		_board_asked[p] = Time.get_ticks_msec()
		Boards.refresh_board(p)
	var top: Array = bd.get("top", [])
	if bd.is_empty():
		return "Board: loading…"
	if bool(bd.get("offbline", false)):
		return "Board: out of reach right now"
	if top.is_empty():
		return "Board: nobody yet"
	var you = bd.get("you")
	var bline := "Board: " + ("you #%d of %d" % [int(you["rank"]), int(bd.get("total", 0))] if you is Dictionary and you.get("rank") != null else "%d runner%s" % [int(bd.get("total", 0)), "" if int(bd.get("total", 0)) == 1 else "s"])
	return bline + "  ·  #1 %s %s" % [String(top[0].get("name", "")).get_slice("#", 0), RunStats.fmt(int(top[0].get("ticks", 0)))]


## The glass's words for a place: [the number, what it is].
func _glass_text(r: Dictionary, bests: Dictionary) -> Array:
	var p := String(r["path"])
	if p == RANDOM_CITY:
		return ["%d / %d" % [_city_cleared(), _city_pool.size()], "cities cleared"]
	if p == B2B_SET:
		var rs := BackToBack.sets()
		if _b2b_pick >= 0 and _b2b_pick < rs.size():
			return [RunStats.fmt(int(rs[_b2b_pick].get("best", 0))), "your best on this set"]
		return ["%d" % BackToBack.count, "cities on one clock"]
	if p == EndlessMenu.ROW:
		var b: float = EndlessMenu.Store.best(EndlessMenu.Store.key(EndlessMenu.E.redline, false, ""))
		return [EndlessMenu.Store.fmt_m(b) if b > 0.0 else "—", ("your best · Redline" if EndlessMenu.E.redline else "your best distance") if b > 0.0 else "no run yet"]
	var bb: Dictionary = bests.get(p, {})
	var t := Boards.best_anywhere(p, int(bb.get("ticks", 0)))
	if t <= 0:
		return ["—", "not cleared yet"]
	var cap := "your best"
	if bb.has("rank"):
		var rk: Array = RunStats.RANKS[int(bb["rank"])]
		cap += " · %s %s" % rk  # (the letter alone, "X", read as a bug: owner 2026-11-26)
	var bd := Boards.board_for(p)
	var you = bd.get("you")
	if you is Dictionary and you.get("rank") != null:
		cap += " · #%d of %d" % [int(you["rank"]), int(bd.get("total", 0))]
	return [RunStats.fmt(t), cap]


## The number in the glass, centred, and its caption (a new pick: they rise in).
func _glass_words(words: Array, g: Array, newpick: bool) -> void:
	var c: Vector2 = g[0]
	var ri: float = g[2]
	var grp := _group()
	var rt := _retone
	_retone = false  # (white on the glass)
	var big := _lab(String(words[0]), Fonts.ui(700), 80, Color.WHITE, Vector2.ZERO)
	big.add_theme_constant_override("shadow_offset_y", 2)
	big.add_theme_color_override("font_shadow_color", Color(0, 0, 0, 0.35))
	var fs := 80
	while fs > 36 and big.get_minimum_size().x > ri * 1.7:
		fs -= 4
		big.add_theme_font_size_override("font_size", fs)
	big.reparent(grp)
	big.position = c + Vector2(-big.get_minimum_size().x * 0.5, ri * 0.40 - big.get_minimum_size().y * 0.5 - 8.0)  # (the lower third: the model reads above)
	var cap := _lab(String(words[1]), Fonts.ui(500), 15, Color("#e0e6ec"), Vector2.ZERO)
	cap.add_theme_constant_override("shadow_offset_y", 1)
	cap.add_theme_color_override("font_shadow_color", Color(0, 0, 0, 0.4))
	cap.reparent(grp)
	cap.position = Vector2(c.x - cap.get_minimum_size().x * 0.5, big.position.y + big.get_minimum_size().y + 2.0)
	_retone = rt
	if newpick and _tr_name == "" and not instant and not _quiet_build:
		grp.modulate.a = 0.0
		grp.position.y = 6.0
		var tw := grp.create_tween().set_parallel()
		tw.set_pause_mode(Tween.TWEEN_PAUSE_PROCESS)
		tw.tween_property(grp, "modulate:a", 1.0, 0.14)
		tw.tween_property(grp, "position:y", 0.0, 0.16).set_trans(Tween.TRANS_CUBIC).set_ease(Tween.EASE_OUT)


func _opt_width(lab: String, val: String) -> float:
	return Fonts.ui(500).get_string_size(lab, HORIZONTAL_ALIGNMENT_LEFT, -1, 13).x + 8.0 \
		+ Fonts.ui(700).get_string_size("‹  %s  ›" % val, HORIZONTAL_ALIGNMENT_LEFT, -1, 13).x


## One choice in the line, ink on the colour: "Style ‹ Any style ›"; a click on the value's left half
## steps it back, the right half on (A / D when it's in focus, underlined). Returns its width.
func _opt_inline(lab: String, val: String, key: String, x: float, y: float, focus: bool) -> float:
	var l := _lab(lab, Fonts.ui(500), 13, _inkc(0.62), Vector2(x, y))
	var vx := x + l.get_minimum_size().x + 8.0
	var v := _lab("‹  %s  ›" % val, Fonts.ui(700), 13, INK, Vector2(vx, y))
	var vw := v.get_minimum_size().x
	if focus:
		var u := ColorRect.new()
		u.color = INK
		u.position = Vector2(vx, y + v.get_minimum_size().y + 1.0)
		u.size = Vector2(vw, 2)
		u.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_root.add_child(u)
	_picker_click(Rect2(vx, y - 3, vw * 0.5, 24), -1, "", func(dd): _opt_step(key, dd))
	_picker_click(Rect2(vx + vw * 0.5, y - 3, vw * 0.5, 24), 1, "", func(dd): _opt_step(key, dd))
	return vx + vw - x


## A chip in ink (on: an ink plate, white type; off: an ink outline). Right-aligned on at.x when
## `right`. Returns its width.
func _ink_chip(text: String, on: bool, at: Vector2, act: Callable, right := false) -> float:
	var rt := _retone
	_retone = false  # (white on the ink plate, as meant)
	var l := _lab(text, Fonts.ui(600), 12, Color.WHITE if on else INK, Vector2.ZERO)
	_retone = rt
	var w := l.get_minimum_size().x + 18.0
	var pos := at - Vector2(w if right else 0.0, 0)
	var plate := Panel.new()
	var sb := StyleBoxFlat.new()
	sb.bg_color = INK if on else Color(0, 0, 0, 0)
	sb.border_color = _inkc(0.4) if not on else INK
	sb.set_border_width_all(1)
	sb.set_corner_radius_all(3)
	plate.add_theme_stylebox_override("panel", sb)
	plate.position = pos
	plate.size = Vector2(w, 22)
	plate.mouse_filter = Control.MOUSE_FILTER_STOP
	plate.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	plate.gui_input.connect(func(e):
		if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
			get_viewport().set_input_as_handled()
			act.call())
	_root.add_child(plate)
	_root.move_child(plate, l.get_index())
	l.position = pos + Vector2(9, 3)
	return w


## A quiet clickable word in ink, underlined.
func _ink_link(text: String, at: Vector2, act: Callable) -> void:
	var l := _lab(text, Fonts.ui(600), 12, INK, at)
	l.mouse_filter = Control.MOUSE_FILTER_STOP
	l.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	var u := ColorRect.new()
	u.color = _inkc(0.5)
	u.position = at + Vector2(0, l.get_minimum_size().y - 1.0)
	u.size = Vector2(l.get_minimum_size().x, 1)
	u.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(u)
	l.gui_input.connect(func(e):
		if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
			get_viewport().set_input_as_handled()
			act.call())


## The black slab: what Enter does, bottom-right on `corner`.
func _slab(text: String, key: String, corner: Vector2, act: Callable) -> void:
	var rt := _retone
	_retone = false
	var l := _lab(text, Fonts.ui(700), 20, Color.WHITE, Vector2.ZERO)
	var k := _lab(key, Fonts.ui(600), 10, Color(1, 1, 1, 0.5), Vector2.ZERO)
	_retone = rt
	var w := 20.0 + l.get_minimum_size().x + 12.0 + k.get_minimum_size().x + 20.0
	var h := 50.0
	var plate := Panel.new()
	var sb := StyleBoxFlat.new()
	sb.bg_color = INK
	sb.set_corner_radius_all(4)
	plate.add_theme_stylebox_override("panel", sb)
	plate.position = corner - Vector2(w, h)
	plate.size = Vector2(w, h)
	plate.mouse_filter = Control.MOUSE_FILTER_STOP
	plate.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	plate.gui_input.connect(func(e):
		if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
			get_viewport().set_input_as_handled()
			act.call())
	_root.add_child(plate)
	_root.move_child(plate, l.get_index())
	l.position = plate.position + Vector2(20, (h - l.get_minimum_size().y) * 0.5)
	k.position = Vector2(l.position.x + l.get_minimum_size().x + 12.0, plate.position.y + (h - k.get_minimum_size().y) * 0.5 + 3.0)


## Key hints in a row: each key in a thin box, then what it does.
func _key_hints(keys: Array, at: Vector2, col: Color) -> void:
	var kx := at.x
	for kk in keys:
		var key := _lab(Pad.prompt(String(kk[0])), Fonts.ui(500), 11, col, Vector2(kx + 6, at.y + 1))
		var box := Panel.new()
		var sb := StyleBoxFlat.new()
		sb.bg_color = Color(0, 0, 0, 0)
		sb.border_color = Color(col, 0.4)
		sb.set_border_width_all(1)
		sb.set_corner_radius_all(3)
		box.add_theme_stylebox_override("panel", sb)
		box.position = Vector2(kx, at.y)
		box.size = Vector2(key.get_minimum_size().x + 12, key.get_minimum_size().y + 2)
		box.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_root.add_child(box)
		kx += box.size.x + 6.0
		var desc := _lab(String(kk[1]), Fonts.ui(400), 11, Color(col, 0.62), Vector2(kx, at.y + 1))
		kx += desc.get_minimum_size().x + 16.0


## A small seed box at (x, y), ink on the colour: a city you know by its number.
func _seed_inline(x: float, y: float) -> void:
	var sl := _lab("Seed", Fonts.ui(500), 13, _inkc(0.62), Vector2(x, y))
	_seed_edit = LineEdit.new()
	_seed_edit.position = Vector2(x + sl.get_minimum_size().x + 8.0, y - 5)
	_seed_edit.size = Vector2(100, 26)
	_seed_edit.placeholder_text = "1 to %d" % CityNumbers.count()
	_seed_edit.max_length = 9
	_seed_edit.add_theme_font_override("font", Fonts.ui(700))
	_seed_edit.add_theme_font_size_override("font_size", 13)
	_seed_edit.add_theme_color_override("font_color", INK)
	_seed_edit.add_theme_color_override("font_placeholder_color", _inkc(0.5))
	_seed_edit.add_theme_color_override("caret_color", INK)
	_seed_edit.add_theme_color_override("selection_color", _inkc(0.25))
	var sb := StyleBoxFlat.new()
	sb.bg_color = _inkc(0.06)
	sb.border_color = _inkc(0.4)
	sb.border_width_bottom = 1
	sb.content_margin_left = 6
	sb.content_margin_right = 6
	_seed_edit.add_theme_stylebox_override("normal", sb)
	var sf := sb.duplicate() as StyleBoxFlat
	sf.border_color = INK
	sf.border_width_bottom = 2
	_seed_edit.add_theme_stylebox_override("focus", sf)
	_seed_edit.text_submitted.connect(_seed_go)
	_root.add_child(_seed_edit)
	_seed_msg = _lab("", Fonts.ui(500), 11, INK, Vector2(x, y + 24))


## The overlay for Levels: the field in the pick's colour (a new colour floods out of the ring's
## centre), the ink ring with a notch per place, the glass open onto the world.
func _lv_scene(col: Color, n: int, at: int) -> void:
	_lv_col = col
	_ring_scene(col, _lv_geo(), n, at)


## The ring screens' overlay (Levels and the flood family): the field in `col` (a new colour floods out
## of the ring's centre), the ink ring at `g` with `n` notches (the pick's at the top, lit), the glass
## open onto the world.
func _ring_scene(col: Color, g: Array, n: int, at: int, from := Vector2.INF) -> void:
	_rg = g
	_gv_rect = Rect2()
	_fx.win = Rect2()
	_rc = col
	_back.visible = true
	_fx.visible = true
	if _tr_name == "":
		_gv_a = 1.0
		_look(0.0, 0.86, 0.12, 0.0)
		_fx.centre = g[0]
		_fx.r_out = g[1]
		_fx.r_in = g[2]
		_fx.seg_mix = 0.0
		_fx.ticks_a = 1.0
		_fx.notch_a = 1.0
		_fx.rim_w = 0.0
		var now: Color = _fx.flood_col if _fx.flooding() else _fx.field
		if _fx.field.a < 0.5:
			_fx.field = INK  # (in from a dark screen: the colour floods out over the ink)
			now = INK
		if not now.is_equal_approx(col):
			_fx.flood(col, g[0] if from == Vector2.INF else from, PICK_FLOOD)
	_fx.ring_col = INK
	_fx.glass = Color(0, 0, 0, 0)
	_fx.notch_n = n
	_fx.notch_pick = at
	_fx.notch_col = col
	_fx.accent = Color(col, _fx.ticks_a)
	_fx.dots = []
	_fx.sweep = false
	_fx.apply()


## Results, direction A ("Trace"): the run itself is the picture. Rank on the left with a line
## on how you ran; on the right the time, splits against your best, a speed trace coloured by
## band with checkpoints and bonks marked, then the stats with icons.
## Limited shifts: the limit, from the Levels screen (‹ ›, L).
func _step_limit(d: int) -> void:
	var p := String(_routes[_route_sel]["path"]) if mode == Mode.ROUTES and _route_sel < _routes.size() else ""
	if _escape_here(p):
		# (the cities' Challenge row: Off, the shift limits, Escape)
		var vals: Array = ShiftLimit.CAPS.duplicate()
		vals.append("escape")
		var cur: Variant = "escape" if Escape.pick else ShiftLimit.cap
		var i := 0
		for k in vals.size():
			if typeof(vals[k]) == typeof(cur) and vals[k] == cur:
				i = k
		_set_challenge(vals[wrapi(i + (d if d != 0 else 1), 0, vals.size())])
	else:
		ShiftLimit.step(d)
		if ShiftLimit.cap > 0:
			Escape.pick = false  # (one challenge at a time, wherever it was picked)
	_build_routes()


## Does this Levels place offer Escape? (the cities: Random city, a saved one; not Back to back)
func _escape_here(p: String) -> bool:
	return false  # (owner 2026-11-24: "escape is lame remove it": off the menus; scripts/modes/escape* kept)
	@warning_ignore("unreachable_code")
	return p != B2B_SET and Escape.allowed(p) and not (_coop_pick or _coop_switch)


## The Challenge row's pick: a shift limit (0: off) or "escape". One at a time; Escape clears a twist.
func _set_challenge(v: Variant) -> void:
	if typeof(v) == TYPE_STRING and v == "escape":
		Escape.pick = true
		ShiftLimit.cap = 0
		Mutators.pick = ""
	else:
		Escape.pick = false
		ShiftLimit.cap = int(v)


## The panel's standing line with Escape picked: your record on this city, or how many you've got away from.
func _escape_stand(p: String, stand: String) -> String:
	if p == RANDOM_CITY:
		var n := EscapeRun.escaped_count()
		return stand + ("  ·  Escape: got away from %d" % n if n > 0 else "")
	var b := Escape.best(p)
	if b.is_empty():
		return "Escape: not tried here yet"
	if bool(b.get("escaped", false)):
		return "Escape: got away in %s" % RunStats.fmt(roundi(float(b.get("secs", 0.0)) * 120.0))
	return "Escape: caught %d m from the end" % roundi(float(b.get("left", 0.0)))


## Back to back: the set's size, from the row (‹ ›, A / D).
func _step_count(d: int) -> void:
	BackToBack.step_count(d)
	_build_routes()


## A new back-to-back set: that many random cities of the City row's style, all different.
func _b2b_start() -> void:
	var paths := []
	for i in BackToBack.count * 4:
		var p := _pick_city()
		if not paths.has(p):
			paths.append(p)
		if paths.size() >= BackToBack.count:
			break
	if paths.is_empty():
		return
	_b2b_run(paths, _city_style)


## Run this set of cities (a new one, or one run before: its best is its own).
func _b2b_run(paths: Array, sty: String) -> void:
	if paths.is_empty():
		return
	BackToBack.start(paths, sty)
	_go(String(paths[0]), "Back to back · city 1 of %d" % paths.size())


## A set in a line: "City 7 · 511 · 1039".
func _set_name(paths: Array) -> String:
	var bits := []
	for i in paths.size():
		var t := _city_title(String(paths[i]))
		bits.append(t if i == 0 else t.replace("City ", ""))
	return " · ".join(bits)


var _b2b_pick := -1  ## Levels, Back to back: a recent set to run again (its index), or -1 a new one


## The set's next city (Level, after a finish).
func _b2b_next() -> void:
	if not BackToBack.active():
		return
	_go(String(BackToBack.cities[BackToBack.leg]), "Back to back · city %d of %d" % [BackToBack.leg + 1, BackToBack.cities.size()])


## A set's results: the total, the best for its size and style, each city's time; Again or out.
func _b2b_results(info: Dictionary) -> void:
	var n: int = (info["cities"] as Array).size()
	var sty := String(info.get("style", ""))
	_lab("Back to back · %d cities · %s" % [n, "any style" if sty == "" else sty], Fonts.ui(600), 12, SOFT, Vector2(L, 92))
	_lab(RunStats.fmt(int(info["total"])), Fonts.ui(300), 96, Color.WHITE, Vector2(L - 6, 112))
	var prev := int(info.get("prev_best", 0))
	var dt := (int(info["total"]) - prev) / 120.0
	var bl := "First time on this set" if prev <= 0 else ("New best on this set · %+.2f" % dt if dt < 0 else "Best on this set %s · %+.2f" % [RunStats.fmt(prev), dt])
	_lab(bl, Fonts.ui(500), 13, _delta_col(dt) if prev > 0 else SOFT, Vector2(L, 236))
	var y := 290.0
	_rule(L, y, 520)
	var run := 0
	for i in n:
		var p := String(info["cities"][i])
		var lt := int(info["legs"][i])
		run += lt
		_lab("%d" % (i + 1), Fonts.mono(400), 11, SOFT, Vector2(L, y + 17))
		_lab(_city_title(p), Fonts.ui(500), 17, Color.WHITE, Vector2(L + 30, y + 12))
		_lab(RunStats.fmt(lt), Fonts.ui(500), 15, Color.WHITE, Vector2(L + 420, y + 14), 1.0)
		_lab(RunStats.fmt(run), Fonts.mono(400), 11, SOFT, Vector2(L + 520, y + 17), 1.0)
		y += 44.0
		_rule(L, y, 520)
	var ay := minf(y + 40.0, get_viewport().get_visible_rect().size.y - 140.0)
	var ax := L + 0.0
	ax += _row_big("Retry this set", _b2b_run.bind(info["cities"], sty), Vector2(ax, ay)).get_minimum_size().x + 40.0
	ax += _row_big("New set", _b2b_start, Vector2(ax, ay)).get_minimum_size().x + 18.0
	var sty_now := "Any style" if _city_style == "" else _city_style
	style_at = Vector2(ax + 16.0, ay + 8.0)
	style_w = _tag_chips(["%d cities · %s" % [BackToBack.count, sty_now]], style_at, true)
	_style_click(Rect2(style_at - Vector2(18, 0), Vector2(16, 19)), -1, "‹")
	_style_click(Rect2(style_at + Vector2(style_w + 4, 0), Vector2(16, 19)), 1, "›")
	_style_click(Rect2(style_at, Vector2(style_w, 19)), 0, "")
	style_at = Vector2.ZERO
	var ly := ay + 46.0
	_links = []
	# (Save set: on the list in Levels, Back to back, to run again; owner 2026-11-24, "only save set
	# when chosen, add saving")
	var cities_r: Array = info["cities"]
	var save_l := ["Saved · on your list" if BackToBack.is_saved(cities_r) else "Save set", func():
		BackToBack.save_set(cities_r, not BackToBack.is_saved(cities_r))
		open_results(_results)]
	var lk := [save_l, ["Levels", _open_routes.bind(Mode.RESULTS)], ["Menu", to_title]]
	for i in lk.size():
		var r := _row(lk[i][0], lk[i][1], Vector2(L, ly), true)
		r.add_theme_font_size_override("font_size", 14)
		(_rows[_rows.size() - 1]["dash"] as Control).position.y = ly + r.get_minimum_size().y + 1.0
		_links.append([r, _rows[_rows.size() - 1]])
		if i < lk.size() - 1:
			_links.append([_lab("·", Fonts.ui(500), 14, DIM, Vector2(L, ly)), {}])
	_flow_links()
	_footer("A / D · Browse      Enter · Select      Q / E · Style of a new set      R · Retry this set      Esc · Settings")
	_select(0)


func open_results(info: Dictionary) -> void:
	if info.get("escape", false):
		EscapeMenu.results(self, info)  # (Escape's own result: scripts/modes/escape_menu.gd)
		return
	if info.get("endless", false):
		EndlessMenu.results(self, info)  # (back from Settings or Levels to an Endless run's results)
		return
	_results = info
	_open(Mode.RESULTS)
	if info.get("b2b", false):
		_b2b_results(info)
		return
	var st: RunStats = info["stats"]
	var ri: int = info["rank"]
	var rk: Array = RunStats.RANKS[ri]
	var head := "%s · Clear" % _route_name()
	if info.get("practice", false):
		head = "%s · Practice: back to a spot, so this run isn't kept" % _route_name()
	elif info.has("twist"):
		var tp := int(info.get("prev_best", 0))
		head = "%s · %s · twist runs aren't on the boards%s" % [_route_name(), Mutators.label(String(info["twist"])),
			"" if tp <= 0 else ("  ·  new best with it" if int(info["ticks"]) < tp else "")]
	elif info.has("shift_cap"):
		var sp := int(info.get("shift_prev", 0))
		head = "%s · Clear with %d shifts (used %d)%s" % [_route_name(), int(info["shift_cap"]), int(info["shifts_used"]),
			"" if sp <= 0 else ("  ·  new best with %d" % int(info["shift_cap"]) if int(info["ticks"]) < sp else "  ·  best with %d: %s" % [int(info["shift_cap"]), RunStats.fmt(sp)])]
	_lab(head,
		Fonts.ui(600), 12, Color(0.75, 0.95, 1.0) if info.get("practice", false) else SOFT, Vector2(L, 92))
	# (ui review 2026-11-24, qa/out/mockups/weekly_cleanup.html option A, the shape of Endless's results:
	# the time is the hero, the board at the right, the actions low. Owner 2026-11-25, after seeing the
	# Nov 23 build's results beside it: "take the important stuff from the restored version and adapt
	# it to what makes the new one good": the grade's Style / Time halves, the speed trace by gear,
	# the splits and the bonks are back, in this layout's column.)
	var x := RESULTS_BOARD.position.x  # (the actions in the right column, under the board: owner 2026-11-25 "move the buttons to the right")
	_lab(RunStats.fmt(info["ticks"]), Fonts.ui(300), 96, Color.WHITE, Vector2(L - 5, 110))
	var par := float(info.get("par", 0.0))
	var timed := RunStats.time_rank(info["ticks"], par) >= 0  # (the Time half says the par)
	var prev: int = info["prev_best"]
	var dx := L + 0.0
	const DY := 232.0
	if prev > 0:
		var dt: float = (info["ticks"] - prev) / 120.0
		dx += _lab("%+.2f" % dt, Fonts.ui(600), 15, _delta_col(dt), Vector2(dx, DY)).get_minimum_size().x + 6.0
		dx += _lab("new best" if dt < 0 and not info.get("practice", false) else "·  best %s" % RunStats.fmt(prev),
			Fonts.ui(500), 15, SOFT, Vector2(dx, DY)).get_minimum_size().x
		# splits against the best run's checkpoints, after it
		var ps: Array = info.get("prev_splits", [])
		var n := mini(ps.size(), st.cp_ticks.size())
		if n > 0:
			dx += _lab("   ·   splits ", Fonts.ui(500), 15, SOFT, Vector2(dx, DY)).get_minimum_size().x
			for i in n:
				var d: float = (st.cp_ticks[i] - int(ps[i])) / 120.0
				dx += _lab("%+.1f " % d, Fonts.ui(600), 15, _delta_col(d), Vector2(dx, DY)).get_minimum_size().x + 4.0
	else:
		dx += _lab("First clear", Fonts.ui(500), 15, SOFT, Vector2(dx, DY)).get_minimum_size().x
	if par > 0.0 and not timed:
		var pd := float(info["ticks"]) / 120.0 - par
		_lab("  ·  %.2f s %s par" % [absf(pd), "under" if pd < 0.0 else "over"], Fonts.ui(500), 15, SOFT, Vector2(dx, DY))
	# the grade, then its two halves: Style against the city's style par, Time against par
	const W := 520.0
	var gl := _lab(rk[0], Fonts.ui(300), 44, Color.WHITE, Vector2(L - 2, 262))
	_lab(rk[1], Fonts.ui(600), 18, Color.WHITE, Vector2(L + gl.get_minimum_size().x + 10, 279))
	var y := _grade_halves(info, st, L, 326.0, W)
	# the gear graph, always (owner 2026-11-25: "i need the gear graph"): the run's speed coloured by
	# gear, checkpoints and bonks; every run records it (RunStats.tick), and with none its frame stays
	var tr := Control.new()
	tr.position = Vector2(L, y + 10)
	tr.size = Vector2(W, 64)
	tr.mouse_filter = Control.MOUSE_FILTER_IGNORE
	tr.draw.connect(_draw_trace.bind(tr, st))
	_root.add_child(tr)
	_lab("0:00", Fonts.mono(400), 9, DIM, Vector2(L, y + 78))
	_lab("speed by gear  ·  ○ bonk", Fonts.mono(400), 9, DIM, Vector2(L + W * 0.5, y + 78), 0.5)
	_lab(RunStats.fmt(info["ticks"]), Fonts.mono(400), 9, DIM, Vector2(L + W, y + 78), 1.0)
	y += 92.0
	# the stats in one strip: Peak speed, Moves landed, Secrets (when the city has them), Bonks
	var cells := [["bolt", "Peak speed", "%.1f m/s" % st.peak_speed], ["flag", "Moves landed", str(st.moves)]]
	if info["secrets_total"] > 0:
		cells.append(["secret", "Secrets", "%d of %d" % [info["secrets"], info["secrets_total"]]])
	cells.append(["bonk", "Bonks", str(st.bonks)])
	y = _stat_strip(cells, L, y, W)
	# The way on (owner 2026-11-23: "the end screen has too many buttons, need to think of better
	# ux"; "allow to switch style on end screen"): two big actions, Next city (its style beside it)
	# or the next route, and Retry; then a quiet line, Replay · Save · Levels · Menu. Settings: Esc.
	var nxt := _route_index() + 1
	var vh := get_viewport().get_visible_rect().size.y
	var ay := maxf(y + 40.0, minf(572.0, vh - 148.0))  # (the same height at 720 and taller: over the footer's line)
	var ax := x
	if _in_city():
		var nc := _row_big("Next city", _start_route.bind(_city_index()), Vector2(ax, ay))
		ax += nc.get_minimum_size().x + 18.0
		var sty := "Any style" if _city_style == "" else _city_style
		style_at = Vector2(ax + 16.0, ay + 8.0)
		style_w = _tag_chips([sty], style_at, true)
		_style_click(Rect2(style_at - Vector2(18, 0), Vector2(16, 19)), -1, "‹")
		_style_click(Rect2(style_at + Vector2(style_w + 4, 0), Vector2(16, 19)), 1, "›")
		_style_click(Rect2(style_at, Vector2(style_w, 19)), 0, "")
		ax = style_at.x + style_w + 56.0
		style_at = Vector2.ZERO
	elif nxt > 0 and nxt < _routes.size():
		ax += _row_big("Next route", _start_route.bind(nxt), Vector2(ax, ay)).get_minimum_size().x + 48.0
	_row_big("Retry", _restart, Vector2(ax, ay))
	var links := []
	if not _replay_runners().is_empty():
		links.append(["Replay", open_replay])  # (owner: watch the run in a 3rd-person cam)
	# (Save city and Save replay apart, owner 2026-11-24: "we need a separate button for saving a replay")
	var save_ref := []
	var rep_ref := []
	# (owner 2026-11-29: "save city is so hard to see" beside the city's name: it's here with Save replay)
	if _in_city():
		links.append([_save_label(), func(): _toggle_save(save_ref)])
	if _has_run():
		links.append([_replay_save_label(), _replay_save.bind(rep_ref)])
	links.append(["Levels", _open_routes.bind(Mode.RESULTS)])
	links.append(["Menu", to_title])
	var ly := ay + 46.0
	_links = []
	for i in links.size():
		var a: Array = links[i]
		var r := _row(a[0], a[1], Vector2(x, ly), true)
		r.add_theme_font_size_override("font_size", 14)
		(_rows[_rows.size() - 1]["dash"] as Control).position.y = ly + r.get_minimum_size().y + 1.0
		if _has_run() and a[0] == _replay_save_label() and rep_ref.is_empty():
			rep_ref.append(r)
		if _in_city() and a[0] == _save_label() and save_ref.is_empty():
			save_ref.append(r)
		_links.append([r, _rows[_rows.size() - 1]])
		if i < links.size() - 1:
			_links.append([_lab("·", Fonts.ui(500), 14, DIM, Vector2(x, ly)), {}])
	_flow_links()
	ay = ly - 26.0
	# The level's leaderboard (scripts/ui/board_panel.gd), in its spot.
	if not info.has("twist"):  # (a twist run isn't on the board)
		BoardPanel.place(_root, level.route_path(), int(info["ticks"]), RESULTS_BOARD)
	y = ay - 26  # (the notes go under the links)
	# (under the links, never on them: owner 2026-11-24 screenshot)
	_replay_note = _lab("", Fonts.ui(500), 12, Tuning.band_color(0), Vector2(x, ly + 28))
	if Boards.is_daily(level.route_path()):
		var dm = Boards.daily.get("me")
		_daily_note = _lab(("Daily city · you're #%d of %d today" % [int(dm["rank"]), int(Boards.daily.get("total", 0))]) if dm is Dictionary
			else "Daily city · your time's going on today's board…", Fonts.ui(600), 13, Tuning.band_color(1), Vector2(x, ly + 48))
	if info.get("closing", "") != "":  # (a route's end card line: under the notes, in the column)
		_lab(info["closing"], Fonts.ui(500), 10, SOFT, Vector2(x, ly + (68 if Boards.is_daily(level.route_path()) else 50)))
	_footer(("A / D · Browse      Enter · Select      Q / E · Style      R · Retry      Esc · Settings") if _in_city()
		else "A / D · Browse      Enter · Select      R · Retry      Esc · Settings")
	_select(0)


## The grade's two halves under it (owner: the style meter "should tie into the grade u get"),
## a row each: Style, its letter and your average style on a bar against the city's style par
## (the route bot's own, on its fastest line); Time, its letter and your time against par. No par
## (the demo level, Overpass): Style alone, against the run's own edges. Returns the foot.
func _grade_halves(info: Dictionary, st: RunStats, x: float, y: float, w: float) -> float:
	const RH := 34.0
	_rule(x, y, w)
	var avg := st.mean_style()
	var rel := avg / st.style_par if st.style_par > 0.0 else -1.0
	_half_row("Style", RunStats.RANKS[st.style_rank()][0], x, y)
	var cap := ("%d%% of the city's style par" % roundi(rel * 100.0)) if rel >= 0.0 else ("Average style %d%%" % roundi(avg * 100.0))
	var cl := _lab(cap, Fonts.ui(500), 10, SOFT, Vector2(x + w, y + 12), 1.0)
	var bar := Control.new()
	bar.position = Vector2(x + 110, y + 13)
	bar.size = Vector2(w - 110 - cl.get_minimum_size().x - 24.0, 8)
	bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
	bar.draw.connect(_draw_style_bar.bind(bar, avg, st.style_par, Tuning.band_color(_main_band(st))))
	_root.add_child(bar)
	y += RH
	_rule(x, y, w)
	var par := float(info.get("par", 0.0))
	var tg := RunStats.time_rank(info["ticks"], par)
	if tg >= 0:
		_half_row("Time", RunStats.RANKS[tg][0], x, y)
		var dt := float(info["ticks"]) / 120.0 - par
		var dl := _lab("%+.2f s" % dt, Fonts.ui(500), 15, _delta_col(dt) if dt < 0.0 else Color.WHITE, Vector2(x + 110, y + 8))
		_lab("against par %s" % RunStats.fmt(roundi(par * 120.0)), Fonts.ui(500), 10, SOFT,
			Vector2(x + 110 + dl.get_minimum_size().x + 10, y + 12))
		y += RH
		_rule(x, y, w)
	return y


## "STYLE   S": a half of the grade, its name small and its letter beside it.
func _half_row(k: String, letter: String, x: float, y: float) -> void:
	_lab(k.to_upper(), Fonts.ui(600), 10, SOFT, Vector2(x, y + 12))
	_lab(letter, Fonts.ui(300), 26, Color.WHITE, Vector2(x + 64, y + 1))


## The stats in one strip under the trace: a cell each, its icon and name small, its value under.
func _stat_strip(cells: Array, x: float, y: float, w: float) -> float:
	_rule(x, y, w)
	var cw := w / cells.size()
	for i in cells.size():
		var cx := x + cw * i
		var ic := Control.new()
		ic.position = Vector2(cx, y + 11)
		ic.size = Vector2(11, 11)
		ic.mouse_filter = Control.MOUSE_FILTER_IGNORE
		ic.draw.connect(_draw_icon.bind(ic, String(cells[i][0])))
		_root.add_child(ic)
		_lab(String(cells[i][1]), Fonts.ui(500), 10, SOFT, Vector2(cx + 18, y + 9))
		_lab(String(cells[i][2]), Fonts.ui(500), 16, Color.WHITE, Vector2(cx, y + 25))
	return y + 50.0


## Your average style on a track that runs to 125% of the city's style par, the par a white mark
## (no par: the track is the whole meter, notched at the run edges).
func _draw_style_bar(c: Control, avg: float, par: float, accent: Color) -> void:
	var w := c.size.x
	var cy := c.size.y * 0.5
	var full := par * 1.25 if par > 0.0 else 1.0
	c.draw_line(Vector2(0, cy), Vector2(w, cy), Color(1, 1, 1, 0.16), 2.0)
	var f := clampf(avg / full, 0.0, 1.0)
	if f > 0.0:
		c.draw_line(Vector2(0, cy), Vector2(w * f, cy), accent, 4.0)
		c.draw_line(Vector2(w * f, cy - 5), Vector2(w * f, cy + 5), Color.WHITE, 2.0)
	if par > 0.0:
		for e in RunStats.STYLE_REL_EDGES:
			var ex: float = float(e) / 1.25 * w
			c.draw_line(Vector2(ex, cy + 3), Vector2(ex, cy + 6), Color(1, 1, 1, 0.35), 1.0)
		var px := w / 1.25
		c.draw_line(Vector2(px, cy - 7), Vector2(px, cy + 7), Color(1, 1, 1, 0.9), 1.0)
		c.draw_string(Fonts.ui(600), Vector2(px - 8, cy - 10), "PAR", HORIZONTAL_ALIGNMENT_LEFT, -1, 8, Color(1, 1, 1, 0.7))
	else:
		for e in RunStats.STYLE_RUN_EDGES:
			var ex: float = float(e) * w
			c.draw_line(Vector2(ex, cy + 3), Vector2(ex, cy + 6), Color(1, 1, 1, 0.35), 1.0)


## The gear you spent the most of the run in (the results' accent colour).
static func _main_band(st: RunStats) -> int:
	var best := 0
	for i in st.band_ticks.size():
		if st.band_ticks[i] > st.band_ticks[best]:
			best = i
	return best


static func _delta_col(d: float) -> Color:
	return Tuning.band_color(0) if d < 0.0 else Color("#ff8a7a")


func _draw_trace(c: Control, st: RunStats) -> void:
	var w := c.size.x
	var h := c.size.y
	var vmax := 24.0
	for e in [10.0, 14.0, 18.0]:
		c.draw_line(Vector2(0, h - e / vmax * h), Vector2(w, h - e / vmax * h), Color(1, 1, 1, 0.08), 1.0)
	var n := st.trace.size()
	if n < 2:
		return
	var pt := func(i: int) -> Vector2: return Vector2(float(i) / (n - 1) * w, h - minf(st.trace[i], vmax) / vmax * h)
	for i in range(1, n):
		c.draw_line(pt.call(i - 1), pt.call(i), Tuning.band_color(st.trace_dim[i]), 2.0, true)
	var total := maxf(st.ticks, 1)
	var f := Fonts.mono(400)
	for k in st.cp_ticks.size():
		var cx: float = st.cp_ticks[k] / total * w
		var yy := 0.0
		while yy < h:
			c.draw_line(Vector2(cx, yy), Vector2(cx, minf(yy + 3, h)), Color(1, 1, 1, 0.28), 1.0)
			yy += 6.0
		c.draw_string(f, Vector2(cx + 3, 9), "CP%d" % (k + 1), HORIZONTAL_ALIGNMENT_LEFT, -1, 8, Color(1, 1, 1, 0.55))
	for b in st.bonk_ticks:
		var i := clampi(int(round(float(b) / RunStats.SAMPLE)), 0, n - 1)
		c.draw_arc(pt.call(i), 3.5, 0, TAU, 16, Color("#ff8a7a"), 1.2, true)


func _draw_icon(c: Control, icon: String) -> void:
	var s := c.size.x / 24.0
	var col := Color(1, 1, 1, 0.85)
	var pts: Array
	match icon:
		"flag": pts = [[Vector2(4, 22), Vector2(4, 3), Vector2(18, 3), Vector2(14, 8), Vector2(18, 13), Vector2(4, 13)]]
		"bolt": pts = [[Vector2(5, 19), Vector2(13, 4), Vector2(13, 12), Vector2(19, 12), Vector2(11, 22)]]
		"secret":
			pts = [[Vector2(12, 3), Vector2(21, 12), Vector2(12, 21), Vector2(3, 12), Vector2(12, 3)]]
			c.draw_rect(Rect2(Vector2(10, 10) * s, Vector2(4, 4) * s), col)
		"bonk": pts = [[Vector2(5, 5), Vector2(19, 19)], [Vector2(19, 5), Vector2(5, 19)]]
	for line in pts:
		var scaled := PackedVector2Array()
		for p in line:
			scaled.append(p * s)
		c.draw_polyline(scaled, col, 2.0 * s * 1.6, true)


# ======================================================================================
# Actions
# ======================================================================================

## Your best here and the board's #1 (when that's someone else), as replay runners.
func _replay_runners() -> Array:
	var out := []
	var lv := level.route_path()
	var mine := Boards.local_best(lv)
	var g := GhostCodec.decode(String(mine.get("ghost", "")))
	if not g.is_empty():
		out.append({"name": "You", "ghost": g, "color": GhostRun.MINE})
	var w := Boards.world_ghost(lv)
	if not w.is_empty() and String(w.get("name", "")) != Boards.full_name() and not (w.get("ghost", {}) as Dictionary).is_empty():
		out.append({"name": "#1 " + String(w["name"]).get_slice("#", 0), "ghost": w["ghost"], "color": GhostRun.WORLD})
	return out


## The replay (scripts/ghost/replay_view.gd) over this city; back to the results after.
func open_replay() -> void:
	var rs := _replay_runners()
	if rs.is_empty():
		return
	_close()
	get_tree().paused = false
	var rv := ReplayView.new()
	rv.level = level
	rv.runners = rs
	rv.closed.connect(func():
		get_tree().paused = true
		open_results(_results))
	level.add_child(rv)


## Photo mode (scripts/modes/photo_mode.gd): the run stays frozen; back to the pause menu after.
func open_photo() -> void:
	_close()
	get_tree().paused = true
	var ph := PhotoMode.new()
	ph.level = level
	ph.closed.connect(func():
		open_pause()
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE)
	level.add_child(ph)


## Back to the run. From the pause the glass opens back to the screen; `hold` (Resume, Esc) keeps
## the run frozen until it has, the rest (Restart, a co-op race...) go at once under it.
func resume(hold := false) -> void:
	var from_pause := mode == Mode.PAUSE and _fx.visible and _settings == null and not instant
	_tr_stop()
	var start: Array = [_fx.centre, _fx.r_out]
	var old: Control = _lift() if from_pause else null
	_close()
	_was_captured = false
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	if not from_pause:
		get_tree().paused = false
		return
	# (the run stays frozen while the glass opens back to the screen, then goes: owner's mockup
	# t_pause2; a new screen on top cuts it short and the run goes at once)
	_back.visible = true
	_fx.visible = true
	_hud_hold(true)  # (the HUD comes back once the glass is the screen again)
	if not hold:
		get_tree().paused = false
	var c1 := _vs() * 0.5
	var r_cov := _fx.cover_r(c1) / 0.91 + 6.0
	_play("resume", 0.45, func(t: float):
		var k := BezelFx.io(t / 0.45)
		_fx.centre = (start[0] as Vector2).lerp(c1, k)
		_fx.r_out = lerpf(float(start[1]), r_cov, k)
		_fx.r_in = _fx.r_out * 0.91
		_look(0.0, lerpf(0.72, 1.0, k), lerpf(0.5, 0.0, k), 0.0)
		if is_instance_valid(old):
			old.modulate.a = 1.0 - BezelFx.seg(t, 0.0, 0.16)
		_fx.apply(), func():
			_fx.visible = false
			_back.visible = false
			_blur.set_shader_parameter("radius", 7.0)
			if mode == Mode.NONE:
				_hud_hold(false)
				get_tree().paused = false, func():
			if mode == Mode.NONE:
				_hud_hold(false)
				get_tree().paused = false)
	_lifted = old


func _restart() -> void:
	if mode == Mode.RESULTS and _results.get("b2b", false):
		_b2b_run(_results["cities"], String(_results.get("style", "")))  # (a set's results: the same set again)
		return
	resume()
	level.restart()


func _start_route(i: int) -> void:
	if i < 0 or i >= _routes.size() or _diving:
		return
	if mode == Mode.ROUTES and _fx.visible and not instant and not (_coop_pick or _coop_switch):
		_dive_out(i)
		return
	_start_route_now(i)


func _start_route_now(i: int) -> void:
	if i < 0 or i >= _routes.size():
		return
	var path: String = _routes[i]["path"]
	if path == EndlessMenu.ROW:
		_dive_hand("Redline or bust" if EndlessMenu.E.redline else "Endless", true)
		EndlessMenu.start(self, EndlessMenu.E.redline, false)
		return
	if path == B2B_SET:
		var recent := BackToBack.sets()
		if _b2b_pick >= 0 and _b2b_pick < recent.size():
			_b2b_run(recent[_b2b_pick].get("cities", []), String(recent[_b2b_pick].get("style", "")))
		else:
			_b2b_start()
		return
	if path == RANDOM_CITY:
		path = _pick_city()
		for _k in 30:  # (No wall-runs: a city whose line has none)
			if Mutators.allowed(Mutators.pick, path):
				break
			path = _pick_city()
	if _coop_pick:
		_coop_pick = false
		Coop.host(path)
		open_coop()
		return  # (Coop loads the level once the session's made)
	if _coop_switch:
		_coop_switch = false
		if Coop.playing():
			_close()
			Coop.switch_level(path)
			return
	Mutators.arm(path)  # (the Twist row's pick is for this place, its retries and Next city)
	Escape.arm(path)  # (and Escape's, the same way)
	var title := String(_routes[i]["name"])
	for r in _seed_pool:
		if r["path"] == path:
			title = _city_title(path)
	_go(path, title)


## Load a route or city by path (the loading screen first if it's a new one).
func _go(path: String, title: String) -> void:
	print("TRACE go %s from %s" % [path, level.route_path()])
	_dive_hand(title, path != level.route_path())
	if path != level.route_path():
		# The loading screen, drawn before the load blocks (scripts/ui/loading.gd).
		var ld := get_node_or_null("/root/Loading")
		if ld:
			await ld.begin(title)
	elif level.lazy_title and not level._gears_warmed:
		# (a lazy boot's title: what it skipped is made now, under the loading screen; Level._warm_title_bg)
		var ld2 := get_node_or_null("/root/Loading")
		if ld2:
			await ld2.begin(title)
		await level.warm_title_rest()
		if ld2:
			ld2.finish()
	get_tree().paused = false
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	if path == level.route_path():
		_close()
		_was_captured = false
		level._at_title = false
		level.restart()
	elif path.ends_with(".json"):
		# A map from the map editor (data/maps): built when it loads.
		MapPlay.pending = path
		get_tree().change_scene_to_file.call_deferred("res://scenes/map_play.tscn")
	else:
		get_tree().change_scene_to_file.call_deferred(path)


func _route_index() -> int:
	for i in _routes.size():
		if _routes[i]["path"] == level.route_path():
			return i
	if _in_city():
		return _city_index()
	return -1


## Where the random City entry sits in the list (-1 with no cities).
func _city_index() -> int:
	for i in _routes.size():
		if _routes[i]["path"] == RANDOM_CITY:
			return i
	return -1


## A random city from the pool, not the one just played (nor the one you're in).
func _pick_city() -> String:
	var paths := _city_pool.map(func(r): return String(r["path"]))
	if _city_style != "":
		# (a style picked on the City row: a random city of that style; CityTags)
		var styled := paths.filter(func(p): return CityTags.has(p, _city_style))
		if not styled.is_empty():
			paths = styled
	var fresh := paths.filter(func(p): return p != _last_city and p != level.route_path())
	var pick: String = (fresh if not fresh.is_empty() else paths).pick_random()
	_last_city = pick
	return pick


## The route list: the listed routes, the random City, then the saved cities (owner: "put city
## above saved cities always"), in the order they were saved.
func _make_route_list() -> void:
	_routes = _menu_routes.duplicate()
	if not _city_pool.is_empty():
		_routes.append({"name": "City", "path": RANDOM_CITY, "bands": [0, 1, 2, 3],
			"line": "A different city every run. There are %d of them." % _city_pool.size()})
		_routes.append({"name": "Back to back", "path": B2B_SET, "bands": [0, 1, 2, 3],
			"line": "Random cities one after another on one clock. Each is a random city of the style picked on City."})
		_routes.append(EndlessMenu.row())
	for path in saved_cities():
		for r in _seed_pool:
			if String(r["path"]) == String(path):
				_routes.append({"name": _city_title(String(path)) + " · saved", "path": path, "saved": true,
					"bands": r.get("bands", [0, 1, 2]), "line": r.get("line", "")})
				break


## Remove a saved city (owner: "let me delete saved cities").
func _unsave(path: String) -> void:
	var saved := saved_cities()
	saved.erase(path)
	var f := FileAccess.open(SAVED_CITIES, FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify(saved))
		f.close()
	Boards.push_save()
	_make_route_list()
	_route_sel = clampi(_route_sel, 0, maxi(_routes.size() - 1, 0))
	if mode == Mode.ROUTES:
		_build_routes()


static func saved_cities() -> Array:
	if not FileAccess.file_exists(SAVED_CITIES):
		return []
	var v = JSON.parse_string(FileAccess.get_file_as_string(SAVED_CITIES))
	return v if v is Array else []


## A city's seed from its path (data/maps/city_8148_gear.json -> 8148), or -1.
static func city_seed(path: String) -> int:
	var f := path.get_file()
	if not f.begins_with("city_"):
		return -1
	var num := f.substr(5).get_slice("_", 0).get_slice(".", 0)
	return int(num) if num.is_valid_int() else -1


## The seed box (owner: "we need a seed input thing"): type a city's seed to play that city.
## Cities are generated offline and bot-proven, so a seed opens one of the game's cities.
## A city's path from its number (City 1 ... City N, or an old id); "" if there's none.
func _seed_path(text: String) -> String:
	var t := text.strip_edges()
	if not t.is_valid_int():
		return ""
	var n := CityNumbers.count()
	var want := int(t)
	var id := CityNumbers.id_for(want) if want >= 1 and want <= n else want
	for r in _seed_pool:
		if city_seed(String(r["path"])) == id:
			return String(r["path"])
	return ""


func _seed_go(text: String) -> void:
	var t := text.strip_edges()
	var n := CityNumbers.count()
	if not t.is_valid_int():
		_seed_msg.text = "A city is a number from 1 to %d." % n if n > 0 else "A seed is a number."
		return
	var want := int(t)
	# City 1 ... City N; an old internal id (like 8148) still finds its city
	var id := CityNumbers.id_for(want) if want >= 1 and want <= n else want
	for r in _seed_pool:
		if city_seed(String(r["path"])) == id:
			Escape.arm(String(r["path"]))  # (Escape, if picked, goes on a city you type too)
			_go(String(r["path"]), CityNumbers.title(String(r["path"])))
			return
	if want >= 1 and want <= n:
		_seed_msg.text = "City %d is closed. Try another number." % want
		return
	_seed_msg.text = ("No city %d. They go from 1 to %d." % [want, n]) if n > 0 else "No cities yet."


func _seed_box(x: float, y: float, stacked := false) -> void:
	_lab("Seed", Fonts.ui(600), 12, SOFT, Vector2(x, y))
	_seed_edit = LineEdit.new()
	_seed_edit.position = Vector2(x, y + 22)
	_seed_edit.size = Vector2(200, 40)
	_seed_edit.placeholder_text = "1 to %d" % CityNumbers.count()
	_seed_edit.max_length = 9
	_seed_edit.add_theme_font_override("font", Fonts.ui(400))
	_seed_edit.add_theme_font_size_override("font_size", 20)
	_seed_edit.add_theme_color_override("font_color", Color.WHITE)
	_seed_edit.add_theme_color_override("font_placeholder_color", Color(1, 1, 1, 0.3))
	_seed_edit.add_theme_color_override("caret_color", Color.WHITE)
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(1, 1, 1, 0.06)
	sb.border_color = Color(1, 1, 1, 0.35)
	sb.border_width_bottom = 2
	sb.content_margin_left = 10
	sb.content_margin_right = 10
	_seed_edit.add_theme_stylebox_override("normal", sb)
	var sf := sb.duplicate() as StyleBoxFlat
	sf.border_color = Color.WHITE
	_seed_edit.add_theme_stylebox_override("focus", sf)
	_seed_edit.text_submitted.connect(_seed_go)
	_root.add_child(_seed_edit)
	var go := _row("Play", func(): _seed_go(_seed_edit.text), Vector2(x, y + 72) if stacked else Vector2(x + 216, y + 28), true)
	go.add_theme_font_size_override("font_size", 16)
	_seed_msg = _lab("Type a city's number and press Enter.", Fonts.ui(400), 11, SOFT, Vector2(x, y + (104 if stacked else 72)))
	var here := CityNumbers.of(level.route_path()) if level else -1
	if here >= 0:
		_seed_msg.text = "You're in city %d." % here


func _city_title(path: String) -> String:
	if city_seed(path) >= 0:
		return CityNumbers.title(path)  # (City 1 ... City N: owner 2026-11-22, "renumber the maps so seeds make more sense")
	for r in _city_pool:
		if r["path"] == path:
			return String(r["name"]).replace(" (shift world)", "").replace("Gear City", "City")
	return "City"


## Save or unsave the city you're in; the row's text follows.
# ---- saved and shared replays (owner 2026-11-23; scripts/net/replays.gd) ----------------------------

var _replay_note: Label
var _daily_note: Label
var _rp_pick := -1  ## (unused index kept for the list's selection)
var _rp_cur := {}  ## the run whose page is open ({}: the list)
var _rp_msg := ""
var _rp_after := "account"


var _links := []  ## the results' quiet links and the dots between: [label, its row ({} for a dot)]


## Lay the quiet links out left to right (again when Save's label changes: "Copy replay link" is longer).
func _flow_links() -> void:
	if _links.is_empty() or not is_instance_valid(_links[0][0]):
		return
	var lx: float = (_links[0][1] as Dictionary).get("x", (_links[0][0] as Label).position.x)
	for it in _links:
		var l: Label = it[0]
		var r: Dictionary = it[1]
		l.size.x = 0.0
		l.position.x = lx
		if not r.is_empty():
			r["x"] = lx
			(r["dash"] as Control).position.x = lx
			(r["dash"] as Control).size.x = l.get_minimum_size().x
		lx += l.get_minimum_size().x + (10.0 if r.is_empty() else 12.0)


## A big results action (Next city, Retry): a row, larger, its underline under it.
func _row_big(text: String, act: Callable, pos: Vector2) -> Label:
	var l := _row(text, act, pos, true)
	l.add_theme_font_size_override("font_size", 26)
	var mark: Control = _rows[_rows.size() - 1]["dash"]
	mark.position.y = pos.y + l.get_minimum_size().y + 2.0
	mark.size.x = l.get_minimum_size().x
	return l


## Results' one Save: the city into Saved (a city) and the run into Replays (when there's one), then
## the link. Only when there's something to keep.
func _can_keep() -> bool:
	return _in_city() or _has_run()


func _has_run() -> bool:
	return String(Replays.last.get("level", "")) == level.route_path() and not _results.get("practice", false) and not _results.has("twist")


func _keep_label() -> String:
	var city_done := not _in_city() or saved_cities().has(level.route_path())
	if not _has_run():
		return "Saved" if city_done else "Save"
	if not city_done or not Replays.is_saved(Replays.last):
		return "Save"
	return _replay_save_label()  # (Copy replay link, or Replay saved while it uploads)


func _keep(row_ref: Array) -> void:
	if _in_city() and not saved_cities().has(level.route_path()):
		_toggle_save([])
	if _has_run():
		_replay_save(row_ref)  # (saves the run; once saved, copies its link)
	if not row_ref.is_empty() and is_instance_valid(row_ref[0]):
		(row_ref[0] as Label).text = _keep_label()
		_flow_links()


func _replay_save_label() -> String:
	if not Replays.is_saved(Replays.last):
		return "Save replay"
	var e := _saved_of(Replays.last)
	return "Copy replay link" if String(e.get("id", "")) != "" else "Replay saved"


func _saved_of(r: Dictionary) -> Dictionary:
	for e in Replays.saved:
		if int(e.get("at", 0)) == int(r.get("at", -1)) and String(e.get("level", "")) == String(r.get("level", "")):
			return e
	return {}


func _replay_save(row_ref: Array) -> void:
	var note := func(t: String):
		if is_instance_valid(_replay_note):
			_replay_note.text = t
		if not row_ref.is_empty() and is_instance_valid(row_ref[0]):
			(row_ref[0] as Label).text = _replay_save_label()
			_flow_links()
	if not Replays.is_saved(Replays.last):
		Replays.save_last(func(err: String):
			note.call(err if err != "" else "Replay saved (Account, Replays). Copy replay link shares it."))
		return
	var e := _saved_of(Replays.last)
	Replays.share(e, func(url: String, err: String):
		note.call(err if err != "" else "Link copied: %s" % url))


## Replays (owner 2026-11-29, "redesign" with Account into the flood family): a bone field; your saved
## runs as big rows on the left (city and time, the date under the picked one); on the right the picked
## run's city turning in a framed plate, its time big under it.
var _rp_list: Array = []  ## the rows' runs, for the plate to follow the pick


func open_replays() -> void:
	_fl_open(Mode.REPLAYS)
	_fl_scene(BONE)
	_gv_set("", _rc)
	if not _rp_cur.is_empty():
		_replay_detail(_rp_cur)
		return
	_rp_after = "account"
	_fl_head("Replays", "Esc back", [], "", func(_id): pass)
	_lab("Replays", Fonts.ui(700), 64, INK, Vector2(40, 92))
	_lab("Runs you saved from the results screen. Watch them, race them, or send the link to a friend.", Fonts.ui(500), 14, _inkc(0.75), Vector2(43, 178))
	var y := 222.0
	_rp_list = []
	if Replays.saved.is_empty():
		_lab("Nothing saved yet.", Fonts.ui(700), 28, INK, Vector2(43, y))
		_lab("Finish a run, then pick Save replay on the results screen.", Fonts.ui(500), 14, _inkc(0.7), Vector2(43, y + 42))
	var shown := mini(Replays.saved.size(), 6)
	for i in shown:
		var e: Dictionary = Replays.saved[i]
		var when := Time.get_datetime_dict_from_unix_time(int(e.get("at", 0)))
		const MON := ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
		var sub := "%d %s" % [int(when["day"]), MON[int(when["month"]) - 1]] + (" · on this computer" if String(e.get("id", "")) == "" else "")
		_big_row("%s   %s" % [Replays.city_label(String(e.get("level", ""))), RunStats.fmt(int(e.get("ticks", 0)))], func():
			_rp_cur = e
			_rp_msg = ""
			open_replays(), 61.0, y + i * 58.0, 58.0, sub)
		_rp_list.append(e)
	if Replays.saved.size() > shown:
		_lab("and %d more" % (Replays.saved.size() - shown), Fonts.ui(500), 12, _inkc(0.6), Vector2(43, y + shown * 58.0 + 14))
	if Replays.error != "":
		_lab(Replays.error, Fonts.ui(600), 13, INK, Vector2(43, 600))
	if not _rp_list.is_empty():
		var vs := _vs()
		_fl_plate(Rect2(vs.x - 560.0, 110, 500, 300), String(_rp_list[0].get("level", "")))
		_rp_plate_label(0)
		_select(0)
	_footer("W / S · Browse   Enter · Select   Esc · Back")
	if not _rp_synced:
		_rp_synced = true
		Replays.sync(func():
			if mode == Mode.REPLAYS and _rp_cur.is_empty():
				open_replays())


## The plate's words for the picked run: its time big, who and when under it.
var _rp_plate_labels: Array = []


func _rp_plate_label(i: int) -> void:
	for l in _rp_plate_labels:
		if is_instance_valid(l):
			l.queue_free()
	_rp_plate_labels = []
	if i < 0 or i >= _rp_list.size():
		return
	var e: Dictionary = _rp_list[i]
	var vs := _vs()
	var x := vs.x - 560.0
	var who := String(e.get("name", "")).get_slice("#", 0)
	_rp_plate_labels.append(_lab(RunStats.fmt(int(e.get("ticks", 0))), Fonts.ui(700), 56, INK, Vector2(x - 3, 426)))
	_rp_plate_labels.append(_lab(Replays.city_label(String(e.get("level", ""))) + ((" · " + who) if who != "" else ""), Fonts.ui(600), 13, _inkc(0.7), Vector2(x, 500)))


var _rp_synced := false


func _replay_detail(e: Dictionary) -> void:
	_rp_list = []
	_fl_head("Replays", "Esc back", [], "", func(_id): pass)
	var who := String(e.get("name", "")).get_slice("#", 0)
	_lab(Replays.city_label(String(e.get("level", ""))), Fonts.ui(700), 64, INK, Vector2(40, 92))
	_lab("%s%s" % [RunStats.fmt(int(e.get("ticks", 0))), (" · " + who) if who != "" and who.to_lower() != Boards.display_name().to_lower() else ""],
		Fonts.mono(500), 16, _inkc(0.75), Vector2(43, 178))
	var y := 224.0
	var rows := [["Watch", func(): _close_then(Replays.watch.bind(e, _rp_after)), "Play the run back"],
		["Race this run", func(): _race_replay(e), "It runs beside you as a ghost"],
		["Copy link", func():
			Replays.share(e, func(url: String, err: String):
				_rp_msg = err if err != "" else "Link copied: %s" % url
				if mode == Mode.REPLAYS:
					open_replays()), "Anyone with it can watch and race it"]]
	if Replays.saved.has(e):
		rows.append(["Delete", func():
			Replays.remove(e)
			_rp_cur = {}
			open_replays(), ""])
	else:
		rows.append(["Save", func():
			e["name"] = String(e.get("name", ""))
			Replays.saved.push_front(e)
			Replays.call("_store")
			_rp_msg = "Saved: it's in Account, Replays."
			open_replays(), "Keep it in your Replays"])
	rows.append(["Back", _replays_back, ""])
	for i in rows.size():
		_big_row(rows[i][0], rows[i][1], 61.0, y + i * 56.0, 56.0, rows[i][2])
	if _rp_msg != "":
		_lab(_rp_msg, Fonts.ui(600), 13, INK, Vector2(43, y + rows.size() * 56.0 + 16))
	var vs := _vs()
	_fl_plate(Rect2(vs.x - 560.0, 110, 500, 300), String(e.get("level", "")))
	_select(0)
	_footer("W / S · Browse   Enter · Select   Esc · Back")


func _close_then(f: Callable) -> void:
	_close()
	f.call()


## Race a saved or shared run: here at once when we're already in its city, or load it.
func _race_replay(e: Dictionary) -> void:
	if is_instance_valid(level) and level.route_path() == String(e.get("level", "")) and String(e.get("ghost", "")) != "":
		var g := GhostCodec.decode(String(e["ghost"]))
		Replays.rival = {"level": String(e["level"]), "name": String(e.get("name", "")).get_slice("#", 0), "ticks": int(e.get("ticks", 0)), "ghost": g}
		Boards.world_ghost_changed.emit(level.route_path())
		_rp_cur = {}
		_restart()
		return
	_close()
	Replays.race(e)


func _replays_back() -> void:
	var was := _rp_cur
	_rp_cur = {}
	if _rp_after == "link":
		open_title()
	elif not was.is_empty() and _rp_after == "account":
		open_replays()
	else:
		open_account()


## After watching a run in the viewer (Replays._play): what next for it.
func open_replay_done(r: Dictionary, after: String) -> void:
	get_tree().paused = true
	_rp_after = after
	_rp_cur = r  # (a shared run isn't saved here: its page offers Save)
	open_replays()


# ---- the daily city (owner 2026-11-23; Boards.daily, lib/daily.js) ---------------------------------

var _daily_view := ""  ## "" today, or the date being looked at
static var _city_style := ""  ## Solo's City row: a random city of this style ("" any; CityTags). Static: each level has its own menu, and New city on the results keeps the style (owner 2026-11-23)


## A city's chips: its personality tags, then its weather when it has some (Weather).
func _city_chips(path: String) -> Array:
	var out := CityTags.of(path).duplicate()
	var w := Weather.pick(path)
	if w != "clear":
		out.append(String(Weather.NAMES.get(w, w)))
	return out


var count_at := Vector2.ZERO  ## Solo's Back to back row: where its size chip is
var count_w := 0.0
var style_at := Vector2.ZERO  ## Solo's City row: where the style chip is (its click areas go over the row)
var style_w := 0.0


## Step the City row's style: -1 back, 1 on (0: on, or back with the right button).
func _step_style(d: int) -> void:
	var styles: Array = [""] + CityTags.ORDER
	_city_style = styles[wrapi(styles.find(_city_style) + d, 0, styles.size())]
	if mode == Mode.RESULTS:
		var keep := _sel
		open_results(_results)
		_select(mini(keep, _rows.size() - 1))
	else:
		_build_routes()


## A click area for the style chip (with its arrow drawn when `text` is given).
func _style_click(r: Rect2, d: int, text: String) -> void:
	_picker_click(r, d, text, _step_style)


## A click area for a ‹ value › picker: `step` takes -1 or 1 (0: on with the left button, back with the right).
func _picker_click(r: Rect2, d: int, text: String, step: Callable) -> void:
	if text != "":
		_lab(text, Fonts.ui(600), 15, Color.WHITE, r.position + Vector2(3, -1))
	var c := Control.new()
	c.position = r.position
	c.size = r.size
	c.mouse_filter = Control.MOUSE_FILTER_STOP
	c.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	c.gui_input.connect(func(e):
		if e is InputEventMouseButton and e.pressed and e.button_index in [MOUSE_BUTTON_LEFT, MOUSE_BUTTON_RIGHT]:
			get_viewport().set_input_as_handled()
			step.call(d if d != 0 else (1 if e.button_index == MOUSE_BUTTON_LEFT else -1)))
	_root.add_child(c)


## Small outlined tags in a row (a city's personality; CityTags). Returns their total width.
func _tag_chips(tags: Array, at: Vector2, bright := false) -> float:
	var x := at.x
	for tg in tags:
		var l := _lab(String(tg), Fonts.ui(600), 10, (INK if _ink else (Color.WHITE if bright else BONE)), Vector2(x + 7, at.y + 3))
		var box := ReferenceRect.new()
		box.editor_only = false
		box.border_color = _inkc(0.4) if _ink else Color(1, 1, 1, 0.5 if bright else 0.28)
		box.border_width = 1.0
		box.position = Vector2(x, at.y)
		box.size = Vector2(l.get_minimum_size().x + 14, 19)
		box.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_root.add_child(box)
		x += box.size.x + 6
	return x - at.x - 6.0


func _daily_detail() -> String:
	if Boards.daily.is_empty() or String(Boards.daily.get("date", "")) != String(Boards.daily.get("today", "")):
		if Boards.online() and Time.get_ticks_msec() - int(Boards.get("_daily_at")) > 60000:
			Boards.fetch_daily()
		return ""
	var me = Boards.daily.get("me")
	var nm := _city_title(String(Boards.daily.get("level", "")))
	return "%s · you're #%d" % [nm, int(me["rank"])] if me is Dictionary else nm


func _daily_left() -> String:
	var e = Boards.daily.get("ends_at")
	if e == null:
		return ""
	var s := int((float(e) - Time.get_unix_time_from_system() * 1000.0) / 1000.0)
	if s <= 0:
		return "A new city any moment"
	return "New city in %d h %02d min" % [s / 3600, (s % 3600) / 60] if s >= 3600 else "New city in %d min" % maxi(s / 60, 1)


## Daily (owner 2026-11-26, the flood family, concept 3 "the countdown"): a field in Daily's colour; the
## time to the next city huge at the top left, today's city under it as a framed plate (its model, start
## and finish marked); on the right the day's board as ink bars getting shorter down the places, you in
## ink, then your numbers and Run. (Before, owner 2026-11-23 "redo daily": the same parts, white on dark.)
func open_daily() -> void:
	_fl_open(Mode.DAILY)
	_fl_scene(_fl_colour("daily"))
	_dl_clock = null
	if EndlessMenu.daily_head(self):  # (its City / Endless tabs; Endless's page is drawn there)
		return
	var d := Boards.daily
	var want := _daily_view
	var vs := _vs()
	if not Boards.online():
		_lab("The daily city needs the boards, and they're off in this build.", Fonts.ui(500), 16, INK, Vector2(43, 120))
		_footer("Esc · Back")
		return
	var wrong_day := d.is_empty() or (want != "" and String(d.get("date", "")) != want) or (want == "" and String(d.get("date", "")) != String(d.get("today", "~")))
	if wrong_day and Boards.daily_failed:
		_lab("Can't reach the server for today's city.", Fonts.ui(500), 16, INK, Vector2(43, 120))
		_big_row("Try again", func():
			Boards.daily_failed = false
			open_daily(), 61.0, 156.0, 60.0)
		_select(0)
		_footer("Enter · Try again   Esc · Back")
		return
	if wrong_day or Time.get_ticks_msec() - int(Boards.get("_daily_at")) > 60000:
		Boards.fetch_daily(want, func():
			if mode == Mode.DAILY:
				open_daily())
		if wrong_day:
			_lab("Loading today's city…" if want == "" else "Loading…", Fonts.ui(500), 15, _inkc(0.75), Vector2(43, 120))
			_footer("Esc · Back")
			return
	var today := String(d.get("date", "")) == String(d.get("today", ""))
	var level_path := String(d.get("level", ""))
	var dt := Time.get_datetime_dict_from_unix_time(int(Time.get_unix_time_from_datetime_string(String(d["date"]) + "T12:00:00")))
	const DAYS := ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
	const MONTHS := ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
	var when := "%s %d %s" % [DAYS[int(dt["weekday"])], int(dt["day"]), MONTHS[int(dt["month"]) - 1]]
	var x := 43.0
	# the countdown, the hero (a past day: its date instead)
	_lab((when + " · " + _daily_left().to_lower()) if today else when + " · that day's board", Fonts.ui(500), 13, _inkc(0.72), Vector2(x, 104))
	if today and d.get("ends_at") != null:
		_lab("NEW CITY IN", Fonts.mono(500), 9, _inkc(0.6), Vector2(x, 130))
		_dl_end = float(d["ends_at"])
		_dl_clock = _lab(_dl_text(), Fonts.ui(700), 110, INK, Vector2(x - 5, 142))
	else:
		# (a past day's date, as big as fits left of the board: owner 2026-11-30, "Monday 23 November" ran under it)
		var hero := _lab(when, Fonts.ui(700), 64, INK, Vector2(x - 3, 150))
		var room := 580.0 - x - 28.0
		var hw := hero.get_minimum_size().x
		if hw > room:
			hero.add_theme_font_size_override("font_size", int(floor(64.0 * room / hw)))
			hero.position.y += (64.0 - 64.0 * room / hw) * 0.6
	# the city, a plate under it
	var ct := _lab(_city_title(level_path), Fonts.ui(700), 26, INK, Vector2(x, 284))
	var chips := _city_chips(level_path)  # (its tags, and its weather)
	if not chips.is_empty():
		_tag_chips(chips, Vector2(x + ct.get_minimum_size().x + 14.0, 290))
	_fl_plate(Rect2(x, 328, 470, vs.y - 328 - 86), level_path)
	# the board on the right: bars, longest first
	var rx := 580.0
	var rw := vs.x - rx - 43.0
	_lab("TODAY'S BOARD" if today else "THAT DAY'S BOARD", Fonts.mono(500), 9, _inkc(0.6), Vector2(rx, 104))
	var me = d.get("me")
	var tops: Array = d.get("top", [])
	var by := 124.0
	if tops.is_empty():
		_lab("Nobody yet. Be the first.", Fonts.ui(500), 14, _inkc(0.75), Vector2(rx, by))
		by += 28.0
	else:
		by = _fl_bars(tops.slice(0, 10), me, rx, by, rw, func(e): return RunStats.fmt(int(e.get("ticks", 0))))
	_lab("%d ran it %s · it resets at midnight Pacific" % [int(d.get("total", 0)), "today" if today else "that day"], Fonts.ui(500), 11, _inkc(0.62), Vector2(rx, by + 4))
	# your numbers, then Run
	var stats := [["YOUR BEST " + ("TODAY" if today else "THAT DAY"), RunStats.fmt(int(me["ticks"])) if me is Dictionary else "—"],
		["PLACE", ("#%d" % int(me["rank"])) if me is Dictionary else "—", ("of %d" % int(d.get("total", 0))) if me is Dictionary else ""]]
	if today:
		var days := Boards.streak_days(String(d.get("today", "")))
		stats.append(["DAYS IN A ROW", str(days), "", Boards.streak_next(String(d.get("today", "")))])  # (a case on days 3, 7 and 14; the next one, quietly)
	var y := _fl_stats(stats, rx, by + 30.0, 40.0)
	if not (me is Dictionary):
		_lab(("Run it to get on the board." if bool(Boards.call("_can_sync")) else "Sign in (Account) so your time goes on the day's board."),
			Fonts.ui(500), 12, _inkc(0.72), Vector2(rx + 420.0, by + 48.0))
	y += 4.0
	if today:
		_big_row("Run today's city", func():
			_daily_view = ""
			_go(level_path, "Daily · " + _city_title(level_path)), rx + 18.0, y, 50.0)
		y += 50.0
	var prev := Time.get_date_string_from_unix_time(int(Time.get_unix_time_from_datetime_string(String(d["date"]) + "T12:00:00")) - 86400)
	_big_row("The day before", func():
		_daily_view = prev
		open_daily(), rx + 18.0 + (330.0 if today else 0.0), y - (50.0 if today else 0.0), 50.0)
	if not today:
		_big_row("Back to today", func():
			_daily_view = ""
			open_daily(), rx + 18.0 + 300.0, y, 50.0)
	_select(0)  # (Run is the one action: "The day before" stays quiet until it's picked)
	_footer("Enter · Run      D · The day before      Q / E · City or Endless      Esc · Back" if today else "D · The day before      Esc · Back")


var _dl_clock: Label  ## Daily's countdown (ticks in _process)
var _dl_end := 0.0  ## ...to this (ms since the epoch)


func _dl_text() -> String:
	var s := maxi(int((_dl_end - Time.get_unix_time_from_system() * 1000.0) / 1000.0), 0)
	return "%d:%02d:%02d" % [s / 3600, (s % 3600) / 60, s % 60]


## A framed plate showing a city's model (Daily, Co-op): an ink frame, the model cropped into it.
func _fl_plate(r: Rect2, path: String) -> void:
	# (a frame only: the model is drawn under the menu's words, in the gap)
	var fr := _ink_plate(r.position - Vector2(6, 6), r.size + Vector2(12, 12), Color(0, 0, 0, 0), 6, INK)
	(fr.get_theme_stylebox("panel") as StyleBoxFlat).set_border_width_all(7)
	_gv_rect = r
	_gv_set(path, _rc)


## A board as ink bars, each place's a little shorter than the one above; yours in ink with white words.
## Returns the y under it.
func _fl_bars(rows: Array, me: Variant, x: float, y: float, w: float, fmt: Callable, step := 27.0) -> float:
	var mine_name := Boards.full_name()
	var shown := false
	var bar := func(i: int, rank: int, nm: String, v: String, mine: bool, ry: float) -> void:
		var bw := w * (1.0 - 0.045 * i)
		_ink_plate(Vector2(x, ry), Vector2(bw, step - 4.0), INK if mine else _inkc(0.13), 3)
		if mine:
			_lab_raw("%d" % rank, Fonts.mono(600), 11, Color(1, 1, 1, 0.75), Vector2(x + 10, ry + 4))
			_lab_raw("You", Fonts.ui(700), 15, Color.WHITE, Vector2(x + 44, ry + 1))
			_lab_raw(v, Fonts.mono(600), 11, Color.WHITE, Vector2(x + bw - 10, ry + 4), 1.0)
		else:
			_lab("%d" % rank, Fonts.mono(600), 11, _inkc(0.6), Vector2(x + 10, ry + 4))
			_lab(nm, Fonts.ui(500), 15, INK, Vector2(x + 44, ry + 1))
			_lab(v, Fonts.mono(600), 11, _inkc(0.85), Vector2(x + bw - 10, ry + 4), 1.0)
	for i in rows.size():
		var e: Dictionary = rows[i]
		var mine := String(e.get("name", "")) == mine_name
		shown = shown or mine
		bar.call(i, int(e.get("rank", i + 1)), String(e.get("name", "")).get_slice("#", 0), String(fmt.call(e)), mine, y + i * step)
	y += rows.size() * step
	if me is Dictionary and not shown and not rows.is_empty():
		bar.call(rows.size(), int(me["rank"]), "You", String(fmt.call(me)), true, y + 4.0)
		y += step + 4.0
	return y


## Numbers in a row, a caption over each ([caption, number, after it, under it]). Returns the y under.
func _fl_stats(stats: Array, x: float, y: float, gap := 28.0) -> float:
	var sx := x
	var bottom := y + 46.0
	for st in stats:
		var cl := _lab(String(st[0]), Fonts.mono(500), 9, _inkc(0.6), Vector2(sx, y))
		var v := _lab(String(st[1]), Fonts.ui(600), 26, INK, Vector2(sx, y + 12))
		var wv := v.get_minimum_size().x
		if st.size() > 2 and String(st[2]) != "":
			var e := _lab(String(st[2]), Fonts.ui(500), 13, _inkc(0.7), Vector2(sx + wv + 5.0, y + 25))
			wv += 5.0 + e.get_minimum_size().x
		if st.size() > 3 and String(st[3]) != "":
			_lab(String(st[3]), Fonts.ui(500), 11, _inkc(0.62), Vector2(sx, y + 46))
			bottom = y + 62.0
		sx += maxf(wv, cl.get_minimum_size().x) + gap
	return bottom


func _toggle_save(row_ref: Array) -> void:
	var path := level.route_path()
	var saved := saved_cities()
	if saved.has(path):
		saved.erase(path)
	else:
		saved.append(path)
	var f := FileAccess.open(SAVED_CITIES, FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify(saved))
		f.close()
	_make_route_list()
	Boards.push_save()  # (owner: "save based on account")
	if not row_ref.is_empty() and is_instance_valid(row_ref[0]):
		(row_ref[0] as Label).text = _save_label()
		_flow_links()


func _save_label() -> String:
	return "Saved" if saved_cities().has(level.route_path()) else "Save city"


func _in_city() -> bool:
	return _city_pool.any(func(r): return r["path"] == level.route_path())


## The City entry's best line: how many of the pool you've cleared.
func _city_cleared() -> int:
	var bests := RunStats.load_bests()
	return _city_pool.filter(func(r): return Boards.best_anywhere(String(r["path"]), int(bests.get(r["path"], {}).get("ticks", 0))) > 0).size()


func _route_name() -> String:
	if level.has_meta("endless"):
		return "Daily Endless" if level.route_path().begins_with("endless://daily") else ("Redline or bust" if level.route_path().ends_with("/redline") else "Endless")
	if _in_city() or city_seed(level.route_path()) >= 0:
		return _city_title(level.route_path())
	var i := _route_index()
	return _routes[i]["name"] if i >= 0 else String(level.name).capitalize()


# ======================================================================================
# Input
# ======================================================================================

func _process(_dt: float) -> void:
	_locker_tick(_dt)
	if mode == Mode.DAILY and is_instance_valid(_dl_clock):
		_dl_clock.text = _dl_text()
	if mode == Mode.VERSUS and Versus.phase == "queue" and is_instance_valid(_vs_clock):
		_vs_clock.text = _vs_clock_text()  # (every frame: it only changed when a poll rebuilt the screen; owner 2026-11-29)
	_tr_tick(_dt)
	_gv_tick(_dt)
	if mode != Mode.NONE:
		_blur.set_shader_parameter("amount", minf(_blur.get_shader_parameter("amount") + _dt / 0.15, 1.0))
		return
	# Losing the mouse while playing (Esc, or the browser taking pointer lock back) pauses. Not
	# under a replay, which frees the mouse itself (owner 2026-11-22: "it shows the pause menu over
	# a replay and i cant close it").
	var cap := Input.mouse_mode == Input.MOUSE_MODE_CAPTURED
	if ReplayView.showing > 0 or PhotoMode.showing:
		_was_captured = false
		return
	if _was_captured and not cap and level.running:
		open_pause()
	_was_captured = cap


func _unhandled_input(e: InputEvent) -> void:
	if _diving:
		if e is InputEventKey or e is InputEventMouseButton:
			get_viewport().set_input_as_handled()
		return
	if Level.dev_keys() and e is InputEventKey and e.pressed and not e.echo and (e as InputEventKey).keycode == KEY_F1 and mode != Mode.NONE \
			and not (level and level.get_parent() is MapEditor):
		# The map editor, from the title or any menu (the level's own F1 is paused under a menu).
		get_tree().paused = false
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
		get_tree().change_scene_to_file.call_deferred("res://scenes/map_editor.tscn")
		get_viewport().set_input_as_handled()
		return
	if mode == Mode.CARD and e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
		get_viewport().set_input_as_handled()
		_card_next()
		return
	if _settings and mode in [Mode.TITLE, Mode.PAUSE, Mode.RESULTS]:
		if e is InputEventKey or e is InputEventMouseButton:
			get_viewport().set_input_as_handled()
			_settings.input(e)
		return
	if mode == Mode.TITLE and e is InputEventMouseButton and e.pressed:
		get_viewport().set_input_as_handled()
		if Time.get_ticks_msec() - _title_at < 300:
			return  # (a click from the screen before, not one meant for the title)
		match e.button_index:
			MOUSE_BUTTON_LEFT: _title_click(_dial.get_global_transform().affine_inverse() * (e as InputEventMouseButton).position)
		return
	if mode == Mode.NONE or not (e is InputEventKey and e.pressed and not e.echo):
		return
	var k := (e as InputEventKey).physical_keycode
	if mode == Mode.TITLE:
		get_viewport().set_input_as_handled()
		_title_input(k)
		return
	if mode == Mode.CARD:
		get_viewport().set_input_as_handled()
		if k in [KEY_SPACE, KEY_ENTER, KEY_KP_ENTER, KEY_E, KEY_D, KEY_RIGHT]:
			_card_next()
		elif k == KEY_ESCAPE:
			_card_next(true)
		return
	var up := k in [KEY_W, KEY_UP] or (mode == Mode.RESULTS and k in [KEY_A, KEY_LEFT])
	var down := k in [KEY_S, KEY_DOWN] or (mode == Mode.RESULTS and k in [KEY_D, KEY_RIGHT])
	get_viewport().set_input_as_handled()
	if mode == Mode.ROUTES:
		var rows := _tab_rows()
		if up or down:
			if not rows.is_empty():
				_route_sel = rows[wrapi(rows.find(_route_sel) + (1 if down else -1), 0, rows.size())]
				_route_opt = 0
			_build_routes()
		elif k in [KEY_Q, KEY_E]:
			var tabs := _route_tabs().map(func(tb): return tb[0])
			_set_tab(tabs[wrapi(tabs.find(_route_tab) + (1 if k == KEY_E else -1), 0, tabs.size())])
		elif k == KEY_TAB and _route_sel < _routes.size():
			_route_opt = wrapi(_route_opt + 1, 0, maxi(_place_opts(_routes[_route_sel]).size(), 1))
			_build_routes()
		elif k in [KEY_ENTER, KEY_KP_ENTER, KEY_SPACE]:
			_start_route(_route_sel)
		elif k in [KEY_A, KEY_LEFT, KEY_D, KEY_RIGHT] and _route_sel < _routes.size():
			var po := _place_opts(_routes[_route_sel])
			if not po.is_empty():
				_opt_step(po[clampi(_route_opt, 0, po.size() - 1)], 1 if k in [KEY_D, KEY_RIGHT] else -1)
		elif k == KEY_L:
			_step_limit(1)
		elif k in [KEY_DELETE, KEY_BACKSPACE, KEY_X] and _route_sel < _routes.size() and bool(_routes[_route_sel].get("saved", false)):
			_unsave(String(_routes[_route_sel]["path"]))
		elif k == KEY_ESCAPE:
			_route_back()
		return
	if mode == Mode.GUIDE:
		if k in [KEY_Q, KEY_A, KEY_LEFT, KEY_W, KEY_UP]:
			GuideScreen.page -= 1
			open_guide()
		elif k in [KEY_E, KEY_D, KEY_RIGHT, KEY_S, KEY_DOWN, KEY_TAB]:
			GuideScreen.page += 1
			open_guide()
		elif k == KEY_ESCAPE:
			_levels_to_title()
		return
	if mode == Mode.LOCKER:
		_lk_key(k)  # (its grid moves up and down by rows: before the list's W / S, which took them; owner 2026-11-26)
		return
	if up or down:
		_select(wrapi(_sel + (1 if down else -1), 0, _rows.size()))
	elif k in [KEY_ENTER, KEY_KP_ENTER, KEY_SPACE] and _rows.size() > 0:
		(_rows[_sel]["act"] as Callable).call()
	elif k == KEY_R and mode in [Mode.PAUSE, Mode.RESULTS]:
		_restart()
	elif k in [KEY_Q, KEY_E] and mode == Mode.RESULTS and _in_city():
		_step_style(1 if k == KEY_E else -1)  # (Next city's style, on the results)
	elif k == KEY_ESCAPE and mode == Mode.RESULTS:
		open_settings()
	elif k == KEY_ESCAPE and mode == Mode.ACCOUNT:
		open_title()
	elif mode == Mode.DAILY and k in [KEY_Q, KEY_E]:
		EndlessMenu.step_tab(1 if k == KEY_E else -1)
		_daily_view = ""
		open_daily()
	elif mode == Mode.DAILY and k == KEY_D and not Boards.daily.is_empty() and EndlessMenu.daily_tab == "city":
		_daily_view = Time.get_date_string_from_unix_time(int(Time.get_unix_time_from_datetime_string(String(Boards.daily.get("date", "")) + "T12:00:00")) - 86400)
		open_daily()
	elif k == KEY_ESCAPE and mode == Mode.DAILY:
		if _daily_view != "":
			_daily_view = ""
			open_daily()
		else:
			_levels_to_title()  # (the colour drains back into the title ring)
	elif k == KEY_ESCAPE and mode == Mode.REPLAYS:
		_replays_back()
	elif mode == Mode.LOCKER:
		_lk_key(k)
	elif mode == Mode.COOP and Coop.in_lobby() and not (get_viewport().gui_get_focus_owner() is LineEdit):
		if k == KEY_ESCAPE:
			Coop.leave()
			open_coop()
		elif k in [KEY_ENTER, KEY_KP_ENTER] and Coop.is_host():
			_coop_start()
		elif k == KEY_C:
			DisplayServer.clipboard_set(Coop.code())
	elif k == KEY_ESCAPE and mode == Mode.COOP:
		_levels_to_title()
	elif mode == Mode.VERSUS and Versus.phase == "lobby" and not (get_viewport().gui_get_focus_owner() is LineEdit):
		_lobby_key(k)
	elif k == KEY_ESCAPE and mode == Mode.VERSUS and _vs_board:
		_vs_board = false
		open_versus()
	elif k == KEY_ESCAPE and mode == Mode.VERSUS:
		if _vs_hist and _vs_hist_pick >= 0:
			_vs_hist_pick = -1
			_vs_hist_note = ""
			open_versus()
			return
		if _vs_hist:
			_vs_hist = false
			open_versus()
			return
		if Versus.phase == "queue":
			Versus.leave()
		_levels_to_title()
	elif k == KEY_ESCAPE and mode == Mode.PAUSE:
		resume(true)


func _route_back() -> void:
	_coop_switch = false
	if _coop_pick:
		_coop_pick = false
		open_coop()
		return
	match _routes_from:
		Mode.PAUSE: open_pause()
		Mode.RESULTS: open_results(_results)
		_: _levels_to_title()


func _route_hit(e: InputEvent, i: int) -> void:
	if _diving:
		return
	if e is InputEventMouseMotion and _route_sel != i:
		_route_sel = i
		_build_routes.call_deferred()
	elif e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
		_start_route(i)
	elif e is InputEventMouseButton and e.pressed and e.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]:
		var rows := _tab_rows()
		_route_sel = rows[clampi(rows.find(_route_sel) + (1 if e.button_index == MOUSE_BUTTON_WHEEL_DOWN else -1), 0, rows.size() - 1)]
		_build_routes.call_deferred()


func _row_hit(e: InputEvent, i: int) -> void:
	if e is InputEventMouseMotion and _sel != i:
		_select(i)
	elif e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
		# (the click is this row's: done with here, so it can't also land on the screen the row
		# opens; owner 2026-11-23, Main menu's click fell through onto the title's Quit and the
		# game closed)
		get_viewport().set_input_as_handled()
		_select(i)
		(_rows[i]["act"] as Callable).call()


# ======================================================================================
# Building blocks
# ======================================================================================



func _open(m: Mode) -> void:
	var was := mode
	_tr_stop()
	_fx.visible = false
	_fx.land_flood()
	_fx.field = Color(0, 0, 0, 0)
	_fx.rim_w = 0.0
	_ink = false
	_retone = false
	_gv_on = false
	_fx.dots = []
	_fx.sweep = false
	_fx.win = Rect2()
	_gv_rect = Rect2()
	_blur.set_shader_parameter("radius", 7.0)
	mode = m
	_hud_hold(true)
	Versus.watch_online = m == Mode.VERSUS  # (the 1v1 screen's who's-on line; open_versus asks at once)
	_settings = null
	get_tree().paused = true
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	_back.visible = true
	if was == Mode.NONE:
		_blur.set_shader_parameter("amount", 0.0)
	_blur.set_shader_parameter("dim", 0.45)
	_blur.set_shader_parameter("desat", 0.35)
	_blur.set_shader_parameter("vignette", 0.0)
	_clear_root()


## The run's HUD fades out under a menu, back on resume (ui review 2026-11-24: it showed through).
func _hud_hold(on: bool) -> void:
	if level and is_instance_valid(level) and is_instance_valid(level.hud):
		level.hud.hold("menu", on)


func _close() -> void:
	_gv_clear()
	_tr_stop()
	_fx.visible = false
	_ink = false
	_retone = false
	_gv_on = false
	_fx.win = Rect2()
	_blur.set_shader_parameter("radius", 7.0)
	mode = Mode.NONE
	_hud_hold(false)
	_settings = null
	_back.visible = false
	_clear_root()


func _clear_root() -> void:
	_rows.clear()
	_ink = false
	_retone = false
	_fl_hints = null
	_hints_x = 43.0
	# (the Locker's turning glove and watch live on between rebuilds: lifted out before their boxes go)
	if _lk_live and _lk_live.get_parent():
		_lk_live.get_parent().remove_child(_lk_live)
	if _lk_watch_live and _lk_watch_live.get_parent():
		_lk_watch_live.get_parent().remove_child(_lk_watch_live)
	for c in _root.get_children():
		_root.remove_child(c)
		c.queue_free()


## A label at `pos`; ax 1 right-aligns it on pos.x.
func _lab(text: String, font: Font, size: int, color: Color, pos: Vector2, ax := 0.0) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_override("font", font)
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", _tone_text(color))
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(l)
	l.position = pos - Vector2(l.get_minimum_size().x * ax, 0)
	return l


func _rule(x: float, y: float, w: float) -> void:
	var r := ColorRect.new()
	r.color = _tone(RULE)
	r.position = Vector2(x, y)
	r.size = Vector2(w, 1)
	r.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(r)


## A selectable row. Vertical lists get a leading dash; horizontal ones an underline.
func _row(text: String, act: Callable, pos: Vector2, horiz := false) -> Label:
	var l := _lab(text, Fonts.ui(500), 21 if not horiz else 16, SOFT, pos + (Vector2(38, 0) if not horiz else Vector2.ZERO))
	l.mouse_filter = Control.MOUSE_FILTER_STOP
	var mark := ColorRect.new()
	mark.color = _tone(Color.WHITE)
	mark.mouse_filter = Control.MOUSE_FILTER_IGNORE
	if horiz:
		mark.position = pos + Vector2(0, l.get_minimum_size().y + 2)
		mark.size = Vector2(l.get_minimum_size().x, 1)
	else:
		mark.position = pos + Vector2(0, l.get_minimum_size().y * 0.55)
		mark.size = Vector2(24, 1)
	_root.add_child(mark)
	l.gui_input.connect(_row_hit.bind(_rows.size()))
	_rows.append({"node": l, "act": act, "dash": mark, "horiz": horiz, "x": l.position.x})
	return l


func _select(i: int) -> void:
	_sel = i
	if mode == Mode.VERSUS and _vs_hist and _vs_hist_pick < 0 and i < _vs_hist_rows.size():
		_vs_fill_detail(i)
	if mode == Mode.REPLAYS and i >= 0 and i < _rp_list.size():
		_gv_set(String(_rp_list[i].get("level", "")), _rc)
		_rp_plate_label(i)
	for j in _rows.size():
		var r: Dictionary = _rows[j]
		var on := j == i
		var l: Label = r["node"]
		if r.get("big", false):
			# (the pause's rows: the picked one bigger and bold)
			var fsz: int = r["fs_on"] if on else r["fs"]
			l.add_theme_font_override("font", Fonts.ui(700 if on else 500))
			l.add_theme_font_size_override("font_size", fsz)
			l.add_theme_color_override("font_color", _tone(Color.WHITE) if on else r["col"])
			l.size = l.get_minimum_size()
			l.position.y = float(r["step"]) * 0.5 - l.get_minimum_size().y * 0.5
			(r["dash"] as Control).visible = false
			if r.has("sub"):
				(r["sub"] as Control).visible = on
			continue
		l.add_theme_color_override("font_color", _tone(Color.WHITE) if on else _tone(SOFT))
		(r["dash"] as Control).visible = on
		l.position.x = r["x"]
		if on and not r["horiz"]:
			_slide_in(l)


func _slide_in(l: Control) -> void:
	var x := l.position.x
	l.position.x = x - 8.0
	var tw := l.create_tween()
	tw.set_pause_mode(Tween.TWEEN_PAUSE_PROCESS)
	tw.tween_property(l, "position:x", x, 0.12).set_trans(Tween.TRANS_EXPO).set_ease(Tween.EASE_OUT)


func _table_head(title: String, x: float, y: float) -> float:
	_lab(title, Fonts.ui(600), 10, SOFT, Vector2(x, y))
	_rule(x, y + 27, 360)
	return y + 28


func _table_row(k: String, v: String, x: float, y: float) -> float:
	_lab(k, Fonts.ui(500), 11, SOFT, Vector2(x, y + 13))
	_lab(v, Fonts.ui(500), 14, Color.WHITE, Vector2(x + 360, y + 11), 1.0)
	_rule(x, y + 44, 360)
	return y + 44


func _stat(k: String, v: String, x: float, y: float) -> float:
	_lab(k, Fonts.ui(500), 11, SOFT, Vector2(x, y + 13))
	_lab(v, Fonts.ui(500), 14, Color.WHITE, Vector2(x + 480, y + 11), 1.0)
	_rule(x, y + 44, 480)
	return y + 44


func _footer(text: String) -> void:
	_footer_raw = text
	if _retone:
		# (the flood screens: the keys bottom left as Levels has them, each in its box)
		_footer_lab = null
		_fl_hints = _group()
		var keep := _root
		_root = _fl_hints
		var keys := []
		for part in text.strip_edges().split("   ", false):
			var kd := String(part).strip_edges().split(" · ", true, 1)
			if kd.size() == 2:
				keys.append([kd[0], kd[1]])
		_key_hints(keys, Vector2(_hints_x, _vs().y - 47), INK)
		_root = keep
		return
	_footer_lab = _lab(Pad.prompt(text), Fonts.ui(500), 10, SOFT, Vector2(L, 664))


## The device changed (Pad): footers and the title's key hints follow it; Settings redraws its
## Controls page (the key list or the controller map).
func _on_device(_pad: bool) -> void:
	if mode == Mode.ROUTES and _settings == null:
		_build_routes()
	if is_instance_valid(_footer_lab):
		_footer_lab.text = Pad.prompt(_footer_raw)
	if _retone and is_instance_valid(_fl_hints) and _settings == null:
		_fl_hints.queue_free()
		_footer(_footer_raw)
	var kx := 48.0
	for h in _title_keys:
		if not is_instance_valid(h[0]):
			continue
		h[0].text = Pad.prompt(h[1])
		h[0].position.x = kx + 4
		h[2].position.x = kx
		h[2].size.x = h[0].get_minimum_size().x + 8
		kx += h[2].size.x + 6
		h[3].position.x = kx
		kx += h[3].get_minimum_size().x + 18
	if _settings:
		_settings.build()
	if mode == Mode.GUIDE:
		open_guide()  # (its key caps name the controller's buttons, or the keys)
	if _dial and is_instance_valid(_dial):
		_dial.options = _title_options()
		_dial.refresh()


# ---- 1v1 (owner 2026-11-22: 1v1 races, unranked and ranked, best of 3; scripts/net/versus.gd) -----

var _vs_code: LineEdit
var _vs_name: LineEdit
var _vs_pass: LineEdit
var _vs_rating := ""


## 1v1 (owner 2026-11-26, the flood family, concept 3 "the scoreboard", no window): a field in 1v1's
## colour crossed by an ink band: your wins and losses giant in it (the lobby: you and your friend; the
## search: its clock, with a light running along the band; a friend's code: the code). Under the band in
## ink: the ways to play, the code box and who's on; the lobby's choices; the history and the board.
func open_versus() -> void:
	_fl_open(Mode.VERSUS)
	var col := _fl_colour("versus")
	_fl_scene(col)
	var friend_wait := Versus.phase == "queue" and String(Versus.game.get("kind", "")) == "friends"
	_gv_set("", col)
	var back_to := "Esc back to menu"
	if (_vs_board or _vs_hist) and Versus.phase != "queue":
		back_to = "Esc back to 1v1"
	elif Versus.phase == "lobby":
		back_to = "Esc close the lobby" if Versus.is_host() else "Esc leave"
	elif Versus.phase == "queue":
		back_to = "Esc stop and go back"
	_fl_head("1v1", back_to, [], "", func(_id): pass)
	_vs_band(friend_wait)
	var lx := 43.0
	if _vs_board and Versus.phase != "queue":
		_vs_leaderboard()
		return
	_vs_board = false
	if _vs_hist and Versus.phase != "queue" and bool(Boards.call("_can_sync")):
		_vs_history()
		return
	_vs_hist = false
	if Versus.phase == "lobby":
		_vs_lobby()
		return
	if friend_wait:
		_lab("Send them this code. They pick 1v1, then Join with a code.", Fonts.ui(500), 14, SOFT, Vector2(lx, 250))
	var y := 252.0
	if not Boards.online():
		_lab("1v1 needs the boards, and they're off in this build.", Fonts.ui(500), 16, Color.WHITE, Vector2(lx, y))
		_footer("Esc · Back")
		return
	if not bool(Boards.call("_can_sync")):
		# sign in first: a name and a password (the same pair as the boards)
		var sl := _lab("Sign in to race: your board name and its password (a new name is yours once you pick it).", Fonts.ui(500), 14, Color.WHITE, Vector2(lx, y))
		sl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		sl.custom_minimum_size.x = 560
		sl.size.x = 560
		_vs_name = _vs_field("name", Vector2(lx, y + 48))
		_vs_name.text = Boards.display_name()
		_vs_pass = _vs_field("password", Vector2(lx + 230, y + 48))
		_vs_pass.secret = true
		_big_row("Sign in", func():
			Boards.claim(_vs_name.text, _vs_pass.text, func(err: String):
				if err == "":
					open_versus()
				else:
					Versus.error = err
					open_versus()), lx + 18.0, y + 100, 56.0)
		_select(0)
		if Versus.error != "":
			_lab(Versus.error, Fonts.ui(600), 13, Color(1, 0.6, 0.5), Vector2(lx, y + 166))
		_footer("Esc · Back")
		return
	if Versus.phase == "queue":
		_vs_setup = false
		_vs_queue()
		return
	var keep_code := _vs_code.text if _vs_code and is_instance_valid(_vs_code) else ""
	_vs_copied = false
	if Time.get_ticks_msec() - _vs_rec_at > 60000 or (Versus.record.is_empty() and not Versus.record_failed):
		_vs_rec_at = Time.get_ticks_msec()
		Versus.fetch_record(Boards.full_name(), func(r: Dictionary): Versus.record = r)
	# the ways to play, big under the band; the picked one says what it is
	y = 248.0
	var st := 50.0
	_big_row("Find a match", func(): Versus.find(false), lx + 18.0, y, st, "Someone who's looking right now")
	# (ranked is built but hidden: owner 2026-11-22, "hide ranked for now, that's a later thing")
	_big_row("Play a friend", func(): Versus.host(_fr.duplicate(true)), lx + 18.0, y + st, st, "A lobby with a code to send")
	_big_row("Join with a code", func(): Versus.join(_vs_code.text), lx + 18.0, y + st * 2.0, st, "Type the code below, then Enter")
	_big_row("Match history", func():
		_vs_hist = true
		_vs_hist_off = 0
		_vs_hist_rows = []
		_vs_hist_total = -1
		_vs_hist_sel = 0
		_vs_hist_pick = -1
		open_versus(), lx + 18.0, y + st * 3.0, st)
	_big_row("Leaderboard", func():
		_vs_board = true
		_vs_board_data = {}
		open_versus(), lx + 18.0, y + st * 4.0, st)
	var rx := maxf(_vs().x * 0.5, 600.0)
	_lab("Race someone through three cities. First to two rounds wins.", Fonts.ui(500), 14, SOFT, Vector2(rx, 258))
	y = 292.0
	lx = rx
	_lab("CODE", Fonts.mono(500), 9, DIM, Vector2(lx, y + 12))
	_vs_code = _vs_field("code", Vector2(lx + 44, y))
	_vs_code.max_length = 5
	_vs_code.size.x = 150
	_vs_code.text = keep_code
	_vs_code.text_submitted.connect(func(t: String): Versus.join(t))
	_vs_online = _lab(Versus.online_text() if Versus.online_text() != "" else "Anyone who's searching right now.", Fonts.ui(500), 12, SOFT, Vector2(lx, y + 52))
	_vs_online_queue = false
	if Time.get_ticks_msec() - _vs_online_at > 3000:
		_vs_online_at = Time.get_ticks_msec()
		Versus.fetch_online()
	if Versus.error != "":
		_lab(_vs_error_text(Versus.error), Fonts.ui(600), 13, Color(1, 0.6, 0.5), Vector2(lx, y + 76))
	_select(0)
	_footer("W / S · Browse   Enter · Select   Esc · Back")


var _vs_rec_at := -100000


## 1v1's ink band across the field: your record giant (wins white, losses red) and the rest of it at the
## right; or, in the search, its clock with a light running along the band; a friend's code; the lobby's
## two of you.
func _vs_band(friend_wait: bool) -> void:
	var vs := _vs()
	var y0 := 92.0
	var h := 140.0
	_ink_plate(Vector2(0, y0), Vector2(vs.x, h), INK, 0)
	var rx := maxf(vs.x * 0.5, 600.0)
	var white := func(t: String, f: Font, fs: int, a: float, at: Vector2, ax := 0.0) -> Label:
		return _lab_raw(t, f, fs, Color(1, 1, 1, a), at, ax)
	if Versus.phase == "queue":
		if friend_wait:
			white.call(String(Versus.game.get("id", "")), Fonts.mono(700), 92, 1.0, Vector2(40, y0 + 4))
			white.call("THE CODE · WAITING FOR YOUR FRIEND", Fonts.mono(500), 9, 0.6, Vector2(43, y0 + 120))
		else:
			_vs_clock = white.call(_vs_clock_text(), Fonts.ui(700), 96, 1.0, Vector2(38, y0 - 2))
			white.call("FINDING AN OPPONENT", Fonts.mono(500), 9, 0.6, Vector2(43, y0 + 120))
		# (searching: a light runs along the band's foot, from the clock, so a rebuild doesn't restart it)
		var run := Control.new()
		run.mouse_filter = Control.MOUSE_FILTER_IGNORE
		run.position = Vector2(0, y0 + h - 5)
		run.size = Vector2(vs.x, 5)
		_root.add_child(run)
		run.draw.connect(func():
			var k := fmod(Time.get_ticks_msec() / 1800.0, 1.0)
			var bx := lerpf(-260.0, run.size.x, k)
			for i in 12:
				run.draw_rect(Rect2(bx - i * 20.0, 0, 20, 5), Color(_rc, 1.0 - i / 12.0)))
		var tw := run.create_tween()
		tw.set_pause_mode(Tween.TWEEN_PAUSE_PROCESS)
		tw.set_loops()
		tw.tween_callback(run.queue_redraw).set_delay(1.0 / 60.0)
		return
	if Versus.phase == "lobby":
		var ps: Array = Versus.game.get("players", [])
		var host := Versus.is_host()
		var friend_in := ps.size() == 2 and ps[1] != null
		var ready := bool(Versus.game.get("guest_ready", false))
		var them := (String(ps[1]) if friend_in else "") if host else String(ps[0])
		white.call("You", Fonts.ui(700), 72, 1.0, Vector2(40, y0 + 18))
		white.call("HOST" if host else ("READY" if ready else "NOT READY YET"), Fonts.mono(500), 9, 0.6, Vector2(43, y0 + 114))
		white.call("vs", Fonts.ui(500), 22, 0.5, Vector2(rx - 60, y0 + 56))
		if them == "":
			white.call("Waiting for your friend…", Fonts.ui(600), 30, 0.55, Vector2(rx, y0 + 44))
		else:
			white.call(them.get_slice("#", 0), Fonts.ui(700), 72, 1.0, Vector2(rx, y0 + 18))
			if host:
				var tg := white.call("READY" if ready else "JOINED", Fonts.mono(600), 9, 1.0 if ready else 0.6, Vector2(rx + 3, y0 + 114)) as Label
				if ready:
					tg.add_theme_color_override("font_color", Versus.ME)
			else:
				white.call("HOST", Fonts.mono(500), 9, 0.6, Vector2(rx + 3, y0 + 114))
		return
	var rec: Dictionary = Versus.record if Versus.record is Dictionary else {}
	var un: Dictionary = rec.get("unranked", {})
	white.call(str(int(un.get("wins", 0))) if not un.is_empty() else "—", Fonts.ui(700), 104, 1.0, Vector2(38, y0 - 6))
	white.call("WINS · FIND A MATCH", Fonts.mono(500), 9, 0.6, Vector2(43, y0 + 120))
	var ll := _lab_raw(str(int(un.get("losses", 0))) if not un.is_empty() else "—", Fonts.ui(700), 104, Versus.RED, Vector2(270, y0 - 6))
	ll.add_theme_color_override("font_color", Color(Versus.RED.lightened(0.12)))
	white.call("LOSSES", Fonts.mono(500), 9, 0.6, Vector2(275, y0 + 120))
	if rec.is_empty():
		white.call("Sign in to see your record." if not bool(Boards.call("_can_sync")) else "Can't reach the server for your record." if Versus.record_failed else "Loading your record…", Fonts.ui(500), 15, 0.6, Vector2(rx, y0 + 30))
		return
	var fr: Dictionary = rec.get("friends", {})
	var rw := int(un.get("rounds_won", 0))
	var rl := int(un.get("rounds_lost", 0))
	white.call("Friends   %d – %d" % [int(fr.get("wins", 0)), int(fr.get("losses", 0))], Fonts.ui(600), 17, 1.0, Vector2(rx, y0 + 22))
	white.call("Rounds won   %s" % (("%d%%" % roundi(100.0 * rw / (rw + rl))) if rw + rl > 0 else "–"), Fonts.ui(600), 17, 1.0, Vector2(rx, y0 + 50))
	var rk: Dictionary = rec.get("ranked", {})
	if int(rk.get("wins", 0)) + int(rk.get("losses", 0)) > 0:
		white.call("Ranked   %d – %d" % [int(rk.get("wins", 0)), int(rk.get("losses", 0))], Fonts.ui(600), 17, 1.0, Vector2(rx + 220, y0 + 22))
	var recent: Array = rec.get("recent", [])
	var bits := []
	for r in recent.slice(0, 3):
		var won := int(r.get("won", -1))
		var sc: Array = r.get("score", [0, 0])
		bits.append("vs %s %d–%d %s" % [String(r.get("opp", "")), int(sc[0]), int(sc[1]), "W" if won == 1 else ("L" if won == 0 else "D")])
	white.call(("Last: " + " · ".join(bits)) if not bits.is_empty() else "No matches yet", Fonts.ui(500), 14, 0.6, Vector2(rx, y0 + 84))


# ---- a friend's match, set up (owner 2026-11-23: "should be able to choose style and format in
# custom games for 1v1"; "add back to back and stuff to 1v1 friends"; "for now just for the custom
# games"): the format (rounds, or back to back through 3 or 5 cities), the minutes, a city style,
# limited shifts. The server keeps it with the match (lib/match.js format) and a rematch keeps it.

var _vs_setup := false
static var _fr := {"mode": "rounds", "rounds": 3, "legs": 3, "minutes": 3, "style": "", "shifts": 0}
const _FR_OPTS := {"mode": ["rounds", "b2b"], "rounds": [1, 3, 5], "legs": [3, 5], "minutes": [1, 2, 3, 5, 10], "shifts": [0, 6, 10, 15]}


func _fr_keys() -> Array:
	return ["mode", "legs" if _fr["mode"] == "b2b" else "rounds", "minutes", "style", "shifts"]


func _fr_step(key: String, d: int) -> void:
	var opts: Array = ([""] + CityTags.ORDER) if key == "style" else _FR_OPTS[key]
	_fr[key] = opts[wrapi(opts.find(_fr[key]) + d, 0, opts.size())]
	if key == "mode":
		_fr["minutes"] = 10 if _fr["mode"] == "b2b" else 3  # (a set of cities needs longer)
	var keep := _sel
	open_versus()
	_select(mini(keep, _rows.size() - 1))


func _fr_value(key: String) -> String:
	match key:
		"mode": return "Back to back" if _fr["mode"] == "b2b" else "Rounds"
		"rounds": return "One round" if int(_fr["rounds"]) == 1 else "Best of %d" % int(_fr["rounds"])
		"legs": return "%d cities" % int(_fr["legs"])
		"minutes": return "%d minute%s%s" % [int(_fr["minutes"]), "" if int(_fr["minutes"]) == 1 else "s", " a round" if _fr["mode"] != "b2b" else ""]
		"style": return "Any style" if _fr["style"] == "" else String(_fr["style"])
		"shifts": return "Off" if int(_fr["shifts"]) == 0 else "%d shifts a run" % int(_fr["shifts"])
	return ""


# ---- the friend lobby (owner 2026-11-23: "let players adjust settings after making the lobby ... just
# make it a lobby and have a start button, let them choose maps"; "let people choose custom amounts
# too for rounds and time and stuff"; the friend's Ready stays) -----------------------------------

const _LB_PRESETS := {"rounds": [1, 3, 5], "legs": [3, 5], "minutes": [1, 2, 3, 5, 10], "shifts": [0, 6, 10, 15]}
const _LB_RANGE := {"rounds": [1, 9], "legs": [2, 10], "minutes": [1, 30], "shifts": [0, 50]}
var _lb_opt := 0  ## the setting W / S is on (host)
var _lb_custom := ""  ## the setting whose Custom box is open
var _lb_slot := -1  ## the city slot being picked for (-1: none)


func _lb_keys() -> Array:
	return ["mode", "legs" if Versus.b2b() else "rounds", "minutes", "shifts", "style", "cities"]


func _lb_set(key: String, v: Variant) -> void:
	var f := Versus.lobby_format()
	f[key] = v
	var slots := int(f["legs"]) if f["mode"] == "b2b" else int(f["rounds"])
	var pk: Array = f["picks"]
	pk.resize(slots)
	for i in pk.size():
		if pk[i] == null:
			pk[i] = ""
	f["picks"] = pk
	if key == "mode":
		f["minutes"] = 10 if v == "b2b" else 3
	_fr = {"mode": f["mode"], "rounds": f["rounds"], "legs": f["legs"], "minutes": f["minutes"], "style": f["style"], "shifts": f["shifts"]}
	Versus.lobby_set(f)


func _lb_step(key: String, d: int) -> void:
	var f := Versus.lobby_format()
	match key:
		"mode": _lb_set("mode", "rounds" if f["mode"] == "b2b" else "b2b")
		"style":
			var st: Array = [""] + CityTags.ORDER
			_lb_set("style", st[wrapi(st.find(f["style"]) + d, 0, st.size())])
		"cities": _lb_slot = wrapi(_lb_slot + d, -1, (int(f["legs"]) if f["mode"] == "b2b" else int(f["rounds"])))
		_:
			var rg: Array = _LB_RANGE[key]
			_lb_set(key, clampi(int(f[key]) + d, int(rg[0]), int(rg[1])))
	open_versus()


func _lobby_key(k: int) -> void:
	if k == KEY_ESCAPE:
		Versus.leave()
		open_versus()
		return
	if not Versus.is_host():
		if k in [KEY_ENTER, KEY_KP_ENTER, KEY_SPACE]:
			Versus.lobby_ready(not bool(Versus.game.get("guest_ready", false)))
		return
	var keys := _lb_keys()
	if k in [KEY_W, KEY_UP, KEY_S, KEY_DOWN]:
		_lb_opt = wrapi(_lb_opt + (1 if k in [KEY_S, KEY_DOWN] else -1), 0, keys.size())
		open_versus()
	elif k in [KEY_A, KEY_LEFT, KEY_D, KEY_RIGHT]:
		_lb_step(keys[_lb_opt], 1 if k in [KEY_D, KEY_RIGHT] else -1)
	elif k == KEY_C:
		DisplayServer.clipboard_set(String(Versus.game.get("id", "")))
		_vs_copied = true
		open_versus()
	elif k in [KEY_ENTER, KEY_KP_ENTER]:
		Versus.lobby_start()


## A row of preset chips plus Custom (a box for any number in range).
func _lb_amounts(key: String, label: String, unit: String, at: Vector2, w: float, focus: bool) -> float:
	var f := Versus.lobby_format()
	var cur := int(f[key])
	var opts := []
	for v in _LB_PRESETS[key]:
		opts.append([v, ("Off" if v == 0 and key == "shifts" else str(v) + unit)])
	if not (_LB_PRESETS[key] as Array).has(cur):
		opts.append([cur, str(cur) + unit])  # (a custom amount, picked)
	opts.append(["custom", "Custom"])
	var h := _chip_row(label, opts, cur if _lb_custom != key else "custom", at, w, func(v):
		if String(v) == "custom":
			_lb_custom = key
			open_versus()
		else:
			_lb_custom = ""
			_lb_set(key, v)
			open_versus(), focus)
	if _lb_custom == key:
		var rg: Array = _LB_RANGE[key]
		var ed := LineEdit.new()
		ed.position = Vector2(at.x, at.y + h + 4)
		ed.size = Vector2(150, 28)
		ed.placeholder_text = "%d to %d" % [rg[0], rg[1]]
		ed.max_length = 3
		ed.add_theme_font_override("font", Fonts.ui(500))
		ed.add_theme_font_size_override("font_size", 14)
		_root.add_child(ed)
		ed.grab_focus.call_deferred()
		_lab("Enter to set it", Fonts.ui(500), 11, DIM, Vector2(at.x + 162, at.y + h + 10))
		ed.text_submitted.connect(func(t: String):
			if t.strip_edges().is_valid_int():
				_lb_set(key, clampi(int(t), int(rg[0]), int(rg[1])))
			_lb_custom = ""
			open_versus())
		h += 36.0
	return h


func _vs_lobby() -> void:
	var lx := 43.0
	var host := Versus.is_host()
	var g := Versus.game
	var f := Versus.lobby_format()
	var ps: Array = g.get("players", [])
	var friend_in := ps.size() == 2 and ps[1] != null
	var ready := bool(g.get("guest_ready", false))
	var y := 250.0
	var names := [String(ps[0]) if ps.size() > 0 else "", String(ps[1]) if friend_in else ""]
	_fx.dots = []
	if host:
		var code := String(g.get("id", ""))
		_lab("CODE " + code, Fonts.mono(700), 14, INK, Vector2(lx, y + 2))
		var cp := _row("Copied" if _vs_copied else "Copy code", func():
			DisplayServer.clipboard_set(code)
			_vs_copied = true
			open_versus(), Vector2(lx + 120, y), true)
		cp.add_theme_font_size_override("font_size", 13)
		_lab("they pick 1v1, then Join with a code", Fonts.ui(500), 12, DIM, Vector2(lx + 210, y + 2))
		y += 34.0
	# the match, right of the players
	var vs := _vs()
	var x := lx
	var w := vs.x * 0.5 - 70.0
	var cy := y
	var x2 := maxf(vs.x * 0.5, 600.0)
	var w2 := vs.x - x2 - 43.0
	var slots := int(f["legs"]) if f["mode"] == "b2b" else int(f["rounds"])
	var picks: Array = f["picks"]
	if host:
		var keys := _lb_keys()
		_lb_opt = clampi(_lb_opt, 0, keys.size() - 1)
		cy += _chip_row("Format", [["rounds", "Rounds"], ["b2b", "Back to back"]], f["mode"], Vector2(x, cy), w, func(v):
			_lb_set("mode", v)
			open_versus(), _lb_opt == 0) + 12.0
		cy += _lb_amounts("legs" if f["mode"] == "b2b" else "rounds", "Cities in the set" if f["mode"] == "b2b" else "Rounds", "", Vector2(x, cy), w, _lb_opt == 1) + 12.0
		cy += _lb_amounts("minutes", "Time" if f["mode"] == "b2b" else "Time a round", " min", Vector2(x, cy), w, _lb_opt == 2) + 12.0
		cy += _lb_amounts("shifts", "Challenge: shift limit", "", Vector2(x, cy), w, _lb_opt == 3) + 12.0
		# (the style and the cities in the right column)
		x = x2
		w = w2
		cy = y
		var styles := [["", "Any"]]
		for t in CityTags.ORDER:
			styles.append([t, t])
		cy += _chip_row("Random cities of", styles, f["style"], Vector2(x, cy), w, func(v):
			_lb_set("style", v)
			open_versus(), _lb_opt == 4) + 12.0
		# the cities: a slot each, random unless picked
		_lab("CITIES", Fonts.mono(500), 9, Color.WHITE if _lb_opt == 5 else DIM, Vector2(x, cy))
		var sx := x
		var sy := cy + 16.0
		for i in slots:
			var pkd := String(picks[i]) if i < picks.size() else ""
			var t := "%d · %s" % [i + 1, _city_title(pkd) if pkd != "" else "Random"]
			var tw := Fonts.ui(600).get_string_size(t, HORIZONTAL_ALIGNMENT_LEFT, -1, 12).x + 18.0
			if sx > x and sx + tw > x + w:
				sx = x
				sy += 28.0
			var si := i
			sx += _chip(t, i == _lb_slot, Vector2(sx, sy), func():
				_lb_slot = -1 if _lb_slot == si else si
				open_versus(), pkd != "") + 7.0
		cy = sy + 30.0
		if _lb_slot >= 0 and _lb_slot < slots:
			# (what goes in that slot: random, one of your saved cities, or a seed)
			var po := [["", "Random"]]
			for sp in saved_cities().slice(0, 6):
				po.append([String(sp), _city_title(String(sp))])
			var slot := _lb_slot
			cy += _chip_row("City %d" % (slot + 1), po, String(picks[slot]) if slot < picks.size() else "", Vector2(x, cy), w, func(v):
				var pk2: Array = Versus.lobby_format()["picks"]
				pk2.resize(slots)
				for j in pk2.size():
					if pk2[j] == null:
						pk2[j] = ""
				pk2[slot] = v
				_lb_set("picks", pk2)
				_lb_slot = -1
				open_versus(), true)
			var se := LineEdit.new()
			se.position = Vector2(x, cy + 4)
			se.size = Vector2(130, 28)
			se.placeholder_text = "or a seed"
			se.max_length = 9
			se.add_theme_font_override("font", Fonts.ui(500))
			se.add_theme_font_size_override("font_size", 13)
			_root.add_child(se)
			se.text_submitted.connect(func(t: String):
				var pth := _seed_path(t)
				if pth != "":
					var pk3: Array = Versus.lobby_format()["picks"]
					pk3.resize(slots)
					for j in pk3.size():
						if pk3[j] == null:
							pk3[j] = ""
					pk3[slot] = pth
					_lb_set("picks", pk3)
				_lb_slot = -1
				open_versus())
	else:
		var rows := [["Format", Versus.format_text().get_slice(" · your", 0)],
			["Shift limit", "Off" if int(f["shifts"]) == 0 else "%d shifts a run" % int(f["shifts"])],
			["Random cities of", "Any style" if String(f["style"]) == "" else String(f["style"])]]
		var cs := []
		for i in slots:
			var pkd := String(picks[i]) if i < picks.size() else ""
			cs.append(_city_title(pkd) if pkd != "" else "random")
		rows.append(["Cities", " · ".join(cs)])
		for r in rows:
			_lab(String(r[0]), Fonts.ui(500), 12, SOFT, Vector2(x, cy))
			var v := _lab(String(r[1]), Fonts.ui(600), 15, Color.WHITE, Vector2(x, cy + 16))
			v.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			v.custom_minimum_size.x = w
			v.size.x = w
			cy += 24.0 + v.get_minimum_size().y
		_lab("The host can change these till the match starts.", Fonts.ui(500), 12, DIM, Vector2(x, cy + 8))
	# Start (host) / Ready (friend)
	var by := _vs().y - 150.0
	var can := Versus.lobby_can_start()
	var label := "Start" if host else ("Ready ✓" if ready else "Ready")
	var on := can if host else not ready
	var bw := _lk_button(label, on, Vector2(lx, by), func():
		if host:
			Versus.lobby_start()
		else:
			Versus.lobby_ready(not ready))
	var why := ""
	if host:
		why = Versus.format_text() if can else ("Waiting for your friend to join" if not friend_in else ("Waiting for %s to be ready" % names[1].get_slice("#", 0) if not ready else "Saving your change…"))
	else:
		why = "Waiting for the host to start" if ready else "Press Ready when you're set"
	var wl := _lab(why, Fonts.ui(500), 13, SOFT, Vector2(lx + bw + 20, by + 2))
	wl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	wl.custom_minimum_size.x = maxf(_vs().x - (lx + bw + 20.0) - 60.0, 300.0)  # (the whole width to the right: "a / run" was splitting)
	wl.size.x = wl.custom_minimum_size.x
	var lv := _row("Close the lobby" if host else "Leave", func():
		Versus.leave()
		open_versus(), Vector2(lx, by + 58), true)
	lv.add_theme_font_size_override("font_size", 12)
	if Versus.error != "":
		_lab(_vs_error_text(Versus.error), Fonts.ui(500), 13, Color(1, 0.6, 0.5), Vector2(lx, by - 28))
	_footer("W / S · Setting      A / D · Change      C · Copy code      Enter · Start      Esc · Close the lobby" if host
		else "Enter · Ready      Esc · Leave")


func _vs_friend_setup() -> void:
	_lab("Play a friend", Fonts.ui(400), 48, Color.WHITE, Vector2(L - 2, 84))
	_lab("Set the match up, then send your friend the code. A rematch keeps it.", Fonts.ui(500), 13, SOFT, Vector2(L, 150))
	var names := {"mode": "Format", "rounds": "Rounds", "legs": "Cities", "minutes": "Time", "style": "Cities of", "shifts": "Shift limit"}
	var notes := {"mode": "Rounds: a city each, your best run in each counts. Back to back: one race through several cities on one clock.",
		"style": "A style from the city tags, or any city.", "shifts": "Both of you get this many shifts each run."}
	var y := 206.0
	for key in _fr_keys():
		_row(names[key], _fr_step.bind(key, 1), Vector2(L, y))
		var at := Vector2(L + 250, y + 4)
		var w := _tag_chips([_fr_value(key)], at, true)
		var stp := func(d: int): _fr_step(key, d)
		_picker_click(Rect2(at - Vector2(18, 0), Vector2(16, 19)), -1, "‹", stp)
		_picker_click(Rect2(at + Vector2(w + 4, 0), Vector2(16, 19)), 1, "›", stp)
		if notes.has(key):
			_lab(notes[key], Fonts.ui(500), 11, DIM, Vector2(at.x + w + 30, y + 6))
		y += 48.0
	y += 16.0
	_row("Make the code", func():
		_vs_setup = false
		var f := _fr.duplicate()
		Versus.host(f), Vector2(L, y))
	_row("Back", func():
		_vs_setup = false
		open_versus(), Vector2(L, y + 48))
	if Versus.error != "":
		_lab(_vs_error_text(Versus.error), Fonts.ui(500), 13, Color(1, 0.6, 0.5), Vector2(L, y + 110))
	_footer("W / S · Browse   A / D · Change   Enter · Select   Esc · Back")


# ---- the 1v1 board (owner 2026-11-22: "ranked isn't out yet, you can make an unranked one"): every
# non-ranked match; most wins first --------------------------------------------------------------

var _vs_board := false
var _vs_board_data: Dictionary = {}  ## {top: [{rank, name, wins, losses, draws, played, rate, rounds}], total, you?}; {} loading


func _vs_leaderboard() -> void:
	var lx := 43.0
	_lab("LEADERBOARD", Fonts.mono(500), 9, DIM, Vector2(lx, 248))
	var dl := _lab("Every Find a match game (not games with friends). Most wins first, then the best win rate.",
		Fonts.ui(500), 13, SOFT, Vector2(lx + 100, 245))
	dl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	dl.custom_minimum_size.x = 600
	dl.size.x = 600
	if _vs_board_data.is_empty():
		_vs_board_data = {"loading": true}
		var q := "/match?op=board" + (("&name=" + Boards.full_name().uri_encode()) if Boards.has_name() else "")
		Boards.call("_req", q, HTTPClient.METHOD_GET, "", func(code: int, out):
			_vs_board_data = out if code == 200 and out is Dictionary else {"failed": true}
			if mode == Mode.VERSUS and _vs_board:
				open_versus())
	if _vs_board_data.has("loading") or _vs_board_data.has("failed"):
		_lab("Loading…" if _vs_board_data.has("loading") else "Can't reach the server.", Fonts.ui(500), 14, SOFT, Vector2(lx, 280))
		_footer("Esc · Back")
		return
	var top: Array = _vs_board_data.get("top", [])
	if top.is_empty():
		_lab("Nobody's on it yet. Finish a 1v1 and you are.", Fonts.ui(500), 14, SOFT, Vector2(lx, 280))
		_footer("Esc · Back")
		return
	var cols := [lx, lx + 40, lx + 262, lx + 332, lx + 412, lx + 500]
	var y := 274.0
	var heads := ["#", "NAME", "WINS", "LOSSES", "WIN RATE", "ROUNDS WON"]
	for i in heads.size():
		_lab(heads[i], Fonts.mono(500), 9, DIM, Vector2(cols[i], y))
	_rule(lx, y + 18, 600)
	y += 28
	var me := Boards.full_name().to_lower()
	var rows := top.slice(0, 11)
	var you = _vs_board_data.get("you")
	if you is Dictionary and int(you.get("rank", 0)) > rows.size():
		rows.append(you)
	for r in rows:
		var mine := String(r.get("name", "")).to_lower() == me
		var col := Color.WHITE if mine else SOFT
		if mine:
			var bar := ColorRect.new()
			bar.color = Versus.ME
			bar.position = Vector2(lx - 14, y + 3)
			bar.size = Vector2(3, 16)
			_root.add_child(bar)
		_lab(str(int(r.get("rank", 0))), Fonts.mono(500), 13, col, Vector2(cols[0], y + 2))
		_lab(String(r.get("name", "")), Fonts.ui(600 if mine else 500), 15, col, Vector2(cols[1], y))
		_lab(str(int(r.get("wins", 0))), Fonts.mono(500), 13, col, Vector2(cols[2], y + 2))
		_lab(str(int(r.get("losses", 0))), Fonts.mono(500), 13, col, Vector2(cols[3], y + 2))
		_lab("%d%%" % roundi(float(r.get("rate", 0.0)) * 100.0), Fonts.mono(500), 13, col, Vector2(cols[4], y + 2))
		_lab("%d%%" % roundi(float(r.get("rounds", 0.0)) * 100.0), Fonts.mono(500), 13, col, Vector2(cols[5], y + 2))
		y += 27
	_lab("%d players" % int(_vs_board_data.get("total", 0)), Fonts.ui(500), 12, DIM, Vector2(lx, y + 8))
	_footer("Esc · Back")


# ---- match history (owner 2026-11-22: "need a match history"): every finished 1v1, newest first;
# the selected one's rounds on the right -------------------------------------------------------

const HIST_ROWS := 11
var _vs_hist := false
var _vs_hist_off := 0
var _vs_hist_rows: Array = []  ## this page, from GET /match?op=history
var _vs_hist_total := -1  ## -1: loading
var _vs_hist_sel := 0
var _vs_hist_pick := -1  ## a match picked (Enter): its rounds to watch
var _vs_hist_note := ""
var _vs_detail: Control


## Back from a history replay (Versus.watch): this level's menu reopens the history where it was.
func open_history_back() -> void:
	var b: Dictionary = Versus.watch_back
	_vs_hist = true
	_vs_hist_off = int(b.get("off", 0))
	_vs_hist_sel = int(b.get("sel", 0))
	_vs_hist_rows = []
	_vs_hist_total = -1
	_vs_hist_pick = int(b.get("pick", -1))
	_vs_hist_note = ""
	open_versus()


func _vs_history() -> void:
	var lx := 43.0
	_lab("MATCH HISTORY", Fonts.mono(500), 9, DIM, Vector2(lx, 248))
	_lab("Every 1v1 you've finished, newest first.", Fonts.ui(500), 13, SOFT, Vector2(lx + 110, 245))
	if _vs_hist_total == -1:
		_vs_hist_total = -2  # (asked: -2 till the answer)
		var q := "/match?op=history&name=%s&offset=%d" % [Boards.full_name().uri_encode(), _vs_hist_off]
		Boards.call("_req", q, HTTPClient.METHOD_GET, "", func(code: int, out):
			if code == 200 and out is Dictionary:
				_vs_hist_rows = (out.get("matches", []) as Array).slice(0, HIST_ROWS)
				_vs_hist_total = int(out.get("total", 0))
			else:
				_vs_hist_total = -3
			if mode == Mode.VERSUS and _vs_hist:
				open_versus())
	if _vs_hist_total == -2 and _vs_hist_rows.is_empty():
		_lab("Loading…", Fonts.ui(500), 14, SOFT, Vector2(lx, 276))
		_footer("Esc · Back")
		return
	if _vs_hist_total == -3:
		_lab("Can't reach the server.", Fonts.ui(500), 14, SOFT, Vector2(lx, 276))
		_footer("Esc · Back")
		return
	if _vs_hist_rows.is_empty():
		_lab("No matches yet. Finish a 1v1 and it shows up here.", Fonts.ui(500), 14, SOFT, Vector2(lx, 276))
		_footer("Esc · Back")
		return
	var y := 272.0
	var picking := _vs_hist_pick >= 0 and _vs_hist_pick < _vs_hist_rows.size()
	for i in _vs_hist_rows.size():
		var h: Dictionary = _vs_hist_rows[i]
		var won := int(h.get("won", -1))
		var sc: Array = h.get("score", [0, 0])
		var opp_name := String(h.get("opp", ""))
		if opp_name.length() > 12:  # (a long name stops short of the date)
			opp_name = opp_name.left(11) + "…"
		h = h.duplicate()
		h["opp"] = opp_name
		var l: Label
		if picking:
			l = _lab("vs %s" % String(h.get("opp", "")), Fonts.ui(500), 16, Color.WHITE if i == _vs_hist_pick else DIM, Vector2(lx + 38, y))
		else:
			l = _row("vs %s" % String(h.get("opp", "")), _vs_pick.bind(i), Vector2(lx, y))
		l.add_theme_font_size_override("font_size", 16)
		# (owner 2026-11-30: the score sat on the date) the date, then the score and W / L / D in columns of their own
		_lab(_vs_when(float(h.get("at", 0))), Fonts.ui(500), 11, DIM, Vector2(lx + 190, y + 4))
		_lab("%d–%d" % [int(sc[0]), int(sc[1])], Fonts.mono(600 if won == 1 else 500), 12,
			Color.WHITE if won == 1 else SOFT, Vector2(lx + 300, y + 3))
		_lab("W" if won == 1 else ("L" if won == 0 else "D"), Fonts.mono(600 if won == 1 else 500), 12,
			Color.WHITE if won == 1 else SOFT, Vector2(lx + 346, y + 3))
		y += 30
	var more := _vs_hist_off + _vs_hist_rows.size() < _vs_hist_total
	if picking:
		_vs_detail = Control.new()
		_vs_detail.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_root.add_child(_vs_detail)
		var yy := _vs_fill_detail(_vs_hist_pick) + 14.0
		var h: Dictionary = _vs_hist_rows[_vs_hist_pick]
		var rounds: Array = h.get("rounds", [])
		for r in rounds.size():
			var rd: Dictionary = rounds[r]
			if rd.get("mine") == null and rd.get("theirs") == null:
				continue
			_row("Watch round %d" % (r + 1), _vs_watch.bind(_vs_hist_pick, r), Vector2(maxf(_vs().x * 0.5, 600.0), yy))
			yy += 40
		_row("Back", func():
			_vs_hist_pick = -1
			_vs_hist_note = ""
			open_versus(), Vector2(maxf(_vs().x * 0.5, 600.0), yy))
		if _vs_hist_note != "":
			_lab(_vs_hist_note, Fonts.ui(600), 13, Color(1, 0.6, 0.5), Vector2(maxf(_vs().x * 0.5, 600.0), yy + 48))
		_select(0)
		_footer("W / S · Browse   Enter · Watch   Esc · Back")
		return
	if more or _vs_hist_off > 0:
		y += 8
		if _vs_hist_off > 0:
			_row("Newer", func(): _vs_hist_page(-HIST_ROWS), Vector2(lx, y), true)
		if more:
			_row("Older", func(): _vs_hist_page(HIST_ROWS), Vector2(lx + (90 if _vs_hist_off > 0 else 0), y), true)
	_vs_detail = Control.new()
	_vs_detail.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(_vs_detail)
	_select(clampi(_vs_hist_sel, 0, _rows.size() - 1))
	_footer("W / S · Browse   Enter · Rounds and replays   Esc · Back")


func _vs_pick(i: int) -> void:
	_vs_hist_pick = i
	_vs_hist_sel = i
	_vs_hist_note = ""
	open_versus()


func _vs_watch(i: int, r: int) -> void:
	var h: Dictionary = _vs_hist_rows[i]
	var rd: Dictionary = (h.get("rounds", []) as Array)[r]
	_vs_hist_note = "Loading the replay…"
	open_versus()
	Versus.watch(String(h.get("id", "")), r, String(rd.get("city", "")), String(h.get("opp", "")),
		{"off": _vs_hist_off, "sel": i, "pick": i}, func(err: String):
			if err != "":
				_vs_hist_note = err
				if mode == Mode.VERSUS:
					open_versus()
			else:
				_close())


func _vs_hist_page(d: int) -> void:
	_vs_hist_off = maxi(_vs_hist_off + d, 0)
	_vs_hist_rows = []
	_vs_hist_total = -1
	_vs_hist_sel = 0
	open_versus()


## "Nov 22, 14:05" in local time.
func _vs_when(at_ms: float) -> String:
	var bias := int(Time.get_time_zone_from_system().get("bias", 0))
	var d := Time.get_datetime_dict_from_unix_time(int(at_ms / 1000.0) + bias * 60)
	var months := ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
	return "%s %d, %02d:%02d" % [months[int(d["month"]) - 1], int(d["day"]), int(d["hour"]), int(d["minute"])]


## The selected match's rounds, at the right.
func _vs_fill_detail(i: int) -> float:
	if _vs_detail == null or not is_instance_valid(_vs_detail) or i < 0 or i >= _vs_hist_rows.size():
		return 0.0
	_vs_hist_sel = i
	for c in _vs_detail.get_children():
		c.queue_free()
	var h: Dictionary = _vs_hist_rows[i]
	var x := maxf(_vs().x * 0.5, 600.0)
	var y := 250.0
	var add := func(n: Control) -> void:
		_root.remove_child(n)
		_vs_detail.add_child(n)
	var won := int(h.get("won", -1))
	var sc: Array = h.get("score", [0, 0])
	var opp := String(h.get("opp", ""))
	add.call(_lab("%s · %s" % [String(Versus.KIND_NAMES.get(String(h.get("kind", "")), "")).to_upper(), _vs_when(float(h.get("at", 0))).to_upper()],
		Fonts.mono(500), 9, DIM, Vector2(x, y)))
	var title := ("You won %d–%d" if won == 1 else ("You lost %d–%d" if won == 0 else "Draw %d–%d")) % [int(sc[0]), int(sc[1])]
	add.call(_lab(title, Fonts.ui(600), 26, Color.WHITE, Vector2(x, y + 16)))
	var sub := "against %s" % opp
	var left = h.get("left")
	if left == "you":
		sub += " · you left"
	elif left == "them":
		sub += " · %s left" % opp
	add.call(_lab(sub, Fonts.ui(500), 13, SOFT, Vector2(x, y + 54)))
	y += 96
	var cols := [x, x + 52, x + 176, x + 276]  # (owner 2026-11-30: "no finish" ran into the next column)
	var heads := ["ROUND", "CITY", "YOU", opp.to_upper().left(10)]
	for k in 4:
		add.call(_lab(heads[k], Fonts.mono(500), 9, DIM, Vector2(cols[k], y)))
	var rule := ColorRect.new()
	rule.color = _tone(RULE)
	rule.position = Vector2(x, y + 18)
	rule.size = Vector2(356, 1)
	_vs_detail.add_child(rule)
	y += 28
	var rounds: Array = h.get("rounds", [])
	for r in rounds.size():
		var rd: Dictionary = rounds[r]
		var a = rd.get("mine")
		var b = rd.get("theirs")
		var mine_won := a != null and (b == null or int(a) < int(b))
		var theirs_won := b != null and (a == null or int(b) < int(a))
		add.call(_lab(str(r + 1), Fonts.mono(500), 13, Color.WHITE, Vector2(cols[0], y)))
		add.call(_lab(Versus.city_name(String(rd.get("city", ""))), Fonts.ui(500), 14, Color.WHITE, Vector2(cols[1], y - 1)))
		add.call(_lab(RunStats.fmt(int(a)) if a != null else "no finish", Fonts.mono(700 if mine_won else 500), 13, Color.WHITE if mine_won else SOFT, Vector2(cols[2], y)))
		add.call(_lab(RunStats.fmt(int(b)) if b != null else "no finish", Fonts.mono(700 if theirs_won else 500), 13, Color.WHITE if theirs_won else SOFT, Vector2(cols[3], y)))
		y += 30
	if rounds.is_empty():
		add.call(_lab("No rounds were played.", Fonts.ui(500), 12, SOFT, Vector2(x, y)))
		y += 30
	return y


## Waiting: a friend's code, big and copyable; or the search.
var _vs_online: Label  ## the who's-on line (Versus.online_text), updated in place as counts come
var _vs_online_queue := false
var _vs_online_at := 0


func _on_daily_changed() -> void:
	if mode == Mode.RESULTS and is_instance_valid(_daily_note) and Boards.daily.get("me") is Dictionary:
		var dm: Dictionary = Boards.daily["me"]
		_daily_note.text = "Daily city · you're #%d of %d today" % [int(dm["rank"]), int(Boards.daily.get("total", 0))]
	elif mode == Mode.TITLE and _dial:
		_dial.options = _title_options()
		_dial.refresh()


func _on_replays_changed() -> void:
	if mode == Mode.REPLAYS:
		open_replays()
	elif mode == Mode.ACCOUNT and Replays.error != "":
		_acct_msg = Replays.error
		open_account()


func _on_online_changed() -> void:
	if mode == Mode.VERSUS and is_instance_valid(_vs_online) and Versus.online_text(_vs_online_queue) != "":
		_vs_online.text = Versus.online_text(_vs_online_queue)


func _vs_queue() -> void:
	var lx := 43.0
	var code := String(Versus.game.get("id", ""))
	var friend := String(Versus.game.get("kind", "")) == "friends"
	if friend:
		_row("Copy code", func():
			DisplayServer.clipboard_set(code)
			Versus.error = ""
			_vs_copied = true
			open_versus(), Vector2(lx, 284), true)
		_row("Cancel", func():
			Versus.leave()
			open_versus(), Vector2(lx + 130, 284), true)
		_ink_plate(Vector2(lx, 336), Vector2(14, 14), INK, 7)
		_ink_plate(Vector2(lx + 3.5, 339.5), Vector2(7, 7), Versus.THEM, 4)
		_lab("Copied. Waiting for your friend to join…" if _vs_copied else "Waiting for your friend to join…", Fonts.ui(500), 14, SOFT, Vector2(lx + 24, 332))
		var fl := _lab(Versus.format_text(), Fonts.ui(500), 12, DIM, Vector2(lx, 362))  # (the match they'll join)
		fl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		fl.custom_minimum_size.x = 560
		fl.size.x = 560
		_footer("A / D · Browse   Enter · Select   Esc · Cancel")
		return
	_vs_copied = false
	var el := _lab("If nobody's searching, your match stays open and the next person joins you.", Fonts.ui(500), 14, SOFT, Vector2(lx, 252))
	el.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	el.custom_minimum_size.x = 560
	el.size.x = 560
	_vs_online = _lab(Versus.online_text(true), Fonts.ui(600), 14, Color.WHITE, Vector2(lx, 278))
	_vs_online_queue = true
	_big_row("Cancel", func():
		Versus.leave()
		open_versus(), lx + 18.0, 312.0, 56.0)
	_select(0)
	_footer("Enter · Cancel   Esc · Back")


var _vs_copied := false
var _vs_clock: Label  ## the search's time in the 1v1 band, ticked in _process


func _vs_clock_text() -> String:
	var secs := int((Time.get_ticks_msec() - Versus.queue_since) / 1000)
	return "%d:%02d" % [secs / 60, secs % 60]


# ---- co-op (owner 2026-11-22: "regular co-op parkour ... run it over and over with a friend";
# scripts/net/coop.gd) ---------------------------------------------------------------------------

var _coop_pick := false  ## the Levels list is picking the co-op level
var _coop_switch := false  ## ...or a new level for the session that's on
var _coop_code: LineEdit


## Co-op (owner 2026-11-26, the flood family): a field in Co-op's colour; the ring's glass shows the
## lobby's city (Random city: cities turning), with a dot on the rim for each of you in its colour; on
## the left in ink the code, the players and Start; the lobby's choices beside them.
func open_coop() -> void:
	_fl_open(Mode.COOP)
	var col := _fl_colour("coop")
	_fl_scene(col)
	var lobby := Coop.in_lobby()
	var lvl := String(Coop.session.get("level", "")) if lobby else ""
	_gv_set(lvl if lvl != "" else RANDOM_CITY, col)
	_fl_head("Co-op", ("Esc close the lobby" if Coop.is_host() else "Esc leave the lobby") if lobby else "Esc back to menu", [], "", func(_id): pass)
	var y := 120.0
	if not Boards.online():
		_lab("Co-op needs the boards, and they're off in this build.", Fonts.ui(500), 16, INK, Vector2(43, y))
		_footer("Esc · Back")
		return
	if not Coop.available():
		Client.ensure_webrtc()  # (desktop: the library loads now, not at start; webrtc_changed redraws)
	if not Coop.available():
		var getting := Client.webrtc == "getting" or (Client.on() and Client.webrtc == "")
		var ml := _lab("Getting co-op ready (a one-time download)…" if getting else
			"Co-op couldn't be set up here. Download Bezel again from the site, or play co-op in the browser." if Client.on() else
			"Co-op connects you to your friend directly, which only works in the browser version.", Fonts.ui(500), 16, INK, Vector2(43, y))
		ml.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		ml.custom_minimum_size.x = 560
		ml.size.x = 560
		_footer("Esc · Back")
		return
	if not bool(Boards.call("_can_sync")):
		_lab("Sign in first: your name is how your friend sees you.", Fonts.ui(500), 16, INK, Vector2(43, y))
		_big_row("Sign in", open_account, 61.0, y + 36.0, 60.0)
		_select(0)
		_footer("Esc · Back")
		return
	if lobby:
		_coop_lobby()
		return
	match Coop.phase:
		"joining":
			_lab("Joining…" if not _coop_pick else "Starting…", Fonts.ui(700), 40, INK, Vector2(41, y))
			_footer("Esc · Back")
		"playing":
			_lab("You're in a co-op session (code %s)." % Coop.code(), Fonts.ui(600), 18, INK, Vector2(43, y))
			_big_row("Leave it", func():
				Coop.leave()
				open_coop(), 61.0, y + 36.0, 60.0)
			_select(0)
			_footer("Esc · Back")
		_:
			_coop_note = ""
			var vs := _vs()
			_lab("Run a level with friends, live. Finishing puts you back at the start.", Fonts.ui(500), 14, _inkc(0.8), Vector2(43, y - 16))
			_big_row("Open a lobby", func(): Coop.host_lobby(), 61.0, y + 20.0, 72.0, "Up to six of you, with a code")
			_big_row("Join with a code", func(): Coop.join(_coop_code.text), 61.0, y + 92.0, 72.0, "Type it below, then Enter")
			_coop_code = _vs_field("code", Vector2(61, y + 178))
			_coop_code.max_length = 5
			_coop_code.size.x = 150
			_coop_code.text_submitted.connect(func(t: String): Coop.join(t))
			if Coop.error != "":
				var e := Coop.error
				_lab(e[0].to_upper() + e.substr(1) + ("" if e.ends_with(".") else "."), Fonts.ui(600), 13, INK, Vector2(43, y + 232))
			# the plate: cities turning (the lobby picks one)
			_fl_plate(Rect2(vs.x - 457.0, 80, 414, 220), RANDOM_CITY)
			var on_n := int(Versus.online.get("in_coop", 0))
			_lab(("%d in co-op right now" % on_n) if on_n > 0 else "A random city, or one you pick in the lobby", Fonts.ui(600), 12, _inkc(0.75), Vector2(vs.x - 457.0, 312))
			_select(0)
			_footer("W / S · Browse   Enter · Select   Esc · Back")


var _coop_note := ""


# ---- the co-op lobby (owner 2026-11-23: "make new ui for coop"; free run only) ---------------------

static var _cl_tab := "cities"  ## the lobby's level tabs: cities, routes
var _cl_custom := false  ## the shift limit's Custom box is open


func _coop_set(path: String, style: String, shifts: int) -> void:
	Coop.setup(path, style, shifts)
	open_coop()


func _coop_start() -> void:
	if Coop.ko.knockout_picked() and Coop.connected().is_empty():
		_coop_note = "Knockout needs at least two of you."
		open_coop()
		return
	_coop_note = ""
	var path := String(Coop.session.get("level", ""))
	if path == "":
		var keep := _city_style
		_city_style = String(Coop.session.get("style", ""))
		path = _pick_city()  # (a random city of the lobby's style, picked as it starts)
		_city_style = keep
	Coop.start(path)


func _coop_lobby() -> void:
	var host := Coop.is_host()
	var ss := Coop.session
	var lvl := String(ss.get("level", ""))
	var sty := String(ss.get("style", ""))
	var shifts := int(ss.get("shifts", 0))
	# (concept 2, owner's pick 2026-11-26: each of you a full-width band in your colour, stacking down from
	# the top as you join; the city as a framed plate at the right with the choices under it)
	var vs := _vs()
	var lx := 43.0
	var bend := vs.x - 500.0
	var y := 80.0
	var members: Array = ss.get("members", [])
	var bh := 54.0
	for mi in members.size():
		var m: Dictionary = members[mi]
		var n := String(m.get("name", ""))
		var me := n.to_lower() == Boards.full_name().to_lower()
		var pr = Coop.peers.get(n.to_lower())
		var pc: Color = Coop.ME if me else (pr.color if pr else Color.WHITE)
		_ink_plate(Vector2(0, y), Vector2(bend, bh), pc, 0)
		_ink_plate(Vector2(0, y + bh - 3), Vector2(bend, 3), INK, 0)
		_lab_raw("You" if me else n.get_slice("#", 0), Fonts.ui(700), 28, INK, Vector2(lx, y + 9))
		var tag := "HOST" if n.to_lower() == String(ss.get("host", "")).to_lower() else ("" if me else ("CONNECTED" if pr and pr.state == "open" else "CONNECTING…"))
		var tl := _lab_raw(tag, Fonts.mono(600), 10, INK, Vector2(bend - 32, y + 22), 1.0)
		if host and not me:
			var rx := bend - 32 - tl.get_minimum_size().x - 24.0
			var rm := _lab_raw("Remove", Fonts.ui(700), 12, INK, Vector2(rx, y + 19), 1.0)
			rm.mouse_filter = Control.MOUSE_FILTER_STOP
			rm.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
			_ink_plate(Vector2(rm.position.x, y + 35), Vector2(rm.get_minimum_size().x, 1.5), INK, 0)
			rm.gui_input.connect(func(e):
				if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
					get_viewport().set_input_as_handled()
					Coop.remove(n))
		y += bh
	if members.size() < 6:
		_lab("Waiting for %d more · send them the code" % (6 - members.size()) if members.size() > 1 else "Nobody else yet · send them the code", Fonts.ui(500), 20, _inkc(0.55), Vector2(lx, y + 14))
		_ink_plate(Vector2(0, y + bh - 2), Vector2(bend, 2), _inkc(0.3), 0)
	# the code under the bands
	var cy0 := 80.0 + 6.0 * bh + 22.0
	_lab("CODE · %d OF 6 HERE" % members.size(), Fonts.mono(500), 9, DIM, Vector2(lx, cy0))
	var code := Coop.code()
	_lab(code, Fonts.mono(700), 52, INK, Vector2(lx - 3, cy0 + 12))
	var cp := _row("Copy code", func(): DisplayServer.clipboard_set(code), Vector2(lx + 240, cy0 + 30), true)
	cp.add_theme_font_size_override("font_size", 13)
	if host:
		var lk := _row("Unlock the room" if Coop.locked() else "Lock the room", func():
			Coop.set_locked(not Coop.locked()), Vector2(lx + 340, cy0 + 30), true)
		lk.add_theme_font_size_override("font_size", 13)
	# the city, a plate at the right; the choices under it
	var x := vs.x - 457.0
	var w := 414.0
	_fl_plate(Rect2(x, 80, w, 220), lvl if lvl != "" else RANDOM_CITY)
	_lab(("Random city" + ("" if sty == "" else " · " + sty)) if lvl == "" else _coop_level_name(lvl), Fonts.ui(600), 12, _inkc(0.75), Vector2(x, 312))
	var cy := 340.0
	var ko_pick: bool = Coop.ko.knockout_picked()
	if host:
		# how you play (mockup qa/out/mockups/knockout.html, option A): Free run or Knockout
		cy += _chip_row("How you play", [["free", "Free run"], ["knockout", "Knockout"]], "knockout" if ko_pick else "free", Vector2(x, cy), w, func(v):
			Coop.ko.set_cfg(v, bool(Coop.ko.cfg.get("twists", true)))
			if v == "knockout" and shifts != 0:
				Coop.setup(lvl, sty, 0)  # (one challenge at a time)
			open_coop(), false)
		if ko_pick:
			_lab("Races; the last one in each is out.", Fonts.ui(500), 12, Color(1, 1, 1, 0.75), Vector2(x, cy + 2))
			cy += 20.0
		cy += 14.0
		var tx := x
		for tb in [["cities", "Cities"], ["routes", "Routes"]]:
			var on: bool = tb[0] == _cl_tab
			var tl := _lab(String(tb[1]), Fonts.ui(600), 13, Color.WHITE if on else DIM, Vector2(tx, cy))
			if on:
				var u := ColorRect.new()
				u.color = Color.WHITE
				u.position = Vector2(tx, cy + 20)
				u.size = Vector2(tl.get_minimum_size().x, 2)
				_root.add_child(u)
			var tid: String = tb[0]
			var th := Control.new()
			th.position = Vector2(tx - 4, cy - 4)
			th.size = Vector2(tl.get_minimum_size().x + 8, 28)
			th.mouse_filter = Control.MOUSE_FILTER_STOP
			th.gui_input.connect(func(e):
				if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
					get_viewport().set_input_as_handled()
					_cl_tab = tid
					open_coop())
			_root.add_child(th)
			tx += tl.get_minimum_size().x + 24.0
		cy += 38.0
		if _cl_tab == "cities":
			var lo := [["", "Random city"]]
			for sp in saved_cities().slice(0, 8):
				lo.append([String(sp), _city_title(String(sp))])
			if lvl != "" and lvl.contains("/city_") and not lo.any(func(o): return o[0] == lvl):
				lo.append([lvl, _city_title(lvl)])  # (a seed picked)
			cy += _chip_row("Level", lo, lvl, Vector2(x, cy), w, func(v): _coop_set(v, sty, shifts), false) + 6.0
			var se := LineEdit.new()
			se.position = Vector2(x, cy)
			se.size = Vector2(130, 26)
			se.placeholder_text = "or a seed"
			se.max_length = 9
			se.add_theme_font_override("font", Fonts.ui(500))
			se.add_theme_font_size_override("font_size", 13)
			_root.add_child(se)
			se.text_submitted.connect(func(t: String):
				var pth := _seed_path(t)
				if pth != "":
					_coop_set(pth, sty, shifts))
			cy += 38.0
			if lvl == "":
				var styles := [["", "Any"]]
				for t in CityTags.ORDER:
					styles.append([t, t])
				cy += _chip_row("Style", styles, sty, Vector2(x, cy), w, func(v): _coop_set("", v, shifts), false) + 12.0
		else:
			var ro := []
			for r in _menu_routes:
				ro.append([String(r["path"]), String(r["name"])])
			cy += _chip_row("Level", ro, lvl, Vector2(x, cy), w, func(v): _coop_set(v, sty, shifts), false) + 12.0
		var so := [[0, "Off"], [6, "6 shifts"], [10, "10 shifts"], [15, "15 shifts"]]
		if not [0, 6, 10, 15].has(shifts):
			so.append([shifts, "%d shifts" % shifts])
		so.append([-1, "Custom"])
		if not ko_pick:
			cy += _chip_row("Challenge: shift limit", so, -1 if _cl_custom else shifts, Vector2(x, cy), w, func(v):
				if int(v) < 0:
					_cl_custom = true
					open_coop()
				else:
					_cl_custom = false
					_coop_set(lvl, sty, int(v)), false)
		if _cl_custom and not ko_pick:
			var ce := LineEdit.new()
			ce.position = Vector2(x, cy + 4)
			ce.size = Vector2(130, 26)
			ce.placeholder_text = "1 to 50"
			ce.max_length = 2
			ce.add_theme_font_override("font", Fonts.ui(500))
			ce.add_theme_font_size_override("font_size", 13)
			_root.add_child(ce)
			ce.grab_focus.call_deferred()
			ce.text_submitted.connect(func(t: String):
				_cl_custom = false
				if t.strip_edges().is_valid_int():
					_coop_set(lvl, sty, clampi(int(t), 1, 50))
				else:
					open_coop())
	else:
		var lname := ("Random city" + ("" if sty == "" else " · " + sty)) if lvl == "" else _coop_level_name(lvl)
		var grows := [["Level", lname], ["Shift limit", "Off" if shifts == 0 else "%d shifts a run" % shifts], ["How you play", "Free run: everyone on their own clock"]]
		if ko_pick:
			grows = [["How you play", "Knockout: the last one in each race is out"], ["Level", ("A random city each round" + ("" if sty == "" else " · " + sty)) if lvl == "" else lname]]
		for r in grows:
			_lab(String(r[0]), Fonts.ui(500), 12, SOFT, Vector2(x, cy))
			var gv := _lab(String(r[1]), Fonts.ui(600), 15, Color.WHITE, Vector2(x, cy + 16))
			gv.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			gv.custom_minimum_size.x = w
			gv.size.x = w
			cy += 24.0 + gv.get_minimum_size().y
		_lab("The host picks these and starts.", Fonts.ui(500), 12, DIM, Vector2(x, cy + 8))
	# Start (host) / waiting
	var by := _vs().y - 150.0
	var what := ("A random city" + ("" if sty == "" else " (%s)" % sty)) if lvl == "" else _coop_level_name(lvl)
	if shifts > 0 and not ko_pick:
		what += " · %d shifts" % shifts
	if ko_pick:
		what = "Knockout · " + ("a random city each round" if lvl == "" else _coop_level_name(lvl))
	what += " · %d player%s" % [members.size(), "" if members.size() == 1 else "s"]
	if host:
		var bw := _lk_button("Start", true, Vector2(lx, by), _coop_start)
		var wl := _lab(what, Fonts.ui(500), 13, SOFT, Vector2(lx + bw + 20, by + 2))
		wl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		wl.custom_minimum_size.x = maxf(_vs().x - 560.0 - bw, 300.0)
		wl.size.x = wl.custom_minimum_size.x
		var cl := _row("Close the lobby", func():
			Coop.leave()
			open_coop(), Vector2(lx, by + 58), true)
		cl.add_theme_font_size_override("font_size", 12)
		if _coop_note != "":
			_lab(_coop_note, Fonts.ui(600), 12, Color(1, 0.6, 0.5), Vector2(lx + bw + 140, by + 36))
	else:
		_lab("Waiting for the host to start · " + what, Fonts.ui(500), 14, SOFT, Vector2(lx, by + 4))
		var lv := _row("Leave", func():
			Coop.leave()
			open_coop(), Vector2(lx, by + 34), true)
		lv.add_theme_font_size_override("font_size", 13)
	_footer("Enter · Start      C · Copy code      Esc · Close the lobby" if host else "Esc · Leave")


func _coop_level_name(path: String) -> String:
	for r in _routes:
		if r["path"] == path:
			return String(r["name"])
	return Versus.city_name(path) if path.contains("/city_") else path.get_file().get_basename().capitalize()


## A code in big boxes, a colour line under each.
func _code_boxes(code: String, pos: Vector2, col: Color) -> void:
	for i in code.length():
		var bx := pos.x + i * 62.0
		var box := ReferenceRect.new()
		box.editor_only = false
		box.border_color = Color(1, 1, 1, 0.25)
		box.border_width = 1.0
		box.position = Vector2(bx, pos.y)
		box.size = Vector2(54, 66)
		box.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_root.add_child(box)
		var u := ColorRect.new()
		u.color = col
		u.position = Vector2(bx, pos.y + 63)
		u.size = Vector2(54, 3)
		u.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_root.add_child(u)
		_lab(code[i], Fonts.mono(700), 34, Color.WHITE, Vector2(bx + 27, pos.y + 10), 0.5)


## A code in ink boxes, a letter each (the lobbies).
func _code_row(code: String, pos: Vector2) -> void:
	for i in code.length():
		_ink_plate(pos + Vector2(i * 50.0, 0), Vector2(42, 52), Color(0, 0, 0, 0), 3, _inkc(0.5))
		_lab(code[i], Fonts.mono(700), 28, INK, pos + Vector2(i * 50.0 + 21, 7), 0.5)


func _vs_error_text(e: String) -> String:
	match e:
		"that match is full, old or yours": return "That code didn't work: the match is full, old, or yours."
		"bad match code": return "A room code is 5 letters and numbers."
		"slow down": return "Too many tries. Wait a minute."
	return "Something went wrong: %s" % e


func _vs_field(placeholder: String, pos: Vector2) -> LineEdit:
	var e := LineEdit.new()
	e.position = pos
	e.size = Vector2(210, 38)
	e.placeholder_text = placeholder
	e.add_theme_font_override("font", Fonts.ui(400))
	e.add_theme_font_size_override("font_size", 18)
	_root.add_child(e)
	return e



# ---- the overall board (owner 2026-11-22: "an overall leaderboard in general"; server /overall:
# points for every level you've finished, by how close your best is to its par) -------------------

var _overall := {}  ## the last answer: {top: [{rank, name, points, levels}], total, you?}
var _overall_at := -100000


func _overall_panel(x: float, y: float) -> void:
	_lab("OVERALL", Fonts.mono(500), 9, DIM, Vector2(x, y))
	_rule_at(x, y + 17, 400.0)
	if not Boards.online():
		_lab("The boards are off in this build.", Fonts.ui(400), 12, SOFT, Vector2(x, y + 26))
		return
	if Time.get_ticks_msec() - _overall_at > 60000:
		_overall_at = Time.get_ticks_msec()
		var q := "/overall?limit=8" + (("&name=" + Boards.full_name().uri_encode()) if Boards.has_name() else "")
		Boards.call("_req", q, HTTPClient.METHOD_GET, "", func(code: int, out):
			if code == 200 and out is Dictionary:
				_overall = out
				if mode == Mode.ROUTES:
					_build_routes())
	var top: Array = _overall.get("top", [])
	if top.is_empty():
		_lab("Loading…" if _overall.is_empty() else "Nobody's on it yet: finish any level.", Fonts.ui(400), 12, SOFT, Vector2(x, y + 26))
		return
	var me := Boards.full_name().to_lower()
	for i in top.size():
		var e: Dictionary = top[i]
		var cy := y + 26 + 21 * i
		var mine := String(e.get("name", "")).to_lower() == me
		var col := Color.WHITE if mine else SOFT
		_lab("%02d" % int(e.get("rank", i + 1)), Fonts.mono(400), 10, col if mine else DIM, Vector2(x, cy + 1))
		_lab(String(e.get("name", "")).get_slice("#", 0), Fonts.ui(600 if mine else 500), 13, col, Vector2(x + 28, cy))
		_lab("%d levels" % int(e.get("levels", 0)), Fonts.ui(400), 11, DIM, Vector2(x + 250, cy + 1), 1.0)
		_lab("%d" % int(e.get("points", 0)), Fonts.mono(500), 12, col, Vector2(x + 400, cy), 1.0)
	var you = _overall.get("you")
	var fy := y + 30 + 21 * top.size()
	if you is Dictionary:
		_lab("You · #%d of %d · %d points" % [int(you.get("rank", 0)), int(_overall.get("total", 0)), int(you.get("points", 0))], Fonts.ui(600), 12, Color.WHITE, Vector2(x, fy))
	else:
		_lab("Finish a level with a name set to get on it.", Fonts.ui(400), 11, SOFT, Vector2(x, fy))
	_lab("Points per level: 1000 at its par time, more for beating it.", Fonts.ui(400), 10, DIM, Vector2(x, fy + 20))


func _rule_at(x: float, y: float, w: float) -> void:
	var r := ColorRect.new()
	r.color = Color(1, 1, 1, 0.14)
	r.position = Vector2(x, y)
	r.size = Vector2(w, 1)
	r.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(r)



# ---- the account (owner 2026-11-22: "allow logins on the main menu so you can sync data") --------

var _acct_msg := ""
var _acct_asked := 0  ## ms: the page last asked for a sync (it syncs itself; owner 2026-11-22: "the sync
## should be automatic, not by choice")


## Signed in: who you are, that it's synced, and everything the account holds (owner 2026-11-22:
## "the sign in page should have all your stats").
func _account_signed_in(_y: float) -> void:
	if Time.get_ticks_msec() - _acct_asked > 20000:
		_acct_asked = Time.get_ticks_msec()
		Boards.flush_pending()
		Boards.sync_save()  # (and the standing and bests after it: Boards.fetch_account)
		if (Versus.record.is_empty() and not Versus.record_failed) or Time.get_ticks_msec() - _vs_rec_at > 60000:
			_vs_rec_at = Time.get_ticks_msec()
			Versus.fetch_record(Boards.full_name(), func(r: Dictionary): Versus.record = r)
	var vs := _vs()
	var case_x := roundf(vs.x * 0.615)
	var you: Dictionary = Boards.account.get("you", {}) if Boards.account.get("you") is Dictionary else {}
	# the case: who you are, big, and where you stand
	var cx := case_x + 44.0
	_lab_raw("SIGNED IN AS", Fonts.mono(500), 10, Color(1, 1, 1, 0.55), Vector2(cx, 96))
	var nl := _lab_raw(Boards.display_name(), Fonts.ui(700), 64, Color.WHITE, Vector2(cx - 3, 112))
	nl.clip_text = true
	nl.size.x = vs.x - cx - 40.0
	var ago := (Time.get_ticks_msec() - Boards.synced_at) / 1000
	var sync_line := "Syncing…" if Boards.synced_at == 0 or ago < 0 else \
		("Synced just now" if ago < 60 else "Synced %d min ago" % (ago / 60))
	_ink_plate(Vector2(cx, 206), Vector2(8, 8), Tuning.band_color(0), 4)
	_lab_raw(sync_line, Fonts.ui(500), 13, Color(1, 1, 1, 0.75), Vector2(cx + 16, 199))
	var fl := _lab_raw("Your saved cities, lessons, Locker and times follow this name to any computer.", Fonts.ui(500), 12, Color(1, 1, 1, 0.5), Vector2(cx, 226))
	fl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	fl.custom_minimum_size.x = vs.x - cx - 44.0
	fl.size.x = vs.x - cx - 44.0
	_lab_raw("OVERALL", Fonts.mono(500), 10, Color(1, 1, 1, 0.55), Vector2(cx, vs.y - 250))
	_lab_raw(("#%d" % int(you.get("rank", 0))) if not you.is_empty() else "–", Fonts.ui(700), 120, Color.WHITE, Vector2(cx - 6, vs.y - 238))
	_lab_raw(("of %d · %d points" % [int(Boards.account.get("total", 0)), int(you.get("points", 0))]) if not you.is_empty() else "Finish a level to get on the board",
		Fonts.ui(500), 14, Color(1, 1, 1, 0.7), Vector2(cx, vs.y - 92))
	# the field: the numbers, best placings, then what to do
	_fl_head("Account", "Esc back to menu", [], "", func(_id): pass)
	var bests := RunStats.load_bests()
	var cities_done := 0
	var seen := {}
	for p in Boards.account_best.keys() + bests.keys():
		if seen.has(p):
			continue
		seen[p] = true
		if Boards.best_anywhere(String(p), int((bests.get(p, {}) as Dictionary).get("ticks", 0))) > 0 and String(p).contains("/city_"):
			cities_done += 1
	var rec: Dictionary = Versus.record
	var fm: Dictionary = rec.get("unranked", {})
	var fr: Dictionary = rec.get("friends", {})
	var y := _fl_stats([
		["CITIES CLEARED", str(cities_done), "of %d" % _city_pool.size()],
		["1V1", ("%d–%d" % [int(fm.get("wins", 0)) + int(fr.get("wins", 0)), int(fm.get("losses", 0)) + int(fr.get("losses", 0))]) if not rec.is_empty() else "–", "won–lost"],
		["REPLAYS", str(Replays.saved.size()), "saved"],
	], 43.0, 104.0, 44.0)
	_lab("BEST PLACINGS", Fonts.mono(500), 10, _inkc(0.6), Vector2(43, y + 18))
	var mine: Array = (Boards.account.get("mine", []) as Array).duplicate()
	mine.sort_custom(func(a, b): return int(a.get("rank", 99)) < int(b.get("rank", 99)) or (int(a.get("rank", 99)) == int(b.get("rank", 99)) and int(a.get("total", 0)) > int(b.get("total", 0))))
	var by := y + 40.0
	var w := case_x - 43.0 - 60.0
	if mine.is_empty():
		_lab("Loading…" if Boards.account.is_empty() else "Nothing yet: finish a level and your time goes up.", Fonts.ui(500), 14, _inkc(0.7), Vector2(43, by))
		by += 30.0
	for i in mini(mine.size(), 4):
		var m: Dictionary = mine[i]
		var ry := by + i * 30.0
		var first := int(m.get("rank", 0)) == 1
		_ink_plate(Vector2(43, ry), Vector2(w * (1.0 - 0.06 * i), 26), INK if first else _inkc(0.13), 3)
		var c := Color.WHITE if first else INK
		_lab_raw(_coop_level_name(String(m.get("level", ""))), Fonts.ui(600), 14, c, Vector2(55, ry + 3))
		_lab_raw(RunStats.fmt(int(m.get("ticks", 0))), Fonts.mono(500), 12, c, Vector2(43 + w * 0.55, ry + 5))
		_lab_raw("#%d of %d" % [int(m.get("rank", 0)), int(m.get("total", 0))], Fonts.mono(600), 12, c, Vector2(43 + w * (1.0 - 0.06 * i) - 12, ry + 5), 1.0)
	by += mini(mine.size(), 4) * 30.0 + 24.0
	_big_row("Replays", func():
		_rp_cur = {}
		open_replays(), 61.0, by, 56.0, "Watch, race or share the runs you saved")
	_big_row("Sign out", func():
		Boards.sign_out()
		_acct_msg = "Signed out. What you saved here stays on this computer."
		open_account(), 61.0, by + 56.0, 56.0, "What you saved stays on this computer")
	if _acct_msg != "":
		_lab(_acct_msg, Fonts.ui(600), 13, INK, Vector2(43, by + 124))
	_select(0)
	_footer("W / S · Browse   Enter · Select   Esc · Back")


## Account (owner 2026-11-29, "redesign" into the flood family, as the Locker): a bone field, an ink
## case down the right. Signed in: your name big in the case and your overall place; the numbers, best
## placings, Replays and Sign out in ink on the field. Signed out: the case says what a name keeps.
func open_account() -> void:
	_fl_open(Mode.ACCOUNT)
	var vs := _vs()
	var case_x := roundf(vs.x * 0.615)
	_fl_scene(BONE, Vector2((case_x + vs.x) * 0.5, vs.y * 0.45))
	_ink_plate(Vector2(case_x, 0), Vector2(vs.x - case_x, vs.y), INK, 0)  # (the case)
	_gv_set("", _rc)
	if not Boards.online():
		_fl_head("Account", "Esc back to menu", [], "", func(_id): pass)
		_lab("Accounts need the boards, and they're off in this build.", Fonts.ui(500), 16, INK, Vector2(43, 120))
		_footer("Esc · Back")
		return
	if bool(Boards.call("_can_sync")):
		_account_signed_in(0.0)
		return
	_fl_head("Account", "Esc back to menu", [], "", func(_id): pass)
	# the case: what a name keeps
	var cx := case_x + 44.0
	_lab_raw("ONE NAME, ANY COMPUTER", Fonts.mono(500), 10, Color(1, 1, 1, 0.55), Vector2(cx, 96))
	var keeps := ["Saved cities", "Lessons", "Locker", "Times", "1v1 record"]
	for k in keeps.size():
		_lab_raw(keeps[k], Fonts.ui(700), 40, Color.WHITE, Vector2(cx - 2, 118 + k * 54.0))
	_lab_raw("A new name is yours once you pick it: its password keeps it yours.", Fonts.ui(500), 13, Color(1, 1, 1, 0.6), Vector2(cx, 118 + keeps.size() * 54.0 + 18))
	# the field: sign in
	_lab("Sign in", Fonts.ui(700), 64, INK, Vector2(40, 92))
	_lab("Already have a name: type its password. New name: the password you pick keeps it yours.", Fonts.ui(500), 14, _inkc(0.75), Vector2(43, 178))
	var y := 220.0
	var nm := _vs_field("name", Vector2(43, y))
	nm.text = Boards.display_name()
	nm.max_length = Boards.NAME_MAX
	var pw := _vs_field("password", Vector2(273, y))
	pw.secret = true
	pw.max_length = 64
	var go := func():
		_acct_msg = "Checking…"
		Boards.claim(nm.text, pw.text, func(err: String):
			_acct_msg = "Signed in. Your saves are syncing." if err == "" else err
			if mode == Mode.ACCOUNT:
				open_account())
	pw.text_submitted.connect(func(_t): go.call())
	nm.text_submitted.connect(func(_t): pw.grab_focus())
	_big_row("Sign in", go, 61.0, y + 64.0, 60.0)
	if not Replays.saved.is_empty():
		_big_row("Replays (%d)" % Replays.saved.size(), func():
			_rp_cur = {}
			open_replays(), 61.0, y + 124.0, 56.0, "The runs you saved on this computer")
	if _acct_msg != "":
		_lab(_acct_msg, Fonts.ui(600), 13, INK, Vector2(43, y + 196))
	_select(0)
	(nm if nm.text == "" else pw).grab_focus.call_deferred()
	_footer("Enter · Sign in   Esc · Back")


# ---- the Locker (owner 2026-11-24: cosmetics, "free cases like csgo", gloves, things to fidget with in
# the watch hand, watches; scripts/cosmetics/cosmetics.gd) ------------------------------------------

static var _lk_tab := "glove"
var _lk_sel := 0
var _lk_top := -1  ## the grid's first row shown when scrolled by the mouse (-1: follow the pick)
var _reel: Dictionary = {}  ## a case opening: {res, t}; {} none
var _reel_ui: Control
static var _lk_live: GlovePreview  ## the turning glove in the detail panel
static var _lk_watch_live: WatchPreview  ## the turning watch in the detail panel
const _LK_TAB_ALL := [["glove", "Gloves"], ["hat", "Hats"], ["watch", "Watches"], ["trail", "Trails"]]
## (a kind shows once there's something of it: hats come with their models)
static var _LK_TABS: Array:
	get:
		return _LK_TAB_ALL.filter(func(t): return Cosmetics.ITEMS.values().any(func(it): return String(it["kind"]) == t[0]))
const REEL_TIME := 4.2
const REEL_CARD := 150.0


func _lk_items() -> Array:
	var ids := Cosmetics.ITEMS.keys().filter(func(k): return String(Cosmetics.ITEMS[k]["kind"]) == _lk_tab)
	ids.sort_custom(func(a, b): return Cosmetics.TIERS.find(String(Cosmetics.ITEMS[a]["tier"])) < Cosmetics.TIERS.find(String(Cosmetics.ITEMS[b]["tier"])))
	return [""] + ids  # ("" the plain one: bare hands, nothing held, the steel watch)


func _lk_name(id: String) -> String:
	if id == "":
		return String({"glove": "Bare hands", "hat": "No hat", "watch": "Steel", "trail": "By gear"}[_lk_tab])
	return String(Cosmetics.ITEMS[id]["name"])


func _lk_button(text: String, on: bool, at: Vector2, act: Callable) -> float:
	if _retone:
		# (a flood screen: an ink plate with white words, or an ink outline when it can't be pressed)
		var tl := _lab_raw(text, Fonts.ui(700), 20, Color.WHITE if on else INK, at + Vector2(24, 10))
		var w := tl.get_minimum_size().x + 48.0
		var pl := _ink_plate(at, Vector2(w, 48), INK if on else Color(0, 0, 0, 0), 4, Color(0, 0, 0, 0) if on else _inkc(0.45))
		_root.move_child(pl, tl.get_index())
		pl.mouse_filter = Control.MOUSE_FILTER_STOP
		pl.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
		pl.gui_input.connect(func(e):
			if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
				get_viewport().set_input_as_handled()
				act.call())
		return w
	var cl := _lab(text, Fonts.ui(700), 20, Color(0.04, 0.05, 0.07) if on else SOFT, at + Vector2(24, 10))
	var bw := cl.get_minimum_size().x + 48.0
	var cb := ColorRect.new()
	cb.color = Color.WHITE if on else Color(1, 1, 1, 0.0)
	cb.position = at
	cb.size = Vector2(bw, 48)
	cb.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(cb)
	_root.move_child(cb, cl.get_index())
	var br := ReferenceRect.new()
	br.editor_only = false
	br.border_color = Color(1, 1, 1, 0.25)
	br.border_width = 1.0
	br.position = at
	br.size = Vector2(bw, 48)
	br.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(br)
	var h := Control.new()
	h.position = at
	h.size = Vector2(bw, 48)
	h.mouse_filter = Control.MOUSE_FILTER_STOP
	h.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	h.gui_input.connect(func(e):
		if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
			get_viewport().set_input_as_handled()
			act.call())
	_root.add_child(h)
	return bw


## The Locker (owner 2026-11-26, the flood family, concept 1 "the display case"): a full-height ink case
## down the right with the picked thing turning in it (the glove, the watch; a hat's picture, a trail's
## ribbon) on a plinth stripe in its tier's colour; the field takes that tier's colour; on the left in ink
## the kinds as tabs, the grid with a tier chip on each, what it does and Equip / Buy, a case to open and
## This week. A case's reel runs across through the case; what came out floods in its tier's colour.
## How to play (scripts/ui/guide_screen.gd): the written tutorial, on the field of its quarter of the title ring.
func open_guide() -> void:
	_fl_open(Mode.GUIDE)
	# (as Settings: a bone field, the item's colour as a strip down the left under the pages' words;
	# a field in a gear's colour hid that gear's plate on the Gears page)
	var vs := _vs()
	_fl_scene(BONE, Vector2(110, vs.y * 0.5))
	_ink_plate(Vector2.ZERO, Vector2(220, vs.y), _fl_colour("guide"), 0)
	_hints_x = 267.0
	_gv_set("", _rc)
	GuideScreen.build(self)


func open_locker() -> void:
	_fl_open(Mode.LOCKER)
	# (every glove's and watch's picture, started now: the case reel needs them ready)
	GlovePreview.thumb("")
	WatchPreview.thumb("")
	for cid in Cosmetics.ITEMS:
		var ck := String(Cosmetics.ITEMS[cid]["kind"])
		if ck == "glove":
			GlovePreview.thumb(cid)
		elif ck == "watch":
			WatchPreview.thumb(cid)
	var tabs: Array = _LK_TABS
	var done := not _reel.is_empty() and float(_reel["t"]) >= REEL_TIME
	var items0 := _lk_items()
	var show_id := String(_reel["res"]["id"]) if done else ("" if not _reel.is_empty() else String(items0[clampi(_lk_sel, 0, items0.size() - 1)]))
	var vs0 := _vs()
	var case_x := roundf(vs0.x * 0.615)
	_fl_scene(_fl_colour("locker") if show_id == "" else Cosmetics.tier_color(String(Cosmetics.ITEMS[show_id]["tier"])),
		Vector2((case_x + vs0.x) * 0.5, vs0.y * 0.45))
	_ink_plate(Vector2(case_x, 0), Vector2(vs0.x - case_x, vs0.y), INK, 0)  # (the case)
	_gv_set("", _rc)
	if not _reel.is_empty():
		_draw_reel()
		return
	var tx := _fl_head("Locker", "Esc back to menu", tabs, _lk_tab, func(id: String):
		_lk_tab = id
		_lk_sel = 0
		_lk_top = -1
		open_locker())
	_lab("%d case%s · %d scrap" % [Cosmetics.cases, "" if Cosmetics.cases == 1 else "s", Cosmetics.scrap], Fonts.ui(600), 12, _inkc(0.7), Vector2(tx + 10, 62))
	# the grid
	var items := _lk_items()
	_lk_sel = clampi(_lk_sel, 0, items.size() - 1)
	var cols := 3
	var cw := 168.0
	var ch := 72.0
	var gx := 43.0
	var gy := 100.0
	var sx := cw + 12.0
	var sy := ch + 6.0
	# (owner 2026-11-24, more gloves: four rows show; the grid scrolls with the pick)
	const VIS_ROWS := 4
	var rows := ceili(items.size() / float(cols))
	# (owner 2026-11-24 "let me scroll through the locker catalogue": the wheel over the grid, or a
	# click on ▲ / ▼ more, scrolls it a row; picking with the keys brings the pick back into view)
	var max_top := maxi(rows - VIS_ROWS, 0)
	var top := clampi(_lk_sel / cols - 1, 0, max_top) if _lk_top < 0 else clampi(_lk_top, 0, max_top)
	var scroll := func(d: int):
		_lk_top = clampi(top + d, 0, max_top)
		open_locker()
	var grid_bg := Control.new()
	grid_bg.position = Vector2(gx, gy)
	grid_bg.size = Vector2(cols * sx, VIS_ROWS * sy)
	grid_bg.mouse_filter = Control.MOUSE_FILTER_PASS
	grid_bg.gui_input.connect(func(e): _lk_wheel(e, scroll))
	_root.add_child(grid_bg)
	if top > 0:
		_small_link("▲  more", Vector2(gx + cols * sx - 12.0, gy - 20.0), func(): scroll.call(-1))
	if top + VIS_ROWS < rows:
		_small_link("▼  more", Vector2(gx + cols * sx - 12.0, gy + VIS_ROWS * sy + 2.0), func(): scroll.call(1))
	for i in items.size():
		var id: String = items[i]
		var row := i / cols - top
		if row < 0 or row >= VIS_ROWS:
			continue
		var x := gx + (i % cols) * sx
		var y := gy + row * sy
		var owned := id == "" or Cosmetics.owned.has(id)
		var on := i == _lk_sel
		var eq := String(Cosmetics.equipped.get(_lk_tab, "")) == id
		var tier := "still" if id == "" else String(Cosmetics.ITEMS[id]["tier"])
		var tile := _ink_plate(Vector2(x, y), Vector2(cw, ch), _inkc(0.1) if on else Color(0, 0, 0, 0), 4, INK if on else _inkc(0.22))
		if on:
			(tile.get_theme_stylebox("panel") as StyleBoxFlat).set_border_width_all(2)
		if _lk_tab == "glove" or _lk_tab == "watch":
			# the glove or watch model itself (glove_preview.gd / watch_preview.gd)
			var th := TextureRect.new()
			th.texture = GlovePreview.thumb(id) if _lk_tab == "glove" else WatchPreview.thumb(id)
			th.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
			th.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
			th.position = Vector2(x + 6, y + 4)
			th.size = Vector2(64, 64)
			th.mouse_filter = Control.MOUSE_FILTER_IGNORE
			_root.add_child(th)
		else:
			_lk_swatch(id, Vector2(x + 14, y + 14))
		var nx := x + (76.0 if _lk_tab in ["glove", "watch"] else 66.0)
		# the tier, a chip in its colour; then on, or the price
		if id != "":
			_ink_plate(Vector2(nx - 2, y + 12), Vector2(14, 14), INK, 4)  # (an ink chip, so every tier reads on any field)
			_ink_plate(Vector2(nx + 1.5, y + 15.5), Vector2(7, 7), Cosmetics.tier_color(tier), 4)
		var sub := "On" if eq else ("" if owned else "%d scrap" % int(Cosmetics.SCRAP_PRICE[tier]))
		if sub != "":
			_lab(sub, Fonts.ui(700 if eq else 500), 11, INK if eq else _inkc(0.62), Vector2(nx + (16.0 if id != "" else 0.0), y + 11))
		var nl := _lab(_lk_name(id), Fonts.ui(600 if owned else 500), 14, INK if owned else _inkc(0.55), Vector2(nx, y + 36))
		var nfs := 14
		while nfs > 10 and nl.get_minimum_size().x > x + cw - 6.0 - nx:
			nfs -= 1
			nl.add_theme_font_size_override("font_size", nfs)
		var hit := Control.new()
		hit.position = Vector2(x, y)
		hit.size = Vector2(cw, ch)
		hit.mouse_filter = Control.MOUSE_FILTER_STOP
		var ii := i
		hit.gui_input.connect(func(e):
			if _lk_wheel(e, scroll):
				return
			if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
				get_viewport().set_input_as_handled()
				_lk_top = top  # (a click picks without moving the grid)
				if _lk_sel == ii:
					_lk_use()
				else:
					_lk_sel = ii
					open_locker())
		_root.add_child(hit)
	# the picked one: in the case (the glass), what it does and its action under the grid
	var sid: String = items[_lk_sel]
	var stier := "still" if sid == "" else String(Cosmetics.ITEMS[sid]["tier"])
	_lk_case(sid, _lk_tab)
	var y0 := gy + VIS_ROWS * sy + 22.0
	var how := String({"glove": "On both hands, in first person and on your runner in co-op. Press %s to show them off." % Settings.key_name(Settings.key_for("inspect")),
		"hat": "On your runner: in co-op, in 1v1, in your replays and in your shadow.",
		"watch": "The case, the strap and the dial of the watch on your wrist.",
		"trail": "Your line in your replays and saved runs. By gear: the gear colours, as now."}[_lk_tab])
	var hl := _lab(how, Fonts.ui(500), 12, _inkc(0.72), Vector2(gx, y0))
	hl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	hl.custom_minimum_size.x = cols * sx - 12.0
	hl.size.x = cols * sx - 12.0
	var sowned := sid == "" or Cosmetics.owned.has(sid)
	var act := ""
	if String(Cosmetics.equipped.get(_lk_tab, "")) == sid:
		act = String({"trail": "Using it"}.get(_lk_tab, "Wearing it"))
	elif sowned:
		act = "Equip"
	else:
		var price := int(Cosmetics.SCRAP_PRICE[stier])
		act = ("Buy for %d scrap" % price) if Cosmetics.scrap >= price else "%d scrap to buy (you have %d)" % [price, Cosmetics.scrap]
	var ay := y0 + hl.get_minimum_size().y + 8.0
	var ab := _row_big(act, _lk_use, Vector2(gx, ay))
	ab.add_theme_font_size_override("font_size", 20)
	(_rows[_rows.size() - 1]["dash"] as Control).position.y = ay + ab.get_minimum_size().y + 1.0
	(_rows[_rows.size() - 1]["dash"] as Control).size.x = ab.get_minimum_size().x
	# open a case
	var cy := ay + 44.0
	var bw := _lk_button("Open a case" + (" (%d)" % Cosmetics.cases if Cosmetics.cases > 0 else ""), Cosmetics.cases > 0, Vector2(gx, cy), _lk_open)
	# (ui review 2026-11-24: the long "Cases come from playing…" line gave way to This week; mockup
	# qa/out/mockups/weekly_cleanup.html, 1 A)
	var od := _lab("Odds: Still 58% · Drift 27% · Rush 11% · Redline 4% · a duplicate becomes scrap", Fonts.ui(500), 11, _inkc(0.62), Vector2(gx + bw + 16.0, cy + 7))
	od.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	od.custom_minimum_size.x = cols * sx - bw - 28.0
	od.size.x = cols * sx - bw - 28.0
	_week_panel(gx, cy + 64.0, cols * sx - 12.0)
	_footer("Q / E · Tab      W A S D · Pick      Enter · Equip / Buy      O · Open a case      Esc · Back")


## What's in the Locker's case (the ink panel down the right): a glove or a watch turning, a hat's
## picture, a trail's two colours as a ribbon; on a plinth stripe in its tier's colour, its name and tier.
func _lk_case(id: String, kind: String) -> void:
	var vs := _vs()
	var x0 := roundf(vs.x * 0.615)
	var w := vs.x - x0
	var tier := "still" if id == "" else String(Cosmetics.ITEMS[id]["tier"])
	var box := minf(w - 70.0, vs.y * 0.56)
	var c := Vector2(x0 + w * 0.5, 82.0 + box * 0.5)
	var at := c - Vector2(box, box) * 0.5
	if kind == "glove":
		# the glove on a hand, turning palm to back (scripts/cosmetics/glove_preview.gd)
		if _lk_live == null or not is_instance_valid(_lk_live):
			_lk_live = GlovePreview.new(Vector2i(400, 400))
		var bx := SubViewportContainer.new()
		bx.stretch = true
		bx.position = at
		bx.size = Vector2(box, box)
		bx.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_root.add_child(bx)
		bx.add_child(_lk_live)
		_lk_live.size = Vector2i(400, 400)
		_lk_live.set_glove(id)
	elif kind == "watch":
		# the watch itself, slowly turning (scripts/cosmetics/watch_preview.gd)
		if _lk_watch_live == null or not is_instance_valid(_lk_watch_live):
			_lk_watch_live = WatchPreview.new(Vector2i(400, 400))
		var bx := SubViewportContainer.new()
		bx.stretch = true
		bx.position = at
		bx.size = Vector2(box, box)
		bx.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_root.add_child(bx)
		bx.add_child(_lk_watch_live)
		_lk_watch_live.size = Vector2i(400, 400)
		_lk_watch_live.set_watch(id)
	elif kind == "hat" and id != "" and Cosmetics.icon(id):
		var tr := TextureRect.new()
		tr.texture = Cosmetics.icon(id)
		tr.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		tr.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		tr.position = c - Vector2(box, box) * 0.35
		tr.size = Vector2(box, box) * 0.7
		tr.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_root.add_child(tr)
	else:
		# a trail (or nothing): its colours as a ribbon across the case
		var cols := [Color(0.45, 0.47, 0.5), Color(0.3, 0.32, 0.36)]
		if id != "" and kind == "trail":
			cols = [Cosmetics.ITEMS[id]["a"], Cosmetics.ITEMS[id]["b"]]
		elif kind == "trail":
			cols = [Tuning.band_color(0), Tuning.band_color(3)]
		var rb := Control.new()
		rb.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_root.add_child(rb)
		rb.draw.connect(func():
			var pts := PackedVector2Array()
			var pc := PackedColorArray()
			for k in 41:
				var f := k / 40.0
				pts.append(c + Vector2(lerpf(-box * 0.45, box * 0.45, f), sin(f * TAU * 1.1) * box * 0.12))
				pc.append((cols[0] as Color).lerp(cols[1], f))
			rb.draw_polyline_colors(pts, pc, box * 0.06, true))
	# the plinth: a stripe in the tier's colour, the name and the tier under it
	var py := 82.0 + box + 16.0
	_ink_plate(Vector2(x0 + 34, py), Vector2(w - 68, 9), Cosmetics.tier_color(tier) if id != "" else Color(1, 1, 1, 0.25), 1)
	var nm := _lab_raw(_lk_name(id), Fonts.ui(700), 34, Color.WHITE, Vector2(x0 + 34, py + 24))
	var fs := 34
	while fs > 18 and nm.get_minimum_size().x > w - 68:
		fs -= 2
		nm.add_theme_font_size_override("font_size", fs)
	var kind_word := String({"glove": "GLOVES", "hat": "A HAT", "watch": "A WATCH", "trail": "A TRAIL"}.get(kind, ""))
	var state := ""
	if id == "" or Cosmetics.owned.has(id):
		state = "ON" if String(Cosmetics.equipped.get(kind, "")) == id else "YOURS"
	_lab_raw(("●  %s  ·  %s" % [String(Cosmetics.TIER_NAMES[tier]).to_upper(), kind_word] if id != "" else kind_word) + ("  ·  " + state if state != "" else ""),
		Fonts.mono(600), 10, Cosmetics.tier_color(tier) if id != "" else Color(1, 1, 1, 0.6), Vector2(x0 + 36, py + 24 + nm.get_minimum_size().y + 4))


## This week's three challenges (scripts/modes/challenges.gd: approved 2026-11-24): a line each with its
## progress, the days left; done ones go quiet with DONE in Still teal.
func _week_panel(x: float, y: float, w: float) -> void:
	_lab("THIS WEEK · %d CASES EACH" % Challenges.CASES, Fonts.mono(500), 9, DIM, Vector2(x, y))
	var dl := Challenges.days_left()
	_lab("LAST DAY" if dl <= 1 else "%d DAYS LEFT" % dl, Fonts.mono(500), 9, DIM, Vector2(x + w, y), 1.0)
	_rule(x, y + 16, w)
	var ly := y + 26.0
	for l in Challenges.lines():
		var done: bool = l["done"]
		_lab(String(l["text"]), Fonts.ui(500), 13, DIM if done else Color(1, 1, 1, 0.88), Vector2(x, ly))
		if String(l["prog"]) != "":
			_lab(String(l["prog"]).to_upper() if done else String(l["prog"]), Fonts.mono(500), 10,
				Tuning.band_color(0) if done else SOFT, Vector2(x + w, ly + 2), 1.0)
		ly += 24.0


## A small swatch of an item: the glove's colours, the watch case on its strap, the trail; a hat's
## picture.
func _lk_swatch(id: String, at: Vector2) -> void:
	var cols := []
	if id != "" and String(Cosmetics.ITEMS[id]["kind"]) == "hat":
		var tex := Cosmetics.icon(id)
		if tex:
			var tr := TextureRect.new()
			tr.texture = tex
			tr.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
			tr.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
			tr.position = at + Vector2(-4, -14)
			tr.size = Vector2(46, 46)
			tr.mouse_filter = Control.MOUSE_FILTER_IGNORE
			_root.add_child(tr)
			return
		cols = [Color(0.6, 0.6, 0.65)]
	elif id == "":
		cols = [Color(0.45, 0.47, 0.5)]
	else:
		var it: Dictionary = Cosmetics.ITEMS[id]
		match String(it["kind"]):
			"glove": cols = Cosmetics.glove_ab(it)
			"watch": cols = [it["case"], it["strap"]]
			"trail": cols = [it["a"], it["b"]]
	for j in cols.size():
		var r := ColorRect.new()
		r.color = cols[j]
		r.position = at + Vector2(j * 22.0, 0)
		r.size = Vector2(18, 18)
		r.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_root.add_child(r)


func _lk_use() -> void:
	var items := _lk_items()
	var id: String = items[clampi(_lk_sel, 0, items.size() - 1)]
	if id == "" or Cosmetics.owned.has(id):
		Cosmetics.equip(id, _lk_tab)
	else:
		Cosmetics.buy(id)
		if Cosmetics.owned.has(id):
			Cosmetics.equip(id, _lk_tab)
	open_locker()


func _lk_open() -> void:
	if Cosmetics.cases <= 0 or not _reel.is_empty():
		return
	var res := Cosmetics.open_case()
	if res.is_empty():
		return
	_reel = {"res": res, "t": 0.0}
	_case_sound("open", 1.0, -6.0)
	open_locker()


## The case's sounds (owner 2026-11-24: "add sound effects for the case"; tools/gen_case_sfx.py):
## tick, open, and the reveal by tier (still, drift, rush, redline). Ticks overlap at speed.
var _case_players := {}


func _case_sound(name: String, pitch := 1.0, db := -6.0) -> void:
	if not _case_players.has(name):
		var path := "res://assets/audio/case_%s.wav" % name
		var pl := AudioStreamPlayer.new()
		if ResourceLoader.exists(path):
			pl.stream = load(path)
		pl.bus = &"SFX"
		pl.max_polyphony = 6 if name == "tick" else 1
		add_child(pl)
		_case_players[name] = pl
	var p: AudioStreamPlayer = _case_players[name]
	if p.stream == null:
		return
	p.pitch_scale = pitch
	p.volume_db = db
	p.play()


## The mouse wheel over the Locker's grid: a row a notch. True if it was the wheel.
func _lk_wheel(e: InputEvent, scroll: Callable) -> bool:
	if e is InputEventMouseButton and e.pressed and e.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]:
		get_viewport().set_input_as_handled()
		scroll.call(1 if e.button_index == MOUSE_BUTTON_WHEEL_DOWN else -1)
		return true
	return false


func _lk_key(k: int) -> void:
	_lk_top = -1  # (keys: the grid follows the pick again)
	if not _reel.is_empty():
		if float(_reel["t"]) >= REEL_TIME:
			if k in [KEY_ENTER, KEY_KP_ENTER, KEY_SPACE, KEY_ESCAPE]:
				_reel = {}
				open_locker()
			elif k == KEY_O and Cosmetics.cases > 0:
				_reel = {}
				_lk_open()
		return
	var tabs := _LK_TABS.map(func(t): return t[0])
	var n := _lk_items().size()
	match k:
		KEY_Q, KEY_E:
			_lk_tab = tabs[wrapi(tabs.find(_lk_tab) + (1 if k == KEY_E else -1), 0, tabs.size())]
			_lk_sel = 0
		KEY_A, KEY_LEFT: _lk_sel = wrapi(_lk_sel - 1, 0, n)
		KEY_D, KEY_RIGHT: _lk_sel = wrapi(_lk_sel + 1, 0, n)
		KEY_W, KEY_UP: _lk_sel = wrapi(_lk_sel - 3, 0, n)
		KEY_S, KEY_DOWN: _lk_sel = wrapi(_lk_sel + 3, 0, n)
		KEY_ENTER, KEY_KP_ENTER:
			_lk_use()
			return
		KEY_O, KEY_SPACE:
			_lk_open()
			return
		KEY_ESCAPE:
			_levels_to_title()
			return
	open_locker()


## The case opening: a strip of items runs past a centre line and slows to a stop on what you got.
func _draw_reel() -> void:
	var res: Dictionary = _reel["res"]
	_fl_head("Locker", "a case" if float(_reel["t"]) < REEL_TIME else "Esc back to the Locker", [], "", func(_id): pass)
	if float(_reel["t"]) >= REEL_TIME:
		# what came out: in the case, the field in its tier's colour
		var it: Dictionary = Cosmetics.ITEMS[String(res["id"])]
		var tier := String(it["tier"])
		_lk_case(String(res["id"]), String(it["kind"]))
		var x := 43.0
		_lab("New" if bool(res["new"]) else "Again", Fonts.ui(600), 14, _inkc(0.72), Vector2(x, 120))
		_lab(String(it["name"]), Fonts.ui(700), 44, INK, Vector2(x - 2, 140))
		_tag_plate(String(Cosmetics.TIER_NAMES[tier]).to_upper() + "  ·  " + String({"glove": "gloves", "hat": "a hat", "watch": "a watch", "trail": "a trail"}[String(it["kind"])]).to_upper(),
			Cosmetics.tier_color(tier), Vector2(x, 202))
		var note := ""
		if bool(res["new"]):
			note = "It's on. Change it in the Locker." if String(Cosmetics.equipped[String(it["kind"])]) == String(res["id"]) else "It's in your Locker."
		else:
			note = "You had it: +%d scrap (%d now)." % [int(res["scrap"]), Cosmetics.scrap]
		_lab(note, Fonts.ui(500), 14, _inkc(0.78), Vector2(x, 236))
		var nx := x
		if Cosmetics.cases > 0:
			nx += _lk_button("Open another (%d)" % Cosmetics.cases, true, Vector2(nx, 290), func():
				_reel = {}
				_lk_open()) + 16.0
		_lk_button("Back to the Locker", Cosmetics.cases <= 0, Vector2(nx, 290), func():
			_reel = {}
			open_locker())
		_footer("O · Open another      Enter · Back to the Locker")
	else:
		_lab("Opening a case", Fonts.ui(700), 44, INK, Vector2(41, 100))
		_reel_ui = Control.new()
		_reel_ui.position = Vector2(0, _vs().y * 0.5 - 85.0)
		_reel_ui.size = Vector2(get_viewport().get_visible_rect().size.x, 170)
		_reel_ui.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_reel_ui.draw.connect(_reel_draw.bind(_reel_ui, res))
		_root.add_child(_reel_ui)
		_footer("")


func _reel_x(t: float) -> float:
	# ease out: fast, then a long slow roll to the stop
	var k := clampf(t / REEL_TIME, 0.0, 1.0)
	var e := 1.0 - pow(1.0 - k, 3.4)
	return e * (Cosmetics.REEL_WIN * REEL_CARD)


func _reel_draw(c: Control, res: Dictionary) -> void:
	# (the flood Locker: the cards are ink plates running through the ring, the line the ring's centre)
	var w := c.size.x
	var mid: float = roundf(w * 0.615) + (w - roundf(w * 0.615)) * 0.5  # (the case's middle)
	var x := _reel_x(float(_reel.get("t", 0.0)))
	var reel: Array = res["reel"]
	var f := Fonts.ui(600)
	for i in reel.size():
		var cx := mid + i * REEL_CARD - x - REEL_CARD * 0.5
		if cx < -REEL_CARD or cx > w:
			continue
		var it: Dictionary = Cosmetics.ITEMS[String(reel[i])]
		var tc := Cosmetics.tier_color(String(it["tier"]))
		c.draw_rect(Rect2(cx + 4, 10, REEL_CARD - 8, 150), Color("#1b1f27"))
		c.draw_rect(Rect2(cx + 4, 10, REEL_CARD - 8, 150), Color(1, 1, 1, 0.12), false, 1.0)
		c.draw_rect(Rect2(cx + 4, 154, REEL_CARD - 8, 6), tc)
		var kind := String(it["kind"])
		var pic: Texture2D = Cosmetics.icon(String(reel[i])) if kind == "hat" \
				else (GlovePreview.thumb(String(reel[i])) if kind == "glove" \
				else (WatchPreview.thumb(String(reel[i])) if kind == "watch" else null))
		if pic:
			c.draw_texture_rect(pic, Rect2(cx + 36, 8, 78, 78), false)
		var sw: Array = [] if pic else Cosmetics.glove_ab(it) if String(it["kind"]) == "glove" else [it["a"], it["b"]] if String(it["kind"]) == "trail" else [it["case"], it["strap"]]
		for j in sw.size():
			c.draw_rect(Rect2(cx + 18 + j * 30, 34, 26, 26), sw[j])
		c.draw_string(f, Vector2(cx + 18, 100), String(it["name"]), HORIZONTAL_ALIGNMENT_LEFT, REEL_CARD - 30, 15, Color.WHITE)
		c.draw_string(Fonts.mono(500), Vector2(cx + 18, 124), String(Cosmetics.TIER_NAMES[String(it["tier"])]).to_upper(), HORIZONTAL_ALIGNMENT_LEFT, -1, 10, tc)
	c.draw_rect(Rect2(mid - 3, -6, 6, 182), INK)
	c.draw_rect(Rect2(mid - 1, -4, 2, 178), Color.WHITE)


func _locker_tick(dt: float) -> void:
	if _reel.is_empty() or mode != Mode.LOCKER:
		return
	var was := float(_reel["t"])
	if was >= REEL_TIME:
		return
	_reel["t"] = was + dt
	# a tick as each card passes the line, higher while it's fast
	if int(_reel_x(was) / REEL_CARD) != int(_reel_x(float(_reel["t"])) / REEL_CARD):
		var spd := (_reel_x(float(_reel["t"])) - _reel_x(was)) / maxf(dt, 0.001) / REEL_CARD  # cards a second
		_case_sound("tick", 0.85 + clampf(spd / 30.0, 0.0, 0.35) + randf_range(-0.03, 0.03), -8.0)
	if float(_reel["t"]) >= REEL_TIME:
		var won: Dictionary = Cosmetics.ITEMS.get(String(_reel["res"]["id"]), {})
		_case_sound(String(won.get("tier", "still")), 1.0, -4.0)  # (the reveal: bigger the rarer)
		open_locker()  # (the result)
	elif is_instance_valid(_reel_ui):
		_reel_ui.queue_redraw()


# ======================================================================================
# The bezel transitions (owner 2026-11-26: the flood Levels, title <-> Levels, the dive, the pause;
# mockups ui_lab/levels c_flood, flood_anim, transitions). Each is a function of its time in
# seconds, run from _process; state (mode, pause, rows) changes at once, the motion is on top.
# ======================================================================================

func _vs() -> Vector2:
	return get_viewport().get_visible_rect().size


func _play(nm: String, length: float, fn: Callable, done := Callable(), cancel := Callable()) -> void:
	_tr_stop()
	_tr_name = nm
	_tr_t = 0.0
	_tr_len = length
	_tr_fn = fn
	_tr_done = done
	_tr_cancel = cancel
	if instant:
		_tr_t = length
		fn.call(length)
		_tr_end()
	else:
		fn.call(0.0)


func _tr_tick(dt: float) -> void:
	if not _tr_fn.is_valid():
		return
	_tr_t += dt
	_tr_fn.call(minf(_tr_t, _tr_len))
	if _tr_t >= _tr_len:
		_tr_end()


func _tr_end() -> void:
	var d := _tr_done
	_tr_fn = Callable()
	_tr_done = Callable()
	_tr_cancel = Callable()
	_tr_name = ""
	_drop_lifted()
	if d.is_valid():
		d.call()


## A transition cut short (a new screen): its words go, the screen stands where it is.
func _tr_stop() -> void:
	var c := _tr_cancel
	if _tr_fn.is_valid():
		_drop_lifted()  # (a lift made for a new transition, before it starts, stays)
	_tr_fn = Callable()
	_tr_done = Callable()
	_tr_cancel = Callable()
	_tr_name = ""
	if _root:
		_root.modulate = Color.WHITE
		_root.position = Vector2.ZERO
	if c.is_valid():
		c.call()


## Captures: put the transition playing at `t` seconds (it keeps going from there), and a pick's
## flood at `flood_t`.
func tr_seek(t: float) -> void:
	if _tr_fn.is_valid():
		_tr_t = t
		_tr_fn.call(minf(t, _tr_len))


func tr_playing() -> String:
	return _tr_name


## Lift the screen's words out of the root so they can leave while the next screen is built.
func _lift() -> Control:
	_drop_lifted()
	var c := Control.new()
	c.set_anchors_preset(Control.PRESET_FULL_RECT)
	c.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(c)
	move_child(c, _root.get_index())
	var fo := get_viewport().gui_get_focus_owner()
	if fo and _root.is_ancestor_of(fo):
		fo.release_focus()
	for ch in _root.get_children():
		if ch == _lk_live or ch == _lk_watch_live:
			continue
		ch.reparent(c)
	_quiet(c)
	_rows.clear()
	_lifted = c
	return c


func _quiet(n: Node) -> void:
	for ch in n.get_children():
		if ch is Control:
			(ch as Control).mouse_filter = Control.MOUSE_FILTER_IGNORE
		if ch is TitleRing:
			(ch as TitleRing).live = false
			for cn in (ch as TitleRing).hovered.get_connections():
				(ch as TitleRing).hovered.disconnect(cn["callable"])
		_quiet(ch)


func _drop_lifted() -> void:
	if _lifted and is_instance_valid(_lifted):
		_lifted.queue_free()
	_lifted = null


## Build into `c` instead of the root (the stagger moves whole groups).
func _group(at := Vector2.ZERO) -> Control:
	var c := Control.new()
	c.position = at
	c.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(c)
	return c


## The backdrop's look: blur radius, how much light is kept, grey, vignette.
func _look(radius: float, dim: float, desat: float, vig: float) -> void:
	_blur.set_shader_parameter("radius", radius)
	_blur.set_shader_parameter("dim", 0.0 if _covered else dim)
	_blur.set_shader_parameter("desat", desat)
	_blur.set_shader_parameter("vignette", vig)


## Levels: the ring's place (centre, outer, inner): right of the list, as big as fits.
func _lv_geo() -> Array:
	var vs := _vs()
	var ro := minf(vs.y * 0.4306, vs.x * 0.2422)
	return [Vector2(vs.x - 393.0 * ro / 310.0, vs.y * 0.5), ro, ro * 0.849]


## Pause: a huge glass cut off by the right edge (with co-op's panel, a little further right).
func _pz_geo() -> Array:
	var vs := _vs()
	var ro := minf(vs.y * 0.65, vs.x * 0.366)
	return [Vector2(vs.x * (0.86 if Coop.playing() else 0.81), vs.y * 0.5), ro, ro * 0.91]


## The flood screens have no ring of their own (owner 2026-11-26: "don't want to overuse the ring"): it
## waits off the right edge, where the title's ring goes as their colour floods in and comes back from as
## they drain.
func _fl_geo() -> Array:
	var vs := _vs()
	var ro := vs.y * 0.43
	return [Vector2(vs.x + ro * 1.3, vs.y * 0.5), ro, ro * 0.849]


## A title item's colour (its quarter of the title ring), by id.
func _fl_colour(id: String) -> Color:
	if not _fl_cols.has(id):
		for o in _title_options():
			_fl_cols[String(o["id"])] = TitleRing._col(int(o.get("band", 0)))
	return _fl_cols.get(id, Tuning.band_color(0))


## Open a flood screen in mode `m`. The one that's up again (a poll, a key, a hover) is rebuilt in place:
## its overlay and any transition stay.
func _fl_open(m: Mode) -> void:
	if mode == m and _fx.visible and _settings == null:
		_clear_root()
		Versus.watch_online = m == Mode.VERSUS
	else:
		_open(m)
	_gv_on = true


## A flood screen's overlay: the field in `col` (a new colour floods out of `from`), ink words on it.
func _fl_scene(col: Color, from := Vector2.INF) -> void:
	_retone = true
	_ink = true
	_ink_k = 1.0 if col.get_luminance() > 0.5 else 1.45
	_ring_scene(col, _fl_geo(), 0, 0, from if from != Vector2.INF else _vs() * Vector2(0.75, 0.5))
	_retone_tree.call_deferred()


## A flood screen's words coming in (at `t` s, before 0 hidden).
func _fl_enter(t: float) -> void:
	var k := BezelFx.oc(BezelFx.seg(t, 0.0, 0.45))
	_root.modulate.a = k
	_root.position.x = -33.0 * (1.0 - k)


## Light greys and whites (the dark screens' type and lines).
static func _whiteish(c: Color) -> bool:
	return c.s < 0.25 and c.v > 0.5


## A dark screen's white as ink on a flood screen's colour (as much ink as it had light).
func _tone(c: Color) -> Color:
	if not _retone or not _whiteish(c):
		return c
	var a := c.a * lerpf(0.55, 1.0, clampf(inverse_lerp(0.5, 1.0, c.v), 0.0, 1.0))
	return INK if a >= 0.99 else _inkc(a)


## ...and for type: a colour (a tag, an error) can vanish on the field, so it goes to ink.
func _tone_text(c: Color) -> Color:
	if _retone and not _whiteish(c) and c.s >= 0.25 and c.v > 0.35 and c.a > 0.3:
		return INK
	return _tone(c)


## Once a flood screen's built: its rects, outlines and boxes in ink; a dark screen's faint panels go
## (the field is the panel).
func _retone_tree() -> void:
	if _retone and _root:
		_retone_node(_root)


func _retone_node(n: Node) -> void:
	for ch in n.get_children():
		if ch is SubViewportContainer or ch is TextureRect:
			continue
		if ch is ColorRect and _whiteish((ch as ColorRect).color):
			var cr := ch as ColorRect
			if cr.color.a < 0.12 and cr.size.x > 120.0 and cr.size.y > 60.0:
				cr.visible = false
			else:
				cr.color = _tone(cr.color)
		elif ch is ReferenceRect and _whiteish((ch as ReferenceRect).border_color):
			(ch as ReferenceRect).border_color = _tone((ch as ReferenceRect).border_color)
		elif ch is LineEdit:
			_ink_edit(ch as LineEdit)
		_retone_node(ch)


## A text box in ink on the colour (the seed box's look).
func _ink_edit(e: LineEdit) -> void:
	if e.has_meta("inked"):
		return
	e.set_meta("inked", true)
	e.add_theme_color_override("font_color", INK)
	e.add_theme_color_override("font_placeholder_color", _inkc(0.5))
	e.add_theme_color_override("caret_color", INK)
	e.add_theme_color_override("selection_color", _inkc(0.25))
	var sb := StyleBoxFlat.new()
	sb.bg_color = _inkc(0.06)
	sb.border_color = _inkc(0.4)
	sb.border_width_bottom = 1
	sb.content_margin_left = 6
	sb.content_margin_right = 6
	e.add_theme_stylebox_override("normal", sb)
	var sf := sb.duplicate() as StyleBoxFlat
	sf.border_color = INK
	sf.border_width_bottom = 2
	e.add_theme_stylebox_override("focus", sf)


## A flood screen's head, as Levels': its name and the way back on one line, then its tabs ([id, label],
## the one on underlined; a click calls `pick` with the id). Returns the tabs' right end.
func _fl_head(title: String, back: String, tabs: Array, cur: String, pick: Callable) -> float:
	var hl := _lab(title, Fonts.ui(600), 12, INK, Vector2(43, 34))
	_lab("·  " + back, Fonts.ui(400), 12, _inkc(0.65), Vector2(43 + hl.get_minimum_size().x + 6, 34))
	var tx := 43.0
	for tb in tabs:
		var on: bool = tb[0] == cur
		var tl := _lab(String(tb[1]), Fonts.ui(600 if on else 500), 13, INK if on else _inkc(0.55), Vector2(tx, 60))
		if on:
			var u := Panel.new()
			var sb := StyleBoxFlat.new()
			sb.bg_color = INK
			u.add_theme_stylebox_override("panel", sb)
			u.position = Vector2(tx, 81)
			u.size = Vector2(tl.get_minimum_size().x, 2)
			u.mouse_filter = Control.MOUSE_FILTER_IGNORE
			_root.add_child(u)
		var hit := Control.new()
		hit.position = Vector2(tx - 6, 54)
		hit.size = Vector2(tl.get_minimum_size().x + 12, 32)
		hit.mouse_filter = Control.MOUSE_FILTER_STOP
		hit.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
		var tid: String = tb[0]
		hit.gui_input.connect(func(e):
			if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
				get_viewport().set_input_as_handled()
				pick.call(tid))
		_root.add_child(hit)
		tx += tl.get_minimum_size().x + 18.0
	return tx


## A plate in ink (a box, a bar, a dot): Panels, which the retone leaves alone.
func _ink_plate(pos: Vector2, sz: Vector2, col := INK, radius := 3, border := Color(0, 0, 0, 0)) -> Panel:
	var p := Panel.new()
	var sb := StyleBoxFlat.new()
	sb.bg_color = col
	sb.set_corner_radius_all(radius)
	if border.a > 0.0:
		sb.border_color = border
		sb.set_border_width_all(1)
	p.add_theme_stylebox_override("panel", sb)
	p.position = pos
	p.size = sz
	p.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(p)
	return p


## A label kept as given (white on an ink plate, a tier's colour): not mapped to ink.
func _lab_raw(text: String, font: Font, size: int, color: Color, pos: Vector2, ax := 0.0) -> Label:
	var rt := _retone
	_retone = false
	var l := _lab(text, font, size, color, pos, ax)
	_retone = rt
	return l


## A small chip: `col` dot and the words in white on an ink plate (a tier, a state). Returns its width.
func _tag_plate(text: String, col: Color, at: Vector2, right := false) -> float:
	var l := _lab_raw(text, Fonts.mono(600), 9, Color.WHITE, Vector2.ZERO)
	var w := l.get_minimum_size().x + 24.0
	var pos := at - Vector2(w if right else 0.0, 0)
	var plate := _ink_plate(pos, Vector2(w, 17), INK, 3)
	_root.move_child(plate, l.get_index())
	var dot := _ink_plate(pos + Vector2(7, 5), Vector2(7, 7), col, 4)
	_root.move_child(dot, l.get_index())
	l.position = pos + Vector2(18, 2)
	return w


## A big row for a flood screen's actions, as the pause's: the picked one bigger and bold (no dot,
## owner 2026-11-30), its note under it. In a group at (x, y), `step` tall.
func _big_row(text: String, act: Callable, x: float, y: float, step: float, sub := "") -> Label:
	var base := _root
	var rc := _group(Vector2(0, y))
	_root = rc
	var fs := int(round(step * 0.42))
	var fs_on := int(round(step * 0.6))
	var l := _lab(text, Fonts.ui(500), fs, _inkc(0.5), Vector2(x, 0))
	l.mouse_filter = Control.MOUSE_FILTER_STOP
	l.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	var dot := _ink_plate(Vector2(x - 21, step * 0.5 - 5.0), Vector2(10, 10), INK, 5)
	dot.visible = false  # (no dot by the picked row: owner 2026-11-30, "i dont like that dot beside the hovered menu item"; bold and big says it)
	var r := {"node": l, "act": act, "dash": dot, "horiz": false, "x": x, "big": true, "fs": fs, "fs_on": fs_on, "col": _inkc(0.5), "step": step}
	if sub != "":
		var sl := _lab(sub, Fonts.ui(500), 12, _inkc(0.7), Vector2(x + 1, step * 0.5 + fs_on * 0.62))
		r["sub"] = sl
	l.gui_input.connect(_row_hit.bind(_rows.size()))
	_rows.append(r)
	_root = base
	return l


## A distance or time board in ink: rank, name, the value; your row on an ink plate. `rows`: the
## API's top ({rank, name, value}), `me` your entry or null; returns the y under it.
func _fl_board(rows: Array, me: Variant, x: float, y: float, w: float, fmt: Callable, step := 26.0) -> float:
	var mine_name := Boards.full_name()
	var shown := false
	var line := func(rank: int, nm: String, v: String, mine: bool, ry: float) -> void:
		if mine:
			_ink_plate(Vector2(x - 8, ry - 4), Vector2(w + 16, step - 2), INK, 3)
			_lab_raw("%d" % rank, Fonts.mono(500), 12, Color(1, 1, 1, 0.7), Vector2(x, ry))
			_lab_raw("You", Fonts.ui(700), 14, Color.WHITE, Vector2(x + 34, ry - 2))
			_lab_raw(v, Fonts.mono(500), 12, Color.WHITE, Vector2(x + w, ry), 1.0)
		else:
			_lab("%d" % rank, Fonts.mono(500), 12, _inkc(0.55), Vector2(x, ry))
			_lab(nm, Fonts.ui(500), 14, INK, Vector2(x + 34, ry - 2))
			_lab(v, Fonts.mono(500), 12, _inkc(0.8), Vector2(x + w, ry), 1.0)
	for i in rows.size():
		var e: Dictionary = rows[i]
		var mine := String(e.get("name", "")) == mine_name
		shown = shown or mine
		line.call(int(e.get("rank", i + 1)), String(e.get("name", "")).get_slice("#", 0), String(fmt.call(e)), mine, y + i * step)
	y += rows.size() * step
	if me is Dictionary and not shown and not rows.is_empty():
		line.call(int(me["rank"]), "You", String(fmt.call(me)), true, y + 6)
		y += step + 6
	return y


## A place's colour on Levels: stable, the same every time (Random city still teal, Back to back
## violet, Endless red, the routes by their place in the list, cities by their seed's hash).
func _lv_colour(r: Dictionary) -> Color:
	if r.is_empty():
		return Tuning.band_color(0)
	var p := String(r["path"])
	var b := 0
	if p == RANDOM_CITY or p.contains("gauntlet"):
		b = 0
	elif p == B2B_SET:
		b = 2
	elif p == EndlessMenu.ROW:
		b = 3
	elif bool(r.get("saved", false)) or p.contains("/city_"):
		b = absi(p.hash()) % 4
	else:
		var i := _menu_routes.map(func(m): return String(m["path"])).find(p)
		b = (maxi(i, 0) + 1) % 4
	return Tuning.band_color(b)


## The colour behind a run's words: 45% ink reads on all four bands.
func _inkc(a: float) -> Color:
	return Color(INK, minf(a * _ink_k, 1.0))


var _ink_k := 1.0  ## dark fields (Rush, Redline) lift the quiet ink so it still reads


## Title -> Levels (mockup flood_anim): the picked item's colour floods out of the title bezel's centre
## and covers the screen; the bezel moves and shrinks into Levels' place and turns ink; the title's
## words slide off; the Levels rows come in from the left one after another. If the place picked
## on Levels has another colour, it floods out of the ring as it lands.
func _title_to_levels() -> void:
	_title_flood(_open_routes.bind(Mode.TITLE))


## Title -> a ring screen (Levels, and the flood family: Daily, Co-op, 1v1, Locker, Settings): `build`
## opens the screen (its ring scene sets _rg and _rc); the picked item's colour floods out of the title
## bezel, the bezel moves to the screen's ring and turns ink, the title's words slide off and the
## screen's come in. If the screen's colour isn't the item's, it floods out of the ring as it lands.
func _title_flood(build: Callable) -> void:
	if _dial == null or not is_instance_valid(_dial):
		build.call()
		return
	var b := _dial._bezel()
	var tc: Vector2 = b[0]
	var t_out: float = b[1]
	var t_in: float = b[2]
	var segs := _dial.seg_colours()
	var start := _dial.seg_start()
	var col := TitleRing._col(int(_dial.options[_dial.sel].get("band", 0)))
	var dial := _dial
	_tr_stop()
	var old := _lift()
	dial.bezel_a = 0.0
	_quiet_build = true
	build.call()
	_quiet_build = false
	if mode == Mode.TITLE and _settings == null:
		return  # (nothing opened: the title's still up)
	_fx.land_flood()
	var g: Array = _rg
	var levels := mode == Mode.ROUTES
	_fx.visible = true
	_fx.field = Color(0, 0, 0, 0)
	_fx.segs = segs
	_fx.seg_start = start
	_fx.flood_col = col
	_fx.flood_c = tc
	_play("title_in", 1.25, func(t: float):
		var f := BezelFx.io(BezelFx.seg(t, 0.0, 0.9))
		_fx.centre = tc.lerp(g[0], f)
		_fx.r_out = lerpf(t_out, g[1], f)
		_fx.r_in = lerpf(t_in, g[2], f)
		_fx.seg_mix = 1.0 - BezelFx.seg(t, 0.15, 0.45)
		_fx.field = col if f >= 1.0 else Color(0, 0, 0, 0)
		_fx.flood_r = 0.0 if f >= 1.0 else lerpf(t_in, _fx.cover_r(tc), f)  # (out of the ring)
		var m := BezelFx.seg(t, 0.6, 0.4)
		_fx.ticks_a = m
		_fx.notch_a = m
		_fx.accent = Color(_rc, m)
		_look(lerpf(7.0, 0.0, f), lerpf(0.36, 0.86, f), lerpf(0.55, 0.12, f), lerpf(0.75, 0.0, f))
		if is_instance_valid(old):
			var o := BezelFx.io(BezelFx.seg(t, 0.0, 0.32))
			old.modulate.a = 1.0 - o
			old.position.x = -60.0 * o
		if levels:
			_lv_enter(t - 0.5)
		else:
			_fl_enter(t - 0.5)
		_fx.apply(), func():
			_fx.land_flood()
			_fx.field = col
			_fx.flood_r = 0.0
			_fx.seg_mix = 0.0
			if not col.is_equal_approx(_rc):
				_fx.flood(_rc, _rg[0]))


## The Levels words coming in (at `t` s, before 0 hidden): the rows from the left one after another,
## the rest fading up.
func _lv_enter(t: float) -> void:
	for i in _lv_rows.size():
		var rc: Control = _lv_rows[i]
		if not is_instance_valid(rc):
			continue
		var k := BezelFx.oc(BezelFx.seg(t, i * 0.055, 0.45))
		rc.modulate.a = k
		rc.position.x = -33.0 * (1.0 - k)
	if _lv_rest and is_instance_valid(_lv_rest):
		_lv_rest.modulate.a = BezelFx.seg(t, 0.2, 0.4)


## Levels -> title, the reverse: the colour drains back into the ring as it goes home and takes the
## title's colours again; the title's words slide back in.
func _levels_to_title() -> void:
	if not _fx.visible or instant:
		open_title()
		return
	var g := [_fx.centre, _fx.r_out, _fx.r_in]  # (where the ring is: Levels', or a flood screen's)
	if _gv_rect.has_area():
		_gv_clear()  # (a flood screen's plate goes with its words, not after)
	var col: Color = _fx.flood_col if _fx.flooding() else _fx.field
	_fx.land_flood()
	_tr_stop()
	var old := _lift()
	open_title()
	if _dial == null:
		return
	var dial := _dial
	dial.bezel_a = 0.0
	dial.no_intro()
	var b := dial._bezel()
	var tc: Vector2 = b[0]
	var dim_to: float = _blur.get_shader_parameter("dim")
	_fx.visible = true
	_fx.segs = dial.seg_colours()
	_fx.seg_start = dial.seg_start()
	_fx.ring_col = INK
	_fx.glass = Color(0, 0, 0, 0)
	_fx.field = Color(0, 0, 0, 0)
	_fx.flood_col = col
	var cr := _fx.cover_r(g[0])
	_play("title_back", 0.95, func(t: float):
		var f := BezelFx.io(BezelFx.seg(t, 0.0, 0.8))
		var c: Vector2 = g[0].lerp(tc, f)
		_fx.centre = c
		_fx.r_out = lerpf(g[1], b[1], f)
		_fx.r_in = lerpf(g[2], b[2], f)
		_fx.seg_mix = BezelFx.seg(t, 0.3, 0.45)
		_fx.flood_c = c
		var fd := BezelFx.io(BezelFx.seg(t, 0.0, 0.7))
		_fx.flood_r = lerpf(cr, _fx.r_in * 0.97, fd) if fd < 1.0 else 0.0
		var m := 1.0 - BezelFx.seg(t, 0.0, 0.3)
		_fx.ticks_a = m
		_fx.notch_a = m
		_fx.accent = Color(col, m)
		_look(lerpf(0.0, 7.0, f), lerpf(0.86, dim_to, f), lerpf(0.12, 0.55, f), lerpf(0.0, 0.75, f))
		if is_instance_valid(old):
			var o := BezelFx.io(BezelFx.seg(t, 0.0, 0.3))
			old.modulate.a = 1.0 - o
			old.position.x = -50.0 * o
		var w := BezelFx.oc(BezelFx.seg(t, 0.45, 0.4))
		_root.modulate.a = w
		if is_instance_valid(dial):
			dial.list_off = -40.0 * (1.0 - w)
		_fx.apply(), func():
			_fx.visible = false
			if is_instance_valid(dial):
				dial.bezel_a = 1.0
				dial.list_off = 0.0
			_look(7.0, dim_to, 0.55, 0.75), func():
			if is_instance_valid(dial):
				dial.bezel_a = 1.0
				dial.list_off = 0.0)


## Run pressed (mockup t_dive): the Levels words slide out to the left, the ring goes to the
## screen's centre; then the run loads (or restarts) and BezelDive opens the glass onto it.
func _dive_out(i: int) -> void:
	_diving = true
	var g := _lv_geo()
	var c := _vs() * 0.5
	var col := _lv_col
	_fx.land_flood()
	_play("dive", 0.42, func(t: float):
		var k := BezelFx.io(t / 0.42)
		_root.position.x = -93.0 * k
		_root.modulate.a = 1.0 - k
		_gv_a = 1.0 - k
		_fx.centre = g[0].lerp(c, k)
		_fx.ticks_a = 1.0 - k
		_fx.notch_a = 1.0 - k
		_fx.apply(), func():
			_diving = false
			_root.modulate.a = 0.0
			_dive_next = {"col": col, "r_out": g[1], "ratio": g[2] / g[1]}
			_start_route_now(i)
			if not _dive_next.is_empty():
				# (nothing went: Levels comes back as it was)
				_dive_next = {}
				_root.modulate = Color.WHITE
				_root.position = Vector2.ZERO
				_gv_a = 1.0
				if mode == Mode.ROUTES:
					_build_routes(), func():
			_diving = false)


## Hand the dive to its own layer (it outlasts the scene change); `loads`: a new scene comes first.
func _dive_hand(title: String, loads: bool) -> void:
	if _dive_next.is_empty():
		return
	var d := _dive_next
	_dive_next = {}
	BezelDive.begin(get_tree(), d["col"], title, float(d["r_out"]), float(d["ratio"]), loads)


## What the Levels glass shows for the pick: a city's model (start and goal marked), Random city's
## cities one after another (unmarked), or nothing over the world (routes, Back to back, Endless).
func _gv_set(path: String, col: Color) -> void:
	# (every row has a model now, owner 2026-11-26 "the images in the ring arent right": Random city and
	# Endless turn through whole cities; Back to back through its set's cities (a new set: random ones);
	# routes are drawn from their scenes)
	if path == RANDOM_CITY or path == EndlessMenu.ROW or path == B2B_SET:
		var key := path + ("#%d" % _b2b_pick if path == B2B_SET else "")
		if _gv_path != RANDOM_CITY or _gv_cycle_key != key:
			_gv_path = RANDOM_CITY
			_gv_cycle_key = key
			_gv_cycle = []
			_gv_cycle_marks = false
			if path == B2B_SET and _b2b_pick >= 0 and _b2b_pick < BackToBack.sets().size():
				_gv_cycle = (BackToBack.sets()[_b2b_pick].get("cities", []) as Array).filter(func(c): return CityModel.can_draw(String(c)))
				_gv_cycle_marks = true
			_gv_cycle_col = col
			_gv_random()
		return
	if CityModel.can_draw(path):
		if _gv_path != path:
			_gv_path = path
			_gv_want = {"path": path, "col": col, "marks": true}
		return
	_gv_path = ""
	_gv_want = {}


## Random city turns through a few cities picked once (each model is made once and kept: a model
## costs ~80 ms to read and project, more on the web build, which has no threads).
static var _gv_rand_set: Array = []
var _gv_rand_i := 0


var _gv_cycle_key := ""
var _gv_cycle: Array = []      ## the cities this row turns through (empty: the random few)
var _gv_cycle_marks := false
var _gv_cycle_col := Color.WHITE


func _gv_random() -> void:
	_gv_rand_t = 0.0
	if not _gv_cycle.is_empty():
		_gv_rand_i = (_gv_rand_i + 1) % _gv_cycle.size()
		_gv_want = {"path": _gv_cycle[_gv_rand_i], "col": _gv_cycle_col, "marks": _gv_cycle_marks}
		return
	if _gv_rand_set.is_empty():
		for _i in 24:
			if _city_pool.is_empty() or _gv_rand_set.size() >= 4:
				break
			var p := String(_city_pool[randi() % _city_pool.size()]["path"])
			if CityModel.can_draw(p) and CityModel.file_for(p) != "" and not _gv_rand_set.has(p):  # (the pack's: no downloads for a turntable)
				_gv_rand_set.append(p)
	if _gv_rand_set.is_empty():
		return
	_gv_rand_i = (_gv_rand_i + 1) % _gv_rand_set.size()
	_gv_want = {"path": _gv_rand_set[_gv_rand_i], "col": Color.WHITE, "marks": false}


func _gv_clear() -> void:
	_gv_path = ""
	_gv_want = {}
	if _gview:
		for c in _gview.get_children():
			c.queue_free()


func _gv_tick(dt: float) -> void:
	if _gview == null:
		return
	var show := (mode == Mode.ROUTES or _gv_on) and _fx.visible and _gv_path != "" and _settings == null
	if not _fx.visible:
		_gv_clear()
		return
	_gview.modulate.a = _gv_a
	if show and not _gv_want.is_empty():
		var e := CityModel.texture(get_tree(), String(_gv_want["path"]), _gv_want["col"], bool(_gv_want["marks"]))
		if not e.is_empty() and Time.get_ticks_msec() - int(e["at"]) > 20:  # (its viewport has drawn it)
			var tr := TextureRect.new()
			tr.texture = e["tex"]
			tr.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
			tr.stretch_mode = TextureRect.STRETCH_SCALE
			tr.mouse_filter = Control.MOUSE_FILTER_IGNORE
			tr.material = _gv_mask()
			tr.modulate.a = 0.0
			tr.set_meta("path", String(_gv_want["path"]))
			tr.set_meta("rand", _gv_path == RANDOM_CITY)
			_gview.add_child(tr)
			_gv_want = {}
	if show and _gv_path == RANDOM_CITY and _gv_want.is_empty():
		_gv_rand_t += dt
		if _gv_rand_t >= GV_TURN:
			_gv_random()
	var kids := _gview.get_children().filter(func(c): return not c.is_queued_for_deletion())
	var r := _fx.r_in + 1.0
	for i in kids.size():
		var tr: TextureRect = kids[i]
		tr.position = _fx.centre - Vector2(r, r)
		tr.size = Vector2(r, r) * 2.0
		if _gv_rect.has_area():
			# (a plate: the model cropped to the frame, square edges)
			tr.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
			tr.position = _gv_rect.position
			tr.size = _gv_rect.size
			(tr.material as ShaderMaterial).set_shader_parameter("rnd", 0.0)
		else:
			tr.stretch_mode = TextureRect.STRETCH_SCALE
			(tr.material as ShaderMaterial).set_shader_parameter("rnd", 1.0)
		# (the glass's coloured edge, over the model)
		var mt := tr.material as ShaderMaterial
		mt.set_shader_parameter("edge_col", _fx.accent)
		mt.set_shader_parameter("edge_r", (_fx.r_in - 4.0) / r)
		mt.set_shader_parameter("edge_w", 1.25 / r)
		var newest := i == kids.size() - 1
		var fits := bool(tr.get_meta("rand")) if _gv_path == RANDOM_CITY else String(tr.get_meta("path")) == _gv_path
		if not fits:
			newest = false  # (another place's model: it goes)
		if show and newest:
			tr.modulate.a = minf(tr.modulate.a + dt / (0.6 if _gv_path == RANDOM_CITY else 0.12), 1.0)
		elif not show or not fits:
			tr.modulate.a = maxf(tr.modulate.a - dt / 0.25, 0.0)
		if show and newest and tr.modulate.a >= 1.0:
			for j in i:
				kids[j].queue_free()
		if tr.modulate.a <= 0.0 and not (show and newest):
			tr.queue_free()


static var _gv_shader: Shader


## The glass's round edge for the model (anti-aliased), with the glass's coloured line over it.
static func _gv_mask() -> ShaderMaterial:
	if _gv_shader == null:
		_gv_shader = Shader.new()
		_gv_shader.code = "shader_type canvas_item;\nuniform vec4 edge_col = vec4(0.0);\nuniform float edge_r = 0.97;\nuniform float edge_w = 0.005;\nuniform float rnd = 1.0;\nvoid fragment() {\n\tvec4 c = texture(TEXTURE, UV);\n\tfloat d = length(UV - vec2(0.5)) * 2.0;\n\tfloat aa = max(fwidth(d), 0.002);\n\tfloat e = (1.0 - smoothstep(edge_w, edge_w + aa, abs(d - edge_r))) * edge_col.a * rnd;\n\tc.rgb = mix(c.rgb, edge_col.rgb, e);\n\tc.a *= mix(1.0, 1.0 - smoothstep(1.0 - aa, 1.0, d), rnd);\n\tCOLOR = c * COLOR;\n}\n"
	var m := ShaderMaterial.new()
	m.shader = _gv_shader
	return m


func _exit_tree() -> void:
	CityModel.drain()  # (a model still being read when the level or the game goes)
