extends Node3D
## The collection drone, close up (not a test): godot --path . res://tests/capture_drone.tscn
func _ready() -> void:
	var env := WorldEnvironment.new()
	env.environment = Environment.new()
	env.environment.background_mode = Environment.BG_COLOR
	env.environment.background_color = Color("#2a3238")
	env.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.environment.ambient_light_color = Color(0.6, 0.65, 0.7)
	add_child(env)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-35, 30, 0)
	add_child(sun)
	var cam := Camera3D.new()
	cam.position = Vector3(3.2, -1.6, 4.2)
	add_child(cam)
	cam.look_at(Vector3(0, 0, 0))
	var d := SearchDrone.new()
	add_child(d)
	d.visible = true
	for i in 8:
		await get_tree().process_frame
	DirAccess.make_dir_recursive_absolute("res://qa/out/intro")
	get_viewport().get_texture().get_image().save_png("res://qa/out/intro/drone.png")
	get_tree().quit()
