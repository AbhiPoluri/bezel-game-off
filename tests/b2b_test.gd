extends Node
## Back to back (scripts/modes/back_to_back.gd; owner 2026-11-23 "back to back sounds awesome"): a
## city of the set finishing moves the set on (its time on the clock, the next city loading, here
## the same one), the level's clock shows the set's, the last finish opens the set's results with
## the total and keeps it as the best for that size and style; the Solo row picks the size.
##   godot --headless --path . res://tests/test_main.tscn -- --test=b2b

var t := T.new("b2b")


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame


func _labels(m: Node) -> Array:
	return m.find_children("*", "Label", true, false).map(func(l): return (l as Label).text)


func _ready() -> void:
	Boards.api = ""
	var keep_sets := FileAccess.get_file_as_string(BackToBack.SETS_FILE) if FileAccess.file_exists(BackToBack.SETS_FILE) else ""
	if FileAccess.file_exists(BackToBack.SETS_FILE):
		DirAccess.remove_absolute(BackToBack.SETS_FILE)
	var mpath := "res://data/maps/city_8148_gear.json"
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	var lv := MapBuilder.build(JSON.parse_string(mtext))
	lv.map_path = mpath
	add_child(lv)
	await _frames(10)
	if lv.menu == null:
		var mm := Menu.new()
		mm.level = lv
		lv.add_child(mm)
		lv.menu = mm
		await _frames(2)
	var m: Menu = lv.menu
	lv.set("_at_title", false)
	var path := lv.route_path()
	# the Solo row
	m.call("_open_routes", Menu.Mode.TITLE)
	await _frames(2)
	var row := -1
	for i in (m.get("_routes") as Array).size():
		if String(m.get("_routes")[i]["path"]) == Menu.B2B_SET:
			row = i
	t.check("Solo has a Back to back row", row >= 0, "")
	m.set("_route_sel", row)
	m.call("_build_routes")
	await _frames(2)
	t.check("its panel: how many cities, the style, Run 3 new cities", _labels(m).has("‹  3 cities  ›") and _labels(m).has("Run 3 new cities"), str(_labels(m).filter(func(x): return String(x).contains("ities"))))
	m.call("_step_count", 1)
	t.check("A / D or a chip: 5 cities", BackToBack.count == 5 and _labels(m).has("Run 5 new cities"), str(BackToBack.count))
	m.call("_step_count", 1)
	# a set of two (the same city twice, so the next city is a restart here)
	BackToBack.start([path, path], "")
	t.check("the set's on this city", BackToBack.on(path), "")
	lv.restart()
	lv.running = false
	lv.run_ticks = 1000
	lv.call("_on_finished")
	t.check("first city done: the set moves on, its time on the clock", BackToBack.leg == 1 and BackToBack.base() == 1000 and BackToBack.active(), "%d %d" % [BackToBack.leg, BackToBack.base()])
	await get_tree().create_timer(1.3).timeout
	t.check("the next city's up (a restart here), its own clock from zero", lv.running and lv.run_ticks == 0, "%s %d" % [lv.running, lv.run_ticks])
	lv.set("_timing", true)
	lv.run_ticks = 240
	lv._process(0.016)
	var timer_text := String((lv.hud.get("_timer") as Label).text) if lv.hud else ""
	t.check("the level's clock shows the set's (1000 + 240 ticks) and which city", lv.hud == null or (timer_text.begins_with(RunStats.fmt(1240)) and timer_text.contains("2 / 2")), timer_text)
	lv.running = false
	lv.run_ticks = 1500
	lv.call("_on_finished")
	t.check("last city done: the set's over", not BackToBack.active(), "")
	await get_tree().create_timer(1.0).timeout
	t.check("the set's results: the total", m.mode == Menu.Mode.RESULTS and _labels(m).has(RunStats.fmt(2500)), str(_labels(m).slice(0, 6)))
	t.check("each city's time", _labels(m).has(RunStats.fmt(1000)) and _labels(m).has(RunStats.fmt(1500)), "")
	t.check("Retry this set, New set, Save set and its style picker", _labels(m).has("Retry this set") and _labels(m).has("New set") and _labels(m).has("Save set") and _labels(m).any(func(x): return String(x).contains("cities ·")), "")
	t.check("kept as this set's best (not a category's)", BackToBack.best_of([path, path]) == 2500 and BackToBack.best_of([path]) == 0, str(BackToBack.best_of([path, path])))
	t.check("first time on this set", _labels(m).has("First time on this set"), "")
	BackToBack.submit_set([path, path], "", 2400)
	m.call("_open_routes", Menu.Mode.TITLE)
	m.set("_route_sel", row)
	m.set("_b2b_pick", -1)
	m.call("_build_routes")
	await _frames(2)
	t.check("a set run isn't on the list till it's saved", BackToBack.sets().is_empty() and not _labels(m).has("SET"), "")
	BackToBack.save_set([path, path])
	t.check("a faster time on the same set beats it", BackToBack.best_of([path, path]) == 2400, str(BackToBack.best_of([path, path])))
	m.call("_open_routes", Menu.Mode.TITLE)
	m.set("_route_sel", row)
	m.set("_b2b_pick", 0)
	m.call("_build_routes")
	await _frames(2)
	t.check("Levels: the set's there to run again, with its best", _labels(m).has("Run this set again") and _labels(m).any(func(x): return String(x).ends_with(RunStats.fmt(2400))), str(_labels(m).filter(func(x): return String(x).contains("·"))))
	if keep_sets != "":
		var f := FileAccess.open(BackToBack.SETS_FILE, FileAccess.WRITE)
		f.store_string(keep_sets)
		f.close()
	else:
		DirAccess.remove_absolute(BackToBack.SETS_FILE)
	t.finish(get_tree())
