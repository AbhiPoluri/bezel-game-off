extends Node
## Prints a few cities for each weather (their seed numbers), for playtesting a weather.
##   godot --headless --path . res://tests/test_main.tscn -- --test=weather_seeds

func _ready() -> void:
	var by := {}
	for r in Level.routes_list():
		if String(r.get("menu", "")) != "city":
			continue
		var p := String(r["path"])
		var w := Weather.pick(p)
		if not by.has(w):
			by[w] = []
		by[w].append(CityNumbers.title(p))
	for w in Weather.KINDS:
		var l: Array = by.get(w, [])
		print("WEATHER %s (%d cities): %s" % [w, l.size(), ", ".join(l.slice(0, 6))])
	get_tree().quit()
