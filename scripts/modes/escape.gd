extends RefCounted
## Escape (owner 2026-11-24, approved: "something chases you through a city, like a rolling wall of glitch
## that speeds up every time you shift. Make it to the end or get caught."). Mockup and the choices:
## qa/out/mockups/escape.html.
##   - Picked on the Levels screen: an "Escape" chip in the Challenge row (with the shift limits; one or the
##     other) on Random city and the cities; the pick is for the place you run from there (Retry and Next
##     city keep it), as the twist's is. Never with a twist (the menu clears one when the other's picked).
##   - The chaser: scripts/modes/escape_chase.gd (the logic), escape_run.gd (in the level: the wall, the
##     HUD, the sound, the end), escape_wall.gd, escape_hud.gd, escape_sound.gd.
##   - The result: escape_menu.gd (its own quiet page: Escaped or Caught, the gap, Next city / Retry).
##   - Not on the boards (as the twists): no best, board time, ghost, replay or "cleared"; your record on
##     each city is kept here (user://escape_bests.json).

const Run := preload("res://scripts/modes/escape_run.gd")

static var pick := false  ## Escape picked on the Levels screen (the session's)
static var armed := ""  ## the place it's for: the one last started from the Levels screen
static var current := false  ## the level running now is an Escape run


## Can Escape go on `path`? The cities (Random city, a seed, a saved one).
static func allowed(path: String) -> bool:
	return path == "random:city" or path.contains("/city_")


static func arm(path: String) -> void:
	armed = path


## Is the run in `lv` now an Escape? Never a 1v1, co-op, Back to back, the Daily or Endless; otherwise
## the Levels pick, for the place it was picked for.
static func for_level(lv: Node) -> bool:
	if lv == null or not lv.has_method("route_path") or not pick:
		return false
	var path := String(lv.call("route_path"))
	if path != armed or not allowed(path) or path.begins_with("endless://"):
		return false
	var vs := lv.get_node_or_null(^"/root/Versus")
	if vs and bool(vs.call("in_round")):
		return false
	var co := lv.get_node_or_null(^"/root/Coop")
	if co and bool(co.call("playing")):
		return false
	if BackToBack.on(path):
		return false
	var bd := lv.get_node_or_null(^"/root/Boards")
	if bd and bool(bd.call("is_daily", path)):
		return false
	return true


static func on() -> bool:
	return current


## At each restart (Level.restart): on or off for this run; the chaser starts over.
static func apply(lv: Node) -> void:
	current = for_level(lv)
	var n := lv.get_node_or_null(^"Escape")
	if not current:
		if n:
			n.queue_free()
			n.name = "EscapeGone"
		return
	if n == null:
		n = Run.new()
		n.name = "Escape"
		n.set("level", lv)
		lv.add_child(n)
	n.call("restart")


## Escape's record on `path` ({} none): {"escaped": bool, "gap": m ahead at the line, "left": m from the
## end when caught, "secs"}.
static func best(path: String) -> Dictionary:
	return Run.best(path)
