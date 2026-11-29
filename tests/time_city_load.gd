extends Node
## How long a city takes to come up, by stage (not a test; owner 2026-11-29: "performance is pretty
## choppy when loading a random city"). Windowed (shaders compile for real):
##   HOME=<throwaway> godot --path . res://tests/time_city_load.tscn

const ShaderWarm := preload("res://scripts/shader_warm.gd")
const CITIES := ["city_8508_gear", "city_9255_gear", "city_8202_gear", "city_9793_gear"]

func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	Menu.booted = true
	Boards.api = "http://127.0.0.1:9"
	# the title first, as the game boots (its level warms its own shaders behind the loading screen)
	var ld0 := get_node("/root/Loading")
	var tb := Time.get_ticks_usec()
	var title: Node = load(ProjectSettings.get_setting("application/run/main_scene")).instantiate()
	add_child(title)
	var f0: int = int(ld0.get("finished_ms"))
	var tf := 0
	while int(ld0.get("finished_ms")) == f0 and tf < 900:
		await get_tree().process_frame
		tf += 1
	print("LOADTIME title (%s) up in %d ms" % [title.name, (Time.get_ticks_usec() - tb) / 1000])
	if not OS.has_environment("NO_CITY_WARM"):
		# (as the boot does: a sample city started and warmed under the boot screen, Level._prewarm_city)
		var tw := Time.get_ticks_usec()
		var worst_w := 0.0
		var lw := Time.get_ticks_usec()
		if ShaderWarm.trial("bg"):
			await title.call("_prewarm_city_bg")
		var st = null if ShaderWarm.trial("bg") else title.call("_prewarm_city")
		while not ShaderWarm.city_warmed or title.find_children("*", "Level", false, false).size() > 0 or title.has_node("PrewarmView"):
			await get_tree().process_frame
			var nw := Time.get_ticks_usec()
			worst_w = maxf(worst_w, (nw - lw) / 1000.0)
			lw = nw
		print("LOADTIME city prewarm in %d ms (worst frame %d ms)" % [(Time.get_ticks_usec() - tw) / 1000, worst_w])
	await _frames(30)
	title.queue_free()
	await _frames(5)
	for c in CITIES:
		var path := "res://data/maps/%s.json" % c
		var t0 := Time.get_ticks_usec()
		var text := FileAccess.get_file_as_string(path) if FileAccess.file_exists(path) \
				else FileAccess.get_file_as_bytes(path + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
		var m = JSON.parse_string(text)
		var t1 := Time.get_ticks_usec()
		var lv: Level = MapBuilder.build(m)
		lv.map_path = path
		var t2 := Time.get_ticks_usec()
		add_child(lv)
		var t3 := Time.get_ticks_usec()
		var omni := lv.find_children("*", "OmniLight3D", true, false).size()
		var spot := lv.find_children("*", "SpotLight3D", true, false).size()
		var dirl := lv.find_children("*", "DirectionalLight3D", true, false).size()
		print("LIGHTS %s omni %d spot %d dir %d" % [c, omni, spot, dirl])
		# frames until the level's warm-up is over (it calls Loading.finish), and the worst frame in that
		var ld := get_node("/root/Loading")
		var worst := 0.0
		var frames := 0
		var last := Time.get_ticks_usec()
		var fin0: int = int(ld.get("finished_ms"))
		while int(ld.get("finished_ms")) == fin0 and frames < 600:
			await get_tree().process_frame
			var now := Time.get_ticks_usec()
			worst = maxf(worst, (now - last) / 1000.0)
			last = now
			frames += 1
		var t4 := Time.get_ticks_usec()
		# then the first 2 s of play
		var worst_play := 0.0
		var over33 := 0
		var t_end := Time.get_ticks_usec() + 2000000
		last = Time.get_ticks_usec()
		while Time.get_ticks_usec() < t_end:
			await get_tree().process_frame
			var now2 := Time.get_ticks_usec()
			var ms := (now2 - last) / 1000.0
			worst_play = maxf(worst_play, ms)
			if ms > 33.0: over33 += 1
			last = now2
		print("LOADTIME %s parse %d ms | build %d ms | add/ready %d ms | warm-up %d ms over %d frames (worst %d ms) | first 2 s: worst frame %d ms, %d frames over 33 ms | pieces %d" % [
			c, (t1 - t0) / 1000, (t2 - t1) / 1000, (t3 - t2) / 1000, (t4 - t3) / 1000, frames, worst, worst_play, over33, (m["pieces"] as Array).size()])
		lv.queue_free()
		await _frames(10)
	get_tree().quit()


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame
