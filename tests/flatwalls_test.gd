extends Node
## Every wall plays as flat (owner: "make all surfaces play as flat so they can all be wallrun on
## and not cause annoying moments where u get stuck"). A row of walls built the ways maps build
## them (one box; many boxes side by side, flush, staggered by a few cm, yawed a degree or two;
## stacked courses; leaning faces; trimesh grids; faceted CSG cylinders and round pillars;
## pilasters, sills and dressing sticking out), and the same wall-run on each: jump beside it at
## a run, hold W, and the run must catch, last and carry as far as on the one flat box, without
## the speed collapsing against anything. Then the same walls on foot, hugging them.
##   godot --headless --fixed-fps 120 --path . res://tests/test_main.tscn -- --test=flatwalls

var sim: Sim
var p: Player
var arena: Arena
var t := T.new("flatwalls")
const SPACING := 40.0
const LEN := 80.0
const H := 9.0
var cases := []  # [name, x of the face, curved]
var extra := {}  # name -> x of the face, for the one-off checks


func _box(c: Vector3, sz: Vector3, rot_deg := Vector3.ZERO) -> void:
	var b := arena.box(-1, c, sz)
	b.rotation_degrees = rot_deg


func _shape(sh: Shape3D, xf: Transform3D) -> void:
	var b := StaticBody3D.new()
	b.collision_layer = Dims.COMMON_LAYER_BIT
	b.collision_mask = 0
	var cs := CollisionShape3D.new()
	cs.shape = sh
	b.add_child(cs)
	b.transform = xf
	arena.add_child(b)


## Faces of a vertical grid wall (cells cw x ch) on the plane x = fx, facing -X, as one trimesh.
func _grid_faces(fx: float, cw: float, ch: float) -> PackedVector3Array:
	var v := PackedVector3Array()
	var nz := int(LEN / cw)
	var ny := int(H / ch)
	for iz in nz:
		for iy in ny:
			var z0 := -iz * cw
			var z1 := z0 - cw
			var y0 := iy * ch
			var y1 := y0 + ch
			var a := Vector3(fx, y0, z0)
			var b := Vector3(fx, y0, z1)
			var c := Vector3(fx, y1, z1)
			var d := Vector3(fx, y1, z0)
			v.append_array([a, b, c, a, c, d])
	return v


## A CSG-style faceted cylinder's side faces (sides facets, radius r, centre c, height H).
func _facet_cyl(c: Vector3, r: float, sides: int) -> PackedVector3Array:
	var v := PackedVector3Array()
	for i in sides:
		var a0 := TAU * i / sides
		var a1 := TAU * (i + 1) / sides
		var p0 := c + Vector3(cos(a0) * r, 0, sin(a0) * r)
		var p1 := c + Vector3(cos(a1) * r, 0, sin(a1) * r)
		v.append_array([p0, p1, p1 + Vector3.UP * H, p0, p1 + Vector3.UP * H, p0 + Vector3.UP * H])
	return v


func _build() -> void:
	arena.box(-1, Vector3(0, -0.5, 0), Vector3(2000, 1, 2000))
	var add := func(nm: String, curved := false) -> float:
		var x := SPACING * (cases.size() + 1)  # (a lambda copies captured locals: count the cases)
		cases.append([nm, x, curved])
		return x
	var zc := -LEN * 0.5 + 6.0  # walls start 6 m behind the start line
	# Every wall's face is the plane x = fx, facing -X (the runner is on the -X side, wall on its right).
	var fx: float = add.call("one flat box")
	_box(Vector3(fx + 0.5, H * 0.5, zc), Vector3(1, H, LEN))
	fx = add.call("4 m boxes side by side, flush")
	for i in int(LEN / 4.0):
		_box(Vector3(fx + 0.5, H * 0.5, 6.0 - 2.0 - i * 4.0), Vector3(1, H, 4))
	for st in [0.02, 0.06, 0.12]:
		fx = add.call("4 m boxes, faces staggered %d cm" % int(st * 100))
		for i in int(LEN / 4.0):
			var o: float = st if i % 2 == 1 else 0.0
			_box(Vector3(fx + 0.5 - o, H * 0.5, 6.0 - 2.0 - i * 4.0), Vector3(1, H, 4))
	fx = add.call("4 m boxes, each yawed +-1.5 deg")
	for i in int(LEN / 4.0):
		_box(Vector3(fx + 0.5, H * 0.5, 6.0 - 2.0 - i * 4.0), Vector3(1, H, 4.05), Vector3(0, 1.5 if i % 2 == 0 else -1.5, 0))
	fx = add.call("4 m boxes, 8 cm gaps between")
	for i in int(LEN / 4.0):
		_box(Vector3(fx + 0.5, H * 0.5, 6.0 - 2.0 - i * 4.0), Vector3(1, H, 3.92))
	fx = add.call("stacked 1 m courses")
	for k in int(H):
		_box(Vector3(fx + 0.5, k + 0.5, zc), Vector3(1, 1, LEN))
	fx = add.call("2 x 2 m block grid")
	for k in int(H / 2.0):
		for i in int(LEN / 2.0):
			_box(Vector3(fx + 0.5, k * 2.0 + 1.0, 6.0 - 1.0 - i * 2.0), Vector3(1, 2, 2))
	for lean in [8.0, -8.0, 15.0]:
		fx = add.call("face leaning %s %d deg" % ["back" if lean > 0.0 else "over", int(absf(lean))])
		# Rotated about the run axis (Z): +lean tips the top away from the runner. The face
		# crosses x = fx at 1.5 m up.
		var la := deg_to_rad(lean)
		var cy_ := H * 0.5
		var face_y := cy_ + 0.5 * sin(la)
		var face_x := fx - (1.5 - face_y) * tan(la)
		var b := arena.box(-1, Vector3(face_x + 0.5 * cos(la), cy_, zc), Vector3(1, H + 2.0, LEN))
		b.rotation_degrees = Vector3(0, 0, -lean)
	fx = add.call("trimesh 1 m grid")
	var tri := ConcavePolygonShape3D.new()
	tri.set_faces(_grid_faces(fx, 1.0, 1.0))
	tri.backface_collision = true
	_shape(tri, Transform3D(Basis(), Vector3(0, 0, 6.0)))
	fx = add.call("trimesh in separate 8 m cells")
	for i in int(LEN / 8.0):
		var tc := ConcavePolygonShape3D.new()
		var f := PackedVector3Array()
		for q in _grid_faces(fx, 8.0, H):
			if q.z > -8.0 - 0.01:
				f.append(q)
		tc.set_faces(f)
		_shape(tc, Transform3D(Basis(), Vector3(0, 0, 6.0 - i * 8.0)))
	fx = add.call("pilasters 15 cm deep every 6 m")
	_box(Vector3(fx + 0.5, H * 0.5, zc), Vector3(1, H, LEN))
	for i in int(LEN / 6.0):
		_box(Vector3(fx - 0.075, H * 0.5, 2.0 - i * 6.0), Vector3(0.15, H, 0.4))
	for pd in [Vector2(0.6, 0.4), Vector2(0.4, 0.6)]:  # the cities' facade pilasters (width along the wall, depth)
		fx = add.call("city pilasters %d cm deep every 5 m" % int(pd.y * 100))
		_box(Vector3(fx + 0.5, H * 0.5, zc), Vector3(1, H, LEN))
		for i in int(LEN / 5.0):
			_box(Vector3(fx - pd.y * 0.5, H * 0.5, 1.0 - i * 5.0), Vector3(pd.y, H, pd.x))
	fx = add.call("sills 10 cm out at 2-4 m up")
	_box(Vector3(fx + 0.5, H * 0.5, zc), Vector3(1, H, LEN))
	for i in int(LEN / 3.0):
		for y in [2.0, 3.2, 4.4]:
			_box(Vector3(fx - 0.05, y, 2.0 - i * 3.0), Vector3(0.1, 0.2, 1.4))
	fx = add.call("dressing boxes 25 cm out")
	_box(Vector3(fx + 0.5, H * 0.5, zc), Vector3(1, H, LEN))
	for i in int(LEN / 7.0):
		_box(Vector3(fx - 0.125, 1.5 + (i % 3) * 0.9, -1.0 - i * 7.0), Vector3(0.25, 0.6, 0.8))
	fx = add.call("round pillars 30 cm, every 5 m")
	_box(Vector3(fx + 0.5, H * 0.5, zc), Vector3(1, H, LEN))
	for i in int(LEN / 5.0):
		var cy := CylinderShape3D.new()
		cy.radius = 0.15
		cy.height = H
		_shape(cy, Transform3D(Basis(), Vector3(fx, H * 0.5, 1.0 - i * 5.0)))
	# Curved walls: the run starts where the face is tangent to the run line (z 0).
	for r in [12.0, 6.0]:
		fx = add.call("round tower r %d (analytic)" % int(r), true)
		var cs := CylinderShape3D.new()
		cs.radius = r
		cs.height = H
		_shape(cs, Transform3D(Basis(), Vector3(fx + r, H * 0.5, 0.0)))
	for r in [12.0, 6.0, 3.0]:
		fx = add.call("round tower r %d (28-facet CSG)" % int(r), true)
		var fc := ConcavePolygonShape3D.new()
		fc.set_faces(_facet_cyl(Vector3.ZERO, r, 28))
		_shape(fc, Transform3D(Basis(Vector3.UP, PI / 28.0), Vector3(fx + r, 0.0, 0.0)))
	# A gear-only (band) wall: in gear 0's own layer, not the common one.
	fx = add.call("gear 0 band wall")
	arena.box(0, Vector3(fx + 0.5, H * 0.5, zc), Vector3(1, H, LEN))
	# One-offs.
	var ex := func(nm: String) -> float:
		var x := SPACING * (cases.size() + extra.size() + 2)
		extra[nm] = x
		return x
	fx = ex.call("corner")  # a 14 m wall: ends at z -8 at an outside corner
	_box(Vector3(fx + 5.0, H * 0.5, -1.0), Vector3(10, H, 14))
	fx = ex.call("ahead")  # the wall starts 3 m ahead of the start line
	_box(Vector3(fx + 0.5, H * 0.5, -1.0 - LEN * 0.5), Vector3(1, H, LEN))
	fx = ex.call("ledge")  # a 0.6 m ledge along the wall, top 1 m up, from z -4: a wall-run comes down onto it
	_box(Vector3(fx + 0.5, H * 0.5, zc), Vector3(1, H, LEN))
	_box(Vector3(fx - 0.3, 0.9, -4.0 - LEN * 0.5), Vector3(0.6, 0.2, LEN))
	fx = ex.call("plain")  # a plain wall to run into at an angle
	_box(Vector3(fx + 0.5, H * 0.5, zc), Vector3(1, H, LEN))
	fx = ex.call("end wall")  # a wall to z -8 with a wall straight across the run's way there
	_box(Vector3(fx + 0.5, H * 0.5, -1.0), Vector3(1, H, 14))
	_box(Vector3(fx - 3.0, H * 0.5, -8.5), Vector3(7, H, 1))
	# Inside bends: a wall to z -8, then the next one turned in toward the runner by a degrees.
	for a in [15.0, 30.0, 45.0, 60.0]:
		fx = ex.call("bend %d" % int(a))
		_box(Vector3(fx + 0.5, H * 0.5, -1.0), Vector3(1, H, 14))
		var ar := deg_to_rad(a)
		var dir := Vector3(-sin(ar), 0, -cos(ar))
		var n := Vector3(-cos(ar), 0, sin(ar))  # its face, toward the runner
		var bx := BoxShape3D.new()
		bx.size = Vector3(1, H, 20)
		var xa := -n
		_shape(bx, Transform3D(Basis(xa, Vector3.UP, xa.cross(Vector3.UP)), Vector3(fx, H * 0.5, -8.0) + dir * 10.0 - n * 0.5))


## Mid-jump beside the wall at a run, holding W and looking along the run (a player turns with a
## curved wall). Returns the run's numbers.
func _run(fx: float, speed := 9.0) -> Dictionary:
	sim.place(Vector3(fx - p.radius - 0.15, 0.6, 2.0), 0.0, Vector3(0, 4.0, -speed), 0)
	p.move_state = Player.Move.AIR
	p.on_floor = false
	var s := {"i": 0, "start": -1, "end": -1, "z0": 0.0, "z1": 0.0, "minsp": 99.0, "sp0": 0.0, "reason": "",
			"turn": 0.0, "n0": Vector3.ZERO, "maxx": -1e9, "endz": 0.0, "endy": 0.0, "maxsp": 0.0, "ledge": false,
			"prev": Vector3.INF, "pv": Vector3.ZERO, "jump": 0.0, "bo0": p.bump_outs}
	await sim.run(500, func(pl: Player, _i):
		s["i"] += 1
		if s["end"] >= 0:
			s["maxx"] = maxf(s["maxx"], pl.global_position.x)
		if s["start"] >= 0 and pl.on_floor and pl.global_position.y > 0.45:
			s["ledge"] = true
		# How far the body moved this tick against the speed it had: over 1 is moving faster
		# than you're going (a bump-out's step out from a wall is up to 0.3 m on top).
		var pos: Vector3 = pl.global_position
		if s["prev"] != Vector3.INF and pl.move_state == Player.Move.WALLRUN:
			var d := Vector3(pos.x - s["prev"].x, 0, pos.z - s["prev"].z).length()
			var hv1 := Vector3(s["pv"].x, 0, s["pv"].z).length() * Sim.DT
			if hv1 > 0.01:
				s["jump"] = maxf(s["jump"], d - hv1)
		s["prev"] = pos
		s["pv"] = pl.velocity
		if pl.move_state == Player.Move.WALLRUN:
			if s["start"] < 0:
				s["start"] = s["i"]
				s["z0"] = pl.global_position.z
				s["sp0"] = pl.hspeed
				s["n0"] = pl.wall_normal
			# Speed along the wall (not the pull that holds you onto it).
			var hv0 := Vector3(pl.velocity.x, 0, pl.velocity.z)
			var sa := (hv0 - pl.wall_normal * hv0.dot(pl.wall_normal)).length()
			s["minsp"] = minf(s["minsp"], sa)
			s["maxsp"] = maxf(s["maxsp"], sa)
			s["z1"] = pl.global_position.z
			s["turn"] = rad_to_deg(acos(clampf(pl.wall_normal.dot(s["n0"]), -1.0, 1.0)))
		elif s["start"] >= 0 and s["end"] < 0:
			s["end"] = s["i"]
			s["reason"] = "landed" if pl.on_floor else "let go in the air"
			s["endz"] = pl.global_position.z
			s["endy"] = pl.global_position.y
		var look := 0.0
		var hv := Vector3(pl.velocity.x, 0, pl.velocity.z)
		if hv.length() > 1.0:
			look = wrapf(pl.yaw - atan2(-hv.x, -hv.z), -PI, PI) * 0.3  # ease the view round with the run
		return PlayerInput.make(0, 1, false, false, 0, look), func(pl: Player): return (s["end"] >= 0 and s["i"] > s["end"] + 30) or s["i"] > 450)
	var dur := float(s["end"] - s["start"]) / 120.0 if s["start"] >= 0 and s["end"] >= 0 else 0.0
	return {"ran": s["start"] >= 0, "dur": dur, "dist": absf(s["z1"] - s["z0"]), "minsp": s["minsp"],
			"sp0": s["sp0"], "reason": s["reason"], "turn": s["turn"], "ok_end": s["end"] >= 0, "maxx": s["maxx"],
			"endz": s["endz"], "endy": s["endy"], "z0": s["z0"], "maxsp": s["maxsp"], "ledge": s["ledge"],
			"jump": s["jump"], "bumps": p.bump_outs - s["bo0"]}


## On foot at a plain wall, ang degrees into it. Returns [speed 0.4 s on, bump-outs fired].
func _angled(fx: float, ang: float) -> Array:
	var a := deg_to_rad(ang)
	var v := Vector3(sin(a), 0, -cos(a)) * 9.0
	sim.place(Vector3(fx - p.radius - 0.6, 0.05, 2.0), atan2(-v.x, -v.z), v, 0)
	var b0 := p.bump_outs
	sim.run(60, func(_pl, _i): return PlayerInput.make(0, 1), func(_pl): return false)
	return [p.hspeed, p.bump_outs - b0]


## On foot along the wall, hugging it (strafing gently into it): metres covered in 2 s.
func _hug(fx: float) -> Dictionary:
	sim.place(Vector3(fx - p.radius - 0.05, 0.05, 2.0), 0.0, Vector3(0, 0, -9.0), 0)
	var s := {"i": 0, "minsp": 99.0}
	await sim.run(240, func(pl: Player, _i):
		s["i"] += 1
		if s["i"] > 30:
			s["minsp"] = minf(s["minsp"], pl.hspeed)
		return PlayerInput.make(0.35, 1), func(_pl): return false)
	return {"dist": 2.0 - p.global_position.z, "minsp": s["minsp"], "ok": p.global_position.x < fx}


func _ready() -> void:
	var made := Arena.make(self)
	arena = made[0]
	p = made[1]
	sim = Sim.new(get_tree()).use_player(p)
	_build()
	await sim.settle(4)

	var base: Dictionary = {}
	var rows := []
	for c in cases:
		var r: Dictionary = await _run(c[1])
		rows.append([c, r])
		if base.is_empty():
			base = r
		print("  %-36s ran %s  %.2fs  %.1fm  start %.1f  min %.1f  max %.1f m/s  turned %.0f deg  (%s)" % [c[0], r["ran"], r["dur"], r["dist"], r["sp0"], r["minsp"], r["maxsp"], r["turn"], r["reason"]])
	t.check("baseline: a wall-run on one flat box catches and lasts over a second", base["ran"] and base["dur"] > 1.0, "%.2fs" % base["dur"])
	for row in rows.slice(1):
		var c: Array = row[0]
		var r: Dictionary = row[1]
		# A curved wall's run may end where the wall has turned away (that's the wall ending), but
		# never before it has carried you a good way round.
		var want_dur: float = base["dur"] - 0.1 if not c[2] else minf(base["dur"] - 0.1, 0.9)
		t.check("%s: the wall-run catches and lasts like the flat wall's" % c[0], r["ran"] and r["dur"] >= want_dur,
			"%.2fs over %.1fm (flat %.2fs over %.1fm)%s" % [r["dur"], r["dist"], base["dur"], base["dist"], "" if r["ran"] else ": never caught"])
		t.check("%s: no snag (speed never collapses on the wall)" % c[0], r["ran"] and r["minsp"] >= base["minsp"] - 0.6,
			"min %.2f m/s (flat %.2f)" % [r["minsp"], base["minsp"]])
		t.check("%s: no speed from it either (top speed as on the flat wall)" % c[0], r["maxsp"] <= base["maxsp"] + 0.2,
			"max %.2f m/s (flat %.2f)" % [r["maxsp"], base["maxsp"]])

	var hb: Dictionary = {}
	for c in cases:
		if c[2]:
			continue
		var h: Dictionary = await _hug(c[1])
		if hb.is_empty():
			hb = h
		print("  on foot %-28s %.1fm in 2s  min %.1f m/s" % [c[0], h["dist"], h["minsp"]])
		if c != cases[0]:
			t.check("on foot along %s: runs past like a flat wall" % c[0], h["ok"] and h["dist"] >= hb["dist"] - 0.8 and h["minsp"] >= hb["minsp"] - 1.0,
				"%.1fm min %.1f m/s (flat %.1fm min %.1f)" % [h["dist"], h["minsp"], hb["dist"], hb["minsp"]])

	# A slow run (just over the catch speed) on plain and staggered walls: the run isn't bumped
	# off its own wall.
	for nm in ["one flat box", "4 m boxes, faces staggered 6 cm", "pilasters 15 cm deep every 6 m"]:
		var fx: float = -1.0
		for c in cases:
			if c[0] == nm:
				fx = c[1]
		var b0 := p.bump_outs
		var r: Dictionary = await _run(fx, 6.0)
		print("  slow (6 m/s) %-26s ran %s  %.2fs  %.1fm  min %.1f m/s  bump-outs %d" % [nm, r["ran"], r["dur"], r["dist"], r["minsp"], p.bump_outs - b0])
		t.check("slow run along %s: catches, lasts over a second, never under 5 m/s" % nm, r["ran"] and r["dur"] > 1.0 and r["minsp"] > 5.0,
			"%.2fs min %.1f" % [r["dur"], r["minsp"]])
		if nm == "one flat box":
			t.check("slow run along a plain wall: no bump-outs", p.bump_outs == b0, "%d" % (p.bump_outs - b0))
	# A wall starting ahead: the run catches as you reach it and holds.
	var ra: Dictionary = await _run(extra["ahead"])
	t.check("a wall that starts ahead: the run catches on reaching it and lasts", ra["ran"] and ra["dur"] >= base["dur"] - 0.15 and ra["z0"] < -0.6,
		"caught at z %.2f, %.2fs (flat %.2fs)" % [ra["z0"], ra["dur"], base["dur"]])
	# An outside corner at z -8: the run ends there, without wrapping round it or drifting in.
	var rc: Dictionary = await _run(extra["corner"])
	var cx: float = extra["corner"]
	t.check("an outside corner ends the run within 0.6 m of it", rc["ran"] and rc["endz"] < -8.0 and rc["endz"] > -8.6,
		"ended at z %.2f (%s)" % [rc["endz"], rc["reason"]])
	t.check("past the corner: no wrap or drift round it", rc["maxx"] < cx - p.radius + 0.12,
		"max x %.2f (body side %.2f past the face)" % [rc["maxx"], rc["maxx"] + p.radius - cx])
	# A real ledge (0.6 m) under a wall-run still catches you.
	var rl: Dictionary = await _run(extra["ledge"])
	t.check("a 0.6 m ledge along a wall-run catches you (you end up on it)", rl["ran"] and rl["ledge"],
		"run %s at y %.2f, on the ledge %s" % [rl["reason"], rl["endy"], rl["ledge"]])
	# Inside bends: the bump-out never carries you along a wall turned in toward you (that would
	# move you faster than you're going, every tick); you slide into the bend as before.
	for a in [15, 30, 45, 60]:
		var rb: Dictionary = await _run(extra["bend %d" % a])
		print("  inside bend %d deg: ran %.2fs to z %.1f (%s)  bump-outs %d  most extra in a tick %.3f m" % [a, rb["dur"], rb["endz"], rb["reason"], rb["bumps"], rb["jump"]])
		t.check("inside bend %d deg: no bump-outs, never faster than your speed" % a, rb["ran"] and rb["bumps"] == 0 and rb["jump"] < 0.01,
			"bump-outs %d, extra %.3f m" % [rb["bumps"], rb["jump"]])
	# A wall straight across the run (an inside corner): the run ends on reaching it, not held
	# running into it until the grip goes (owner: "annoying moments where u get stuck").
	var re: Dictionary = await _run(extra["end wall"])
	t.check("a wall across the run ends it on contact, not pinned there", re["ran"] and re["endz"] < -7.4 and re["dur"] < base["dur"] - 0.3,
		"ended at z %.2f after %.2fs (%s)" % [re["endz"], re["dur"], re["reason"]])
	# A kick along the run mid-wall-run (a perfect shift) is kept, not taken back with the pull.
	sim.place(Vector3(cases[0][1] - p.radius - 0.15, 0.6, 2.0), 0.0, Vector3(0, 4.0, -9.0), 0)
	p.move_state = Player.Move.AIR
	p.on_floor = false
	sim.run(30, func(_pl, _i): return PlayerInput.make(0, 1), func(_pl): return false)
	var before := absf(p.velocity.z)
	p.velocity.z -= 1.5
	sim.run(3, func(_pl, _i): return PlayerInput.make(0, 1), func(_pl): return false)
	t.check("a kick along a wall-run is kept", p.move_state == Player.Move.WALLRUN and absf(p.velocity.z) > before + 1.4,
		"%.2f -> %.2f m/s" % [before, absf(p.velocity.z)])

	# Running into a plain wall at an angle slides as before: no bump-outs.
	for ang in [20.0, 40.0, 60.0]:
		var aa: Array = _angled(extra["plain"], ang)
		print("  on foot into a plain wall at %d deg: %.2f m/s after 0.5 s, bump-outs %d" % [int(ang), aa[0], aa[1]])
		t.check("on foot into a plain wall at %d deg: plain slide, no bump-out" % int(ang), aa[1] == 0, "%d" % aa[1])

	t.check("oracles quiet", sim.oracles.failures.is_empty(), sim.oracles.summary())
	t.finish(get_tree())
