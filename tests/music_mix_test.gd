extends Node
## Soundtrack Mix (owner 2026-11-25: "I want more music so there's some variety"): a city keeps its
## set (the pick is a function of the city's seed), consecutive cities rotate through the pool, the
## menus stay on the auto set, the noir looks keep noir, and Settings' default reaches old saves.
##   godot --headless --path . res://tests/test_main.tscn -- --test=music_mix --settings-file=<scratch>

var t := T.new("music_mix")
const M := preload("res://scripts/audio/music.gd")


func _ready() -> void:
	await get_tree().process_frame
	# --- the pure pick, on an injected pool (the build has one set in the rotation today)
	var pool := ["liquid", "sunny", "nightdrive"]
	var same := true
	for city in [8148, 8149, 3, 0, -7, 20261125]:
		same = same and M.mix_pick(city, pool) == M.mix_pick(city, pool)
	t.check("the same city always gets the same set", same)
	var run: Array[String] = []
	for city in range(8148, 8154):
		run.append(M.mix_pick(city, pool))
	t.check("consecutive cities rotate through every set", run[0] != run[1] and run[1] != run[2] and run[0] != run[2]
		and run[3] == run[0] and run[4] == run[1] and run[5] == run[2], str(run))
	t.check("a negative seed still picks from the pool", M.mix_pick(-7, pool) in pool, M.mix_pick(-7, pool))
	t.check("an empty pool picks nothing", M.mix_pick(5, []) == "")
	# --- city seeds from maps
	t.check("a city map's seed is its number", M.city_seed("res://data/maps/city_8148.json") == 8148,
		str(M.city_seed("res://data/maps/city_8148.json")))
	t.check("the packed map of a city has the same seed", M.city_seed("res://data/bzm/city_8148.bzm") == 8148)
	t.check("an Endless run's seed is its run seed", M.city_seed("endless://123/redline") == 123)
	t.check("a Daily's seed is its date", M.city_seed("endless://daily/2026-11-25") == 20261125)
	t.check("a map without digits has a stable seed", M.city_seed("res://levels/demo_level.tscn") == M.city_seed("res://levels/demo_level.tscn")
		and M.city_seed("res://levels/demo_level.tscn") >= 0)
	# --- the installed rotation (owner 2026-11-25: liquid, nightdrive, then "add sunny alto and rainy to
	# mix and dusk"; noir stays on its looks)
	var real := M.mix_sets()
	t.check("the rotation holds only installed mix sets", real.size() >= 1 and not ("noir" in real) and "liquid" in real, str(real))
	t.check("the rotation is liquid, nightdrive, sunny, rainy, dusk", real == ["liquid", "nightdrive", "sunny", "rainy", "dusk"], str(real))
	var picks := []
	for city in range(8148, 8153):
		picks.append("%d %s" % [city, M.mix_pick(city, real)])
	var seen := {}
	for p in picks:
		seen[String(p).split(" ")[1]] = true
	t.check("five consecutive cities get five different sets", seen.size() == 5, str(picks))
	print("  MIX cities: %s; daily city city_8202_gear (2026-11-25): %s; Endless Daily (endless://daily/2026-11-25): %s" % [
		", ".join(picks), M.mix_pick(M.city_seed("res://data/maps/city_8202_gear.json"), real),
		M.mix_pick(M.city_seed("endless://daily/2026-11-25"), real)])
	# --- Music, with a level that isn't in the tree
	var keep = Settings.get_value("sound/soundtrack")
	var keep_picked = Settings._v.get("sound/soundtrack_picked", false)
	var mus: Node = get_node(^"/root/Music")
	var lvl := Level.new()
	lvl.map_path = "res://data/maps/city_8148.json"
	mus._level = lvl
	mus._scene = get_tree().current_scene
	Settings.set_value("sound/soundtrack", "mix")
	var want := M.mix_pick(8148, real)
	t.check("Mix plays the city's pick in a run", mus.soundtrack() == want, mus.soundtrack())
	t.check("Mix keeps the menus on the auto set", mus.soundtrack(true) == M.DEFAULT_SET, mus.soundtrack(true))
	var first: String = mus.soundtrack()
	for i in 5:
		await get_tree().process_frame
	t.check("the pick holds through the run", mus.soundtrack() == first)
	lvl.map_path = "res://data/maps/city_8149.json"
	t.check("the next city gets its own pick", mus.soundtrack() == M.mix_pick(8149, real), mus.soundtrack())
	if mus._sets.has("noir"):
		lvl.map_look = "noir"
		t.check("the noir looks keep noir under Mix", mus.soundtrack() == "noir" and mus.soundtrack(true) == "noir")
		lvl.map_look = ""
	Settings.set_value("sound/soundtrack", "liquid")
	t.check("a pinned set plays everywhere", mus.soundtrack() == "liquid" and mus.soundtrack(true) == "liquid")
	Settings.set_value("sound/soundtrack", "auto")
	t.check("auto plays liquid off the noir looks", mus.soundtrack() == M.DEFAULT_SET)
	# --- Settings: the new default reaches old saves (which all hold "auto"), a pick sticks
	Settings._v["sound/soundtrack"] = "auto"
	Settings._v["sound/soundtrack_picked"] = false
	t.check("an unpicked auto reads as the default", Settings.get_value("sound/soundtrack") == Settings.default_soundtrack(),
		str(Settings.get_value("sound/soundtrack")))
	t.check("the default is Mix only with more than one set to mix", Settings.default_soundtrack() == ("mix" if real.size() > 1 else "auto"))
	Settings.set_value("sound/soundtrack", "auto")
	t.check("a picked auto stays auto", Settings.get_value("sound/soundtrack") == "auto")
	Settings.set_value("sound/soundtrack", "mix")
	t.check("Mix is a valid value", String(Settings._v["sound/soundtrack"]) == "mix")
	t.check("Mix on a one-set build reads as auto", real.size() > 1 or Settings.get_value("sound/soundtrack") == "auto")
	var names: Dictionary = SettingsScreen.soundtrack_names()
	t.check("the Soundtrack row offers Mix only with sets to mix", names.has("mix") == (real.size() > 1), str(names))
	t.check("the Soundtrack row names each installed set", names.get("liquid", "") == "Liquid", str(names))
	mus._level = null
	lvl.free()
	Settings._v["sound/soundtrack"] = keep
	Settings._v["sound/soundtrack_picked"] = keep_picked
	t.finish(get_tree())
