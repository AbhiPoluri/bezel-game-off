extends Node
## The dive across a scene change (owner 2026-11-26, mockup t_dive): from the title, Solo, Random
## city, Run: the ring holds over the load, then its glass opens onto the new city and the HUD comes
## in. Starts the game, drives it from the root (the scene changes under it), and screenshots every
## 0.1 s to qa/out/bezel/dive_scene/. Windowed:
##   godot --path . --resolution 1920x1080 res://tests/capture_dive.tscn

const OUT := "res://qa/out/bezel/dive_scene"


func _ready() -> void:
	var r := Driver.new()
	get_tree().root.add_child.call_deferred(r)
	get_tree().change_scene_to_file.call_deferred(String(ProjectSettings.get_setting("application/run/main_scene")))


class Driver extends Node:
	func _ready() -> void:
		process_mode = Node.PROCESS_MODE_ALWAYS
		DirAccess.make_dir_recursive_absolute(OUT)
		Boards.api = ""
		await get_tree().create_timer(5.0).timeout
		var m := _menu()
		if m == null:
			print("DIVE no menu")
			get_tree().quit()
			return
		m.open_title()
		await get_tree().create_timer(0.6).timeout
		m.call("_title_to_levels")
		await get_tree().create_timer(1.6).timeout
		m.call("_set_tab", "all")
		m.set("_route_sel", int(m.call("_route_of", Menu.RANDOM_CITY)))
		m.call("_build_routes")
		await get_tree().create_timer(1.0).timeout
		await _shot("00_levels")
		m.call("_start_route", int(m.call("_route_of", Menu.RANDOM_CITY)))
		var t0 := Time.get_ticks_msec()
		var n := 1
		while Time.get_ticks_msec() - t0 < 9000:
			await get_tree().create_timer(0.1, true, false, true).timeout
			var dv := false
			for c in get_tree().root.get_children():
				dv = dv or c is BezelDive
			var ld := get_node_or_null(^"/root/Loading")
			await _shot("%02d_%05d_%s%s" % [n, Time.get_ticks_msec() - t0, "dive" if dv else "nodive", "_load" if ld and bool(ld.call("is_up")) else ""])
			n += 1
		print("DIVE DONE")
		get_tree().quit()

	func _menu() -> Menu:
		var cs := get_tree().current_scene
		if cs == null:
			return null
		var lv: Level = cs if cs is Level else null
		if lv == null:
			var f := cs.find_children("*", "Level", true, false)
			lv = f[0] if not f.is_empty() else null
		return lv.menu if lv else null

	func _shot(nm: String) -> void:
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png("%s/%s.png" % [OUT, nm])
