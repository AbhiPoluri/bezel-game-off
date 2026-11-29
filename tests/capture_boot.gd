extends Node
## The game as it boots (not a test): the main scene loaded the way the game starts it (no
## Menu.booted shortcut), frames of the title as it comes up, to see the run's HUD isn't behind it.
##   godot --path . --resolution 1280x720 res://tests/capture_boot.tscn [-- --out=<dir>]

func _ready() -> void:
	var out := "res://qa/out/weekly"
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.substr(6)
	DirAccess.make_dir_recursive_absolute(out)
	Boards.api = ""  # (offline: the title doesn't ask the boards)
	var main: PackedScene = load(String(ProjectSettings.get_setting("application/run/main_scene")))
	var lv: Node = main.instantiate()
	add_child(lv)
	# (the game opens the title deferred from the level's _ready when it's the current scene: here it's
	# a child, so the same call, the same way: the HUD's made first, level.gd)
	lv.get("menu").call_deferred("open_title")
	for t in [1.0, 3.0, 6.0]:
		await get_tree().create_timer(t if t == 1.0 else 2.0 if t == 3.0 else 3.0, true, false, true).timeout
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png("%s/boot_%ds.png" % [out, int(t)])
		print("SHOT boot_%ds" % int(t))
	get_tree().quit()
