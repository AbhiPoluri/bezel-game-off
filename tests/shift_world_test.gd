extends Node
## Shift world (scripts/dims/shift_world.gd): a map with "shift_world" gets its reactive props and
## landmarks, none of them collide, each reacts when the wave front reaches it (nearer first), ends
## in the new gear's state, and a reset snaps them back. A map without the flag gets nothing.

func _map(flag: bool) -> Dictionary:
	var m := {"name": "shift_world_test", "look": "city", "spawn": {"pos": [0, 0.05, 0], "yaw": 0.0},
		"pieces": [{"id": "floor", "kind": "block", "pos": [0, -0.5, 0], "size": [40, 1, 40]}]}
	if flag:
		m["shift_world"] = true
		m["shift_props"] = [
			{"t": "panel", "pos": [10, 4, 0], "yaw": 90, "w": 3.0, "h": 3.4, "slide": 3.0, "seq": [0, 1, 0, 1]},
			{"t": "vent", "pos": [0, 0, 30], "seq": [0, 1, 0, 1]},
			{"t": "shutter", "pos": [-50, 6, 0], "yaw": 0, "w": 2.6, "h": 2.6, "seq": [1, 0, 1, 0]},
			{"t": "fan", "pos": [0, 0, -100], "d": 2.6, "seq": [0, 1.5, 3.0, 4.0]},
		]
		m["shift_landmarks"] = [
			{"t": "crane", "pos": [150, 0, 0], "h": 30, "jib": 30, "seq": [0, 80, 160, 240], "trolley": [10, 20, 14, 22]},
			{"t": "crown", "pos": [0, 0, 160], "h": 18, "r": 7, "seq": [0, 45, 90, 135], "twist": [0, 50, 0, 50], "rise": [0, 2, 0, 2]},
			{"t": "lift", "pos": [-160, 0, 0], "b": [0, 0, 28], "h": 26, "seq": [0, 1, 0, 1]},
		]
	return m


func _count_colliders(n: Node) -> int:
	var c := 1 if (n is CollisionObject3D or n is CollisionShape3D) else 0
	for k in n.get_children():
		c += _count_colliders(k)
	return c


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame


func _ready() -> void:
	var t := T.new("shift_world")
	Dims.reset(0)
	var plain := MapBuilder.build(_map(false))
	plain.headless = true
	add_child(plain)
	t.check("no flag: no shift world", plain.get_node_or_null("ShiftWorld") == null)
	plain.queue_free()
	await _frames(2)

	var lv := MapBuilder.build(_map(true))
	lv.headless = true
	add_child(lv)
	await _frames(3)
	var sw: ShiftWorld = lv.get_node_or_null("ShiftWorld")
	t.check("flag on: the shift world is built", sw != null)
	if sw == null:
		t.finish(get_tree())
		return
	t.check("4 props + 3 landmarks", sw.item_count() == 7, "%d" % sw.item_count())
	t.check("nothing under it collides", _count_colliders(sw) == 0)
	var panel := sw.item(0)
	var vent := sw.item(1)
	var shutter := sw.item(2)
	var fan := sw.item(3)
	var crane := sw.item(4)
	var crown := sw.item(5)
	var lift := sw.item(6)
	t.check("gear 0 state at start", is_equal_approx((panel["pane"] as Node3D).position.x, 0.0) and float(fan["cur"]) == 0.0
		and is_equal_approx((crane["slew"] as Node3D).rotation.y, 0.0))
	var before := sw.reactions

	# Shift up at the origin: the wave runs out at WAVE_SPEED.
	var p: Player = lv.get_node("Player")
	p.manual = true   # nobody ticks it: no collapse while we sit in Drift at rest
	p.global_position = Vector3.ZERO
	Dims.state.dim = 1
	Dims.notify(DimState.Event.MANUAL_UP, 0)
	t.check("a wave is out", sw.waves_live() == 1)
	await _frames(int(120 * 0.25))   # r ~ 27 m
	t.check("the near panel (10 m) has reacted", int(panel["wave"]) > 0)
	t.check("the shutter (50 m) has not yet", int(shutter["wave"]) == 0)
	t.check("the crane (150 m) has not yet", int(crane["wave"]) == 0)
	await _frames(int(120 * 0.4))    # r ~ 71 m
	t.check("the shutter has reacted now", int(shutter["wave"]) > 0)
	t.check("the crane still has not", int(crane["wave"]) == 0)
	await _frames(int(120 * 4.0))
	t.check("every item reacted once", sw.reactions - before == 7, "%d" % (sw.reactions - before))
	t.in_range("panel slid its width", (panel["pane"] as Node3D).position.x, 2.99, 3.01, " m")
	t.check("vent venting", (vent["steam"] as CPUParticles3D).emitting)
	t.in_range("shutter shut (curtain full height)", (shutter["curtain"] as Node3D).scale.y, 2.6, 2.7)
	t.in_range("fan at its Drift rate", float(fan["cur"]), 1.49, 1.51, " rev/s")
	t.in_range("crane slewed to 80 deg", rad_to_deg((crane["slew"] as Node3D).rotation.y), 79.9, 80.1, " deg")
	t.in_range("crane trolley out to 20 m", (crane["trolley_n"] as Node3D).position.x, 19.9, 20.1, " m")
	t.in_range("crown turned 45 deg", rad_to_deg((crown["rotor"] as Node3D).rotation.y), 44.9, 45.1, " deg")
	t.in_range("lift span up", (lift["deck"] as Node3D).position.y, 23.0, 23.6, " m")
	t.check("the wave has died out", sw.waves_live() == 0)

	# Two quick shifts: the later wave wins everywhere.
	Dims.state.dim = 2
	Dims.notify(DimState.Event.MANUAL_UP, 1)
	await _frames(6)
	Dims.state.dim = 1
	Dims.notify(DimState.Event.MANUAL_DOWN, 2)
	await _frames(int(120 * 6.0))
	t.in_range("after up+down the crane is back at 80 deg", rad_to_deg((crane["slew"] as Node3D).rotation.y), 79.9, 80.1, " deg")
	t.in_range("and the fan at Drift", float(fan["cur"]), 1.49, 1.51, " rev/s")

	# A reset (a restart) snaps everything to its gear at once.
	Dims.reset(0)
	await _frames(1)
	t.check("reset snaps the panel home", is_equal_approx((panel["pane"] as Node3D).position.x, 0.0))
	t.check("reset stops the fan", float(fan["cur"]) == 0.0)
	t.check("reset slews the crane home", is_equal_approx((crane["slew"] as Node3D).rotation.y, 0.0))
	t.check("reset stops the vent", not (vent["steam"] as CPUParticles3D).emitting)
	t.finish(get_tree())
