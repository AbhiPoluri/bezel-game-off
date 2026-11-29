extends Node
## Hats on a moving runner (not a test; owner 2026-11-24: "hats on a moving runner: not checked"):
## a GhostRunner wearing each hat runs a circle on a plain floor with a jump now and then, a chase
## camera behind; every Nth frame saved per hat, so the springy parts, the propeller and the fit can
## be watched. Nothing's saved.
##   godot --path . --resolution 1280x720 --fixed-fps 30 res://tests/capture_hats.tscn [-- --hats=hat_halo,hat_propeller_beanie --out=<dir> --secs=4 --every=2]

const R := 6.0  ## m, the circle
const SPEED := 6.5  ## m/s


func _ready() -> void:
	var out := "res://qa/out/hats_moving"
	var hats := ["hat_beanie", "hat_backwards_cap", "hat_headphones", "hat_bandana", "hat_bucket_hat", "hat_party_hat", "hat_bear_beanie",
		"hat_antennae", "hat_cat_ears", "hat_frog_hat", "hat_traffic_cone", "hat_propeller_beanie", "hat_halo", "hat_cat_ears_glow"]
	var secs := 4.0
	var every := 2
	var close := false
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.substr(6)
		elif a.begins_with("--hats="):
			hats = Array(a.substr(7).split(","))
		elif a.begins_with("--secs="):
			secs = float(a.substr(7))
		elif a.begins_with("--every="):
			every = int(a.substr(8))
		elif a == "--close":
			close = true
	DirAccess.make_dir_recursive_absolute(out)
	Menu.booted = true
	Boards.api = ""
	# a plain lit floor
	var env := WorldEnvironment.new()
	var e := Environment.new()
	e.background_mode = Environment.BG_COLOR
	e.background_color = Color(0.32, 0.34, 0.37)
	e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	e.ambient_light_color = Color(0.7, 0.72, 0.76)
	e.ambient_light_energy = 0.7
	env.environment = e
	add_child(env)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-50, 30, 0)
	sun.light_energy = 1.3
	sun.shadow_enabled = true
	add_child(sun)
	var floor_mi := MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(60, 60)
	floor_mi.mesh = pm
	var fm := StandardMaterial3D.new()
	fm.albedo_color = Color(0.45, 0.46, 0.48)
	floor_mi.material_override = fm
	add_child(floor_mi)
	var cam := Camera3D.new()
	cam.fov = 55.0
	add_child(cam)
	cam.make_current()
	# the gear glow (the rarest hats light up in it): Rush's colour, flaring now and then
	RenderingServer.global_shader_parameter_set("bz_gear_glow", Vector4(0.56, 0.33, 1.0, 0.0))
	var dt := 1.0 / 30.0
	for hid in hats:
		var r := GhostRunner.new()
		r.tint = Tuning.band_color(2)
		add_child(r)
		await get_tree().process_frame
		r.set_cosmetics({"glove": "", "hat": hid})
		if close:
			# (as replays show runners: never faded near the camera)
			var gm: ShaderMaterial = r.get("_mat")
			gm.set_shader_parameter("near_fade", 0.0)
			gm.set_shader_parameter("far_fade", 0.01)
			gm.set_shader_parameter("alpha", 0.8)
		var t := 0.0
		var n := 0
		var dir := out.path_join(String(hid).trim_prefix("hat_"))
		DirAccess.make_dir_recursive_absolute(dir)
		while t < secs:
			var ang := t * SPEED / R
			var pos := Vector3(cos(ang) * R, 0.0, sin(ang) * R)
			var tangent := Vector3(-sin(ang), 0.0, cos(ang))
			# a jump every 2 s (0.6 s in the air)
			var jt := fmod(t, 2.0)
			var air := jt > 1.2 and jt < 1.8
			if air:
				var k := (jt - 1.2) / 0.6
				pos.y = 4.0 * 0.9 * k * (1.0 - k)
			var state := GhostCodec.state_byte(Player.Move.AIR if air else Player.Move.GROUND, false, 2)
			var yaw := atan2(-tangent.x, -tangent.z)
			r.show_at({"pos": pos, "yaw": yaw, "state": state, "vel": tangent * SPEED}, cam, dt)
			# the chase camera: behind and above, looking at the head
			var head := pos + Vector3(0, 1.55, 0)
			var side := tangent.cross(Vector3.UP)
			var eye := head - tangent * 2.6 + Vector3(0, 0.9, 0) + side * 0.8 if not close \
				else head + tangent * 0.9 - side * 1.1 + Vector3(0, 0.25, 0)  # (close: ahead and to the side, the face and the hat)
			cam.look_at_from_position(eye, head + Vector3(0, 0.1, 0), Vector3.UP)
			RenderingServer.global_shader_parameter_set("bz_gear_glow", Vector4(0.56, 0.33, 1.0, maxf(0.0, 1.0 - fmod(t, 2.0) * 2.0)))
			await RenderingServer.frame_post_draw
			if n % every == 0:
				get_viewport().get_texture().get_image().save_png(dir.path_join("f_%03d.png" % (n / every)))
			n += 1
			t += dt
			await get_tree().process_frame
		r.queue_free()
		print("HAT %s: %d frames" % [hid, n])
	print("SHOTS done")
	get_tree().quit()
