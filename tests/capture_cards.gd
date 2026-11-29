extends Node
## The story card and a blocking tutorial tip (not a test): godot --path . res://tests/capture_cards.tscn
var level: Level

func _shot(n: String) -> void:
	for i in 10:
		await get_tree().process_frame
	get_viewport().get_texture().get_image().save_png("res://qa/out/intro/%s.png" % n)

func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	DirAccess.make_dir_recursive_absolute("res://qa/out/intro")
	DirAccess.remove_absolute(ProjectSettings.globalize_path("user://tips.json"))
	Level.intro_seen = false
	level = load("res://levels/route1.tscn").instantiate()
	add_child(level)
	level.player.manual = true
	await get_tree().create_timer(0.6).timeout
	await _shot("g_card_dispatch")
	level.menu._card_next()
	await _shot("h_card_wren")
	level.menu._card_next()
	level.menu._card_next()
	await get_tree().create_timer(6.5).timeout
	# The jump tip: stand on its trigger.
	level.player.manual = false
	level.player.reset_full(Vector3(0, 0.05, -20.2), 0.0, 0)
	level.player.velocity = Vector3(0, 0, -7)
	for i in 30:
		await get_tree().process_frame
	await _shot("i_tip_jump")
	# The speed licences card at the top of the slide.
	level.tutorial._finish()
	level.player.reset_full(Vector3(0, 1.55, -150.4), 0.0, 0)
	level.player.velocity = Vector3(0, 0, -8)
	for i in 30:
		await get_tree().process_frame
	await _shot("j_tip_bands")
	get_tree().quit()
