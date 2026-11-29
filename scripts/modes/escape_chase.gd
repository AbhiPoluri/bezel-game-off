extends RefCounted
## Escape's chaser, the logic only (scripts/modes/escape.gd runs it in a level; tests/escape_test.gd and
## tests/escape_sweep.gd drive it directly). Owner 2026-11-24, approved: "something chases you through a
## city, like a rolling wall of glitch that speeds up every time you shift. Make it to the end or get caught."
##
## It follows YOUR route: the runner's own trail (a breadcrumb line laid as you run), so every climb,
## detour and wrong turn you take, it takes too. The gap is measured along that trail. No line ships with
## the cities (the route bot's waypoints live in tests/, which the export leaves out), and the trail
## works on any place.
##
##   wake      it wakes WAKE s after your clock starts, LEAD m behind the start (the head start)
##   pace      it rolls at `base` m/s, plus `notch` m/s for every shift you make (manual up or down;
##             a collapse isn't yours and doesn't count), up to `top`
##   leash     it's never more than LEASH m behind along the trail (it keeps up: the gap means something
##             all the way to the end)
##   caught    the gap is under CATCH m (or it touches you, if you double back into it)
##   escaped   you crossed the line first: the gap then is how far ahead you were

const WAKE := 4.0  ## s after the clock starts
const LEAD := 6.0  ## m behind the start it wakes
const CATCH := 2.0  ## m along the trail
const TOUCH := 2.0  ## m in the world (doubling back into it)...
const TOUCH_GAP := 50.0  ## ...only within this far along the trail (long routes switch back past their own
                         ## trail: 80 m behind you along it, it can pass within 2 m of you, and that's no catch)
const LEASH := 100.0  ## m: the farthest it falls behind
const STEP := 0.75  ## m between trail points
const DT := 1.0 / 120.0

## Pace, tuned on the route bot (tests/escape_sweep.gd; docs/DECISIONS.md 2026-11-24 Escape).
var base := 9.5  ## m/s at no shifts
var notch := 0.5  ## m/s added per shift
var top := 12.5  ## m/s, the most it ever rolls (under Drift's top: hold Drift speeds and you pull away)
var can_catch := true  ## (off: a trail and clock only; the sweep's record of a run)

enum S { WAITING, ROLLING, CAUGHT, ESCAPED }
var state := S.WAITING
var t := 0.0  ## s since the clock started
var shifts := 0
var wall_d := 0.0  ## its distance along the trail
var you_d := 0.0  ## yours
var closest := INF  ## the least gap since it woke
var gap_end := 0.0  ## the gap when it ended (escaped: how far ahead)
var pts := PackedVector3Array()  ## the trail
var arc := PackedFloat32Array()  ## the trail's length up to each point
var bumped := 0.0  ## s since the last shift (the HUD's moment)


## A new run from `start`; `back` points behind it (where it wakes: LEAD m that way).
func reset(start: Vector3, back := Vector3.ZERO) -> void:
	state = S.WAITING
	t = 0.0
	shifts = 0
	wall_d = 0.0
	you_d = 0.0
	closest = INF
	gap_end = 0.0
	bumped = 99.0
	if back.length() > 0.01:
		pts = PackedVector3Array([start + back.normalized() * LEAD, start])
		arc = PackedFloat32Array([0.0, LEAD])
	else:
		pts = PackedVector3Array([start])
		arc = PackedFloat32Array([0.0])
	you_d = arc[arc.size() - 1]


func speed() -> float:
	return minf(base + notch * shifts, top)


func gap() -> float:
	return you_d - wall_d


func over() -> bool:
	return state == S.CAUGHT or state == S.ESCAPED


## A manual shift (while the clock runs): it rolls a notch faster. Returns the new pace.
func on_shift() -> float:
	if over():
		return speed()
	shifts += 1
	bumped = 0.0
	return speed()


## One tick: the runner is at `pos`, the clock is running (`timing`). Returns the state.
func step(pos: Vector3, timing: bool, dt := DT) -> int:
	if over():
		return state
	_lay(pos)
	if not timing:
		return state
	t += dt
	bumped += dt
	if state == S.WAITING:
		if t < WAKE:
			return state
		state = S.ROLLING
	wall_d = maxf(wall_d + speed() * dt, you_d - LEASH)
	var g := gap()
	closest = minf(closest, g)
	if can_catch and (g <= CATCH or (wall_d > 0.0 and g < TOUCH_GAP and pos.distance_to(wall_pos()) <= TOUCH)):
		state = S.CAUGHT
		gap_end = maxf(g, 0.0)
		closest = 0.0
	return state


## The runner crossed the line.
func finish() -> void:
	if over():
		return
	state = S.ESCAPED
	gap_end = gap()
	closest = minf(closest, gap_end)


## Lay the trail: a point every STEP m; you_d is the trail's length to the runner.
func _lay(pos: Vector3) -> void:
	var n := pts.size()
	var last := pts[n - 1]
	var d := last.distance_to(pos)
	if d >= STEP:
		pts.append(pos)
		arc.append(arc[n - 1] + d)
		you_d = arc[n]
	else:
		you_d = arc[n - 1] + d


## Where it is in the world: its point on the trail.
func wall_pos() -> Vector3:
	return at(wall_d)


## The trail's point `d` m along (clamped to its ends; before the start: the start).
func at(d: float) -> Vector3:
	var n := pts.size()
	if n == 1 or d <= 0.0:
		return pts[0]
	if d >= arc[n - 1]:
		return pts[n - 1]
	# (binary search: the trail grows to thousands of points)
	var lo := 0
	var hi := n - 1
	while hi - lo > 1:
		var mid := (lo + hi) >> 1
		if arc[mid] <= d:
			lo = mid
		else:
			hi = mid
	var seg := arc[hi] - arc[lo]
	return pts[lo].lerp(pts[hi], (d - arc[lo]) / seg if seg > 0.0 else 0.0)


## The trail's direction at `d` (where it's heading), flat.
func heading(d: float) -> Vector3:
	var a := at(d - 2.0)
	var b := at(d + 2.0)
	var v := Vector3(b.x - a.x, 0.0, b.z - a.z)
	return v.normalized() if v.length() > 0.05 else Vector3.FORWARD
