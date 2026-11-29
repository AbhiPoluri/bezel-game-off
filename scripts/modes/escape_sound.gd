extends RefCounted
## Escape's sounds, synthesised here when first asked for (no files: nothing to import, original):
##   roll   the wall's loop: a low detuned roll, a crackle of bit-crushed noise, now and then a falling
##          digital chirp (the city coming apart). Positional, on the wall.
##   notch  a shift's cost: a quick stutter that drops in pitch, under your feet.
##   caught the wall goes over you: a crunch that falls away.

const RATE := 22050

static var _roll: AudioStreamWAV
static var _notch: AudioStreamWAV
static var _caught: AudioStreamWAV


static func roll() -> AudioStreamWAV:
	if _roll == null:
		_roll = _make(_roll_samples(), true)
	return _roll


static func notch() -> AudioStreamWAV:
	if _notch == null:
		_notch = _make(_notch_samples(), false)
	return _notch


static func caught() -> AudioStreamWAV:
	if _caught == null:
		_caught = _make(_caught_samples(), false)
	return _caught


static func _make(s: PackedFloat32Array, loop: bool) -> AudioStreamWAV:
	var b := PackedByteArray()
	b.resize(s.size() * 2)
	for i in s.size():
		b.encode_s16(i * 2, int(clampf(s[i], -1.0, 1.0) * 32000.0))
	var w := AudioStreamWAV.new()
	w.format = AudioStreamWAV.FORMAT_16_BITS
	w.mix_rate = RATE
	w.stereo = false
	w.data = b
	if loop:
		w.loop_mode = AudioStreamWAV.LOOP_FORWARD
		w.loop_begin = 0
		w.loop_end = s.size()
	return w


## 4 s loop (whole periods of every tone, so the seam is clean).
static func _roll_samples() -> PackedFloat32Array:
	var n := RATE * 4
	var out := PackedFloat32Array()
	out.resize(n)
	var rng := RandomNumberGenerator.new()
	rng.seed = 24
	var held := 0.0
	var lp := 0.0
	for i in n:
		var t := float(i) / RATE
		# the roll: saws at 41 and 41.5 Hz (a slow beat), low-passed
		var saw := fmod(t * 41.0, 1.0) * 2.0 - 1.0 + fmod(t * 41.5, 1.0) * 2.0 - 1.0
		lp += (saw * 0.5 - lp) * 0.06
		var v := lp * 0.55
		# crackle: noise held for a few samples (bit-crushed), gated in bursts
		if i % 9 == 0:
			held = rng.randf_range(-1.0, 1.0)
		var gate := 1.0 if sin(t * TAU * 3.0) * sin(t * TAU * 0.75 + 1.0) > 0.35 else 0.0
		v += held * 0.16 * gate
		# chirps: every half second a short square that falls in pitch
		var ct := fmod(t, 0.5)
		if ct < 0.07 and int(t * 2.0) % 3 != 1:
			var f := 1400.0 - ct * 14000.0
			v += (1.0 if fmod(t * f, 1.0) < 0.5 else -1.0) * 0.07 * (1.0 - ct / 0.07)
		out[i] = v
	return out


static func _notch_samples() -> PackedFloat32Array:
	var n := int(RATE * 0.38)
	var out := PackedFloat32Array()
	out.resize(n)
	for i in n:
		var t := float(i) / RATE
		var step := int(t / 0.045)  # (stutter: on and off)
		var on := 1.0 if step % 2 == 0 else 0.35
		var f := 520.0 * pow(0.62, step)
		var sq := 1.0 if fmod(t * f, 1.0) < 0.5 else -1.0
		out[i] = sq * 0.32 * on * (1.0 - t / 0.38)
	return out


static func _caught_samples() -> PackedFloat32Array:
	var n := int(RATE * 1.1)
	var out := PackedFloat32Array()
	out.resize(n)
	var rng := RandomNumberGenerator.new()
	rng.seed = 11
	var held := 0.0
	var lp := 0.0
	for i in n:
		var t := float(i) / RATE
		var hold := 4 + int(t * 40.0)  # (the crush gets coarser as it falls away)
		if i % hold == 0:
			held = rng.randf_range(-1.0, 1.0)
		var f := 90.0 * (1.0 - t * 0.6)
		var saw := fmod(t * f, 1.0) * 2.0 - 1.0
		lp += (saw - lp) * 0.1
		out[i] = (held * 0.5 + lp * 0.6) * pow(1.0 - t / 1.1, 1.5)
	return out
