extends Node
## Names with passwords (scripts/net/boards.gd, server/leaderboard; owner 2026-11-22: "should add a
## password when u set ur name"), against a local leaderboard server (server/leaderboard/serve.py on
## a scratch folder and port): a short password is refused before asking; a new name is claimed and
## this device signed in (a token kept, not the password, no "#tag"); a best goes up under it; a
## token the server doesn't know is dropped and the board asks again; someone else can't take the
## name; the right password signs back in and the waiting best goes up.
##   godot --headless --path . res://tests/test_main.tscn -- --test=boards

var t := T.new("boards")
var _err := "?"
signal _answered


func _claim(n: String, pw: String) -> String:
	_err = "?"
	Boards.claim(n, pw, func(e: String):
		_err = e
		_answered.emit())
	if _err == "?":
		await _answered
	return _err


func _ready() -> void:
	# (signing in syncs this machine's saved cities and lessons: read them first, put back at the end)
	var keep_saved := FileAccess.get_file_as_string(Menu.SAVED_CITIES) if FileAccess.file_exists(Menu.SAVED_CITIES) else ""
	var keep_wings := FileAccess.get_file_as_string(Level.WINGS_FILE) if FileAccess.file_exists(Level.WINGS_FILE) else ""
	var port := 18000 + (OS.get_process_id() % 1000)
	var home := OS.get_user_data_dir().path_join("boards_test_%d" % OS.get_process_id())
	DirAccess.make_dir_recursive_absolute(home)
	var py := ProjectSettings.globalize_path("res://server/leaderboard/serve.py")
	var pid := OS.create_process("python3", ["-I", py, "--port", str(port), "--data", home.path_join("lb")])
	Boards.api = "http://127.0.0.1:%d" % port
	Boards.profile_path = home.path_join("profile.json")
	Boards.ghost_dir = home.path_join("ghosts")
	Boards.set("_profile", {})
	for i in 40:  # (the server's start)
		await get_tree().create_timer(0.1).timeout
	var who := "Tst%d" % (OS.get_process_id() % 100000)
	var level := "res://tests/lb_selftest_boards_%d.tscn" % OS.get_process_id()

	t.check("a short password is refused here", await _claim(who, "abc") != "", _err)
	t.check("a new name is claimed", await _claim(who, "hunter22") == "", _err)
	var prof: Dictionary = Boards.get("_profile")
	t.check("signed in: a token kept, no password, no tag", Boards.signed_in() and String(prof.get("token", "")).length() >= 32
		and not prof.has("tag") and not JSON.stringify(prof).contains("hunter22"), JSON.stringify(prof))
	t.check("the board name is the plain name", Boards.full_name() == who, Boards.full_name())
	var saved := FileAccess.get_file_as_string(Boards.profile_path)
	t.check("the saved profile has no password", saved != "" and not saved.contains("hunter22"), saved)

	# a best goes up under the name
	var best := {"level": level, "ticks": 8000, "ghost": "", "sent": false}
	Boards.call("_save_best", best)
	Boards.call("_submit", best)
	await Boards.board_changed
	var b := Boards.board_for(level)
	t.check("a best goes up under it", (b.get("you", {}) as Dictionary).get("rank") in [1, 1.0], JSON.stringify(b))

	# a token the server doesn't know (signed out elsewhere, say): dropped, and the board asks again
	prof = Boards.get("_profile")
	prof["token"] = "f".repeat(48)
	var best2 := {"level": level, "ticks": 7500, "ghost": "", "sent": false}
	Boards.call("_save_best", best2)
	Boards.call("_submit", best2)
	await Boards.name_changed
	t.check("an unknown token is dropped and asks again", Boards.needs_sign_in() and Boards.has_name(), JSON.stringify(Boards.get("_profile")))
	t.check("someone else can't take the name", (await _claim(who.to_lower(), "letmein1")).contains("taken"), _err)
	t.check("the right password signs back in", await _claim(who, "hunter22") == "" and Boards.signed_in(), _err)
	for i in 30:  # (the waiting best goes up)
		await get_tree().create_timer(0.1).timeout
		var bb := Boards.board_for(level)
		if (bb.get("you", {}) as Dictionary).get("ticks") in [7500, 7500.0]:
			break
	var you: Dictionary = Boards.board_for(level).get("you", {})
	t.check("the waiting best goes up after signing in", you.get("ticks") in [7500, 7500.0], JSON.stringify(you))

	# the account's save: what's here goes up on the first sync, and a fresh device gets it back
	var sf := FileAccess.open(Menu.SAVED_CITIES, FileAccess.WRITE)
	sf.store_string(JSON.stringify(["res://data/maps/city_8148_gear.json"]))
	sf.close()
	var wf := FileAccess.open(Level.WINGS_FILE, FileAccess.WRITE)
	wf.store_string(JSON.stringify({"legs": true}))
	wf.close()
	(Boards.get("_profile") as Dictionary).erase("synced")
	Boards.sync_save()
	await Boards.save_synced
	for i in 10:
		await get_tree().create_timer(0.1).timeout   # (its push back)
	# a fresh device: nothing saved here, signs in with the password
	DirAccess.remove_absolute(ProjectSettings.globalize_path(Menu.SAVED_CITIES))
	DirAccess.remove_absolute(ProjectSettings.globalize_path(Level.WINGS_FILE))
	Boards.set("_profile", {})
	t.check("a fresh device has nothing saved", Menu.saved_cities().is_empty() and Level.wings_done().is_empty())
	t.check("signing in on it works", await _claim(who, "hunter22") == "", _err)
	await Boards.save_synced
	t.check("the saved city comes back", Menu.saved_cities() == ["res://data/maps/city_8148_gear.json"], str(Menu.saved_cities()))
	t.check("the lesson done comes back", Level.wings_done().has("legs"), str(Level.wings_done()))
	# a best this device thinks it sent, but the board doesn't have (the boards moved to a new database,
	# 2026-11-22): seeing the board puts it back (owner 2026-11-24, "not being displayed properly")
	var lv2 := "res://tests/lb_selftest_repair_%d.tscn" % OS.get_process_id()
	Boards.call("_save_best", {"level": lv2, "ticks": 4321, "ghost": "", "sent": true})
	Boards.refresh_board(lv2)
	var rend := Time.get_ticks_msec() + 12000
	var you2 = null
	while Time.get_ticks_msec() < rend:
		await get_tree().create_timer(0.3).timeout
		you2 = Boards.board_for(lv2).get("you")
		if you2 is Dictionary and you2.get("rank") != null:
			break
	t.check("a best missing from its board goes back up when the board's seen", you2 is Dictionary and int(you2.get("ticks", 0)) == 4321, str(Boards.board_for(lv2)))
	# put the real files back (once the syncs in flight have landed)
	for i in 15:
		await get_tree().create_timer(0.1).timeout
	Boards.set("api", "")
	for pair in [[Menu.SAVED_CITIES, keep_saved], [Level.WINGS_FILE, keep_wings]]:
		if String(pair[1]) == "":
			DirAccess.remove_absolute(ProjectSettings.globalize_path(String(pair[0])))
		else:
			var rf := FileAccess.open(String(pair[0]), FileAccess.WRITE)
			rf.store_string(String(pair[1]))
			rf.close()
	OS.kill(pid)
	t.finish(get_tree())
