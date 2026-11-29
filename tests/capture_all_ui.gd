extends Node
## Every menu screen, one screenshot each, for the pre-submission look-over (not a test). Windowed:
##   HOME=<throwaway> godot --path . res://tests/capture_all_ui.tscn
## Writes qa/out/all_ui/<n>.png. The boards point at a dead address, so lists show their empty state.

const OUT := "res://qa/out/all_ui"
var lv: Level
var m: Menu


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	DisplayServer.window_set_size(Vector2i(1920, 1080))
	DirAccess.make_dir_recursive_absolute(OUT)
	Menu.instant = true
	Menu.booted = true
	Boards.api = "http://127.0.0.1:9"
	var mpath := "res://data/maps/city_8148_gear.json"
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	lv = MapBuilder.build(JSON.parse_string(mtext))
	lv.map_path = mpath
	add_child(lv)
	lv.player.manual = true
	await _frames(40)
	m = lv.menu
	await _shot("00_hud")
	m.open_title()
	await _shot("01_title", 1.0)
	m._open_routes(Menu.Mode.TITLE)
	await _shot("02_levels", 1.2)
	m.open_daily()
	await _shot("03_daily", 1.0)
	m.open_coop()
	await _shot("04_coop", 1.0)
	m.open_versus()
	await _shot("05_1v1", 1.0)
	m.open_locker()
	await _shot("06_locker", 1.0)
	m.open_account()
	await _shot("07_account", 0.6)
	# (made-up runs and a made-up signed-in name, in the throwaway home: Replays and Account with data)
	var now := int(Time.get_unix_time_from_system())
	Replays.saved = [
		{"id": "", "level": "res://data/maps/city_8148_gear.json", "ticks": 9412, "at": now - 3600, "name": ""},
		{"id": "x1", "level": "res://data/maps/city_9255_gear.json", "ticks": 11873, "at": now - 90000, "name": ""},
		{"id": "x2", "level": "res://data/maps/city_8155_gear.json", "ticks": 8020, "at": now - 200000, "name": ""}]
	m.open_replays()
	await _shot("08_replays", 1.2)
	m._rp_cur = Replays.saved[0]
	m.open_replays()
	await _shot("08b_replay_detail", 1.0)
	m._rp_cur = {}
	Boards._profile = {"name": "Courier", "tag": "a1b2", "token": "t"}
	Boards.account = {"you": {"rank": 12, "points": 48210}, "total": 311, "mine": [
		{"level": "res://data/maps/city_8148_gear.json", "ticks": 9412, "rank": 1, "total": 40},
		{"level": "res://data/maps/city_9255_gear.json", "ticks": 11873, "rank": 3, "total": 52},
		{"level": "res://data/maps/city_8155_gear.json", "ticks": 8020, "rank": 9, "total": 77}]}
	Versus.record = {"unranked": {"wins": 7, "losses": 4}, "friends": {"wins": 2, "losses": 1}}
	m.open_account()
	await _shot("07b_account_signed_in", 0.8)
	Boards._profile = {}
	Boards.account = {}
	Versus.record = {}
	for p in GuideScreen.PAGES.size():
		GuideScreen.page = p
		m.open_guide()
		await _shot("12_guide_%d" % p, 0.6)
	m.open_title()
	await _shot("01b_title_after", 0.8)
	for p in SettingsScreen.PAGES.size():
		m.open_settings(p)
		await _shot("09_settings_%d" % p, 0.6)
	m.resume()
	await _frames(10)
	lv.run_ticks = 7343
	m.open_pause()
	await _shot("10_pause", 0.8)
	m.resume()
	await _frames(10)
	m.open_results(_fake_results())
	await _shot("11_results", 1.5)
	# (as after a real finish: the run recorded, so Save replay shows beside Save city)
	Replays.last = {"level": lv.route_path(), "ticks": 9412, "ghost": "", "name": ""}
	m.resume()
	await _frames(10)
	m.open_results(_fake_results())
	await _shot("11b_results_recorded", 1.5)
	print("ALL UI CAPTURES DONE")
	get_tree().quit()


func _fake_results() -> Dictionary:
	var st := lv.stats
	st.ticks = 9412
	st.band_ticks = [2100, 3600, 2900, 812]
	st.peak_speed = 21.4
	st.peak_flow = 1.0
	st.moves = 23
	st.bonks = 1
	st.move_names = {"Wall run": 7, "Phase pop": 3, "Vault": 5}
	st.cp_ticks = [1500, 3700, 5800, 7900]
	st.bonk_ticks = [4300]
	var v := 6.0
	for i in st.ticks / RunStats.SAMPLE:
		v = clampf(v + sin(i * 0.11) * 0.5 + sin(i * 0.03) * 0.3 + 0.05, 3.0, 21.4)
		st.trace.append(v)
		st.trace_dim.append(0 if v < 9.5 else 1 if v < 13.5 else 2 if v < 17.5 else 3)
	return {"stats": st, "rank": 4, "ticks": 9412, "prev_best": 10170, "prev_splits": [1550, 3900, 6100, 7800],
		"secrets": 1, "secrets_total": 1}


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame


func _shot(n: String, wait := 0.3) -> void:
	await get_tree().create_timer(wait).timeout
	await _frames(6)
	get_viewport().get_texture().get_image().save_png("%s/%s.png" % [OUT, n])
	print("shot ", n)
