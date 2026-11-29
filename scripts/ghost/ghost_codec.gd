class_name GhostCodec
extends RefCounted
## A ghost: where the runner was every STEP physics ticks of the run clock (level.run_ticks; 6 at
## 120 Hz is 20 samples a second), with their facing and what they were doing. Sample i is the
## runner at run tick i * STEP. Packed small for the boards (owner: a ghost per level, uploaded
## with a new best): positions on a 1/64 m grid, delta-coded as zigzag varints, yaw in 256ths of a
## turn (delta too), one state byte; gzipped, then base64. A 64 s city is ~4 KB.
##
## Raw layout: "BG" 1 | step | varint count | varint run ticks | per sample: dx dy dz (zigzag
## varints, 1/64 m) | dyaw (byte, mod 256) | state (bits 0-2 Player.Move, bit 3 crouched, bits 4-5
## the gear: owner 2026-11-22, replays show the world in the runner's gear; older ghosts read 0).

const STEP := 6
const Q := 64.0
const MAX_RAW := 1 << 21

## {pos: PackedVector3Array, yaw: PackedFloat32Array, state: PackedByteArray, step, ticks}
static func make() -> Dictionary:
	return {"pos": PackedVector3Array(), "yaw": PackedFloat32Array(), "state": PackedByteArray(), "step": STEP, "ticks": 0}


static func state_byte(move_state: int, crouched: bool, gear := 0) -> int:
	return (move_state & 7) | (8 if crouched else 0) | ((gear & 3) << 4)


## The gear a state byte carries (0 for ghosts recorded before it did).
static func gear_of(state: int) -> int:
	return (state >> 4) & 3


static func _varint(b: PackedByteArray, v: int) -> void:
	while v >= 0x80:
		b.append((v & 0x7F) | 0x80)
		v >>= 7
	b.append(v)


static func _zz(v: int) -> int:
	return (v << 1) ^ (v >> 63)


static func encode(g: Dictionary) -> String:
	var pos: PackedVector3Array = g["pos"]
	var yaw: PackedFloat32Array = g["yaw"]
	var st: PackedByteArray = g["state"]
	var n := pos.size()
	var b := PackedByteArray([0x42, 0x47, 1, int(g.get("step", STEP))])
	_varint(b, n)
	_varint(b, int(g.get("ticks", 0)))
	var px := 0
	var py := 0
	var pz := 0
	var pyaw := 0
	for i in n:
		var p := pos[i]
		var qx := roundi(p.x * Q)
		var qy := roundi(p.y * Q)
		var qz := roundi(p.z * Q)
		_varint(b, _zz(qx - px))
		_varint(b, _zz(qy - py))
		_varint(b, _zz(qz - pz))
		px = qx
		py = qy
		pz = qz
		var qyaw := posmod(roundi(yaw[i] / TAU * 256.0), 256)
		b.append(posmod(qyaw - pyaw, 256))
		pyaw = qyaw
		b.append(st[i] if i < st.size() else 0)
	return Marshalls.raw_to_base64(b.compress(FileAccess.COMPRESSION_GZIP))


## The ghost, or {} if the text isn't one.
static func decode(text: String) -> Dictionary:
	if text == "" or text.length() > 200000:
		return {}
	var z := Marshalls.base64_to_raw(text)
	if z.size() < 18 or z[0] != 0x1f or z[1] != 0x8b:  # not gzip: not a ghost (and no engine error)
		return {}
	var b := z.decompress_dynamic(MAX_RAW, FileAccess.COMPRESSION_GZIP)
	if b.size() < 6 or b[0] != 0x42 or b[1] != 0x47 or b[2] != 1:
		return {}
	var at := [4]
	var rd := func() -> int:
		var v := 0
		var sh := 0
		while at[0] < b.size():
			var c: int = b[at[0]]
			at[0] += 1
			v |= (c & 0x7F) << sh
			sh += 7
			if c < 0x80 or sh > 56:
				break
		return v
	var g := make()
	g["step"] = maxi(int(b[3]), 1)
	var n: int = rd.call()
	g["ticks"] = rd.call()
	if n <= 0 or n > 200000:
		return {}
	var px := 0
	var py := 0
	var pz := 0
	var pyaw := 0
	var pos: PackedVector3Array = g["pos"]
	var yaw: PackedFloat32Array = g["yaw"]
	var st: PackedByteArray = g["state"]
	for i in n:
		if at[0] >= b.size():
			return {}
		for k in 3:
			var u: int = rd.call()
			var d := (u >> 1) ^ -(u & 1)
			if k == 0:
				px += d
			elif k == 1:
				py += d
			else:
				pz += d
		if at[0] + 2 > b.size():
			return {}
		pyaw = (pyaw + int(b[at[0]])) % 256
		st.append(b[at[0] + 1])
		at[0] += 2
		pos.append(Vector3(px, py, pz) / Q)
		yaw.append(float(pyaw) / 256.0 * TAU)
	g["pos"] = pos
	g["yaw"] = yaw
	g["state"] = st
	return g


## The ghost at run tick t (fractional): {pos, yaw, state, vel} interpolated between samples.
static func sample(g: Dictionary, t: float) -> Dictionary:
	var pos: PackedVector3Array = g["pos"]
	var n := pos.size()
	if n == 0:
		return {}
	var step := float(g["step"])
	var f := clampf(t / step, 0.0, float(n - 1))
	var i := mini(int(f), n - 1)
	var j := mini(i + 1, n - 1)
	var w := f - float(i)
	var yaw: PackedFloat32Array = g["yaw"]
	var st: PackedByteArray = g["state"]
	var vel := (pos[j] - pos[i]) * (120.0 / step) if j != i else (pos[i] - pos[maxi(i - 1, 0)]) * (120.0 / step)
	return {"pos": pos[i].lerp(pos[j], w), "yaw": lerp_angle(yaw[i], yaw[j], w),
		"state": int(st[j] if w > 0.5 else st[i]), "vel": vel, "done": f >= float(n - 1)}
