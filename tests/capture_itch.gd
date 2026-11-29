extends Node
## Screenshots for the itch.io page (not a test): shipped cities, the runner on the main route facing
## along it, in each gear, HUD up. Windowed:
##   HOME=<throwaway> godot --path . res://tests/capture_itch.tscn
## Writes qa/out/itch/<city>_<wp>_g<gear>.png at 1920x1080.

var OUT := OS.get_environment("CAPTURE_OUT") if OS.has_environment("CAPTURE_OUT") else "res://qa/out/itch"  # (CAPTURE_OUT: somewhere else)
const SHOTS := [  # city id, waypoint index on r1, gear, eye pitch (deg)
	[8508, 8, 0, 2.0], [8508, 30, 1, 0.0], [8508, 52, 3, -4.0],
	[9255, 12, 2, 2.0], [9255, 40, 1, 6.0],
	[8148, 20, 0, 0.0], [8148, 45, 3, 4.0],
	[8202, 25, 2, 0.0],
]


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	DisplayServer.window_set_size(Vector2i(1920, 1080))
	DirAccess.make_dir_recursive_absolute(OUT)
	Menu.booted = true
	Boards.api = "http://127.0.0.1:9"
	if OS.has_environment("FPSLEVEL"):
		Settings.set_value("video/fps", OS.get_environment("FPSLEVEL"))  # (FPSLEVEL=full: the fps counter's detail)
	if OS.has_environment("WEATHER"):
		Weather.forced = OS.get_environment("WEATHER")  # (WEATHER=snow: every city snowing)
	var cur := -1
	var lv: Level = null
	var pts: Array = []
	for s in SHOTS:
		if int(s[0]) != cur:
			if lv:
				lv.queue_free()
				await _frames(5)
			cur = int(s[0])
			var mpath := "res://data/maps/city_%d_gear.json" % cur
			var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
					else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
			lv = MapBuilder.build(JSON.parse_string(mtext))
			lv.map_path = mpath
			add_child(lv)
			lv.player.manual = true
			var routes = JSON.parse_string(FileAccess.get_file_as_string("res://tests/city_%d_gear_routes.json" % cur))
			pts = routes["r1"]
			await _frames(30)
		var i := clampi(int(s[1]), 0, pts.size() - 6)
		var a := Vector3(pts[i][0], pts[i][1], pts[i][2])
		var b := Vector3(pts[i + 5][0], pts[i + 5][1], pts[i + 5][2])
		var d := b - a
		var yaw := atan2(-d.x, -d.z)
		lv.player.reset_full(a + Vector3(0, 0.05, 0), yaw, int(s[2]))
		lv.player.pitch = deg_to_rad(float(s[3]))
		await _frames(40)
		get_viewport().get_texture().get_image().save_png("%s/%d_%02d_g%d.png" % [OUT, cur, int(s[1]), int(s[2])])
		print("shot ", cur, " ", s[1])
	print("ITCH CAPTURES DONE")
	get_tree().quit()


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame
