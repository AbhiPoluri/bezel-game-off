extends Node
## Every menu screen at several window sizes (owner 2026-11-23: "go through all the ui and check
## spacing, overlap and if it fits in the page"): opens each with made-up data (signed in, saved
## replays, a daily board, a co-op session), screenshots it to qa/out/ui_audit/<size>/<screen>.png,
## and measures the menu's text: AUDIT OFF lines for text past the window's edge, AUDIT OVERLAP for
## two pieces of text on top of each other. Not a pass/fail test.
##   godot --path . res://tests/ui_audit.tscn [-- --sizes=1280x720,1280x800 --only=title,daily]

var OUT := OS.get_environment("CAPTURE_OUT") if OS.has_environment("CAPTURE_OUT") else "res://qa/out/ui_audit"  # (CAPTURE_OUT: somewhere else)
const SIZES := ["1280x720", "1280x800", "1024x768", "1366x768", "1920x1080", "2560x1080"]

var lv: Level
var m: Menu
var issues := 0


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	var sizes: Array = SIZES
	var only := []
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--sizes="):
			sizes = Array(a.substr(8).split(","))
		elif a.begins_with("--only="):
			only = Array(a.substr(7).split(","))
	Boards.api = "http://127.0.0.1:9"  # (online-looking, nothing answers: the screens use the made-up data)
	Boards.profile_path = "user://ui_audit_profile.json"
	Boards.set("_profile", {"name": "Abhi", "token": "x".repeat(48), "claimed": true})
	# (a real city, so the results have all their buttons: new city, save, replay, save replay)
	var mpath := "res://data/maps/city_8148_gear.json"
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	Menu.booted = true
	Menu.instant = true  # (each screen as it stands, not mid-transition: tests/capture_bezel.gd has those)
	lv = MapBuilder.build(JSON.parse_string(mtext))
	lv.map_path = mpath
	add_child(lv)
	lv.player.manual = true
	await _frames(20)
	m = lv.menu
	_fake_data()
	Replays.last = {"level": lv.route_path(), "ticks": 7400, "ghost": "", "at": 1}
	for sz in sizes:
		var wh: PackedStringArray = String(sz).split("x")
		DisplayServer.window_set_size(Vector2i(int(wh[0]), int(wh[1])))
		await _frames(20)
		DirAccess.make_dir_recursive_absolute("%s/%s" % [OUT, sz])
		for sc in _screens():
			if not only.is_empty() and not only.has(sc[0]):
				continue
			var bz := get_tree().root.get_node_or_null(^"BzToast")
			if bz:
				bz.call("clear")  # (a toast from the screen before doesn't carry on)
			await (sc[1] as Callable).call()
			await _frames(8)
			await RenderingServer.frame_post_draw
			get_viewport().get_texture().get_image().save_png("%s/%s/%s.png" % [OUT, sz, sc[0]])
			_check(sz, sc[0])
	print("AUDIT DONE %d issues" % issues)
	get_tree().quit()


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame


func _fake_data() -> void:
	var now := Time.get_unix_time_from_system() * 1000.0
	Boards.daily = {"ok": true, "date": "2026-11-23", "today": "2026-11-23", "level": "res://data/maps/city_8148_gear.json",
		"ends_at": now + 5 * 3600 * 1000.0, "total": 12, "me": {"rank": 4, "ticks": 7400},
		"top": (range(10).map(func(i): return {"rank": i + 1, "name": ["Kai", "Sprite", "Abhi", "Mo", "Longername_twelve", "Rin", "Tess", "Q", "Zed", "Ana"][i], "ticks": 6900 + i * 130}))}
	Boards.set("_daily_at", Time.get_ticks_msec())
	Boards.account = {"you": {"rank": 14, "points": 3120}, "total": 211, "mine": [
		{"level": "res://data/maps/city_8148_gear.json", "ticks": 7400, "rank": 1, "total": 30},
		{"level": "res://levels/overpass.tscn", "ticks": 5120, "rank": 3, "total": 120},
		{"level": "res://data/maps/city_9255_gear.json", "ticks": 8800, "rank": 12, "total": 40},
		{"level": "res://data/maps/city_10308_gear.json", "ticks": 9100, "rank": 7, "total": 9}]}
	Versus.record = {"unranked": {"wins": 12, "losses": 9, "draws": 1, "rounds_won": 30, "rounds_lost": 24},
		"friends": {"wins": 3, "losses": 4, "draws": 0, "rounds_won": 8, "rounds_lost": 9}, "ranked": {}, "recent": []}
	Versus.online = {"searching": 2, "in_matches": 6, "in_coop": 3, "last_match_at": now - 180000.0}
	var keep: Array = Replays.saved
	Replays.saved = []
	for i in 14:
		Replays.saved.append({"id": "ABCD234%d" % (i % 10) if i % 3 else "", "level": ["res://data/maps/city_8148_gear.json", "res://levels/overpass.tscn",
			"res://data/maps/city_10308_gear.json"][i % 3], "ticks": 6000 + i * 311, "ghost": "", "at": int(now / 1000.0) - i * 86400, "name": "Abhi"})
	set_meta("keep_replays", keep)
	# (a run's stats for the results: the gear graph, checkpoints, a bonk; owner 2026-11-25 "i need
	# the gear graph")
	var st: RunStats = lv.stats
	st.ticks = 7400
	st.peak_speed = 21.4
	st.moves = 23
	st.bonks = 1
	st.cp_ticks = [1500, 3700, 5800]
	st.bonk_ticks = [4300]
	var v := 6.0
	for i in st.ticks / RunStats.SAMPLE:
		v = clampf(v + sin(i * 0.11) * 0.5 + sin(i * 0.03) * 0.3 + 0.05 - (5.0 if i == 286 else 0.0), 3.0, 21.4)
		st.trace.append(v)
		st.trace_dim.append(0 if v < 9.5 else 1 if v < 13.5 else 2 if v < 17.5 else 3)


## The city's board as the API gives it: the top 10 (a long name, an old tagged one) and you at `at[0]`.
func _fake_board(at: Array) -> void:
	var names := ["Kai", "Sprite", "Longername_twelve", "Mo", "Rin#k3f9", "Tess", "Q", "Zed", "Ana", "Wren"]
	var you := int(at[0])
	var top := []
	for i in 10:
		top.append({"rank": i + 1, "name": "Abhi" if i + 1 == you else names[i], "ticks": 6900 + i * 61})
	(Boards.get("_boards") as Dictionary)[lv.route_path()] = {"top": top, "total": 30, "offline": false,
		"you": {"rank": you, "ticks": 7400 if you > 10 else 6900 + (you - 1) * 61}}


func _screens() -> Array:
	return [
		["title", func(): m.open_title()],
		["solo", func():
			m.call("_open_routes", Menu.Mode.TITLE)
			await _frames(2)],
		["solo_city_row", func():
			m.set("_route_sel", int(m.call("_route_of", Menu.RANDOM_CITY)))
			m.call("_build_routes")],
		["solo_b2b_row", func():
			# (two sets run before, to pick one again; what was kept here goes back after)
			if not has_meta("keep_sets"):
				set_meta("keep_sets", FileAccess.get_file_as_string(BackToBack.SETS_FILE) if FileAccess.file_exists(BackToBack.SETS_FILE) else "")
			BackToBack.submit_set(["res://data/maps/city_9255_gear.json", "res://data/maps/city_10308_gear.json", "res://data/maps/city_8148_gear.json"], "", 23111)
			BackToBack.submit_set(["res://data/maps/city_8148_gear.json", "res://data/maps/city_9255_gear.json", "res://data/maps/city_10308_gear.json"], "Vertical", 22420)
			BackToBack.save_set(["res://data/maps/city_9255_gear.json", "res://data/maps/city_10308_gear.json", "res://data/maps/city_8148_gear.json"])
			BackToBack.save_set(["res://data/maps/city_8148_gear.json", "res://data/maps/city_9255_gear.json", "res://data/maps/city_10308_gear.json"])
			m.set("_route_sel", int(m.call("_route_of", Menu.B2B_SET)))
			m.set("_b2b_pick", -1)
			m.call("_build_routes")],
		["solo_saved_tab", func():
			# (two saved cities for the tab; what was saved here goes back after)
			if not has_meta("keep_saved"):
				set_meta("keep_saved", FileAccess.get_file_as_string(Menu.SAVED_CITIES) if FileAccess.file_exists(Menu.SAVED_CITIES) else "")
			var f := FileAccess.open(Menu.SAVED_CITIES, FileAccess.WRITE)
			f.store_string(JSON.stringify(["res://data/maps/city_8148_gear.json", "res://data/maps/city_9255_gear.json"]))
			f.close()
			m.call("_make_route_list")
			m.call("_set_tab", "cities")],
		["solo_routes_tab", func():
			m.call("_set_tab", "routes")],
		["solo_all_tab", func():
			m.call("_set_tab", "all")],
		["solo_limit", func():
			ShiftLimit.cap = 10
			m.call("_build_routes")
			ShiftLimit.cap = 0],
		["b2b_results", func():
			m.open_results({"b2b": true, "cities": ["res://data/maps/city_8148_gear.json", "res://data/maps/city_9255_gear.json", "res://data/maps/city_10308_gear.json"],
				"legs": [7400, 8120, 6900], "total": 22420, "style": "Vertical", "prev_best": 23000, "stats": lv.stats, "rank": 2, "ticks": 6900,
				"par": lv.par(), "prev_splits": [], "secrets": 0, "secrets_total": 0, "closing": ""})],
		["results_practice", func():
			m.open_results({"stats": lv.stats, "rank": 2, "prev_splits": [], "par": lv.par(), "ticks": 7400, "prev_best": 7800, "practice": true,
				"secrets": 1, "secrets_total": 3, "closing": ""})],
		["results_limit", func():
			m.open_results({"stats": lv.stats, "rank": 2, "prev_splits": [], "par": lv.par(), "ticks": 7400, "prev_best": 7800,
				"shift_cap": 10, "shifts_used": 8, "shift_prev": 7600, "secrets": 1, "secrets_total": 3, "closing": ""})],
		["locker", func():
			Cosmetics.owned = {"glove_hazard": true, "glove_red": true, "glove_carbon": true, "trail_ember": true, "watch_neon": true}
			Cosmetics.equipped = {"glove": "glove_hazard", "watch": "watch_neon", "trail": "", "hat": ""}
			Cosmetics.cases = 4
			Cosmetics.scrap = 14
			Menu._lk_tab = "glove"
			m.set("_lk_sel", 2)
			m.open_locker()],
		["locker_watch", func():  # (the watch's 3D preview, scripts/cosmetics/watch_preview.gd)
			Menu._lk_tab = "watch"
			m.set("_lk_sel", 1)
			m.open_locker()],
		["locker_week", func():
			# (this week's three, one part done and one done: scripts/modes/challenges.gd)
			var wk: Array = Challenges.picks()
			var p := {}
			for i in wk.size():
				var c: Dictionary = wk[i]
				if i == 1:
					p[c["id"]] = ["d%d" % int(int(c["n"]) * 0.6)] if c.has("unit") else ["t1"]
				elif i == 2:
					p[c["id"]] = ["d%d" % int(c["n"])] if c.has("unit") else range(int(c["n"])).map(func(k): return "t%d" % k)
			Cosmetics.weekly = {"w": Challenges.week(), "p": p}
			Menu._lk_tab = "glove"
			m.set("_lk_sel", 2)
			m.open_locker()],
		["locker_hats", func():
			Menu._lk_tab = "hat"
			m.set("_lk_sel", 9)
			m.open_locker()],
		["locker_watches", func():
			Menu._lk_tab = "watch"
			m.set("_lk_sel", 2)
			m.open_locker()],
		["locker_trails", func():
			Menu._lk_tab = "trail"
			m.set("_lk_sel", 2)
			m.open_locker()],
		["case_reel", func():
			var reel := []
			for i in Cosmetics.REEL_LEN:
				reel.append(Cosmetics.ITEMS.keys()[i % Cosmetics.ITEMS.size()])
			reel[Cosmetics.REEL_WIN] = "glove_redline"
			m.set("_reel", {"res": {"id": "glove_redline", "new": true, "scrap": 0, "reel": reel}, "t": 3.0})
			m.open_locker()],
		["case_reel_hats", func():
			# (hats on the reel: their pictures, owner 2026-11-24 "add the hat icons to cases")
			var hats := Cosmetics.ITEMS.keys().filter(func(k): return String(Cosmetics.ITEMS[k]["kind"]) == "hat")
			var reel := []
			for i in Cosmetics.REEL_LEN:
				reel.append(hats[i % hats.size()])
			m.set("_reel", {"res": {"id": String(reel[Cosmetics.REEL_WIN]), "new": true, "scrap": 0, "reel": reel}, "t": 3.0})
			m.open_locker()],
		["case_result", func():
			(m.get("_reel") as Dictionary)["t"] = 5.0
			m.open_locker()
			m.set("_reel", {})],
		["daily", func(): m.open_daily()],
		["coop", func(): m.open_coop()],
		["versus", func(): m.open_versus()],
		["versus_history", func():
			m.set("_vs_hist", true)
			m.set("_vs_hist_off", 0)
			m.set("_vs_hist_rows", _fake_history())
			m.set("_vs_hist_total", 30)
			m.set("_vs_hist_pick", -1)
			m.open_versus()
			m.set("_vs_hist", false)],
		["versus_history_detail", func():
			m.set("_vs_hist", true)
			m.set("_vs_hist_rows", _fake_history())
			m.set("_vs_hist_total", 30)
			m.set("_vs_hist_pick", 4)
			m.open_versus()
			m.set("_vs_hist", false)
			m.set("_vs_hist_pick", -1)],
		["versus_history_page2", func():
			m.set("_vs_hist", true)
			m.set("_vs_hist_off", 11)
			m.set("_vs_hist_rows", _fake_history())
			m.set("_vs_hist_total", 30)
			m.set("_vs_hist_pick", -1)
			m.open_versus()
			m.set("_vs_hist", false)
			m.set("_vs_hist_off", 0)],
		["daily_past", func():
			var now2 := Time.get_unix_time_from_system() * 1000.0
			var keep: Dictionary = Boards.daily
			Boards.daily = {"ok": true, "date": "2026-11-18", "today": "2026-11-23", "level": "res://data/maps/city_8148_gear.json",
				"total": 7, "me": {"rank": 1, "ticks": 1894}, "top": [{"rank": 1, "name": Boards.full_name(), "ticks": 1894},
				{"rank": 2, "name": "Longername_twelve", "ticks": 2210}]}
			Boards.set("_daily_at", Time.get_ticks_msec())
			m.set("_daily_view", "2026-11-18")
			m.open_daily()
			m.set("_daily_view", "")
			Boards.daily = keep
			var _n := now2],
		["versus_queue", func():
			Versus.phase = "queue"
			Versus.game = {"id": "K7Q2M", "kind": "unranked", "players": ["Abhi", null]}
			Versus.queue_since = Time.get_ticks_msec() - 65000
			m.open_versus()],
		["versus_lobby_host", func():
			Versus.phase = "lobby"
			Versus.game = {"id": "K7Q2M", "kind": "friends", "players": [Boards.full_name(), "Kai"], "lobby": true, "started": false, "guest_ready": true,
				"mode": "rounds", "rounds_n": 3, "minutes": 3, "round_ms": 180000, "legs": 3, "style": "", "shifts": 0,
				"picks": ["res://data/maps/city_8148_gear.json", "", ""]}
			m.set("_lb_slot", 2)
			m.open_versus()
			m.set("_lb_slot", -1)],
		["versus_lobby_custom", func():
			Versus.game["rounds_n"] = 7
			Versus.game["minutes"] = 13
			Versus.game["mode"] = "b2b"
			Versus.game["legs"] = 4
			Versus.game["shifts"] = 23
			m.set("_lb_custom", "minutes")
			m.open_versus()
			m.set("_lb_custom", "")],
		["versus_lobby_guest", func():
			Versus.game["players"] = ["Kai", Boards.full_name()]
			Versus.game["guest_ready"] = false
			m.open_versus()],
		["coop_lobby_host", func():
			Versus.phase = "idle"
			Versus.game = {}
			Coop.phase = "lobby"
			Coop.session = {"id": "R4X9D", "host": Boards.full_name(), "level": "", "style": "Vertical", "shifts": 10, "started": false,
				"members": [{"name": Boards.full_name(), "at": 1}, {"name": "Kai", "at": 2}, {"name": "Mo", "at": 3}]}
			m.open_coop()],
		["coop_lobby_guest", func():
			Coop.session["host"] = "Kai"
			m.open_coop()
			Coop.phase = "idle"
			Coop.session = {}],
		["versus_friend_code", func():
			Versus.phase = "queue"
			Versus.game = {"id": "K7Q2M", "kind": "friends", "players": ["Abhi", null], "mode": "b2b", "legs": 5, "round_ms": 600000, "style": "Fast", "shifts": 10}
			m.open_versus()],
		["account", func():
			Versus.phase = "idle"
			Versus.game = {}
			m.open_account()],
		["replays", func():
			m.set("_rp_cur", {})
			m.open_replays()],
		["replay_page", func():
			m.set("_rp_cur", Replays.saved[1])
			m.set("_rp_msg", "Link copied: https://bezel-playtest.vercel.app/r/ABCD2341")
			m.open_replays()
			m.set("_rp_cur", {})],
		["settings_0", func(): m.open_settings(0)],
		["settings_1", func(): m.open_settings(1)],
		["settings_2", func(): m.open_settings(2)],
		["settings_3", func(): m.open_settings(3)],
		["settings_world", func():
			m.open_settings(0)
			m._settings.set_page(3)],
		["pause", func(): m.open_pause()],
		["pause_endless", func():
			# (Endless's pause: no Last checkpoint)
			lv.set_meta("endless", true)
			m.open_pause()
			lv.remove_meta("endless")],
		["results_toast", func():
			# (a weekly challenge done as the results open: the toast at the top right, over the menus)
			m.open_results({"stats": RunStats.new(), "rank": 3, "prev_splits": [], "par": 64.07, "ticks": 7400, "prev_best": 7800,
				"secrets": 1, "secrets_total": 3, "closing": ""})
			Toast.say("+2 cases · Finish a Vertical city with 3 shifts or fewer")
			await _frames(4)],
		["title_toast", func():
			m.open_title()
			Toast.say("+1 case · 3 days in a row")
			await _frames(4)],
		["coop_pause_host", func():
			Coop.phase = "playing"
			Coop.session = {"id": "R4X9D", "host": Boards.full_name(), "level": "res://data/maps/city_8148_gear.json", "style": "", "shifts": 0, "started": true,
				"members": [{"name": Boards.full_name(), "at": 1}, {"name": "Kai", "at": 2}, {"name": "Mo", "at": 3}]}
			m.open_pause()
			],
		["coop_pause_host_friends", func():
			# (two friends in: each with Watch and the host's Remove, in the Co-op panel)
			Coop.phase = "playing"
			Coop.session = {"id": "R4X9D", "host": Boards.full_name(), "level": "res://data/maps/city_8148_gear.json", "style": "", "shifts": 0, "started": true,
				"members": [{"name": Boards.full_name(), "at": 1}, {"name": "Kai", "at": 2}, {"name": "Mo", "at": 3}]}
			for who in ["Kai", "Mo"]:
				var pr = Coop.Peer.new()
				pr.name = who
				pr.state = "open"
				pr.link = CoopLink.Loop.new()
				Coop.peers[who.to_lower()] = pr
			m.open_pause()
			for k in ["kai", "mo"]:
				Coop.peers.erase(k)
			],
		["results", func():
			m.open_results({"stats": lv.stats, "rank": 2, "prev_splits": [], "par": lv.par(), "ticks": 7400, "prev_best": 7800,
				"secrets": 1, "secrets_total": 3, "closing": ""})],
		["results_saved", func():
			# (after Save replay: the button reads "Copy replay link", in place; owner 2026-11-23 screenshot)
			m.open_results({"stats": lv.stats, "rank": 2, "prev_splits": [], "par": lv.par(), "ticks": 7400, "prev_best": 7800,
				"secrets": 1, "secrets_total": 3, "closing": ""})
			for l in m.get("_root").find_children("*", "Label", true, false):
				if (l as Label).text == "Save replay":
					(l as Label).text = "Copy replay link"
					m.call("_flow_links")],
		["results_note", func():
			m.open_results({"stats": lv.stats, "rank": 2, "prev_splits": [], "par": lv.par(), "ticks": 7400, "prev_best": 7800,
				"secrets": 1, "secrets_total": 3, "closing": ""})
			(m.get("_replay_note") as Label).text = "Replay saved (Account, Replays). Copy replay link shares it."],
		["results_board", func():
			# (online, the board up: you #4 of 30, in the top 10)
			_fake_board([4])
			m.open_results({"stats": lv.stats, "rank": 2, "prev_splits": [], "par": lv.par(), "ticks": 7400, "prev_best": 7800,
				"secrets": 1, "secrets_total": 3, "closing": ""})],
		["results_board_below", func():
			# (you #17 of 30: your row after the top 10; an end card's line under the Daily one)
			_fake_board([17])
			m.open_results({"stats": lv.stats, "rank": 2, "prev_splits": [], "par": lv.par(), "ticks": 7400, "prev_best": 7800,
				"secrets": 1, "secrets_total": 3, "closing": "Pacers still moving: 1"})
			(Boards.get("_boards") as Dictionary).erase(lv.route_path())],
		["card", func(): m.open_card([["cadence", "PC-417. Street lanes close to Pacers at 22:00. Rooftop access only. Keep moving."]], func(): pass)],
		# twists (scripts/modes/mutators.gd) and Knockout (scripts/net/knockout.gd; mockup qa/out/mockups/knockout.html)
		["solo_twist", func():
			lv.Mutators.pick = "ice"
			m.call("_open_routes", Menu.Mode.TITLE)
			m.set("_route_sel", int(m.call("_route_of", Menu.RANDOM_CITY)))
			m.set("_route_opt", 1)
			m.call("_build_routes")
			lv.Mutators.pick = ""],
		["results_twist", func():
			m.open_results({"stats": lv.stats, "rank": 2, "prev_splits": [], "par": lv.par(), "ticks": 7400, "prev_best": 7800, "twist": "low_grav",
				"secrets": 1, "secrets_total": 3, "closing": ""})],
		["coop_lobby_knockout", func():
			Coop.phase = "lobby"
			Coop.session = {"id": "R4X9D", "host": Boards.full_name(), "level": "", "style": "Vertical", "shifts": 0, "started": false,
				"members": [{"name": Boards.full_name(), "at": 1}, {"name": "Kai", "at": 2}, {"name": "Mo", "at": 3}]}
			Coop.ko.cfg = {"mode": "knockout", "twists": true}
			m.open_coop()],
		["coop_lobby_knockout_guest", func():
			Coop.session["host"] = "Kai"
			m.open_coop()
			Coop.phase = "idle"
			Coop.session = {}
			Coop.ko.cfg = {"mode": "free", "twists": true}],
		["ko_racing", func(): await _ko_scene("racing")],
		["ko_card", func(): await _ko_scene("card")],
		["ko_won_host", func(): await _ko_scene("won")],
		["ko_won_toast", func():
			# (a Knockout won: the weekly challenge's toast over a screen that isn't paused)
			await _ko_scene("won")
			Toast.say("+2 cases · Win a Knockout")
			await _frames(4)],
		["ko_won_guest", func(): await _ko_scene("won", "Kai")],
		["pause_knockout", func():
			await _ko_scene("racing")
			m.open_pause()
			_ko_clear()],
		# Endless (scripts/modes/endless_menu.gd; mockup qa/out/mockups/endless.html): made-up bests and
		# boards in scratch files (_endless_fake), the owner's untouched
		["solo_endless_row", func():
			_endless_fake()
			EndlessMenu.E.redline = false
			m.call("_open_routes", Menu.Mode.TITLE)
			m.set("_route_sel", int(m.call("_route_of", EndlessMenu.ROW)))
			m.call("_build_routes")],
		["solo_endless_redline", func():
			_endless_fake()
			EndlessMenu.E.redline = true
			m.call("_build_routes")],
		["daily_endless", func():
			_endless_fake()
			EndlessMenu.E.redline = false
			EndlessMenu.daily_tab = "endless"
			m.open_daily()
			EndlessMenu.daily_tab = "city"],
		["results_endless", func():
			_endless_fake()
			EndlessMenu.results(m, {"dist": 1240.4, "secs": 82.4, "reason": "fell", "prev_best": 1122.0, "seed": 7, "redline": false,
				"daily": false, "date": "", "stage": 2})],
		["results_endless_daily", func():
			_endless_fake()
			EndlessMenu.results(m, {"dist": 734.0, "secs": 51.0, "reason": "redline", "prev_best": 1240.0, "seed": 7, "redline": false,
				"daily": true, "date": "2026-11-23", "stage": 1})],
		# Escape (scripts/modes/escape*.gd; mockup qa/out/mockups/escape.html): the Challenge row's chip on Random
		# city, and both results, with a made-up run (nothing is written)
		["solo_escape", func():
			m.call("_open_routes", Menu.Mode.TITLE)
			m.set("_route_sel", int(m.call("_route_of", Menu.RANDOM_CITY)))
			m.call("_set_challenge", "escape")
			m.call("_build_routes")
			m.call("_set_challenge", 0)],
		["results_escaped", func():
			m.open_results(_escape_info(true))],
		["results_caught", func():
			m.open_results(_escape_info(false))],
	]


const EndlessMenu := preload("res://scripts/modes/endless_menu.gd")
const Challenges := preload("res://scripts/modes/challenges.gd")
const Toast := preload("res://scripts/ui/toast.gd")


## A made-up Escape result (a run of 64 s with 14 shifts, the gap rising and dipping).
func _escape_info(escaped: bool) -> Dictionary:
	var tr := []
	var secs := 64.1 if escaped else 37.4
	var t := 4.0
	while t < secs:
		tr.append([t, maxf(6.0 + 30.0 * sin(t * 0.21) + t * 0.6 - (0.0 if escaped else maxf(t - 25.0, 0.0) * 3.0), 0.0), 1 if t < 20.0 else (2 if t < 50.0 else 1)])
		t += 0.25
	return {"escape": true, "escaped": escaped, "gap": 47.3 if escaped else 0.0, "left": 0.0 if escaped else 281.0, "secs": secs,
		"closest": 19.2 if escaped else 0.0, "shifts": 14, "pace": 14.0 if escaped else 12.7, "trace": tr,
		"shift_ts": [3.1, 7.9, 12.0, 15.5, 19.8, 22.4, 28.0, 31.2, 36.1, 40.0, 44.5, 50.2, 55.0, 59.9].filter(func(x): return x < secs),
		"prev": {"escaped": true, "gap": 31.0, "left": 0.0, "secs": 66.0}, "path": lv.route_path(), "new_best": escaped}


## Endless's made-up bests, boards and Daily Endless, in scratch files (removed in _exit_tree).
func _endless_fake() -> void:
	if has_meta("endless_fake"):
		return
	set_meta("endless_fake", true)
	var st := EndlessMenu.Store
	st.file = "user://ui_audit_endless.json"
	st.streak_file = "user://ui_audit_endless_streak.json"
	var f := FileAccess.open(st.file, FileAccess.WRITE)
	f.store_string(JSON.stringify({"endless": {"dist": 1240.4, "secs": 82.4, "seed": 7, "sent": true, "v": 1},
		"endless_redline": {"dist": 640.0, "secs": 50.0, "seed": 9, "sent": true, "v": 1}}))
	f.close()
	var sf := FileAccess.open(st.streak_file, FileAccess.WRITE)
	sf.store_string(JSON.stringify({"last": "2026-11-23", "count": 3, "best": {"2026-11-23": 1240.0}}))
	sf.close()
	var names := ["Kai", "Sprite", "Mo", "Abhi", "Longername_twelve", "Rin", "Tess", "Q", "Zed", "Ana"]
	var top := range(10).map(func(i): return {"rank": i + 1, "name": names[i], "dist": 4120.0 - i * 380.0, "secs": 200.0})
	st.boards["endless"] = {"top": top, "total": 41, "me": {"rank": 4, "dist": 2980.0}, "offline": false}
	st.boards["endless_redline"] = {"top": top.slice(0, 6), "total": 6, "me": null, "offline": false}
	st.boards["daily:2026-11-23"] = {"top": top, "total": 12, "me": {"rank": 4, "dist": 2980.0}, "offline": false}
	st.daily = {"ok": true, "date": "2026-11-23", "today": "2026-11-23", "seed": 4242, "ends_at": Time.get_unix_time_from_system() * 1000.0 + 5 * 3600 * 1000.0,
		"total": 12, "me": {"rank": 4, "dist": 2980.0}, "top": top}


## A Knockout game in progress, six players (the most a session takes), at `stage`; `boss` runs it.
func _ko_scene(stage: String, boss := "") -> void:
	_ko_clear()
	Coop.ko.card_s = 1.0e6  # (the card stays: the next round would load a new city under the audit)
	Coop.ko.cap_s = 1.0e6
	m.call("_close")
	get_tree().paused = false
	var me := Boards.full_name()
	var names := [me, "Kai", "Sprite", "Mo", "Wren", "Juno"]
	var members := []
	for i in names.size():
		members.append({"name": names[i], "at": i + 1})
		if i > 0:
			var pr = Coop.Peer.new()
			pr.name = names[i]
			pr.state = "open"
			var lp := CoopLink.loop_pair()  # (a live link: an open end with nobody on it would drop them)
			_ko_ends.append(lp[1])
			pr.link = lp[0]
			pr.recv_ms = Time.get_ticks_msec()
			pr.color = Coop.COLORS[(i - 1) % Coop.COLORS.size()]
			Coop.peers[names[i].to_lower()] = pr
	Coop.phase = "playing"
	Coop.session = {"id": "R4X9D", "host": me if boss == "" else boss, "level": lv.route_path(), "started": true, "members": members}
	Coop.level = lv
	var st := {"n": 3, "stage": stage, "path": lv.route_path(), "twist": "ice", "order": names, "host": me if boss == "" else boss, "players": 6,
		"alive": [me, "Kai", "Sprite", "Juno"], "out": [["Mo", 1, "last"], ["Wren", 2, "left"]], "winner": "",
		"result": {"order": [["Kai", 4944], [me, 5262], ["Juno", 5410], ["Sprite", -1]], "out": "Sprite", "why": "last"}}
	if stage == "racing":
		st["result"] = {}
		Coop.race = {"id": 5, "go": Time.get_ticks_msec() - 9000, "went": true, "fins": {}, "by": me}
		lv.run_ticks = 1488
	if stage == "card":
		st["alive"] = [me, "Kai", "Juno"]
		st["out"].append(["Sprite", 3, "last"])
	if stage == "won":
		st["n"] = 5
		st["alive"] = ["Kai"]
		st["winner"] = "Kai"
		st["out"] = [["Mo", 1, "last"], ["Wren", 2, "left"], ["Sprite", 3, "last"], ["Juno", 4, "last"], [me, 5, "last"]]
	Coop.ko.st = st
	Coop.ko.call("_sync_buttons")
	await _frames(4)
	var vs := get_viewport().get_visible_rect().size
	if stage == "card":
		var rc: Rect2 = Coop.ko.card_rect(vs)
		if not Rect2(Vector2.ZERO, vs).encloses(rc):
			issues += 1
			print("AUDIT OFF knockout card %s (window %s)" % [rc, vs])
	if stage == "won" and Coop.ko.won_bottom(vs) > vs.y - 56.0:
		issues += 1
		print("AUDIT OVERLAP knockout winner reaches %d, its footer's at %d" % [Coop.ko.won_bottom(vs), vs.y - 40.0])


var _ko_ends := []


func _ko_clear() -> void:
	_ko_ends = []
	Coop.set("_toast", "")
	Coop.ko.st = {}
	Coop.race = {}
	for k in Coop.peers.keys():
		Coop.peers.erase(k)
	Coop.phase = "idle"
	Coop.session = {}
	Coop.ko.call("_sync_buttons")


## Text past the window's edge, and text on top of other text.
func _check(sz: String, screen: String) -> void:
	var vp := get_viewport().get_visible_rect()
	var root: Control = m.get("_root")
	if root == null:
		return
	var labs := root.find_children("*", "Label", true, false).filter(func(l): return (l as Label).is_visible_in_tree() and (l as Label).text.strip_edges() != "")
	var rects := []
	for l in labs:
		var lab: Label = l
		var r := lab.get_global_rect()
		# (the text's own extent, not a wider box it sits in)
		var tw := lab.get_minimum_size()
		if lab.autowrap_mode == TextServer.AUTOWRAP_OFF:
			var ax := 0.0 if lab.horizontal_alignment == HORIZONTAL_ALIGNMENT_LEFT else (0.5 if lab.horizontal_alignment == HORIZONTAL_ALIGNMENT_CENTER else 1.0)
			r = Rect2(r.position + Vector2((r.size.x - tw.x) * ax, 0), Vector2(tw.x, r.size.y))
		if not vp.encloses(r.grow(-1.0)):
			issues += 1
			print("AUDIT OFF %s %s '%s' at %s (window %s)" % [sz, screen, lab.text.left(40).replace("\n", " "), r, vp.size])
		rects.append([r, lab.text.left(30).replace("\n", " ")])
	# (the toast over the menus, on its own layer: it mustn't sit on a screen's text either)
	var toast := get_tree().root.get_node_or_null(^"BzToast")
	if toast and bool(toast.visible):
		var tl: Label = toast.get("_label")
		var tr := Rect2(tl.global_position + Vector2(tl.size.x - tl.get_minimum_size().x, 0), tl.get_minimum_size())
		if not vp.encloses(tr.grow(-1.0)):
			issues += 1
			print("AUDIT OFF %s %s toast '%s' at %s" % [sz, screen, tl.text.left(40), tr])
		rects.append([tr, "toast: " + tl.text.left(22)])
	for i in rects.size():
		for j in range(i + 1, rects.size()):
			var a: Rect2 = rects[i][0]
			var b: Rect2 = rects[j][0]
			var x := a.intersection(b)
			if x.size.x > 3.0 and x.size.y > 3.0 and x.get_area() > 0.15 * minf(a.get_area(), b.get_area()):
				issues += 1
				print("AUDIT OVERLAP %s %s '%s' x '%s' (%dx%d px)" % [sz, screen, rects[i][1], rects[j][1], x.size.x, x.size.y])


## A page of 1v1 history: long names, left matches, no-finish rounds.
func _fake_history() -> Array:
	var out := []
	var now := Time.get_unix_time_from_system() * 1000.0
	var opps := ["blue", "adi", "Longername_twelve", "Kai", "blue", "Sprite", "Mo", "blue", "Wren", "Q", "Tess"]
	for i in 11:
		var won: int = [0, 1, 0, -1, 0, 1, 0, 0, 1, 0, 0][i]
		var rounds: Array = []
		for r in (3 if i % 3 else 1):
			rounds.append({"city": ["res://data/maps/city_8148_gear.json", "res://data/maps/city_9255_gear.json", "res://data/maps/city_10308_gear.json"][r],
				"mine": null if (i + r) % 4 == 0 else 6000 + r * 911 + i * 37, "theirs": null if (i + r) % 5 == 1 else 6100 + r * 700})
		out.append({"id": "M%d" % i, "opp": opps[i], "won": won, "score": [[0, 2], [2, 0], [1, 2], [1, 1], [0, 0], [2, 1], [0, 2], [10, 12], [2, 0], [0, 2], [0, 1]][i],
			"at": now - i * 3600000.0 * 7, "kind": ["unranked", "friends", "ranked"][i % 3], "left": "you" if i == 4 else ("them" if i == 6 else null), "rounds": rounds})
	return out


func _exit_tree() -> void:
	if has_meta("endless_fake"):
		for fp in ["user://ui_audit_endless.json", "user://ui_audit_endless_streak.json"]:
			if FileAccess.file_exists(fp):
				DirAccess.remove_absolute(fp)
	if has_meta("keep_sets"):
		if String(get_meta("keep_sets")) == "":
			DirAccess.remove_absolute(BackToBack.SETS_FILE)
		else:
			var fs := FileAccess.open(BackToBack.SETS_FILE, FileAccess.WRITE)
			fs.store_string(String(get_meta("keep_sets")))
			fs.close()
	if has_meta("keep_saved"):
		var f := FileAccess.open(Menu.SAVED_CITIES, FileAccess.WRITE)
		f.store_string(String(get_meta("keep_saved")))
		f.close()
	if has_meta("keep_replays"):
		Replays.saved = get_meta("keep_replays")
