extends Node
## Headless utility: runs the real RouteBot on city_8148_gear (r1, r_safe) and writes the
## encoded GhostCodec tracks + interesting close-racing timestamps to
## res://scripts/cinematic/ghost_tracks.json. Never touches real saves or accounts.

func _ready() -> void:
	call_deferred("_run")


func _run() -> void:
	Boards.api = ""
	Menu.booted = true
	Level.intro_seen = true
	var mpath := "res://data/maps/city_8148_gear.json"
	var mtext := FileAccess.get_file_as_string(mpath)
	var m: Dictionary = JSON.parse_string(mtext)
	var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/city_8148_gear_routes.json"))
	var level := MapBuilder.build(m)
	level.headless = true
	level.map_path = mpath
	add_child(level)
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(20)
	var bot := RouteBot.new(level, sim)
	bot.auto_up = bool((routes.get("_meta", {}) as Dictionary).get("auto_up", false))
	bot.probe = false

	var encoded := {}
	var decoded := {}
	for rname in ["r1", "r_safe"]:
		var pos := PackedVector3Array()
		var yaw := PackedFloat32Array()
		var st := PackedByteArray()
		var rec_fn := func(p: Player) -> void:
			var t := level.run_ticks
			if t <= 0:
				return
			if t != 1 and t % GhostCodec.STEP != 0:
				return
			var want := int(t / float(GhostCodec.STEP))
			while pos.size() <= want:
				pos.append(p.global_position)
				yaw.append(p.yaw)
				st.append(GhostCodec.state_byte(p.move_state, p.crouched, Dims.dim()))
		level.player.ticked.connect(rec_fn)
		var res: Dictionary = await bot.run_frames(routes[rname], 12)
		level.player.ticked.disconnect(rec_fn)
		pos.append(level.player.global_position)
		yaw.append(level.player.yaw)
		st.append(GhostCodec.state_byte(level.player.move_state, level.player.crouched, Dims.dim()))
		var g := GhostCodec.make()
		g["pos"] = pos
		g["yaw"] = yaw
		g["state"] = st
		g["ticks"] = level.run_ticks
		encoded[rname] = GhostCodec.encode(g)
		decoded[rname] = g
		print("BAKED %s: done=%s secs=%.2f ticks=%d samples=%d bytes=%d" % [
			rname, res["done"], res["secs"], level.run_ticks, pos.size(), (encoded[rname] as String).length()
		])

	# Scan every second to find great close-racing windows (both moving fast, 2..16m apart, diverging lines)
	var g1: Dictionary = decoded["r1"]
	var g2: Dictionary = decoded["r_safe"]
	var max_t := mini(int(g1["ticks"]), int(g2["ticks"]))
	print("--- Close-racing scan (every 2s) ---")
	for s in range(2, int(max_t / 120.0), 2):
		var tk := float(s * 120)
		var a := GhostCodec.sample(g1, tk)
		var b := GhostCodec.sample(g2, tk)
		var pa: Vector3 = a["pos"]
		var pb: Vector3 = b["pos"]
		var va: Vector3 = a["vel"]
		var vb: Vector3 = b["vel"]
		var d := pa.distance_to(pb)
		var ga := GhostCodec.gear_of(int(a["state"]))
		var gb := GhostCodec.gear_of(int(b["state"]))
		var ma := int(a["state"]) & 7
		var mb := int(b["state"]) & 7
		print("t=%2ds (tk=%4d) sep=%5.1fm | r1=(%5.1f,%4.1f,%5.1f) v=%4.1f g%d m%d | safe=(%5.1f,%4.1f,%5.1f) v=%4.1f g%d m%d" % [
			s, int(tk), d, pa.x, pa.y, pa.z, Vector2(va.x, va.z).length(), ga, ma,
			pb.x, pb.y, pb.z, Vector2(vb.x, vb.z).length(), gb, mb
		])

	var out := {
		"map": "res://data/maps/city_8148_gear.json",
		"tracks": encoded,
	}
	var f := FileAccess.open("res://scripts/cinematic/ghost_tracks.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(out, "\t"))
	f.close()
	print("WROTE res://scripts/cinematic/ghost_tracks.json")
	get_tree().quit(0)
