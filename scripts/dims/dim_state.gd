class_name DimState
extends RefCounted
## The dimension rules as a pure state machine. No nodes, no physics, so it can be unit-tested
## and hashed. The player calls step() once per physics tick.
##
## Rules (numbers in data/tuning.json):
## - Shifting UP into notch n needs speed >= band[n].min.
## - Shifting DOWN into notch n needs speed <= band[n].max, unless free_down (rule A, owner
##   2026-11-14, docs/SHIFT_REVIEW.md): then down is always allowed. With down_clamp (owner
##   2026-11-15) the player is slowed to the lower band's max as you shift (player.gd), so a
##   downshift always costs whatever speed you had over that band.
## - Going faster than your band's max "bleeds" the next dimension in. bleed = 0..1 over
##   bleed_range m/s. With forced_up, holding bleed at 1 for force_time forces you up a notch;
##   without it (rule A), bleed is a prompt: shift yourself for the perfect-shift kick.
## - Dropping below your band's min for collapse_time drops you down a notch.
## - Bands overlap, which gives hysteresis so the notch can't flap at an edge.

enum Event { NONE, MANUAL_UP, MANUAL_DOWN, FORCED_UP, COLLAPSE, REFUSED }

var dim: int = 0
var free_down := Tuning.flag("free_down")
var forced_up := Tuning.flag("forced_up", true)
var bleed: float = 0.0
var force_timer: float = 0.0
var collapse_timer: float = 0.0
## Testing hook: when set, plants a known rule bug so the oracles can prove they catch it.
var plant: String = ""


func reset(to_dim: int = 0) -> void:
	dim = to_dim
	bleed = 0.0
	force_timer = 0.0
	collapse_timer = 0.0


func can_enter(target: int, speed: float) -> bool:
	if plant == "shift_anywhere":
		return target >= 0 and target < Tuning.dim_count()
	if target < 0 or target >= Tuning.dim_count() or target == dim:
		return false
	if target > dim:
		return speed >= Tuning.band_min(target)
	return free_down or speed <= Tuning.band_max(target)


## request: +1 = player clicked the bezel up, -1 = down, 0 = no request.
## blocked: Callable(target_dim) -> bool, true if the body would be inside that dimension's
## geometry (a manual shift there is refused; a forced shift there crushes the player).
## Returns [Event, previous_dim].
func step(speed: float, request: int, dt: float) -> Array:
	var prev := dim
	var n := Tuning.dim_count()

	# Manual shift.
	if request != 0:
		var target := dim + request
		if can_enter(target, speed):
			dim = target
			_clear_timers()
			return [Event.MANUAL_UP if request > 0 else Event.MANUAL_DOWN, prev]
		return [Event.REFUSED, prev]

	# Bleed toward the next dimension when over this band's max.
	if dim < n - 1:
		bleed = clampf((speed - Tuning.band_max(dim)) / Tuning.num("bleed_range"), 0.0, 1.0)
	else:
		bleed = 0.0
	if bleed >= 1.0 and forced_up:
		force_timer += dt
		if force_timer >= Tuning.num("force_time"):
			dim += 1
			_clear_timers()
			return [Event.FORCED_UP, prev]
	else:
		force_timer = 0.0

	# Collapse when under this band's min.
	if dim > 0 and speed < Tuning.band_min(dim):
		collapse_timer += dt
		if collapse_timer >= Tuning.num("collapse_time"):
			dim -= 1
			_clear_timers()
			return [Event.COLLAPSE, prev]
	else:
		collapse_timer = 0.0

	return [Event.NONE, prev]


func _clear_timers() -> void:
	bleed = 0.0
	force_timer = 0.0
	collapse_timer = 0.0


func hash_parts() -> PackedInt64Array:
	return PackedInt64Array([dim, hash([bleed, force_timer, collapse_timer])])
