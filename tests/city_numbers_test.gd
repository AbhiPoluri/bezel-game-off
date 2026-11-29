extends Node
## City numbers (scripts/maps/city_numbers.gd; owner 2026-11-22: "renumber the maps so seeds make
## more sense"): City 1 ... City N in internal-id order; variants share their city's number; the
## numbers go both ways; something that isn't a city has none.
##   godot --headless --path . res://tests/test_main.tscn -- --test=city_numbers
var t := T.new("city_numbers")


func _ready() -> void:
	t.check("1049 cities numbered", CityNumbers.count() == 1049, str(CityNumbers.count()))
	t.check("city_8131 is City 1", CityNumbers.of("res://data/maps/city_8131_gear.json") == 1, "")
	t.check("city_8148 is City 7, its variants too", CityNumbers.of("res://data/maps/city_8148_gear.json") == 7
		and CityNumbers.of("res://data/maps/city_8148_noir.json") == 7, "")
	t.check("both ways", CityNumbers.id_for(7) == 8148 and CityNumbers.id_for(1) == 8131 and CityNumbers.id_for(0) == -1 and CityNumbers.id_for(1050) == -1, "")
	t.check("the title", CityNumbers.title("res://data/maps/city_8148_gear.json") == "City 7" and Versus.city_name("res://data/maps/city_8148_gear.json") == "City 7", "")
	t.check("not a city: none", CityNumbers.of("res://levels/overpass.tscn") == -1, "")
	var seen := {}
	var dup := false
	for n in range(1, CityNumbers.count() + 1):
		var id := CityNumbers.id_for(n)
		if seen.has(id):
			dup = true
		seen[id] = true
	t.check("every number a different city", not dup, "")
	t.finish(get_tree())
