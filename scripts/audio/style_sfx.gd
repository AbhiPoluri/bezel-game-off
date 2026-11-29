class_name StyleSfx
extends Node
## The style system's sounds (owner: "a rank-up sting, a fling whoosh, a gear-landing hit; right
## now the style dial is visual only"). Rank-up stings are one file per rank (C..X, pitched a dorian
## step up each, S and X bigger); a rank down is a soft falling cue. All on the StyleDial bus (panned
## toward the dial, sending to SFX), so Settings' sound/sfx and mute apply. Made by tools/audio/style_sfx.py.
##
## Cooldowns keep bursts from stacking: each sound has its own, and the two rank cues share a
## lockout so a meter sitting on an edge doesn't ping-pong up/down/up.

const DIR := "res://assets/audio/"
## volume_db per sound, level-matched against shift.wav (-14 dB) and land.wav
const VOL := {"up": -13.0, "down": -19.0, "fling": -9.0, "gear landing": -12.0}
const COOLDOWN := {"up": 0.35, "down": 1.2, "fling": 0.3, "gear landing": 0.2}
const RANK_LOCK := 0.6  ## no rank cue of either kind this soon after the last one

var _players := {}  ## one player per file ("up1".."up5", "down", "fling", "gear landing"), stream set once
var _last := {}
var _last_rank := -1000.0


## (owner: "make the sounds come spatially from the dial in the bottom right") Stereo can place a
## sound left/right but not up/down, so they play on their own bus panned toward the dial's side,
## which sends on to SFX (its volume and mute still apply).
const BUS := &"StyleDial"
## Off (owner 2026-11-21: "i prefer the style bar no sound"): the dial stays silent. The sounds and
## wiring are kept; flip this to hear them.
const ENABLED := false
const PAN := 0.6


func _ready() -> void:
	_make_bus()
	for r in range(1, 6):
		_add("up%d" % r, "style_rank_up_%d" % r, VOL["up"])
	_add("down", "style_rank_down", VOL["down"])
	_add("fling", "style_fling", VOL["fling"])
	_add("gear landing", "style_gear_landing", VOL["gear landing"])


func _add(key: String, file: String, db: float) -> void:
	var p := AudioStreamPlayer.new()
	p.stream = _load(file)
	p.bus = BUS
	p.volume_db = db
	p.max_polyphony = 2
	add_child(p)
	_players[key] = p


func _make_bus() -> void:
	if AudioServer.get_bus_index(BUS) != -1:
		return
	AudioServer.add_bus()
	var i := AudioServer.bus_count - 1
	AudioServer.set_bus_name(i, BUS)
	AudioServer.set_bus_send(i, &"SFX")
	var pan := AudioEffectPanner.new()
	pan.pan = PAN
	AudioServer.add_bus_effect(i, pan)


func _load(n: String) -> AudioStream:
	var s := load(DIR + n + ".wav") as AudioStream
	if s == null:
		push_error("StyleSfx: missing %s%s.wav (run tools/audio/style_sfx.py)" % [DIR, n])
	return s


func _now() -> float:
	return Time.get_ticks_msec() / 1000.0


func _ready_for(k: String) -> bool:
	var t := _now()
	if t - float(_last.get(k, -1000.0)) < float(COOLDOWN[k]):
		return false
	_last[k] = t
	return true


## The live rank moved from prev to rank (RunStats.RANKS indices).
func rank_changed(rank: int, prev: int) -> void:
	if not ENABLED or prev < 0 or rank == prev:
		return
	# X falling back to S is the 3 s after a manual shift running out, not a lost rank
	if prev == 5 and rank == 4:
		return
	if _now() - _last_rank < RANK_LOCK:
		return
	var k := "up" if rank > prev else "down"
	if not _ready_for(k):
		return
	_last_rank = _now()
	(_players["up%d" % clampi(rank, 1, 5)] if k == "up" else _players["down"]).play()


## A style event: "fling" or "gear landing" (anything else is silent here).
func move(n: String) -> void:
	if not ENABLED or not COOLDOWN.has(n) or n in ["up", "down"] or not _ready_for(n):
		return
	(_players[n] as AudioStreamPlayer).play()
