extends Node
## The 1v1 screens one after another, live in a window, looping (not a test; owner 2026-11-30: "show
## me the new ui events, play them in a window"): tests/capture_versus.gd's made-up match, each screen
## held DWELL seconds instead of shot.
##   godot --path . --resolution 1280x720 res://tests/versus_demo.tscn
var level: Level
const OUT := "res://qa/out/versus"


const DWELL := 4.0


func _shot(n: String) -> void:
	print("DEMO ", n)
	Versus.set("_busy", true)  # (no polls to a server: the screen stays as it's set)
	if n == "7_round_result":
		Versus.set("_replay_at", Time.get_ticks_msec() + DWELL * 1000.0)
	await get_tree().create_timer(DWELL).timeout


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	DirAccess.make_dir_recursive_absolute(OUT)
	Boards.api = "http://127.0.0.1:9"
	Boards.profile_path = "user://capture_versus_profile.json"
	Boards.set("_profile", {"name": "Abhi", "token": "x".repeat(48), "claimed": true})
	level = load("res://levels/demo_level.tscn").instantiate()
	add_child(level)
	level.player.manual = true
	await get_tree().create_timer(0.8).timeout
	var m: Menu = level.menu
	var now := Time.get_unix_time_from_system() * 1000.0
	var C := "res://data/maps/city_%d_gear.json"
	Versus.record = {"unranked": {"wins": 7, "losses": 4, "draws": 0, "rounds_won": 16, "rounds_lost": 9},
		"friends": {"wins": 3, "losses": 2, "draws": 0, "rounds_won": 7, "rounds_lost": 5},
		"ranked": {"wins": 0, "losses": 0}, "recent": [
			{"opp": "Kai", "kind": "unranked", "won": 1, "score": [2, 1]},
			{"opp": "Sprite", "kind": "friends", "won": 0, "score": [0, 2]},
			{"opp": "Kestrel", "kind": "unranked", "won": 1, "score": [2, 0]}]}
	Versus.opp_record = {"unranked": {"wins": 3, "losses": 2}}
	Versus.set("_rec_for", "K7Q2M")
	m.set("_vs_rec_at", Time.get_ticks_msec())
	m.open_versus()
	await _shot("1_lobby")
	var C0 := "res://data/maps/city_%d_gear.json"
	var t0 := Time.get_unix_time_from_system() * 1000.0
	m.set("_vs_hist", true)
	m.set("_vs_hist_total", 14)
	m.set("_vs_hist_rows", [
		{"opp": "Kai", "kind": "unranked", "won": 1, "score": [2, 1], "at": t0 - 600000, "rounds": [
			{"city": C0 % 8395, "mine": 7718, "theirs": 7932}, {"city": C0 % 9102, "mine": 7176, "theirs": 6889}, {"city": C0 % 8211, "mine": 7802, "theirs": null}]},
		{"opp": "Sprite", "kind": "friends", "won": 0, "score": [0, 2], "at": t0 - 7200000, "left": "them", "rounds": [
			{"city": C0 % 8133, "mine": 8001, "theirs": 7700}, {"city": C0 % 8148, "mine": null, "theirs": 9100}]},
		{"opp": "Kestrel", "kind": "unranked", "won": 1, "score": [2, 0], "at": t0 - 90000000, "rounds": [
			{"city": C0 % 8140, "mine": 6600, "theirs": 6720}, {"city": C0 % 8139, "mine": 7100, "theirs": 7300}]}])
	m.open_versus()
	await _shot("1b_history")
	m.set("_vs_hist_pick", 0)
	m.open_versus()
	await _shot("1c_history_rounds")
	m.set("_vs_hist_pick", -1)
	m.set("_vs_hist", false)
	m.set("_vs_board", true)
	m.set("_vs_board_data", {"total": 14, "top": [
		{"rank": 1, "name": "Kestrel", "wins": 9, "losses": 3, "rate": 0.75, "rounds": 0.68},
		{"rank": 2, "name": "Abhi", "wins": 7, "losses": 4, "rate": 0.64, "rounds": 0.62},
		{"rank": 3, "name": "Kai", "wins": 5, "losses": 5, "rate": 0.5, "rounds": 0.51},
		{"rank": 4, "name": "Sprite", "wins": 2, "losses": 6, "rate": 0.25, "rounds": 0.33}]})
	m.open_versus()
	await _shot("1d_leaderboard")
	m.set("_vs_board", false)
	# the account page, signed in (made-up standing and bests)
	Boards.account = {"total": 41, "you": {"rank": 6, "points": 23840, "levels": 19}, "mine": [
		{"level": "res://data/maps/city_8148_gear.json", "ticks": 7302, "rank": 1, "total": 9},
		{"level": "res://levels/overpass.tscn", "ticks": 9120, "rank": 2, "total": 23},
		{"level": "res://data/maps/city_9211_gear.json", "ticks": 6110, "rank": 3, "total": 5},
		{"level": "res://data/maps/city_8475_gear.json", "ticks": 7001, "rank": 4, "total": 6}]}
	Boards.account_best = {"res://data/maps/city_8148_gear.json": 7302, "res://levels/overpass.tscn": 9120, "res://data/maps/city_9211_gear.json": 6110, "res://data/maps/city_8475_gear.json": 7001}
	Boards.synced_at = Time.get_ticks_msec() - 5000
	m.set("_acct_asked", Time.get_ticks_msec())
	m.open_account()
	await _shot("1e_account")
	Versus.game = {"id": "K7Q2M", "kind": "friends", "players": ["Abhi", null], "open": false}
	Versus.phase = "queue"
	m.open_versus()
	await _shot("2_friend_code")
	Versus.game = {"id": "R2D2X", "kind": "unranked", "players": ["Abhi", null], "open": true}
	Versus.queue_since = Time.get_ticks_msec() - 12000
	m.open_versus()
	await _shot("3_finding")
	# the match
	var g := {"id": "K7Q2M", "kind": "unranked", "players": ["Abhi", "Kai"], "score": [0, 0], "round": 0, "round_ms": 180000,
		"now": now, "over": false, "winner": null, "abandoned": null, "rematch": null,
		"rounds": [{"city": C % 8395, "state": "starting", "start_at": now + 600000, "end_at": now + 780000, "best": [null, null], "finished": [false, false]}]}
	Versus.game = g
	Versus.set("_offset_ms", 0.0)
	Versus.set("_round", 0)
	Versus.phase = "loading"
	m.call("_close")
	var ld := get_node("/root/Loading")
	ld.set("painter", Versus._paint_found)
	await ld.begin("City 8395")
	await _shot("4_match_found")
	ld.finish()
	await get_tree().create_timer(1.2).timeout
	Versus.set("_level", null)
	(g["rounds"][0] as Dictionary)["start_at"] = Time.get_unix_time_from_system() * 1000.0 + 2600.0
	Versus.phase = "countdown"
	await _shot("5_countdown")
	g["rounds"] = [{"city": C % 8395, "state": "done", "best": [7718, 7932], "finished": [true, true], "winner": 0},
		{"city": C % 9102, "state": "running", "start_at": now - 29000, "end_at": now + 151000, "best": [7718, null], "finished": [true, true]}]
	g["score"] = [1, 0]
	g["round"] = 1
	Versus.set("_round", 1)
	Versus.set("_best", 7718)
	Versus.set("_runs", 3)
	Versus.set("_toast", "New best 1:04.32 · go again")
	Versus.set("_toast_t", 30.0)
	Versus.phase = "racing"
	await _shot("6_racing")
	Versus.set("_round", 0)
	Versus.set("_replay_at", Time.get_ticks_msec() + 3000.0)
	Versus.phase = "result"
	await _shot("7_round_result")
	g["rounds"] = [{"city": C % 8395, "state": "done", "best": [7718, 7932], "winner": 0},
		{"city": C % 9102, "state": "done", "best": [7176, 6889], "winner": 1},
		{"city": C % 8211, "state": "done", "best": [7802, null], "winner": 0}]
	g["score"] = [2, 1]
	g["over"] = true
	g["winner"] = 0
	g["rematch"] = {"by": "Kai", "id": "ZZZZZ"}
	Versus.set("_toast_t", 0.0)
	Versus.phase = "over"
	await _shot("8_match_over")
	Versus.phase = "idle"
	Versus.game = {}
	Versus.pending = {"id": "K7Q2M", "players": ["Abhi", "Kai"], "score": [1, 0], "round": 1, "now": now,
		"rounds": [{}, {"end_at": now + 100000}]}
	await _shot("9_rejoin")
	Versus.pending = {}
	get_tree().reload_current_scene.call_deferred()  # (round again)
