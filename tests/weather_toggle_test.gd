extends Node
## Settings > Weather switched mid-run (owner 2026-11-24: "if u turn weather off it doesnt turn fog
## off"): a weather city's haze (rain: fog weather is gone, 2026-11-28) goes at once, and comes back.
## Windowed (the level's environment is only built with a screen); saves the before and after to
## qa/out/weather_toggle:
##   godot --path . --resolution 1280x720 res://tests/test_main.tscn -- --test=weather_toggle

var t := T.new("weather_toggle")


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame


func _shot(name: String) -> void:
	await RenderingServer.frame_post_draw
	DirAccess.make_dir_recursive_absolute("res://qa/out/weather_toggle")
	get_viewport().get_texture().get_image().save_png("res://qa/out/weather_toggle/%s.png" % name)


func _ready() -> void:
	Boards.api = ""
	Menu.booted = true
	var was = Settings.get_value("video/weather")
	Settings.set_value("video/weather", true)
	var path := ""
	for r in Level.routes_list():
		var p := String(r.get("path", ""))
		if String(r.get("menu", "")) == "city" and Weather.pick(p) == "rain":
			path = p
			break
	t.check("a rain city to test on (fog weather is gone: owner 2026-11-28)", path != "", path)
	var mtext := FileAccess.get_file_as_string(path) if FileAccess.file_exists(path) \
			else FileAccess.get_file_as_bytes(path + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	var lv := MapBuilder.build(JSON.parse_string(mtext))
	lv.map_path = path
	lv.headless = false  # (the level as the game builds it: its environment and weather)
	add_child(lv)
	await _frames(10)
	await _frames(30)
	var env: Environment = lv.get("_env")
	await _shot("1_rain_on")
	var fog_on := env.fog_density
	var floor_on := env.fog_height_density
	t.check("weather on: the city is in rain", lv.weather == "rain", lv.weather)
	Settings.set_value("video/weather", false)
	await _frames(3)
	await _shot("2_weather_off")
	t.check("weather off mid-run: the city is clear now", lv.weather == "clear", lv.weather)
	t.check("weather off: the haze thins (under the rain's)", env.fog_density < fog_on * 0.75,
		"%.4f -> %.4f" % [fog_on, env.fog_density])
	t.check("weather off: the low haze thins too", env.fog_height_density < floor_on, "%.4f -> %.4f" % [floor_on, env.fog_height_density])
	t.check("weather off: the sky isn't painted in haze", float(lv.atmos.get("sky_in_haze", 0.0)) == 0.0, str(lv.atmos.get("sky_in_haze")))
	t.check("weather off: no weather particles, the dust back (the motes, or the ambience's dust)", lv.get("_weather_fx") == null and (is_instance_valid(lv.get("_motes")) or Ambience.on("dust")))
	Settings.set_value("video/weather", true)
	await _frames(3)
	await _shot("3_weather_on_again")
	t.check("weather on again: the rain's back", lv.weather == "rain" and absf(env.fog_density - fog_on) < fog_on * 0.05,
		"%.4f vs %.4f" % [env.fog_density, fog_on])
	Settings.set_value("video/weather", was if was != null else true)
	t.finish(get_tree())
