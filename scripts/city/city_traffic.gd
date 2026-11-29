class_name CityTraffic
extends Node3D
## Flying traffic: lanes of hover cars (assets/props/city/hover_car.glb) streaming between two
## points and wrapping round. Visual only, driven by wall-clock time, never by the sim.
## lanes: [{a: Vector3, b: Vector3, n: int, speed: float (m/s)}]

@export var lanes: Array = []

var _cars: Array = []  ## [node, lane index, phase 0..1]


func _ready() -> void:
	var path := "res://assets/props/city/hover_car.glb"
	if not ResourceLoader.exists(path):
		return
	var car: PackedScene = load(path)
	var rng := RandomNumberGenerator.new()
	rng.seed = 5
	for li in lanes.size():
		var lane: Dictionary = lanes[li]
		var n: int = int(lane.get("n", 4))
		for k in n:
			var c: Node3D = car.instantiate()
			CityDeco._matte(c)
			add_child(c)
			_cars.append([c, li, (k + rng.randf_range(-0.3, 0.3)) / n])


func _process(_dt: float) -> void:
	var t := Time.get_ticks_msec() / 1000.0
	for e in _cars:
		var lane: Dictionary = lanes[e[1]]
		var a: Vector3 = lane["a"]
		var b: Vector3 = lane["b"]
		var span := a.distance_to(b)
		var f := fposmod(float(e[2]) + t * float(lane.get("speed", 20.0)) / span, 1.0)
		var node: Node3D = e[0]
		node.position = a.lerp(b, f) + Vector3.UP * sin(t * 0.7 + float(e[2]) * 20.0) * 0.4
		node.look_at(node.position + (a - b), Vector3.UP)  # the model's front is +Z
