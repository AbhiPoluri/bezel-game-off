class_name Tour
extends RefCounted
## A scripted run of the test level used by the smoke and replay tests. Pure function of
## the player's state, so its inputs are reproducible: run forward, slide the first ramp,
## shift up for the Drift bridge, keep sliding across, wander the island looking around.

static func input(p: Player, i: int) -> PlayerInput:
	var z := p.global_position.z
	var inp := PlayerInput.make(0, 1)
	if z < -38.0:
		inp.crouch = true
	if Dims.dim() == 0 and p.hspeed >= Tuning.band_min(1) + 0.1 and z < -60.0:
		inp.shift = 1 if i % 2 == 0 else 0
	if z < -108.0:
		# On the island: stand up, turn a bit, hop.
		inp.crouch = false
		inp.look_yaw = 40 if (i / 90) % 2 == 0 else -40
		inp.jump = (i % 50) < 3
	if i % 7 == 0:
		inp.look_pitch = 5 if (i / 120) % 2 == 0 else -5
	return inp
