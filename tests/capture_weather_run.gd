extends Node
## A video of the weather (not a test): the same stretch of a real City 7 run (your saved ghost, or
## --ghost=<file>) in the replay's chase camera under each weather, a few seconds each, frames to --out.
##   godot --path . --resolution 1280x720 res://tests/capture_weather_run.tscn -- --out=<dir> [--from=10 --secs=5]

const FPS := 30.0


func _ready() -> void:
	var out := "res://qa/out/weather_run"
	var from_s := 10.0
	var secs := 5.0
	var gfile := OS.get_user_data_dir().path_join("ghosts/b958e966d9d940d7.json")
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.substr(6)
		elif a.begins_with("--from="):
			from_s = float(a.substr(7))
		elif a.begins_with("--secs="):
			secs = float(a.substr(7))
		elif a.begins_with("--ghost="):
			gfile = a.substr(8)
	DirAccess.make_dir_recursive_absolute(out)
	Engine.max_fps = int(FPS)  # (real time = the run's time, so rain and snow fall as they do in play)
	var rec: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(gfile))
	var mpath := String(rec["level"])
	var ghost := GhostCodec.decode(String(rec["ghost"]))
	Boards.api = ""
	Menu.booted = true
	var name := mpath.get_file().get_basename()
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	var ui := CanvasLayer.new()
	ui.layer = 128
	add_child(ui)
	var lab := Label.new()
	lab.add_theme_font_override("font", Fonts.ui(600))
	lab.add_theme_font_size_override("font_size", 30)
	lab.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.8))
	lab.add_theme_constant_override("outline_size", 8)
	lab.position = Vector2(40, 640)
	ui.add_child(lab)
	var f := 0
	var kinds: Array = Weather.KINDS.keys()
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--kinds="):
			kinds = Array(a.substr(8).split(","))
	for kind in kinds:
		OS.set_environment("BEZEL_WEATHER", kind)
		var lv := MapBuilder.build(JSON.parse_string(mtext))
		lv.map_path = mpath
		add_child(lv)
		lv.player.manual = true
		lv.player.visible = false
		if lv.hud:
			lv.hud.visible = false
		if lv.menu:
			lv.menu.call("_close")
		get_tree().paused = false
		var rv := ReplayView.new()
		rv.level = lv
		rv.runners = [{"name": "", "ghost": ghost, "color": Color("#e6e4de")}]
		lv.add_child(rv)
		await get_tree().process_frame
		for cl in rv.find_children("*", "CanvasLayer", true, false):
			(cl as CanvasLayer).visible = false  # (no replay controls in the shot)
		lab.text = String(Weather.NAMES[kind])
		rv.paused = true
		rv.t = from_s * 120.0
		for i in 45:  # (settle: the camera catches up, shaders compile, the weather fills in)
			rv.t = from_s * 120.0 - (45 - i) * 4.0
			await get_tree().process_frame
		for i in int(secs * FPS):
			rv.t = from_s * 120.0 + i * 120.0 / FPS
			await RenderingServer.frame_post_draw
			get_viewport().get_texture().get_image().save_jpg("%s/f_%05d.jpg" % [out, f], 0.9)
			f += 1
			await get_tree().process_frame
		print("CLIP %s done" % kind)
		lv.queue_free()
		for i in 3:
			await get_tree().process_frame
	print("FRAMES %d" % f)
	get_tree().quit()
