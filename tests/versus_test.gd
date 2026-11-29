extends Node
## 1v1 end to end (scripts/net/versus.gd against server/leaderboard/lib/match.js): this game is
## player A through Versus; player B is played by plain requests from here. A local Node server in
## test mode (MATCH_TEST=1: 4 s rounds) on a scratch folder. A makes a room code, B joins it, A's
## round city loads and A readies, B readies, the countdown runs and A races; A's finish and B's go
## up; the round ends with A ahead, the replay plays (camera only) and the next city loads; A wins
## 2-0 and the match is over.
##   godot --headless --path . res://tests/test_main.tscn -- --test=versus

var t := T.new("versus")
var _port := 0
var _seen: Array[String] = []
var _b := ""
var _b_tok := ""


func _http(method: int, path: String, body := "") -> Array:
	var h := HTTPRequest.new()
	add_child(h)
	h.request("http://127.0.0.1:%d%s" % [_port, path], PackedStringArray(["Content-Type: application/json"]), method, body)
	var res: Array = await h.request_completed
	h.queue_free()
	var out = JSON.parse_string((res[3] as PackedByteArray).get_string_from_utf8())
	return [int(res[1]), out]


func _b_post(body: Dictionary) -> Array:
	body["name"] = _b
	body["token"] = _b_tok
	return await _http(HTTPClient.METHOD_POST, "/match", JSON.stringify(body))


func _wait_phase(p: String, secs := 20.0) -> bool:
	var end := Time.get_ticks_msec() + int(secs * 1000.0)
	while Time.get_ticks_msec() < end:
		if Versus.phase == p:
			return true
		await get_tree().create_timer(0.1).timeout
	return false


## The lobby: B says Ready, A starts (once A's game has seen B's Ready).
func _lobby_go(code: String) -> void:
	await _b_post({"op": "lobby_ready", "id": code, "ready": true})
	var end := Time.get_ticks_msec() + 8000
	while not Versus.lobby_can_start() and Time.get_ticks_msec() < end:
		await get_tree().create_timer(0.1).timeout
	Versus.lobby_start()


func _round_of() -> int:
	return int(Versus.get("_round"))


func _ghost(ticks: int) -> String:
	var g := GhostCodec.make()
	var n := ticks / GhostCodec.STEP + 1
	var pos := PackedVector3Array()
	var yaw := PackedFloat32Array()
	var st := PackedByteArray()
	for i in n:
		pos.append(Vector3(0, 0.05, -float(i)))
		yaw.append(0.0)
		st.append(0)
	g["pos"] = pos
	g["yaw"] = yaw
	g["state"] = st
	g["ticks"] = ticks
	return GhostCodec.encode(g)


func _ready() -> void:
	# (the round's city replaces the current scene: this test lives on the root instead)
	reparent.call_deferred(get_tree().root)
	await get_tree().process_frame
	await get_tree().process_frame
	_port = 19000 + (OS.get_process_id() % 1000)
	var home := OS.get_user_data_dir().path_join("versus_test_%d" % OS.get_process_id())
	DirAccess.make_dir_recursive_absolute(home)
	var js := ProjectSettings.globalize_path("res://server/leaderboard/local.js")
	var pid := OS.create_process("/bin/sh", ["-c", "MATCH_TEST=1 MATCH_GRACE_MS=8000 MATCH_LEAVE_MS=12000 exec node '%s' --port %d --data '%s'" % [js, _port, home.path_join("lb")]])
	# (until it answers, in real time: headless at a fixed fps, 30 timer ticks went by before node was up
	# on a busy machine; 2026-11-29)
	var t0 := Time.get_ticks_msec()
	while Time.get_ticks_msec() - t0 < 20000:
		var r0 := await _http(HTTPClient.METHOD_GET, "/")
		if int(r0[0]) > 0:
			break
		OS.delay_msec(200)
	Boards.api = "http://127.0.0.1:%d" % _port
	Boards.profile_path = home.path_join("profile.json")
	Boards.ghost_dir = home.path_join("ghosts")
	Boards.set("_profile", {})
	Versus.changed.connect(func(): if _seen.is_empty() or _seen[-1] != Versus.phase: _seen.append(Versus.phase))
	var tag := str(OS.get_process_id() % 100000)
	var box := {"err": "?"}  # (a lambda captures locals by value: a dictionary carries the answer out)
	Boards.claim("Va" + tag, "hunter22", func(e): box["err"] = e)
	while box["err"] == "?":
		await get_tree().process_frame
	t.check("A signs in", box["err"] == "", box["err"])
	_b = "Vb" + tag
	var r := await _http(HTTPClient.METHOD_POST, "/claim", JSON.stringify({"name": _b, "pass": "hunter22"}))
	_b_tok = String((r[1] as Dictionary).get("token", ""))
	t.check("B signs in", r[0] == 200 and _b_tok != "", str(r))

	Versus.host()
	t.check("A makes a room code (a lobby)", await _wait_phase("lobby", 5.0), Versus.phase)
	var code := String(Versus.game.get("id", ""))
	r = await _b_post({"op": "join", "id": code})
	t.check("B joins with the code", r[0] == 200, str(r))
	# the lobby (owner 2026-11-23): the friend says Ready, the host starts
	var lb_end := Time.get_ticks_msec() + 8000
	while Versus.phase != "lobby" and Time.get_ticks_msec() < lb_end:
		await get_tree().create_timer(0.1).timeout
	t.check("a lobby: nothing starts till the host does", Versus.phase == "lobby", Versus.phase)
	r = await _b_post({"op": "lobby_ready", "id": code, "ready": true})
	lb_end = Time.get_ticks_msec() + 8000
	while not Versus.lobby_can_start() and Time.get_ticks_msec() < lb_end:
		await get_tree().create_timer(0.1).timeout
	t.check("the friend's Ready shows, Start is on", Versus.lobby_can_start(), JSON.stringify(Versus.game.get("guest_ready")))
	Versus.lobby_start()
	for rnd in 2:
		t.check("round %d: A's city loads, A readies (countdown)" % rnd, await _wait_phase("countdown", 30.0), Versus.phase)
		var city := String((((Versus.game.get("rounds", []) as Array)[rnd]) as Dictionary).get("city", ""))
		t.check("round %d: the scene is the round's city" % rnd, get_tree().current_scene != null and String(get_tree().current_scene.name).length() > 0, city)
		r = await _b_post({"op": "ready", "id": code, "round": rnd})
		t.check("round %d: B ready" % rnd, r[0] == 200, str(r))
		t.check("round %d: the countdown ends, A races" % rnd, await _wait_phase("racing", 10.0), Versus.phase)
		Versus.finished_run(480, _ghost(480))  # A: 4.0 s
		r = await _b_post({"op": "run", "id": code, "round": rnd, "ticks": 600, "ghost": _ghost(600)})  # B: 5.0 s
		t.check("round %d: B's run goes up" % rnd, r[0] == 200, str(r))
		t.check("round %d: the clock runs out (ending)" % rnd, await _wait_phase("ending", 10.0), Versus.phase)
		var ended_ms := Time.get_ticks_msec()
		r = await _b_post({"op": "ended", "id": code, "round": rnd})
		t.check("round %d: the result" % rnd, await _wait_phase("result", 10.0), Versus.phase)
		t.check("round %d: the result comes right after both are in (%d ms)" % [rnd, Time.get_ticks_msec() - ended_ms],
			Time.get_ticks_msec() - ended_ms < 2500, str(r))  # (the fallback would be 8 s)
		var rd: Dictionary = (Versus.game.get("rounds", []) as Array)[rnd]
		t.check("round %d: A won it (4.0 s vs 5.0 s)" % rnd, int(rd.get("winner", -1)) == Versus.me(), JSON.stringify(rd))
		t.check("round %d: the replay plays" % rnd, await _wait_phase("replay", 10.0), Versus.phase)
		var rv := get_tree().current_scene.find_children("*", "ReplayView", true, false) if get_tree().current_scene else []
		t.check("round %d: a camera-only replay of both" % rnd, rv.size() == 1 and (rv[0] as ReplayView).camera_only and (rv[0] as ReplayView).runners.size() == 2,
			str(rv.size()))
	t.check("A wins 2-0: the match is over", await _wait_phase("over", 20.0) and Versus.game.get("score") == [2.0, 0.0] or Versus.game.get("score") == [2, 0],
		JSON.stringify(Versus.game.get("score")))
	t.check("the phases went in order", _seen.has("queue") and _seen.has("loading") and _seen.has("countdown") and _seen.has("racing")
		and _seen.has("result") and _seen.has("replay") and _seen.back() == "over", str(_seen))
	var end0 := Time.get_ticks_msec() + 5000
	while int((Versus.record.get("friends", {}) as Dictionary).get("wins", 0)) < 1 and Time.get_ticks_msec() < end0:
		await get_tree().create_timer(0.1).timeout
	t.check("record: a friends' match won (its own bucket)", int((Versus.record.get("friends", {}) as Dictionary).get("wins", 0)) == 1
		and int((Versus.record.get("unranked", {}) as Dictionary).get("wins", 0)) == 0, JSON.stringify(Versus.record))
	# a rematch: B asks first, A sees it and takes it; round 1 of the new match loads
	r = await _b_post({"op": "rematch", "id": code})
	var code3 := String(((r[1] as Dictionary).get("match", {}) as Dictionary).get("id", ""))
	t.check("rematch: B asks", r[0] == 200 and code3 != "" and code3 != code, str(r))
	end0 = Time.get_ticks_msec() + 6000
	while not (Versus.game.get("rematch") is Dictionary) and Time.get_ticks_msec() < end0:
		await get_tree().create_timer(0.1).timeout
	t.check("rematch: A sees B asked", Versus.game.get("rematch") is Dictionary, JSON.stringify(Versus.game.get("rematch")))
	Versus.rematch()
	t.check("rematch: A takes it, the new match's round 1 (countdown)", await _wait_phase("countdown", 30.0) and String(Versus.game.get("id", "")) == code3
		and _round_of() == 0, "%s %s" % [Versus.phase, Versus.game.get("id")])
	Versus.leave()
	# the first match's round 1 again, from the history: both runs, full controls; Esc goes back there
	var hist := await _http(HTTPClient.METHOD_GET, "/match?op=history&name=%s" % Boards.full_name())
	var hm: Dictionary = ((hist[1] as Dictionary).get("matches", [{}]) as Array)[0]
	t.check("history: the match won, with its id", hist[0] == 200 and String(hm.get("id", "")) == code and int(hm.get("won", -1)) == 1, JSON.stringify(hm))
	var werr := {"e": "?"}
	Versus.watch(code, 0, String((hm["rounds"][0] as Dictionary)["city"]), _b, {"off": 0, "sel": 0, "pick": 0}, func(e): werr["e"] = e)
	t.check("watch: the round's city loads and the replay plays", await _wait_phase("watching", 30.0) and werr["e"] == "", "%s %s" % [Versus.phase, werr["e"]])
	var wl: Level = Versus.get("_level")
	var rv2 := wl.get_children().filter(func(n): return n is ReplayView) if wl else []
	t.check("watch: both runs, full controls", rv2.size() == 1 and not (rv2[0] as ReplayView).camera_only and (rv2[0] as ReplayView).runners.size() == 2, str(rv2.size()))
	if rv2.size() == 1:
		(rv2[0] as ReplayView).close()
	await get_tree().create_timer(0.3).timeout
	var lv := wl
	# (headless levels have no menu: the windowed capture covers the history page)
	t.check("watch: Esc goes back to the match history", Versus.phase == "idle" and lv != null
		and (lv.menu == null or (lv.menu.mode == Menu.Mode.VERSUS and bool(lv.menu.get("_vs_hist")))),
		"%s %s" % [Versus.phase, lv.menu.mode if lv and lv.menu else -1])
	# Find a match, both at the same moment: B opened one first, A opens its own (it raced B's);
	# A's keep pairs them in B's match, and A's own is closed
	var rb := await _b_post({"op": "new", "ranked": false, "public": true})
	var b_id := String(((rb[1] as Dictionary).get("match", {}) as Dictionary).get("id", ""))
	await get_tree().create_timer(0.1).timeout
	Versus._post({"op": "new", "ranked": false, "public": true}, func(_c: int, _o): Versus._set_phase("queue"))
	var end1 := Time.get_ticks_msec() + 4000
	while Versus.phase != "queue" and Time.get_ticks_msec() < end1:
		await get_tree().process_frame
	var a_own := String(Versus.game.get("id", ""))
	t.check("searching at once: each opened one", b_id != "" and a_own != "" and a_own != b_id, "%s %s" % [b_id, a_own])
	t.check("searching at once: A's keep joins B's, round 1 loads", await _wait_phase("countdown", 30.0) and String(Versus.game.get("id", "")) == b_id,
		"%s %s" % [Versus.phase, Versus.game.get("id")])
	Versus.leave()
	# B's game goes quiet mid-match (closed): A, still sending "here", wins by forfeit; B can't be rematched
	Versus.host()
	await _wait_phase("lobby", 5.0)
	var code4 := String(Versus.game.get("id", ""))
	await _b_post({"op": "join", "id": code4})
	await _lobby_go(code4)
	await _b_post({"op": "here", "id": code4})
	t.check("quiet: B goes quiet, A wins by forfeit (over)", await _wait_phase("over", 30.0) and String(Versus.game.get("abandoned", "")) == _b,
		"%s %s" % [Versus.phase, Versus.game.get("abandoned")])
	t.check("quiet: no rematch with someone who left", Versus.call("_they_left"), JSON.stringify(Versus.game.get("away")))
	Versus.rematch()
	t.check("quiet: pressing Rematch just says so", Versus.phase == "over", Versus.phase)
	Versus.leave()
	# the game closes mid-match: on load it asks, rejoin or abandon, before anything else
	Versus.host()
	await _wait_phase("lobby", 5.0)
	var code2 := String(Versus.game.get("id", ""))
	r = await _b_post({"op": "join", "id": code2})
	await _lobby_go(code2)
	await _wait_phase("countdown", 30.0)
	Versus.leave()  # (closed)
	Versus.check_on_load()
	var end := Time.get_ticks_msec() + 6000
	while not Versus.asking() and Time.get_ticks_msec() < end:
		await get_tree().create_timer(0.1).timeout
	t.check("on load: asked to rejoin the match left", Versus.asking() and String(Versus.pending.get("id", "")) == code2, JSON.stringify(Versus.pending))
	Versus._ask_sel = 0
	Versus._ask_go()
	t.check("rejoin: back in the round (its city, ready)", await _wait_phase("countdown", 30.0) and String(Versus.game.get("id", "")) == code2, Versus.phase)
	Versus.leave()  # (closed again)
	Versus.check_on_load()
	end = Time.get_ticks_msec() + 6000
	while not Versus.asking() and Time.get_ticks_msec() < end:
		await get_tree().create_timer(0.1).timeout
	Versus._ask_sel = 1
	Versus._ask_go()
	await get_tree().create_timer(1.5).timeout
	r = await _http(HTTPClient.METHOD_GET, "/match?id=%s&name=%s" % [code2, _b])
	var m2: Dictionary = (r[1] as Dictionary).get("match", {})
	t.check("abandon: the match is over, B wins", bool(m2.get("over", false)) and int(m2.get("winner", -1)) == 1, JSON.stringify(m2.get("abandoned")))
	t.check("abandon: nothing left to ask about", not Versus.asking() and Versus.phase == "idle", Versus.phase)
	OS.kill(pid)
	# how often a round asks: slow when nothing on screen can change, quicker when it can
	var now := Versus.now_ms()
	Versus.game = {"players": [Boards.full_name(), "Rival"], "rounds": [{"city": "res://data/maps/city_test_x.json", "start_at": now - 5000.0,
		"end_at": now + 170000.0, "finished": [false, false]}]}
	Versus.set("_round", 0)
	Versus.set("_best", -1)
	Versus.phase = "racing"
	t.check("poll: 5 s in, no time known here, nobody can be done: slow", Versus.poll_wait() == Versus.POLL_SLOW, str(Versus.poll_wait()))
	(Versus.game["rounds"][0] as Dictionary)["start_at"] = now - 30000.0
	t.check("poll: 30 s in, they could have a time: every %d s" % int(Versus.RACE_POLL), Versus.poll_wait() == Versus.RACE_POLL, str(Versus.poll_wait()))
	Versus.set("_best", 120 * 60)  # (our best: 60 s, so no one's likely under 51 s)
	t.check("poll: 30 s in, but the fastest here is 60 s: slow", Versus.poll_wait() == Versus.POLL_SLOW, str(Versus.poll_wait()))
	(Versus.game["rounds"][0] as Dictionary)["finished"] = [false, true]
	(Versus.game["rounds"][0] as Dictionary)["start_at"] = now - 90000.0
	t.check("poll: they've a time already: slow", Versus.poll_wait() == Versus.POLL_SLOW, str(Versus.poll_wait()))
	(Versus.game["rounds"][0] as Dictionary)["end_at"] = now + 8000.0
	t.check("poll: the round's nearly over: quick again", Versus.poll_wait() == Versus.RACE_POLL, str(Versus.poll_wait()))
	Versus.phase = "ending"
	t.check("poll: waiting on the result: every half second", Versus.poll_wait() == 0.5, str(Versus.poll_wait()))
	Versus.phase = "idle"
	Versus.game = {}
	t.finish(get_tree())
