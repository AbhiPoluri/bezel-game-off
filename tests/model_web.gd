extends Node
## A city's model (the menus' map preview) in the web build for a city outside the pack, downloaded
## first (owner 2026-11-30: "map preview for daily and coop sometimes doesnt show"). Not a test:
##   python3 -I -c "import sys; sys.path.insert(0,'tools'); import web_export; web_export.main('build/web_model', main_scene='res://tests/model_web.tscn')"
## then open it (?city=<name>) and read the console's MODELWEB lines.

func _ready() -> void:
	var name := "city_8409_gear"
	if OS.has_feature("web"):
		var q = JavaScriptBridge.eval("(new URLSearchParams(location.search)).get('city') || ''", true)
		if q != null and String(q) != "":
			name = String(q)
	var path := "res://data/maps/%s.json" % name
	print("MODELWEB %s in pack %s, can draw %s" % [name, CityModel.file_for(path) != "", CityModel.can_draw(path)])
	var t0 := Time.get_ticks_msec()
	var e := {}
	while e.is_empty() and Time.get_ticks_msec() - t0 < 30000:
		e = CityModel.texture(get_tree(), path, Color("#7de8dc"), true)
		await get_tree().process_frame
	if e.is_empty():
		print("MODELWEB FAIL no model after 30 s; maps %s fetching %s jobs %s" % [CityModel._maps.keys(), CityModel._fetching, CityModel._jobs.keys()])
		return
	for i in 3:
		await RenderingServer.frame_post_draw
	var img: Image = (e["tex"] as Texture2D).get_image()
	var lit := 0
	for y in range(0, img.get_height(), 20):
		for x in range(0, img.get_width(), 20):
			if img.get_pixel(x, y).get_luminance() > 0.08:
				lit += 1
	print("MODELWEB ok %d ms, %dx%d, %d lit samples" % [Time.get_ticks_msec() - t0, img.get_width(), img.get_height(), lit])
