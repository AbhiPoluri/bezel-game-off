extends Node
## Endless courses' fingerprints (not a check): a hash of every segment's line, pieces and chunk for
## the first KM km of each seed, to tell whether a generator change moves courses already played.
##   godot --headless --path . res://tests/test_main.tscn -- --test=endless_fingerprint
##   env: ENDLESS_SEEDS=1,2  KM=6

const Gen := preload("res://scripts/modes/endless_gen.gd")


func _ready() -> void:
	var seeds := (OS.get_environment("ENDLESS_SEEDS") if OS.has_environment("ENDLESS_SEEDS") else "54393559,33888224").split(",")
	var km := float(OS.get_environment("KM")) if OS.has_environment("KM") else 6.0
	for sd in seeds:
		var g = Gen.new(int(sd))
		var h := []
		var d0s := []
		while g._dist < km * 1000.0:
			var s: Dictionary = g.next_segment()
			d0s.append(int(float(s["d0"])))
			if int(s.get("attempt", 0)) > 0:
				print("REDRAW seed %s seg %d at %.0f m (draw %d): %s" % [sd, s["i"], s["d0"], s["attempt"], str(s.get("first_bad", [])).left(220)])
			h.append(hash([s["kind"], s["line"], s["pieces"], s["chunk"]["id"] if s.has("chunk") else "", s["off"] if s.has("off") else []]))
		print("FINGERPRINT seed %s %.0f km: %d segments, %d" % [sd, km, h.size(), hash(h)])
		print("SEGS %s %s" % [sd, ",".join(h.map(func(x): return str(x % 100000)))])
		print("D0S %s %s" % [sd, ",".join(d0s.map(func(x): return str(x)))])
	get_tree().quit()
