class_name RunStats
extends RefCounted
## One run's numbers for the pause menu and the results screen (v2 mockups: qa/out/ui_mockup_v2/).
## Ranks are the v2 ranks (Ranks.png). The live rank (HUD corner) reads the style meter, and the
## grade on the results screen is that same meter averaged over the run, against your time
## (owner: "it should tie into the grade u get").
##
## Style (a score only; the runner's physics flow is untouched): moving flat out keeps it, landed
## moves, flings, air shifts and Redline add to it, and each repeat of a move is worth less until
## you do something else (freshness). Stalling, bonks and dropping a gear take it away.

const RANKS := [
	["D", "Dragging"], ["C", "Cruising"], ["B", "Breakneck"],
	["A", "Accelerant"], ["S", "Supersonic"], ["X", "Overclocked"],
]
const RANK_LINES := ["Moving, barely.", "Holding run speed.", "Flow building.",
	"Past run speed, chaining.", "Full flow, no stalls.", "Supersonic through a manual shift."]
const LIVE_EDGES := [0.2, 0.4, 0.6, 0.85]   ## current flow
const RUN_EDGES := [0.15, 0.3, 0.45, 0.6]   ## average flow over the run
const STYLE_RUN_EDGES := [0.15, 0.3, 0.45, 0.6]  ## average style over the run (no style par)
## Against the city's style par (owner: fix the grade's fairness; some cities gave the bot a C at
## par): your average style over the route bot's on its fastest line. Matching the bot is S.
const STYLE_REL_EDGES := [0.4, 0.6, 0.8, 0.95]
const STYLE_PAR_MIN := 0.2  ## a floor: a city with almost no style chances (8333: 0.035) doesn't hand out S
const STYLE_REF := 0.6  ## the style par the live edges were tuned at
var style_par := 0.0  ## the bot's mean style on this city's fastest line (routes.json "style_par"); 0: none
const BESTS := "user://bests.json"

var ticks := 0
var band_ticks := [0, 0, 0, 0]
var flow_sum := 0.0
var peak_speed := 0.0
var peak_flow := 0.0
var moves := 0
var bonks := 0
var manual_shifts := 0
var _last_manual := -100000  ## tick of the last manual shift
## The speed trace for the results screen: one sample every SAMPLE ticks, with the band.
const SAMPLE := 15
var trace := PackedFloat32Array()
var trace_dim := PackedByteArray()
var cp_ticks: Array = []     ## run tick of each checkpoint, in order
var bonk_ticks: Array = []
var move_names := {}         ## move name -> count
var style := 0.0             ## 0..1, the live style meter
var style_sum := 0.0
var style_names := {}        ## move name -> style it earned this run
var style_counts := {}       ## move name -> times it scored (style events too: fling, gear landing)
var _fresh := {}             ## move name -> freshness 0..1 (a repeat is worth less)
var _air_shift := -100000    ## tick of the last manual shift made in the air
var dims_used := {}          ## gear -> true once you've run in it

const STYLE_HZ := 120.0
const STYLE_MOVE := 0.11      ## style one fresh move adds
const STYLE_FRESH_HIT := 0.4  ## freshness a move loses each time you land it
const STYLE_FRESH_MIN := 0.2
const STYLE_FRESH_BACK := 0.12  ## freshness every other move gets back when you land a different one
const STYLE_FRESH_RATE := 0.08  ## freshness per second every move gets back on its own
const STYLE_HOLD := 0.035     ## style per second at full flow (flat out holds the meter up)
const STYLE_EDGE := 0.05      ## extra per second riding the top of your gear
const STYLE_DRAIN := 0.09     ## style per second lost when not at full flow
const STYLE_STALL := 0.9      ## style per second lost when crawling or stopped
## Moves worth more or less than a plain landed move.
const STYLE_WORTH := {"fling": 1.6, "air shift": 1.3, "redline": 1.8, "gear landing": 1.4,
	"perfect landing": 0.35, "perfect shift": 0.6, "shift cancel": 0.5, "shift": 0.35}


func reset() -> void:
	ticks = 0
	band_ticks = [0, 0, 0, 0]
	flow_sum = 0.0
	peak_speed = 0.0
	peak_flow = 0.0
	moves = 0
	bonks = 0
	manual_shifts = 0
	_last_manual = -100000
	trace = PackedFloat32Array()
	trace_dim = PackedByteArray()
	cp_ticks = []
	bonk_ticks = []
	move_names = {}
	style = 0.0
	style_sum = 0.0
	style_names = {}
	style_counts = {}
	_fresh = {}
	_air_shift = -100000
	dims_used = {}


func on_move(n: String) -> void:
	moves += 1
	move_names[n] = int(move_names.get(n, 0)) + 1
	add_style(n)


## A move's style: its worth times its freshness; landing it uses some freshness up, and every
## other move gets some back. Returns what it earned (the HUD shows it).
func add_style(n: String) -> float:
	var k := String(n).split(" + ")[0] if " + " in n else n
	var f := float(_fresh.get(k, 1.0))
	var got := STYLE_MOVE * float(STYLE_WORTH.get(k, 1.0)) * f
	style = minf(style + got, 1.0)
	style_names[k] = float(style_names.get(k, 0.0)) + got
	style_counts[k] = int(style_counts.get(k, 0)) + 1
	for o in _fresh:
		if o != k:
			_fresh[o] = minf(float(_fresh[o]) + STYLE_FRESH_BACK, 1.0)
	_fresh[k] = maxf(f - STYLE_FRESH_HIT, STYLE_FRESH_MIN)
	return got


func freshness(n: String) -> float:
	return float(_fresh.get(n, 1.0))


func on_bonk() -> void:
	bonks += 1
	bonk_ticks.append(ticks)
	style *= 0.5


## Dropped a gear (the band collapsed under you).
func on_collapse() -> void:
	style = maxf(style - 0.2, 0.0)


func on_checkpoint() -> void:
	cp_ticks.append(ticks)


## "wall run ×7, phase pop ×3": the two moves you landed most.
func top_moves(n := 2) -> String:
	var names := move_names.keys()
	names.sort_custom(func(a, b): return move_names[a] > move_names[b])
	var out := []
	for k in names.slice(0, n):
		out.append("%s ×%d" % [String(k).to_lower(), move_names[k]])
	return ", ".join(out)


func tick(p: Player) -> void:
	ticks += 1
	band_ticks[clampi(Dims.dim(), 0, 3)] += 1
	dims_used[clampi(Dims.dim(), 0, 3)] = true
	flow_sum += p.flow
	var dt := 1.0 / STYLE_HZ
	for o in _fresh:
		_fresh[o] = minf(float(_fresh[o]) + STYLE_FRESH_RATE * dt, 1.0)
	var base := p.max_speed_u * Player.UNIT
	if p.hspeed < base * 0.6:
		style = maxf(style - STYLE_STALL * dt, 0.0)
	elif p.flow >= 0.95:
		style = minf(style + STYLE_HOLD * dt, 1.0)
		if p.hspeed > Tuning.band_max(Dims.dim()) - 1.5:
			style = minf(style + STYLE_EDGE * dt, 1.0)
	else:
		style = maxf(style - STYLE_DRAIN * dt, 0.0)
	style_sum += style
	peak_speed = maxf(peak_speed, p.hspeed)
	peak_flow = maxf(peak_flow, p.flow)
	if ticks % SAMPLE == 0:
		trace.append(p.hspeed)
		trace_dim.append(clampi(Dims.dim(), 0, 3))


func on_manual_shift(airborne := false) -> void:
	manual_shifts += 1
	_last_manual = ticks
	if airborne:
		_air_shift = ticks


## A landing within a second of a shift made in the air: you shifted onto it.
func air_shift_landed() -> bool:
	var hit := ticks - _air_shift < 120
	_air_shift = -100000
	return hit


func mean_style() -> float:
	return style_sum / maxf(ticks, 1)


func mean_flow() -> float:
	return flow_sum / maxf(ticks, 1)


static func _index(v: float, edges: Array) -> int:
	var i := 0
	while i < edges.size() and v >= edges[i]:
		i += 1
	return i


## Live rank, from the style meter: S becomes X for 3 s after a manual shift.
func live_rank(_flow := 0.0) -> int:
	# (scaled by the city's style par, so the corner agrees with the grade: a run as stylish as
	# the bot's reads the same on every city)
	var eff := style * (STYLE_REF / maxf(style_par, STYLE_PAR_MIN)) if style_par > 0.0 else style
	var i := _index(eff, LIVE_EDGES)
	return 5 if i == 4 and ticks - _last_manual < 360 else i


## The run's style rank: the meter averaged over the run.
func style_rank() -> int:
	if style_par > 0.0:
		return _index(mean_style() / maxf(style_par, STYLE_PAR_MIN), STYLE_REL_EDGES)
	return _index(mean_style(), STYLE_RUN_EDGES)


## The run's time rank against the map's par (the route bot's fastest line): -1 with no par.
static func time_rank(run_ticks: int, par_s: float) -> int:
	if par_s <= 0.0:
		return -1
	var r := (run_ticks / 120.0) / par_s
	# (S within 2% of par: the bot's own run drifts a few ticks from the time it set)
	return 4 if r <= 1.02 else 3 if r <= 1.1 else 2 if r <= 1.25 else 1 if r <= 1.45 else 0


## The grade: the lower of style and time, a step up when the other is two or more above it
## (never past S). X ("Overclocked") is S on both, under par, no bonks, every gear the route has.
func run_rank(run_ticks := 0, par_s := 0.0, gears := 0) -> int:
	var sr := style_rank()
	var tr := time_rank(run_ticks, par_s)
	if tr < 0:
		return sr
	var lo := mini(sr, tr)
	var g := mini(lo + (1 if maxi(sr, tr) - lo >= 2 else 0), 4)
	if sr == 4 and tr == 4 and bonks == 0 and (gears <= 0 or dims_used.size() >= gears):
		return 5
	return g


## "fling +0.18": the moves that earned the most style.
func top_style(n := 3) -> Array:
	var names := style_names.keys().filter(func(k): return k != "shift")
	names.sort_custom(func(a, b): return style_names[a] > style_names[b])
	return names.slice(0, n)


## Share of the run spent in each band, 0..1.
func band_share() -> Array:
	var out := []
	for t in band_ticks:
		out.append(float(t) / maxf(ticks, 1))
	return out


static func load_bests() -> Dictionary:
	if not FileAccess.file_exists(BESTS):
		return {}
	var d = JSON.parse_string(FileAccess.get_file_as_string(BESTS))
	return d if d is Dictionary else {}


static func best_for(level_path: String) -> int:
	return int(load_bests().get(level_path, {}).get("ticks", 0))


static func best_splits_for(level_path: String) -> Array:
	return load_bests().get(level_path, {}).get("splits", [])


static func best_rank_for(level_path: String) -> int:
	return int(load_bests().get(level_path, {}).get("rank", -1))


## Saves if better; returns the previous best in ticks (0 if none).
static func submit(level_path: String, run_ticks: int, rank: int, splits: Array = [], extra := {}) -> int:
	var all := load_bests()
	var prev: Dictionary = all.get(level_path, {})
	var old := int(prev.get("ticks", 0))
	var new_entry := prev.duplicate()
	if old == 0 or run_ticks < old:
		new_entry["ticks"] = run_ticks
		new_entry["splits"] = splits
		new_entry.merge(extra, true)
	new_entry["rank"] = maxi(int(prev.get("rank", -1)), rank)
	all[level_path] = new_entry
	var f := FileAccess.open(BESTS, FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify(all))
	return old


static func fmt(t: int) -> String:
	var s := t / 120.0
	return "%d:%05.2f" % [int(s) / 60, fmod(s, 60.0)]
