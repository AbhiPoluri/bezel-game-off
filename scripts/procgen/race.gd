class_name Race
extends Node
## The procedural race (scripts/procgen/course_gen.gd): a seed is a course. Today's seed by
## default (the same course for everyone today), N for a fresh one, R restarts (the level's own).
## Best times are kept per seed (the level's path is race://<seed>, so the results screen and
## RunStats bests work as they do for the hand-made routes).

static var seed := 0  ## 0: today's

var level: Level
var _label: Label


static func today() -> int:
	var d := Time.get_date_dict_from_system()
	return int(d["year"]) * 10000 + int(d["month"]) * 100 + int(d["day"])


func _ready() -> void:
	Menu.booted = true
	var s := seed if seed != 0 else today()
	var c := CourseGen.generate(s)
	level = MapBuilder.build(c["map"])
	level.scene_file_path = "race://%d" % s
	add_child(level)
	level.add_child(backdrop_for(c))
	level.restart()
	_label = Label.new()
	_label.add_theme_font_override("font", Fonts.ui(500))
	_label.add_theme_font_size_override("font_size", 12)
	_label.add_theme_color_override("font_color", Hud.BONE)
	Hud._shadow(_label)
	_label.position = Vector2(Hud.M, 64)
	var best := RunStats.best_for(level.scene_file_path)
	var bt := ""
	if best > 0:
		var secs := float(best) / 120.0
		bt = "  ·  best %d:%05.2f" % [int(secs / 60.0), fmod(secs, 60.0)]
	_label.text = ("Today's race" if seed == 0 else "Race %d" % s) + bt + "  ·  N new course"
	level.hud.add_child(_label)


## The city round a course: megastructures in the haze, kept clear of the course's line, near
## ones low (you see over them), far ones looming.
static func backdrop_for(c: Dictionary) -> CityBackdrop:
	var bd := CityBackdrop.new()
	var path := PackedVector2Array()
	var lo := Vector2(INF, INF)
	var hi := Vector2(-INF, -INF)
	for w in CourseGen.route_for(c, 0) + CourseGen.route_for(c, 2):
		var q := Vector2(w[0], w[2])
		path.append(q)
		lo = Vector2(minf(lo.x, q.x), minf(lo.y, q.y))
		hi = Vector2(maxf(hi.x, q.x), maxf(hi.y, q.y))
	bd.seed = int(c["seed"])
	bd.clear_path = path
	bd.clear_radius = 30.0
	bd.center = Vector3((lo.x + hi.x) * 0.5, 0, (lo.y + hi.y) * 0.5)
	bd.extent = (hi - lo) * 0.5 + Vector2(420, 420)
	bd.structures = 220
	return bd


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_N and not get_tree().paused:
		seed = randi_range(1, 999999)
		get_tree().reload_current_scene.call_deferred()
