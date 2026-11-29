class_name GlovePreview
extends SubViewport
## The glove on a hand, for the Locker (owner 2026-11-24: "show a model instead of the palette"): the
## courier's left arm alone in its own little world under studio lights, the camera on the hand.
## turn: the live one in the detail panel turns the hand palm to back; thumb(): pictures for the
## grid, each glove rendered once and kept.

var rig: CourierRig
var turn := true
var _cam: Camera3D
var _hand := -1
var _t := 0.0
var _glove := "~"

static var _maker: GlovePreview
static var _cache := {}  ## glove id -> ImageTexture
static var _queue: Array = []
static var _busy := false


func _init(px := Vector2i(360, 360)) -> void:
	size = px
	own_world_3d = true
	transparent_bg = true
	msaa_3d = Viewport.MSAA_4X
	render_target_update_mode = SubViewport.UPDATE_ALWAYS


func _ready() -> void:
	var root := Node3D.new()
	add_child(root)
	rig = CourierRig.new(root)
	rig.show_only(["arm_l"])
	RenderMatch.own_lights(root)  # (its own unshadowed lights here, never the moon's pass)
	_hand = rig.skel.find_bone("LeftHand")
	_pose()
	_cam = Camera3D.new()
	_cam.fov = 30.0
	_cam.near = 0.01
	add_child(_cam)
	for l in [[Vector3(-35, 200, 0), Color(1.0, 0.97, 0.92), 1.5], [Vector3(-5, 140, 0), Color(0.85, 0.9, 1.0), 0.6],
			[Vector3(-25, -15, 0), Color.WHITE, 0.8], [Vector3(-60, 30, 0), Color.WHITE, 0.7]]:
		var d := DirectionalLight3D.new()
		d.rotation_degrees = l[0]
		d.light_color = l[1]
		d.light_energy = l[2]
		add_child(d)
	var we := WorldEnvironment.new()
	var env := Environment.new()
	env.background_mode = Environment.BG_CLEAR_COLOR
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.62, 0.64, 0.68)
	env.ambient_light_energy = 0.6
	we.environment = env
	add_child(we)
	_frame(0.0)


func _pose() -> void:
	rig.pose_fingers("Left", [0.32, 0.2, 0.26, 0.33, 0.42], 0.85)


func set_glove(id: String) -> void:
	if id == _glove or rig == null:
		return
	_glove = id
	CourierRig.set_glove(rig.root, Cosmetics.ITEMS.get(id, {}) if id != "" else {})


## The camera on the hand: `a` degrees round the fingers' line (0 the back of the hand, 180 the palm).
func _frame(a: float) -> void:
	var g := rig.skel.global_transform * rig.skel.get_bone_global_pose(_hand)
	var b := g.basis.orthonormalized()
	var along := b.y  # toward the fingers
	var back := b.z
	var centre := g.origin + along * 0.075
	var dir := back.rotated(along, deg_to_rad(a))
	var eye := centre + dir * 0.5 + along * 0.05 + b.x * 0.06
	_cam.look_at_from_position(eye, centre, along)


func _process(dt: float) -> void:
	if not turn or rig == null:
		return
	_t += dt
	_pose()
	_frame(-25.0 + 105.0 * (0.5 - 0.5 * cos(_t * 0.9)))


## A picture of glove `id` on the hand (filled in a frame or two later; the same texture after).
static func thumb(id: String) -> Texture2D:
	if _cache.has(id):
		return _cache[id]
	var img := Image.create(160, 160, false, Image.FORMAT_RGBA8)
	var tex := ImageTexture.create_from_image(img)
	_cache[id] = tex
	if DisplayServer.get_name() == "headless":
		return tex
	_queue.append(id)
	if _maker == null or not is_instance_valid(_maker):
		_maker = GlovePreview.new(Vector2i(160, 160))
		_maker.turn = false
		(Engine.get_main_loop() as SceneTree).root.add_child.call_deferred(_maker)
	if not _busy:
		_render_queue.call_deferred()
	return tex


static func _render_queue() -> void:
	if _busy:
		return
	_busy = true
	var tree := Engine.get_main_loop() as SceneTree
	while not _queue.is_empty():
		if _maker == null or not _maker.is_inside_tree() or _maker.rig == null:
			await tree.process_frame
			continue
		var id: String = _queue.pop_front()
		_maker.set_glove(id)
		_maker._pose()
		_maker._frame(-28.0)
		await RenderingServer.frame_post_draw
		await RenderingServer.frame_post_draw
		var img := _maker.get_texture().get_image()
		if img:
			(_cache[id] as ImageTexture).set_image(img)
	_busy = false
