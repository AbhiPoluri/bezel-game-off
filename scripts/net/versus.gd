extends Node
## Autoload "Versus": 1v1 races (owner 2026-11-22: unranked through random cities and ranked, best of
## 3; each player races on their own machine and the times are compared after; a round counts your
## best within its limit, both players on; after each round a replay of both, camera controls only).
## The match lives on the board server (server/leaderboard/lib/game.js, POST/GET /match): this
## keeps it across scene loads, asks after it every POLL s, and runs the round:
##   queue (waiting for an opponent) -> load the round's city -> ready -> countdown to the shared
##   start -> race (every finish goes up and you're back on the line; the clock runs to the end)
##   -> the round's result -> the replay of both bests -> the next round ... -> the match's result.
## The level asks in_round() to skip its own results screen and calls finished_run() with each
## finish (scripts/ghost/ghost_run.gd); Level._ready calls level_ready().

signal changed  ## the match or the phase moved (menus redraw)
signal online_changed  ## new counts of who's on (the 1v1 screen's line)

const RESULT_S := 2.5  ## s the round's result shows before the replay
const POLL := 2.0  ## s (each poll is one database query on the server: owner 2026-11-22, the Blob store's cap)
## Mid-round, while nothing on screen can change: early on (nobody can have finished yet) and once
## they've a time (till near the end). "Has a time" still shows within RACE_POLL of their first finish
## (owner 2026-11-23: "as long as the check doesnt effect the other player has a time indicator";
## "every 2 seconds seems kinda overkill": RACE_POLL when it could change, POLL_SLOW when it can't).
const RACE_POLL := 4.0
const POLL_SLOW := 10.0
const EARLIEST := 0.85  ## of the fastest known time here: no one finishes before this
const NO_PAR_S := 20.0  ## ...or this, when there's no time known for the city
const END_FAST_S := 12.0  ## s before the round's end: quick again (the result's coming)
const ME := Color("#7ee8dc")  ## you: Still teal, everywhere (the mockups, owner 2026-11-22: "looks good")
const THEM := Color("#ffd21f")  ## them: Drift yellow
const RUSH := Color("#8f55ff")
const RED := Color("#e01a2b")
const INK := Color(0.03, 0.035, 0.045, 0.9)
const LINE := Color(1, 1, 1, 0.14)
const SOFTC := Color(1, 1, 1, 0.72)
const DIMC := Color(1, 1, 1, 0.45)
const KIND_NAMES := {"unranked": "Find a match", "friends": "Friends", "ranked": "Ranked"}

var game: Dictionary = {}  ## the match, as the server last told us
var phase := "idle"  ## idle, queue, loading, countdown, racing, ending, result, replay, over, rematch
var error := ""
var _offset_ms := 0.0  ## server clock - ours
var _poll_t := 0.0
var _level: Level
var _round := -1
var _best := -1  ## ticks, this round
var _ghost := ""  ## the best's ghost (this round)
var _ui: CanvasLayer
var _draw: Control
var _toast := ""
var _toast_t := 0.0
var _busy := false
var _runs := 0  ## finishes this round
var _replay_at := 0.0  ## ms: the round's replay starts
var _over_sel := 0  ## the match result: 0 Rematch, 1 Main menu
var queue_since := 0  ## ms: when we started waiting
var record: Dictionary = {}  ## mine, from the server: {unranked: {wins, losses, ...}, friends, ranked, recent}
var opp_record: Dictionary = {}
var _rec_for := ""  ## the match the records were fetched for
var _pending_runs := 0  ## finishes still on their way up
var _here_t := 0.0  ## s to the next "still here"
var _here_id := ""  ## the match the browser's own "still here" timer is for
var _old_game: Dictionary = {}  ## the finished match, while a rematch waits
var _ready_at := 0  ## ms: our last ready went up (resent if the server still hasn't got it)
var _keep_t := 0.0  ## s to the next keep, waiting in Find a match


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
	if DisplayServer.get_name() != "headless":
		check_on_load.call_deferred()


func active() -> bool:
	return phase != "idle"


func in_round() -> bool:
	return phase in ["countdown", "racing", "ending"]


func now_ms() -> float:
	return Time.get_unix_time_from_system() * 1000.0 + _offset_ms


func _is_me(n) -> bool:
	return n != null and String(n).to_lower() == Boards.full_name().to_lower()


func me() -> int:
	var ps: Array = game.get("players", [])
	for i in ps.size():
		if ps[i] != null and String(ps[i]).to_lower() == Boards.full_name().to_lower():
			return i
	return 0


func them_name() -> String:
	var ps: Array = game.get("players", [null, null])
	var o = ps[1 - me()] if ps.size() == 2 else null
	return String(o) if o != null else "…"


# ---- the server -----------------------------------------------------------------------------

func _post(body: Dictionary, done: Callable) -> void:
	body["name"] = Boards.full_name()
	body["token"] = String(Boards.get("_profile").get("token", ""))
	Boards.call("_req", "/match", HTTPClient.METHOD_POST, JSON.stringify(body), func(code: int, out):
		_take(code, out)
		done.call(code, out))


func _take(code: int, out) -> void:
	if code == 200 and out is Dictionary and out.get("match") is Dictionary:
		var keep := {}
		if phase == "lobby" and is_host() and Time.get_ticks_msec() - _set_at < 4000 and String((out["match"] as Dictionary).get("id", "")) == String(game.get("id", "")):
			# (the host just changed it: an answer to an ask sent before the click would put the old
			# setting back for a moment, and the chips flicked back and forth; owner 2026-11-24)
			for k in ["mode", "rounds_n", "legs", "minutes", "round_ms", "style", "shifts", "picks"]:
				if game.has(k):
					keep[k] = game[k]
		game = out["match"]
		game.merge(keep, true)
		_offset_ms = float(game.get("now", 0.0)) - Time.get_unix_time_from_system() * 1000.0
		error = ""
		var ps: Array = game.get("players", [])
		if ps.size() == 2 and ps[1] != null and _rec_for != String(game.get("id", "")):
			_rec_for = String(game.get("id", ""))
			fetch_record(them_name(), func(r: Dictionary): opp_record = r)
			fetch_record(Boards.full_name(), func(r: Dictionary): record = r)
	elif code != 200:
		error = String(out.get("error", "can't reach the server")) if out is Dictionary else "can't reach the server"
	changed.emit()


## "Still here" every 5 s (owner 2026-11-22: a player who closes the game mid-match shouldn't leave the
## other racing nobody): the server forfeits a player silent for 45 s, and a rematch knows they've gone.
## In the browser a timer of its own keeps saying it while the tab's hidden (the game loop stops
## there). Main menu says "gone" at once; a closed tab is 45 s of silence (time to reopen and rejoin).
func _beat(dt: float) -> void:
	var id := String(game.get("id", ""))
	if id == "":
		return
	if id != _here_id:
		_here_id = id
		_here_t = 0.0
		_js_here(id)
	_here_t -= dt
	if _here_t <= 0.0:
		_here_t = 8.0  # (away after 20 s without one: two can go missing)
		_raw({"op": "here", "id": id})


## A request whose answer isn't the match (not _post: it'd replace game).
func _raw(body: Dictionary) -> void:
	body["name"] = Boards.full_name()
	body["token"] = String(Boards.get("_profile").get("token", ""))
	Boards.call("_req", "/match", HTTPClient.METHOD_POST, JSON.stringify(body), func(_c: int, _o): pass)


func _js_here(id: String) -> void:
	if not OS.has_feature("web"):
		return
	if id == "":
		JavaScriptBridge.eval("if (window.__bzHere) clearInterval(window.__bzHere); window.__bzHere = null;", true)
		return
	# (no "gone" as the page closes: a reload or a crash gets LEAVE_MS to come back and rejoin)
	var here := {"name": Boards.full_name(), "token": String(Boards.get("_profile").get("token", "")), "id": id, "op": "here"}
	var url := String(Boards.get("api")) + "/match"
	JavaScriptBridge.eval(("(function(){ if (window.__bzHere) clearInterval(window.__bzHere); var u = %s, b = %s;"
		+ " window.__bzHere = setInterval(function(){ if (document.hidden) fetch(u, {method:'POST', headers:{'Content-Type':'application/json'}, body:b, keepalive:true}).catch(function(){}); }, 5000); })()")
		% [JSON.stringify(url), JSON.stringify(JSON.stringify(here))], true)


## A player's 1v1 record (GET /match?op=record): wins and losses per bucket, the last few matches.
# ---- who's on (owner 2026-11-23: "player count is useful for the queue system so people know if
# it's worth it to matchmake"): lib/online.js counts who's searching, racing and in co-op ----------

var online := {}  ## {searching, in_matches, in_coop, last_match_at}
var watch_online := false  ## the 1v1 screen's open: ask every ONLINE_S
const ONLINE_S := 30.0  ## (each ask is a server call: owner, "keep in mind server storage and limits")
var _online_t := 0.0


func fetch_online() -> void:
	_online_t = ONLINE_S
	Boards.call("_req", "/match?op=online", HTTPClient.METHOD_GET, "", func(code: int, out):
		if code == 200 and out is Dictionary:
			online = out
			online_changed.emit())


## A line for the 1v1 screen: who's searching and racing, or when a match last started. "" till known.
## `me_searching`: our own open match is one of the searching (the queue screen).
func online_text(me_searching := false) -> String:
	if online.is_empty():
		return ""
	var s := int(online.get("searching", 0)) - (1 if me_searching else 0)
	var parts := []
	if s > 0:
		parts.append("%d searching now" % s if not me_searching else "%d other%s searching" % [s, "" if s == 1 else "s"])
	if int(online.get("in_matches", 0)) > 0:
		parts.append("%d racing" % int(online["in_matches"]))
	if int(online.get("in_coop", 0)) > 0:
		parts.append("%d in co-op" % int(online["in_coop"]))
	var last = online.get("last_match_at")
	if s <= 0 and last != null:
		var mins := int((Time.get_unix_time_from_system() * 1000.0 + _offset_ms - float(last)) / 60000.0)
		parts.append("last match found %s" % ("just now" if mins < 1 else "%d min ago" % mins if mins < 60 else
			"%d h ago" % (mins / 60) if mins < 60 * 24 else "%d days ago" % (mins / (60 * 24))))
	if parts.is_empty():
		return "Nobody's on right now. Search anyway: the next person to search joins you."
	var t := " · ".join(parts)
	return t[0].to_upper() + t.substr(1)


## (your own record's last fetch failed: the 1v1 page says the server's out of reach, not "Loading")
var record_failed := false


func fetch_record(who: String, done: Callable) -> void:
	Boards.call("_req", "/match?op=record&name=%s" % who.uri_encode(), HTTPClient.METHOD_GET, "", func(code: int, out):
		var ok: bool = code == 200 and out is Dictionary and out.get("record") is Dictionary
		if who == Boards.full_name():
			record_failed = not ok
		if ok:
			done.call(out["record"])
		changed.emit())


## Find a match: join the oldest open one, or open one and wait.
func find(ranked: bool) -> void:
	# (one search at a time: a second press opened a second match and the friend who joined the first
	# was left alone; owner 2026-11-24)
	if _finding or phase == "queue":
		return
	_finding = true
	error = ""
	queue_since = Time.get_ticks_msec()
	_post({"op": "join", "ranked": ranked}, func(code: int, out):
		if code == 200 and out is Dictionary and out.get("match") == null:
			_post({"op": "new", "ranked": ranked, "public": true}, func(c2: int, _o):
				_finding = false
				if c2 == 200:
					_set_phase("queue"))
		else:
			_finding = false
			if code == 200:
				_set_phase("queue"))


var _finding := false


## A private match: its room code (game.id) is what your friend types. `fmt` (owner 2026-11-23:
## "choose style and format in custom games for 1v1", "add back to back and stuff to 1v1 friends"):
## {mode: "rounds" | "b2b", rounds, legs, minutes, style, shifts}; the server checks it (lib/match.js).
func host(fmt := {}) -> void:
	error = ""
	queue_since = Time.get_ticks_msec()
	var body := {"op": "new", "ranked": false, "public": false}
	body.merge(fmt)
	_post(body, func(code: int, _o):
		if code == 200:
			_set_phase("queue")
			_advance())


## The match's format in a line: "Best of 3 · 3 minutes a round · your best run counts", or a
## friend's own (back to back, a style, limited shifts).
func format_text() -> String:
	var mins := int(round(float(game.get("round_ms", 180000)) / 60000.0))
	var m_txt := "%d minute%s" % [mins, "" if mins == 1 else "s"]
	var bits := []
	if b2b():
		bits.append("Back to back · %d cities · %s · your best whole set counts" % [int(game.get("legs", 3)), m_txt])
	else:
		var n := int(game.get("rounds_n", 3))
		bits.append(("One round · %s · your best run counts" % m_txt) if n == 1 else ("Best of %d · %s a round · your best run counts" % [n, m_txt]))
	if String(game.get("style", "")) != "":
		bits.append(String(game["style"]) + " cities")
	if int(game.get("shifts", 0)) > 0:
		bits.append("%d shifts a run" % int(game["shifts"]))
	return " · ".join(bits)


# ---- a friend's lobby (owner 2026-11-23: "let players adjust settings after making the lobby ... have a
# start button, let them choose maps"; custom amounts too; the friend says Ready, the host starts) ----

## The host of this match?
func is_host() -> bool:
	var ps: Array = game.get("players", [])
	return ps.size() >= 1 and _is_me(ps[0])


## The lobby's format as the server has it ({mode, rounds, legs, minutes, style, shifts, picks}).
func lobby_format() -> Dictionary:
	return {"mode": String(game.get("mode", "rounds")), "rounds": int(game.get("rounds_n", 3)), "legs": int(game.get("legs", 3)),
		"minutes": int(game.get("minutes", 3)), "style": String(game.get("style", "")), "shifts": int(game.get("shifts", 0)),
		"picks": (game.get("picks", []) as Array).duplicate()}


var _set_want: Dictionary = {}  ## the host's latest change, sent after a short pause (clicks in a row: one request)
var _set_t := 0.0
var _set_at := -100000  ## ms: the host's last change (answers for a few s after keep what's on screen)


## The host changes the lobby: shown here at once, sent to the server a beat later.
func lobby_set(fmt: Dictionary) -> void:
	if phase != "lobby" or not is_host():
		return
	_set_want = fmt.duplicate(true)
	_set_t = 0.7
	_set_at = Time.get_ticks_msec()
	# (show it now: the server's answer replaces it)
	game["mode"] = fmt["mode"]
	game["rounds_n"] = fmt["rounds"]
	game["legs"] = fmt["legs"]
	game["minutes"] = fmt["minutes"]
	game["round_ms"] = int(fmt["minutes"]) * 60000
	game["style"] = fmt["style"]
	game["shifts"] = fmt["shifts"]
	game["picks"] = fmt["picks"]
	game["guest_ready"] = false
	changed.emit()


func _lobby_tick(dt: float) -> void:
	if _set_want.is_empty():
		return
	_set_t -= dt
	if _set_t > 0.0 or _busy:
		return
	var body := {"op": "set", "id": String(game.get("id", ""))}
	body.merge(_set_want)
	_set_want = {}
	_busy = true
	_post(body, func(_c: int, _o):
		_busy = false
		_advance())


## The friend: Ready or not.
func lobby_ready(on: bool) -> void:
	if phase != "lobby" or is_host():
		return
	game["guest_ready"] = on
	changed.emit()
	_post({"op": "lobby_ready", "id": String(game.get("id", "")), "ready": on}, func(_c: int, _o): _advance())


## The host: Start (once the friend's in and ready, and the last change has gone up).
func lobby_start() -> void:
	if phase != "lobby" or not is_host() or not _set_want.is_empty():
		return
	_post({"op": "start", "id": String(game.get("id", ""))}, func(_c: int, _o): _advance())


func lobby_can_start() -> bool:
	var ps: Array = game.get("players", [])
	return is_host() and ps.size() == 2 and ps[1] != null and bool(game.get("guest_ready", false)) and _set_want.is_empty()


## Is this match back to back (one race through its cities on one clock)?
func b2b() -> bool:
	return String(game.get("mode", "rounds")) == "b2b"


## A back-to-back round: the whole set done (Level, on its last city): that's the run. The set
## starts over from its first city, for a better one.
func finished_set(total: int) -> void:
	if phase != "racing":
		return
	_runs += 1
	if _best < 0 or total < _best:
		_best = total
		_send_run(total, "", 0)
		_toast = "New best set %s · go again" % RunStats.fmt(total)
	else:
		_toast = "%s · your best set stays %s" % [RunStats.fmt(total), RunStats.fmt(_best)]
	_toast_t = 2.5
	get_tree().create_timer(1.2).timeout.connect(func():
		if phase == "racing":
			_set_again())


## Back to the set's first city (loading it, unless we're there) on the round's clock.
func _set_again() -> void:
	var cs: Array = _round_info().get("cities", [])
	if cs.is_empty():
		return
	BackToBack.start(cs, String(game.get("style", "")))
	_load_leg(String(cs[0]))


## The set's next city (Level, after a city's finish), mid-round.
func next_leg() -> void:
	if phase == "racing" and BackToBack.active():
		_load_leg(String(BackToBack.cities[BackToBack.leg]))


func _load_leg(city: String) -> void:
	if is_instance_valid(_level) and _level.route_path() == city:
		_level.restart()
		return
	var ld := get_node_or_null(^"/root/Loading")
	if ld:
		await ld.begin(city_name(city))
	MapPlay.pending = city
	get_tree().change_scene_to_file.call_deferred("res://scenes/map_play.tscn")


func join(code: String) -> void:
	error = ""
	_post({"op": "join", "id": code.strip_edges().to_upper()}, func(c: int, _o):
		if c == 200:
			_set_phase("queue")
			_advance())


func leave() -> void:
	# (still waiting in our own match: close it, so nobody joins a match nobody's in)
	var ps: Array = game.get("players", [])
	if phase == "lobby" and not game.is_empty():
		# (the lobby: the host closes it; the friend gives their seat back)
		var lb := {"op": "cancel" if is_host() else "lobby_leave", "id": String(game.get("id", "")), "name": Boards.full_name(),
			"token": String(Boards.get("_profile").get("token", ""))}
		Boards.call("_req", "/match", HTTPClient.METHOD_POST, JSON.stringify(lb), func(_c: int, _o): pass)
	elif phase == "queue" and not game.is_empty() and ps.size() == 2 and ps[1] == null and _is_me(ps[0]):
		var body := {"op": "cancel", "id": String(game.get("id", "")), "name": Boards.full_name(),
			"token": String(Boards.get("_profile").get("token", ""))}
		Boards.call("_req", "/match", HTTPClient.METHOD_POST, JSON.stringify(body), func(_c: int, _o): pass)  # (not _post: the answer isn't our match any more)
	game = {}
	_round = -1
	_rec_for = ""
	_set_phase("idle")


func _set_phase(p: String) -> void:
	phase = p
	changed.emit()


func _process(dt: float) -> void:
	if watch_online:
		_online_t -= dt
		if _online_t <= 0.0:
			fetch_online()
	if phase == "idle":
		if _here_id != "":
			_here_id = ""
			_js_here("")
		_draw.queue_redraw()
		return
	_toast_t = maxf(_toast_t - dt, 0.0)
	# (the match result has buttons: keep the pointer free there. The ReplayView hands back the
	# racing's captured mouse as it closes, and a click the screen doesn't use reached the player,
	# which grabs the mouse; owner 2026-11-22: "mouse is gone on end screen")
	if phase in ["over", "rematch"] and Input.mouse_mode != Input.MOUSE_MODE_VISIBLE:
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	_poll_t -= dt
	if phase == "lobby":
		_lobby_tick(dt)
	if phase.begins_with("watch"):
		if phase == "watch_load":
			_find_level()
		return
	_beat(dt)
	if phase == "queue" and String(game.get("kind", "")) == "unranked" and not _busy:
		var qp: Array = game.get("players", [])
		_keep_t -= dt
		if _keep_t <= 0.0 and qp.size() == 2 and qp[1] == null and _is_me(qp[0]):
			# (keeps our open match alive, and pairs us with an older one if two of us searched at once)
			_keep_t = 4.0
			_busy = true
			_post({"op": "keep", "id": String(game.get("id", ""))}, func(_c: int, _o):
				_busy = false
				_advance())
	if _poll_t <= 0.0 and not _busy and phase != "replay" and phase != "loading" and _set_want.is_empty():
		_poll_t = poll_wait()
		_busy = true
		var q := "/match?id=%s&name=%s" % [String(game.get("id", "")), Boards.full_name().uri_encode()]
		Boards.call("_req", q, HTTPClient.METHOD_GET, "", func(code: int, out):
			_busy = false
			_take(code, out)
			_advance())
	if phase == "loading" or (phase == "racing" and b2b() and not is_instance_valid(_level)):
		_find_level()  # (back to back: each city of the set loads mid-round, the last one's gone)
	_tick_round()
	_draw.queue_redraw()


## While a round loads: the new city's level, once the loading screen's down (Level also calls
## level_ready itself when its warm-up ends; this covers a level that skips it).
func _find_level() -> void:
	var cur := get_tree().current_scene
	if cur == null or cur.get_instance_id() == _old_scene:
		return
	var ld := get_node_or_null(^"/root/Loading")
	if ld and bool(ld.call("is_up")) and DisplayServer.get_name() != "headless":
		return
	var lv: Level = cur as Level
	if lv == null:
		for n in cur.find_children("*", "Node3D", true, false):
			if n is Level:
				lv = n
				break
	if lv and lv.player and lv.is_node_ready() and lv != _level:
		level_ready(lv)


## What the match's state means for us now.
func _advance() -> void:
	if game.is_empty():
		return
	if bool(game.get("over", false)) and game.get("abandoned") != null and phase in ["countdown", "racing", "ending", "queue", "result"]:
		# (the other player abandoned)
		if is_instance_valid(_level):
			_level.running = false
			_level.player.manual = true
		var ab = game.get("abandoned")
		_to_over()
		_toast = ("%s left the match" % String(ab)) if ab != null else ""
		_toast_t = 6.0
		return
	var ps: Array = game.get("players", [])
	if phase == "rematch" and game.get("rematch_of") != null and bool(game.get("opp_left", false)) and not _old_game.is_empty():
		# (they left instead of taking it: back to the result)
		_raw({"op": "cancel", "id": String(game.get("id", ""))})
		var who := them_name()
		game = _old_game
		_old_game = {}
		_set_phase("over")
		_toast = "%s has left" % who
		_toast_t = 4.0
		return
	if bool(game.get("closed", false)) and phase in ["lobby", "queue"]:
		# (the host closed the lobby)
		var was_host := is_host()
		leave()
		if not was_host:
			error = "The host closed the lobby."
		return
	if phase in ["queue", "lobby"] and bool(game.get("lobby", false)) and not bool(game.get("started", true)):
		if phase != "lobby":
			_set_phase("lobby")
		return  # (a friend's lobby: everyone waits for Start)
	var fresh := phase in ["queue", "lobby"] or (phase == "rematch" and game.get("rematch_of") != null)  # (not the old match)
	if fresh and ps.size() == 2 and ps[1] != null:
		_load_round(int(game.get("round", 0)))
	elif phase == "countdown" and _round >= 0 and Time.get_ticks_msec() - _ready_at > 5000:
		# our ready never landed (a dropped request): send it again
		var rr := _round_info()
		var rdy: Array = rr.get("ready", [true, true])
		if rr.get("start_at") == null and rdy.size() == 2 and not bool(rdy[me()]):
			_ready_at = Time.get_ticks_msec()
			_post({"op": "ready", "id": game["id"], "round": _round}, func(_c: int, _o): pass)
	elif phase in ["racing", "ending"] and _round >= 0:
		var rd: Dictionary = (game.get("rounds", []) as Array)[_round] if _round < (game.get("rounds", []) as Array).size() else {}
		if String(rd.get("state", "")) == "done":
			_round_over(rd)


func _load_round(r: int) -> void:
	if r < 0 or r >= (game.get("rounds", []) as Array).size():
		return  # (no such round: a lobby, or the match changed under us)
	_round = r
	_best = -1
	_ghost = ""
	_runs = 0
	var rs: Array = game.get("rounds", [])
	if r < rs.size():
		var b: Array = (rs[r] as Dictionary).get("best", [null, null])
		if b.size() == 2 and b[me()] != null:
			_best = int(b[me()])  # (rejoining: your best here already counts)
	_set_phase("loading")
	var city := String(((game.get("rounds", []) as Array)[r] as Dictionary).get("city", ""))
	if b2b():
		BackToBack.start(((game.get("rounds", []) as Array)[r] as Dictionary).get("cities", [city]), String(game.get("style", "")))
	var ld := get_node_or_null(^"/root/Loading")
	if ld:
		ld.set("painter", _paint_found)  # (the match card over the loading screen)
		await ld.begin(city_name(city))
	get_tree().paused = false
	MapPlay.pending = city
	get_tree().change_scene_to_file.call_deferred("res://scenes/map_play.tscn")


## Level._ready, while a round loads: stand at the start, frozen, and tell the server we're ready.
func level_ready(lv: Level) -> void:
	if phase == "watch_load":
		_watch_start(lv)
		return
	if phase == "racing" and b2b() and BackToBack.on(lv.route_path()):
		# (the set's next city, or its first again, mid-round: straight in, the clock waits for you to move)
		_level = lv
		if lv.menu:
			lv.menu.set("_at_title", false)
		lv.player.manual = false
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
		return
	if phase != "loading":
		return
	_level = lv
	lv.player.manual = true
	if lv.menu:
		lv.menu.set("_at_title", false)
	_ready_at = Time.get_ticks_msec()
	_post({"op": "ready", "id": game["id"], "round": _round}, func(_c: int, _o): _set_phase("countdown"))


## Seconds till the next ask: quick whenever something on screen could change, slow when it can't.
func poll_wait() -> float:
	if phase == "ending":
		return 0.5  # (waiting on the result: owner 2026-11-22 wanted it quick, and it only lasts seconds)
	if phase != "racing":
		return POLL
	var rd := _round_info()
	if rd.get("start_at") == null or rd.get("end_at") == null:
		return POLL
	var now := now_ms()
	if float(rd["end_at"]) - now < END_FAST_S * 1000.0:
		return RACE_POLL
	var fin: Array = rd.get("finished", [false, false])
	if fin.size() == 2 and bool(fin[1 - me()]):
		return POLL_SLOW  # (they've a time: the chip can't change again)
	var fastest := -1
	var wr := Boards.world_ghost(String(rd.get("city", "")))
	if int(wr.get("ticks", 0)) > 0:
		fastest = int(wr["ticks"])
	if _best > 0 and (fastest < 0 or _best < fastest):
		fastest = _best
	var earliest_ms := fastest / 120.0 * 1000.0 * EARLIEST if fastest > 0 else NO_PAR_S * 1000.0
	var into := now - float(rd["start_at"])
	if into + POLL_SLOW * 1000.0 < earliest_ms:
		return POLL_SLOW  # (too early for anyone to have finished, even after this wait)
	return RACE_POLL


func _round_info() -> Dictionary:
	var rs: Array = game.get("rounds", [])
	return rs[_round] if _round >= 0 and _round < rs.size() else {}


func _tick_round() -> void:
	if _level == null or not is_instance_valid(_level):
		return
	var rd := _round_info()
	var start = rd.get("start_at")
	if start == null:
		return
	var now := now_ms()
	if phase == "countdown" and now >= float(start):
		_level.restart()
		_level.set("_await_move", false)
		_level.set("_await_start", false)
		_level.set("_timing", true)
		_level.player.manual = false
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
		_set_phase("racing")
	elif phase == "racing" and now >= float(rd.get("end_at", 0.0)):
		_level.running = false
		_level.player.manual = true
		_set_phase("ending")
		_poll_t = minf(_poll_t, 0.5)  # (not a slow mid-round wait left over)
		_send_ended(_round)  # (once our last time's up: the round's done when both have said so)


## A finish in the round (ghost_run.gd): it goes up if it's your best here; back to the line.
func finished_run(ticks: int, ghost: String) -> void:
	if phase != "racing" or b2b():
		return  # (back to back: a city's finish is part of the set; finished_set has the set's)
	_runs += 1
	if _best < 0 or ticks < _best:
		_best = ticks
		_ghost = ghost
		_send_run(ticks, ghost, 0)
		_toast = "New best %s · go again" % RunStats.fmt(ticks)
	else:
		_toast = "%s · your best stays %s" % [RunStats.fmt(ticks), RunStats.fmt(_best)]
	_toast_t = 2.5
	get_tree().create_timer(1.2).timeout.connect(func():
		if phase == "racing" and is_instance_valid(_level):
			_level.restart()
			_level.set("_await_move", false)
			_level.set("_await_start", false)
			_level.set("_timing", true))


## Up to the server; a dropped request is tried again (a time that never lands loses the round).
func _send_run(ticks: int, ghost: String, tries: int) -> void:
	var r := _round
	var id := String(game.get("id", ""))
	if tries == 0:
		_pending_runs += 1
	_post({"op": "run", "id": id, "round": r, "ticks": ticks, "ghost": ghost}, func(code: int, out):
		if code == 200 or String(game.get("id", "")) != id or _round != r:
			_pending_runs = maxi(_pending_runs - 1, 0)
			return
		if tries < 4 and (code == 0 or code >= 500 or code == 429):
			get_tree().create_timer(1.0 * (tries + 1)).timeout.connect(func(): _send_run(ticks, ghost, tries + 1))
			return
		_pending_runs = maxi(_pending_runs - 1, 0)
		var why := String(out.get("error", "")) if out is Dictionary else ""
		_toast = "That time didn't reach the server%s" % ((": " + why) if why != "" else "")
		_toast_t = 4.0)


## The clock's out: once our last finish has landed (or 6 s), tell the server we're done.
func _send_ended(r: int) -> void:
	var id := String(game.get("id", ""))
	var until := Time.get_ticks_msec() + 6000
	while _pending_runs > 0 and Time.get_ticks_msec() < until:
		await get_tree().create_timer(0.1).timeout
	if String(game.get("id", "")) != id or _round != r:
		return
	_post({"op": "ended", "id": id, "round": r}, func(_c: int, _o): _advance())


func _round_over(rd: Dictionary) -> void:
	BackToBack.stop()  # (a set still going when the clock ran out doesn't count)
	_set_phase("result")
	_toast_t = 0.0
	_replay_at = Time.get_ticks_msec() + RESULT_S * 1000.0
	var shown := get_tree().create_timer(RESULT_S)  # (the result shows while the ghosts download)
	# both bests' ghosts for the replay (mine from here, theirs from the server)
	var runners := []
	if _ghost != "":
		runners.append({"name": "You", "ghost": GhostCodec.decode(_ghost), "color": ME})
	elif _best >= 0:
		var qm := "/match?op=ghost&id=%s&round=%d&name=%s" % [String(game["id"]), _round, Boards.full_name().uri_encode()]
		var mine: Array = await _get_json(qm)
		if mine[0] == 200 and mine[1] is Dictionary:
			var gm := GhostCodec.decode(String(mine[1].get("ghost", "")))
			if not gm.is_empty():
				runners.append({"name": "You", "ghost": gm, "color": ME})
	var q := "/match?op=ghost&id=%s&round=%d&name=%s" % [String(game["id"]), _round, them_name().uri_encode()]
	var theirs: Array = await _get_json(q)
	if theirs[0] == 200 and theirs[1] is Dictionary:
		var g := GhostCodec.decode(String(theirs[1].get("ghost", "")))
		if not g.is_empty():
			runners.append({"name": them_name(), "ghost": g, "color": THEM})
	if shown.time_left > 0.0:
		await shown.timeout
	_replay(runners)


func _replay(runners: Array) -> void:
	if runners.is_empty() or _level == null or not is_instance_valid(_level):
		_after_replay()
		return
	_set_phase("replay")
	var rv := ReplayView.new()
	rv.level = _level
	rv.runners = runners
	rv.camera_only = true
	rv.by_gear = false  # (1v1: the colours say who's who)
	rv.closed.connect(_after_replay)
	_level.add_child(rv)


func _after_replay() -> void:
	if bool(game.get("over", false)):
		_to_over()
		return
	_load_round(_round + 1)


func _to_over() -> void:
	if game.get("winner") != null and int(game.get("winner")) == me():
		Cosmetics.on_versus_win(String(game.get("id", "")))  # (two cases for a 1v1 win)
	_over_sel = 0
	_toast = ""
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	_set_phase("over")
	fetch_record(Boards.full_name(), func(r: Dictionary): record = r)


## After a match: the same opponent, three new cities. The first to ask waits in a new private
## match (phase rematch); the other's rematch joins it and both load round 1.
func rematch() -> void:
	if phase != "over" or game.is_empty():
		return
	if _they_left():
		_toast = "%s has left" % them_name()
		_toast_t = 3.0
		return
	var old := String(game.get("id", ""))
	_old_game = game.duplicate(true)
	_set_phase("rematch")
	_post({"op": "rematch", "id": old}, func(code: int, _o):
		if code != 200:
			_toast = "No rematch: %s" % error
			_toast_t = 3.0
			_set_phase("over")
			return
		_round = -1
		_advance())


## Has the other player left the finished match (gone, or their game silent)?
func _they_left() -> bool:
	var aw: Array = game.get("away", [])
	var ab = game.get("abandoned")
	return (aw.size() == 2 and bool(aw[1 - me()])) or (ab != null and String(ab).to_lower() == them_name().to_lower())


func _get_json(path: String) -> Array:
	var box := {"done": false, "code": 0, "out": null}
	Boards.call("_req", path, HTTPClient.METHOD_GET, "", func(code: int, out):
		box["code"] = code
		box["out"] = out
		box["done"] = true)
	while not box["done"]:
		await get_tree().process_frame
	return [box["code"], box["out"]]


# ---- a past round's replay, from the match history (owner 2026-11-22: "can u watch replays from
# match history too"): both runs, full replay controls; Esc goes back to the history -----------

var _watch: Array = []  ## the runners
var _old_scene := 0  ## the scene being left (its instance id): not the city we're loading
var watch_back: Dictionary = {}  ## where the history was: {off, sel, pick}, for the menu to reopen


## Fetch both players' ghosts for round `r` of match `id`, load the city, play them. done(err) if
## neither has a ghost (it never loads then).
func watch(id: String, r: int, city: String, opp: String, back: Dictionary, done: Callable) -> void:
	var runners := []
	for who in [[Boards.full_name(), "You", ME], [opp, opp, THEM]]:
		var q := "/match?op=ghost&id=%s&round=%d&name=%s" % [id, r, String(who[0]).uri_encode()]
		var res: Array = await _get_json(q)
		if res[0] == 200 and res[1] is Dictionary:
			var g := GhostCodec.decode(String(res[1].get("ghost", "")))
			if not g.is_empty():
				runners.append({"name": who[1], "ghost": g, "color": who[2]})
		elif res[0] == 410:
			done.call("Replays are kept for 30 days. This one's gone.")  # (lib/match.js KEEP_MS)
			return
	if runners.is_empty():
		done.call("Nobody finished that round, so there's nothing to watch.")
		return
	done.call("")
	_watch = runners
	watch_back = back
	_level = null
	_old_scene = get_tree().current_scene.get_instance_id() if get_tree().current_scene else 0
	_set_phase("watch_load")
	var ld := get_node_or_null(^"/root/Loading")
	if ld:
		await ld.begin("Replay · %s" % city_name(city))
	get_tree().paused = false
	MapPlay.pending = city
	get_tree().change_scene_to_file.call_deferred("res://scenes/map_play.tscn")


func _watch_start(lv: Level) -> void:
	_level = lv
	_set_phase("watching")
	lv.player.manual = true
	if lv.menu:
		lv.menu.set("_at_title", false)
	var rv := ReplayView.new()
	rv.level = lv
	rv.runners = _watch
	rv.by_gear = false  # (1v1: the colours say who's who)
	rv.closed.connect(func():
		_watch = []
		_level = null
		_set_phase("idle")
		if is_instance_valid(lv) and lv.menu:
			lv.menu.call("open_history_back"))
	lv.add_child(rv)


## The match's over: back to the title (the menu calls it from the final card).
func done() -> void:
	if not game.is_empty():
		_raw({"op": "gone", "id": String(game.get("id", ""))})
	if phase == "rematch" and not _old_game.is_empty():
		_raw({"op": "cancel", "id": String(game.get("id", ""))})
		_raw({"op": "gone", "id": String(_old_game.get("id", ""))})
	leave()
	get_tree().paused = false
	# (back as the game starts: the title over Overpass, not Overpass to run; owner 2026-11-22,
	# "it opens overpass when you go to main menu at the end of a game")
	Menu.booted = false
	get_tree().change_scene_to_file.call_deferred("res://levels/overpass.tscn")


# ---- the overlay (the mockups, qa/out/mockups/pvp_mockups.html; owner 2026-11-22: "the mockup
# looks good"): you in Still teal, them in Drift yellow; quiet panels, thin rules ---------------

## "City 8395" from a map path.
static func city_name(path: String) -> String:
	if CityNumbers.of(path) > 0:
		return CityNumbers.title(path)  # (the public number: owner 2026-11-22, "renumber ... so seeds make more sense")
	var f := path.get_file().get_basename()
	var digits := ""
	for c in f:
		if c >= "0" and c <= "9":
			digits += c
		elif digits != "":
			break
	return ("City " + digits) if digits != "" else f.capitalize()


func _txt(c: Control, text: String, font: Font, size: int, col: Color, pos: Vector2, ax := 0.0) -> float:
	var w := font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x
	c.draw_string(font, Vector2(pos.x - w * ax, pos.y), text, HORIZONTAL_ALIGNMENT_LEFT, -1, size, col)
	return w


func _panel(c: Control, r: Rect2, border := LINE, fill := INK) -> void:
	c.draw_rect(r, fill)
	c.draw_rect(r, border, false, 1.0)


## Two round dots, `won` of them filled. Returns the width.
func _pips(c: Control, x: float, y: float, won: int, col: Color) -> float:
	for i in 2:
		var p := Vector2(x + 5.0 + i * 13.0, y)
		if i < won:
			c.draw_circle(p, 4.5, col)
		else:
			c.draw_arc(p, 4.0, 0.0, TAU, 20, col, 1.5, true)
	return 23.0


## The bar at the top in a round (owner 2026-11-30: "redo the 321 top score"), in the flood family: a
## plate of 1v1's colour, ink on it (ROUND n · You ●○ 1 – 0 ○○ Kai), the clock on an ink tab at its end.
func _head(c: Control, clock: String) -> void:
	var vs := c.size
	var fm := Fonts.mono(500)
	var fu := Fonts.ui(600)
	var fb := Fonts.ui(700)
	var sc: Array = game.get("score", [0, 0])
	var m := me()
	var round_t := "ROUND %d" % (_round + 1)
	var score_t := "%d – %d" % [int(sc[m]), int(sc[1 - m])]
	var w_round := fm.get_string_size(round_t, HORIZONTAL_ALIGNMENT_LEFT, -1, 10).x
	var w_you := fu.get_string_size("You", HORIZONTAL_ALIGNMENT_LEFT, -1, 15).x
	var w_sc := fb.get_string_size(score_t, HORIZONTAL_ALIGNMENT_LEFT, -1, 22).x
	var w_them := fu.get_string_size(them_name(), HORIZONTAL_ALIGNMENT_LEFT, -1, 15).x
	var w_clock := fb.get_string_size(clock, HORIZONTAL_ALIGNMENT_LEFT, -1, 15).x if clock != "" else 0.0
	var inner := w_round + 22 + w_you + 8 + 28 + 16 + w_sc + 16 + 28 + 8 + w_them
	var tab := w_clock + 32 if clock != "" else 0.0
	var x := (vs.x - inner - 40 - tab) * 0.5
	var y0 := 50.0
	var h := 40.0
	# (under the game's key hints, which sit at the top edge)
	c.draw_rect(Rect2(x, y0, inner + 40, h), _field())
	if clock != "":
		c.draw_rect(Rect2(x + inner + 40, y0, tab, h), FL_INK)
		_txt(c, clock, fb, 15, Color.WHITE, Vector2(x + inner + 40 + 16, y0 + 26))
	var y := y0 + 26.0
	x += 20
	x += _txt(c, round_t, fm, 10, _ink(0.65), Vector2(x, y - 1)) + 22
	x += _txt(c, "You", fu, 15, _ink(), Vector2(x, y)) + 8
	_ink_pips(c, x, y - 5, int(sc[m]))
	x += 28 + 16
	x += _txt(c, score_t, fb, 22, _ink(), Vector2(x, y + 2)) + 16
	_ink_pips(c, x, y - 5, int(sc[1 - m]))
	x += 28 + 8
	_txt(c, them_name(), fu, 15, _ink(), Vector2(x, y))


func _paint() -> void:
	if asking():
		_paint_ask()
		return
	if phase in ["idle", "loading", "queue", "replay"]:
		return
	var c := _draw
	var vs := c.size
	var rd := _round_info()
	var now := now_ms()
	if phase in ["countdown", "racing", "ending"]:
		var clock := ""
		if rd.get("end_at") != null and phase == "racing":
			clock = "%s left" % RunStats.fmt(int(maxf(float(rd["end_at"]) - now, 0.0) / 1000.0 * 120.0)).get_slice(".", 0)
		elif phase == "countdown":
			clock = RunStats.fmt(int(float(game.get("round_ms", 180000)) / 1000.0 * 120.0)).get_slice(".", 0)
		_head(c, clock)
	if phase == "countdown":
		if rd.get("start_at") != null:
			var left := (float(rd["start_at"]) - now) / 1000.0
			var mins := int(round(float(game.get("round_ms", 180000)) / 60000.0))
			_count_plate(c, left, "ROUND %d · %s" % [_round + 1, city_name(String(rd.get("city", ""))).to_upper()],
				"Your best run in %d minute%s counts" % [mins, "" if mins == 1 else "s"])
		else:
			var aw2: Array = game.get("away", [])
			var lost := aw2.size() == 2 and bool(aw2[1 - me()])
			var sub := ""
			if rd.get("wait_until") != null:
				var w := int(ceil(maxf(float(rd["wait_until"]) - now, 0.0) / 1000.0))
				sub = "The round starts without them in %d:%02d" % [w / 60, w % 60]
			_note_plate(c, ("%s's game isn't responding…" if lost else "Waiting for %s to load…") % them_name(), sub, vs.y * 0.45)
	if phase in ["racing", "ending"]:
		# right: your best, how many runs, whether they've a time (never what it is)
		var rx := vs.x - 28.0
		var bt := RunStats.fmt(_best) if _best >= 0 else "No time yet"
		var bw := Fonts.ui(700).get_string_size(bt, HORIZONTAL_ALIGNMENT_LEFT, -1, 30 if _best >= 0 else 18).x
		var pr := Rect2(rx - maxf(bw, 90.0) - 36, 50, maxf(bw, 90.0) + 36, 82)
		c.draw_rect(pr, FL_INK)
		c.draw_rect(Rect2(pr.position, Vector2(4, pr.size.y)), _field())
		_txt(c, "YOUR BEST", Fonts.mono(500), 9, Color(1, 1, 1, 0.6), Vector2(rx - 14, pr.position.y + 20), 1.0)
		_txt(c, bt, Fonts.ui(700), 30 if _best >= 0 else 18, Color.WHITE, Vector2(rx - 14, pr.position.y + (54 if _best >= 0 else 48)), 1.0)
		_txt(c, "%d run%s" % [_runs, "" if _runs == 1 else "s"], Fonts.ui(500), 12, Color(1, 1, 1, 0.6), Vector2(rx - 14, pr.position.y + 72), 1.0)
		var fin: Array = rd.get("finished", [false, false])
		var they := fin.size() == 2 and bool(fin[1 - me()])
		var aw: Array = game.get("away", [])
		var gone := aw.size() == 2 and bool(aw[1 - me()])
		var chip := ("%s's game isn't responding" if gone else "%s has a time" if they else "%s has no time yet") % them_name()
		chip = chip.to_upper()
		var cw := Fonts.mono(600).get_string_size(chip, HORIZONTAL_ALIGNMENT_LEFT, -1, 10).x
		var cr := Rect2(rx - cw - 28, pr.end.y + 8, cw + 28, 28)
		if they and not gone:
			c.draw_rect(cr, _field())
			_txt(c, chip, Fonts.mono(600), 10, FL_INK, Vector2(rx - 14, cr.position.y + 18), 1.0)
		else:
			c.draw_rect(cr, FL_INK)
			c.draw_rect(Rect2(cr.position, Vector2(4, cr.size.y)), _field())
			_txt(c, chip, Fonts.mono(600), 10, Color(1, 1, 1, 0.8), Vector2(rx - 14, cr.position.y + 18), 1.0)
	if phase == "ending":
		_toast_box(c, "Time. Waiting for the results…", vs.y * 0.45)
	if phase == "result":
		_paint_result(c, rd)
	if phase in ["over", "rematch"]:
		_paint_over(c)
	if _toast_t > 0.0 and _toast != "" and phase in ["racing", "over", "rematch"]:
		_toast_box(c, _toast, vs.y * 0.56 if phase == "racing" else vs.y - 70.0)


## The countdown (owner 2026-11-30: "redo the 321"): a plate of 1v1's colour mid-screen, the round and
## city over the count, giant in ink, each number popping in; "vs Kai" before it, GO in the colour on ink.
func _count_plate(c: Control, left: float, cap: String, sub: String) -> void:
	var vs := c.size
	var go := left <= 0.0
	var big := "GO" if go else (str(int(ceil(left))) if left <= 3.0 else "vs %s" % them_name())
	var counting := left <= 3.0
	var pop := 1.0
	if counting and not go:
		var into := 1.0 - fposmod(left, 1.0)  # (0 as the number comes in)
		pop = 1.0 + 0.25 * pow(1.0 - clampf(into / 0.25, 0.0, 1.0), 2.0)
	var fs := int((170 if counting else 72) * pop)
	var fb := Fonts.ui(700)
	var bw := fb.get_string_size(big, HORIZONTAL_ALIGNMENT_LEFT, -1, int(170 if counting else 72)).x
	var sw := Fonts.ui(500).get_string_size(sub, HORIZONTAL_ALIGNMENT_LEFT, -1, 14).x
	var cw := Fonts.mono(500).get_string_size(cap, HORIZONTAL_ALIGNMENT_LEFT, -1, 10).x
	var w := maxf(maxf(bw, sw), cw) + 72
	var h := 268.0 if counting else 196.0
	var r := Rect2((vs.x - w) * 0.5, vs.y * 0.5 - h * 0.5, w, h)
	c.draw_rect(r, FL_INK if go else _field())
	var ink := _field() if go else FL_INK
	var tx := Color.WHITE if go else FL_INK
	_txt(c, cap, Fonts.mono(500), 10, Color(tx, 0.65), Vector2(vs.x * 0.5, r.position.y + 30), 0.5)
	_txt(c, big, fb, fs, ink, Vector2(vs.x * 0.5, r.position.y + h * 0.5 + fs * 0.36), 0.5)
	_txt(c, sub, Fonts.ui(500), 14, Color(tx, 0.75), Vector2(vs.x * 0.5, r.end.y - 22), 0.5)


## A plain note mid-screen (waiting for them to load): ink plate edged in the colour, a line under it.
func _note_plate(c: Control, text: String, sub: String, y: float) -> void:
	var vs := c.size
	var f := Fonts.ui(600)
	var w := maxf(f.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, 22).x, Fonts.ui(500).get_string_size(sub, HORIZONTAL_ALIGNMENT_LEFT, -1, 14).x) + 64
	var h := 92.0 if sub != "" else 64.0
	var r := Rect2((vs.x - w) * 0.5, y - 40, w, h)
	c.draw_rect(r, FL_INK)
	c.draw_rect(Rect2(r.position, Vector2(5, h)), _field())
	_txt(c, text, f, 22, Color.WHITE, Vector2(vs.x * 0.5 + 2, r.position.y + 40), 0.5)
	if sub != "":
		_txt(c, sub, Fonts.ui(500), 14, Color(1, 1, 1, 0.65), Vector2(vs.x * 0.5 + 2, r.position.y + 70), 0.5)


## A note in the round (owner 2026-11-30: "the new best go again popup isnt stylised enough"), in the
## flood family: a new best on a plate of 1v1's colour, the time big in ink with NEW BEST over it and
## "Go again" beside; a run that isn't one on an ink plate edged in the colour, the time big in white,
## the best that stays over it; anything else in white on that ink plate. Slides up and fades in, fades out.
const TOAST_S := 2.5  ## (the round's notes are up this long: _toast_t)


func _toast_box(c: Control, text: String, y: float) -> void:
	var vs := c.size
	var shown := TOAST_S - _toast_t if phase == "racing" and _toast_t <= TOAST_S else 1.0  # (held longer: shown as is)
	var k_in := clampf(shown / 0.22, 0.0, 1.0)
	var k := (1.0 - pow(1.0 - k_in, 3.0)) * (clampf(_toast_t / 0.3, 0.0, 1.0) if phase == "racing" and _toast_t > 0.0 else 1.0)
	if k <= 0.0:
		return
	var dy := (1.0 - k_in) * 18.0
	var parts := text.split(" · ")
	var best := text.begins_with("New best")
	var stays := not best and parts.size() == 2 and (parts[1].begins_with("your best"))
	var cap := ""
	var big := ""
	var side := ""
	if best:
		cap = "NEW BEST SET" if text.begins_with("New best set") else "NEW BEST"
		big = parts[0].replace("New best set ", "").replace("New best ", "")
		side = "Go again"
	elif stays:
		cap = parts[1].to_upper()
		big = parts[0]
	var fill := _field() if best else FL_INK
	var ink := FL_INK if best else Color.WHITE
	if big == "":
		var f := Fonts.ui(600)
		var w := f.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, 18).x
		var r := Rect2((vs.x - w) * 0.5 - 26, y - 32 + dy, w + 52, 50)
		c.draw_rect(r, Color(fill, k))
		c.draw_rect(Rect2(r.position, Vector2(5, r.size.y)), Color(_field(), k))
		_txt(c, text, f, 18, Color(ink, k), Vector2(vs.x * 0.5 + 2, y + dy), 0.5)
		return
	var fb := Fonts.ui(700)
	var bw := fb.get_string_size(big, HORIZONTAL_ALIGNMENT_LEFT, -1, 46).x
	var sw := Fonts.ui(600).get_string_size(side, HORIZONTAL_ALIGNMENT_LEFT, -1, 16).x if side != "" else 0.0
	var cw := Fonts.mono(500).get_string_size(cap, HORIZONTAL_ALIGNMENT_LEFT, -1, 10).x
	var w2 := maxf(bw + (sw + 22.0 if side != "" else 0.0), cw)
	var r2 := Rect2((vs.x - w2) * 0.5 - 30, y - 64 + dy, w2 + 60, 92)
	c.draw_rect(r2, Color(fill, k))
	if not best:
		c.draw_rect(Rect2(r2.position, Vector2(5, r2.size.y)), Color(_field(), k))
	var x := r2.position.x + 30
	_txt(c, cap, Fonts.mono(500), 10, Color(ink, 0.65 * k), Vector2(x + 2, r2.position.y + 24))
	_txt(c, big, fb, 46, Color(ink, k), Vector2(x, r2.position.y + 74))
	if side != "":
		var sx := x + bw + 22
		c.draw_circle(Vector2(sx - 11, r2.position.y + 59), 3.5, Color(ink, k))
		_txt(c, side, Fonts.ui(600), 16, Color(ink, k), Vector2(sx, r2.position.y + 65))


func _dim(c: Control) -> void:
	c.draw_rect(Rect2(Vector2.ZERO, c.size), Color(0.016, 0.02, 0.024, 0.66))


# ---- the in-match screens in the flood family (owner 2026-11-30: "the ui for the 1v1 gamemode like
# match found, in between rounds etc needs to be redesigned to match the rest of the game"): as the 1v1
# lobby, a field in 1v1's colour crossed by an ink band with the big things in it; ink words on the
# field; choices as big rows (the picked one bold); key hints boxed, bottom left ---------------------------

const FL_INK := Color("#0a0c10")  ## (Menu.INK)
const BAND_Y := 92.0
const BAND_H := 140.0


static func _field() -> Color:
	return TitleRing._col(3)  ## 1v1's colour (its quarter of the title ring)


static func _ink(a := 1.0) -> Color:
	return Color(FL_INK, a)


## The field, its head (1v1 · what this is) and the band.
func _flood(c: Control, what: String) -> void:
	c.draw_rect(Rect2(Vector2.ZERO, c.size), _field())
	var x := 43.0
	x += _txt(c, "1v1", Fonts.ui(600), 12, _ink(), Vector2(x, 46)) + 6.0
	_txt(c, "·  " + what, Fonts.ui(400), 12, _ink(0.65), Vector2(x, 46))
	c.draw_rect(Rect2(0, BAND_Y, c.size.x, BAND_H), FL_INK)


## The band's right column (as the lobby's: half way, at least 600 in).
func _rx(c: Control) -> float:
	return maxf(c.size.x * 0.5, 600.0)


## A big row: the picked one bold and big (no dot: owner 2026-11-30). Returns its rect (for the mouse).
func _fl_row(c: Control, text: String, x: float, y: float, on: bool, sub := "") -> Rect2:
	var fs := 34 if on else 24
	var f := Fonts.ui(700 if on else 500)
	var w := _txt(c, text, f, fs, _ink() if on else _ink(0.5), Vector2(x, y + fs * 0.95))
	if on:
		if sub != "":
			_txt(c, sub, Fonts.ui(500), 12, _ink(0.7), Vector2(x + 1, y + fs * 0.95 + 20))
	return Rect2(x - 26, y - 4, maxf(w, 160.0) + 40, 46)


## Key hints bottom left, each key in its box: [["A / D", "Choose"], ...]
func _fl_keys(c: Control, keys: Array) -> void:
	var kx := 43.0
	var y := c.size.y - 47.0
	for kk in keys:
		var k := Pad.prompt(String(kk[0]))
		var kw := Fonts.ui(500).get_string_size(k, HORIZONTAL_ALIGNMENT_LEFT, -1, 11).x
		c.draw_rect(Rect2(kx, y, kw + 12, 17), _ink(0.4), false, 1.0)
		_txt(c, k, Fonts.ui(500), 11, _ink(), Vector2(kx + 6, y + 13))
		kx += kw + 18
		kx += _txt(c, String(kk[1]), Fonts.ui(400), 11, _ink(0.62), Vector2(kx, y + 13)) + 16


## Two round dots in ink, `won` of them filled.
func _ink_pips(c: Control, x: float, y: float, won: int) -> void:
	for i in 2:
		var pp := Vector2(x + 6.0 + i * 16.0, y)
		if i < won:
			c.draw_circle(pp, 5.5, FL_INK)
		else:
			c.draw_arc(pp, 5.0, 0.0, TAU, 24, FL_INK, 1.5, true)


## The round's result: both bests giant in the band (yours white, theirs in red), who took it and
## the score on the field; the replay follows.
func _paint_result(c: Control, rd: Dictionary) -> void:
	var m := me()
	var city := city_name(String(rd.get("city", "")))
	_flood(c, "Round %d · %s" % [_round + 1, city])
	var rx := _rx(c)
	var y0 := BAND_Y
	var w := int(rd.get("winner", -1))
	var b: Array = rd.get("best", [null, null])
	var cols := [[m, "YOU", Color.WHITE, 40.0], [1 - m, them_name().to_upper(), RED.lightened(0.12), rx]]
	for k in 2:
		var i: int = cols[k][0]
		var x: float = cols[k][3]
		var t = b[i] if i < b.size() else null
		if t != null:
			_txt(c, RunStats.fmt(int(t)), Fonts.ui(700), 84, cols[k][2], Vector2(x - 2, y0 + 96))
		else:
			_txt(c, "No finish", Fonts.ui(700), 48, Color(cols[k][2], 0.55), Vector2(x, y0 + 84))
		var cap: String = cols[k][1]
		if w == i:
			cap += " · TAKES IT"
		elif t != null and b[1 - i] != null and int(t) > int(b[1 - i]):
			cap += " · +%.2f S" % ((int(t) - int(b[1 - i])) / 120.0)
		_txt(c, cap, Fonts.mono(500), 9, Color(1, 1, 1, 0.6), Vector2(x + 3, y0 + 124))
	var title := "Round %d is a draw" % (_round + 1) if w < 0 else ("You take round %d" % (_round + 1) if w == m else "%s takes round %d" % [them_name(), _round + 1])
	var y := y0 + BAND_H + 34.0
	_txt(c, title, Fonts.ui(700), 40, _ink(), Vector2(41, y + 38))
	var sc: Array = game.get("score", [0, 0])
	y += 86.0
	_txt(c, "THE MATCH", Fonts.mono(500), 9, _ink(0.6), Vector2(43, y))
	var x := 43.0
	x += _txt(c, "You", Fonts.ui(600), 18, _ink(), Vector2(x, y + 34)) + 8
	_ink_pips(c, x, y + 28, int(sc[m]))
	x += 40
	x += _txt(c, "%d – %d" % [int(sc[m]), int(sc[1 - m])], Fonts.ui(700), 30, _ink(), Vector2(x, y + 38)) + 14
	_ink_pips(c, x, y + 28, int(sc[1 - m]))
	x += 40
	_txt(c, them_name(), Fonts.ui(600), 18, _ink(), Vector2(x, y + 34))
	var secs := ceili(maxf(_replay_at - Time.get_ticks_msec(), 0.0) / 1000.0)
	_txt(c, ("Replay of both runs in %d…" % secs) if secs > 0 else "Loading the replay…", Fonts.ui(500), 14, _ink(0.7), Vector2(43, y + 84))
	var nxt := _round + 1
	if nxt < 3 and int(sc[0]) < 2 and int(sc[1]) < 2:
		_txt(c, "Then round %d%s." % [nxt + 1, " · if needed" if nxt == 2 else ""], Fonts.ui(500), 14, _ink(0.7), Vector2(43, y + 108))


## The match's result: the rounds won giant in the band (yours white, theirs in red) and who won beside
## them; the rounds on the field; Rematch / Main menu as big rows.
var _over_hit: Array = [Rect2(), Rect2()]


func _over_rects() -> Array:
	return _over_hit


func _paint_over(c: Control) -> void:
	var m := me()
	_flood(c, "Match over")
	var rx := _rx(c)
	var y0 := BAND_Y
	var w := int(game.get("winner", -1))
	var sc: Array = game.get("score", [0, 0])
	_txt(c, str(int(sc[m])), Fonts.ui(700), 104, Color.WHITE, Vector2(38, y0 + 96))
	_txt(c, "YOU", Fonts.mono(500), 9, Color(1, 1, 1, 0.6), Vector2(43, y0 + 124))
	_txt(c, str(int(sc[1 - m])), Fonts.ui(700), 104, RED.lightened(0.12), Vector2(270, y0 + 96))
	_txt(c, them_name().to_upper(), Fonts.mono(500), 9, Color(1, 1, 1, 0.6), Vector2(275, y0 + 124))
	var title := "Draw" if w < 0 else ("You win" if w == m else "%s wins" % them_name())
	_txt(c, title, Fonts.ui(700), 40, Color.WHITE, Vector2(rx - 2, y0 + 62))
	var sub := "against %s · %s" % [them_name(), KIND_NAMES.get(String(game.get("kind", "unranked")), "")]
	if game.get("abandoned") != null:
		sub += " · %s left" % ("you" if String(game["abandoned"]).to_lower() == Boards.full_name().to_lower() else them_name())
	var rt = game.get("ratings")
	if rt is Array:
		sub += " · rating %d" % int(rt[m])
	_txt(c, sub, Fonts.ui(500), 15, Color(1, 1, 1, 0.6), Vector2(rx, y0 + 92))
	# Rematch / Main menu, big rows at the left
	var waiting := phase == "rematch"
	var labels := ["Waiting…", "Cancel"] if waiting else ["Rematch", "Main menu"]
	var subs := ["Same opponent, three new cities.", ""]
	var rq = game.get("rematch")
	if not waiting and _they_left():
		subs[0] = "%s has left." % them_name()
	elif waiting:
		subs[0] = "Waiting for %s to take it." % them_name()
	elif rq is Dictionary and String(rq.get("by", "")).to_lower() != Boards.full_name().to_lower():
		subs[0] = "%s wants a rematch." % them_name()
	var y := y0 + BAND_H + 30.0
	for i in 2:
		_over_hit[i] = _fl_row(c, labels[i], 61.0, y + i * 70.0, i == _over_sel, subs[i] if i == _over_sel else "")
	if _over_sel != 0 and subs[0].ends_with("wants a rematch."):
		_txt(c, subs[0], Fonts.ui(600), 13, _ink(), Vector2(62, y + 150))
	# the rounds, at the right
	var cols := [rx, rx + 44, rx + 210, rx + 300, rx + 390]
	y = y0 + BAND_H + 40.0
	var fm := Fonts.mono(500)
	for k in 4:
		_txt(c, ["ROUND", "CITY", "YOU", them_name().to_upper().left(10)][k], fm, 9, _ink(0.6), Vector2(cols[k], y))
	c.draw_rect(Rect2(rx, y + 8, 470, 1), _ink(0.25))
	y += 34
	for r in (game.get("rounds", []) as Array).size():
		var rd: Dictionary = game["rounds"][r]
		if String(rd.get("state", "")) != "done":
			continue
		var b: Array = rd.get("best", [null, null])
		var rw := int(rd.get("winner", -1))
		_txt(c, str(r + 1), fm, 13, _ink(), Vector2(cols[0], y))
		_txt(c, city_name(String(rd.get("city", ""))), Fonts.ui(600), 15, _ink(), Vector2(cols[1], y))
		_txt(c, RunStats.fmt(int(b[m])) if b[m] != null else "no finish", fm, 13, _ink() if rw == m else _ink(0.55), Vector2(cols[2], y))
		_txt(c, RunStats.fmt(int(b[1 - m])) if b[1 - m] != null else "no finish", fm, 13, _ink() if rw == 1 - m else _ink(0.55), Vector2(cols[3], y))
		if rw >= 0:
			var tag := "YOURS" if rw == m else them_name().to_upper().left(10)
			var tw := Fonts.mono(600).get_string_size(tag, HORIZONTAL_ALIGNMENT_LEFT, -1, 9).x
			c.draw_rect(Rect2(cols[4], y - 12, tw + 14, 17), FL_INK)
			_txt(c, tag, Fonts.mono(600), 9, Color.WHITE, Vector2(cols[4] + 7, y + 1))
		y += 32
	_fl_keys(c, [["W / S", "Choose"], ["Enter", "Confirm"], ["Esc", "Main menu"]])


func _over_input(e: InputEvent) -> void:
	var go := -1
	if e is InputEventMouseMotion or (e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT):
		var rs := _over_rects()
		for i in 2:
			if (rs[i] as Rect2).has_point((e as InputEventMouse).position):
				_over_sel = i
				if e is InputEventMouseButton:
					go = i
	elif e is InputEventKey and e.pressed and not e.echo:
		var k := (e as InputEventKey).physical_keycode
		if k in [KEY_A, KEY_LEFT, KEY_W, KEY_UP]:
			_over_sel = 0
		elif k in [KEY_D, KEY_RIGHT, KEY_S, KEY_DOWN]:
			_over_sel = 1
		elif k in [KEY_ENTER, KEY_KP_ENTER, KEY_SPACE]:
			go = _over_sel
		elif k == KEY_ESCAPE:
			go = 1
	elif not (e is InputEventMouseButton):
		return
	get_viewport().set_input_as_handled()  # (every click and scroll: the player under it would grab the mouse)
	if go == 0 and phase == "over":
		rematch()
	elif go == 1:
		done()
	_draw.queue_redraw()


## Over the loading screen: you against them giant in the band (as the lobby), the three cities as
## big rows on the field (this one bold), and the loading at the foot.
func _paint_found(c: Control) -> void:
	if game.is_empty() or _round < 0:
		return
	var m := me()
	var rounds: Array = game.get("rounds", [])
	var sc: Array = game.get("score", [0, 0])
	_flood(c, "Match found" if _round == 0 else "Round %d · you %d – %d %s" % [_round + 1, int(sc[m]), int(sc[1 - m]), them_name()])
	var rx := _rx(c)
	var y0 := BAND_Y
	var kind := String(game.get("kind", "unranked"))
	var line := func(rec: Dictionary, who: String) -> String:
		var b: Dictionary = rec.get(kind, {})
		return (who + (" · %d–%d IN %s" % [int(b.get("wins", 0)), int(b.get("losses", 0)), String(KIND_NAMES.get(kind, "1v1")).to_upper()] if not b.is_empty() else ""))
	_txt(c, Boards.full_name().get_slice("#", 0), Fonts.ui(700), 72, Color.WHITE, Vector2(40, y0 + 88))
	_txt(c, line.call(record, "YOU"), Fonts.mono(500), 9, Color(1, 1, 1, 0.6), Vector2(43, y0 + 124))
	_txt(c, "vs", Fonts.ui(500), 22, Color(1, 1, 1, 0.5), Vector2(rx - 60, y0 + 78))
	_txt(c, them_name(), Fonts.ui(700), 72, RED.lightened(0.12), Vector2(rx, y0 + 88))
	_txt(c, line.call(opp_record, "OPPONENT"), Fonts.mono(500), 9, Color(1, 1, 1, 0.6), Vector2(rx + 3, y0 + 124))
	# the three cities
	var y := y0 + BAND_H + 34.0
	for r in 3:
		var city := String((rounds[r] as Dictionary).get("city", "")) if r < rounds.size() else ""
		var on := r == _round
		var nm := city_name(city) if city != "" else "Picked when it's played"
		var cap := "ROUND %d" % (r + 1) + (" · IF NEEDED" if r == 2 else "")
		if r < _round and r < rounds.size():
			var rw := int((rounds[r] as Dictionary).get("winner", -1))
			cap += " · " + ("YOURS" if rw == m else (them_name().to_upper() + "'S" if rw >= 0 else "DRAW"))
		_txt(c, cap, Fonts.mono(500), 9, _ink(0.6 if on else 0.45), Vector2(62, y))
		_fl_row(c, nm, 61.0, y + 6, on)
		y += 72.0 if on else 60.0
	var mins := int(round(float(game.get("round_ms", 180000)) / 60000.0))
	_txt(c, "First to two rounds · %d minute%s a round · your best run counts" % [mins, "" if mins == 1 else "s"], Fonts.ui(500), 14, _ink(0.7), Vector2(rx, y0 + BAND_H + 52))
	# loading, at the foot: the city and a short segment running along an ink track
	var fy := c.size.y - 64.0
	_txt(c, "LOADING", Fonts.mono(500), 9, _ink(0.6), Vector2(rx, fy - 30))
	var cur := String((rounds[_round] as Dictionary).get("city", "")) if _round < rounds.size() else ""
	_txt(c, city_name(cur) if cur != "" else "", Fonts.ui(700), 22, _ink(), Vector2(rx, fy - 4))
	var tw := minf(420.0, c.size.x - rx - 43.0)
	c.draw_rect(Rect2(rx, fy + 12, tw, 2), _ink(0.2))
	var k := fmod(Time.get_ticks_msec() / 1000.0 * 0.7, 1.0)
	var sx := lerpf(-60.0, tw, k)
	c.draw_rect(Rect2(rx + clampf(sx, 0.0, tw), fy + 11, clampf(60.0, 0.0, tw - clampf(sx, 0.0, tw)), 4), FL_INK)


func _input(e: InputEvent) -> void:
	if asking():
		_ask_input(e)
		return
	if phase in ["over", "rematch"]:
		_over_input(e)


# ---- rejoin or abandon (owner 2026-11-22: "should show rejoin or abandon on load, don't let them
# choose anything else until they decide") ---------------------------------------------------

var pending: Dictionary = {}  ## a match left unfinished (the game closed mid-match): asked on load
var _ask_sel := 0  ## 0 Rejoin, 1 Abandon


## On load: is there a match this account was in? Then ask, and nothing else takes input till then.
func check_on_load() -> void:
	await get_tree().create_timer(1.0).timeout
	if active() or not bool(Boards.call("_can_sync")):
		return
	var body := {"op": "mine", "name": Boards.full_name(), "token": String(Boards.get("_profile").get("token", ""))}
	Boards.call("_req", "/match", HTTPClient.METHOD_POST, JSON.stringify(body), func(code: int, out):
		if code == 200 and out is Dictionary and out.get("match") is Dictionary and not active():
			pending = out["match"]
			_ask_sel = 0
			Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
			_draw.queue_redraw())


func asking() -> bool:
	return not pending.is_empty()


func rejoin() -> void:
	game = pending
	pending = {}
	_offset_ms = float(game.get("now", 0.0)) - Time.get_unix_time_from_system() * 1000.0
	_load_round(int(game.get("round", 0)))


func abandon() -> void:
	var id := String(pending.get("id", ""))
	pending = {}
	_draw.queue_redraw()
	_post({"op": "abandon", "id": id}, func(_c: int, _o):
		game = {}
		_set_phase("idle"))


var _ask_hit: Array = [Rect2(), Rect2()]


func _ask_rects() -> Array:
	return _ask_hit


## A match left unfinished, asked on load: who and how it stands giant in the band; Rejoin / Abandon as
## big rows (nothing else takes input till you pick).
func _paint_ask() -> void:
	var c := _draw
	_flood(c, "Match in progress")
	var y0 := BAND_Y
	var rx := _rx(c)
	var ps: Array = pending.get("players", ["", ""])
	var who := ""
	for p in ps:
		if p != null and String(p).to_lower() != Boards.full_name().to_lower():
			who = String(p).get_slice("#", 0)
	var sc: Array = pending.get("score", [0, 0])
	var mi := 0 if ps.size() > 0 and ps[0] != null and String(ps[0]).to_lower() == Boards.full_name().to_lower() else 1
	_txt(c, "%d – %d" % [int(sc[mi]), int(sc[1 - mi])], Fonts.ui(700), 104, Color.WHITE, Vector2(38, y0 + 96))
	_txt(c, "YOU – %s · ROUND %d" % [who.to_upper(), int(pending.get("round", 0)) + 1], Fonts.mono(500), 9, Color(1, 1, 1, 0.6), Vector2(43, y0 + 124))
	_txt(c, "You left a match", Fonts.ui(700), 34, Color.WHITE, Vector2(rx, y0 + 58))
	var sub := "against %s" % who
	var rds: Array = pending.get("rounds", [])
	var r := int(pending.get("round", 0))
	if r < rds.size() and (rds[r] as Dictionary).get("end_at") != null:
		var left := float(rds[r]["end_at"]) - float(pending.get("now", 0.0))
		if left > 0.0:
			sub += " · %s left in the round" % RunStats.fmt(int(left / 1000.0 * 120.0)).get_slice(".", 0)
	_txt(c, sub, Fonts.ui(500), 15, Color(1, 1, 1, 0.6), Vector2(rx, y0 + 88))
	var y := y0 + BAND_H + 34.0
	_ask_hit[0] = _fl_row(c, "Rejoin", 61.0, y, _ask_sel == 0, "Back into the round where it stands.")
	_ask_hit[1] = _fl_row(c, "Abandon", 61.0, y + 70.0, _ask_sel == 1, "Counts as a loss.")
	_fl_keys(c, [["W / S", "Choose"], ["Enter", "Confirm"]])


## While asking: every key and click is ours (the menu underneath gets nothing).
func _ask_input(e: InputEvent) -> void:
	get_viewport().set_input_as_handled()
	if e is InputEventMouseMotion:
		var rs := _ask_rects()
		for i in 2:
			if (rs[i] as Rect2).has_point((e as InputEventMouseMotion).position):
				_ask_sel = i
	elif e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
		var rs := _ask_rects()
		for i in 2:
			if (rs[i] as Rect2).has_point((e as InputEventMouseButton).position):
				_ask_sel = i
				_ask_go()
	elif e is InputEventKey and e.pressed and not e.echo:
		var k := (e as InputEventKey).physical_keycode
		if k in [KEY_A, KEY_LEFT, KEY_W, KEY_UP, KEY_Q]:
			_ask_sel = 0
		elif k in [KEY_D, KEY_RIGHT, KEY_S, KEY_DOWN, KEY_E]:
			_ask_sel = 1
		elif k in [KEY_ENTER, KEY_KP_ENTER, KEY_SPACE]:
			_ask_go()
	_draw.queue_redraw()


func _ask_go() -> void:
	if _ask_sel == 0:
		rejoin()
	else:
		abandon()
