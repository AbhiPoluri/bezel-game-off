extends Node
## Non-box map pieces (MapBuilder.shape_node: sweep, extrude, cyl): they're solid where they
## look solid. Drop a player onto each and it lands on its top.

var t := T.new("shapes")


func _ready() -> void:
	var m := {"name": "shapes_t", "look": "city", "story": "", "spawn": {"pos": [0.0, 0.05, 30.0], "yaw": 0.0}, "pieces": [
		{"id": "p1", "kind": "block", "pos": [0.0, -0.5, 30.0], "size": [6.0, 1.0, 6.0], "rot": [0.0, 0.0, 0.0], "band": -1, "surface": "concrete"},
		# an S-curved 2 m beam, its top at y 4 (the path is the top; the profile hangs below it)
		{"id": "p2", "kind": "sweep", "pos": [0.0, 4.0, 0.0], "pts": [[0.0, 0.0, 0.0], [5.0, 0.0, -10.0], [0.0, 0.0, -20.0], [-5.0, 0.0, -30.0]],
			"profile": [[-1.0, 0.0], [1.0, 0.0], [1.0, -1.0], [-1.0, -1.0]], "smooth": true, "rot": [0.0, 0.0, 0.0], "band": -1, "surface": "concrete"},
		# a round cap, top at y 3
		{"id": "p3", "kind": "cyl", "pos": [20.0, 2.5, 0.0], "radius": 2.0, "height": 1.0, "rot": [0.0, 0.0, 0.0], "band": -1, "surface": "concrete"},
		# a slab outline extruded 4 m, top at y 2
		{"id": "p4", "kind": "extrude", "pos": [40.0, 0.0, 0.0], "profile": [[-2.0, 1.0], [2.0, 1.0], [2.0, 2.0], [-2.0, 2.0]], "depth": 4.0,
			"rot": [0.0, 0.0, 0.0], "band": -1, "surface": "concrete"},
		# a loft: 6 m wide, narrowing to a 2 m beam that curves, top at y 5
		{"id": "p5", "kind": "loft", "pos": [60.0, 5.0, 0.0], "pts": [[0.0, 0.0, 0.0], [0.0, 0.0, -8.0], [4.0, 0.0, -16.0], [4.0, 0.0, -26.0]],
			"w": [6.0, 6.0, 2.0, 2.0], "h": [2.0, 2.0, 1.0, 1.0], "round": 0.3, "rot": [0.0, 0.0, 0.0], "band": -1, "surface": "concrete"}]}
	var lv := MapBuilder.build(m)
	lv.headless = true
	add_child(lv)
	var p := lv.player
	var sim := Sim.new(get_tree()).use_player(p)
	await sim.settle(10)
	for c in [[Vector3(5.0 * 0.0 + 3.75, 7.0, -10.0), 4.0, "the S-curved beam (at its bend)"], [Vector3(0.0, 7.0, -20.0), 4.0, "the S-curved beam (mid)"],
			[Vector3(20.0, 6.0, 0.0), 3.0, "the round cap"], [Vector3(40.0, 5.0, -2.0), 2.0, "the extruded slab, 2 m back from its face"],
			[Vector3(40.0, 5.0, 2.0), -99.0, "nothing in front of the extruded slab's face"],
			[Vector3(62.4, 8.0, -4.0), 5.0, "the loft, near the edge of its wide end"], [Vector3(64.0, 8.0, -22.0), 5.0, "the loft's narrow curved beam"],
			[Vector3(66.0, 8.0, -22.0), -99.0, "beside the loft's narrow beam (it narrowed)"]]:
		sim.place(c[0], 0.0, Vector3.ZERO, 0)
		var low := {"y": 99.0}
		await sim.run(150, func(pl, _k):
			low["y"] = minf(low["y"], pl.global_position.y)
			return PlayerInput.make(0, 0), func(_pl): return false)
		var want: float = c[1]
		var y: float = p.global_position.y if want_landing(want) else float(low["y"])
		var ok := (y < -5.0) if want < -50.0 else absf(y - want) < 0.15
		t.check("%s: lands at %.2f (want %s)" % [c[2], y, "a fall" if want < -50.0 else str(want)], ok)
	t.finish(get_tree())


static func want_landing(w: float) -> bool:
	return w > -50.0
