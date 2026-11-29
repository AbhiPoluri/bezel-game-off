extends Node
## A friend's back-to-back 1v1 (owner 2026-11-23: "add back to back and stuff to 1v1 friends"),
## against the local test server: A sets the match up (back to back, 3 cities, Fast, 10 shifts), B
## joins; the round loads the set's first city; each city's finish loads the next on the round's
## clock; the last one's the run (the set's total goes up) and the set starts over; the round ends
## with A's set ahead of B's and the one-round match is over. The shift limit is the match's.
##   godot --headless --path . res://tests/test_main.tscn -- --test=versus_b2b

var t := T.new("versus_b2b")
var _port := 0
var _b := ""
var _b_tok := ""


func _http(method: int, path: String, body := "") -> Array:
	var h := HTTPRequest.new()
	add_child(h)
	h.request("http://127.0.0.1:%d%s" % [_port, path], PackedStringArray(["Content-Type: application/json"]), method, body)
	var res: Array = await h.request_completed
	h.queue_free()
	return [int(res[1]), JSON.parse_string((res[3] as PackedByteArray).get_string_from_utf8())]


func _b_post(body: Dictionary) -> Array:
	body["name"] = _b
	body["token"] = _b_tok
	return await _http(HTTPClient.METHOD_POST, "/match", JSON.stringify(body))


func _wait(cond: Callable, secs := 20.0) -> bool:
	var end := Time.get_ticks_msec() + int(secs * 1000.0)
	while Time.get_ticks_msec() < end:
		if cond.call():
			return true
		await get_tree().create_timer(0.1).timeout
	return false


func _lv() -> Level:
	var l = Versus.get("_level")
	return l if is_instance_valid(l) else null


func _ready() -> void:
	reparent.call_deferred(get_tree().root)
	await get_tree().process_frame
	await get_tree().process_frame
	_port = 20000 + (OS.get_process_id() % 1000)
	var home := OS.get_user_data_dir().path_join("versus_b2b_test_%d" % OS.get_process_id())
	DirAccess.make_dir_recursive_absolute(home)
	var js := ProjectSettings.globalize_path("res://server/leaderboard/local.js")
	OS.create_process("/bin/sh", ["-c", "MATCH_TEST=1 MATCH_ROUND_MS=45000 MATCH_GRACE_MS=8000 MATCH_LEAVE_MS=60000 exec node '%s' --port %d --data '%s'" % [js, _port, home.path_join("lb")]])
	for i in 30:
		await get_tree().create_timer(0.1).timeout
	Boards.api = "http://127.0.0.1:%d" % _port
	Boards.profile_path = home.path_join("profile.json")
	Boards.ghost_dir = home.path_join("ghosts")
	Boards.set("_profile", {})
	var tag := str(OS.get_process_id() % 100000)
	var box := {"err": "?"}
	Boards.claim("Wa" + tag, "hunter22", func(e): box["err"] = e)
	while box["err"] == "?":
		await get_tree().process_frame
	_b = "Wb" + tag
	var r := await _http(HTTPClient.METHOD_POST, "/claim", JSON.stringify({"name": _b, "pass": "hunter22"}))
	_b_tok = String((r[1] as Dictionary).get("token", ""))
	Versus.host({"mode": "b2b", "legs": 3, "style": "Fast", "shifts": 10})
	t.check("A sets up a back-to-back match", await _wait(func(): return Versus.phase == "lobby", 5.0) and Versus.b2b()
		and int(Versus.game.get("legs", 0)) == 3 and int(Versus.game.get("shifts", 0)) == 10, JSON.stringify(Versus.game).left(300))
	t.check("its line says so", Versus.format_text().begins_with("Back to back · 3 cities") and Versus.format_text().contains("Fast cities")
		and Versus.format_text().contains("10 shifts"), Versus.format_text())
	var code := String(Versus.game.get("id", ""))
	r = await _b_post({"op": "join", "id": code})
	t.check("B joins", r[0] == 200, str(r))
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
	t.check("the round loads, A readies", await _wait(func(): return Versus.phase == "countdown", 30.0), Versus.phase)
	var cities: Array = ((Versus.game.get("rounds", []) as Array)[0] as Dictionary).get("cities", [])
	t.check("the round has the set's 3 cities; A's on the first", cities.size() == 3 and _lv() != null and _lv().route_path() == String(cities[0])
		and BackToBack.on(String(cities[0])), str(cities))
	r = await _b_post({"op": "ready", "id": code, "round": 0})
	t.check("A races", await _wait(func(): return Versus.phase == "racing", 10.0), Versus.phase)
	t.check("the match's shift limit is on for A's run", int(_lv().get("_cap")) == 10, str(_lv().get("_cap")))
	for leg in 2:
		var lv := _lv()
		lv.running = false
		lv.run_ticks = 400
		lv.call("_on_finished")
		t.check("city %d done: the next city loads on the round's clock" % (leg + 1),
			await _wait(func(): return _lv() != null and _lv() != lv and _lv().route_path() == String(cities[leg + 1]), 30.0),
			str(_lv().route_path() if _lv() else "none"))
		t.check("city %d: still racing, the set's clock %d" % [leg + 2, BackToBack.base()], Versus.phase == "racing" and BackToBack.base() == 400 * (leg + 1), "")
	var lv3 := _lv()
	lv3.running = false
	lv3.run_ticks = 400
	lv3.call("_on_finished")
	t.check("the set's done: its total is A's run", int(Versus.get("_best")) == 1200, str(Versus.get("_best")))
	t.check("and the set starts over from its first city", await _wait(func(): return _lv() != null and _lv().route_path() == String(cities[0]) and BackToBack.on(String(cities[0])), 30.0), "")
	r = await _b_post({"op": "run", "id": code, "round": 0, "ticks": 1500, "ghost": ""})
	t.check("B's set goes up (1500)", r[0] == 200, str(r))
	t.check("the round's clock runs out", await _wait(func(): return Versus.phase in ["ending", "result", "over"], 60.0), Versus.phase)
	r = await _b_post({"op": "ended", "id": code, "round": 0})
	t.check("one round: A's set wins it and the match is over", await _wait(func(): return Versus.phase == "over", 30.0)
		and int(Versus.game.get("winner", -1)) == Versus.me(), "%s %s" % [Versus.phase, JSON.stringify(Versus.game.get("score"))])
	t.check("the set's stopped", not BackToBack.active(), "")
	Versus.leave()
	OS.execute("/bin/sh", ["-c", "pkill -f 'local.js --port %d'" % _port])
	t.finish(get_tree())
