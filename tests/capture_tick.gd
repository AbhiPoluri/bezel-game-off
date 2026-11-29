extends Node
## A video (not a test): how a co-op friend's runner looks at 20 updates a second drawn with straight
## lines (before) beside 10 a second drawn along the curve (now, Coop.sample), owner 2026-11-23: "do
## 10 with the curve and show me". The bot runs city 8148's r1 line; every physics tick of it is the
## real path (faint white in both halves, drawn at the same moment as the friend's runner, so only
## the drawing differs; the friend is always drawn a little behind, which nobody can see in play).
## Packets arrive 40 ms late with up to 15 ms of wobble, like a relay. Frames go to --out as JPGs.
##   godot --path . --resolution 1280x720 --fixed-fps 120 res://tests/capture_tick.tscn -- --out=<dir> [--from=s] [--secs=s]

const FPS := 60.0
const LATENCY_MS := 40.0
const JITTER_MS := 15.0

var truth: Array = []  ## [ms, pos, yaw, state] every physics tick of the bot's run
var level: Level


func _ready() -> void:
	var out := "res://qa/out/tick"
	var from_s := 8.0
	var secs := 14.0
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.substr(6)
		elif a.begins_with("--from="):
			from_s = float(a.substr(7))
		elif a.begins_with("--secs="):
			secs = float(a.substr(7))
	DirAccess.make_dir_recursive_absolute(out)
	Boards.api = ""
	Boards.ghost_dir = "user://capture_tick_%d" % OS.get_process_id()
	var name := "city_8148_gear"
	var mpath := "res://data/maps/%s.json" % name
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/%s_routes.json" % name))
	Menu.booted = true
	level = MapBuilder.build(JSON.parse_string(mtext))
	level.headless = true
	level.map_path = mpath
	add_child(level)
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(20)
	var bot := RouteBot.new(level, sim)
	bot.auto_up = bool((routes.get("_meta", {}) as Dictionary).get("auto_up", false))
	get_tree().physics_frame.connect(_record)
	var res: Dictionary = await bot.run_frames(routes["r1"])
	get_tree().physics_frame.disconnect(_record)
	print("RUN r1 %s %.2f s, %d ticks" % ["DONE" if res["done"] else "----", res["secs"], truth.size()])
	level.headless = false
	level.player.visible = false
	if level.hud:
		level.hud.visible = false
	# the packets each way would send: 20 a second and 10 a second, from the real path
	var rng := RandomNumberGenerator.new()
	rng.seed = 7
	var old := _packets(20.0, rng)
	var now := _packets(10.0, rng)
	# two halves, one world: each camera sees the world, the real path, and its own runner
	var ui := CanvasLayer.new()
	ui.layer = 120
	add_child(ui)
	var box := HBoxContainer.new()
	box.set_anchors_preset(Control.PRESET_FULL_RECT)
	box.add_theme_constant_override("separation", 4)
	ui.add_child(box)
	var cams := []
	var halves := [["Before: 20 a second, straight lines", 1 << 2], ["Now: 10 a second, along a curve", 1 << 3]]
	for h in halves:
		var c := SubViewportContainer.new()
		c.stretch = true
		c.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		box.add_child(c)
		var vp := SubViewport.new()
		c.add_child(vp)
		var cam := Camera3D.new()
		cam.fov = 70.0
		cam.cull_mask = 1 | (1 << 1) | int(h[1])
		vp.add_child(cam)
		cams.append(cam)
		var lab := Label.new()
		lab.text = h[0]
		lab.add_theme_font_size_override("font_size", 22)
		lab.add_theme_color_override("font_outline_color", Color.BLACK)
		lab.add_theme_constant_override("outline_size", 6)
		lab.position = Vector2(16, 12)
		c.add_child(lab)
	var real := _runner(Color(1, 1, 1, 1), 1 << 1)
	var r_old := _runner(Color("#ffd21f"), 1 << 2)
	var r_new := _runner(Color("#7ee8dc"), 1 << 3)
	await get_tree().process_frame
	_layers(real, 1 << 1)
	_layers(r_old, 1 << 2)
	_layers(r_new, 1 << 3)
	var cam_pos := Vector3.ZERO
	var err := [0.0, 0.0, 0.0, 0.0]  ## sum and worst, before and now (m from the real path)
	var frames := int(secs * FPS)
	var dt := 1.0 / FPS
	for f in frames:
		var at := from_s * 1000.0 + f * 1000.0 / FPS  # (the moment on the friend's screen, ms of the run)
		# what each has received by then, and where it draws the friend (its own delay behind)
		# (both drawn at the same moment, so the real path lines up in both halves)
		var td := at - LATENCY_MS - Coop.DELAY_MS
		var s_old := Coop.sample(_got(old, at), td, false)
		var s_new := Coop.sample(_got(now, at), td)
		var tr := _truth_at(td)
		# (chase: behind and above where the friend really is, the same for both halves)
		var back := Vector3(sin(float(tr["yaw"])), 0, cos(float(tr["yaw"])))
		var want := (tr["pos"] as Vector3) + back * 4.2 + Vector3.UP * 2.0
		cam_pos = want if f == 0 else cam_pos.lerp(want, 0.08)
		for cam in cams:
			(cam as Camera3D).global_position = cam_pos
			(cam as Camera3D).look_at((tr["pos"] as Vector3) + Vector3.UP * 1.0)
		real.show_at(tr, cams[1], dt)
		var eo := (s_old["pos"] as Vector3).distance_to(tr["pos"])
		var en := (s_new["pos"] as Vector3).distance_to(tr["pos"])
		err = [err[0] + eo, maxf(err[1], eo), err[2] + en, maxf(err[3], en)]
		r_old.show_at(s_old, cams[0], dt)
		r_new.show_at(s_new, cams[1], dt)
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_jpg("%s/f_%05d.jpg" % [out, f], 0.88)
	print("FRAMES %d" % frames)
	print("OFF THE REAL PATH: before avg %.1f cm worst %.1f cm; now avg %.1f cm worst %.1f cm" % [err[0] / frames * 100.0, err[1] * 100.0, err[2] / frames * 100.0, err[3] * 100.0])
	get_tree().quit()


func _record() -> void:
	var p := level.player
	truth.append([truth.size() * 1000.0 / 120.0, p.global_position, p.yaw, GhostCodec.state_byte(p.move_state, p.crouched, Dims.dim())])


## The packets sent `hz` times a second, each with the time it lands (late, a little wobble).
func _packets(hz: float, rng: RandomNumberGenerator) -> Array:
	var out := []
	var step := 120.0 / hz
	var k := 0.0
	while int(k) < truth.size():
		var tk: Array = truth[int(k)]
		out.append([tk, float(tk[0]) + LATENCY_MS + rng.randf_range(-JITTER_MS, JITTER_MS)])
		k += step
	return out


## The packets landed by `at` (the unreliable channel drops ones older than the newest).
func _got(pk: Array, at: float) -> Array:
	var buf := []
	for e in pk:
		if float(e[1]) <= at and (buf.is_empty() or float(e[0][0]) > float(buf[-1][0])):
			buf.append(e[0])
	return buf.slice(maxi(buf.size() - 40, 0))


func _truth_at(ms: float) -> Dictionary:
	var i := clampi(int(ms * 120.0 / 1000.0), 0, truth.size() - 2)
	var w := clampf(ms * 120.0 / 1000.0 - i, 0.0, 1.0)
	var a: Array = truth[i]
	var b: Array = truth[i + 1]
	return {"pos": (a[1] as Vector3).lerp(b[1], w), "yaw": lerp_angle(float(a[2]), float(b[2]), w), "state": int(b[3] if w > 0.5 else a[3]),
		"vel": ((b[1] as Vector3) - (a[1] as Vector3)) * 120.0, "done": false}


func _runner(tint: Color, _layer: int) -> GhostRunner:
	var r := GhostRunner.new()
	r.tint = tint
	level.add_child(r)
	return r


func _layers(n: Node, layer: int) -> void:
	if n is VisualInstance3D:
		(n as VisualInstance3D).layers = layer
	for c in n.get_children():
		_layers(c, layer)
