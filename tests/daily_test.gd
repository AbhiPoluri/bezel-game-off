extends Node
## The daily city on the game's side (Boards.daily, menu.gd open_daily) without a server: the title
## has it with today's city and your place; its screen shows the city, the time left, your best and
## the day's board; a finish on it counts as the daily's; another city's doesn't; a past day has no
## Run it.
##   godot --headless --path . res://tests/test_main.tscn -- --test=daily

var t := T.new("daily")


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame


func _labels(m: Node) -> Array:
	return m.find_children("*", "Label", true, false).map(func(l): return (l as Label).text)


func _ready() -> void:
	Boards.api = "http://127.0.0.1:9"  # (online, but nothing answers: the test sets the day itself)
	var lv: Level = load("res://levels/demo_level.tscn").instantiate()
	add_child(lv)
	await _frames(5)
	var m: Menu = lv.menu
	if m == null:
		m = Menu.new()
		m.level = lv
		lv.add_child(m)
		lv.menu = m
		await _frames(2)
	var city := "res://data/maps/city_8148_gear.json"
	var now := Time.get_unix_time_from_system() * 1000.0
	Boards.daily = {"ok": true, "date": "2026-11-23", "today": "2026-11-23", "level": city, "ends_at": now + 5 * 3600 * 1000.0 + 120000.0,
		"total": 3, "top": [{"rank": 1, "name": "Kai#ab12", "ticks": 7000}, {"rank": 2, "name": Boards.full_name(), "ticks": 7400},
			{"rank": 3, "name": "Sprite#cd34", "ticks": 8000}], "me": {"rank": 2, "ticks": 7400}}
	Boards.set("_daily_at", Time.get_ticks_msec())
	t.check("today's city is the daily; another isn't", Boards.is_daily(city) and not Boards.is_daily("res://data/maps/city_8131_blend.json"), "")
	var opts: Array = m.call("_title_options")
	var dopt: Array = opts.filter(func(o): return o["id"] == "daily")
	var has_g := opts.any(func(o): return o["id"] == "gauntlet")
	t.check("the title has the Gauntlet only for someone new (%d lessons done)" % Level.wings_done().size(), has_g == Level.wings_done().is_empty(), str(has_g))
	t.check("the title has Daily, with the city and your place", dopt.size() == 1 and String(dopt[0]["detail"]).contains("#2") and String(dopt[0]["detail"]).begins_with("City"),
		str(dopt[0]["detail"]) if dopt.size() == 1 else "none")
	m.call("open_daily")
	await _frames(2)
	var l := _labels(m)
	t.check("its screen: the city, the time left, your best and place", l.has(m.call("_city_title", city)) and l.any(func(x): return String(x).contains("new city in 5 h"))
		and l.has(RunStats.fmt(7400)) and l.has("#2") and l.has("of 3"), str(l))
	t.check("its screen: Run today's city, the day before, days in a row, the day's board", l.has("Run today's city") and l.has("The day before")
		and l.has("DAYS IN A ROW") and l.has("Kai") and l.has("Sprite") and l.any(func(x): return String(x).begins_with("3 ran it today")), str(l))
	Boards.daily["date"] = "2026-11-22"
	Boards.daily["ends_at"] = null
	m.set("_daily_view", "2026-11-22")
	m.call("open_daily")
	await _frames(2)
	l = _labels(m)
	t.check("a past day: its board, no Run it, a way back to today", not l.has("Run it") and l.has("Back to today") and l.any(func(x): return String(x).contains("that day's board")), str(l))
	t.check("a past day's city isn't today's daily", not Boards.is_daily(city), "")
	Boards.daily = {}
	# the cities' tags (CityTags, data/city_tags.json): City 7's, on its Daily page, and a random city of one style
	t.check("tags: City 7 is Slides, Long jumps, Shifting", CityTags.of(city) == ["Slides", "Long jumps", "Shifting"], str(CityTags.of(city)))
	t.check("tags: a level has none", CityTags.of("res://levels/overpass.tscn").is_empty(), "")
	Menu._city_style = "Vertical"
	var all_v := true
	for i in 12:
		all_v = all_v and CityTags.has(String(m.call("_pick_city")), "Vertical")
	t.check("tags: a random city of a picked style is that style", all_v, "")
	Menu._city_style = ""
	# weather (scripts/world/weather.gd): every city has one, always the same; levels keep their look
	var kinds := {}
	for p in m.get("_city_pool"):
		kinds[Weather.pick(String(p["path"]))] = true
	var rolled := Weather.KINDS.keys().filter(func(k): return int(Weather.KINDS[k][0]) > 0)  # (fog: weight 0 since 2026-11-28)
	t.check("weather: the cities get every kind that's rolled (%s)" % ", ".join(kinds.keys()), kinds.size() == rolled.size(), str(kinds.keys()))
	t.check("weather: a city's is always the same", Weather.pick(city) == Weather.pick(city), "")
	t.check("weather: a level's is clear", Weather.pick("res://levels/overpass.tscn") == "clear", "")
	var was = Settings.get_value("video/weather")
	var wet_city := ""
	for p in m.get("_city_pool"):
		if Weather.pick(String(p["path"])) == "rain":
			wet_city = String(p["path"])
	Settings.set_value("video/weather", false)
	t.check("weather: off in Settings, a rainy city's clear", wet_city != "" and Weather.pick(wet_city) == "clear", wet_city)
	Settings.set_value("video/weather", was)
	t.check("weather: on again, it rains there", Weather.pick(wet_city) == "rain", "")
	var fogged := Weather.adjust({"fog": 1.45}, "fog")
	t.check("weather: fog thickens the map's own haze", float(fogged["fog"]) > 1.45 * 2.0 and fogged.has("fog_tint") and fogged["weather"] == "fog", str(fogged))
	t.check("weather: rain and snow fall, the rest keep the dust", Weather.particles("rain") != null and Weather.particles("snow") != null and Weather.particles("fog") == null, "")
	t.finish(get_tree())
