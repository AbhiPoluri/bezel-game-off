extends Node
## Co-op in real browsers (not a headless test: tools/coop_web_test.py runs it): index.html?role=host
## or ?role=join&code=XXXXX, with &lb=<local board server>&name=<a name>&n=<friends to expect>. The
## host starts a session on a city; the others join with its code; every page must connect directly
## (WebRTC) to every other and get their runners' positions. Prints COOPWEB lines to the console and
## leaves "ok" or "fail" in window.coopDone.

var runner := false
var opts := {}


func _ready() -> void:
	if not runner:
		# (the session's level replaces this scene: the work runs from a node on the root)
		var r: Node = load("res://tests/coop_web.gd").new()
		r.set("runner", true)
		get_tree().root.add_child.call_deferred(r)
		return
	var q = JavaScriptBridge.eval("window.location.search", true) if OS.has_feature("web") else ""
	for kv in String(q if q != null else "").trim_prefix("?").split("&", false):
		var p := kv.split("=")
		opts[p[0]] = p[1].uri_decode() if p.size() > 1 else "1"
	for a in OS.get_cmdline_user_args():
		# (the desktop player: the same options as --role=join --code=... on the command line)
		if a.begins_with("--") and a.contains("="):
			opts[a.substr(2, a.find("=") - 2)] = a.substr(a.find("=") + 1)
	var me := String(opts.get("name", "web%d" % (randi() % 10000)))
	Boards.api = String(opts.get("lb", ""))
	Boards.profile_path = "user://coopweb_%s.json" % me
	Boards.set("_profile", {})
	_say("COOPWEB %s start, direct connections %s" % [me, Coop.available()])
	var box := {"err": "?"}
	Boards.claim(me, "hunter22", func(e): box["err"] = e)
	while box["err"] == "?":
		await get_tree().process_frame
	if box["err"] != "":
		_end(me, false, "sign in: " + String(box["err"]))
		return
	if String(opts.get("role", "")) == "host":
		Coop.host(String(opts.get("level", "res://data/maps/city_8148_gear.json")))
		while Coop.code() == "" and Coop.error == "":
			await get_tree().process_frame
		_say("COOPWEB %s CODE %s" % [me, Coop.code()])
		if OS.has_feature("web"):
			JavaScriptBridge.eval("window.coopCode = '%s'" % Coop.code(), true)
	else:
		Coop.join(String(opts.get("code", "")))
	var want := int(opts.get("n", "1"))
	var until := Time.get_ticks_msec() + 120000
	while Time.get_ticks_msec() < until:
		await get_tree().create_timer(1.0).timeout
		var got := []
		for p in Coop.peers.values():
			got.append("%s:%s:%d" % [p.name, p.state, (p.buf as Array).size()])
		_say("COOPWEB %s phase %s level %s peers %s err '%s'" % [me, Coop.phase, is_instance_valid(Coop.level), ", ".join(got), Coop.error])
		var ok: bool = Coop.connected().size() >= want and Coop.connected().all(func(p): return (p.buf as Array).size() > 10 and is_instance_valid(p.runner))
		if ok:
			if opts.has("pause") and is_instance_valid(Coop.level):
				# (the pause menu with real friends in: open it, let the panel fill, then the page's screenshot)
				await get_tree().create_timer(3.0).timeout
				Coop.level.menu.open_pause()
				await get_tree().create_timer(2.0).timeout
				_say("COOPWEB %s paused" % me)
			_end(me, true, "connected to %d, their runners moving in" % want)
			return
	_end(me, false, "timed out")


func _say(s: String) -> void:
	print(s)


func _end(me: String, ok: bool, why: String) -> void:
	_say("COOPWEB %s %s %s" % [me, "OK" if ok else "FAIL", why])
	if OS.has_feature("web"):
		JavaScriptBridge.eval("window.coopDone = '%s'" % ("ok" if ok else "fail"), true)
	else:
		get_tree().create_timer(2.0).timeout.connect(get_tree().quit)  # (stays a moment: the others finish)
