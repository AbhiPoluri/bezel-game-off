extends Node
## Practice from a spot (owner 2026-11-23: "practice from a spot is nice but make it invalidate the
## run"): F marks the spot with your speed, look, gear and clock; G puts you back there exactly; that
## run is practice: finishing it keeps no best (nor ghost, board time or replay); a restart counts again.
##   godot --headless --path . res://tests/test_main.tscn -- --test=practice

var t := T.new("practice")


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame


func _ready() -> void:
	Boards.api = ""
	var lv: Level = load("res://levels/demo_level.tscn").instantiate()
	add_child(lv)
	await _frames(5)
	if lv.menu == null:
		var m := Menu.new()
		m.level = lv
		lv.add_child(m)
		lv.menu = m
		await _frames(2)
	lv.set("_at_title", false)
	lv.restart()
	var p := lv.player
	lv.go_spot()
	t.check("G with no spot does nothing (and the run still counts)", not lv.practice, "")
	p.global_position = Vector3(3, 2, -7)
	p.velocity = Vector3(0, 0, -12)
	p.yaw = 0.7
	lv.run_ticks = 480
	lv.set_spot()
	p.global_position = Vector3(40, 9, -90)
	p.velocity = Vector3.ZERO
	p.yaw = -1.0
	lv.run_ticks = 1300
	t.check("marking a spot doesn't make it practice", not lv.practice, "")
	lv.go_spot()
	t.check("G: back at the spot", p.global_position.distance_to(Vector3(3, 2, -7)) < 0.01, str(p.global_position))
	t.check("with its speed and look", p.velocity.distance_to(Vector3(0, 0, -12)) < 0.01 and absf(p.yaw - 0.7) < 0.001, "%s %.2f" % [p.velocity, p.yaw])
	t.check("and its clock, running", lv.run_ticks == 480 and lv.running and bool(lv.get("_timing")), str(lv.run_ticks))
	t.check("the run is practice now", lv.practice, "")
	t.check("a fall still restarts from the top (the checkpoint's the spawn)", (p.checkpoint["pos"] as Vector3).distance_to(Vector3(3, 2, -7)) > 0.5, str(p.checkpoint["pos"]))
	var path := lv.route_path()
	var before := RunStats.best_for(path)
	var last_before := Replays.last.duplicate()
	lv.run_ticks = 7  # (faster than any real best)
	lv.running = false
	lv.call("_on_finished")
	lv.finished.emit(7)
	await _frames(2)
	t.check("finishing a practice run keeps no best", RunStats.best_for(path) == before, "%d -> %d" % [before, RunStats.best_for(path)])
	t.check("nor a replay", Replays.last == last_before, str(Replays.last.get("ticks")))
	lv.restart()
	t.check("a restart: the run counts again", not lv.practice, "")
	t.check("and the spot's still there for the next practice", not (lv.get("_spot") as Dictionary).is_empty(), "")
	t.finish(get_tree())
