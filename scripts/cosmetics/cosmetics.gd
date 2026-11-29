extends Node
## Autoload "Cosmetics" (owner 2026-11-24: "free cases like csgo where u can unlock gloves"; an
## inspect key; generous; held items dropped: "lets just make really cool gloves and hats"): what you
## own and wear, the cases you've earned, and
## opening them. Cases come only from playing (never bought). A case rolls a tier (the gear colours:
## Still, Drift, Rush, Redline) then an item in it; a duplicate becomes scrap, and scrap buys any one
## item. Kept here and on the account with the saves ("cos", Boards).

signal changed

const Challenges := preload("res://scripts/modes/challenges.gd")  ## weekly challenges (progress kept here, "wk")

const FILE := "user://cosmetics.json"
const TIERS := ["still", "drift", "rush", "redline"]
const TIER_NAMES := {"still": "Still", "drift": "Drift", "rush": "Rush", "redline": "Redline"}
const ODDS := {"still": 0.58, "drift": 0.27, "rush": 0.11, "redline": 0.04}
const SCRAP_FOR_DUPE := {"still": 2, "drift": 4, "rush": 8, "redline": 16}
const SCRAP_PRICE := {"still": 6, "drift": 12, "rush": 24, "redline": 48}
const STARTER_CASES := 3

## id: {kind: glove | watch | trail | hat, name, tier, + its look}
const ITEMS := {
	# gloves: base colour, second colour, pattern (0 solid, 1 stripes, 2 camo, 3 weave), cut tips
	# Designed gloves (owner 2026-11-24: "these seem like they were just made, not designed"): a colour
	# and a material per zone, [cuff, back, palm, knuckles, finger backs, finger grips, tips]; patterns
	# 0 leather, 1 stripes, 2 camo, 3 carbon weave, 4 grip dots, 5 hard armour, 6 mesh; stitching.
	# a / b: the back's colour and the knuckles' (swatches, and a friend's runner in co-op).
	"glove_graphite": {"kind": "glove", "name": "Graphite", "tier": "still", "cut": false, "stitch": Color("#9aa0a8"),
		"z": ["#1c1d21", "#545962", "#6e737c", "#2a2d33", "#545962", "#3a3e45", "#545962"], "p": [0, 0, 4, 5, 0, 4, 0]},
	"glove_red": {"kind": "glove", "name": "Courier", "tier": "still", "cut": false, "stitch": Color("#f2f1ed"),
		"z": ["#141416", "#d42a22", "#8c1c18", "#141416", "#d42a22", "#2a2a2e", "#d42a22"], "p": [0, 0, 4, 5, 0, 4, 0]},
	"glove_teal": {"kind": "glove", "name": "Teal Grip", "tier": "still", "cut": false, "stitch": Color("#e8fffb"),
		"z": ["#1f2a2e", "#3cb8ab", "#2a8a80", "#1f2a2e", "#3cb8ab", "#1d4a46", "#1f2a2e"], "p": [6, 0, 4, 5, 0, 4, 0]},
	"glove_hazard": {"kind": "glove", "name": "Hazard", "tier": "drift", "cut": false, "stitch": Color("#141414"),
		"z": ["#141414", "#e8c31c", "#e8c31c", "#141414", "#e8c31c", "#2a2a2a", "#e8c31c"], "p": [0, 1, 4, 5, 0, 4, 0]},
	"glove_cutoff": {"kind": "glove", "name": "Cut-offs", "tier": "drift", "cut": true, "stitch": Color("#c9a86b"),
		"z": ["#6b4a2b", "#33302c", "#9a6a3a", "#6b4a2b", "#33302c", "#7a5432", "#33302c"], "p": [0, 0, 4, 5, 0, 4, 0]},
	"glove_camo": {"kind": "glove", "name": "Night Camo", "tier": "rush", "cut": false, "stitch": Color("#b9a77a"),
		"z": ["#2f3628", "#5d6b4e", "#56604a", "#141414", "#5d6b4e", "#3a4230", "#5d6b4e"], "p": [0, 2, 4, 5, 2, 4, 0]},
	"glove_carbon": {"kind": "glove", "name": "Carbon", "tier": "rush", "cut": true, "stitch": Color("#e01a2b"),
		"z": ["#121316", "#4c5058", "#5a5e66", "#e01a2b", "#4c5058", "#e01a2b", "#4c5058"], "p": [0, 3, 3, 5, 3, 4, 0]},
	"glove_redline": {"kind": "glove", "name": "Redline", "tier": "redline", "cut": false, "stitch": Color("#e01a2b"), "glow_stitch": true,
		"z": ["#e01a2b", "#f2f1ed", "#e01a2b", "#e01a2b", "#f2f1ed", "#f2f1ed", "#e01a2b"], "p": [0, 0, 4, 5, 0, 4, 0]},
	# more (owner 2026-11-24: "lets just make really cool gloves"); the redline ones glow in your gear
	"glove_work": {"kind": "glove", "name": "Workwear", "tier": "still", "cut": false, "stitch": Color("#f2e6c8"),
		"z": ["#6e3a12", "#d4913a", "#8a4c1c", "#6e3a12", "#d4913a", "#8a4c1c", "#d4913a"], "p": [0, 6, 4, 5, 6, 4, 0]},
	"glove_midnight": {"kind": "glove", "name": "Midnight", "tier": "still", "cut": false, "stitch": Color("#aab4d4"),
		"z": ["#10131f", "#1f2a4d", "#2a3560", "#10131f", "#1f2a4d", "#2a3560", "#3a4a80"], "p": [0, 0, 4, 5, 0, 4, 0]},
	"glove_tiger": {"kind": "glove", "name": "Tiger", "tier": "drift", "cut": false, "stitch": Color("#141414"),
		"z": ["#141414", "#e8782a", "#2b1d12", "#141414", "#e8782a", "#2b1d12", "#e8782a"], "p": [0, 1, 4, 5, 1, 4, 0]},
	"glove_grid": {"kind": "glove", "name": "Grid", "tier": "drift", "cut": true, "stitch": Color("#2a2d33"),
		"z": ["#2a2d33", "#e8eaee", "#9aa0a8", "#2a2d33", "#e8eaee", "#9aa0a8", "#e8eaee"], "p": [0, 6, 4, 5, 6, 4, 0]},
	"glove_chrome": {"kind": "glove", "name": "Chrome", "tier": "rush", "cut": false, "stitch": Color("#1a1c20"),
		"z": ["#1a1c20", "#c9ced6", "#30343b", "#e8ecf2", "#c9ced6", "#30343b", "#e8ecf2"], "p": [0, 5, 4, 5, 5, 4, 5]},
	"glove_toxic": {"kind": "glove", "name": "Toxic", "tier": "rush", "cut": false, "stitch": Color("#141414"),
		"z": ["#141414", "#a8e61d", "#141414", "#a8e61d", "#141414", "#a8e61d", "#a8e61d"], "p": [0, 0, 4, 5, 0, 4, 0]},
	"glove_pulse": {"kind": "glove", "name": "Pulse", "tier": "redline", "cut": false, "stitch": Color("#7ee8dc"), "glow_stitch": true,
		"z": ["#0c0d10", "#14161b", "#1b1e24", "#0c0d10", "#14161b", "#1b1e24", "#14161b"], "p": [0, 8, 4, 5, 8, 4, 0], "glow": [1, 4]},
	"glove_circuit": {"kind": "glove", "name": "Circuit", "tier": "redline", "cut": false, "stitch": Color("#7ee8dc"),
		"z": ["#16181d", "#262a31", "#16181d", "#16181d", "#262a31", "#1d2026", "#7ee8dc"], "p": [0, 7, 4, 5, 7, 4, 0], "glow": [1, 4, 6]},
	# hats (owner 2026-11-24: "cat ears and fun stuff like that"; models: tools/blender/build_hats.py)
	"hat_beanie": {"kind": "hat", "name": "Beanie", "tier": "still", "model": "beanie"},
	"hat_backwards_cap": {"kind": "hat", "name": "Backwards Cap", "tier": "still", "model": "backwards_cap"},
	"hat_headphones": {"kind": "hat", "name": "Headphones", "tier": "still", "model": "headphones"},
	"hat_bandana": {"kind": "hat", "name": "Bandana", "tier": "still", "model": "bandana"},
	"hat_bucket_hat": {"kind": "hat", "name": "Bucket Hat", "tier": "drift", "model": "bucket_hat"},
	"hat_party_hat": {"kind": "hat", "name": "Party Hat", "tier": "drift", "model": "party_hat"},
	"hat_bear_beanie": {"kind": "hat", "name": "Bear Beanie", "tier": "drift", "model": "bear_beanie"},
	"hat_antennae": {"kind": "hat", "name": "Antennae", "tier": "drift", "model": "antennae"},
	"hat_cat_ears": {"kind": "hat", "name": "Cat Ears", "tier": "rush", "model": "cat_ears"},
	"hat_frog_hat": {"kind": "hat", "name": "Frog Hat", "tier": "rush", "model": "frog_hat"},
	"hat_traffic_cone": {"kind": "hat", "name": "Traffic Cone", "tier": "rush", "model": "traffic_cone"},
	"hat_propeller_beanie": {"kind": "hat", "name": "Propeller", "tier": "rush", "model": "propeller_beanie"},
	"hat_halo": {"kind": "hat", "name": "Halo", "tier": "redline", "model": "halo"},
	"hat_cat_ears_glow": {"kind": "hat", "name": "Glow Ears", "tier": "redline", "model": "cat_ears_glow"},
	# watches: case metal, strap, dial glow
	"watch_blackout": {"kind": "watch", "name": "Blackout", "tier": "still", "case": Color("#26282d"), "strap": Color("#111214"), "dial": 1.0},
	"watch_field": {"kind": "watch", "name": "Field", "tier": "still", "case": Color("#8d8f86"), "strap": Color("#4a5234"), "dial": 1.0},
	"watch_titan": {"kind": "watch", "name": "Titanium", "tier": "drift", "case": Color("#a7adb4"), "strap": Color("#d8681d"), "dial": 1.0},
	"watch_gold": {"kind": "watch", "name": "Gold", "tier": "rush", "case": Color("#d4a640"), "strap": Color("#2a1d12"), "dial": 1.0},
	"watch_neon": {"kind": "watch", "name": "Neon", "tier": "redline", "case": Color("#1b1c22"), "strap": Color("#1b1c22"), "dial": 2.4},
	# trails: your line in replays (style: 1 ember, 2 dash, 3 ribbon, 4 pixel; owner 2026-11-24)
	"trail_dash": {"kind": "trail", "name": "Neon Dash", "tier": "still", "style": 2, "a": Color("#bff7f0"), "b": Color("#7ee8dc")},
	"trail_ember": {"kind": "trail", "name": "Ember", "tier": "drift", "style": 1, "a": Color("#ffb347"), "b": Color("#e01a2b")},
	"trail_ribbon": {"kind": "trail", "name": "Ribbon", "tier": "rush", "style": 3, "a": Color("#f2f1ed"), "b": Color("#8f55ff")},
	"trail_pixel": {"kind": "trail", "name": "Pixel", "tier": "redline", "style": 4, "a": Color("#ffd1ec"), "b": Color("#ff4fb4")},
}
## A glove's swatch colours (the back's and the knuckles').
static func glove_ab(g: Dictionary) -> Array:
	if g.has("z"):
		return [Color(String(g["z"][1])), Color(String(g["z"][3]))]
	return [g.get("a", Color.GRAY), g.get("b", Color.DIM_GRAY)]


const DEFAULT_WATCH := {"kind": "watch", "name": "Steel", "tier": "still", "case": Color(0.62, 0.64, 0.68), "strap": Color(0.17, 0.18, 0.21), "dial": 1.0}

var owned := {}  ## id -> true
var equipped := {"glove": "", "watch": "", "trail": "", "hat": ""}
var cases := 0
var scrap := 0
var earned := {}  ## what's already paid out a case: "first:<date>", "daily:<date>", "clears:<n>", "vs:<match>", ...
var opened := 0
var weekly := {"w": -1, "p": {}}  ## this week's challenges' progress (Challenges: {w: week, p: {id: [tokens]}})


func _ready() -> void:
	_load()
	if not earned.has("starter"):
		earned["starter"] = true
		cases += STARTER_CASES
		_save()


func _load() -> void:
	if not FileAccess.file_exists(FILE):
		return
	var d = JSON.parse_string(FileAccess.get_file_as_string(FILE))
	if d is Dictionary:
		_take(d)


func _take(d: Dictionary) -> void:
	owned = {}
	for k in d.get("owned", []):
		if ITEMS.has(String(k)):
			owned[String(k)] = true
	var eq: Dictionary = d.get("equipped", {})
	for slot in ["glove", "watch", "trail", "hat"]:
		var id := String(eq.get(slot, ""))
		equipped[slot] = id if owned.has(id) else ""
	cases = maxi(int(d.get("cases", 0)), 0)
	scrap = maxi(int(d.get("scrap", 0)), 0)
	earned = d.get("earned", {}) if d.get("earned") is Dictionary else {}
	opened = int(d.get("opened", 0))
	weekly = Challenges.clean(d.get("wk"))
	# held items were dropped (owner 2026-11-24): each one you had comes back as its full price in scrap
	for k in d.get("owned", []):
		var tier := String(RETIRED.get(String(k), ""))
		if tier != "" and not earned.has("refund_" + String(k)):
			earned["refund_" + String(k)] = true
			scrap += int(SCRAP_PRICE[tier])


## What goes in the save (and up to the account).
func data() -> Dictionary:
	return {"owned": owned.keys(), "equipped": equipped.duplicate(), "cases": cases, "scrap": scrap, "earned": earned, "opened": opened, "wk": weekly}


## The account's copy arrived (Boards.sync_save): the larger of each count, everything owned from either.
func merge(acct: Dictionary) -> void:
	var mine := data()
	_take(acct)
	for k in mine["owned"]:
		owned[String(k)] = true
	cases = maxi(cases, int(mine["cases"]))
	scrap = maxi(scrap, int(mine["scrap"]))
	opened = maxi(opened, int(mine["opened"]))
	(earned as Dictionary).merge(mine["earned"])
	# (this week's challenges: the union of both, or the newer week's; an old server that doesn't keep
	# "wk" sends none back, and this device's stays)
	weekly = Challenges.merge(acct.get("wk"), mine["wk"])
	for slot in mine["equipped"]:
		if String(mine["equipped"][slot]) != "" and owned.has(String(mine["equipped"][slot])):
			equipped[slot] = mine["equipped"][slot]
	_save(false)
	Challenges.settle.call_deferred()  # (done on two devices together: paid now)


func _save(push := true) -> void:
	var f := FileAccess.open(FILE, FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify(data()))
		f.close()
	changed.emit()
	if push:
		var b := get_node_or_null(^"/root/Boards")
		if b:
			b.call("push_save")


# ---- earning (generous, owner 2026-11-24): each reason pays once ------------------------------

## A reason to give `n` cases, once per `key`. Returns true when it paid.
func earn(key: String, n := 1, why := "") -> bool:
	if earned.has(key):
		return false
	earned[key] = true
	while earned.size() > 300:  # (the oldest reasons go: the save stays small)
		var first: String = earned.keys()[0]
		if first == "starter":
			earned.erase(first)
			earned["starter"] = true
		else:
			earned.erase(first)
	cases += n
	_save()
	last_earned = [n, why]
	earned_now.emit(n, why)
	return true


signal earned_now(n: int, why: String)
var last_earned := []


static func today() -> String:
	return Time.get_date_string_from_system()


## A level finished (Level): the first finish each day, every 3rd new city cleared, and the dailies.
func on_finish(level_path: String, new_clear: bool, cleared_total: int) -> void:
	earn("first:" + today(), 1, "first run today")
	if new_clear and level_path.contains("/city_") and cleared_total > 0 and cleared_total % 3 == 0:
		earn("clears:%d" % cleared_total, 1, "%d cities cleared" % cleared_total)


func on_daily(date: String) -> void:
	earn("daily:" + date, 2, "the daily city")
	Challenges.note("daily", {"date": date})


func on_set(paths: Array) -> void:
	earn("set:%x" % hash("|".join(paths)), 1, "a back-to-back set")
	Challenges.note("set", {"paths": paths})


func on_versus_win(match_id: String) -> void:
	earn("vs:" + match_id, 2, "a 1v1 win")
	Challenges.note("versus", {"id": match_id})


func on_coop(code: String) -> void:
	earn("coop:" + code + ":" + today(), 1, "a co-op run")
	Challenges.note("coop", {"code": code, "date": Challenges.today()})


# ---- opening ------------------------------------------------------------------------------------

## Roll a tier by the odds, then an item in it.
func _roll(rng: RandomNumberGenerator) -> String:
	var r := rng.randf()
	var tier := "still"
	var acc := 0.0
	for t in TIERS:
		acc += float(ODDS[t])
		if r < acc:
			tier = t
			break
	var pool := ITEMS.keys().filter(func(k): return String(ITEMS[k]["tier"]) == tier)
	return String(pool[rng.randi_range(0, pool.size() - 1)])


## Open a case: {id, new (bool), scrap (gained)}; {} with none. `reel`: the items shown rolling past
## (for the case screen), the won one at index REEL_WIN.
const REEL_LEN := 40
const REEL_WIN := 33
func open_case() -> Dictionary:
	if cases <= 0:
		return {}
	var rng := RandomNumberGenerator.new()
	rng.randomize()
	var id := _roll(rng)
	var reel := []
	for i in REEL_LEN:
		reel.append(id if i == REEL_WIN else _roll(rng))
	cases -= 1
	opened += 1
	var fresh := not owned.has(id)
	var gained := 0
	if fresh:
		owned[id] = true
		if String(equipped.get(String(ITEMS[id]["kind"]), "")) == "":
			equipped[String(ITEMS[id]["kind"])] = id  # (your first of a kind goes on)
	else:
		gained = int(SCRAP_FOR_DUPE[String(ITEMS[id]["tier"])])
		scrap += gained
	_save()
	return {"id": id, "new": fresh, "scrap": gained, "reel": reel}


## Buy one item with scrap.
func buy(id: String) -> bool:
	if not ITEMS.has(id) or owned.has(id):
		return false
	var price := int(SCRAP_PRICE[String(ITEMS[id]["tier"])])
	if scrap < price:
		return false
	scrap -= price
	owned[id] = true
	_save()
	return true


func equip(id: String, slot := "") -> void:
	if id != "" and not owned.has(id):
		return
	var s := slot if slot != "" else String(ITEMS[id]["kind"])
	equipped[s] = id
	_save()


## Items no longer in the game, by their tier (refunded as scrap: _take).
const RETIRED := {"held_coin": "still", "held_pen": "still", "held_spinner": "drift", "held_baton": "rush",
	"held_knife": "redline", "held_yoyo": "drift", "held_balisong": "rush", "held_karambit": "redline"}


## A hat's picture (assets/cosmetics/hats/icons/<model>.png), or null.
## A hat's picture, kept once loaded (the case reel draws it in a draw call: a texture nothing
## else held was freed before the frame was drawn, and every hat on the reel came out a white box).
var _icons := {}


func icon(id: String) -> Texture2D:
	if _icons.has(id):
		return _icons[id]
	var it: Dictionary = ITEMS.get(id, {})
	var path := "res://assets/cosmetics/hats/icons/%s.png" % String(it.get("model", ""))
	var tex: Texture2D = load(path) as Texture2D if it.has("model") and ResourceLoader.exists(path) else null
	_icons[id] = tex
	return tex


func hat() -> Dictionary:
	return ITEMS.get(String(equipped.get("hat", "")), {})


func glove() -> Dictionary:
	return ITEMS.get(String(equipped["glove"]), {})


func trail() -> Dictionary:
	return ITEMS.get(String(equipped["trail"]), {})


func watch() -> Dictionary:
	return ITEMS.get(String(equipped["watch"]), DEFAULT_WATCH)


static func tier_color(tier: String) -> Color:
	return Tuning.band_color(TIERS.find(tier)) if TIERS.has(tier) else Color.WHITE
