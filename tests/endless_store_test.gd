extends Node
## Endless's bests, streak and the run's life (scripts/modes/endless_store.gd, endless.gd): the day's
## seed is the server's (lib/endless.js seedFor), a best is kept only when it's further, the Daily
## Endless streak runs and breaks by Pacific day, a restart builds the course from its start again
## (same seed, distance 0, the player at the spawn), and a fall ends the run with its distance.
## Scratch files only; nothing of the owner's is touched.
##   godot --headless --path . res://tests/test_main.tscn -- --test=endless_store

const Store := preload("res://scripts/modes/endless_store.gd")
const E := preload("res://scripts/modes/endless.gd")
var t := T.new("endless_store")


func _ready() -> void:
	Boards.api = ""
	Store.file = "user://test_endless_%d.json" % OS.get_process_id()
	Store.streak_file = "user://test_endless_streak_%d.json" % OS.get_process_id()
	# the day's seed: python3 -c "import hashlib;h=hashlib.sha256(b'bezel-endless:2026-11-24').digest();print(int.from_bytes(h[:4],'big')%99999989+1)"
	var py := 33888224  # (the server's seedFor("2026-11-24"), from the python line above)
	var s1 := Store.daily_seed("2026-11-24")
	t.check("the day's seed is the same every time, and another day's differs", s1 == Store.daily_seed("2026-11-24") and s1 != Store.daily_seed("2026-11-25") and s1 > 0, str(s1))
	if py > 0:
		t.check("the day's seed matches the server's hash", s1 == py, "%d vs %d" % [s1, py])
	t.check("boards: any seed, Redline, the day", Store.key(false, false, "") == "endless" and Store.key(true, false, "") == "endless_redline"
		and Store.key(false, true, "2026-11-24") == "daily:2026-11-24", "")
	Store.submit("endless", 500.0, 40.0, 7)
	Store.submit("endless", 300.0, 30.0, 8)
	t.check("a shorter run keeps your best", is_equal_approx(Store.best("endless"), 500.0), str(Store.best("endless")))
	var prev := Store.submit("endless", 812.36, 60.0, 9)
	t.check("a longer one replaces it, and says what it beat", is_equal_approx(Store.best("endless"), 812.4) and is_equal_approx(prev, 500.0), "%.1f %.1f" % [Store.best("endless"), prev])
	t.check("Redline's best is its own", Store.best("endless_redline") == 0.0, "")
	Store.mark_daily_played("2026-11-22", 100.0)
	Store.mark_daily_played("2026-11-23", 200.0)
	Store.mark_daily_played("2026-11-23", 150.0)
	t.check("days in a row: two, a second run the same day doesn't count twice", Store.streak_days("2026-11-23") == 2 and Store.streak_days("2026-11-24") == 2, str(Store.streak()))
	t.check("the day's best is kept", is_equal_approx(Store.day_best("2026-11-23"), 200.0), "")
	t.check("a missed day: the run of days is over", Store.streak_days("2026-11-26") == 0, "")
	Store.mark_daily_played("2026-11-26", 50.0)
	t.check("and starts again", Store.streak_days("2026-11-26") == 1, "")
	t.check("metres read with a thousands comma", Store.fmt_m(1240.4) == "1,240 m" and Store.fmt_m(87.0) == "87 m" and Store.fmt_m(10002.0) == "10,002 m", Store.fmt_m(1240.4))
	# the run's life
	E.seed = 4242
	E.redline = false
	E.daily = false
	E.headless = true
	var e: Node = E.new()
	add_child(e)
	var lv: Level = e.get("level")
	var sim := Sim.new(get_tree()).use_player(lv.player)
	await sim.settle(10)
	var first: Array = (e.get("segs") as Array).slice(0, 2).map(func(s): return JSON.stringify(s["pieces"]))
	t.check("the level's path names the seed", lv.route_path() == "endless://4242", lv.route_path())
	t.check("the course is built ahead at the start", (e.get("segs") as Array).filter(func(s): return s.has("root")).size() >= 2, "")
	# run straight down the start roof
	for k in 240:
		lv.player.tick(PlayerInput.make(0, 1.0), Sim.DT)
		await get_tree().physics_frame
	var d0 := float(e.get("best_d"))
	t.check("running forward counts as distance", d0 > 8.0, "%.1f m" % d0)
	lv.restart()
	await get_tree().physics_frame
	var again: Array = (e.get("segs") as Array).slice(0, 2).map(func(s): return JSON.stringify(s["pieces"]))
	t.check("a restart: the same course from its start, distance 0, at the spawn", again == first and float(e.get("best_d")) == 0.0
		and lv.player.global_position.distance_to(lv.get_node("Spawn").global_position) < 0.5, "%.1f" % float(e.get("best_d")))
	# off the side of the start roof: a fall ends the run with what you'd run
	for k in 300:
		lv.player.tick(PlayerInput.make(0, 1.0), Sim.DT)
		await get_tree().physics_frame
	# (80 m out: past the seams' flank buildings, which stand up to 64 m off the line)
	lv.player.global_position = lv.player.global_position + Vector3(80, 0, 0)
	for k in 360:
		lv.player.tick(PlayerInput.new(), Sim.DT)
		await get_tree().physics_frame
		if bool(e.get("ended")):
			break
	t.check("a fall ends the run", bool(e.get("ended")) and String(e.get("end_reason")) == "fell", String(e.get("end_reason")))
	t.check("and the distance stands", float(e.get("best_d")) > 8.0, "%.1f" % float(e.get("best_d")))
	e.queue_free()
	for f in [Store.file, Store.streak_file]:
		if FileAccess.file_exists(f):
			DirAccess.remove_absolute(f)
	t.finish(get_tree())
