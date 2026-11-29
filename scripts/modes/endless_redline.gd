extends Node
## Redline or bust (owner 2026-11-24: "stay above a speed or your run ends, a meter that drains
## whenever you slow down"). An Endless option.
##
## The meter is 0..1 and starts full. Under the line speed it drains (faster the slower you are);
## at or over it, it fills back. It doesn't drain:
##   - for START_GRACE s after the run's clock starts (a standing start isn't a fault),
##   - for LAND_GRACE s after a landing, MANTLE_GRACE s after a mantle, CLIMB_GRACE s after a wall climb starts (the
##     moves that cost speed by their nature; the line is about keeping it between them). Endless v2
##     runs city chunks, and their lines climb walls: a climb stops you, the mantle and the run-up
##     after it are what CLIMB_GRACE covers (only for a climb taken at speed).
## Empty: the run ends (endless.gd).
##
## The line speed rises with the stages (LINE), as the course does. Numbers tuned with the route bot
## on the Endless course (tests/endless_run_test.gd): the ace's speed sits over the line except
## for short dips (shifting down into Drift clamps you to 12.5 m/s, a bonk halves your flow), and a
## runner who stops dead busts in 1.8 s, one who jogs at 9 m/s in 3.3 s, one at 11 m/s in 3.7 s
## (measured from the moment they slow; the landing graces stretch it a little).

const LINE := [11.5, 12.0, 12.0, 12.2, 12.2]  ## m/s, by stage (endless_gen.gd STAGE_AT); under Drift's 12.5 top, so a downshift into Drift (the course asks for them) never drains
const START_GRACE := 3.0
const LAND_GRACE := 0.6
const MANTLE_GRACE := 1.0
const CLIMB_GRACE := 2.2
const DRAIN_BASE := 0.3  ## per s, just under the line (3.3 s from full)
const DRAIN_STOP := 1.6  ## s from full to empty standing still
const FILL := 0.45  ## per s at or over the line

const Gen := preload("res://scripts/modes/endless_gen.gd")

var level: Level
var endless: Node  ## (endless.gd: its best distance picks the stage's line)
var value := 1.0
var grace := 0.0  ## s of no draining left
var draining := false  ## (the HUD: under the line right now and no grace)
var line := 11.5
var _started := false
var _was := 0.0  ## the speed a moment ago (a climb stops you before it starts)


func _ready() -> void:
	var p := level.player
	p.ticked.connect(_on_tick)
	p.landed.connect(func(_i): grace = maxf(grace, LAND_GRACE))
	# (only a climb taken at speed: someone already under the line doesn't earn a grace from one)
	p.wall_started.connect(func(side): if side == 0 and _was >= line - 1.0: grace = maxf(grace, CLIMB_GRACE))
	p.mantle_started.connect(func(_v, _h): grace = maxf(grace, MANTLE_GRACE))
	reset()


func reset() -> void:
	value = 1.0
	grace = 0.0
	draining = false
	_started = false


func empty() -> bool:
	return value <= 0.0


## The drain rate (per s) at speed v under line l: DRAIN_BASE just under it, rising to empty the
## meter in DRAIN_STOP s at a standstill.
static func drain_rate(v: float, l: float) -> float:
	var deficit := clampf(2.0 * (l - v) / l, 0.0, 1.0)  # (full rate from half the line down)
	return lerpf(DRAIN_BASE, 1.0 / DRAIN_STOP, deficit)


func _on_tick(p: Player) -> void:
	var dt := 1.0 / float(Engine.physics_ticks_per_second)
	_was = lerpf(_was, p.hspeed, minf(1.0, dt * 4.0))  # (about the last quarter second)
	line = float(LINE[Gen.stage_at(float(endless.get("best_d")) if endless else 0.0)])
	if not level.running or level.run_ticks <= 0:
		draining = false
		return
	if not _started:
		_started = true
		grace = START_GRACE
	if grace > 0.0:
		grace -= dt
		draining = false
		if p.hspeed >= line:
			value = minf(1.0, value + FILL * dt)
		return
	if p.hspeed >= line:
		value = minf(1.0, value + FILL * dt)
		draining = false
	else:
		value = maxf(0.0, value - drain_rate(p.hspeed, line) * dt)
		draining = true

