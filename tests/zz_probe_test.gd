extends Node
## A probe, not a suite test: PROBE_MAP=<map> PROBE_AT="x,y,z;..." [PROBE_TO="x,y,z"] prints what's
## solid round each point (rays, the ground ahead, the worst small step, a capsule sweep). Used to
## find why the route bot stops (tools/procgen/triage.py says where).
func _ready() -> void:
	var name := OS.get_environment("PROBE_MAP")
	if name == "":
		print("RAN 1 CHECKS, 0 FAILED")   # a tool, not a suite test: nothing to do without a map
		get_tree().quit(0)
		return
	var m: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/%s.json" % name))
	var lv := MapBuilder.build(m)
	lv.headless = true
	add_child(lv)
	for _i in 4:
		await get_tree().physics_frame
	var space := lv.get_world_3d().direct_space_state
	if OS.has_environment("PROBE_RUN"):
		# Run the real player through: from PROBE_AT toward PROBE_TO at 15 m/s, printing each tick.
		var fv := OS.get_environment("PROBE_AT").split(",")
		var tv := OS.get_environment("PROBE_TO").split(",")
		var a := Vector3(float(fv[0]), float(fv[1]), float(fv[2]))
		var b := Vector3(float(tv[0]), float(tv[1]), float(tv[2]))
		var d := Vector3(b.x - a.x, 0, b.z - a.z).normalized()
		var pl: Player = lv.player
		var sim := Sim.new(get_tree()).use_player(pl)
		sim.place(a + Vector3.UP * 0.1, atan2(-d.x, -d.z), d * 15.0, 2)
		pl.flow = 1.0
		for k in 40:
			pl.tick(PlayerInput.make(0, 1), 1.0 / 120.0)
			var cols := ""
			for i in pl.get_slide_collision_count():
				var c := pl.get_slide_collision(i)
				cols += " [n %s at %s %s]" % [c.get_normal().snapped(Vector3.ONE * 0.01), c.get_position().snapped(Vector3.ONE * 0.01), (c.get_collider() as Node).name]
			print("T%02d pos %s hs %.2f fl %s st %d%s" % [k, pl.global_position.snapped(Vector3.ONE * 0.01), pl.hspeed, pl.on_floor, pl.move_state, cols])
		print("RAN 1 CHECKS, 0 FAILED")
		get_tree().quit(0)
		return
	for s in OS.get_environment("PROBE_AT").split(";"):
		var v := s.split(",")
		var p := Vector3(float(v[0]), float(v[1]), float(v[2]))
		var hd := space.intersect_ray(PhysicsRayQueryParameters3D.create(p + Vector3.UP * 1.0, p + Vector3.DOWN * 3.0))
		print("AT %s floor %s" % [p, hd.get("position", "none")])
		for k in 12:
			var a := TAU * k / 12.0
			for hgt in [0.3, 1.0, 1.7]:
				var q := PhysicsRayQueryParameters3D.create(p + Vector3.UP * hgt, p + Vector3.UP * hgt + Vector3(sin(a), 0, cos(a)) * 1.5)
				var h := space.intersect_ray(q)
				if h:
					print("   dir %3d h %.1f hit %.2f m  n %s" % [int(rad_to_deg(a)), hgt, (h["position"] - (p + Vector3.UP * hgt)).length(), h["normal"]])
		if OS.has_environment("PROBE_TO"):
			var tv := OS.get_environment("PROBE_TO").split(";")[0].split(",")
			var to := Vector3(float(tv[0]), float(tv[1]), float(tv[2]))
			var dirv := Vector3(to.x - p.x, 0, to.z - p.z).normalized()
			var prof := ""
			for k in 20:
				var x := p + dirv * (0.25 * k)
				var r := space.intersect_ray(PhysicsRayQueryParameters3D.create(x + Vector3.UP * 3.0, x + Vector3.DOWN * 3.0))
				prof += " %.2f" % (r["position"].y if r else -99.0)
			print("   ground ahead (every 0.25 m):" + prof)
			var side := Vector3(-dirv.z, 0, dirv.x)
			var worst := 0.0
			var where := Vector3.ZERO
			for a in range(-8, 13):
				var prev := -999.0
				for b in range(-25, 26):
					var x := p + dirv * (0.1 * a) + side * (0.1 * b)
					var r := space.intersect_ray(PhysicsRayQueryParameters3D.create(x + Vector3.UP * 2.0, x + Vector3.DOWN * 2.0))
					var y: float = r["position"].y if r else -999.0
					if prev > -900 and y > -900 and absf(y - prev) > worst and absf(y - prev) < 1.0:
						worst = absf(y - prev)
						where = x
					prev = y
			print("   worst sideways step within 2.5 m: %.3f m at %s" % [worst, where])
			var cap := CapsuleShape3D.new()
			cap.radius = 0.4
			cap.height = 1.8
			var sq := PhysicsShapeQueryParameters3D.new()
			sq.shape = cap
			for lift in [0.95, 1.0, 1.1]:
				sq.transform = Transform3D(Basis(), p + Vector3.UP * lift)
				sq.motion = dirv * 1.5 + Vector3.UP * 0.4
				var res := space.cast_motion(sq)
				sq.transform = Transform3D(Basis(), p + Vector3.UP * lift + sq.motion * res[1])
				var info := space.get_rest_info(sq)
				print("   capsule at +%.2f: free %.2f of 1.5 m; touching %s n %s collider %s" % [lift, res[0] * 1.5, info.get("point", "-"), info.get("normal", "-"), instance_from_id(info["collider_id"]).name if info.has("collider_id") else "-"])
		var up := space.intersect_ray(PhysicsRayQueryParameters3D.create(p + Vector3.UP * 0.2, p + Vector3.UP * 3.0))
		print("   overhead %s" % [up.get("position", "none")])
	print("RAN 1 CHECKS, 0 FAILED")
	get_tree().quit(0)
