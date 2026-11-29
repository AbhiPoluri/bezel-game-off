extends Node
## Escape in a real city, windowed (scripts/modes/escape*.gd): the route bot runs the line with Escape on,
## then stops dead, and the wall closes in. Frames:
##   fp_*      the player's own view (the gap readout, the edge cells, the "faster" line after a shift)
##   back_*    a camera at the runner's head looking back down the trail: the wall itself, closing in
##   caught_*  the wall over you, then the result page
## then a second run where the bot goes all the way: escaped, and its result page. look_*.mp4 if ffmpeg is
## there. Nothing real is touched (boards off, scratch ghosts; the Escape record file is put back).
##   godot --path . --resolution 1280x720 --fixed-fps 120 res://tests/capture_escape.tscn [-- --city=10000 --out=<dir>]

const Escape := preload("res://scripts/modes/escape.gd")
const Run := preload("res://scripts/modes/escape_run.gd")

var out := "res://qa/out/escape/capture"
var level: Level
var _look: Camera3D
var _seq := 0


func _ready() -> void:
	var city := "10000"
	var stop_at := 9.0  # s of clock: then it stands still
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.substr(6)
		elif a.begins_with("--city="):
			city = a.substr(7)
		elif a.begins_with("--stop="):
			stop_at = float(a.substr(7))
	DirAccess.make_dir_recursive_absolute(out)
	DirAccess.make_dir_recursive_absolute(out + "/seq")
	Boards.api = ""
	Boards.ghost_dir = "user://capture_escape_%d" % OS.get_process_id()
	var keep: Variant = FileAccess.get_file_as_string(Run.BEST_FILE) if FileAccess.file_exists(Run.BEST_FILE) else null
	var name := "city_%s_gear" % city
	var mpath := "res://data/maps/%s.json" % name
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/%s_routes.json" % name))
	Menu.booted = true
	level = MapBuilder.build(JSON.parse_string(mtext))
	level.map_path = mpath
	add_child(level)
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(40)
	_look = Camera3D.new()
	_look.fov = 80.0
	_look.far = 2000.0
	level.add_child(_look)
	var bot := RouteBot.new(level, sim)
	bot.auto_up = bool((routes.get("_meta", {}) as Dictionary).get("auto_up", false))
	bot.probe = false
	Escape.pick = true
	Escape.arm(mpath)
	# ---- run 1: the line, then it stops: caught ----
	var r1 := await _run(sim, bot, routes["r1"], stop_at, "c")
	print("CAPTURE run 1: %s" % r1)
	# ---- run 2: the whole line: escaped ----
	if level.menu:
		level.menu.call("resume")
	var r2 := await _run(sim, bot, routes["r1"], 9999.0, "e")
	print("CAPTURE run 2: %s" % r2)
	Escape.pick = false
	Escape.armed = ""
	if keep == null:
		if FileAccess.file_exists(Run.BEST_FILE):
			DirAccess.remove_absolute(ProjectSettings.globalize_path(Run.BEST_FILE))
	else:
		var f := FileAccess.open(Run.BEST_FILE, FileAccess.WRITE)
		f.store_string(String(keep))
		f.close()
	get_tree().quit()


func _shot(tag: String) -> void:
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png("%s/%s.png" % [out, tag])


## The look-back view: from just over the runner's head, looking back down the trail at the wall.
## `far` > 0: from that far in front of the wall instead (at the start the runner's head is in the start's
## housing, which hides it).
func _aim_back(far := -1.0) -> void:
	var p := level.player
	var run: Node = level.get_node("Escape")
	var w: Vector3 = (run.get("wall") as Node3D).global_position
	var head := p.global_position + Vector3(0, 2.2, 0)
	var dir := (w - head)
	dir.y = 0.0
	dir = dir.normalized() if dir.length() > 0.5 else -(Basis(Vector3.UP, p.yaw) * Vector3.FORWARD)
	if far > 0.0:
		_look.global_position = w - dir * far + Vector3(0, 4, 0)
		_look.look_at(w + Vector3(0, 4, 0), Vector3.UP)
	else:
		_look.global_position = head - dir * 3.0 + Vector3(0, 1.2, 0)
		_look.look_at(head + dir * 20.0 + Vector3(0, 1.0, 0), Vector3.UP)
	_look.current = true


## One tick, one frame: the frame's saved under `fp` (the player's view) and/or `back` (looking back).
func _frame(fp: String, back: String) -> void:
	var tree := get_tree()
	if fp == "" and back == "":
		await tree.physics_frame
		return
	if fp != "":
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png("%s/%s.png" % [out, fp])
	if back != "":
		_aim_back(20.0 if back == "back_start" else -1.0)
		await RenderingServer.frame_post_draw  # (the camera switch shows a frame later)
		await RenderingServer.frame_post_draw
		var ch = level.get_node("Escape").get("chase")
		var path := "%s/%s.png" % [out, back] if not back.begins_with("seq:") else "%s/seq/look_%04d.png" % [out, _seq]
		if back.begins_with("seq:"):
			_seq += 1
		get_viewport().get_texture().get_image().save_png(path)
		level.player.camera.current = true
		if not back.begins_with("seq:"):
			print("  %s  gap %.1f m  pace %.1f" % [back, ch.gap(), ch.speed()])


func _run(sim: Sim, bot: RouteBot, wps: Array, stop_at: float, tag: String) -> Dictionary:
	var p := level.player
	var tree := get_tree()
	level.restart()
	sim.place(level.get_node("Spawn").global_position, p.yaw, Vector3.ZERO, 0)
	level.restart()
	for k in 3:
		await tree.physics_frame
	bot.set("_last", -100)
	var st: Dictionary = bot.call("_fresh")
	var run: Node = level.get_node("Escape")
	var n := 0
	var shots := {}
	var shifts_seen := 0
	var shift_shot := -1
	var stopped := false
	_seq = 0
	while n < 120 * 120:
		n += 1
		var ch = run.get("chase")
		# (it stops on a roof, on common ground, 10 m or more from the next jump: standing still mid-air, at a lip
		# or on a gear's piece is a fall, since stopping collapses the gear and its pieces go)
		if not stopped and ch.t >= stop_at and p.on_floor and _common_floor(p) and _clear(wps, int(st["i"]), p.global_position) > 10.0:
			stopped = true
		var inp: PlayerInput = PlayerInput.new() if stopped else bot.call("_step", p, wps, st, 6)
		p.tick(inp, Sim.DT)
		ch = run.get("chase")
		var state := int(ch.state)
		if stopped and n % 120 == 0:
			print("  dbg t %.1f state %d gap %.1f wall %.1f you %.1f timing %s running %s menu %s pos %s" % [ch.t, state, ch.gap(), ch.wall_d, ch.you_d,
				level._timing, level.running, level.menu.call("is_open") if level.menu else "-", p.global_position])
		var fp := ""
		var back := ""
		if tag == "c":
			if n == 60:
				back = "back_start"
			if state == 1 and not shots.has("wake"):
				shots["wake"] = true
				fp = "fp_wake"
				back = "back_wake"
			if int(ch.shifts) > shifts_seen:
				shifts_seen = int(ch.shifts)
				if shifts_seen == 2:
					shift_shot = n + 18  # (0.15 s on: the "faster" line, the edge flash)
			if n == shift_shot:
				fp = "fp_shift"
			if stopped and state == 1:
				if n % 6 == 0:
					back = "seq:"
				for gm in [40, 25, 12, 5]:
					if ch.gap() < gm and not shots.has(gm):
						shots[gm] = true
						fp = "fp_gap_%02d" % gm
						back = "back_gap_%02d" % gm
						break
		await _frame(fp, back)
		if state == 2:
			for w in 36:
				await tree.process_frame
			await _frame("caught_flood", "")
			for w in 150:
				await tree.process_frame
			await _frame("caught_result", "")
			return {"state": "caught", "t": ch.t, "shifts": ch.shifts}
		if state == 3:
			for w in 150:
				await tree.process_frame
			await _frame("escaped_result", "")
			return {"state": "escaped", "t": ch.t, "gap": ch.gap_end, "closest": ch.closest, "shifts": ch.shifts}
		if bot.call("_over", p, st) and not stopped:
			return {"state": "bot over", "t": ch.t, "deaths": p.deaths}
	return {"state": "timeout"}


## Flat metres to the next jump point from here.
func _clear(wps: Array, i: int, pos: Vector3) -> float:
	var d := 0.0
	var at := Vector2(pos.x, pos.z)
	for k in range(i, wps.size()):
		var w: Array = wps[k]
		var nxt := Vector2(w[0], w[2])
		d += at.distance_to(nxt)
		at = nxt
		var f: Dictionary = w[3] if w.size() > 3 and w[3] is Dictionary else {}
		if f.get("jump", false) or f.get("climb", false):
			return d
	return 999.0


## Is the floor under the runner common ground (there in every gear)?
func _common_floor(p: Player) -> bool:
	var pos := p.global_position
	var q := PhysicsRayQueryParameters3D.create(pos + Vector3.UP * 0.3, pos + Vector3.DOWN * 0.5, Dims.mask_for(Dims.dim()))
	var h := level.get_world_3d().direct_space_state.intersect_ray(q)
	if h.is_empty():
		return false
	var co: Object = h["collider"]
	var layer = co.get("collision_layer") if co != null else null
	return layer != null and (int(layer) & Dims.COMMON_LAYER_BIT) != 0
