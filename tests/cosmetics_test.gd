extends Node
## Cosmetics and cases (scripts/cosmetics/cosmetics.gd; owner 2026-11-24): starter cases; a case gives
## an item (new: owned, the first of a kind goes on; again: scrap); the odds add up; scrap buys one;
## each earning reason pays once; the account's copy merges in. The real save is put back after.
##   godot --headless --path . res://tests/test_main.tscn -- --test=cosmetics

var t := T.new("cosmetics")


func _ready() -> void:
	var keep := FileAccess.get_file_as_string(Cosmetics.FILE) if FileAccess.file_exists(Cosmetics.FILE) else ""
	var sum := 0.0
	for k in Cosmetics.ODDS:
		sum += float(Cosmetics.ODDS[k])
	t.check("the odds add up to 1", absf(sum - 1.0) < 0.0001, str(sum))
	for tier in Cosmetics.TIERS:
		t.check("every tier has items (%s)" % tier, Cosmetics.ITEMS.keys().any(func(k): return String(Cosmetics.ITEMS[k]["tier"]) == tier), "")
	Cosmetics.owned = {}
	Cosmetics.equipped = {"glove": "", "watch": "", "trail": ""}
	Cosmetics.cases = 0
	Cosmetics.scrap = 0
	Cosmetics.earned = {}
	t.check("no cases: nothing opens", Cosmetics.open_case().is_empty(), "")
	Cosmetics.cases = 60
	var seen_dupe := false
	var first := {}
	for i in 60:
		var r := Cosmetics.open_case()
		var kind := String(Cosmetics.ITEMS[String(r["id"])]["kind"])
		if bool(r["new"]) and not first.has(kind):
			first[kind] = String(r["id"])
		if not bool(r["new"]):
			seen_dupe = true
		if i == 0:
			t.check("a case: an item, shown at the reel's stop", (r["reel"] as Array).size() == Cosmetics.REEL_LEN and String(r["reel"][Cosmetics.REEL_WIN]) == String(r["id"]), "")
	t.check("60 cases spent", Cosmetics.cases == 0, str(Cosmetics.cases))
	t.check("the first of each kind went on", first.keys().all(func(k): return String(Cosmetics.equipped[k]) == String(first[k])), str(Cosmetics.equipped))
	t.check("duplicates turned into scrap", seen_dupe and Cosmetics.scrap > 0, str(Cosmetics.scrap))
	var missing := Cosmetics.ITEMS.keys().filter(func(k): return not Cosmetics.owned.has(k))
	Cosmetics.scrap = 1000
	if not missing.is_empty():
		var id: String = missing[0]
		t.check("scrap buys an item", Cosmetics.buy(id) and Cosmetics.owned.has(id), id)
	t.check("can't buy what you own", not Cosmetics.buy(Cosmetics.owned.keys()[0]), "")
	Cosmetics.equip("glove_hazard") if Cosmetics.owned.has("glove_hazard") else Cosmetics.equip(Cosmetics.owned.keys().filter(func(k): return String(Cosmetics.ITEMS[k]["kind"]) == "glove")[0])
	t.check("equip a glove", Cosmetics.glove().get("kind") == "glove", str(Cosmetics.equipped))
	Cosmetics.cases = 0
	t.check("a reason pays", Cosmetics.earn("test:x", 2, "a test") and Cosmetics.cases == 2, str(Cosmetics.cases))
	t.check("and only once", not Cosmetics.earn("test:x", 2) and Cosmetics.cases == 2, str(Cosmetics.cases))
	Cosmetics.on_finish("res://data/maps/city_8148_gear.json", true, 3)
	t.check("first run today and the 3rd new city: two cases", Cosmetics.cases == 4, str(Cosmetics.cases))
	var acct := {"owned": ["watch_gold"], "equipped": {"watch": "watch_gold"}, "cases": 9, "scrap": 1, "earned": {"acct:y": true}, "opened": 1}
	var had := Cosmetics.owned.size()
	Cosmetics.merge(acct)
	t.check("the account's copy merges: owned from both, the larger count", Cosmetics.owned.has("watch_gold") and Cosmetics.owned.size() >= had and Cosmetics.cases == 9 and Cosmetics.earned.has("test:x") and Cosmetics.earned.has("acct:y"), str(Cosmetics.cases))
	var d := Cosmetics.data()
	t.check("the save holds it", (d["owned"] as Array).size() == Cosmetics.owned.size() and d["cases"] == Cosmetics.cases, "")
	# put the real save back
	if keep == "":
		DirAccess.remove_absolute(ProjectSettings.globalize_path(Cosmetics.FILE))
	else:
		var f := FileAccess.open(Cosmetics.FILE, FileAccess.WRITE)
		f.store_string(keep)
		f.close()
	Cosmetics.call("_load")
	t.finish(get_tree())
