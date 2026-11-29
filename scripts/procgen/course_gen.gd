class_name CourseGen
extends RefCounted
## Procedural race courses (owner, 2026-11-15: "procedurally generated levels where you race to
## get the fastest time, needs shift mechanics"; then "up the complexity, allow for branching
## pathways, make it a city scene").
##
## A seed makes a course across the city's rooftops: a run of hand-designed chunks, each built
## round one shift idea, stitched end to end with turns and height changes, and every so often a
## SPLIT, where the course fans out over two or three rows of buildings (a high road over taller
## roofs, a low road over lower ones, a gear road over skybridges, a plain road over the plant)
## that rejoin on one rooftop. Which road is fastest depends on how you drive the gears.
##
## Every rooftop is a building: its mass drops to the street with a lit facade; the pits between
## are streets, the band plates over them are skybridges. The same seed always makes the same
## course (a seed is a race to share). The generator also writes the bot's line through it, and
## for every split the line down each road: tests/procgen_test.gd runs the bot down every road of
## many seeds, so no road is ever a dead end.
##
## Gears (data/tuning.json): Still 0-10, Drift 9.5-14, Rush 13.5-18, Redline 17.5-26 m/s. A band
## piece is solid only in its own gear: a Drift skybridge holds you only in Drift; a Still wall
## stops you only in Still.

const W := 6.0          ## the lane (the line you run) across a roof
const ROOF := 12.0      ## a building's width (the lane runs down its middle)
const STREET := -70.0   ## world height of the street (masses run down to it)
const S := 0            ## Still
const D := 1            ## Drift
const R := 2            ## Rush

var rng := RandomNumberGenerator.new()
var pieces: Array = []
var route: Array = []   ## [[x, y, z, {flags}]] or {"split": [lane routes]}
var chunks: Array = []  ## the chunk names, in order
var splits := 0
var _id := 0
# The frame the next chunk starts in: where, which way (yaw, degrees; 0 = toward -z).
var _at := Vector3.ZERO
var _yaw := 0.0


static func generate(seed: int, count := 12) -> Dictionary:
	var g := CourseGen.new()
	g.rng.seed = seed
	return g._build(seed, count)


## The bot's line with a road chosen at every split (choice k: the k-th road, or the last).
static func route_for(c: Dictionary, choice := 0) -> Array:
	var out := []
	for it in c["route"]:
		if it is Dictionary and it.has("split"):
			var lanes: Array = it["split"]
			out.append_array(lanes[mini(choice, lanes.size() - 1)])
		else:
			out.append(it)
	return out


func _build(seed: int, count: int) -> Dictionary:
	# Start roof, the start line (the timer starts here), a run-up.
	_floor(8.0, -6.0, 0.0)
	_at = Vector3(0, 0, -6.0)
	_trigger("start", Vector3(0, 0, -6.0), Vector3(W, 4, 1))
	_runway(26.0, S)
	var deck := ["drift_bridge", "rush_bridge", "still_wall", "rush_then_down", "slide_bar", "climb", "drop", "fork"]
	var last := ""
	for i in count:
		var pick := last
		if i % 4 == 2:
			pick = "split"  # a split every few chunks
		elif _at.y < -7.0 and last != "climb":
			pick = "climb"  # the course drifts down (ramps, drops): climb back out of the haze
		elif _at.y > 5.0 and last != "drop":
			pick = "drop"
		else:
			while pick == last or pick == "split":
				pick = deck[rng.randi_range(0, deck.size() - 1)]
		last = pick
		chunks.append(pick)
		call("_c_" + pick)
		# Between chunks: a short run, sometimes a turn (kept within 60 degrees of onward, so the
		# course never loops back over itself).
		if pick != "split" and rng.randf() < 0.45:
			var amt := rng.randf_range(18.0, 38.0)
			var sgn := 1.0 if rng.randf() < 0.5 else -1.0
			if absf(_yaw + sgn * amt) > 60.0:
				sgn = -sgn
			_turn(amt * sgn)
		_runway(rng.randf_range(10.0, 16.0), -1)
	# The finish.
	_runway(10.0, -1)
	_trigger("goal", _world(Vector3(0, 0, -4)), Vector3(W, 5, 2))
	_runway(14.0, -1)
	return {
		"map": {"name": "race_%d" % seed, "look": "city", "story": "", "next_id": _id + 1,
			"spawn": {"pos": [0.0, 0.05, 3.0], "yaw": 0.0}, "pieces": pieces},
		"route": route, "chunks": chunks, "seed": seed, "splits": splits,
	}


# ---- Frames ----------------------------------------------------------------------------------------

## Local chunk coordinates (x across, y up, z along: the chunk runs toward -z) to the world.
func _world(l: Vector3) -> Vector3:
	return _at + Basis(Vector3.UP, deg_to_rad(_yaw)) * l


func _advance(length: float, rise := 0.0) -> void:
	_at = _world(Vector3(0, rise, -length))


func _turn(deg: float) -> void:
	# A round roof on the pivot, as wide as the roofs: the road in and the road out both end on its
	# diameter, so they meet at any angle with no jog or notch (a square there left both).
	_add("cyl", Vector3(0, -0.5, 0), {"radius": ROOF * 0.5, "height": 1.0, "rot": [0.0, 0.0, 0.0], "band": -1, "surface": "concrete"})
	var bottom := STREET - _at.y
	_add("cyl", Vector3(0, (-1.0 + bottom) * 0.5, 0), {"radius": ROOF * 0.5 - 0.3, "height": -1.0 - bottom, "rot": [0.0, 0.0, 0.0], "band": -1, "surface": "facade"})
	_wp(Vector3(0, 0, 0))
	_yaw += deg


# ---- Pieces ----------------------------------------------------------------------------------------

func _add(kind: String, l_pos: Vector3, extra: Dictionary) -> Dictionary:
	_id += 1
	var p := {"id": "p%d" % _id, "kind": kind, "pos": _v(_world(l_pos))}
	p.merge(extra)
	pieces.append(p)
	return p


## A rooftop from local z0 to z1 (z0 > z1), its top at local height y, and the building under it:
## the roof (w wide, or a full building's width) over a mass that drops to the street.
func _floor(z0: float, z1: float, y: float, w := W, band := -1, widen := true) -> void:
	var rw := maxf(w, ROOF) if widen else w
	_add("block", Vector3(0, y - 0.5, (z0 + z1) * 0.5), {"size": [rw, 1.0, z0 - z1], "rot": [0.0, _yaw, 0.0],
		"band": band, "surface": "concrete"})
	if band < 0:
		_mass(z0, z1, y - 1.0, rw - 0.6)


## A building's mass under a roof: from just under the roof down to the street, its facade lit.
func _mass(z0: float, z1: float, top: float, w: float, x := 0.0) -> void:
	var bottom := STREET - _at.y  # local
	var h := top - bottom
	if h < 2.0:
		return
	_add("block", Vector3(x, top - h * 0.5, (z0 + z1) * 0.5), {"size": [w, h, absf(z0 - z1) - 0.6],
		"rot": [0.0, _yaw, 0.0], "band": -1, "surface": "facade"})


func _box(l: Vector3, size: Vector3, band := -1, rot_x := 0.0) -> void:
	_add("block", l, {"size": _v(size), "rot": [rot_x, _yaw, 0.0], "band": band, "surface": "concrete"})


func _trigger(kind: String, world: Vector3, size: Vector3) -> void:
	_id += 1
	pieces.append({"id": "p%d" % _id, "kind": "trigger", "trigger": kind, "name": kind, "pos": _v(world),
		"size": _v(size), "band": -1, "rot": [0.0, _yaw, 0.0]})


## Floor paint (lane marking), local.
func _paint(l: Vector3, size: Vector3, col: Array) -> void:
	_add("lamp", l, {"size": _v(size), "color": col, "light": 0.0, "rot": [0.0, _yaw, 0.0]})


func _wp(l: Vector3, flags := {}) -> void:
	var w := _world(l)
	flags = flags.duplicate()
	flags["chunk"] = chunks[-1] if not chunks.is_empty() else "start"
	route.append([snappedf(w.x, 0.01), snappedf(w.y, 0.01), snappedf(w.z, 0.01), flags])


static func _v(v: Vector3) -> Array:
	return [snappedf(v.x, 0.001), snappedf(v.y, 0.001), snappedf(v.z, 0.001)]


# ---- Chunks (each starts at the frame's origin and ends where it advances to) ----------------------

## A straight run across a roof. gear >= 0: the bot wants that gear along it (a run-up). Bare
## roofs (owner: nothing on the pathways or on walls you touch); the lane's painted edges are the
## leading lines; now and then cables and pipes cross high overhead.
func _runway(length: float, gear: int) -> void:
	_floor(0.0, -length, 0.0)
	for sx in [-1.0, 1.0]:
		_paint(Vector3(sx * (W * 0.5 - 0.2), 0.012, -length * 0.5), Vector3(0.12, 0.01, length - 0.4), [0.32, 0.23, 0.03])
	if length >= 12.0 and rng.randf() < 0.4:
		_overhead(-length * rng.randf_range(0.3, 0.7))
	var f := {} if gear < 0 else {"gear": gear}
	_wp(Vector3(0, 0, -length * 0.5), f)
	_wp(Vector3(0, 0, -length), f)
	_advance(length)


## A street crossed only in Drift: shift up on the run-up, cross the Drift skybridge.
func _c_drift_bridge() -> void:
	_runway(22.0, D)
	_bridge(rng.randf_range(9.0, 14.0), D)
	_runway(8.0, D)


## A street crossed only in Rush, after a downhill to build speed.
func _c_rush_bridge() -> void:
	_runway(10.0, D)
	_slope(26.0, -5.5, D)
	_runway(16.0, R)
	_bridge(rng.randf_range(10.0, 14.0), R)
	_runway(8.0, R)


## A skybridge over a street, solid only in its gear: a plate with rails down its sides.
func _bridge(gap: float, band: int) -> void:
	_box(Vector3(0, -0.15, -gap * 0.5), Vector3(W - 1.6, 0.3, gap + 0.6), band)
	_wp(Vector3(0, 0, -gap * 0.5), {"gear": band})
	_wp(Vector3(0, 0, -gap), {"gear": band})
	_advance(gap)


## A billboard wall solid only in Still across the lane: be in Drift or above to run through it.
func _c_still_wall() -> void:
	_runway(22.0, D)
	_box(Vector3(0, 2.2, -1.0), Vector3(W + 2.0, 4.4, 0.5), S)
	_runway(12.0, D)


## A Rush skybridge, then a wall solid only in Rush: shift down right after the bridge.
func _c_rush_then_down() -> void:
	_runway(8.0, D)
	_slope(24.0, -5.0, D)
	_runway(16.0, R)
	_bridge(10.0, R)
	_floor(0.0, -14.0, 0.0)
	_wp(Vector3(0, 0, -3.0), {"gear": D})
	_box(Vector3(0, 2.2, -7.0), Vector3(W + 2.0, 4.4, 0.5), R)
	_wp(Vector3(0, 0, -14.0), {"gear": D})
	_advance(14.0)


## A pipe gantry at chest height: slide under it.
func _c_slide_bar() -> void:
	_runway(14.0, -1)
	_floor(0.0, -10.0, 0.0)
	_box(Vector3(0, 1.45, -5.0), Vector3(W + 2.0, 0.5, 0.5))
	for sx in [-1.0, 1.0]:
		_box(Vector3(sx * (W * 0.5 + 0.85), 0.6, -5.0), Vector3(0.3, 1.2, 0.3))
	_wp(Vector3(0, 0, -3.0), {"crouch": true})
	_wp(Vector3(0, 0, -7.5), {"crouch": true})
	_wp(Vector3(0, 0, -10.0))
	_advance(10.0)


## Up onto the next building, a storey taller.
func _c_climb() -> void:
	_runway(12.0, -1)
	_up(2.6)
	_runway(12.0, -1)


## Down onto a lower building.
func _c_drop() -> void:
	_runway(12.0, -1)
	_down(3.5)
	_runway(12.0, -1)


## Climb a wall h high (up to 2.6 m) onto the next roof.
func _up(h: float) -> void:
	_floor(0.0, -2.0, 0.0)
	_box(Vector3(0, h * 0.5, -3.0), Vector3(ROOF - 0.6, h, 2.0))
	_wp(Vector3(0, 0, -1.4), {"climb": true})
	_advance(2.0, h)
	_floor(0.0, -2.0, 0.0)
	_wp(Vector3(0, 0, -1.5))
	_advance(2.0)


## Off the edge and down h onto the next roof.
func _down(h: float) -> void:
	_advance(2.0, -h)
	_floor(2.5, -2.0, 0.0)
	_wp(Vector3(0, 0, -2.0))
	_advance(2.0)


## Two lanes on one wide roof: left, a Drift skybridge over a light well (fast); right, down onto a
## lower roof and a climb back out (safe, slower: slow by its shape, no boxes in the way).
func _c_fork() -> void:
	_runway(18.0, D)
	var L := 24.0
	var off := W * 0.6
	var span := W * 2.4
	_floor(0.0, -2.0, 0.0, span, -1, false)
	_box(Vector3(-off, -0.15, -L * 0.5), Vector3(W - 1.6, 0.3, L - 4.0 + 0.6), D)        # left: Drift plate over the well
	_box(Vector3(off, -3.1, -L * 0.5), Vector3(W, 1.0, L - 4.0))                        # right: a lower roof
	_mass(-2.0, -L + 2.0, -3.6, W - 0.6, off)                                         # its building
	_box(Vector3(off, -1.3, -L + 3.0), Vector3(W, 2.6, 2.0))                           # the climb back up
	_floor(-L + 2.0, -L, 0.0, span, -1, false)
	_wp(Vector3(-off, 0, -4.0), {"gear": D})
	_wp(Vector3(-off, 0, -L + 3.0), {"gear": D})
	_wp(Vector3(0, 0, -L))
	_advance(L)


## A straight ramp roof (rise < 0: down), as one tilted slab over its building.
func _slope(length: float, rise: float, gear: int) -> void:
	# A wedge seen from the side: its top runs exactly from the edge of the roof it leaves to the
	# edge of the next (a tilted box had to sit 3 cm low at both, a lip at each).
	var prof := [[0.0, 0.0], [length, rise], [length, minf(0.0, rise) - 1.0], [0.0, minf(0.0, rise) - 1.0]]
	_add("extrude", Vector3(ROOF * 0.5, 0, 0), {"profile": prof, "depth": ROOF, "rot": [0.0, _yaw + 90.0, 0.0], "band": -1, "surface": "concrete"})
	_mass(0.0, -length, minf(0.0, rise) - 1.2, ROOF - 0.6)
	_wp(Vector3(0, rise * 0.5, -length * 0.5), {"gear": gear} if gear >= 0 else {})
	_wp(Vector3(0, rise, -length), {"gear": gear} if gear >= 0 else {})
	_advance(length, rise)


# ---- Splits: the course fans out over rows of buildings, and rejoins --------------------------------

const ROADS := ["high", "low", "gear", "plain"]


func _c_split() -> void:
	splits += 1
	var n := 2 if rng.randf() < 0.5 else 3
	var gap := ROOF + 3.5                    # building to building, across the street between rows
	var span := gap * (n - 1) + ROOF
	var L := snappedf(rng.randf_range(72.0, 92.0), 1.0)
	# The fan: one wide roof the roads leave from.
	_floor(0.0, -8.0, 0.0, span, -1, false)
	_wp(Vector3(0, 0, -4.0))
	_advance(8.0)
	var base := _at
	var roads := ROADS.duplicate()
	for i in range(roads.size() - 1, 0, -1):  # a seeded shuffle
		var j := rng.randi_range(0, i)
		var tmp = roads[i]
		roads[i] = roads[j]
		roads[j] = tmp
	var lanes := []
	var main_route := route
	for i in n:
		var off := (float(i) - (n - 1) * 0.5) * gap
		_at = base + Basis(Vector3.UP, deg_to_rad(_yaw)) * Vector3(off, 0, 0)
		route = []
		_wp(Vector3(0, 0, -1.0))
		var lane_start := _at
		call("_road_" + roads[i], L)
		# Fill to the road's length, back at the start height (every road rejoins level).
		var done_len := (_at - lane_start).dot(Basis(Vector3.UP, deg_to_rad(_yaw)) * Vector3(0, 0, -1))
		if L - done_len > 0.5:
			_runway(L - done_len, -1)
		lanes.append(route)
	route = main_route
	route.append({"split": lanes, "roads": roads.slice(0, n)})
	_at = base + Basis(Vector3.UP, deg_to_rad(_yaw)) * Vector3(0, 0, -L)
	# The join.
	_floor(0.0, -8.0, 0.0, span, -1, false)
	_wp(Vector3(0, 0, -4.0))
	_wp(Vector3(0, 0, -8.0))
	_advance(8.0)


## The high road: up onto taller roofs, a long Rush skybridge, down at the end.
func _road_high(L: float) -> void:
	_runway(6.0, -1)
	_up(2.6)
	_runway(14.0, D)
	_slope(14.0, -2.6, D)   # a ramp roof down to the bridge, building speed
	_runway(10.0, R)
	_bridge(12.0, R)
	_runway(6.0, R)


## The low road: down onto lower roofs, a Still wall, back up at the end.
func _road_low(L: float) -> void:
	_runway(4.0, -1)
	_down(2.6)
	_runway(12.0, D)
	_box(Vector3(0, 2.2, -1.0), Vector3(W + 2.0, 4.4, 0.5), S)   # a Still billboard: through it in Drift
	_runway(14.0, D)
	_runway(14.0, -1)
	_up(2.6)


## The gear road: two Drift skybridges in a row (hold Drift the whole way).
func _road_gear(L: float) -> void:
	_runway(16.0, D)
	_bridge(9.0, D)
	_runway(8.0, D)
	_bridge(11.0, D)
	_runway(6.0, D)


## The plain road: no gear asked, but slow by its shape: down onto a lower roof and back up, twice.
func _road_plain(L: float) -> void:
	_runway(8.0, -1)
	_down(2.6)
	_runway(10.0, -1)
	_up(2.6)
	_runway(8.0, -1)
	_down(2.6)
	_runway(8.0, -1)
	_up(2.6)


## Overhead, crossing the course (the only dressing; owner: "minimal props like pipes and power
## lines overhead"): a sagging bundle of power cables, or a pipe run, 8-12 m over the roof and
## long enough that its ends are lost in the haze either side.
func _overhead(z: float) -> void:
	var h := rng.randf_range(8.0, 12.0)
	var span := 90.0
	var skew := rng.randf_range(-25.0, 25.0)
	var dirv := Vector3(cos(deg_to_rad(skew)), 0, sin(deg_to_rad(skew)))
	if rng.randf() < 0.6:
		for k in 3:
			var o := Vector3(0, h + k * 0.35, z + k * 0.6)
			var a := o - dirv * span * 0.5
			var b := o + dirv * span * 0.5
			var mid := o + Vector3(0, -2.2 - k * 0.3, 0)
			_add("pipe", a, {"pts": [[0.0, 0.0, 0.0], _v(_rel(a, mid)), _v(_rel(a, b))], "r": 0.035, "color": [0.05, 0.05, 0.06]})
	else:
		for k in 2:
			var o := Vector3(0, h, z + k * 0.7)
			var a := o - dirv * span * 0.5
			var b := o + dirv * span * 0.5
			_add("pipe", a, {"pts": [[0.0, 0.0, 0.0], _v(_rel(a, b))], "r": 0.28 - k * 0.1, "color": [0.16, 0.17, 0.19]})


## b relative to a, both local, rotated into the world's axes (a pipe's points are world offsets).
func _rel(a: Vector3, b: Vector3) -> Vector3:
	return Basis(Vector3.UP, deg_to_rad(_yaw)) * (b - a)
