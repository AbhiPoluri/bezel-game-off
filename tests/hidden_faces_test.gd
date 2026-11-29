extends Node
## HiddenFaces (scripts/maps/hidden_faces.gd): only faces no camera can see are hidden.
##   godot --headless --path . res://tests/test_main.tscn -- --test=hidden_faces

var t := T.new("hidden_faces")

# face bits: 0 +x, 1 -x, 2 +y, 3 -y, 4 +z, 5 -z
const PX := 1
const NX := 2
const PY := 4
const NY := 8


func _b(pos: Array, size: Array, yaw := 0.0, pitch := 0.0) -> Dictionary:
	return {"kind": "block", "pos": pos, "size": size, "rot": [pitch, yaw, 0.0]}


func _ready() -> void:
	var base := _b([0, 5, 0], [10, 10, 10])
	var top := _b([0, 12, 0], [6, 4, 6])  # sits on base: base's top only partly covered
	var lid := _b([30, 5, 0], [10, 10, 10])
	var cap := _b([30, 12.5, 0], [10, 5, 10])  # the same footprint: lid's top is fully covered
	var left := _b([60, 5, 0], [10, 10, 10])
	var right := _b([70, 5, 0], [10, 10, 10])  # touching side by side
	var short := _b([90, 3, 0], [10, 6, 10])
	var tall := _b([100, 5, 0], [10, 10, 10])  # taller neighbour: its -x face only partly covered
	var r0 := _b([200, 5, 200], [8, 10, 8], 33.0)
	var r1 := _b([200, 12.5, 200], [8, 5, 8], 33.0)  # a turned stack
	var tilt := _b([0, 30, 0], [4, 4, 4], 0.0, 15.0)
	var all := [base, top, lid, cap, left, right, short, tall, r0, r1, tilt]
	var hf := HiddenFaces.new(all, all)
	var m := func(p): return hf.mask(p)
	t.check("a partly covered top stays", (m.call(base) & PY) == 0, str(m.call(base)))
	t.check("the block on it hides its own bottom", (m.call(top) & NY) != 0, str(m.call(top)))
	t.check("a fully covered top is hidden", (m.call(lid) & PY) != 0, str(m.call(lid)))
	t.check("touching walls hide each other", (m.call(left) & PX) != 0 and (m.call(right) & NX) != 0)
	t.check("their outer walls stay", (m.call(left) & NX) == 0 and (m.call(right) & PX) == 0)
	t.check("a taller neighbour's wall above the roof stays", (m.call(tall) & NX) == 0, str(m.call(tall)))
	t.check("the short one's wall against it is hidden", (m.call(short) & PX) != 0, str(m.call(short)))
	t.check("a turned stack hides its seam", (m.call(r0) & PY) != 0 and (m.call(r1) & NY) != 0)
	t.check("a tilted block is never masked", m.call(tilt) == 0)
	t.check("an open bottom stays (a fall can pass under it)", (m.call(left) & NY) == 0, str(m.call(left)))
	t.check("a window inside a neighbour is skipped", not hf.window_ok(Vector3(65.03, 5, 0), Vector3.RIGHT, Vector3(0, 0, 0.5), Vector3(0, 0.8, 0)))
	t.check("a window on an open wall is drawn", hf.window_ok(Vector3(54.97, 5, 0), Vector3.LEFT, Vector3(0, 0, 0.5), Vector3(0, 0.8, 0)))
	t.check("a window half over a lower neighbour's roof is drawn",
		hf.window_ok(Vector3(94.97, 6.0, 0), Vector3.LEFT, Vector3(0, 0, 0.5), Vector3(0, 0.8, 0)))
	# A real city: the job judges window cells a little per frame (window_keep); the meshes must
	# come out exactly as judging each quad on the spot (windows_node with hf) does.
	var m8: Dictionary = MapIO.MapPackDec.decode(FileAccess.get_file_as_bytes(MapIO.BZM_DIR + "city_8148_gear.bzm")) \
			if FileAccess.file_exists(MapIO.BZM_DIR + "city_8148_gear.bzm") else JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/city_8148_gear.json"))
	Menu.booted = true
	var lv := MapBuilder.build(m8)
	var job := lv.get_node_or_null(^"HiddenFacesJob") as HiddenFaces.Job
	t.check("the city has a hidden-faces job with window cells", job != null and not job.cells.is_empty())
	if job:
		var same := 0
		var hid := 0
		for c in job.cells:
			var st := {}
			var guard := 0
			while not job.hf.window_keep(c[1], st, Time.get_ticks_usec() + 200) and guard < 100000:
				guard += 1
			var keep: PackedByteArray = st["keep"]
			hid += keep.count(0)
			var a := MapBuilder.windows_node(c[1], c[2], job.hf).mesh as ArrayMesh
			var b := MapBuilder.windows_node(c[1], c[2], null, keep).mesh as ArrayMesh
			var va: PackedVector3Array = a.surface_get_arrays(0)[Mesh.ARRAY_VERTEX] if a.get_surface_count() > 0 else PackedVector3Array()
			var vb: PackedVector3Array = b.surface_get_arrays(0)[Mesh.ARRAY_VERTEX] if b.get_surface_count() > 0 else PackedVector3Array()
			var ca: PackedColorArray = a.surface_get_arrays(0)[Mesh.ARRAY_COLOR] if a.get_surface_count() > 0 else PackedColorArray()
			var cb: PackedColorArray = b.surface_get_arrays(0)[Mesh.ARRAY_COLOR] if b.get_surface_count() > 0 else PackedColorArray()
			same += int(va == vb and ca == cb)
		t.check("budgeted window cells match judging on the spot (%d cells, %d quads hidden)" % [job.cells.size(), hid], same == job.cells.size(), "%d/%d" % [same, job.cells.size()])
		t.check("it hides some windows", hid > 0)
	lv.free()
	t.finish(get_tree())
