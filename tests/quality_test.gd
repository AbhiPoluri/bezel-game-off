extends Node
## Quality (scripts/ui/quality.gd): Auto steps down a level when a run's median frame is slow
## (and only then), each level reaches the screen, a fixed pick holds, and picking Auto again
## starts over. Uses its own settings file.
##   godot --headless --path . res://tests/test_main.tscn -- --test=quality

var t := T.new("quality")


func _ready() -> void:
	await get_tree().process_frame
	Settings.path = "user://quality_test_settings.cfg"
	var root := get_tree().root
	Settings.set_value("video/render_scale", 1.0)
	Settings.set_value("video/quality", "high")
	Settings.set_value("video/quality", "auto")
	t.check("auto starts at High", Quality.level_name() == "High", Quality.level_name())
	t.check("High is 4x MSAA, no FXAA", root.msaa_3d == Viewport.MSAA_4X and root.screen_space_aa == Viewport.SCREEN_SPACE_AA_DISABLED)
	for i in 200:
		Quality.feed(16.7)
	t.check("smooth frames keep High", Quality.level_name() == "High", Quality.level_name())
	Quality.reset_window()
	for i in 90:
		Quality.feed(25.0)
	t.check("slow frames step to Medium", Quality.level_name() == "Medium", Quality.level_name())
	t.check("Medium is 2x MSAA", root.msaa_3d == Viewport.MSAA_2X)
	Quality.reset_window()
	for i in 90:
		Quality.feed(25.0)
	t.check("then Low: FXAA, no MSAA", Quality.level_name() == "Low" and root.msaa_3d == Viewport.MSAA_DISABLED
		and root.screen_space_aa == Viewport.SCREEN_SPACE_AA_FXAA)
	Quality.reset_window()
	for i in 600:
		Quality.feed(40.0)
	t.check("it bottoms out at Lowest", Quality.level_name() == "Lowest", Quality.level_name())
	t.check("Lowest draws 70% of the pixels", is_equal_approx(root.scaling_3d_scale, 0.7), str(root.scaling_3d_scale))
	Settings.set_value("video/render_scale", 0.8)
	t.check("on top of the Render scale slider", is_equal_approx(root.scaling_3d_scale, 0.56), str(root.scaling_3d_scale))
	Settings.set_value("video/render_scale", 1.0)
	Settings.set_value("video/quality", "high")
	for i in 200:
		Quality.feed(40.0)
	t.check("a fixed pick holds", Quality.level_name() == "High" and root.msaa_3d == Viewport.MSAA_4X)
	Settings.set_value("video/quality", "auto")
	t.check("Auto again starts over", Quality.level_name() == "High", Quality.level_name())
	# (owner 2026-11-30: back up when frames are fast; a step up that doesn't hold ends the steps up)
	Quality.set("_no_up", false)
	Quality.set("_up_at", 0)
	Quality.reset_window()
	for i in 90:
		Quality.feed(25.0)
	t.check("slow again: Medium", Quality.level_name() == "Medium", Quality.level_name())
	Quality.reset_window()
	Quality.set("_settle", 0.0)
	for i in 1100:
		Quality.feed(6.0)
	t.check("three fast windows step back up to High", Quality.level_name() == "High", Quality.level_name())
	Quality.reset_window()
	Quality.set("_settle", 0.0)
	for i in 90:
		Quality.feed(25.0)
	t.check("too slow after stepping up: down again", Quality.level_name() == "Medium", Quality.level_name())
	Quality.reset_window()
	Quality.set("_settle", 0.0)
	for i in 3000:
		Quality.feed(6.0)
	t.check("...and it stays down this session", Quality.level_name() == "Medium", Quality.level_name())
	DirAccess.remove_absolute(ProjectSettings.globalize_path("user://quality_test_settings.cfg"))
	t.finish(get_tree())
