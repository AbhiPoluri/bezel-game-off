extends Node
## The bezel transitions mid-motion (owner 2026-11-26: the flood Levels, title <-> Levels, the pick's
## flood, the pause, the resume, the dive): each transition seeked to a few times and screenshotted to
## qa/out/bezel/<size>/<name>.png, to hold against the mockups (ui_lab/levels: flood_transition,
## t_dive, t_pause2, t_back). Not a pass/fail test. Windowed (it needs the renderer):
##   godot --path . res://tests/capture_bezel.tscn [-- --size=1920x1080]

const OUT := "res://qa/out/bezel"

var lv: Level
var m: Menu
var dir := ""


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	var sz := "1920x1080"
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--size="):
			sz = a.substr(7)
	var wh := sz.split("x")
	DisplayServer.window_set_size(Vector2i(int(wh[0]), int(wh[1])))
	dir = "%s/%s" % [OUT, sz]
	DirAccess.make_dir_recursive_absolute(dir)
	Menu.instant = false
	Menu.booted = true
	Boards.api = "http://127.0.0.1:9"
	var mpath := "res://data/maps/city_8148_gear.json"
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	lv = MapBuilder.build(JSON.parse_string(mtext))
	lv.map_path = mpath
	add_child(lv)
	lv.player.manual = true
	await _frames(30)
	m = lv.menu
	# two saved cities (this one among them: Run restarts it in place, so the dive plays here)
	var keep := FileAccess.get_file_as_string(Menu.SAVED_CITIES) if FileAccess.file_exists(Menu.SAVED_CITIES) else ""
	var f := FileAccess.open(Menu.SAVED_CITIES, FileAccess.WRITE)
	f.store_string(JSON.stringify([mpath, "res://data/maps/city_9255_gear.json"]))
	f.close()
	m.call("_make_route_list")
	await _run()
	if keep == "":
		DirAccess.remove_absolute(Menu.SAVED_CITIES)
	else:
		f = FileAccess.open(Menu.SAVED_CITIES, FileAccess.WRITE)
		f.store_string(keep)
		f.close()
	print("BEZEL CAPTURES DONE")
	get_tree().quit()


func _run() -> void:
	# the title, then Solo: the flood out of the title bezel
	m.open_title()
	await _wait(0.6)
	var dial: TitleRing = m.get("_dial")
	for i in dial.options.size():
		if String(dial.options[i]["id"]) == "play":
			m.call("_title_select", i, true)
	await _wait(0.4)
	await _shot("title")
	m.call("_title_to_levels")
	for t in [0.2, 0.4, 0.6, 0.8, 1.0, 1.25]:
		await _seek_shot(func(): m.tr_seek(t), "title_in_%04d" % int(t * 1000))
	await _wait(1.2)
	await _shot("levels_landed")
	# a pick on Levels: the new colour floods out of the ring
	_pick(Menu.RANDOM_CITY)
	await _wait(1.6)
	await _shot("levels_random")
	await _wait(1.9)
	await _shot("levels_random_turning")  # (Random city's model fading to the next city)
	for gp in ["res://levels/overpass.tscn", Menu.B2B_SET, "endless:run"]:
		if int(m.call("_route_of", gp)) >= 0:
			_pick(gp)
			await _wait(1.0)
			await _shot("glass_" + gp.get_file().get_basename().replace(":", "_"))
	_pick(lv.route_path())
	var fx: BezelFx = m.get("_fx")
	for t in [0.15, 0.33, 0.5]:
		await _seek_shot(func(): fx.seek_flood(t), "pick_flood_%04d" % int(t * 1000))
	await _wait(1.5)
	await _shot("levels_saved")
	# back to the title: the colour drains into the ring
	m.call("_route_back")
	for t in [0.2, 0.4, 0.6, 0.8]:
		await _seek_shot(func(): m.tr_seek(t), "title_back_%04d" % int(t * 1000))
	await _wait(1.2)
	await _shot("title_back_landed")
	await _floods()
	# the pause, and resume
	m.call("_close")
	get_tree().paused = false
	lv._at_title = false
	await _wait(0.3)
	m.open_pause()
	for t in [0.2, 0.4, 0.6, 0.9]:
		await _seek_shot(func(): m.tr_seek(t), "pause_in_%04d" % int(t * 1000))
	await _wait(1.0)
	await _shot("pause")
	m.resume()
	for t in [0.12, 0.25]:
		await _seek_shot(func(): m.tr_seek(t), "resume_%04d" % int(t * 1000))
	await _wait(0.8)
	# the dive: Levels -> run (this city, restarted in place)
	m.call("_open_routes", Menu.Mode.TITLE)
	_pick(lv.route_path())
	await _wait(1.0)
	m.call("_start_route", m.call("_route_of", lv.route_path()))
	for t in [0.15, 0.3]:
		await _seek_shot(func(): m.tr_seek(t), "dive_out_%04d" % int(t * 1000))
	await _wait(0.4)
	var dv: BezelDive = null
	for n in get_tree().root.get_children():
		if n is BezelDive:
			dv = n
	if dv:
		dv.seek(-1.0)
		await _shot("dive_hold")
		for t in [0.1, 0.3, 0.5, 0.7, 0.8, 0.95]:
			if is_instance_valid(dv):
				await _seek_shot(func(): if is_instance_valid(dv): dv.seek(t), "dive_%04d" % int(t * 1000))
	await _wait(1.0)
	await _shot("run")


## The flood family past Levels (owner 2026-11-26): each title item's colour flooding out of the title
## ring into its screen, the screen landed (its glass's model given time to be made), and the drain
## back; Settings from the pause; the Settings glass before and after a look change (it's the live
## world). Made-up data as tests/ui_audit.gd's, in memory only.
func _floods() -> void:
	Boards.profile_path = "user://capture_bezel_profile.json"
	Boards.set("_profile", {"name": "Abhi", "token": "x".repeat(48), "claimed": true})
	var now := Time.get_unix_time_from_system() * 1000.0
	Boards.daily = {"ok": true, "date": "2026-11-26", "today": "2026-11-26", "level": "res://data/maps/city_8148_gear.json",
		"ends_at": now + 5 * 3600 * 1000.0, "total": 212, "me": {"rank": 4, "ticks": 7400},
		"top": (range(10).map(func(i): return {"rank": i + 1, "name": ["Kai", "Sprite", "Mo", "Abhi", "Longername_twelve", "Rin", "Tess", "Q", "Zed", "Ana"][i], "ticks": 6900 + i * 130}))}
	Boards.set("_daily_at", Time.get_ticks_msec())
	Versus.record = {"unranked": {"wins": 12, "losses": 9, "draws": 1, "rounds_won": 30, "rounds_lost": 24},
		"friends": {"wins": 3, "losses": 4, "draws": 0, "rounds_won": 8, "rounds_lost": 9}, "ranked": {}, "recent": []}
	Versus.online = {"searching": 2, "in_matches": 6, "in_coop": 3, "last_match_at": now - 180000.0}
	for id in ["daily", "coop", "versus", "locker", "settings"]:
		if id == "coop":
			# (a lobby, three of you, one friend connected: the ring's dots)
			Coop.phase = "lobby"
			Coop.session = {"id": "R4X9D", "host": Boards.full_name(), "level": "res://data/maps/city_9255_gear.json", "style": "", "shifts": 0, "started": false,
				"members": [{"name": Boards.full_name(), "at": 1}, {"name": "Kai", "at": 2}, {"name": "Mo", "at": 3}]}
			var pr = Coop.Peer.new()
			pr.name = "Kai"
			pr.state = "open"
			pr.link = CoopLink.Loop.new()
			pr.color = Coop.COLORS[0]
			Coop.peers["kai"] = pr
		m.open_title()
		await _wait(0.5)
		var dial: TitleRing = m.get("_dial")
		for i in dial.options.size():
			if String(dial.options[i]["id"]) == id:
				m.call("_title_select", i, true)
		await _wait(0.3)
		m.call("_title_accept")
		for t in [0.3, 0.6, 0.9]:
			await _seek_shot(func(): m.tr_seek(t), "%s_in_%04d" % [id, int(t * 1000)])
		await _wait(2.0)
		await _shot(id)
		if id == "settings":
			# the glass is the world behind: a look change shows in it
			m._settings.set_page(3)
			await _wait(0.4)
			await _shot("settings_world_before")
			var keep := Settings.look()
			Settings.set_look("sodium" if keep != "sodium" else "base", lv, false)
			await _wait(0.6)
			await _shot("settings_world_after")
			Settings.set_look(keep, lv, false)
			m._settings.back.call()
		else:
			m.call("_levels_to_title")
		await _seek_shot(func(): m.tr_seek(0.35), "%s_out_0350" % id)
		await _wait(1.2)
		if id == "coop":
			Coop.peers.erase("kai")
			Coop.phase = "idle"
			Coop.session = {}
	# Settings from the pause: its colour floods out of the pause's ring
	m.call("_close")
	get_tree().paused = false
	lv._at_title = false
	await _wait(0.3)
	m.open_pause()
	await _wait(1.3)
	m.open_settings()
	for t in [0.2, 0.4]:
		await _seek_shot(func(): m.tr_seek(t), "pause_settings_%04d" % int(t * 1000))
	await _wait(0.8)
	await _shot("pause_settings")
	m.resume()
	await _wait(0.5)
	lv._at_title = true


func _pick(path: String) -> void:
	m.call("_set_tab", "all")
	m.set("_route_sel", int(m.call("_route_of", path)))
	m.call("_build_routes")


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame


func _wait(s: float) -> void:
	await get_tree().create_timer(s, true, false, true).timeout


## Seek, let a frame pass (a screenshot's save makes the next frame's step long), seek again, shoot.
func _seek_shot(seek: Callable, nm: String) -> void:
	seek.call()
	await get_tree().process_frame
	seek.call()
	await _shot(nm)


func _shot(nm: String) -> void:
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png("%s/%s.png" % [dir, nm])
