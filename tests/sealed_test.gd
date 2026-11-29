extends Node
## Route 2 is sealed (owner: "there's holes in the map I can jump out"). The map is carved out
## of solid rock (tools/gen_route2_map.py writes every carve to tests/route2_cuts.json); from
## points inside every carve, from the floor to jumping height, rays up, sideways and diagonally
## up must hit the rock. A ray that gets away is a hole.

var t := T.new("sealed")


func _ready() -> void:
	var m = JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/route2.json"))
	var level := MapBuilder.build(m)
	level.headless = true
	add_child(level)
	for i in 6:
		await get_tree().physics_frame
	# The map's own carves (not the generator's list: the owner edits the map in the editor, and a
	# carve they deleted is rock now).
	var cuts := []
	for pc in m["pieces"]:
		if pc["kind"] == "carve":
			var r := MapData.v3(pc.get("rot", [0, 0, 0])) * (PI / 180.0)
			cuts.append({"c": pc["pos"], "size": pc["size"], "rot": [r.x, r.y], "name": pc.get("id", "")})
	var space := level.get_world_3d().direct_space_state
	var dirs := [Vector3.UP, Vector3.LEFT, Vector3.RIGHT, Vector3.FORWARD, Vector3.BACK,
		Vector3(-1, 1, 0).normalized(), Vector3(1, 1, 0).normalized(), Vector3(0, 1, -1).normalized(), Vector3(0, 1, 1).normalized()]
	var holes := []
	var probes := 0
	for c in cuts:
		var size := Vector3(c["size"][0], c["size"][1], c["size"][2])
		var xf := Transform3D(Basis.from_euler(Vector3(c["rot"][0], c["rot"][1], 0.0)), Vector3(c["c"][0], c["c"][1], c["c"][2]))
		var nx := maxi(1, int(size.x / 3.0))
		var nz := maxi(1, int(size.z / 3.0))
		for i in nx + 1:
			for k in nz + 1:
				for hy in [0.6, 2.0]:
					if hy > size.y - 0.4:
						continue
					var local := Vector3(-size.x * 0.5 + size.x * (0.1 + 0.8 * i / nx), -size.y * 0.5 + hy, -size.z * 0.5 + size.z * (0.05 + 0.9 * k / nz))
					var p: Vector3 = xf * local
					probes += 1
					for d in dirs:
						var q := PhysicsRayQueryParameters3D.create(p, p + d * 1500.0, Dims.COMMON_LAYER_BIT)
						if space.intersect_ray(q).is_empty():
							holes.append("%s in %s dir %s" % [p, c["name"], d])
							break
	t.check("route2: no way out (%d probes)" % probes, holes.is_empty() and probes > 500, "%d escapes, first: %s" % [holes.size(), holes.slice(0, 6)])
	t.finish(get_tree())
