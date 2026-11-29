extends Node
## Knockout (owner 2026-11-24, approved): a co-op lobby option. Rounds of races, each in a random
## city (or the host's pick), each after the first with a random twist if the lobby wants them
## (scripts/modes/mutators.gd). After each race the last one in is out and watches the rest (Coop's
## chase camera); the last one standing wins; the host can play again.
##
## The host decides everything and says so over the players' own links (Coop's event channel): a
## full snapshot of the game each time it changes (round, city, twist, stage, who's in, who's out,
## the last round's places). Everyone else only draws what it says, and only takes it from the one
## running the game. If that player leaves, the next in the snapshot's join order runs it from the
## same snapshot (everyone holds it, so it carries on where it was). Anyone else leaving mid-round
## is out for that round; one left standing wins at once. Someone joining mid-game watches.
##
## A child of the Coop autoload (scripts/net/coop.gd makes it); Coop calls in at a few places
## (events, links opening and dropping, the race's order and end, watching, the panel).

const Mutators := preload("res://scripts/modes/mutators.gd")

## The twists a round can roll: the ones the route bot (which doesn't know about them) still finishes
## cities with (tests/capture_twists.gd). Low gravity, Ice and No wall-runs stay Solo picks until they
## are proven: a round nobody can finish is four dead minutes for everyone.
const ROLL := ["double", "blackout", "tiny"]

## Stages of a round: loading (everyone into the round's city; each says ready), racing (Coop's race:
## 3-2-1 and go), card (the round's places and who's out), won (the winner, Play again).
const Challenges := preload("res://scripts/modes/challenges.gd")

var card_s := 6.0  ## the standings card's time on screen
var ready_s := 20.0  ## the longest the host waits for everyone to load a round
var cap_s := 240.0  ## a round with nobody in by then ends anyway (the furthest along go on)
var grace_s := 1.0  ## once all but one are in, this long for a close finish's word to arrive
var _due := 0

var coop: Node  ## the Coop autoload
var cfg := {"mode": "free", "twists": false}  ## the lobby's choice (the host's; sent to the others)
var st := {}  ## the game's snapshot: {n, stage, path, twist, alive, out: [[name, round, why]], order, host, result, winner}
var fixed_path := ""  ## the lobby's own pick of level ("" a random city each round), as Start was pressed
var _ready_from := {}  ## (the host) lower names ready for this round
var _sent_ready := -1  ## the round we last said ready for (to whom: st.host)
var _sent_to := ""
var _stage_t := 0  ## ms the stage began (on this machine)
var _ui: CanvasLayer
var _draw: Control
var _buttons: Control


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	_ui = CanvasLayer.new()
	_ui.layer = 40
	add_child(_ui)
	_draw = Control.new()
	_draw.set_anchors_preset(Control.PRESET_FULL_RECT)
	_draw.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_ui.add_child(_draw)
	_draw.draw.connect(_paint)
	_buttons = Control.new()
	_buttons.set_anchors_preset(Control.PRESET_FULL_RECT)
	_buttons.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_ui.add_child(_buttons)
	Mutators.coop_twist = twist


# ---- what Coop and the menus ask ---------------------------------------------------------------

func me() -> String:
	return Boards.full_name()


func _lo(n: String) -> String:
	return n.to_lower()


## A Knockout game is on (in a co-op session that's playing).
func active() -> bool:
	return not st.is_empty() and coop.playing()


func knockout_picked() -> bool:
	return String(cfg.get("mode", "free")) == "knockout"


func stage() -> String:
	return String(st.get("stage", "")) if active() else ""


func alive() -> Array:
	return st.get("alive", [])


func is_alive(n: String) -> bool:
	return alive().any(func(a): return _lo(String(a)) == _lo(n))


func me_out() -> bool:
	return active() and not is_alive(me())


## Who runs the game: the snapshot's host (else the session's).
func boss() -> String:
	return String(st.get("host", coop.session.get("host", "")))


func am_boss() -> bool:
	return _lo(boss()) == _lo(me())


func is_boss(n: String) -> bool:
	return _lo(n) == _lo(boss())


## The round's twist (Mutators.for_level asks, in co-op): "" between games and in round 1.
func twist() -> String:
	return String(st.get("twist", "")) if active() else ""


## In this race (Coop's places and its end): someone still in.
func racing_name(lower: String) -> bool:
	return not active() or is_alive(lower)


## The race panel's heading: "KNOCKOUT · ROUND 2 · 4 LEFT · 0:12.40".
func heading(clock: String) -> String:
	return "KNOCKOUT · ROUND %d · %d LEFT · %s" % [int(st.get("n", 1)), alive().size(), clock]


## The line under the 3-2-1.
func countdown_line() -> String:
	var tw := twist()
	var line := "Round %d" % int(st.get("n", 1)) + ("" if tw == "" else " · " + Mutators.label(tw))
	return line + (" · you're out, watching" if me_out() else "")


func set_cfg(mode: String, twists: bool) -> void:
	cfg = {"mode": "knockout" if mode == "knockout" else "free", "twists": twists}
	if coop.is_host():
		for p in coop.connected():
			coop._send_to(p, 1, {"t": "ko_cfg", "mode": cfg["mode"], "twists": twists})
	coop.changed.emit()


# ---- the host's game ---------------------------------------------------------------------------

## Everyone's names, oldest in first (the session's member list; anyone connected it doesn't have yet).
func _names() -> Array:
	var out := []
	var members: Array = coop.session.get("members", [])
	var ms := members.duplicate()
	ms.sort_custom(func(a, b): return float(a.get("at", 0.0)) < float(b.get("at", 0.0)))
	for m in ms:
		var n := String(m.get("name", ""))
		if n != "" and (_lo(n) == _lo(me()) or coop.peers.has(_lo(n))):
			out.append(n)
	if not out.any(func(x): return _lo(x) == _lo(me())):
		out.push_front(me())
	for p in coop.connected():
		if not out.any(func(x): return _lo(x) == _lo(p.name)):
			out.append(p.name)
	return out


func _here() -> Array:
	var h := [_lo(me())]
	for p in coop.connected():
		h.append(_lo(p.name))
	return h


## The lobby's Start (or Play again): a new game with everyone connected, round 1 in `path`.
func new_game(path: String) -> void:
	if not coop.is_host() and not am_boss():
		return
	var names: Array = _names().filter(func(n): return _here().has(_lo(n)))
	if names.size() < 2:
		coop._toast = "Knockout needs at least two of you connected"
		coop._toast_t = 3.0
		return
	st = {"n": 0, "stage": "", "path": path, "twist": "", "alive": names, "out": [], "order": names.duplicate(), "host": me(),
		"result": {}, "winner": "", "players": names.size(), "fixed": fixed_path}
	_next_round(path)


func _next_round(path := "") -> void:
	var n := int(st.get("n", 0)) + 1
	if path == "":
		path = _round_city()
	var tw := ""
	if false and bool(cfg.get("twists", false)) and n > 1:  # (owner 2026-11-24: no twist option; twists are easter-egg cities, Mutators.egg)
		var pool: Array = ROLL.filter(func(id): return id != String(st.get("twist", "")) and Mutators.allowed(id, path))
		tw = pool.pick_random() if not pool.is_empty() else ""
	st["n"] = n
	st["path"] = path
	st["twist"] = tw
	st["result"] = {}
	_set_stage("loading")
	_ready_from = {}
	_broadcast()
	if not coop._local and path != String(coop.session.get("level", "")):
		coop._post({"op": "coop_level", "id": coop.code(), "level": path}, func(_c: int, _o: Dictionary): pass)
	_enter_round()


## The round's city: the lobby's pick, or a random one (of the lobby's style), not last round's.
func _round_city() -> String:
	var fixed := String(st.get("fixed", fixed_path))
	if fixed != "" and coop._level_ok(fixed):
		return fixed  # (the host picked a place: every round there)
	var lvl: String = String(coop.session.get("level", ""))
	var menu = coop.level.menu if is_instance_valid(coop.level) else null
	if menu and menu.has_method("_pick_city"):
		var keep = menu.get("_city_style")
		menu.set("_city_style", String(coop.session.get("style", "")))
		var pick: String = String(menu.call("_pick_city"))
		menu.set("_city_style", keep)
		if pick != "":
			return pick
	return String(st.get("path", lvl))


func _set_stage(s: String) -> void:
	if s == "won" and _lo(String(st.get("winner", ""))) == _lo(me()) and me() != "":
		Challenges.note("knockout", {"id": "%s:%s" % [Challenges.today(), _lo(String(st.get("host", "")))]})  # (weekly challenges)
	st["stage"] = s
	_stage_t = Time.get_ticks_msec()
	_sync_buttons()
	coop.changed.emit()


func _broadcast() -> void:
	for p in coop.connected():
		coop._send_to(p, 1, {"t": "ko", "st": st})


## Into this round: its city (loading it if it's a new one) or a fresh start in the same one.
func _enter_round() -> void:
	coop.race = {}
	coop.end_spectate()
	var path: String = String(st.get("path", ""))
	var lv: Node = coop.level
	if is_instance_valid(lv) and lv.route_path() == path:
		lv.player.manual = false
		lv.restart()  # (the round's twist goes on)
	elif not is_instance_valid(lv) and String(coop.session.get("level", "")) == path:
		pass  # (already on its way in: the lobby's Start is loading it)
	elif coop._level_ok(path):
		coop._switch_to(path)
	_sent_ready = -1


func _process(_dt: float) -> void:
	_draw.queue_redraw()
	var hide := active() and stage() in ["card", "won"]
	if hide != _hud_held:
		_hud_hold(hide)
	if not active():
		if _buttons.get_child_count() > 0:
			_sync_buttons()
		return
	var now := Time.get_ticks_msec()
	var s := stage()
	var lv: Node = coop.level
	var here: bool = is_instance_valid(lv) and lv.route_path() == String(st.get("path", ""))
	# everyone: say we're in this round's city
	if s == "loading" and here and (_sent_ready != int(st["n"]) or _sent_to != boss()):
		_sent_ready = int(st["n"])
		_sent_to = boss()
		if am_boss():
			_ready_from[_lo(me())] = true
		else:
			var b = coop.peers.get(_lo(boss()))
			if b and b.state == "open":
				coop._send_to(b, 1, {"t": "ko_ready", "n": int(st["n"])})
	if not am_boss():
		return
	match s:
		"loading":
			var all_in: bool = _here().all(func(k): return _ready_from.has(k))
			if here and (all_in or now - _stage_t > ready_s * 1000.0):
				_set_stage("racing")
				_broadcast()
				coop.start_race(true)
		"racing":
			_judge(now)
		"card":
			if now - _stage_t > card_s * 1000.0:
				if alive().size() <= 1:
					_win()
				else:
					_next_round()


## The host, while racing: everyone in but one, or the round's run out of time: the last one's out.
func _judge(now: int) -> void:
	var still: Array = alive().filter(func(n): return _here().has(_lo(n)))
	if still.size() <= 1:
		_win()
		return
	if coop.race.is_empty() or not bool(coop.race.get("went", false)):
		if coop.race.is_empty() and now - _stage_t > 3000:
			coop.start_race(true)  # (the race never started here: start it again)
		return
	var fins: Dictionary = coop.race.get("fins", {})
	var done: int = still.filter(func(n): return fins.has(_lo(n))).size()
	var timed_out: bool = now - int(coop.race.get("go", now)) > cap_s * 1000.0
	if done < still.size() - 1 and not timed_out:
		_due = 0
		return
	# (a beat for a close last finish to arrive: everyone's clock is their own, the word travels)
	if _due == 0:
		_due = now + int(grace_s * 1000.0)
	if now < _due:
		return
	_due = 0
	var order: Array = _places(still)
	var out_name := String(order[-1][0])
	_result(order, out_name, "last")


## Places among `names`: finishers by time, then the rest by how far along they are.
func _places(names: Array) -> Array:
	var fins: Dictionary = coop.race.get("fins", {})
	var by := {}
	for k in coop._race_order():
		by[k] = by.size()
	var goal := _goal()
	var rows := []
	for n in names:
		var k := _lo(n)
		var tk: int = int(fins[k][1]) if fins.has(k) else -1
		var far: float = float(by.get(k, 99))
		if tk < 0 and coop._race_ref.size() < 2 and goal != Vector3.INF:
			far = 1000.0 + _where(k).distance_to(goal)  # (no line to measure along: nearer the goal is further on)
		rows.append([n, tk, far])
	rows.sort_custom(func(a, b):
		if (a[1] >= 0) != (b[1] >= 0):
			return a[1] >= 0
		if a[1] >= 0:
			return a[1] < b[1]
		return a[2] < b[2])
	return rows.map(func(r): return [r[0], r[1]])


func _goal() -> Vector3:
	var lv: Node = coop.level
	if not is_instance_valid(lv):
		return Vector3.INF
	for t in lv.triggers:
		if t.kind == "goal":
			return t.global_position
	return Vector3.INF


func _where(lower: String) -> Vector3:
	if lower == _lo(me()) and is_instance_valid(coop.level):
		return coop.level.player.global_position
	var p = coop.peers.get(lower)
	return p.buf[-1][1] if p and not p.buf.is_empty() else Vector3(1e6, 1e6, 1e6)


## The host: `who` is out this round (`why`: last, left), the card goes up for everyone.
func _result(order: Array, who: String, why: String) -> void:
	st["alive"] = alive().filter(func(n): return _lo(n) != _lo(who))
	(st["out"] as Array).append([who, int(st["n"]), why])
	st["result"] = {"order": order, "out": who, "why": why}
	_to_card()
	_broadcast()


func _to_card() -> void:
	_set_stage("card")
	if not coop.race.is_empty():
		coop.race["over"] = Time.get_ticks_msec()
	coop.end_spectate()
	if is_instance_valid(coop.level):
		coop.level.player.manual = true
		coop.level.running = false


func _win() -> void:
	var a: Array = alive().filter(func(n): return _here().has(_lo(n)))
	st["winner"] = String(a[0]) if not a.is_empty() else (String(alive()[0]) if not alive().is_empty() else "")
	_to_card()
	_set_stage("won")
	_broadcast()
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE  # (the buttons want a pointer)


## The host's Play again: everyone here, a new game (round 1 in a fresh city, or the same pick).
func play_again() -> void:
	if not am_boss():
		return
	var path: String = _round_city()
	new_game(path)


## The host's Back to free run: the game's over for everyone.
func end_game() -> void:
	if not am_boss():
		return
	for p in coop.connected():
		coop._send_to(p, 1, {"t": "ko_end"})
	_end()


## The run's HUD out of the way under the standings card and the winner (ui review 2026-11-24: its timer,
## speed and key line showed through, the speed under the winner's footer).
var _hud_held := false
func _hud_hold(on: bool) -> void:
	_hud_held = on
	if is_instance_valid(coop.level) and is_instance_valid(coop.level.hud):
		coop.level.hud.hold("ko", on)


func _end() -> void:
	_hud_hold(false)
	st = {}
	coop.race = {}
	coop.end_spectate()
	_sync_buttons()
	if is_instance_valid(coop.level):
		coop.level.player.manual = false
		coop.level.restart()
		if not get_tree().paused:
			Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	coop.changed.emit()


# ---- what the others say -------------------------------------------------------------------------

## An event from a friend (Coop passes on every "ko..." event; in the lobby too).
func take(from: String, ev: Dictionary) -> void:
	match String(ev.get("t", "")):
		"ko_cfg":
			if _lo(from) == _lo(String(coop.session.get("host", ""))):
				cfg = {"mode": "knockout" if String(ev.get("mode", "")) == "knockout" else "free", "twists": bool(ev.get("twists", true))}
				coop.changed.emit()
		"ko_ready":
			if am_boss() and active() and int(ev.get("n", -1)) == int(st.get("n", 0)):
				_ready_from[_lo(from)] = true
		"ko_end":
			if active() and is_boss(from):
				_end()
		"ko":
			var s = ev.get("st")
			if not (s is Dictionary) or not _trusted(from, s):
				return
			_take_snapshot(from, s)


## A snapshot's sender has to be the one running the game (or, before one, the session's host),
## and what it names has to be ours: a level of the game, a known twist, names as lists.
func _trusted(from: String, s: Dictionary) -> bool:
	var boss_now: String = boss() if not st.is_empty() else String(coop.session.get("host", ""))
	if _lo(from) != _lo(boss_now) or _lo(String(s.get("host", ""))) != _lo(from):
		return false
	var path := String(s.get("path", ""))
	if not (coop._level_ok(path) or path == String(coop.session.get("level", ""))) or not Mutators.valid(String(s.get("twist", ""))):
		return false
	if not (s.get("alive") is Array and s.get("out") is Array and s.get("order") is Array):
		return false
	return String(s.get("stage", "")) in ["loading", "racing", "card", "won"] and int(s.get("n", 0)) >= 1


func _take_snapshot(_from: String, s: Dictionary) -> void:
	var was_n := int(st.get("n", 0))
	var was_stage := stage()
	var was_path := String(st.get("path", ""))
	var fresh := st.is_empty() or int(s.get("n", 0)) < was_n
	st = s.duplicate(true)
	if coop.phase == "lobby":
		coop._begin({"level": String(st["path"]), "started": true})  # (the game's begun: in, now)
		_enter_round()
		_set_stage(String(st["stage"]))
		return
	var s2 := String(st["stage"])
	if s2 == "loading" and (fresh or int(st["n"]) != was_n or was_stage != "loading" or String(st["path"]) != was_path):
		_enter_round()
	if s2 in ["card", "won"] and was_stage not in ["card", "won"]:
		_to_card()
	_set_stage(s2)
	if s2 == "won":
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


## A link opened (lobby or game): the host tells them the lobby's choice and, mid-game, where it's at.
func on_open(p) -> void:
	if coop.is_host() and st.is_empty():
		coop._send_to(p, 1, {"t": "ko_cfg", "mode": cfg["mode"], "twists": bool(cfg["twists"])})
	if active() and am_boss():
		coop._send_to(p, 1, {"t": "ko", "st": st})


## Someone dropped (left, went quiet, was removed).
func on_drop(n: String) -> void:
	if not active():
		return
	if is_boss(n):
		# (the one running it left: the next in the join order who's still here carries on from the snapshot)
		var next := ""
		for o in st.get("order", []):
			if next == "" and _here().has(_lo(String(o))):
				next = String(o)
		st["host"] = next
		_sent_ready = -1
		_sync_buttons()
		if am_boss():
			_ready_from = {}
			_stage_t = Time.get_ticks_msec()
	if not am_boss():
		return
	if is_alive(n) and stage() in ["loading", "racing"]:
		_result([[n, -1]], n, "left")
	elif is_alive(n):
		st["alive"] = alive().filter(func(a): return _lo(a) != _lo(n))
		(st["out"] as Array).append([n, int(st["n"]), "left"])
		_broadcast()
	else:
		_broadcast()
	if alive().filter(func(a): return _here().has(_lo(a))).size() <= 1 and stage() != "won":
		_win()


## Coop's session began (the lobby's Start): the host starts the game once its level's in.
func on_begin() -> void:
	if knockout_picked() and coop.is_host():
		_pending_start = true


var _pending_start := false


## Level._ready (via Coop.level_ready): the host's first round goes once it's there.
func on_level_ready() -> void:
	if _pending_start and coop.is_host() and is_instance_valid(coop.level):
		_pending_start = false
		new_game(coop.level.route_path())


# ---- drawing ------------------------------------------------------------------------------------

func _row_col(n: String) -> Color:
	if _lo(n) == _lo(me()):
		return coop.ME
	var p = coop.peers.get(_lo(n))
	return p.color if p else Color(1, 1, 1, 0.6)


func _who(n: String) -> String:
	return "You" if _lo(n) == _lo(me()) else n.get_slice("#", 0)


func _paint() -> void:
	if not active() or get_tree().paused:
		return
	var c := _draw
	var vs := c.size
	var fm := Fonts.mono(500)
	var fu := Fonts.ui(500)
	match stage():
		"loading":
			var x := vs.x - 28.0
			var w := 280.0
			c.draw_rect(Rect2(x - w - 14, 50, w + 28, 50), Color(0.03, 0.035, 0.045, 0.78))
			c.draw_string(fm, Vector2(x - w, 68), "KNOCKOUT · ROUND %d · %d LEFT" % [int(st["n"]), alive().size()], HORIZONTAL_ALIGNMENT_LEFT, -1, 9, Color(1, 1, 1, 0.55))
			c.draw_string(fu, Vector2(x - w, 88), "Getting everyone in…", HORIZONTAL_ALIGNMENT_LEFT, -1, 13, Color(1, 1, 1, 0.8))
		"racing":
			if me_out() and coop.spectating():
				var who = coop.peers.get(String(coop.get("_spec_who")))
				var hint: String = "You're out · watching %s · Jump: next" % (who.name.get_slice("#", 0) if who else "")
				var hw := fu.get_string_size(hint, HORIZONTAL_ALIGNMENT_LEFT, -1, 14).x
				c.draw_rect(Rect2((vs.x - hw) * 0.5 - 16, vs.y - 74, hw + 32, 34), Color(0.03, 0.035, 0.045, 0.8))
				c.draw_string(fu, Vector2((vs.x - hw) * 0.5, vs.y - 52), hint, HORIZONTAL_ALIGNMENT_LEFT, -1, 14, Color.WHITE)
		"card":
			_paint_card(c, vs)
		"won":
			_paint_won(c, vs)


## Between rounds: this round's places, who's out, what's next (mockup option A).
func _paint_card(c: Control, vs: Vector2) -> void:
	var fm := Fonts.mono(500)
	var fu := Fonts.ui(500)
	var res: Dictionary = st.get("result", {})
	var order: Array = res.get("order", [])
	var earlier: Array = (st.get("out", []) as Array).filter(func(o): return int(o[1]) < int(st["n"]))
	var rc := card_rect(vs)
	var w := rc.size.x
	var h := rc.size.y
	var x0 := rc.position.x
	var y0 := rc.position.y
	c.draw_rect(Rect2(x0, y0, w, h), Color(0.03, 0.035, 0.045, 0.92))
	c.draw_string(fm, Vector2(x0 + 24, y0 + 30), "ROUND %d · RESULT" % int(st["n"]), HORIZONTAL_ALIGNMENT_LEFT, -1, 10, Color(1, 1, 1, 0.6))
	var who := String(res.get("out", ""))
	var head := ("You're out" if _lo(who) == _lo(me()) else "%s is out" % _who(who)) + (" (left)" if String(res.get("why", "")) == "left" else "")
	c.draw_string(Fonts.ui(600), Vector2(x0 + 24, y0 + 68), head, HORIZONTAL_ALIGNMENT_LEFT, -1, 26, Color.WHITE)
	var y := y0 + 108.0
	for i in order.size():
		var r: Array = order[i]
		var n := String(r[0])
		var out := _lo(n) == _lo(who)
		c.draw_rect(Rect2(x0 + 24, y - 13, 3, 16), _row_col(n))
		c.draw_string(fm, Vector2(x0 + 36, y), "%s" % coop._ordinal(i + 1) if int(r[1]) > 0 or not out else "–", HORIZONTAL_ALIGNMENT_LEFT, -1, 13, Color.WHITE)
		c.draw_string(fu, Vector2(x0 + 86, y), _who(n).left(16), HORIZONTAL_ALIGNMENT_LEFT, -1, 17, Color(1, 1, 1, 0.6) if out else Color.WHITE)
		var right := "OUT" if out else (RunStats.fmt(int(r[1])) if int(r[1]) > 0 else "running")
		c.draw_string(fm, Vector2(x0 + w - 24 - fm.get_string_size(right, HORIZONTAL_ALIGNMENT_LEFT, -1, 12).x, y), right, HORIZONTAL_ALIGNMENT_LEFT, -1, 12,
			Tuning.band_color(3) if out else Color.WHITE)
		y += 34.0
	for o in earlier:
		var n := String(o[0])
		var dim := Color(1, 1, 1, 0.42)
		c.draw_rect(Rect2(x0 + 24, y - 13, 3, 16), Color(_row_col(n), 0.42))
		c.draw_string(fm, Vector2(x0 + 36, y), "–", HORIZONTAL_ALIGNMENT_LEFT, -1, 13, dim)
		c.draw_string(fu, Vector2(x0 + 86, y), _who(n).left(16), HORIZONTAL_ALIGNMENT_LEFT, -1, 17, dim)
		var right := ("LEFT IN ROUND %d" if String(o[2]) == "left" else "OUT IN ROUND %d") % int(o[1])
		c.draw_string(fm, Vector2(x0 + w - 24 - fm.get_string_size(right, HORIZONTAL_ALIGNMENT_LEFT, -1, 10).x, y), right, HORIZONTAL_ALIGNMENT_LEFT, -1, 10, dim)
		y += 34.0
	c.draw_rect(Rect2(x0 + 24, y - 8, w - 48, 1), Color(1, 1, 1, 0.14))
	var left := alive().size()
	var nxt := ("Round %d next · %d left" % [int(st["n"]) + 1, left]) if left > 1 else "That's the game"
	c.draw_string(fu, Vector2(x0 + 24, y + 18), nxt, HORIZONTAL_ALIGNMENT_LEFT, -1, 13, Color(1, 1, 1, 0.75))


## Where the standings card goes (ui_audit checks it fits).
func card_rect(vs: Vector2) -> Rect2:
	var res: Dictionary = st.get("result", {})
	var rows: int = (res.get("order", []) as Array).size() + (st.get("out", []) as Array).filter(func(o): return int(o[1]) < int(st.get("n", 1))).size()
	var h := 150.0 + rows * 34.0
	return Rect2((vs.x - 440.0) * 0.5, maxf((vs.y - h) * 0.5 - 20.0, 40.0), 440.0, h)


## The winner screen's lowest point above its footer: the buttons' bottom (ui_audit checks it).
func won_bottom(vs: Vector2) -> float:
	var y := maxf(vs.y * 0.5 - 300.0, 40.0) + 70.0
	var rows := 1 + (st.get("out", []) as Array).size()
	return y + 130.0 + rows * 34.0 + 36.0 + 46.0


## The winner (mockup option A): the name, everyone's place, one big action for the host.
func _paint_won(c: Control, vs: Vector2) -> void:
	c.draw_rect(Rect2(Vector2.ZERO, vs), Color(0.02, 0.024, 0.035, 0.8))
	var fm := Fonts.mono(500)
	var fu := Fonts.ui(500)
	var L := 120.0
	var y := maxf(vs.y * 0.5 - 300.0, 40.0) + 70.0
	var win := String(st.get("winner", ""))
	var rounds := int(st.get("n", 1))
	var players := int(st.get("players", (st.get("order", []) as Array).size()))
	c.draw_string(fm, Vector2(L, y), "KNOCKOUT · %d ROUND%s · %d PLAYERS" % [rounds, "" if rounds == 1 else "S", players], HORIZONTAL_ALIGNMENT_LEFT, -1, 9, Color(1, 1, 1, 0.55))
	var title := "You win" if _lo(win) == _lo(me()) else "%s wins" % _who(win)
	c.draw_string(Fonts.ui(400), Vector2(L - 2, y + 66), title, HORIZONTAL_ALIGNMENT_LEFT, -1, 64, Color.WHITE)
	c.draw_rect(Rect2(L, y + 92, 10, 10), _row_col(win))
	var rows := [[win, "LAST ONE STANDING"]]
	var outs: Array = (st.get("out", []) as Array).duplicate()
	outs.reverse()
	for o in outs:
		rows.append([String(o[0]), ("LEFT IN ROUND %d" if String(o[2]) == "left" else "OUT IN ROUND %d") % int(o[1])])
	var ry := y + 130.0
	for i in rows.size():
		var r: Array = rows[i]
		c.draw_rect(Rect2(L, ry, 440, 1), Color(1, 1, 1, 0.14))
		c.draw_string(fm, Vector2(L, ry + 23), coop._ordinal(i + 1), HORIZONTAL_ALIGNMENT_LEFT, -1, 13, Color.WHITE)
		c.draw_string(fu, Vector2(L + 50, ry + 23), _who(String(r[0])).left(18), HORIZONTAL_ALIGNMENT_LEFT, -1, 17, Color.WHITE)
		var tag: String = r[1]
		c.draw_string(fm, Vector2(L + 440 - fm.get_string_size(tag, HORIZONTAL_ALIGNMENT_LEFT, -1, 10).x, ry + 22), tag, HORIZONTAL_ALIGNMENT_LEFT, -1, 10, Color(1, 1, 1, 0.6))
		ry += 34.0
	c.draw_rect(Rect2(L, ry, 440, 1), Color(1, 1, 1, 0.14))
	if not am_boss():
		c.draw_string(fu, Vector2(L, ry + 56), "Waiting for %s to play again" % _who(boss()), HORIZONTAL_ALIGNMENT_LEFT, -1, 15, Color(1, 1, 1, 0.75))
	var foot := "Enter · Play again      Esc · Menu" if am_boss() else "Esc · Menu"
	c.draw_string(fu, Vector2(L, vs.y - 40), foot, HORIZONTAL_ALIGNMENT_LEFT, -1, 11, Color(1, 1, 1, 0.55))
	_btn_y = ry + 36.0


var _btn_y := 0.0


## The winner screen's two actions (the host's): real buttons, so a click works with the mouse free.
func _sync_buttons() -> void:
	var want := active() and stage() == "won" and am_boss()
	if not want:
		for b in _buttons.get_children():
			b.queue_free()
		return
	if _buttons.get_child_count() > 0:
		return
	var again := Button.new()
	again.text = "Play again"
	again.add_theme_font_override("font", Fonts.ui(700))
	again.add_theme_font_size_override("font_size", 20)
	for k in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color"]:
		again.add_theme_color_override(k, Color(0.04, 0.05, 0.07))
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color.WHITE
	sb.content_margin_left = 24
	sb.content_margin_right = 24
	sb.content_margin_top = 10
	sb.content_margin_bottom = 10
	for k in ["normal", "hover", "pressed", "focus"]:
		again.add_theme_stylebox_override(k, sb)
	again.pressed.connect(play_again)
	_buttons.add_child(again)
	var free := Button.new()
	free.text = "Back to free run"
	free.flat = true
	free.add_theme_font_override("font", Fonts.ui(500))
	free.add_theme_font_size_override("font_size", 13)
	free.add_theme_color_override("font_color", Color(1, 1, 1, 0.75))
	free.pressed.connect(end_game)
	_buttons.add_child(free)


func _unhandled_input(e: InputEvent) -> void:
	if active() and stage() == "won" and am_boss() and not get_tree().paused and e is InputEventKey and e.pressed and not e.echo \
			and e.keycode in [KEY_ENTER, KEY_KP_ENTER]:
		get_viewport().set_input_as_handled()
		play_again()


func _physics_process(_dt: float) -> void:
	# (the winner screen's buttons sit under its list, wherever that ends)
	if _buttons.get_child_count() >= 2:
		var a := _buttons.get_child(0) as Button
		var b := _buttons.get_child(1) as Button
		a.position = Vector2(120, _btn_y)
		b.position = Vector2(120 + a.size.x + 24, _btn_y + 10)
		_buttons.visible = not get_tree().paused
