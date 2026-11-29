extends Node
## Flings (gear_rules.gd): stand the runner on each fling morph (its middle and near each end, for
## see-saws), shift so it moves, and report whether a fling fired and the speed it threw at.
##   godot --headless --fixed-fps 120 --path . res://tests/fling_test.tscn -- --map=city_8155_gear
func _ready() -> void:
	var map_name := "city_8155_gear"
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--map="):
			map_name = a.substr(6)
	var m = JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/%s.json" % map_name))
	Menu.booted = true
	var lv := MapBuilder.build(m)
	lv.headless = true
	add_child(lv)
	for i in 10:
		await get_tree().physics_frame
	var gr = lv.find_children("*", "", true, false).filter(func(n): return n.get("flings") != null)[0]
	for mo in gr.morphs:
		if not bool(mo.get("fling", false)):
			continue
		var poses: Dictionary = mo["poses"]
		var gears := poses.keys()
		gears.sort()
		var half: Vector3 = mo["size"] * 0.5
		var along := Vector3(half.x, 0, 0) if half.x >= half.z else Vector3(0, 0, half.z)
		for spot in [-0.8, 0.0, 0.8]:
			var local: Vector3 = along * float(spot) + Vector3(0, half.y, 0)
			for i in gears.size():
				for j in gears.size():
					if i == j:
						continue
					var a: int = gears[i]
					var b: int = gears[j]
					var ta: Vector3 = (poses[a] as Transform3D) * local
					var tb: Vector3 = (poses[b] as Transform3D) * local
					if ta.distance_to(tb) < 0.5:
						continue
					await _try(lv, gr, mo, a, b, local, half, spot, ta.distance_to(tb))
	get_tree().quit()


func _try(lv: Level, gr, mo: Dictionary, a: int, b: int, local: Vector3, half: Vector3, spot: float, moves: float) -> void:
	Dims.reset(a)
	Dims.reset_to.emit(a)
	for k in 30:
		await get_tree().physics_frame
	var top: Vector3 = (mo["body"] as Node3D).global_transform * local
	lv.player.reset_full(top + Vector3(0, 0.05, 0), 0.0, a)
	for k in 20:
		await get_tree().physics_frame
	var lo: Vector3 = (mo["body"] as Node3D).global_transform.affine_inverse() * lv.player.global_position
	var on: bool = lv.player.is_on_floor() and absf(lo.y - half.y) < 0.4
	var f0: int = gr.flings
	Dims.state.dim = b
	Dims.notify(DimState.Event.MANUAL_UP if b > a else DimState.Event.MANUAL_DOWN, a)
	var peak := 0.0
	var peak_up := 0.0
	var peak_h := 0.0
	for k in 90:
		await get_tree().physics_frame
		var v: Vector3 = lv.player.velocity
		peak = maxf(peak, v.length())
		peak_up = maxf(peak_up, v.y)
		peak_h = maxf(peak_h, Vector2(v.x, v.z).length())
	print("FLING %-22s spot %+.1f %d->%d  on it %s  moves %.1f m  flings +%d  up %.1f m/s  sideways %.1f m/s" % [
		mo["id"], spot, a, b, on, moves, gr.flings - f0, peak_up, peak_h])
