class_name ShiftLimit
extends RefCounted
## Limited shifts (owner 2026-11-23: "shift limited sure"): a challenge picked on the Levels screen,
## so many gear shifts for the whole run (yours: the game's own downshifts when you slow don't
## count). Out of shifts, the gears stay where they are. The run counts as usual (a limit only makes
## it slower); bests with each limit are kept here too. Not in a 1v1 round or co-op.

const CAPS := [0, 6, 10, 15]  ## 0: off
const BEST_FILE := "user://shift_bests.json"

static var cap := 0  ## the limit picked (the session's)


static func step(d: int) -> void:
	cap = CAPS[wrapi(CAPS.find(cap) + d, 0, CAPS.size())]


static func label() -> String:
	return "Off" if cap == 0 else "%d shifts" % cap


## The limit for a run in `lv` now (0: none): a friend's 1v1 sets its own for both players (its
## format, lib/match.js); co-op has none; otherwise the one picked on the Levels screen.
static func cap_for(lv: Node) -> int:
	if lv == null or lv.has_meta("endless"):
		return 0  # (Endless has no finish: a shift limit picked in Levels isn't for it)
	var vs := lv.get_node_or_null(^"/root/Versus")
	if vs and bool(vs.call("in_round")):
		return int((vs.get("game") as Dictionary).get("shifts", 0))
	var co := lv.get_node_or_null(^"/root/Coop")
	if co and bool(co.call("playing")):
		return int((co.get("session") as Dictionary).get("shifts", 0))  # (the session's, set in its lobby)
	return cap


static func applies(lv: Node) -> bool:
	return cap_for(lv) > 0


static func _bests() -> Dictionary:
	if not FileAccess.file_exists(BEST_FILE):
		return {}
	var d = JSON.parse_string(FileAccess.get_file_as_string(BEST_FILE))
	return d if d is Dictionary else {}


static func best(path: String, n: int) -> int:
	return int(_bests().get("%s|%d" % [path, n], 0))


## Keep a time as the best for this level and limit if it is; the best before (0: none).
static func submit(path: String, n: int, ticks: int) -> int:
	var b := _bests()
	var k := "%s|%d" % [path, n]
	var prev := int(b.get(k, 0))
	if prev <= 0 or ticks < prev:
		b[k] = ticks
		var f := FileAccess.open(BEST_FILE, FileAccess.WRITE)
		if f:
			f.store_string(JSON.stringify(b))
			f.close()
	return prev
