extends RefCounted
## Endless (owner 2026-11-24: "a city that generates ahead of you as you run, getting faster and
## stranger each gear up, no finish line. Your distance is your score").
##
## Version 2 (owner 2026-11-24, of version 1's canyon: "endless map design sucks", picked "chain
## real city chunks"): the course is CHUNKS of the approved generated cities, cut round the ace
## bot's proven line (data/endless/chunks.json.gz, tools/endless_chunks.py: the city's own blocks,
## windows, ramps, dressing and pipes, and its side options), chained end to end along -z, with a
## SEAM between each two: a short built stretch with one recognisable MOMENT (a big drop, a gear
## bridge, a wall-run gap, a gear wall, a zipper) and a jump onto the next chunk's roof.
##
## A seed is an endless course, built one SEGMENT at a time (a seam, then a chunk, then a seam...),
## each from where the last ended: next_segment() is a pure function of (seed, how many came
## before), never of the player or of timing, so a Daily Endless seed is the same course for everyone.
## The chunks come by seed from a window of the library sorted by difficulty that moves up the
## library as the stages climb; none repeats in a run until the library's used up.
##
## Heights: a chunk keeps its height over its city's fog floor (the look is tied to it: the air,
## the abyss and the street sit by the floor), here y = 0; a chunk may be raised or lowered up to
## SHIFT_Y m as a whole, and the seams climb or drop the rest. Every chunk's chord runs along -z,
## so the course never turns (the chunks wind inside themselves) and the distance is -z: two
## chunks are kept apart by the seam between them, by construction.
##
## The seams keep the owner's procgen rules by construction, checked by sweep() on every seam:
##   - paths hang off building faces: LEDGES on a face (corbels under them every 3.5 m), ROOFS of
##     buildings that stand from the street, CATWALKS that rest on the hosts either side of an
##     alley, wall-run gaps along a building's face (a real building, never a freestanding slab).
##     Every mass stands on the street; everything else touches what holds it. Nothing floats.
##   - every gap is makeable at speed without braking: gaps are sized from the movement envelope
##     (data/procgen/envelope.json, REACH below) at the speed the runner is predicted to carry, with
##     a margin per stage (70% of the reach at the start, up to 93%).
##   - no trains, no carving, concrete only (the batched concrete of the cities, black windows).
##
## Stages ("each gear up"): STAGE_AT m. Each stage takes harder chunks and asks more of the seams:
## tighter margins, gear walls from stage 1, zippers and Drift bridges from stage 2. The bands are the
## gear cities' (BANDS): normal running is Rush; Drift is the slower range; a downshift clamps you
## to the lower band's top, so a Drift moment is a trade, not a brake.
##
## Local frame of the course: x across (+x right), y up, z along (the course runs toward -z).

const Chunks := preload("res://scripts/modes/endless_chunks.gd")
const Dress := preload("res://scripts/modes/endless_dress.gd")
const VERSION := 4  ## bump when a change moves the course: boards are kept per version
const STREET := -30.0  ## the street (masses stand on it), deep in the fog (the floor is y = 0)
const START_Y := 8.0  ## the start roof's height over the fog floor
const SHIFT_UP := 6.0  ## m a chunk may be raised from its city's height (its street stays deep in the fog)
const SHIFT_DOWN := 8.0  ## ...or lowered (never its lowest waypoint under FOG_CLEAR)
const FOG_CLEAR := 1.5  ## m over the fog floor every waypoint stays
const STAGE_AT := [0.0, 350.0, 900.0, 1600.0, 2600.0]  ## m: where each stage starts
## The part of the library (sorted by difficulty, 0 easiest .. 1 hardest) each stage draws from.
const POOL := [[0.0, 0.4], [0.12, 0.6], [0.3, 0.8], [0.45, 1.0], [0.55, 1.0]]
const MARGIN := [0.70, 0.78, 0.85, 0.90, 0.93]  ## share of the measured reach a gap may ask
const V_CRUISE := [13.5, 14.0, 14.5, 14.5, 14.5]  ## m/s the runner is assumed to carry per stage
const V_DRIFT := 12.5  ## after a downshift into Drift (the band's top)
## The gear cities' bands (data/maps/city_*_gear.json "bands_override").
const BANDS := [{"min": 0.0, "max": 9.5}, {"min": 9.0, "max": 12.5}, {"min": 12.0, "max": 16.0}, {"min": 15.5, "max": 26.0}]
const S := 0
const D := 1
const R := 2
const EDGE_LINES := false  ## version 1's bone strips along open edges: off, the city's coping (_lip) marks them
const ENTRIES := "res://data/endless/entries.json"  ## the ways into each chunk the bot proved (allows)
const FLANKS := true  ## city buildings beside the seams (_flanks)
const FILL := false  ## towers beside the seams (version 1's canyon walls): off, the seams are open gaps between districts

## Running-jump reach (m, horizontal from the takeoff) by takeoff speed and landing height
## (dy, m: + up), from data/procgen/envelope.json jumps.kinds.jump (tests/envelope_test.gd).
const REACH_DY := [1.0, 0.5, 0.0, -1.0, -2.0, -3.0, -4.0, -5.0, -6.0]
const REACH_V := [8.0, 10.0, 12.0, 14.0, 16.0, 18.0, 20.0]
const REACH := [
	[3.7, 4.45, 4.97, 5.75, 6.38, 6.9, 7.37, 7.79, 8.2],
	[4.53, 5.46, 6.09, 7.05, 7.8, 8.45, 9.03, 9.55, 10.03],
	[5.42, 6.53, 7.28, 8.43, 9.33, 10.1, 10.79, 11.42, 11.99],
	[6.31, 7.59, 8.47, 9.81, 10.86, 11.76, 12.56, 13.29, 13.95],
	[7.19, 8.64, 9.64, 11.17, 12.36, 13.39, 14.3, 15.12, 15.88],
	[8.08, 9.71, 10.83, 12.55, 13.89, 15.04, 16.06, 16.99, 17.84],
	[8.92, 10.77, 12.02, 13.91, 15.41, 16.69, 17.81, 18.84, 19.79],
]
## Wall-run length (m along the wall, 1.6 s) by entry speed (envelope wallruns, 20 deg).
const WALLRUN_V := [10.0, 12.0, 14.0, 16.0]
const WALLRUN_L := [22.8, 26.6, 28.7, 31.2]
const TAKEOFF := 0.6  ## m short of a lip the jump is taken (the bot's ace, a good player)
const LAND := 0.8  ## m past the far lip a landing needs (the body's radius and a step)

var seed := 1
## (tests/endless_chunk_verify.gd: the chunks to run next, by id, before the seed's own picks)
static var force: Array = []
## (tests/endless_chunk_verify.gd: the start roof's height, to meet a forced chunk where it is)
static var start_y := START_Y
## (tests/endless_run.gd ENDLESS_MOMENT=gap: every seam a direct join where one fits, to prove the joins)
static var only_moment := ""
## (tests/endless_entry.gd: every seam enters its chunk this way: "direct", "pad" or "runway"; and the
## way the last seam really used, when a direct join didn't fit)
static var entry_mode := ""
static var entry_used := ""
## (tests/endless_entry.gd: the course starts this far in, so a chunk is met at its stage's margins)
static var dist0 := 0.0
var index := 0  ## segments made so far
# The frame the next piece starts in.
var _at := Vector3(0, 0, 0)
var _yaw := 0.0  ## degrees; 0 = toward -z
var _dist := 0.0  ## course length at the frame (m)
var _side := -1  ## the face the line runs along: -1 left, +1 right
var _face := 1.2  ## the current ledge's half width (its face's offset from the line)
var _last := "start"  ## the last host's kind
var _v := 11.0  ## predicted speed at the frame
var _since_turn := 0
var _since_gear := 0
var _hug := 0.0  ## (a wall-run's landing ledge: its first waypoint this far across, by the face)
var _last_len := 10.0  ## the last host's length (a connector's run-up waypoints sit inside it)
var _y_lo := 0.0  ## the lowest path height of the segment (its kill height)
# The segment being built.
var _rng := RandomNumberGenerator.new()
var _pieces: Array = []
var _wps: Array = []
var _line: Array = []  ## [[x, y, z, dist]] the course's centre line, host ends and starts
var _gaps: Array = []  ## [{d, dy, v, need, reach, margin, kind}] every jump, checked
var _hosts: Array = []  ## [{d0, d1, y}] what you stand on, by course length
var _dress: Array = []  ## the buildings to dress as a city's (endless_dress.gd, at build time)
var _lips: Array = []  ## the surfaces the line lands on (their coping)
var _prev_off := Vector3.ZERO  ## where the chunk the seam leaves from sits
var _id := 0
var _prev_boxes: Array = []  ## the last segment's solids (the clearance sweep checks them too)
var _next_boxes: Array = []  ## the next chunk's solids by its landing edge (the seam's sweep checks them)
var _used := {}  ## chunk ids run so far (none repeats till the library's used up)
var _next := {}  ## the chunk the seam just made ends at (the next segment places it)
var _next_off := Vector3.ZERO  ## ...its origin (landing edge) in the world
var _ov_out := 0.3  ## how far the last chunk's takeoff roof overhangs its lip (the first gap clears it)
var _moment := ""  ## the last seam's moment (the next one is another)
var _since_built := 0  ## seams since the last built moment (a gap or a drop isn't one)
var _attempt := 0  ## the draw of the seam being made (0 first; a sweep fault redraws)
var _last_built := ""  ## the last built moment (the next built one is another)
var _prev := {}  ## the chunk the seam being made leaves from


func _init(s := 1) -> void:
	seed = s
	_dist = dist0
	_at.z = -dist0


static func stage_at(dist: float) -> int:
	var k := 0
	for i in STAGE_AT.size():
		if dist >= float(STAGE_AT[i]):
			k = i
	return k


## Reach (m) of a running jump at v m/s landing dy m up (bilinear in the envelope table).
static func reach(v: float, dy: float) -> float:
	if dy > REACH_DY[0] + 0.001:
		return 0.0
	dy = maxf(dy, REACH_DY[-1])
	v = clampf(v, REACH_V[0], REACH_V[-1])
	var vi := 0
	while vi < REACH_V.size() - 2 and v > REACH_V[vi + 1]:
		vi += 1
	var di := 0
	while di < REACH_DY.size() - 2 and dy < REACH_DY[di + 1]:
		di += 1
	var fv: float = (v - REACH_V[vi]) / (REACH_V[vi + 1] - REACH_V[vi])
	var fd: float = (REACH_DY[di] - dy) / (REACH_DY[di] - REACH_DY[di + 1])
	var a: float = lerpf(REACH[vi][di], REACH[vi][di + 1], fd)
	var b: float = lerpf(REACH[vi + 1][di], REACH[vi + 1][di + 1], fd)
	return lerpf(a, b, fv)


static func wallrun_len(v: float) -> float:
	v = clampf(v, WALLRUN_V[0], WALLRUN_V[-1])
	for i in WALLRUN_V.size() - 1:
		if v <= WALLRUN_V[i + 1]:
			return lerpf(WALLRUN_L[i], WALLRUN_L[i + 1], (v - WALLRUN_V[i]) / (WALLRUN_V[i + 1] - WALLRUN_V[i]))
	return WALLRUN_L[-1]


## The spawn: on the start roof, facing down the course.
func spawn() -> Dictionary:
	return {"pos": [0.0, start_y + 0.05, 6.0 - dist0], "yaw": 0.0}


## The next segment: {i, kind ("seam" or "chunk"), stage, d0, d1, pieces, wps, line, gaps, hosts,
## y_lo, bad} (a chunk's also has chunk, its library entry, and off, its origin; its pieces are the
## chunk's, Chunks.expand). Deterministic. If a seam's sweep finds a fault it's rebuilt from another
## draw (up to 5 tries); bad lists what the last try still had (empty when clean).
func next_segment() -> Dictionary:
	var i := index
	index += 1
	if not _next.is_empty():
		return _chunk_segment(i)
	var st := _save()
	var bad: Array = []
	var first_bad: Array = []  # (what made a seam redraw, for the tests)
	var out := {}
	for attempt in 5:
		_restore(st)
		_rng.seed = hash([seed, i, VERSION, attempt])
		_attempt = attempt
		_pieces = []
		_wps = []
		_line = []
		_gaps = []
		_hosts = []
		_dress = []
		_lips = []
		_y_lo = _at.y
		var d0 := _dist
		_mark()
		var z_start := _at.z
		if i == 0:
			_start_roof()
		_seam(i == 0)
		_flanks(z_start + (10.0 if i == 0 else 18.0), _at.z - 18.0)
		bad = sweep()
		out = {"i": i, "kind": "seam", "moment": _moment, "stage": stage_at(d0), "d0": d0, "d1": _dist, "pieces": _pieces, "wps": _wps,
			"line": _line, "gaps": _gaps, "hosts": _hosts, "y_lo": _y_lo, "bad": bad, "attempt": attempt,
				"dress": _dress, "lips": _lips}
		if attempt == 0:
			first_bad = bad.duplicate()
		if bad.is_empty():
			break
	if not first_bad.is_empty():
		out["first_bad"] = first_bad
	_prev_boxes = _boxes_of(_pieces)
	return out


func _save() -> Array:
	return [_at, _yaw, _dist, _side, _face, _last, _v, _since_turn, _since_gear, _id, _last_len, _moment, _since_built, _ov_out, _last_built]


func _restore(s: Array) -> void:
	_at = s[0]
	_yaw = s[1]
	_dist = s[2]
	_side = s[3]
	_face = s[4]
	_last = s[5]
	_v = s[6]
	_since_turn = s[7]
	_since_gear = s[8]
	_id = s[9]
	_last_len = s[10]
	_moment = s[11]
	_since_built = s[12]
	_ov_out = s[13]
	_last_built = s[14]
	_next = {}
	_next_boxes = []


# ---- Chunks -----------------------------------------------------------------------------------

## The chunk the last seam ended at, placed with its landing edge where the seam landed.
func _chunk_segment(i: int) -> Dictionary:
	var c: Dictionary = _next
	var off := _next_off
	_next = {}
	if not force.is_empty() and String(force[0]) == String(c["id"]):
		force.pop_front()
	_used[String(c["id"])] = true
	var d0 := _dist
	var wps := []
	for w in c["wps"]:
		wps.append([snappedf(float(w[0]) + off.x, 0.01), snappedf(float(w[1]) + off.y, 0.01), snappedf(float(w[2]) + off.z, 0.01), w[3]])
	var length := float(c["len"])
	var line := [[off.x, float(c["h_in"]) + off.y, off.z, d0]]
	for w in wps:
		line.append([w[0], w[1], w[2], snappedf(-float(w[2]), 0.01)])
	line.append([off.x, float(c["h_out"]) + off.y, off.z - length, d0 + length])
	# (the kill height: the city's own, or under the lowest waypoint if that's lower)
	var low := minf(float(c["y"][0]), float(c["kill"]) + 9.0) + off.y
	var hosts := [{"d0": snappedf(d0, 0.01), "d1": snappedf(d0 + length, 0.01), "y": snappedf(low, 0.01), "kind": "chunk"}]
	_at = Vector3(off.x, float(c["h_out"]) + off.y, off.z - length)
	_dist = d0 + length
	_last = "roof"
	_last_len = float(c["f"])
	_face = 3.0
	_v = _cruise()
	_ov_out = float(c["ov_out"])
	_prev = c
	_prev_off = off
	_prev_boxes = Chunks.solid_boxes(c, off, _at.z - 4.0, _at.z + 14.0)
	return {"i": i, "kind": "chunk", "stage": stage_at(d0), "d0": d0, "d1": _dist, "chunk": c, "off": [off.x, off.y, off.z],
		"pieces": [], "wps": wps, "line": line, "gaps": [], "hosts": hosts, "y_lo": low, "bad": [], "attempt": 0}


## The next chunk: from the stage's window of the library, not run yet, the ones nearest a height
## the seam can reach first (rises cost a jump a metre; drops are cheap).
func _pick_chunk() -> Dictionary:
	var pool: Array = Chunks.all()
	var n := pool.size()
	if n == 0:
		return {}  # (no library: the course is seams only, see _seam)
	if not force.is_empty():
		for c in pool:
			if String(c["id"]) == String(force[0]):
				return c
	var win: Array = POOL[_stage()]
	var cands := []
	for k in range(int(floor(float(win[0]) * n)), mini(n, int(ceil(float(win[1]) * n)))):
		if not _used.has(String(pool[k]["id"])) and _enterable(pool[k]):
			cands.append(k)
	if cands.is_empty():
		for k in n:
			if not _used.has(String(pool[k]["id"])) and _enterable(pool[k]):
				cands.append(k)
	if cands.is_empty():
		_used.clear()  # (the whole library's been run: round again)
		cands = range(n).filter(func(k): return _enterable(pool[k]))
	var y := _at.y
	var cost := func(k: int) -> float:
		var h := float(pool[k]["h_in"])
		var c: Dictionary = pool[k]
		return maxf(0.0, h - _down(c) - (y + 0.5)) * 1.0 + maxf(0.0, (y - 6.5) - (h + SHIFT_UP)) * 0.1
	cands.sort_custom(func(a, b):
		var ca: float = cost.call(a)
		var cb: float = cost.call(b)
		return ca < cb or (ca == cb and a < b))
	var best := mini(cands.size(), 6)
	var r := _rng.randi_range(0, best - 1)
	# (a chunk the ace lost in full-course sweeps, data/endless/entries.json "course": the next one in
	# the sorted list in its place, so the draws and every course that never picked it stay the same)
	for k in cands.size():
		var c: Dictionary = pool[cands[(r + k) % cands.size()]]
		if not lost(c):
			return c
	return pool[cands[r]]


## A seam (version 3, owner 2026-11-24 of version 2's: "fix the seams first then release": they were a
## third of the distance and read as the old corridor): most join the two districts with one jump
## (a GAP, or a big DROP onto the next chunk), at least every third has a built MOMENT (a gear wall on
## a roof, a gear bridge, a wall-run, a zipper), kept short; a recovery roof only when the moment
## left you under cruise speed; then any climbs or drops the next chunk's height still needs, and
## the jump onto its landing edge.
func _seam(start: bool) -> void:
	var c := _pick_chunk()
	if c.is_empty():
		# (no chunk library shipped: a moment and a runway, and another seam after it, so the
		# mode still runs; it's version 1's vocabulary without the cities)
		start = false
	var h_in := float(c.get("h_in", _at.y))
	var down := _down(c) if not c.is_empty() else SHIFT_DOWN
	var direct := false  # the jump off the last chunk is the jump onto the next
	var drop := false
	if not start:
		_moment = _pick_moment(h_in, c)
		match _moment:
			"gap":
				direct = _joins(c) and maxf(-minf(3.5, _max_drop(c)), h_in - down - _at.y) <= minf(0.6, h_in + SHIFT_UP - _at.y)
				if not direct:
					_moment = "pad"
					_jump(_rng.randf_range(-1.2, 0.4), _rng.randf_range(0.55, 0.85), -1, _ov_out + 0.5)
					_roof(_rng.randf_range(8.0, 11.0), _rng.randf_range(8.0, 11.0))
			"drop":
				direct = _joins(c)
				drop = true
				if not direct:
					_jump(_rng.randf_range(-1.2, 0.4), _rng.randf_range(0.55, 0.85), -1, _ov_out + 0.5)
					_roof(_rng.randf_range(8.0, 11.0), _rng.randf_range(8.0, 11.0))
			"entry_direct", "entry_pad", "entry_runway":
				# (tests/endless_entry.gd: one way in, on its own)
				direct = _moment == "entry_direct" and not _prev.is_empty() \
					and maxf(-3.5, h_in - down - _at.y) <= minf(0.6, h_in + SHIFT_UP - _at.y)
				if not direct:
					_jump(_rng.randf_range(-1.2, 0.4), _rng.randf_range(0.55, 0.85), -1, _ov_out + 0.5)
					_roof(_rng.randf_range(13.0, 16.0) if _moment == "entry_runway" else _rng.randf_range(8.0, 11.0), _rng.randf_range(8.0, 11.0))
				entry_used = "direct" if direct else ("runway" if _moment == "entry_runway" else "pad")
			"bridge":
				_jump(_rng.randf_range(-1.5, 0.4), _rng.randf_range(0.5, 0.9), -1, _ov_out + 0.5)
				_roof(_rng.randf_range(8.0, 10.0), _rng.randf_range(7.0, 10.0))
				_bridge(R if (_stage() < 2 or _rng.randf() < 0.5) else D)
			"wallrun":
				# (off a chunk onto a roof first: its last leg can come in at an angle, and a narrow
				# ledge straight off its lip lost the bot now and then)
				_jump(_rng.randf_range(-1.5, 0.4), _rng.randf_range(0.5, 0.9), -1, _ov_out + 0.5)
				_roof(_rng.randf_range(8.0, 10.0), _rng.randf_range(7.0, 10.0))
				_jump(_rng.randf_range(-1.2, 0.3), _rng.randf_range(0.5, 0.85))
				_ledge(_rng.randf_range(11.0, 13.0), _rng.randf_range(2.6, 3.2), -1 if _rng.randf() < 0.5 else 1)
				_wallrun()
			"gearwall":
				# a gear wall standing across a roof: be in another gear to run through it
				_jump(_rng.randf_range(-1.5, 0.4), _rng.randf_range(0.5, 0.9), -1, _ov_out + 0.5)
				_roof(_rng.randf_range(20.0, 24.0), _rng.randf_range(7.0, 10.0), R if _rng.randf() < 0.6 else D)
			"zipper":
				_jump(_rng.randf_range(-1.5, 0.4), _rng.randf_range(0.5, 0.9), -1, _ov_out + 0.5)
				_roof(_rng.randf_range(8.0, 10.0), _rng.randf_range(6.0, 10.0))
				_jump(_rng.randf_range(-2.0, -0.5) if _at.y > 6.0 else 0.4, 0.6)
				_zipper()
		if entry_mode == "" and not direct and (_v < _cruise() - 0.5 or (not allows(c, "pad") and _last_len < 13.0)):
			# a recovery roof (back up to cruise and into Rush: the chunks were proven entered at it),
			# or a runway as version 2 had (13 m+) when the next chunk asks for a shift or a slide
			# straight off its landing
			_jump(_rng.randf_range(-1.2, 0.3) if _at.y > 3.0 else 0.4, _rng.randf_range(0.5, 0.85))
			_roof(clampf((_cruise() - _v) / 0.15, 8.0 if allows(c, "pad") else 13.0, 16.0), _rng.randf_range(7.0, 11.0))
	if c.is_empty():
		_jump(0.0, 0.7)
		_roof(14.0, 9.0)
		return
	# the next chunk's height: shift it (SHIFT_UP, _down); climbs (0.9 m a jump) or drops (4 m) for the rest
	if not direct:
		for k in 10:
			if h_in + SHIFT_UP - _at.y >= -minf(3.5, _max_drop(c)):
				break
			_jump(-4.0, _rng.randf_range(0.6, 0.9))
			_roof(_rng.randf_range(8.0, 11.0), _rng.randf_range(7.0, 11.0))
		for k in 14:
			if h_in - down - _at.y <= 0.6:
				break
			_jump(0.9, _rng.randf_range(0.55, 0.85))
			_roof(_rng.randf_range(8.0, 10.0), _rng.randf_range(7.0, 11.0))
	var lo := maxf(-minf(3.5, _max_drop(c)), h_in - down - _at.y)
	var hi := minf(0.6, h_in + SHIFT_UP - _at.y)
	var dy := clampf(_rng.randf_range(-1.5, 0.4), lo, maxf(lo, hi))
	var frac := _rng.randf_range(0.55, 0.9)
	if drop:
		lo = maxf(-minf(6.0, _max_drop(c)), h_in - down - _at.y)
		hi = minf(-4.0, h_in + SHIFT_UP - _at.y)
		dy = _rng.randf_range(lo, maxf(lo, hi))
	elif direct:
		frac = _rng.randf_range(0.7, 0.95)  # (the one jump between two districts: a long one)
	var gmin := float(c["ov_in"]) + 0.5 + (_ov_out if direct else 0.0)
	# the jump on is taken in Rush (the chunks were proven entered in it; the ace carried Redline off
	# one chunk's line into the next and overran its first turns), unless what you take off from or
	# land on is another gear's piece
	var g_off := int((_wps[-1][3] as Dictionary).get("gear", R)) if not _wps.is_empty() else R
	var g_on := R
	for w in (c["wps"] as Array).slice(0, 2):
		if (w[3] as Dictionary).has("gear"):
			g_on = int(w[3]["gear"])
			break
	_jump(dy, frac, R if (g_off == R or g_off == 3) and g_on == R else -1, gmin)
	_next = c
	_next_off = Vector3(_at.x, _at.y - h_in, _at.z)
	_next_boxes = Chunks.solid_boxes(c, _next_off, _next_off.z - 10.0, _next_off.z + 4.0)


## Can the last chunk's lip jump straight onto c's landing edge? Both ends run straight at the gap
## (the last leg out and the first leg in within 30 deg of the course), with a run-out to take off
## from and a run-in to land on, and the two roofs' overhangs leave a gap to size.
func _joins(c: Dictionary) -> bool:
	if _prev.is_empty() or c.is_empty() or not allows(c, "direct") or not joins_in(c):
		return false
	if float(_prev["f"]) < 5.0:
		return false
	# (the gap must clear both overhangs and still be inside the stage's margin of the reach)
	if float(_prev["ov_out"]) + float(c["ov_in"]) + 0.5 > reach(_cruise(), 0.0) * _margin() - TAKEOFF - LAND - 0.4:
		return false
	return _leg_deg(_prev["wps"], true) <= 30.0


## How far the jump onto c may drop (m): its arc (up to ~1 m over the takeoff) and the runner's body
## (1.8 m) pass under what's over c's landing with 0.4 m to spare (Chunks.headroom).
const ARC_CLEAR := 3.2
## A running jump's height (m) every 25 ms from takeoff (data/procgen/envelope.json jumps.kinds.jump: the
## same at every speed; up 1.25 m at 0.33 s)
const FLIGHT_DY := [0.18, 0.35, 0.51, 0.65, 0.77, 0.88, 0.98, 1.06, 1.13, 1.18, 1.22, 1.24, 1.25, 1.24, 1.21, 1.16, 1.09,
	1.01, 0.9, 0.77, 0.63, 0.46, 0.28, 0.07, -0.15, -0.4, -0.66, -0.94, -1.25, -1.57, -1.91, -2.27, -2.65, -3.05, -3.47,
	-3.91, -4.37, -4.84, -5.34, -5.85, -6.39, -6.94, -7.52, -8.11, -8.72]
static var ARC_CHECK := OS.get_environment("BEZEL_ENDLESS_ARC") != "0"  ## (off only to replay the courses from before it)


## Only on a redraw: a seam whose first draw clears the next chunk's overhead (sweep's arc check) is
## left as it was drawn, so the courses already played (v3 released 2026-11-25) don't move.
func _max_drop(c: Dictionary) -> float:
	if _attempt == 0 or c.is_empty():
		return 6.0
	return clampf(Chunks.headroom(c) - ARC_CLEAR, 0.0, 6.0)


## c's own side of a direct join: a run-in to land on (3 m+), its first leg within 30 deg of the course.
static func joins_in(c: Dictionary) -> bool:
	return float(c["b"]) >= 3.0 and _leg_deg(c["wps"], false) <= 30.0


## The ways in the bot ran c clean (data/endless/entries.json, tests/endless_entry.gd: "direct" off
## another chunk's lip, "pad" off a short roof, "runway" off a 13-16 m one, at cruise). With no table
## (or no row for c): no direct join and a runway when c asks for a shift, a slide, a climb or a jump
## straight off its landing.
static var _entries = null


static var _lost = null  ## chunk id -> why: the ace lost them in full-course sweeps (entries.json "course")


static func _load_entries() -> void:
	if _entries != null:
		return
	_entries = {}
	_lost = {}
	if FileAccess.file_exists(ENTRIES):
		var d = JSON.parse_string(FileAccess.get_file_as_string(ENTRIES))
		if d is Dictionary and d.get("entries") is Dictionary:
			_entries = d["entries"]
		if d is Dictionary and d.get("course") is Dictionary:
			_lost = d["course"]


static func lost(c: Dictionary) -> bool:
	_load_entries()
	return (_lost as Dictionary).has(String(c.get("id", "")))


static func allows(c: Dictionary, way: String) -> bool:
	_load_entries()
	var id := String(c.get("id", ""))
	# (a chunk that asks for Redline straight off its landing is met off a runway only: up to Redline's
	# speed before the jump; off a pad the ace made it in the entry check but fell in a forced sweep)
	if way != "runway":
		for w in (c["wps"] as Array).slice(0, 2):
			if int((w[3] as Dictionary).get("gear", R)) == 3:
				return false
	if (_entries as Dictionary).has(id):
		return way in (_entries[id] as Array)
	return way == "runway" or not _setup(c)


## Has the bot a way into c that a seam can always build (a pad or a runway)? A chunk with none in
## data/endless/entries.json (it lost the bot off both at its hardest stage) isn't picked.
static func _enterable(c: Dictionary) -> bool:
	return allows(c, "pad") or allows(c, "runway")


## Does c ask for a shift, a slide, a climb or a jump in its first two waypoints (straight off its
## landing)? Those were proven entered off version 2's runway roof (13 m+, at cruise).
static func _setup(c: Dictionary) -> bool:
	for w in (c["wps"] as Array).slice(0, 2):
		var f: Dictionary = w[3]
		if f.has("gear") or f.has("crouch") or f.has("climb") or f.has("jump"):
			return true
	return false


static func _leg_deg(w: Array, last: bool) -> float:
	if w.size() < 2:
		return 90.0
	var a: Array = w[-2] if last else w[0]
	var b: Array = w[-1] if last else w[1]
	var d := Vector2(float(b[0]) - float(a[0]), float(b[2]) - float(a[2]))
	if d.length() < 0.5:
		return 90.0
	return rad_to_deg(atan2(absf(d.x), -d.y))


## How far a chunk may be lowered: SHIFT_DOWN, keeping its lowest waypoint FOG_CLEAR over the floor.
static func _down(c: Dictionary) -> float:
	return clampf(float(c["y"][0]) - FOG_CLEAR, 0.0, SHIFT_DOWN)


## The seam's moment: another than the last one; a built one at least every third seam; the stages
## open more; a big drop only when the next chunk can sit 4-6 m under you.
func _pick_moment(h_next: float, c: Dictionary) -> String:
	if entry_mode != "":
		return "entry_" + entry_mode
	if only_moment != "":
		return only_moment
	var st := _stage()
	# (built moments come at least every third seam; between, now and then)
	var b := 1.0 if _since_built >= 2 else 0.3
	var opts := [["bridge", 0.55 * b], ["wallrun", 0.55 * b]]
	if _since_built < 2:
		opts.append(["gap", 1.1])
		if not c.is_empty() and _max_drop(c) >= 4.0 and h_next + SHIFT_UP - _at.y >= -6.0 and h_next - _down(c) - _at.y <= -4.0 and _at.y - 4.0 > FOG_CLEAR + 1.0:
			opts.append(["drop", 1.3])
	if st >= 1:
		opts.append(["gearwall", 0.55 * b])
	if st >= 2:
		opts.append(["zipper", 0.45 * b])
	# (not the last moment again, nor the last built one: a gap between two gear walls isn't variety)
	var skip := [_moment, _last_built]
	var tot := 0.0
	for o in opts:
		if not String(o[0]) in skip:
			tot += float(o[1])
	var r := _rng.randf() * tot
	var pick := String(opts[0][0])
	for o in opts:
		if String(o[0]) in skip:
			continue
		r -= float(o[1])
		if r <= 0.0:
			pick = String(o[0])
			break
	_since_built = _since_built + 1 if pick in ["gap", "drop"] else 0
	if not pick in ["gap", "drop"]:
		_last_built = pick
	return pick


# ---- Frame ------------------------------------------------------------------------------------

func _basis() -> Basis:
	return Basis(Vector3.UP, deg_to_rad(_yaw))


func _w(l: Vector3) -> Vector3:
	return _at + _basis() * l


## Local x and z, a world height (pieces are built at absolute heights; waypoints relative).
func _wa(l: Vector3) -> Vector3:
	var w := _at + _basis() * Vector3(l.x, 0.0, l.z)
	w.y = l.y
	return w


func _advance(length: float, rise := 0.0) -> void:
	_at = _w(Vector3(0, rise, -length))
	_dist += length
	_y_lo = minf(_y_lo, _at.y)


func _mark() -> void:
	_line.append([snappedf(_at.x, 0.01), snappedf(_at.y, 0.01), snappedf(_at.z, 0.01), snappedf(_dist, 0.01)])


func _wp(l: Vector3, flags := {}) -> void:
	var w := _w(l)
	_wps.append([snappedf(w.x, 0.01), snappedf(w.y, 0.01), snappedf(w.z, 0.01), flags])


func _stage() -> int:
	return stage_at(_dist)


## 0..1 through the stages, for the draws that grow smoothly with distance.
func _hard() -> float:
	return clampf(_dist / float(STAGE_AT[-1]), 0.0, 1.0)


# ---- Pieces -----------------------------------------------------------------------------------

static func _v3a(v: Vector3) -> Array:
	return [snappedf(v.x, 0.001), snappedf(v.y, 0.001), snappedf(v.z, 0.001)]


## A box from local corner ranges (x0 < x1, y0 < y1, z1 < z0: the course runs toward -z).
func _box(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, band := -1, tone := 1.0, role := "") -> Dictionary:
	_id += 1
	var c := Vector3((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5)
	var p := {"id": "e%d" % _id, "kind": "block", "pos": _v3a(_wa(c)),
		"size": [snappedf(x1 - x0, 0.001), snappedf(y1 - y0, 0.001), snappedf(absf(z0 - z1), 0.001)],
		"rot": [0.0, snappedf(_yaw, 0.001), 0.0], "band": band, "surface": "concrete", "tone": snappedf(tone, 0.01)}
	if role != "":
		p["role"] = role
	_pieces.append(p)
	return p


## A building standing from the street to top, black windows on the faces named (local normals
## "+x", "-x", "+z", "-z"), each between the heights given ([y0, y1] pairs).
func _building(x0: float, x1: float, z0: float, z1: float, top: float, faces: Array, bands: Array, tone := -1.0, roof := false, skip: Array = []) -> void:
	if tone < 0.0:
		tone = _rng.randf_range(0.78, 1.12)  # (city_build.py: each building its own concrete)
	_box(x0, x1, STREET, top, z0, z1, -1, tone, "mass")
	# the city's window patterns (black only), by a zone drawn per building (endless_dress.gd)
	var zone := _rng.randi_range(0, 2)
	var zs: Array = Dress.ZONES[zone]
	var wst: Array = Dress.WIN[zs[_rng.randi() % zs.size()]]
	var a := _wa(Vector3(x0, 0, z0))
	var b := _wa(Vector3(x1, 0, z1))
	_dress.append({"x": [snappedf(minf(a.x, b.x), 0.01), snappedf(maxf(a.x, b.x), 0.01)], "z": [snappedf(minf(a.z, b.z), 0.01), snappedf(maxf(a.z, b.z), 0.01)],
		"top": snappedf(top, 0.01), "tone": tone, "zone": zone, "roof": roof, "skip": skip})
	for f in faces:
		for yr in bands:
			var y0: float = maxf(float(yr[0]), maxf(STREET + 4.0, top - 31.5))
			var y1: float = minf(float(yr[1]), top - 1.5)
			if y1 - y0 < 3.0:
				continue
			var c := Vector3.ZERO
			var wdt := 0.0
			var yaw_off := 0.0
			match String(f):
				"+x":
					c = Vector3(x1, 0, (z0 + z1) * 0.5)
					wdt = absf(z0 - z1)
					yaw_off = 90.0
				"-x":
					c = Vector3(x0, 0, (z0 + z1) * 0.5)
					wdt = absf(z0 - z1)
					yaw_off = -90.0
				"+z":
					c = Vector3((x0 + x1) * 0.5, 0, z0)
					wdt = x1 - x0
				"-z":
					c = Vector3((x0 + x1) * 0.5, 0, z1)
					wdt = x1 - x0
					yaw_off = 180.0
			if wdt < 4.0:
				continue
			c.y = (y0 + y1) * 0.5
			_id += 1
			_pieces.append({"id": "e%d" % _id, "kind": "windows", "pos": _v3a(_wa(c) + _basis() * Vector3(0, 0, 0)), "size": [snappedf(wdt - 2.0, 0.01), snappedf(y1 - y0, 0.01)],
				"rot": [0.0, snappedf(_yaw + yaw_off, 0.001), 0.0], "cell": wst[0], "win": wst[1], "lit": 0.0,
				"seed": _rng.randi() % 1000003})


## The coping on a surface the line lands on (local x0 < x1, z1 < z0, at height y).
func _lip(x0: float, x1: float, z0: float, z1: float, y: float) -> void:
	var a := _wa(Vector3(x0, 0, z0))
	var b := _wa(Vector3(x1, 0, z1))
	_lips.append({"x": [snappedf(minf(a.x, b.x), 0.01), snappedf(maxf(a.x, b.x), 0.01)], "z": [snappedf(minf(a.z, b.z), 0.01), snappedf(maxf(a.z, b.z), 0.01)], "h": snappedf(y, 0.01)})


## A lamp strip on a lip (a fitting on the slab: unshaded, no light), so a jump reads in the fog.
func _lip_lamp(z: float, y: float, w: float) -> void:
	_id += 1
	_pieces.append({"id": "e%d" % _id, "kind": "lamp", "pos": _v3a(_wa(Vector3(0, y + 0.03, z + 0.25))),
		"size": [snappedf(w * 0.7, 0.01), 0.06, 0.3], "rot": [0.0, snappedf(_yaw, 0.001), 0.0], "color": [1.0, 0.9, 0.76]})


## A lamp fitting on a face (a small bright box: no light, see endless.gd _build).
func _wall_lamp(l: Vector3) -> void:
	_id += 1
	_pieces.append({"id": "e%d" % _id, "kind": "lamp", "pos": _v3a(_wa(l)), "size": [0.5, 0.18, 0.5],
		"rot": [0.0, snappedf(_yaw, 0.001), 0.0], "color": [1.0, 0.86, 0.66]})


## A leading line (graphic layer, docs/PROCGEN_ARCHITECTURE.md 8): a thin bone strip along a
## path's open edge, so the line reads in the canyon's shadow.
func _edge_line(x: float, y: float, z0: float, z1: float) -> void:
	if not EDGE_LINES or absf(z0 - z1) < 2.0:
		return
	_id += 1
	_pieces.append({"id": "e%d" % _id, "kind": "line", "pos": _v3a(_wa(Vector3(x, y + 0.012, (z0 + z1) * 0.5))),
		"size": [0.09, 0.02, snappedf(absf(z0 - z1) - 0.4, 0.01)], "rot": [0.0, snappedf(_yaw, 0.001), 0.0]})


func _host(length: float, kind: String) -> void:
	_hosts.append({"d0": snappedf(_dist, 0.01), "d1": snappedf(_dist + length, 0.01), "y": snappedf(_at.y, 0.01), "kind": kind})


# ---- Hosts ------------------------------------------------------------------------------------

## The start: a wide roof, 44 m to build speed and shift up (Still -> Drift -> Rush).
func _start_roof() -> void:
	_at.y = start_y
	_y_lo = start_y
	_line = []
	_mark()
	_box(-7.0, 7.0, STREET, start_y, 10.0, -44.0, -1, 0.9, "mass")
	_building(-7.0, 7.0, 10.0, -44.0, start_y, ["+x", "-x"], [[start_y - 16.0, start_y - 1.6]], 0.9)
	_lip(-7.0, 7.0, 10.0, -44.0, start_y)
	_edge_line(-6.85, start_y, 10.0, -44.0)
	_edge_line(6.85, start_y, 10.0, -44.0)
	_wp(Vector3(0, 0, -14.0))
	_wp(Vector3(0, 0, -30.0))
	_wp(Vector3(0, 0, -43.4))
	_host(54.0, "roof")
	_advance(44.0)
	_last = "roof"
	_last_len = 30.0
	_face = 7.0
	_v = 11.5
	_mark()


## A ledge on a building's face: the slab (w wide) on the face at x = side * w / 2, corbels under
## it, the building behind it rising rise m over the path. band >= 0: a gear ledge (its corbels
## with it, one gear piece on a common face).
func _ledge(length: float, w: float, side: int, band := -1, gear_wall := -1, inset := 0.0) -> void:
	var y := _at.y
	var fx := w * 0.5 + inset  ## the face's offset (inset: set back past the line's half width)
	var ox := w * 0.5  ## the open edge's
	var depth := _rng.randf_range(9.0, 16.0)
	var top := y + _rng.randf_range(6.5, 12.0)  # (6.5 m+: out of a climb and ledge pop's reach)
	var bx0 := fx if side > 0 else -fx - depth
	var bx1 := fx + depth if side > 0 else -fx
	_building(bx0, bx1, 0.0, -length, top, ["-x" if side > 0 else "+x"], [[y + 1.8, top], [y - 16.0, y - 2.2]], -1.0, true)
	_box(-ox if side > 0 else -fx, fx if side > 0 else ox, y - 0.6, y, 0.0, -length, band, 1.0, "ledge")
	if band < 0:
		_lip(-ox if side > 0 else -fx, fx if side > 0 else ox, 0.0, -length, y)
	var k := -1.2
	while k > -length + 0.6:
		var cx0 := fx - (ox + fx) * 0.82 if side > 0 else -fx
		var cx1 := fx if side > 0 else -fx + (ox + fx) * 0.82
		_box(cx0, cx1, y - 1.8, y - 0.6, k + 0.18, k - 0.18, band, 0.9, "corbel")  # (a gear ledge's brackets are its gear's too)
		k -= 3.5
	_filler(-side, 0.0, -length, y)
	if band < 0:
		_edge_line(-float(side) * (ox - 0.15), y, 0.0, -length)
	# warm wall lamps over the ledge (the canyon's in the buildings' shadow: they light the path)
	var lz := -_rng.randf_range(3.0, 8.0)
	while lz > -length + 2.0:
		_wall_lamp(Vector3(float(side) * (fx - 0.12), y + 3.4, lz))
		lz -= _rng.randf_range(14.0, 22.0)
	var f := {} if band < 0 else {"gear": band}
	var pts := [[-minf(4.0, length * 0.4), f, 0.0], [-length + TAKEOFF, f, 0.0]]
	if _hug != 0.0:
		# (off a wall-run: the line keeps to the face till well into the ledge, so you come down
		# on it from the wall, not off its open edge)
		pts[0] = [-minf(12.0, length * 0.55), f, _hug]
		_hug = 0.0
	if gear_wall >= 0:
		# A gear wall across the ledge, standing on it against the face: be in another gear to run
		# through (a Rush wall: shift down to Drift; a Drift wall: be up in Rush).
		var zc := -length * 0.55
		var pass_gear := D if gear_wall == R else R
		_box(-ox if side > 0 else -fx, fx if side > 0 else ox, y, y + 3.4, zc + 0.25, zc - 0.25, gear_wall, 1.0, "gear_wall")
		pts.append([zc + minf(7.0, length * 0.3), {"gear": pass_gear}, 0.0])
		pts.append([zc - 1.5, {"gear": pass_gear}, 0.0])
		_since_gear = 0
	pts.sort_custom(func(a, b): return float(a[0]) > float(b[0]))  # (in running order)
	for q in pts:
		_wp(Vector3(float(q[2]), 0, float(q[0])), q[1])
	_last_len = length
	_host(length, "ledge")
	_advance(length)
	_last = "ledge"
	_side = side
	_face = fx
	if band == D:
		_v = V_DRIFT
	elif gear_wall == R:
		_v = minf(_cruise(), V_DRIFT + length * 0.45 * 0.1)  # (shifted down for the wall, then a short run)
	else:
		_v = minf(_cruise(), _v + length * 0.15)
	_mark()


## A roof: the path on top of a building, w wide. gear_wall >= 0: a gear wall standing across it
## (a Rush wall: shift down to Drift to run through; a Drift wall: be up in Rush).
func _roof(length: float, w: float, gear_wall := -1) -> void:
	var y := _at.y
	_building(-w * 0.5, w * 0.5, 0.0, -length, y, ["+x", "-x"], [[y - 16.0, y - 1.6]])
	_lip(-w * 0.5, w * 0.5, 0.0, -length, y)
	_edge_line(-w * 0.5 + 0.15, y, 0.0, -length)
	_edge_line(w * 0.5 - 0.15, y, 0.0, -length)
	_filler(-1, 0.0, -length, y, w * 0.5)
	_filler(1, 0.0, -length, y, w * 0.5)
	var pts := [[-length * 0.5, {}], [-length + TAKEOFF, {}]]
	if gear_wall >= 0:
		var zc := -length * 0.55
		var pass_gear := D if gear_wall == R else R
		_box(-w * 0.5, w * 0.5, y, y + 3.4, zc + 0.25, zc - 0.25, gear_wall, 1.0, "gear_wall")
		pts = [[zc + minf(7.0, length * 0.3), {"gear": pass_gear}], [zc - 1.5, {"gear": pass_gear}], [-length + TAKEOFF, {}]]
		_since_gear = 0
	for q in pts:
		_wp(Vector3(0, 0, float(q[0])), q[1])
	_host(length, "roof")
	_advance(length)
	_last = "roof"
	_last_len = length
	_face = w * 0.5
	if gear_wall == R:
		_v = minf(_cruise(), V_DRIFT + length * 0.45 * 0.15)
	else:
		_v = minf(_cruise(), _v + length * 0.15)
	_mark()


## A zipper (stage 3 on): a building's face carrying a row of short gear ledges, alternating
## Drift and Rush, a hop between each: every hop is a shift, in the air.
func _zipper() -> void:
	var y := _at.y
	var n := _rng.randi_range(3, 4)
	var w := _rng.randf_range(2.6, 3.0)
	var fx := w * 0.5
	var side := _side if _last == "ledge" else (-1 if _rng.randf() < 0.5 else 1)
	var pads: Array = []
	var total := 0.0
	var m := _margin()
	var g_prev := 3.0
	for k in n:
		var g := 0.0
		if k < n - 1:
			var rr := reach(V_DRIFT, 0.0)
			g = clampf(_rng.randf_range(0.55, 1.0) * (rr * m - TAKEOFF - LAND), 2.5, rr * m - TAKEOFF - LAND)
		# a pad holds the whole hop onto it (at the ~15 m/s you bleed up to on a Drift pad) and a
		# step to take off again: the next shift then comes on the ground's lip, not over the pad
		var land := reach(15.0, 0.0) - TAKEOFF - (g_prev if k > 0 else 3.0)
		var pl := maxf(_rng.randf_range(5.0, 7.0), land + 2.5)
		pads.append([pl, g])
		total += pl + g
		g_prev = g
	var depth := _rng.randf_range(9.0, 14.0)
	var top := y + _rng.randf_range(6.5, 12.0)
	_building(fx if side > 0 else -fx - depth, fx + depth if side > 0 else -fx, 0.0, -total, top,
		["-x" if side > 0 else "+x"], [[y + 1.8, top], [y - 16.0, y - 2.2]], -1.0, true)
	_filler(-side, 0.0, -total, y)
	var z := 0.0
	var gear := D
	var d_start := _dist
	for k in n:
		var pl: float = pads[k][0]
		var g: float = pads[k][1]
		_box(-fx, fx, y - 0.6, y, z, z - pl, gear, 1.0, "ledge")
		var kk := z - 1.0
		while kk > z - pl + 0.5:
			_box(fx - w * 0.82 if side > 0 else -fx, fx if side > 0 else -fx + w * 0.82, y - 1.8, y - 0.6, kk + 0.18, kk - 0.18, gear, 0.9, "corbel")
			kk -= 3.0
		_wp(Vector3(0, 0, z - pl * 0.4), {"gear": gear})
		_hosts.append({"d0": snappedf(d_start - z, 0.01), "d1": snappedf(d_start - z + pl, 0.01), "y": snappedf(y, 0.01), "kind": "gear"})
		if k < n - 1:
			_wp(Vector3(0, 0, z - pl + TAKEOFF), {"gear": gear, "jump": true})
			_gaps.append({"d": snappedf(g, 0.01), "dy": 0.0, "v": V_DRIFT, "need": snappedf(g + TAKEOFF + LAND, 0.01),
				"reach": snappedf(reach(V_DRIFT, 0.0), 0.01), "margin": m, "kind": "zipper", "at": snappedf(d_start - z + pl, 0.1)})
			gear = R if gear == D else D
		else:
			_wp(Vector3(0, 0, z - pl + TAKEOFF), {"gear": gear})
		z -= pl + g
	_advance(total)
	_last = "ledge"
	_side = side
	_face = fx
	_v = V_DRIFT
	_since_gear = 0
	_last_len = float(pads[n - 1][0])
	_mark()


## Towers on the open side of the street, out of reach (at least 9 m off the line and 9 m over the
## path), so the line runs down a canyon and not along one wall in a void.
func _filler(side: int, z0: float, z1: float, y: float, inner := 1.5) -> void:
	if not FILL or absf(z0 - z1) < 6.0 or _rng.randf() < 0.25:
		return
	var off := maxf(inner + 8.0, _rng.randf_range(9.5, 14.0))
	var depth := _rng.randf_range(10.0, 22.0)
	var top := y + _rng.randf_range(9.0, 22.0)
	var x0 := off if side > 0 else -off - depth
	var x1 := off + depth if side > 0 else -off
	# split along the run now and then (buildings, not one wall)
	var len := absf(z0 - z1)
	if len > 22.0 and _rng.randf() < 0.6:
		var cut := z0 - len * _rng.randf_range(0.35, 0.65)
		_building(x0, x1, z0, cut + 1.5, top, ["-x" if side > 0 else "+x"], [[y - 14.0, top]])
		_building(x0, x1, cut - 1.5, z1, y + _rng.randf_range(9.0, 22.0), ["-x" if side > 0 else "+x"], [[y - 14.0, top]])
	else:
		_building(x0, x1, z0, z1, top, ["-x" if side > 0 else "+x"], [[y - 14.0, top]])


## The city round a seam (owner 2026-11-24: seams read as a corridor, "fix the seams first"): lots of
## city buildings either side of it, from 18 m back beside the last chunk to 18 m on beside the next,
## each standing on the street, dressed as a city's (endless_dress.gd, its roof furnished), 6 m off
## the line at least and 1 m clear of every solid of the seam and of both chunks. Their roofs stand
## 4 m+ over the line (walls of the street) or 10 m+ under its lowest host (the city below: under the
## kill height, so nobody lands there and stalls). za > zb (world z: the course runs toward -z).
func _flanks(za: float, zb: float) -> void:
	if not FLANKS or za - zb < 8.0:
		return
	var obst := []
	for b in _boxes_of(_pieces):
		obst.append((b[4] as AABB).grow(2.5))  # (3.5 m alleys beside the seam's own hosts: a runner off the side falls clear, never wedged in a slot)
	if not _prev.is_empty():
		obst.append_array(Chunks.solid_aabbs(_prev, _prev_off, zb - 30.0, za + 30.0))
	if not _next.is_empty():
		obst.append_array(Chunks.solid_aabbs(_next, _next_off, zb - 30.0, za + 30.0))
	# (and both chunks' lines, legs and jumps, 2 m either side: a flank never stands in a chunk's
	# open-air leg beside the seam, where none of its solids are)
	for q in [[_prev, _prev_off], [_next, _next_off]]:
		var c: Dictionary = q[0]
		if c.is_empty():
			continue
		var o: Vector3 = q[1]
		var w: Array = c["wps"]
		for k in range(1, w.size()):
			var a := Vector3(float(w[k - 1][0]), float(w[k - 1][1]), float(w[k - 1][2])) + o
			var b := Vector3(float(w[k][0]), float(w[k][1]), float(w[k][2])) + o
			if maxf(a.z, b.z) < zb - 30.0 or minf(a.z, b.z) > za + 30.0:
				continue
			obst.append(AABB(a, Vector3.ZERO).expand(b).grow(2.0))
	var cx := float(_line[0][0]) if not _line.is_empty() else _at.x
	var y_hi := -INF
	var y_lo := INF
	for q in _line:
		y_hi = maxf(y_hi, float(q[1]))
		y_lo = minf(y_lo, float(q[1]))
	var o0 := _at  # (lots are placed in world terms; _box takes them relative to the frame)
	for side in [-1, 1, -1, 1]:  # (two rows a side: the second stands behind the first)
		var z := za - _rng.randf_range(0.0, 4.0)
		while z - zb > 7.0:
			var ln := minf(_rng.randf_range(10.0, 22.0), z - zb)
			var depth := _rng.randf_range(10.0, 18.0)
			var x_in := _rng.randf_range(6.0, 9.0)
			var ok := false
			# (the solids beside this lot's stretch of z, once; then out from the line till it's clear)
			var near := []
			for a in obst:
				var ab: AABB = a
				if ab.position.z < z + 1.0 and ab.end.z > z - ln - 1.0:
					near.append(ab)
			while x_in < 46.0:
				var x0 := cx + (x_in if side > 0 else -x_in - depth)
				ok = true
				for ab in near:
					if ab.position.x < x0 + depth + 1.0 and ab.end.x > x0 - 1.0:
						ok = false
						break
				if ok:
					break
				x_in += 3.0
			if ok:
				var low := _rng.randf() < 0.4 and y_lo - 10.0 > 4.0
				var top := (y_lo - _rng.randf_range(10.0, 16.0)) if low else (y_hi + _rng.randf_range(4.0, 16.0))
				var wx0 := cx + (x_in if side > 0 else -x_in - depth)
				# (local: the frame is at o0, yaw 0)
				_building(wx0 - o0.x, wx0 + depth - o0.x, z - o0.z, z - ln - o0.z, top, ["+x", "-x", "+z", "-z"],
					[[STREET, top]], -1.0, true)
				obst.append(AABB(Vector3(wx0, STREET, z - ln), Vector3(depth, top - STREET, ln)))
			z -= ln + _rng.randf_range(2.5, 6.0)


# ---- Beats ------------------------------------------------------------------------------------

func _margin() -> float:
	return float(MARGIN[_stage()])


func _cruise() -> float:
	return float(V_CRUISE[_stage()])


func _run_len() -> float:
	# run-ups shrink as the stages climb (decisions come faster)
	var hi := lerpf(30.0, 18.0, _hard())
	var lo := lerpf(16.0, 9.0, _hard())
	return _rng.randf_range(lo, hi)


## A jump gap: dy (m, + up), sized at frac of what the margin allows (never under 2.5 m, nor
## under gmin: past a chunk roof's overhang).
func _jump(dy: float, frac: float, gear := -1, gmin := 0.0) -> void:
	var v := minf(_v, _cruise()) if gear != D else V_DRIFT
	var m := _margin()
	var rr := reach(v, dy)
	var most := rr * m - TAKEOFF - LAND
	var g := clampf(most * frac, maxf(minf(2.5, most), gmin), maxf(most, gmin))
	var f := _takeoff_flags()
	if gear >= 0:
		f["gear"] = gear
	_wp(Vector3(0, 0, TAKEOFF - 0.01), f)  # (the frame sits on the lip: the takeoff point just short of it)
	_lip_lamp(0.0, _at.y, _face * 2.0 if _last == "ledge" else 3.0)
	_gaps.append({"d": snappedf(g, 0.01), "dy": snappedf(dy, 0.01), "v": snappedf(v, 0.01), "need": snappedf(g + TAKEOFF + LAND, 0.01),
		"reach": snappedf(rr, 0.01), "margin": m, "kind": "jump", "at": snappedf(_dist, 0.1)})
	_advance(g, dy)
	_mark()


## A takeoff's flags: a jump, in the gear of what you take off from (off a gear ledge, shifting
## before the jump would drop you through it).
func _takeoff_flags() -> Dictionary:
	var f := {"jump": true}
	if not _wps.is_empty() and (_wps[-1][3] as Dictionary).has("gear"):
		f["gear"] = _wps[-1][3]["gear"]
	return f


## A wall-run: the ledge breaks, the building's face goes on; run the wall to the next ledge, a
## little lower, on the same face.
func _wallrun() -> void:
	var y := _at.y
	var v := minf(_v, _cruise())
	var m := _margin()
	var dy := -_rng.randf_range(0.8, 1.6) if y > 4.0 else -0.3  # (the run rises ~0.8 m: level is fine)
	var jump_most := reach(v, dy) * 0.98
	var wr_most := wallrun_len(v) * m * 0.62
	var lo := jump_most + 1.5
	var g := clampf(lerpf(lo, wr_most, _rng.randf_range(0.2, 1.0)), lo, maxf(lo, wr_most))
	var fx := _face
	var side := _side
	var depth := _rng.randf_range(10.0, 16.0)
	var top := y + _rng.randf_range(6.5, 12.0)
	_building(fx if side > 0 else -fx - depth, fx + depth if side > 0 else -fx, 0.0, -g, top,
		["-x" if side > 0 else "+x"], [[y + 3.2, top], [y - 16.0, y - 3.0]], -1.0, true, ["-x" if side > 0 else "+x"])
	_filler(-side, 0.0, -g, y)
	var wx := float(side) * maxf(fx - 0.5, 0.2)
	_wp(Vector3(0, 0, TAKEOFF - 0.01), _takeoff_flags())
	_wp(Vector3(wx, 1.0, -g * 0.3), {"wall": side})
	_wp(Vector3(wx, 0.8, -g * 0.85), {"wall": side})
	_gaps.append({"d": snappedf(g, 0.01), "dy": snappedf(dy, 0.01), "v": snappedf(v, 0.01), "need": snappedf(g + TAKEOFF + LAND, 0.01),
		"reach": snappedf(wallrun_len(v), 0.01), "margin": m, "kind": "wallrun", "at": snappedf(_dist, 0.1)})
	_advance(g, dy)
	_mark()
	# the landing ledge's building is set back 1.2 m: the wall ends with the gap and you come down
	# onto the ledge under you (a face that ran on kept you on the wall, high over a narrow ledge)
	_hug = float(side) * maxf(fx - 0.6, 0.3)
	_ledge(_rng.randf_range(13.0, 15.0), fx * 2.0, side, -1, -1, 1.2)


## A gear bridge: a catwalk over an alley too wide to jump, resting on the hosts either side,
## solid only in its gear (Rush: be up to speed and shifted; Drift: shift down for it).
func _bridge(band: int) -> void:
	var y := _at.y
	var g := _rng.randf_range(reach(16.0, 0.0) * 1.08, reach(16.0, 0.0) * 1.08 + 5.0)
	var cw := 2.2
	# the run-up: shift on the host before (a waypoint inside it, before its lip's)
	if _wps.is_empty():
		_wp(Vector3(0, 0, 0.3), {"gear": band})  # (the segment starts here: the host's lip is the last one's)
	else:
		var lip: Array = _wps.pop_back()
		_wp(Vector3(0, 0, minf(6.0, _last_len * 0.35)), {"gear": band})
		_wps.append([lip[0], lip[1], lip[2], {"gear": band}])
	_box(-cw * 0.5, cw * 0.5, y - 0.4, y, 0.0, -g, band, 1.0, "catwalk")
	_box(-0.25, 0.25, y - 0.9, y - 0.4, 0.0, -g, band, 1.0, "catwalk")
	_wp(Vector3(0, 0, -g * 0.5), {"gear": band})
	_wp(Vector3(0, 0, -g + 0.5), {"gear": band})
	_host(g, "gear")
	_advance(g)
	_mark()
	_since_gear = 0
	if band == D:
		_v = V_DRIFT
	# the far host: at the same height, a roof or a ledge
	var length := _rng.randf_range(9.0, 12.0)
	if _rng.randf() < 0.4:
		_roof(length, _rng.randf_range(6.0, 12.0))
	else:
		_ledge(length, _rng.randf_range(2.6, 3.6), _side)


# ---- Checks -----------------------------------------------------------------------------------

## A box's world transform and half size, its inverse and its world bounds: [xf, half, piece, inv, aabb].
static func _box_xf(p: Dictionary) -> Array:
	var rd := MapData.v3(p.get("rot", [0, 0, 0]))
	var b := Basis.from_euler(rd * (PI / 180.0))
	var xf := Transform3D(b, MapData.v3(p.get("pos")))
	var h := MapData.v3(p.get("size")) * 0.5
	return [xf, h, p, xf.affine_inverse(), _aabb_of(xf, h)]


static func _boxes_of(pieces: Array) -> Array:
	var out := []
	for p in pieces:
		if String(p.get("kind", "")) == "block":
			out.append(_box_xf(p))
		elif String(p.get("kind", "")) == "cyl":
			var r := float(p.get("radius", 1.0))
			var xf := Transform3D(Basis.IDENTITY, MapData.v3(p.get("pos")))
			var h := Vector3(r * 0.7071, float(p.get("height", 1.0)) * 0.5, r * 0.7071)
			out.append([xf, h, p, xf.affine_inverse(), _aabb_of(xf, h)])
	return out


static func _inside(bx: Array, w: Vector3, grow: Vector3) -> bool:
	var l: Vector3 = (bx[3] as Transform3D) * w
	var h: Vector3 = bx[1] + grow
	return absf(l.x) <= h.x and absf(l.y) <= h.y and absf(l.z) <= h.z


## The segment's static checks: [] when clean, else what's wrong.
##   reach   every jump's need (gap + takeoff + landing) within its margin of the measured reach
##   float   every block that doesn't stand on the street touches another block
##   clear   the runner's body (a 0.3 m column at 0.3, 1.0 and 1.7 m over the path) clear of every
##           common solid of this segment and the last, all along the centre line
func sweep() -> Array:
	var bad := []
	for g in _gaps:
		if String(g["kind"]) == "jump" or String(g["kind"]) == "zipper":
			if float(g["need"]) > float(g["reach"]) * float(g["margin"]) + 0.01:
				bad.append("reach %s" % str(g))
		elif String(g["kind"]) == "wallrun":
			if float(g["d"]) > float(g["reach"]) * 0.7:
				bad.append("wallrun %s" % str(g))
	# the bot's line runs forward: no waypoint behind the one before it
	for i in range(2, _wps.size()):
		var a := Vector2(_wps[i - 2][0], _wps[i - 2][2])
		var b := Vector2(_wps[i - 1][0], _wps[i - 1][2])
		var c := Vector2(_wps[i][0], _wps[i][2])
		if (b - a).length() > 0.3 and (c - b).length() > 0.3 and (b - a).dot(c - b) < 0.0:
			bad.append("waypoint %d turns back %s" % [i, str(_wps[i])])
	var boxes := _boxes_of(_pieces)
	for b in boxes:
		var p: Dictionary = b[2]
		if String(p.get("role", "")) == "mass":
			var bottom := float((p["pos"] as Array)[1]) - float(b[1].y)
			if absf(bottom - STREET) > 0.05:
				bad.append("mass off the street %s" % p["id"])
			continue
		var held := false
		var aabb: AABB = (b[4] as AABB).grow(0.06)
		for o in boxes:
			if o != b and aabb.intersects(o[4]):
				held = true
				break
		if not held:
			bad.append("floats %s" % p["id"])
	var solids := (boxes + _prev_boxes + _next_boxes).filter(func(b): return int((b[2] as Dictionary).get("band", -1)) < 0)
	for i in range(1, _line.size()):
		var a := Vector3(_line[i - 1][0], _line[i - 1][1], _line[i - 1][2])
		var c := Vector3(_line[i][0], _line[i][1], _line[i][2])
		var leg := AABB(a, Vector3.ZERO).expand(c).grow(0.4)
		leg.size.y += 1.8
		var near := solids.filter(func(b): return leg.intersects(b[4]))
		if ARC_CHECK and i == _line.size() - 1 and not _next_boxes.is_empty():
			var hit := arc_hit(a, c, _next_boxes)
			if hit != "":
				bad.append(hit)
		if near.is_empty():
			continue
		var n := maxi(1, int(a.distance_to(c)))
		for k in n + 1:
			var q := a.lerp(c, float(k) / float(n))
			for hgt in [0.3, 1.0, 1.7]:
				var pt: Vector3 = q + Vector3.UP * float(hgt)
				for b in near:
					if _inside(b, pt, Vector3(0.3, 0.0, 0.3)):
						bad.append("blocks the line at %s: %s" % [str(pt.snapped(Vector3.ONE * 0.1)), (b[2] as Dictionary)["id"]])
						break
	return bad


## The jump onto the next chunk, flown as a runner flies it (FLIGHT_DY: a running jump's height every
## 25 ms, the envelope's measured flight, the same at every speed; it goes on past the landing edge till
## it's down to the landing's height), taken TAKEOFF short of the lip at any speed Rush allows (12.5-16
## m/s: the jump on is taken in Rush), its body (0.3 to 2.0 m up, 0.3 m round) against the next
## chunk's solids (common and Rush). "" when clear, else what it hits. (Seed 99991 at 2,811 m: a 4 m drop
## onto 9548_26 flew into the upper storey 6 m over its landing roof and mantled up on top of it.)
static func arc_hit(from: Vector3, to: Vector3, boxes: Array) -> String:
	var dir := Vector3(to.x - from.x, 0.0, to.z - from.z)
	if dir.length() < 0.1:
		return ""
	dir = dir.normalized()
	var start := from - dir * TAKEOFF
	var land_dy := to.y - from.y
	var far := 16.0 * 0.025 * FLIGHT_DY.size()
	var span := AABB(start, Vector3.ZERO).expand(start + dir * far).grow(0.5)
	span.position.y = minf(from.y, to.y) - 0.5
	span.size.y = absf(from.y - to.y) + 4.0
	var near := boxes.filter(func(bx): return int((bx[2] as Dictionary).get("band", -1)) in [-1, R] and span.intersects(bx[4]))
	if near.is_empty():
		return ""
	for v in [V_DRIFT, 14.0, 16.0]:
		for k in FLIGHT_DY.size():
			var dyk: float = FLIGHT_DY[k]
			if dyk < land_dy - 0.1:
				break
			var q: Vector3 = start + dir * (float(v) * 0.025 * float(k + 1)) + Vector3.UP * dyk
			for bx in near:
				for hgt in [0.3, 1.0, 1.7]:
					if _inside(bx, q + Vector3.UP * float(hgt), Vector3(0.3, 0.0, 0.3)):
						return "the jump on hits %s at %s (%.1f m/s)" % [(bx[2] as Dictionary)["id"], str(q.snapped(Vector3.ONE * 0.1)), v]
	return ""


static func _aabb_of(xf: Transform3D, h: Vector3) -> AABB:
	var out := AABB(xf.origin, Vector3.ZERO)
	for sx in [-1.0, 1.0]:
		for sy in [-1.0, 1.0]:
			for sz in [-1.0, 1.0]:
				out = out.expand(xf * Vector3(h.x * sx, h.y * sy, h.z * sz))
	return out
