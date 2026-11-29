extends Node
## Autoload "Coop": co-op free run (owner 2026-11-22: "regular co-op parkour: you choose a map and
## just run it over and over with a friend ... the map doesn't end when someone finishes"; "peer to
## peer co-op"; "it can be more than 2"). Up to six players, each connected directly to every other
## (CoopLink: WebRTC in the browser; the board server only introduces them, lib/coop.js). Each runs
## the level on their own; a finish puts you back on the line; the others show as live runners with
## their names; a panel keeps everyone's last and best. Ghost-only: no contact.
## Whoever starts a session goes straight into its level; friends join with the code at any time
## (whoever joins later makes the offers to everyone already in). The tree pauses under menus; this
## keeps going (PROCESS_MODE_ALWAYS), so you don't freeze for the others when you open pause.

signal changed

const Knockout := preload("res://scripts/net/knockout.gd")
var ko: Knockout  ## Knockout (a lobby option): rounds of races, the last one in each is out

## 10 a second, drawn along a curve through them (owner 2026-11-23: "do 10 with the curve"; 20 was
## the same to look at and twice the messages through the relay).
const SEND_HZ := 10.0
## Standing still (menus, pause, the start line, after a finish): this often instead, the same place
## again only to say we're still here (owner 2026-11-23: fewer messages through the relay).
const IDLE_HZ := 2.0
const DELAY_MS := 150.0  ## others are drawn this far behind their newest packet (one gap and some to spare)
const SNAP_SPEED := 60.0  ## m/s: faster than anyone runs between two packets is a jump back to the line: no slide
const POLL := 2.0  ## s between asks for new members and their offers and answers, while someone's connecting
## ...and once everyone's connected: the member list only changes when someone joins or is removed
## (owner 2026-11-23: a joiner can wait up to this to show up; 100 two-player rooms at 2 s would
## run through the server's monthly calls in hours). Play goes between the players, not through this.
const POLL_IDLE := 10.0
const CONNECT_S := 45.0  ## give up on a friend's connection after this (the desktop's relay can take ~20 s)
const SILENT_S := 8.0  ## nothing from a connected friend this long: they've gone
const AWAY_S := 600.0  ## ...unless they said they'd switched tabs (a hidden tab's game doesn't run)
const GHOST_MAX := 60000  ## characters of a best run's ghost, sent to the others
const ME := Color("#7ee8dc")
const COLORS := [Color("#ffd21f"), Color("#8f55ff"), Color("#e01a2b"), Color("#f2f2f2"), Color("#ff8a3d")]


## One friend: their connection, their runner, their times.
class Peer:
	extends RefCounted
	var name := ""
	var link  ## CoopLink.Rtc or CoopLink.Loop
	var offering := false  ## we made the offer (we joined after them)
	var state := "connecting"  ## connecting, open, failed
	var sent_sig := false
	var took_sig := false
	var since := 0  ## ms we started connecting
	var sig_n := ""  ## this attempt's id (our offer's, or the offer we answered)
	var runner: GhostRunner
	var color := Color.WHITE
	var buf: Array = []  ## [sender ms, pos, yaw, state]
	var recv_ms := 0.0
	var their_ms := 0.0
	var best := -1
	var last := -1
	var cos: Dictionary = {}  ## their equipped cosmetics (ids), from their hello
	var runs := 0
	var away := false  ## their tab's hidden: their game's paused, they're still in
	var ghost: Dictionary = {}  ## their best run (GhostCodec, decoded)
	var ghost_ticks := -1


var phase := "idle"  ## idle, joining, lobby, playing
var session: Dictionary = {}  ## {id, host, level, members: [{name, at}]}
var error := ""
var peers: Dictionary = {}  ## lower-case name -> Peer
var level: Level
var my_best := -1
var my_last := -1
var my_runs := 0
var _my_at := 0.0  ## when we joined (server ms): who's older decides who offers
var _send_t := 0.0
var _sent: Array = []  ## the last position packet's [pos, yaw, state]: unchanged since, we're standing still
var _poll_t := 0.0
var _busy := false
var _ice = null  ## the relay's servers and logins for this session (lib/coop.js), or null: direct
var _local := false  ## a test session over loopback links: no server
var _my_ghost := ""  ## our best run's ghost (GhostCodec text), for whoever joins later
var ghost_rev := 0  ## bumps when the session's best ghost changes (GhostRun follows it)
var _last_frame := 0  ## ms: the last frame we ran (a long gap: we were frozen, not them)
var _vis_cb: JavaScriptObject
var _toast := ""
var _toast_t := 0.0
var _ui: CanvasLayer
var _draw: Control


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	_ui = CanvasLayer.new()
	_ui.layer = 39
	add_child(_ui)
	_draw = Control.new()
	_draw.set_anchors_preset(Control.PRESET_FULL_RECT)
	_draw.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_ui.add_child(_draw)
	_draw.draw.connect(_paint)
	ko = Knockout.new()
	ko.coop = self
	add_child(ko)
	if OS.has_feature("web"):
		# (owner 2026-11-22: a friend who switches tabs shouldn't drop: their game pauses with the tab,
		# so it says so as it hides; this runs from the page's own event, the game loop's stopped)
		_vis_cb = JavaScriptBridge.create_callback(func(_args):
			var doc := JavaScriptBridge.get_interface("document")
			_on_visibility(bool(doc.hidden)))
		JavaScriptBridge.get_interface("document").addEventListener("visibilitychange", _vis_cb)


## The tab hid (our game's about to stop) or came back.
func _on_visibility(hidden: bool) -> void:
	if phase != "playing":
		return
	for p in connected():
		_send_to(p, 1, {"t": "away" if hidden else "back"})
		p.link.call("poll")
	if not hidden:
		_unfreeze()


## We were frozen (a hidden tab, a long load): their silence was ours, not theirs.
func _unfreeze() -> void:
	var now := Time.get_ticks_msec()
	for p in peers.values():
		(p as Peer).recv_ms = now


func active() -> bool:
	return phase != "idle"


func playing() -> bool:
	return phase == "playing"


func code() -> String:
	return String(session.get("id", ""))


## Can this build connect directly at all? (the browser: yes)
func available() -> bool:
	return CoopLink.available()


func connected() -> Array:
	return peers.values().filter(func(p: Peer): return p.state == "open")


# ---- the board server --------------------------------------------------------------------------

func _post(body: Dictionary, done: Callable) -> void:
	body["name"] = Boards.full_name()
	body["token"] = String(Boards.get("_profile").get("token", ""))
	Boards.call("_req", "/match", HTTPClient.METHOD_POST, JSON.stringify(body), func(c: int, out):
		var op := String(body.get("op", ""))
		# (only what you did yourself says so on the Co-op screen; a background ask that missed once
		# tries again by itself, and its note mustn't linger there after you leave)
		var yours := op in ["coop_new", "coop_join", "coop_lock", "coop_kick"]
		if c != 200:
			var why := String(out.get("error", "can't reach the server")) if out is Dictionary else "can't reach the server"
			if yours:
				error = why
			print("COOP %s -> %d %s" % [op, c, why])  # (in the browser console)
		elif yours:
			error = ""
		done.call(c, out if out is Dictionary else {}))


## Start a session on `path` and go into it: a code for friends to join with.
func host(path: String) -> void:
	_reset()
	_set_phase("joining")
	_post({"op": "coop_new", "level": path}, func(c: int, out: Dictionary):
		if c != 200:
			_set_phase("idle")
			return
		_ice = out.get("ice", null)
		_enter(out.get("coop", {})))


## Open a lobby (owner 2026-11-23: "make new ui for coop"): a code for friends; everyone waits, and
## connects, while the host picks the level and the shift limit; Start puts everyone in.
func host_lobby() -> void:
	_reset()
	_set_phase("joining")
	_post({"op": "coop_new", "lobby": true, "level": ""}, func(c: int, out: Dictionary):
		if c != 200:
			_set_phase("idle")
			return
		_ice = out.get("ice", null)
		_enter(out.get("coop", {})))


func in_lobby() -> bool:
	return phase == "lobby"


## The host sets the lobby up: a level ("" a random city of `style`) and a shift limit.
func setup(path: String, style: String, shifts: int) -> void:
	if not in_lobby() or not is_host():
		return
	session["level"] = path
	session["style"] = style
	session["shifts"] = shifts
	changed.emit()
	_post({"op": "coop_setup", "id": code(), "level": path, "style": style, "shifts": shifts}, func(c: int, out: Dictionary):
		if c == 200 and in_lobby():
			_meet(out.get("coop", {})))


## The host starts: everyone loads the level (`path`: the random city's picked by now).
func start(path: String) -> void:
	if not in_lobby() or not is_host() or not _level_ok(path):
		return
	ko.fixed_path = String(session.get("level", ""))  # (Knockout: the lobby's pick, or "" a random city each round)
	_post({"op": "coop_start", "id": code(), "level": path, "style": String(session.get("style", "")), "shifts": int(session.get("shifts", 0))},
		func(c: int, out: Dictionary):
			if c == 200 and in_lobby():
				_begin(out.get("coop", {})))


## The lobby's over (Start): into the level.
func _begin(co: Dictionary) -> void:
	session.merge(co, true)
	_set_phase("playing")
	ko.on_begin()
	_toast = "Co-op · code %s" % code()
	_toast_t = 4.0
	var path := String(session.get("level", ""))
	var lv := _find_level()
	if lv and lv.route_path() == path:
		level_ready(lv)
		lv.restart()
	elif path != "":
		_load(path)


func join(code_text: String) -> void:
	_reset()
	_set_phase("joining")
	_post({"op": "coop_join", "id": code_text.strip_edges().to_upper()}, func(c: int, out: Dictionary):
		if c != 200:
			_set_phase("idle")
			return
		var co: Dictionary = out.get("coop", {})
		if bool(co.get("started", true)) and not _level_ok(String(co.get("level", ""))):
			error = "that session's level isn't in this version of the game"
			_set_phase("idle")
			return
		_ice = out.get("ice", null)
		_enter(co))


func _enter(co: Dictionary) -> void:
	session = co
	for m in co.get("members", []):
		if String(m.get("name", "")).to_lower() == Boards.full_name().to_lower():
			_my_at = float(m.get("at", 0.0))
	if not bool(co.get("started", true)):
		_set_phase("lobby")  # (wait for the host's Start; the others connect meanwhile)
		_meet(co)
		_poll_t = 0.0
		return
	_set_phase("playing")
	_toast = "Co-op · code %s" % code()
	_toast_t = 4.0
	_meet(co)
	_poll_t = 0.0
	var path := String(co.get("level", ""))
	var lv := _find_level()
	if lv and lv.route_path() == path:
		level_ready(lv)
	elif path != "":
		_load(path)


## A test session: friends over loopback links, no server. links: {name: link}.
func use_links(sess: Dictionary, links: Dictionary) -> void:
	_reset()
	_local = true
	session = sess
	_set_phase("playing")
	for n in links:
		add_peer(String(n), links[n])


## A friend already connected (the test's loopback, or a link made elsewhere).
func add_peer(n: String, l) -> Peer:
	var p := Peer.new()
	p.name = n
	p.link = l
	p.since = Time.get_ticks_msec()
	p.took_sig = true
	p.sent_sig = true
	p.color = COLORS[peers.size() % COLORS.size()]
	peers[n.to_lower()] = p
	return p


func leave() -> void:
	for p in peers.values():
		_send_to(p, 1, {"t": "bye"})
		p.link.call("poll")
		p.link.call("close")
		_drop_runner(p)
	if not _local and code() != "":
		_post({"op": "coop_leave", "id": code()}, func(_c: int, _o: Dictionary): pass)
	_reset()
	_set_phase("idle")


func _reset() -> void:
	for p in peers.values():
		_drop_runner(p)
	peers = {}
	session = {}
	error = ""
	_local = false
	_ice = null
	_sent = []
	race = {}
	end_spectate()
	my_best = -1
	my_last = -1
	my_runs = 0
	if ko:
		ko.st = {}
		ko.cfg = {"mode": "free", "twists": true}
		ko.fixed_path = ""


func _set_phase(p: String) -> void:
	phase = p
	changed.emit()


## A level named by the session must be one of ours (another player picked it).
## Only the game's own levels and cities: a friend's game says which, and a modified one could name
## any scene in the pack (security audit 2026-11-23).
func _level_ok(path: String) -> bool:
	if path.contains(".."):
		return false
	var city := RegEx.create_from_string("^res://data/maps/city_[0-9]+_[a-z_]+\\.json$")
	if city.search(path) != null:
		return true  # (cities come in bundles on the web: not on disk till fetched)
	for r in Level.routes_list():
		if String((r as Dictionary).get("path", "")) == path:
			return true
	return false


# ---- meeting the others: offers and answers through the server ---------------------------------

## The member list and the signals sent to us: new friends, dropped friends, offers, answers.
func _meet(co: Dictionary) -> void:
	if co.has("host"):
		session["host"] = co["host"]
		session["locked"] = bool(co.get("locked", false))
	var listed := false
	for m in co.get("members", []):
		if String(m.get("name", "")).to_lower() == Boards.full_name().to_lower():
			listed = true
	if not listed and co.has("members") and phase in ["playing", "lobby"] and not _local:
		_removed()  # (the host removed us: off the list)
		return
	if phase == "lobby":
		# (the host's own picks are the truth here: an answer to an ask sent before a click would put
		# the old pick back, and the chips flicked back and forth; owner 2026-11-24)
		if not is_host():
			session["level"] = co.get("level", session.get("level", ""))
			session["style"] = co.get("style", session.get("style", ""))
			session["shifts"] = co.get("shifts", session.get("shifts", 0))
		session["members"] = co.get("members", session.get("members", []))
		if bool(co.get("started", false)) and not is_host():
			_begin(co)  # (the host pressed Start)
			return
		changed.emit()
	var lvl := String(co.get("level", ""))
	if phase == "playing" and lvl != "" and not session.is_empty() and lvl != String(session.get("level", "")) and _level_ok(lvl) and not ko.active():
		_switch_to(lvl)  # (someone switched and we missed the word)
	var names := {}
	for m in co.get("members", []):
		var n := String(m.get("name", ""))
		if n == "" or n.to_lower() == Boards.full_name().to_lower():
			continue
		names[n.to_lower()] = true
		if not peers.has(n.to_lower()):
			var p := Peer.new()
			p.name = n
			p.since = Time.get_ticks_msec()
			p.color = COLORS[peers.size() % COLORS.size()]
			# (whoever joined later offers)
			p.offering = _my_at > float(m.get("at", 0.0))
			p.link = CoopLink.Rtc.new(_ice)
			if p.link.call("failed"):
				p.state = "failed"
			elif p.offering:
				p.link.call("offer")
			peers[n.to_lower()] = p
	for k in peers.keys():
		if not names.has(k):
			# (off the list: left, or removed by the host)
			_drop(peers[k], "%s left" % (peers[k] as Peer).name if (peers[k] as Peer).state == "open" else "")
	for g in co.get("sigs", []):
		var p: Peer = peers.get(String(g.get("from", "")).to_lower())
		if p == null:
			continue
		var gn := String(g.get("n", ""))
		if String(g.get("kind", "")) == "offer" and not p.offering:
			if p.took_sig and gn != p.sig_n and p.state == "connecting":
				# (they started over: a fresh link for their new offer; co-op stuck on "connecting")
				p.link = CoopLink.Rtc.new(_ice)
				p.sent_sig = false
				p.took_sig = false
				p.since = Time.get_ticks_msec()
			if p.took_sig:
				continue
			p.took_sig = true
			p.sig_n = gn
			p.link.call("take_offer", String(g.get("sdp", "")), g.get("cands", []))
			_log(p, "got their offer (%d candidates)" % (g.get("cands", []) as Array).size())
		elif String(g.get("kind", "")) == "answer" and p.offering and not p.took_sig and p.sent_sig:
			if gn != "" and gn != p.sig_n:
				continue  # (an answer to an older offer of ours; "": an older game's, taken as before)
			p.took_sig = true
			p.link.call("take_answer", String(g.get("sdp", "")), g.get("cands", []))
			_log(p, "got their answer (%d candidates)" % (g.get("cands", []) as Array).size())


func _send_signals() -> void:
	for p in peers.values():
		var pr: Peer = p
		if pr.state != "connecting" or pr.sent_sig or not (pr.link is CoopLink.Rtc):
			continue
		if not pr.offering and not pr.took_sig:
			continue  # (the answer comes after their offer)
		var sig: Dictionary = pr.link.local_signal()
		if sig.is_empty():
			continue
		pr.sent_sig = true
		_log(pr, "sending our %s (%d candidates)" % [sig["kind"], (sig["cands"] as Array).size()])
		if pr.offering:
			pr.sig_n = "%x%x" % [randi(), Time.get_ticks_usec() & 0xffffff]  # (this attempt's id)
		_post({"op": "coop_sig", "id": code(), "to": pr.name, "kind": sig["kind"], "sdp": sig["sdp"], "cands": sig["cands"], "n": pr.sig_n},
			func(c: int, _o: Dictionary):
				if c != 200:
					pr.sent_sig = false)


# ---- each frame --------------------------------------------------------------------------------

func _process(dt: float) -> void:
	_toast_t = maxf(_toast_t - dt, 0.0)
	_draw.queue_redraw()
	if phase != "playing" and phase != "lobby":
		return
	var fnow := Time.get_ticks_msec()
	if _last_frame > 0 and fnow - _last_frame > 1500:
		_unfreeze()
	_last_frame = fnow
	_poll_t -= dt
	if not _local and _poll_t <= 0.0 and not _busy:
		_poll_t = poll_wait()
		_busy = true
		_post({"op": "coop_state", "id": code()}, func(c: int, out: Dictionary):
			_busy = false
			if c == 200 and phase in ["playing", "lobby"]:
				_meet(out.get("coop", {})))
	_send_signals()
	if phase == "lobby":
		for p in peers.values():
			var lp: Peer = p
			lp.link.call("poll")
			if lp.state == "connecting" and lp.link.call("is_open"):
				lp.state = "open"
				lp.recv_ms = Time.get_ticks_msec()
				_send_to(lp, 1, {"t": "hi", "name": Boards.full_name(), "best": my_best, "last": my_last, "cos": Cosmetics.equipped})
				ko.on_open(lp)
				changed.emit()
			elif lp.state == "open":
				for pk in lp.link.call("recv"):  # (only the host's Knockout word counts here: the rest waits)
					if int(pk[0]) == 1 and phase == "lobby":
						var js := JSON.new()
						if js.parse((pk[1] as PackedByteArray).get_string_from_utf8()) == OK and js.data is Dictionary \
								and String(js.data.get("t", "")).begins_with("ko"):
							ko.take(lp.name, js.data)
		return
	if not is_instance_valid(level):
		level = null
		var lv := _find_level()
		if lv and lv.route_path() == String(session.get("level", "")):
			level_ready(lv)
	var now := Time.get_ticks_msec()
	for p in peers.values():
		var pr: Peer = p
		pr.link.call("poll")
		if pr.state == "connecting":
			if pr.link.call("is_open"):
				pr.state = "open"
				pr.recv_ms = now
				_send_to(pr, 1, {"t": "hi", "name": Boards.full_name(), "best": my_best, "last": my_last, "cos": Cosmetics.equipped})
				if _my_ghost != "":
					_send_to(pr, 1, {"t": "ghost", "ticks": my_best, "g": _my_ghost})
				ko.on_open(pr)
				_log(pr, "open after %.1f s" % ((now - pr.since) / 1000.0))
				_toast = "%s is here" % pr.name
				_toast_t = 3.0
				changed.emit()
			elif pr.link.call("failed") or now - pr.since > int(CONNECT_S * 1000.0):
				_log(pr, "gave up after %.0f s" % ((now - pr.since) / 1000.0))
				_drop(pr, ("Couldn't connect to %s." if _ice else "Couldn't connect to %s directly. Some networks (school, work, some hotspots) block it.") % pr.name)
			continue
		if pr.state != "open":
			continue
		for pk in pr.link.call("recv"):
			_take(pr, int(pk[0]), pk[1])
		if pr.state == "open" and (pr.link.call("failed") or now - pr.recv_ms > (AWAY_S if pr.away else SILENT_S) * 1000.0):
			_drop(pr, "%s left" % pr.name)
	if phase != "playing":
		return
	_send_t -= dt
	if _send_t <= 0.0 and is_instance_valid(level) and level.player:
		var pl := level.player
		var st := GhostCodec.state_byte(pl.move_state, pl.crouched, Dims.dim())
		var still := not _sent.is_empty() and pl.global_position.distance_to(_sent[0]) < 0.01 \
			and absf(angle_difference(pl.yaw, float(_sent[1]))) < 0.01 and st == int(_sent[2])
		# (standing still: the last one said it; another only every 1 / IDLE_HZ)
		if not (still and _send_t > 1.0 / SEND_HZ - 1.0 / IDLE_HZ):
			_send_t = 1.0 / SEND_HZ
			_sent = [pl.global_position, pl.yaw, st]
			var b := PackedByteArray()
			b.resize(21)
			b.encode_u32(0, Time.get_ticks_msec())
			b.encode_float(4, pl.global_position.x)
			b.encode_float(8, pl.global_position.y)
			b.encode_float(12, pl.global_position.z)
			b.encode_float(16, pl.yaw)
			b.encode_u8(20, st)
			for p in connected():
				if not (p as Peer).away:  # (a hidden tab's game isn't running: nothing to draw them with)
					(p as Peer).link.call("send", 0, b)
	for p in connected():
		_show(p, dt)
	_race_tick(dt)
	_spectate_tick(dt)


## A line in the log about a friend's connection (godot.log: the desktop's co-op, diagnosed from a
## player's log; no addresses in it).
func _log(p: Peer, what: String) -> void:
	var inf: String = p.link.call("info") if p.link is CoopLink.Rtc else ""
	print("COOP %s: %s  [%s%s]" % [p.name, what, inf, ", relay" if _ice else ", direct"])


func _drop(p: Peer, note: String) -> void:
	p.state = "failed"
	p.link.call("close")
	_drop_runner(p)
	peers.erase(p.name.to_lower())
	ko.on_drop(p.name)
	if note != "":
		_toast = note
		_toast_t = 5.0 if note.length() > 30 else 3.0
	changed.emit()


func _find_level() -> Level:
	var cur := get_tree().current_scene
	if cur == null:
		return null
	if cur is Level:
		return cur
	for n in cur.find_children("*", "Node3D", true, false):
		if n is Level and not (n.get_parent() is MapEditor):
			return n
	return null


var last_load := ""  ## (a test session doesn't change scenes: the level it would load)


func _load(path: String) -> void:
	if _local:
		last_load = path
		return
	# (a long load stops our game: the others hear we're away, not gone; "back" once it's in)
	for p in connected():
		_send_to(p, 1, {"t": "away"})
		(p as Peer).link.call("poll")
	var ld := get_node_or_null(^"/root/Loading")
	if ld:
		await ld.begin(("Co-op · " + Versus.city_name(path)) if path.contains("/city_") else "Co-op")
	get_tree().paused = false
	if path.ends_with(".json"):
		MapPlay.pending = path
		get_tree().change_scene_to_file.call_deferred("res://scenes/map_play.tscn")
	else:
		get_tree().change_scene_to_file.call_deferred(path)


## Level._ready once its warm-up's done (or found here): the others' runners go in.
func level_ready(lv: Level) -> void:
	if phase != "playing":
		return
	level = lv
	if lv.menu:
		lv.menu.set("_at_title", false)
	for p in peers.values():
		_drop_runner(p)
		if (p as Peer).state == "open" and not _local:
			_send_to(p, 1, {"t": "back"})
	ko.on_level_ready()


func _drop_runner(p: Peer) -> void:
	if is_instance_valid(p.runner):
		p.runner.queue_free()
	p.runner = null


func _take(p: Peer, ch: int, data: PackedByteArray) -> void:
	p.recv_ms = Time.get_ticks_msec()
	if ch == 0:
		p.away = false
	if ch == 0:
		if data.size() != 21:
			return
		var ms := float(data.decode_u32(0))
		var pos := Vector3(data.decode_float(4), data.decode_float(8), data.decode_float(12))
		var yaw := data.decode_float(16)
		if not (pos.is_finite() and is_finite(yaw)) or pos.length() > 100000.0:
			return
		if not p.buf.is_empty() and ms <= float(p.buf[-1][0]):
			return  # (late: the channel's unordered)
		p.buf.append([ms, pos, yaw, data.decode_u8(20)])
		if p.buf.size() > 40:
			p.buf = p.buf.slice(p.buf.size() - 40)
		p.their_ms = ms
		return
	var js := JSON.new()
	if js.parse(data.get_string_from_utf8()) != OK or not (js.data is Dictionary):
		return  # (not ours: ignored quietly)
	var ev: Dictionary = js.data
	match String(ev.get("t", "")):
		"hi":
			if ev.get("cos") is Dictionary:
				var c := {}
				for slot in ["glove", "watch", "hat"]:
					var id := String((ev["cos"] as Dictionary).get(slot, ""))
					if Cosmetics.ITEMS.has(id) and String(Cosmetics.ITEMS[id]["kind"]) == slot:
						c[slot] = id  # (only items this game knows, each in its own slot)
				p.cos = c
				if p.runner:
					p.runner.set_cosmetics(c)
			for k in ["best", "last"]:
				var v := int(ev.get(k, -1))
				if v > 0 and v < 120 * 60 * 30:
					p.set(k, v)
		"fin":
			var tk := int(ev.get("ticks", 0))
			if racing() and int(ev.get("race", 0)) == int(race["id"]) and tk > 0 and tk < 120 * 60 * 30:
				_race_fin(p.name, tk)
			if tk > 0 and tk < 120 * 60 * 30:
				p.last = tk
				p.runs += 1
				if p.best < 0 or tk < p.best:
					p.best = tk
					_toast = "%s set a best: %s" % [p.name, RunStats.fmt(tk)]
					_toast_t = 3.0
		"bye":
			_drop(p, "%s left" % p.name)
		"race":
			# (the host started a race: everyone on the line, 3-2-1. Only the host's word counts)
			if (p.name.to_lower() == String(session.get("host", "")).to_lower() and not ko.active()) or (ko.active() and ko.is_boss(p.name)):
				_begin_race(int(ev.get("id", 0)), p.name)
		"removed":
			# (the host removed someone: at once, not at the next ask of the server. Only the host's word counts)
			if p.name.to_lower() != String(session.get("host", "")).to_lower():
				return
			var who := String(ev.get("who", "")).to_lower()
			if who == Boards.full_name().to_lower():
				_removed()
			elif peers.has(who):
				_drop(peers[who], "%s was removed" % (peers[who] as Peer).name)
		"away":
			p.away = true
		"back":
			p.away = false
		"ghost":
			var gtext := String(ev.get("g", ""))
			var gt := int(ev.get("ticks", 0))
			if gtext.length() <= GHOST_MAX and gt > 0:
				var gd := GhostCodec.decode(gtext)
				if not gd.is_empty():
					p.ghost = gd
					p.ghost_ticks = gt
					ghost_rev += 1
		"ko", "ko_cfg", "ko_ready", "ko_end":
			ko.take(p.name, ev)
		"level":
			var path := String(ev.get("path", ""))
			if path != String(session.get("level", "")) and _level_ok(path) and not ko.active():
				_toast = "%s switched to %s" % [p.name, _level_name(path)]
				_toast_t = 3.0
				_switch_to(path)


func _send_to(p: Peer, ch: int, ev: Dictionary) -> void:
	p.link.call("send", ch, JSON.stringify(ev).to_utf8_buffer())


## A friend's runner, drawn DELAY_MS behind their newest packet (between the two around it).
func _show(p: Peer, dt: float) -> void:
	if not is_instance_valid(level) or p.buf.is_empty():
		return
	if not is_instance_valid(p.runner):
		p.runner = GhostRunner.new()
		p.runner.tint = p.color
		level.add_child(p.runner)
		p.runner.set_tag(p.name)
		p.runner.set_cosmetics(p.cos)
	p.runner.want_visible = not p.away and ko.racing_name(p.name.to_lower())  # (knocked out: off the course)
	var t := p.their_ms + (Time.get_ticks_msec() - p.recv_ms) - DELAY_MS
	var smp := sample(p.buf, t)
	# their runner in the gear they're in (owner 2026-11-24: "coop ghosts dont show their gear"),
	# as replays show it; their name says who
	if smp.has("state"):
		p.runner.set_tint(Tuning.band_color(GhostCodec.gear_of(int(smp["state"]))))
	p.runner.show_at(smp, get_viewport().get_camera_3d(), dt)


## Where a friend was at their time t (ms), from their packets [ms, pos, yaw, state] (oldest first):
## between the two around t, along a curve that leaves and arrives at the speed the packets either
## side say (Catmull-Rom); `curve` false: a straight line (the old way). A jump (restart) snaps.
static func sample(buf: Array, t: float, curve := true) -> Dictionary:
	var i := 0
	for k in buf.size():
		if float(buf[k][0]) <= t:
			i = k
	var a: Array = buf[i]
	var b: Array = buf[mini(i + 1, buf.size() - 1)]
	var span := maxf(float(b[0]) - float(a[0]), 1.0)
	var w := clampf((t - float(a[0])) / span, 0.0, 1.0)
	var pa: Vector3 = a[1]
	var pb: Vector3 = b[1]
	var sec := span / 1000.0
	var vel := (pb - pa) / sec if b != a else Vector3.ZERO
	var pos := pa.lerp(pb, w)
	if vel.length() > SNAP_SPEED:
		pos = pb if w > 0.0 else pa
		vel = Vector3.ZERO
	elif curve and b != a:
		# (the speed at each end: from the packets either side of it, when they're there and not a jump)
		var va := vel
		var vb := vel
		if i > 0:
			var z: Array = buf[i - 1]
			var d := (pb - (z[1] as Vector3)) / maxf((float(b[0]) - float(z[0])) / 1000.0, 0.001)
			if d.length() <= SNAP_SPEED:
				va = d
		if i + 2 < buf.size():
			var c: Array = buf[i + 2]
			var d := ((c[1] as Vector3) - pa) / maxf((float(c[0]) - float(a[0])) / 1000.0, 0.001)
			if d.length() <= SNAP_SPEED:
				vb = d
		var w2 := w * w
		var w3 := w2 * w
		pos = pa * (2 * w3 - 3 * w2 + 1) + va * sec * (w3 - 2 * w2 + w) + pb * (-2 * w3 + 3 * w2) + vb * sec * (w3 - w2)
		vel = (pa * (6 * w2 - 6 * w) + va * sec * (3 * w2 - 4 * w + 1) + pb * (-6 * w2 + 6 * w) + vb * sec * (3 * w2 - 2 * w)) / sec
	return {"pos": pos, "yaw": lerp_angle(float(a[2]), float(b[2]), w), "state": int(b[3] if w > 0.5 else a[3]),
		"vel": vel, "done": false}


## A finish (scripts/ghost/ghost_run.gd): onto the panel, to everyone, and back on the line.
func finished(ticks: int, ghost := "") -> void:
	if phase != "playing":
		return
	my_last = ticks
	my_runs += 1
	Cosmetics.on_coop(code())  # (a case for running with friends, once a session a day)
	if my_best < 0 or ticks < my_best:
		my_best = ticks
		_toast = "New best %s" % RunStats.fmt(ticks)
		if ghost != "" and ghost.length() <= GHOST_MAX:
			_my_ghost = ghost
			ghost_rev += 1
			for p in connected():
				_send_to(p, 1, {"t": "ghost", "ticks": ticks, "g": ghost})
	else:
		_toast = "%s · your best stays %s" % [RunStats.fmt(ticks), RunStats.fmt(my_best)]
	_toast_t = 2.5
	var in_race := racing() and bool(race.get("went", false)) and not (race["fins"] as Dictionary).has(Boards.full_name().to_lower()) and not ko.me_out()
	for p in connected():
		_send_to(p, 1, {"t": "fin", "ticks": ticks, "race": int(race["id"]) if in_race else 0})
	if in_race:
		_race_fin(Boards.full_name(), ticks)
		# (done: watch whoever's still running, and the race ends by itself)
		get_tree().create_timer(1.2).timeout.connect(func():
			if racing() and phase == "playing":
				spectate(""))
		return
	get_tree().create_timer(1.2).timeout.connect(func():
		if phase == "playing" and is_instance_valid(level) and not get_tree().paused and not racing() and ko.stage() not in ["card", "won"]:
			level.restart())


## The host can lock the code (no one new joins) and remove someone (audit 2026-11-23).
func is_host() -> bool:
	return String(session.get("host", "")).to_lower() == Boards.full_name().to_lower()


func locked() -> bool:
	return bool(session.get("locked", false))


func set_locked(on: bool) -> void:
	if not is_host() or _local:
		return
	_post({"op": "coop_lock", "id": code(), "locked": on}, func(c: int, out: Dictionary):
		if c == 200:
			_meet(out.get("coop", {}))
			_toast = "Locked: no one new can join" if on else "Unlocked: the code works again"
			_toast_t = 3.0
		changed.emit())


func remove(who: String) -> void:
	if not is_host() or _local:
		return
	_post({"op": "coop_kick", "id": code(), "who": who}, func(c: int, out: Dictionary):
		if c == 200:
			tell_removed(who)
			_toast = "%s was removed" % who
			_toast_t = 3.0
			# (a moment for the word to reach them before their link closes)
			get_tree().create_timer(0.5).timeout.connect(func():
				if phase == "playing":
					_meet(out.get("coop", {})))
		changed.emit())


## Everyone hears from the host that `who` is out: they go, the rest drop their runner, at once.
## (The server's ban is what keeps them out; this is so it doesn't wait for the next ask.)
func tell_removed(who: String) -> void:
	for p in connected():
		_send_to(p, 1, {"t": "removed", "who": who})


func _removed() -> void:
	var note := "You were removed from the co-op session."
	leave()
	error = note
	_toast = note
	_toast_t = 5.0


## Seconds till the next ask of the server: quick while anyone's connecting, slow once all are in.
func poll_wait() -> float:
	if phase == "lobby":
		return POLL  # (the lobby: the host's changes and Start show quickly)
	for p in peers.values():
		if (p as Peer).state == "connecting":
			return POLL
	return POLL_IDLE


## The run to race: the session's best, when a friend holds it ({name, ticks, ghost} or {}).
func best_ghost() -> Dictionary:
	var out := {}
	var bar := my_best if my_best > 0 else 1 << 30
	for p in connected():
		var pr: Peer = p
		if not pr.ghost.is_empty() and pr.ghost_ticks > 0 and pr.ghost_ticks < bar:
			bar = pr.ghost_ticks
			out = {"name": pr.name, "ticks": pr.ghost_ticks, "ghost": pr.ghost}
	return out


## Change the session's level (owner 2026-11-22: co-op "can't switch levels during a session"):
## anyone can; everyone goes; times start over (they're the level's).
func switch_level(path: String) -> void:
	if phase != "playing" or not _level_ok(path) or path == String(session.get("level", "")) or ko.active():
		return
	for p in connected():
		_send_to(p, 1, {"t": "level", "path": path})
	if not _local:
		_post({"op": "coop_level", "id": code(), "level": path}, func(_c: int, _o: Dictionary): pass)
	_switch_to(path)


func _switch_to(path: String) -> void:
	race = {}
	end_spectate()
	session["level"] = path
	my_best = -1
	my_last = -1
	my_runs = 0
	_my_ghost = ""
	for p in peers.values():
		var pr: Peer = p
		pr.best = -1
		pr.last = -1
		pr.runs = 0
		pr.ghost = {}
		pr.ghost_ticks = -1
		pr.buf = []
		_drop_runner(pr)
	ghost_rev += 1
	level = null
	changed.emit()
	_load(path)


func _level_name(path: String) -> String:
	return Versus.city_name(path) if path.contains("/city_") else path.get_file().get_basename().capitalize()


# ---- the panel: the code, everyone's last and best ---------------------------------------------

func _paint() -> void:
	var c := _draw
	var vs := c.size
	if phase == "playing" and is_instance_valid(level) and not get_tree().paused and not race.is_empty():
		_paint_race(c)
	elif phase == "playing" and is_instance_valid(level) and not get_tree().paused and not ko.active():
		var fm := Fonts.mono(500)
		var fu := Fonts.ui(500)
		var rows := [["You", ME, my_last, my_best, true]]
		for p in peers.values():
			var pr: Peer = p
			rows.append([pr.name, pr.color, pr.last, pr.best, pr.state == "open"])
		var x := vs.x - 28.0
		var y := 72.0
		var w := 280.0
		var h := 40.0 + rows.size() * 26.0 + (22.0 if rows.size() == 1 else 0.0)
		c.draw_rect(Rect2(x - w - 14, y - 22, w + 28, h), Color(0.03, 0.035, 0.045, 0.78))
		c.draw_string(fm, Vector2(x - w, y - 4), "CO-OP · CODE %s%s" % [code(), " · LOCKED" if locked() else ""], HORIZONTAL_ALIGNMENT_LEFT, -1, 9, Color(1, 1, 1, 0.55))
		c.draw_string(fm, Vector2(x - 150, y - 4), "LAST", HORIZONTAL_ALIGNMENT_LEFT, -1, 9, Color(1, 1, 1, 0.5))
		c.draw_string(fm, Vector2(x - 66, y - 4), "BEST", HORIZONTAL_ALIGNMENT_LEFT, -1, 9, Color(1, 1, 1, 0.5))
		for i in rows.size():
			var r: Array = rows[i]
			var ry := y + 22 + i * 26
			var on: bool = r[4]
			c.draw_rect(Rect2(x - w, ry - 11, 3, 13), r[1] if on else Color(1, 1, 1, 0.25))
			c.draw_string(fu, Vector2(x - w + 10, ry), String(r[0]).left(14) + ("" if on else "  · connecting"), HORIZONTAL_ALIGNMENT_LEFT, -1,
				14 if on else 12, Color.WHITE if on else Color(1, 1, 1, 0.55))
			c.draw_string(fm, Vector2(x - 150, ry), RunStats.fmt(int(r[2])) if int(r[2]) > 0 else "–", HORIZONTAL_ALIGNMENT_LEFT, -1, 12, Color(1, 1, 1, 0.72))
			c.draw_string(fm, Vector2(x - 66, ry), RunStats.fmt(int(r[3])) if int(r[3]) > 0 else "–", HORIZONTAL_ALIGNMENT_LEFT, -1, 12, Color.WHITE)
		if rows.size() == 1:
			c.draw_string(fu, Vector2(x - w, y + 50), "Friends join with the code: Co-op, then Join with a code.", HORIZONTAL_ALIGNMENT_LEFT, w, 11, Color(1, 1, 1, 0.6))
	if _spec_who != "" and race.is_empty() and phase == "playing" and not get_tree().paused:
		var fu2 := Fonts.ui(500)
		var hint := "Watching %s · Jump: next · Crouch: back to running" % (peers[_spec_who] as Peer).name if peers.has(_spec_who) else ""
		var hw := fu2.get_string_size(hint, HORIZONTAL_ALIGNMENT_LEFT, -1, 14).x
		c.draw_rect(Rect2((vs.x - hw) * 0.5 - 16, vs.y - 74, hw + 32, 34), Color(0.03, 0.035, 0.045, 0.8))
		c.draw_string(fu2, Vector2((vs.x - hw) * 0.5, vs.y - 52), hint, HORIZONTAL_ALIGNMENT_LEFT, -1, 14, Color.WHITE)
	if _toast_t > 0.0 and _toast != "" and ko.stage() not in ["card", "won"]:  # (not through Knockout's card)
		var f := Fonts.ui(600)
		var tw := f.get_string_size(_toast, HORIZONTAL_ALIGNMENT_LEFT, -1, 18).x
		var ty := vs.y * 0.56
		c.draw_rect(Rect2((vs.x - tw) * 0.5 - 22, ty - 30, tw + 44, 46), Color(0.03, 0.035, 0.045, 0.85))
		c.draw_string(f, Vector2((vs.x - tw) * 0.5, ty), _toast, HORIZONTAL_ALIGNMENT_LEFT, -1, 18, Color.WHITE)


# ---- races (owner 2026-11-23: "1 2 7 is good"): the host starts one, everyone's put on the line for a
# 3-2-1 and goes together. While it runs the panel shows the places, measured along the best known
# run of the city (the session's best, or the board's #1); a finish is a place; when everyone's in
# (or RACE_LATE_S after the first), the finish order shows, then it's free run again. --------------

const RACE_COUNT_MS := 3500.0  ## the 3-2-1 (and a beat for the word to reach everyone)
const RACE_LATE_S := 45.0  ## after the first finish, the rest have this long
const RACE_SHOW_S := 6.0  ## the finish order stays up this long
var race := {}  ## {id, go (ms), went, fins: {lower name: [name, ticks]}, first (ms), over (ms), by}
var _race_ref := PackedVector3Array()  ## the line the places are measured along
var _race_prog := {}  ## lower name -> how far along the line (sample index)
var _prog_t := 0.0


func racing() -> bool:
	return not race.is_empty() and not race.has("over")


## The host: start a race for everyone in the session.
func start_race(for_knockout := false) -> void:
	if phase != "playing" or not is_instance_valid(level):
		return
	if for_knockout != ko.active() or not (ko.am_boss() if for_knockout else is_host()):
		return  # (a free-run race is the host's; a Knockout round's is the game's)
	var id := randi_range(1, 999999)
	for p in connected():
		_send_to(p, 1, {"t": "race", "id": id})
	_begin_race(id, Boards.full_name())


func _begin_race(id: int, by: String) -> void:
	if id <= 0 or not is_instance_valid(level) or (racing() and int(race["id"]) == id):
		return
	end_spectate()
	race = {"id": id, "go": Time.get_ticks_msec() + RACE_COUNT_MS, "went": false, "fins": {}, "by": by}
	_race_prog = {}
	_race_ref = _race_line()
	level.restart()
	level.player.manual = true
	level.set("_timing", false)
	if get_tree().paused and level.menu:
		level.menu.call("resume")
	_toast = "%s started a race" % ("You" if by.to_lower() == Boards.full_name().to_lower() else by)
	_toast_t = 2.0
	changed.emit()


## The line places are measured along: the session's best run, ours, or the board's #1 ({} if none).
func _race_line() -> PackedVector3Array:
	var g: Dictionary = best_ghost().get("ghost", {}) if not best_ghost().is_empty() else {}
	if g.is_empty() and _my_ghost != "":
		g = GhostCodec.decode(_my_ghost)
	if g.is_empty() and is_instance_valid(level):
		g = Boards.world_ghost(level.route_path()).get("ghost", {})
	return g.get("pos", PackedVector3Array()) if g is Dictionary else PackedVector3Array()


func _race_fin(who: String, ticks: int) -> void:
	var f: Dictionary = race["fins"]
	if f.has(who.to_lower()):
		return
	f[who.to_lower()] = [who, ticks]
	if not race.has("first"):
		race["first"] = Time.get_ticks_msec()
	var place := _race_order().find(who.to_lower()) + 1
	_toast = "%s finished %s · %s" % ["You" if who.to_lower() == Boards.full_name().to_lower() else who, _ordinal(place), RunStats.fmt(ticks)]
	_toast_t = 2.5


func _ordinal(n: int) -> String:
	return "%d%s" % [n, "st" if n % 10 == 1 and n % 100 != 11 else "nd" if n % 10 == 2 and n % 100 != 12 else "rd" if n % 10 == 3 and n % 100 != 13 else "th"]


## Everyone in the race, by place: finishers by time, then the rest by how far along they are.
func _race_order() -> Array:
	var f: Dictionary = race.get("fins", {})
	var names := [Boards.full_name().to_lower()]
	for p in connected():
		names.append((p as Peer).name.to_lower())
	for k in f:
		if not names.has(k):
			names.append(k)  # (finished, then left: still placed)
	names = names.filter(func(k): return ko.racing_name(k))  # (Knockout: only those still in)
	names.sort_custom(func(a, b):
		var fa: bool = f.has(a)
		var fb: bool = f.has(b)
		if fa != fb:
			return fa
		if fa:
			return int(f[a][1]) < int(f[b][1])
		return float(_race_prog.get(a, 0.0)) > float(_race_prog.get(b, 0.0)))
	return names


func _race_tick(dt: float) -> void:
	if race.is_empty() or not is_instance_valid(level):
		return
	var now := Time.get_ticks_msec()
	if race.has("over"):
		if ko.active():
			return  # (Knockout: its card, then its next round)
		if now - int(race["over"]) > RACE_SHOW_S * 1000.0:
			race = {}
			end_spectate()
			level.player.manual = false
			level.restart()
			changed.emit()
		return
	if not bool(race["went"]):
		level.player.manual = true
		if now >= float(race["go"]):
			race["went"] = true
			level.restart()
			level.set("_await_move", false)
			level.set("_await_start", false)
			level.set("_timing", true)
			level.player.manual = false
			if not get_tree().paused:
				Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
			if ko.me_out():
				spectate("")  # (out: watch the ones still in)
		return
	_prog_t -= dt
	if _prog_t <= 0.0 and _race_ref.size() > 1:
		_prog_t = 0.25
		_race_prog[Boards.full_name().to_lower()] = _along(level.player.global_position, Boards.full_name().to_lower())
		for p in connected():
			var pr: Peer = p
			if not pr.buf.is_empty():
				_race_prog[pr.name.to_lower()] = _along(pr.buf[-1][1], pr.name.to_lower())
	var f: Dictionary = race["fins"]
	var still := 0
	for k in _race_order():
		if not f.has(k):
			still += 1
	if ko.active():
		return  # (Knockout: the game says when a round's done)
	if (race.has("first") and still == 0) or (race.has("first") and now - int(race["first"]) > RACE_LATE_S * 1000.0):
		race["over"] = now
		end_spectate()
		level.player.manual = true
		level.running = false
		changed.emit()


## How far along the race's line a spot is (the nearest sample, searched near the last one first).
func _along(at: Vector3, who: String) -> float:
	var last := int(_race_prog.get(who, 0.0))
	var best := last
	var bd := INF
	var lo := maxi(last - 40, 0)
	var hi := mini(last + 160, _race_ref.size())
	for pass_ in 2:
		for i in range(lo, hi):
			var d := at.distance_squared_to(_race_ref[i])
			if d < bd:
				bd = d
				best = i
		if bd < 36.0:
			break
		lo = 0
		hi = _race_ref.size()  # (far from where they were: look along the whole line)
	return float(best)


func _paint_race(c: Control) -> void:
	var vs := c.size
	var now := Time.get_ticks_msec()
	var fm := Fonts.mono(500)
	var fu := Fonts.ui(500)
	var f: Dictionary = race["fins"]
	if not bool(race["went"]):
		var left := ceili((float(race["go"]) - now) / 1000.0)
		var t := str(clampi(left, 1, 3)) if left > 0 else "GO"
		var big := Fonts.ui(300)
		var w := big.get_string_size(t, HORIZONTAL_ALIGNMENT_LEFT, -1, 120).x
		c.draw_string(big, Vector2((vs.x - w) * 0.5, vs.y * 0.42), t, HORIZONTAL_ALIGNMENT_LEFT, -1, 120, Color.WHITE)
		var sub := ko.countdown_line() if ko.active() else "Race · everyone goes together"
		var sw := fu.get_string_size(sub, HORIZONTAL_ALIGNMENT_LEFT, -1, 16).x
		c.draw_string(fu, Vector2((vs.x - sw) * 0.5, vs.y * 0.42 + 44), sub, HORIZONTAL_ALIGNMENT_LEFT, -1, 16, Color(1, 1, 1, 0.7))
	var order := _race_order()
	var names := {Boards.full_name().to_lower(): ["You", ME]}
	for p in peers.values():
		names[(p as Peer).name.to_lower()] = [(p as Peer).name, (p as Peer).color]
	if race.has("over") and ko.active():
		return  # (Knockout draws its own card)
	if race.has("over"):
		# the finish order, in the middle
		var w := 420.0
		var h := 70.0 + order.size() * 34.0
		var x0 := (vs.x - w) * 0.5
		var y0 := vs.y * 0.3
		c.draw_rect(Rect2(x0, y0, w, h), Color(0.03, 0.035, 0.045, 0.9))
		c.draw_string(fm, Vector2(x0 + 24, y0 + 30), "RACE · FINISH ORDER", HORIZONTAL_ALIGNMENT_LEFT, -1, 10, Color(1, 1, 1, 0.6))
		for i in order.size():
			var k: String = order[i]
			var nm: Array = names.get(k, [f[k][0] if f.has(k) else k, Color.WHITE])
			var ry := y0 + 64 + i * 34
			c.draw_rect(Rect2(x0 + 24, ry - 13, 3, 16), nm[1])
			c.draw_string(fm, Vector2(x0 + 36, ry), _ordinal(i + 1) if f.has(k) else "–", HORIZONTAL_ALIGNMENT_LEFT, -1, 14, Color.WHITE)
			c.draw_string(fu, Vector2(x0 + 86, ry), String(nm[0]).left(16), HORIZONTAL_ALIGNMENT_LEFT, -1, 18, Color.WHITE)
			c.draw_string(fm, Vector2(x0 + w - 120, ry), RunStats.fmt(int(f[k][1])) if f.has(k) else "no finish", HORIZONTAL_ALIGNMENT_LEFT, -1, 14,
				Color.WHITE if f.has(k) else Color(1, 1, 1, 0.5))
		return
	# racing: the places, at the right
	var x := vs.x - 28.0
	var y := 72.0
	var pw := 280.0
	c.draw_rect(Rect2(x - pw - 14, y - 22, pw + 28, 34.0 + order.size() * 26.0), Color(0.03, 0.035, 0.045, 0.78))
	var t_s := float(level.run_ticks) / 120.0 if bool(race["went"]) else 0.0
	var clock := RunStats.fmt(level.run_ticks) if bool(race["went"]) else "READY"
	c.draw_string(fm, Vector2(x - pw, y - 4), ko.heading(clock) if ko.active() else "RACE · %s" % clock, HORIZONTAL_ALIGNMENT_LEFT, -1, 9, Color(1, 1, 1, 0.55))
	for i in order.size():
		var k: String = order[i]
		var nm: Array = names.get(k, [f[k][0] if f.has(k) else k, Color.WHITE])
		var ry := y + 22 + i * 26
		c.draw_rect(Rect2(x - pw, ry - 11, 3, 13), nm[1])
		var place := _ordinal(i + 1) if (f.has(k) or _race_ref.size() > 1) else "·"
		c.draw_string(fm, Vector2(x - pw + 10, ry), place, HORIZONTAL_ALIGNMENT_LEFT, -1, 12, Color.WHITE)
		c.draw_string(fu, Vector2(x - pw + 52, ry), String(nm[0]).left(14), HORIZONTAL_ALIGNMENT_LEFT, -1, 14, Color.WHITE)
		c.draw_string(fm, Vector2(x - 66, ry), RunStats.fmt(int(f[k][1])) if f.has(k) else "running", HORIZONTAL_ALIGNMENT_LEFT, -1, 12,
			Color.WHITE if f.has(k) else Color(1, 1, 1, 0.55))
	if t_s < 0.0:
		pass
	if _spec_who != "" and not ko.me_out():
		var hint := "Watching %s · Jump: next · Crouch: stop watching" % _spec_who
		var hw := fu.get_string_size(hint, HORIZONTAL_ALIGNMENT_LEFT, -1, 14).x
		c.draw_rect(Rect2((vs.x - hw) * 0.5 - 16, vs.y - 74, hw + 32, 34), Color(0.03, 0.035, 0.045, 0.8))
		c.draw_string(fu, Vector2((vs.x - hw) * 0.5, vs.y - 52), hint, HORIZONTAL_ALIGNMENT_LEFT, -1, 14, Color.WHITE)


# ---- watching a friend (owner 2026-11-23): a chase camera on their runner. After your race finish
# it starts by itself (on whoever's still running); in free run, "Watch a friend" in the pause menu.
# Jump: the next friend; Crouch: back to running (your runner waits where it was). --------------------

var _spec_who := ""  ## the friend's lower name ("" not watching)
var _spec_cam: Camera3D
var _spec_pos := Vector3.ZERO
var _spec_was_manual := false


## Watch `who` (a friend's name), or "" for the first one still running (or anyone connected).
func spectate(who: String) -> void:
	if phase != "playing" or not is_instance_valid(level) or connected().is_empty():
		return
	var pick: Peer = null
	var can := connected().filter(func(p): return ko.racing_name((p as Peer).name.to_lower()))  # (Knockout: the ones still in)
	if can.is_empty():
		can = connected()
	for p in can:
		var pr: Peer = p
		if who != "" and pr.name.to_lower() == who.to_lower():
			pick = pr
	if pick == null:
		var f: Dictionary = race.get("fins", {})
		for p in can:
			if pick == null and not f.has((p as Peer).name.to_lower()):
				pick = p
		if pick == null:
			pick = can[0]
	if _spec_cam == null or not is_instance_valid(_spec_cam):
		_spec_cam = Camera3D.new()
		_spec_cam.fov = 75.0
		level.add_child(_spec_cam)
		_spec_was_manual = level.player.manual
		_spec_pos = Vector3.ZERO
	level.player.manual = true
	_spec_who = pick.name.to_lower()
	_spec_cam.make_current()
	_toast = "Watching %s" % pick.name
	_toast_t = 1.5


func end_spectate() -> void:
	if _spec_who == "" and _spec_cam == null:
		return
	_spec_who = ""
	if _spec_cam and is_instance_valid(_spec_cam):
		_spec_cam.queue_free()
	_spec_cam = null
	if is_instance_valid(level) and level.player:
		level.player.manual = _spec_was_manual if racing() else false
		if level.player.camera:
			level.player.camera.make_current()


func spectating() -> bool:
	return _spec_who != ""


func _spectate_tick(dt: float) -> void:
	if _spec_who == "":
		return
	if not is_instance_valid(level) or _spec_cam == null or not is_instance_valid(_spec_cam):
		end_spectate()
		return
	if not get_tree().paused:
		if Input.is_action_just_pressed("crouch") and not ko.me_out():
			end_spectate()
			if not racing() and is_instance_valid(level):
				level.restart()
			return
		if Input.is_action_just_pressed("jump"):
			var list := connected().filter(func(q): return ko.racing_name((q as Peer).name.to_lower()))
			if list.is_empty():
				list = connected()
			var i := list.find(peers.get(_spec_who))
			spectate((list[(i + 1) % list.size()] as Peer).name)
	var p: Peer = peers.get(_spec_who)
	if p == null or p.state != "open" or not is_instance_valid(p.runner):
		if connected().is_empty():
			end_spectate()
		else:
			spectate("")
		return
	var at := p.runner.global_position
	var fwd := -p.runner.global_transform.basis.z
	fwd.y = 0.0
	fwd = fwd.normalized() if fwd.length() > 0.01 else Vector3.FORWARD
	var want := at - fwd * 4.5 + Vector3.UP * 2.2
	_spec_pos = want if _spec_pos == Vector3.ZERO else _spec_pos.lerp(want, 1.0 - exp(-6.0 * dt))
	_spec_cam.global_position = _spec_pos
	if _spec_pos.distance_to(at + Vector3.UP * 1.1) > 0.1:
		_spec_cam.look_at(at + Vector3.UP * 1.1)
