class_name KineticType
extends RefCounted
## Deterministic 175 BPM Swiss-graphic kinetic typography engine for Bezel's launch trailer.
## Pure 2D screen-space drawing (Inter heavy weights, gear colours + bone/ink, zero drop shadows
## or glow soup). Driven strictly by timeline seconds (never wall-clock time).

const BEAT := 60.0 / 175.0       # 0.34285714 s per beat at 175 BPM
const BAR := 4.0 * BEAT          # 1.37142857 s per 4-beat bar
const INK := Color("#050506")
const BONE := Color("#e6e4de")
const GAP_DEG := 1.6


## Sharp snap with controlled mechanical overshoot (~10%), locked to 1.0 by x = 1.0.
static func back_out(x: float, overshoot := 1.55) -> float:
	x = clampf(x, 0.0, 1.0)
	var t := x - 1.0
	return 1.0 + (overshoot + 1.0) * t * t * t + overshoot * t * t


## Fast exponential snap (no overshoot) for mask wipes & exits.
static func snap_out(x: float) -> float:
	x = clampf(x, 0.0, 1.0)
	return 1.0 - pow(1.0 - x, 4.0)


static func snap_in(x: float) -> float:
	x = clampf(x, 0.0, 1.0)
	return x * x * x * x


## Draws text with optional 1-2 frame directional smear/stretch on fast slams.
static func draw_slam_text(c: CanvasItem, f: Font, fs: int, text: String, pos: Vector2,
		col: Color, stretch_x := 1.0, smear_vec := Vector2.ZERO, smear_amt := 0.0) -> void:
	if col.a <= 0.005:
		return
	if smear_amt > 0.01 and smear_vec.length_squared() > 0.1:
		for step in [[1.0, 0.28], [0.5, 0.44]]:
			var off := smear_vec * float(step[0]) * smear_amt
			var sc := Color(col.r, col.g, col.b, col.a * float(step[1]) * smear_amt)
			_draw_scaled_str(c, f, fs, text, pos + off, sc, stretch_x + 0.14 * smear_amt)
	_draw_scaled_str(c, f, fs, text, pos, col, stretch_x)


static func _draw_scaled_str(c: CanvasItem, f: Font, fs: int, text: String, pos: Vector2,
		col: Color, sx := 1.0, sy := 1.0) -> void:
	if absf(sx - 1.0) > 0.002 or absf(sy - 1.0) > 0.002:
		c.draw_set_transform(pos, 0.0, Vector2(sx, sy))
		c.draw_string(f, Vector2.ZERO, text, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, col)
		c.draw_set_transform(Vector2.ZERO, 0.0, Vector2.ONE)
	else:
		c.draw_string(f, pos, text, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, col)


## Draws hollow outline-only text (transparent fill, crisp stroke) for unmaterialized ghost bridge.
static func draw_hollow_text(c: CanvasItem, f: Font, fs: int, text: String, pos: Vector2,
		stroke_col: Color, stroke_px: int) -> void:
	if stroke_col.a <= 0.005:
		return
	c.draw_string_outline(f, pos, text, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, stroke_px, stroke_col)


# ---- 1. THE SHIFT: Sweeping Bezel Dial Ring clicking 1 notch per beat ---------------------------

static func draw_shift_dial(c: CanvasItem, vs: Vector2, s: float, local_t: float) -> void:
	# Active for 1.75 bars (7 beats = 2.40 s), completely gone before shot end
	var b := local_t / BEAT
	if b < 0.0 or b > 7.2:
		return
	var in_k := back_out(b / 0.35, 1.3)
	var out_k := snap_in((b - 6.0) / 1.0) if b > 6.0 else 0.0
	var vis := clampf(b / 0.12, 0.0, 1.0) * (1.0 - out_k)
	if vis <= 0.005:
		return

	# Sweeps boldly across the right-center frame echoing the wrist twist, exits right
	var cx := lerpf(vs.x * 1.12, vs.x * 0.72, in_k) + out_k * vs.x * 0.45
	var cy := vs.y * 0.50
	var center := Vector2(cx, cy)
	var ro := vs.y * 0.43
	var ri := vs.y * 0.355
	var mid := (ro + ri) * 0.5

	# Clicks round one notch (90 deg) per beat with mechanical detent overshoot!
	# Beat 0..1 clicks Still -> Drift (locks Drift at index 180 deg facing left!),
	# Beats 1..4 tick Drift -> Rush -> Redline -> back to Drift lock so viewer sees all 4 gears!
	var step_idx := mini(int(floor(b)), 3)
	var frac := clampf(b - float(step_idx), 0.0, 1.0)
	var click_k := back_out(frac / 0.28, 1.8)
	# Sequence of notches: start at Still (0), click to Drift (1) on beat 0, Rush (2) beat 2, Redline (3) beat 3, lock Drift on beat 4
	var targets := [0.0, 1.0, 2.0, 3.0, 1.0]
	var cur_notch := 1.0
	if b < 1.0:
		cur_notch = lerpf(0.0, 1.0, back_out(b / 0.26, 1.9))
	elif b < 2.0:
		cur_notch = 1.0  # hold Drift lock!
	elif b < 3.0:
		cur_notch = lerpf(1.0, 2.0, back_out((b - 2.0) / 0.24, 1.7))
	elif b < 4.0:
		cur_notch = lerpf(2.0, 3.0, back_out((b - 3.0) / 0.24, 1.7))
	elif b < 5.0:
		cur_notch = lerpf(3.0, 1.0, back_out((b - 4.0) / 0.28, 1.4))
	else:
		cur_notch = 1.0
	var rot_deg := -90.0 * cur_notch

	var active_band := int(round(cur_notch)) % 4
	var active_col := Tuning.band_color(active_band)
	var beat_flash := clampf(1.0 - (fmod(b, 1.0) / 0.22), 0.0, 1.0)

	# Four quarter ring arcs
	for i in 4:
		var col := Tuning.band_color(i)
		var is_act := i == active_band
		var dc := col if is_act else col.lerp(INK, 0.72)
		if is_act:
			dc = dc.lerp(Color.WHITE, 0.35 * beat_flash)
		dc.a = vis * (0.94 if is_act else 0.65)
		var a0 := deg_to_rad(135.0 + 90.0 * i + GAP_DEG + rot_deg)
		var a1 := deg_to_rad(135.0 + 90.0 * (i + 1) - GAP_DEG + rot_deg)
		c.draw_arc(center, mid, a0, a1, 72, dc, ro - ri, true)

	# Knurled ticks
	for m in 72:
		var a := deg_to_rad(5.0 * m + rot_deg)
		var dir := Vector2.from_angle(a)
		c.draw_line(center + dir * (ro - 6.0 * s), center + dir * ro, Color(INK, 0.45 * vis), maxf(1.2 * s, 1.0))

	# Fixed index pointer at 9 o'clock (180 deg) pointing to the active locked gear
	var idx_tip := center + Vector2(-ro - 10.0 * s, 0.0)
	c.draw_rect(Rect2(idx_tip.x - 18.0 * s, idx_tip.y - 3.0 * s, 22.0 * s, 6.0 * s), Color(active_col, vis))

	# Four gear labels sitting cleanly inside the ring like Swiss dial marks
	var names := ["STILL", "DRIFT", "RUSH", "REDLINE"]
	var f_dial := Fonts.ui(800)
	var fs_dial := roundi(19.0 * s)
	for i in 4:
		var ang := deg_to_rad(180.0 + 90.0 * i + rot_deg)
		var r_lbl := ri - 52.0 * s
		var p := center + Vector2.from_angle(ang) * r_lbl
		var is_act := i == active_band
		var tw := f_dial.get_string_size(names[i], HORIZONTAL_ALIGNMENT_LEFT, -1, fs_dial).x
		c.draw_rect(Rect2(p.x - tw * 0.5 - 8.0 * s, p.y - fs_dial * 0.62, tw + 16.0 * s, fs_dial * 1.12),
			Color(INK, (0.82 if is_act else 0.55) * vis))
		var lc := Color(Tuning.band_color(i), vis) if is_act else Color(BONE, 0.72 * vis)
		if is_act:
			lc = lc.lerp(Color.WHITE, 0.4 * beat_flash)
		c.draw_string(f_dial, p + Vector2(-tw * 0.5, fs_dial * 0.32), names[i],
			HORIZONTAL_ALIGNMENT_LEFT, -1, fs_dial, lc)

	# Big active gear name + 2-word punch locked cleanly at left of the index mark
	var f_big := Fonts.ui(900)
	var fs_big := roundi(62.0 * s)
	var smear := clampf(1.0 - (fmod(b, 1.0) / 0.14), 0.0, 1.0)
	var big_word: String = names[active_band]
	var bw := f_big.get_string_size(big_word, HORIZONTAL_ALIGNMENT_LEFT, -1, fs_big).x
	var bx := center.x - ro - 62.0 * s - bw
	var by := center.y + fs_big * 0.34
	# Subtle crisp ink strip behind active word only (Swiss graphic block)
	c.draw_rect(Rect2(bx - 16.0 * s, by - fs_big * 0.90, bw + 32.0 * s, fs_big * 1.15), Color(INK, 0.78 * vis))
	draw_slam_text(c, f_big, fs_big, big_word, Vector2(bx, by),
		Color(active_col.lerp(Color.WHITE, 0.25 * beat_flash), vis),
		1.0 + 0.08 * beat_flash, Vector2(-18.0 * s, 0.0), smear)

	# Tiny crisp 2-word sub-hit above it: "SHIFT GEARS" (gone with the ring)
	var f_sub := Fonts.ui(700)
	var fs_sub := roundi(14.0 * s)
	var sub_txt := "TWIST THE BEZEL"
	var sw := f_sub.get_string_size(sub_txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs_sub).x
	c.draw_string(f_sub, Vector2(bx + bw - sw, by - fs_big * 1.08), sub_txt,
		HORIZONTAL_ALIGNMENT_LEFT, -1, fs_sub, Color(BONE, 0.85 * vis))


# ---- 2. THE BRIDGE: Hollow stroke tracked over ghost bridge -> fills solid -> shoves off --------

static func draw_bridge_lock(c: CanvasItem, vs: Vector2, s: float, local_t: float,
		screen_pos: Vector2, shift_time: float, band := 1) -> void:
	var b := local_t / BEAT
	var col := Tuning.band_color(band)
	var word := "DRIFT" if band == 1 else "RUSH"
	var f := Fonts.ui(900)
	var fs := roundi(78.0 * s)
	var tw := f.get_string_size(word, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x

	# Clamp projected bridge position into readable frame region
	var cx := clampf(screen_pos.x, vs.x * 0.24, vs.x * 0.76)
	var cy := clampf(screen_pos.y, vs.y * 0.28, vs.y * 0.68)

	if local_t < shift_time:
		# Before shift: hollow stroke-only outline hovering right over the ghosted wireframe bridge!
		var in_k := snap_out(b / 0.35)
		var pos := Vector2(cx - tw * 0.5, cy)
		# Crisp corner brackets framing the ghost bridge
		var pad_x := 22.0 * s
		var pad_y := 16.0 * s
		var rect := Rect2(pos.x - pad_x, pos.y - fs * 0.82 - pad_y, tw + pad_x * 2.0, fs * 0.96 + pad_y * 2.0)
		var brk := 16.0 * s
		var bc := Color(col, 0.88 * in_k)
		var lw := maxf(2.4 * s, 2.0)
		# 4 corner ticks
		c.draw_line(rect.position, rect.position + Vector2(brk, 0), bc, lw)
		c.draw_line(rect.position, rect.position + Vector2(0, brk), bc, lw)
		c.draw_line(Vector2(rect.end.x, rect.position.y), Vector2(rect.end.x - brk, rect.position.y), bc, lw)
		c.draw_line(Vector2(rect.end.x, rect.position.y), Vector2(rect.end.x, rect.position.y + brk), bc, lw)
		c.draw_line(Vector2(rect.position.x, rect.end.y), Vector2(rect.position.x + brk, rect.end.y), bc, lw)
		c.draw_line(Vector2(rect.position.x, rect.end.y), Vector2(rect.position.x, rect.end.y - brk), bc, lw)
		c.draw_line(rect.end, rect.end - Vector2(brk, 0), bc, lw)
		c.draw_line(rect.end, rect.end - Vector2(0, brk), bc, lw)
		# Hollow stroke letters ONLY (zero fill!)
		draw_hollow_text(c, f, fs, word, pos, Color(col, 0.96 * in_k), maxi(roundi(4.0 * s), 2))
		# Small Swiss label above: "GHOST PATH"
		var f2 := Fonts.ui(700)
		var fs2 := roundi(14.0 * s)
		c.draw_string(f2, Vector2(rect.position.x, rect.position.y - 8.0 * s), "GHOST PATH",
			HORIZONTAL_ALIGNMENT_LEFT, -1, fs2, Color(INK, 0.72 * in_k))
	else:
		# Exact shift frame onward: SNAPS SOLID in gear colour with overshoot + smear, then SHOVED off-screen!
		var post_b := (local_t - shift_time) / BEAT
		if post_b > 2.8:
			return
		var pop := back_out(post_b / 0.25, 2.1)
		var flash := clampf(1.0 - post_b / 0.18, 0.0, 1.0)
		var shove := snap_in((post_b - 1.35) / 1.1) if post_b > 1.35 else 0.0
		var dx := shove * vs.x * 0.95
		var scale_x := lerpf(1.24, 1.0, pop) + shove * 0.55
		var pos := Vector2(cx - (tw * scale_x) * 0.5 + dx, cy)
		var smear := maxf(flash, shove)
		var fill_col := col.lerp(Color.WHITE, 0.45 * flash)
		fill_col.a = 1.0 - snap_in((post_b - 2.1) / 0.65)
		# Crisp solid ink bar behind for instant readability on bright white Gauntlet hall
		var bar_rect := Rect2(pos.x - 18.0 * s, pos.y - fs * 0.88, tw * scale_x + 36.0 * s, fs * 1.12)
		c.draw_rect(bar_rect, Color(INK, 0.88 * fill_col.a))
		draw_slam_text(c, f, fs, word, pos, fill_col, scale_x, Vector2(-34.0 * s, 0.0), smear)


# ---- 3. SPEED: BUILD SPEED stretches with velocity + perimeter watch-glow ring -> SHIFT UP ------

static func draw_speed_shift(c: CanvasItem, vs: Vector2, s: float, local_t: float,
		hspeed: float, shift_time: float) -> void:
	var b := local_t / BEAT
	if local_t < shift_time:
		var prog := clampf(local_t / maxf(shift_time, 0.001), 0.0, 1.0)
		var col := Tuning.band_color(1)  # Drift gold charging toward Rush!
		# Perimeter watch-glow ring around screen edge filling clockwise
		_draw_edge_ring(c, vs, s, prog, Color(col, 0.92), 5.0 * s)

		# BUILD SPEED stretches horizontally and smears with runner velocity!
		var f := Fonts.ui(900)
		var fs := roundi(64.0 * s)
		var txt := "BUILD SPEED"
		var spd_k := clampf((hspeed - 8.0) / 10.0, 0.0, 1.0)
		var sx := lerpf(1.02, 1.44, maxf(prog, spd_k))
		var tw := f.get_string_size(txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x * sx
		var pos := Vector2((vs.x - tw) * 0.5, vs.y * 0.84)
		var in_k := snap_out(b / 0.25)
		c.draw_rect(Rect2(pos.x - 18.0 * s, pos.y - fs * 0.86, tw + 36.0 * s, fs * 1.10), Color(INK, 0.78 * in_k))
		draw_slam_text(c, f, fs, txt, pos, Color(BONE.lerp(col, prog * 0.7), in_k),
			sx, Vector2(-28.0 * s, 0.0), 0.35 + 0.45 * prog)
	else:
		var post_b := (local_t - shift_time) / BEAT
		if post_b > 2.8:
			return
		var col := Tuning.band_color(2)  # Rush violet!
		var flash := clampf(1.0 - post_b / 0.22, 0.0, 1.0)
		var out_k := snap_in((post_b - 1.8) / 0.9) if post_b > 1.8 else 0.0
		var vis := 1.0 - out_k

		# Full perimeter ring flashes bright Rush violet then collapses out
		if flash > 0.01 or post_b < 1.2:
			var ring_a := clampf(1.0 - post_b / 1.2, 0.0, 1.0)
			_draw_edge_ring(c, vs, s, 1.0, Color(col.lerp(Color.WHITE, 0.5 * flash), ring_a), (8.0 + 4.0 * flash) * s)

		var f := Fonts.ui(900)
		var fs := roundi(82.0 * s)
		var txt := "SHIFT UP"
		var pop := back_out(post_b / 0.22, 2.2)
		var sx := lerpf(1.38, 1.0, pop)
		var tw := f.get_string_size(txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x * sx
		var pos := Vector2((vs.x - tw) * 0.5, vs.y * 0.84 + out_k * 90.0 * s)
		c.draw_rect(Rect2(pos.x - 22.0 * s, pos.y - fs * 0.88, tw + 44.0 * s, fs * 1.14), Color(INK, 0.88 * vis))
		draw_slam_text(c, f, fs, txt, pos, Color(col.lerp(Color.WHITE, 0.4 * flash), vis),
			sx, Vector2(0.0, -24.0 * s), flash)


static func _draw_edge_ring(c: CanvasItem, vs: Vector2, s: float, frac: float, col: Color, thick: float) -> void:
	var m := 14.0 * s
	var w := vs.x - m * 2.0
	var h := vs.y - m * 2.0
	var perim := 2.0 * (w + h)
	var rem := perim * clampf(frac, 0.0, 1.0)
	var segs := [
		[Vector2(m, m), Vector2(m + w, m), w],
		[Vector2(m + w, m), Vector2(m + w, m + h), h],
		[Vector2(m + w, m + h), Vector2(m, m + h), w],
		[Vector2(m, m + h), Vector2(m, m), h],
	]
	for sg in segs:
		if rem <= 0.0:
			break
		var a: Vector2 = sg[0]
		var b: Vector2 = sg[1]
		var ln := float(sg[2])
		var k := minf(rem / ln, 1.0)
		c.draw_line(a, a.lerp(b, k), col, thick)
		rem -= ln


# ---- 4. MONTAGE ONE-WORD HITS (VAULT / SLIDE / CLIMB): Slam + Mask Wipe -------------------------

## Returns clip Rect2 and draw params for a single-word slam-and-wipe hit (used with clip_contents Control).
static func montage_hit_state(vs: Vector2, s: float, word: String, side: int, band: int,
		local_t: float, hit_t: float) -> Dictionary:
	var dt := local_t - hit_t
	var b := dt / BEAT
	# Visible for exactly 3.5 beats (~1.20 s): slam in on 0..0.28 beat, hold, hard mask wipe out on 2.8..3.5 beat!
	if b < 0.0 or b > 3.5:
		return {}
	var f := Fonts.ui(900)
	var fs := roundi(86.0 * s)
	var tw := f.get_string_size(word, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
	var pad_x := 22.0 * s
	var box_w := tw + pad_x * 2.0 + 14.0 * s
	var box_h := fs * 1.18
	var margin := 64.0 * s
	var bx := margin if side < 0 else (vs.x - margin - box_w)
	var by := vs.y * (0.24 if side < 0 else 0.72)

	var in_k := back_out(b / 0.26, 1.9)
	var slide := (1.0 - in_k) * (-95.0 * s if side < 0 else 95.0 * s)
	var smear := clampf(1.0 - b / 0.14, 0.0, 1.0)

	# Mask wipe out on beats 2.8..3.5 (clean geometric slice!)
	var wipe := snap_out((b - 2.8) / 0.65) if b > 2.8 else 0.0
	var clip_rect := Rect2(bx + box_w * wipe, by, box_w * (1.0 - wipe), box_h) if side < 0 \
		else Rect2(bx, by, box_w * (1.0 - wipe), box_h)
	return {
		"clip": clip_rect,
		"origin": Vector2(bx, by),
		"size": Vector2(box_w, box_h),
		"word": word,
		"font": f,
		"fs": fs,
		"band": band,
		"side": side,
		"slide": slide,
		"smear": smear,
		"wipe": wipe,
	}


static func draw_montage_hit_clipped(c: CanvasItem, st: Dictionary, s: float) -> void:
	if st.is_empty():
		return
	var orig: Vector2 = st["origin"]
	var clip: Rect2 = st["clip"]
	var off := orig - clip.position  # local offset inside the clipped Control
	var sz: Vector2 = st["size"]
	var col := Tuning.band_color(int(st["band"]))
	var slide: float = float(st["slide"])
	var smear: float = float(st["smear"])
	var f: Font = st["font"]
	var fs: int = int(st["fs"])

	# Crisp ink backing bar + 8 px gear-colour vertical slash bar
	c.draw_rect(Rect2(off.x + slide, off.y, sz.x, sz.y), Color(INK, 0.82))
	var bar_x := off.x + slide if int(st["side"]) < 0 else (off.x + slide + sz.x - 8.0 * s)
	c.draw_rect(Rect2(bar_x, off.y, 8.0 * s, sz.y), col)
	var tx := off.x + slide + (24.0 * s if int(st["side"]) < 0 else 18.0 * s)
	var ty := off.y + fs * 0.90
	var svec := Vector2(-28.0 * s if int(st["side"]) < 0 else 28.0 * s, 0.0)
	draw_slam_text(c, f, fs, String(st["word"]), Vector2(tx, ty), Color.WHITE, 1.0, svec, smear)


# ---- 5. MODE BEATS: ENDLESS (scrolling ticker), 1V1 (split seam), CO-OP (staggered formation) ---

static func mode_endless_clip(vs: Vector2, s: float, local_t: float) -> Rect2:
	var b := local_t / BEAT
	if b < 0.4 or b > 8.2:
		return Rect2()
	var in_k := snap_out((b - 0.4) / 0.35)
	var out_k := snap_out((b - 7.2) / 0.85) if b > 7.2 else 0.0
	var h := 92.0 * s
	var y := vs.y - 128.0 * s
	var x0 := vs.x * out_k
	var w := vs.x * in_k * (1.0 - out_k)
	return Rect2(x0, y, maxf(w, 0.0), h)


static func draw_mode_endless(c: CanvasItem, vs: Vector2, s: float, local_t: float, clip: Rect2) -> void:
	var b := local_t / BEAT
	var f := Fonts.ui(900)
	var fs := roundi(64.0 * s)
	var col := Tuning.band_color(1)  # Drift gold
	# Crisp dark band across the clipped strip
	c.draw_rect(Rect2(Vector2.ZERO, clip.size), Color(INK, 0.80))
	c.draw_rect(Rect2(0.0, 0.0, clip.size.x, 3.0 * s), col)

	var item := "ENDLESS"
	var iw := f.get_string_size(item, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
	var stride := iw + 76.0 * s
	# Scrolls continuously without end!
	var scroll := fposmod(local_t * 320.0 * s, stride)
	var start_x := -clip.position.x - stride + scroll
	var y := fs * 1.08
	var idx := 0
	var x := start_x
	while x < vs.x + stride:
		var tc := Color.WHITE if idx % 2 == 0 else col
		c.draw_string(f, Vector2(x, y), item, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, tc)
		# Crisp Swiss divider slash
		c.draw_rect(Rect2(x + iw + 32.0 * s, 22.0 * s, 6.0 * s, 48.0 * s), Color(BONE, 0.45))
		x += stride
		idx += 1


## Returns [left_clip, right_clip, state] for the split-down-the-middle 1V1 hit.
static func mode_1v1_state(vs: Vector2, s: float, local_t: float) -> Dictionary:
	var b := local_t / BEAT
	if b < 0.4 or b > 8.0:
		return {}
	var tb := b - 0.4
	var in_k := back_out(tb / 0.30, 1.8)
	var smear := clampf(1.0 - tb / 0.14, 0.0, 1.0)
	var shear := snap_in((b - 6.9) / 0.95) if b > 6.9 else 0.0
	var f := Fonts.ui(900)
	var fs := roundi(118.0 * s)
	var word := "1V1"
	var tw := f.get_string_size(word, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
	var cx := vs.x * 0.5
	var cy := vs.y * 0.78
	var box_w := tw + 80.0 * s
	var box_h := fs * 1.18
	var top_y := cy - box_h * 0.62
	return {
		"left_clip": Rect2(cx - box_w * 0.5, top_y, box_w * 0.5, box_h),
		"right_clip": Rect2(cx, top_y, box_w * 0.5, box_h),
		"cx": cx,
		"cy": cy,
		"tw": tw,
		"f": f,
		"fs": fs,
		"in_k": in_k,
		"smear": smear,
		"shear": shear,
		"vis": 1.0 - shear,
	}


static func draw_mode_1v1_half(c: CanvasItem, st: Dictionary, s: float, is_right: bool) -> void:
	if st.is_empty():
		return
	var clip: Rect2 = st["right_clip"] if is_right else st["left_clip"]
	var cx: float = float(st["cx"])
	var cy: float = float(st["cy"])
	var tw: float = float(st["tw"])
	var f: Font = st["f"]
	var fs: int = int(st["fs"])
	var in_k: float = float(st["in_k"])
	var smear: float = float(st["smear"])
	var shear: float = float(st["shear"])
	var vis: float = float(st["vis"])

	# Left half = Bone (#e6e4de, Your ghost trail), Right half = Still Cyan (#7ee8dc, Rival ghost trail)
	var col := Color("#7ee8dc") if is_right else BONE
	var slide_x := (1.0 - in_k) * (130.0 * s if is_right else -130.0 * s)
	var shear_y := shear * (110.0 * s if is_right else -110.0 * s)

	# Subtle dark ink plate behind this half
	c.draw_rect(Rect2(Vector2(slide_x, shear_y), clip.size), Color(INK, 0.76 * vis))
	var global_tx := cx - tw * 0.5 + slide_x
	var global_ty := cy + fs * 0.30 + shear_y
	var local_pos := Vector2(global_tx, global_ty) - clip.position
	var svec := Vector2(30.0 * s if is_right else -30.0 * s, 0.0)
	draw_slam_text(c, f, fs, "1V1", local_pos, Color(col, vis), 1.0, svec, smear)
	# Razor center split seam in Redline crimson
	var seam_x := 0.0 if is_right else (clip.size.x - 2.0 * s)
	c.draw_rect(Rect2(seam_x, shear_y, 2.0 * s, clip.size.y), Color(Tuning.band_color(3), vis))


static func draw_mode_coop(c: CanvasItem, vs: Vector2, s: float, local_t: float) -> void:
	var b := local_t / BEAT
	if b < 0.4 or b > 8.2:
		return
	var f := Fonts.ui(900)
	var fs := roundi(92.0 * s)
	var letters := ["C", "O", "-", "O", "P"]
	# Three co-op runner colours in formation: Bone, Drift gold, Rush violet
	var cols := [BONE, BONE, Tuning.band_color(1), Tuning.band_color(2), Tuning.band_color(2)]
	var widths: Array[float] = []
	var total := 0.0
	var track := 8.0 * s
	for ch in letters:
		var w := f.get_string_size(ch, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
		widths.append(w)
		total += w + track
	total -= track

	var base_x := 72.0 * s
	var base_y := vs.y - 78.0 * s
	var x := base_x
	for i in letters.size():
		# Each letter arrives staggered 0.30 beats apart like runners hitting stride in formation!
		var lb := b - (0.4 + float(i) * 0.30)
		var out_b := b - (6.6 + float(i) * 0.18)
		if lb > 0.0 and out_b < 0.65:
			var in_k := back_out(lb / 0.26, 2.0)
			var out_k := snap_in(out_b / 0.65) if out_b > 0.0 else 0.0
			var vis := clampf(lb / 0.08, 0.0, 1.0) * (1.0 - out_k)
			var dy := (1.0 - in_k) * 58.0 * s - out_k * 80.0 * s
			var dx := (1.0 - in_k) * -42.0 * s + out_k * 90.0 * s
			var smear := maxf(clampf(1.0 - lb / 0.14, 0.0, 1.0), out_k)
			var col: Color = cols[i]
			c.draw_rect(Rect2(x + dx - 8.0 * s, base_y + dy - fs * 0.88, widths[i] + 16.0 * s, fs * 1.10), Color(INK, 0.78 * vis))
			draw_slam_text(c, f, fs, letters[i], Vector2(x + dx, base_y + dy), Color(col, vis),
				1.0, Vector2(-22.0 * s, 14.0 * s), smear)
		x += widths[i] + track


# ---- 6. LOGO END CARD: 4 quarters assemble on 4 beats + BEZEL types in on hits ------------------

static func draw_logo_kinetic(c: CanvasItem, vs: Vector2, s: float, local_t: float, dur: float) -> void:
	var b := local_t / BEAT
	var fade_out := clampf((dur - local_t) / 0.85, 0.0, 1.0)
	var vis := fade_out * fade_out * (3.0 - 2.0 * fade_out)
	if vis <= 0.005:
		return

	var center := Vector2(vs.x * 0.5, vs.y * 0.40)
	var ro := vs.y * 0.195
	var ri := vs.y * 0.124
	var mid := (ro + ri) * 0.5
	var ring_w := ro - ri

	# 4 bezel quarters assemble from their 4 cardinal directions on Beats 0, 1, 2, 3!
	var dirs := [Vector2(0, -1), Vector2(1, 0), Vector2(0, 1), Vector2(-1, 0)]
	for i in 4:
		var qb := b - float(i) * 1.0
		if qb < 0.0:
			continue
		var k := back_out(qb / 0.34, 1.7)
		var q_vis := clampf(qb / 0.10, 0.0, 1.0) * vis
		var flash := clampf(1.0 - qb / 0.16, 0.0, 1.0)
		var off: Vector2 = (dirs[i] as Vector2) * (1.0 - k) * 95.0 * s
		var qc := center + off
		var col := Tuning.band_color(i).lerp(Color.WHITE, 0.35 * flash)
		col.a = q_vis
		var a0 := deg_to_rad(-135.0 + 90.0 * i + GAP_DEG)
		var a1 := deg_to_rad(-135.0 + 90.0 * (i + 1) - GAP_DEG)
		c.draw_arc(qc, mid, a0, a1, 96, col, ring_w, true)
		# Knurled ticks & minute marks for this quarter move with the piece!
		for m in range(i * 30, (i + 1) * 30):
			var a := deg_to_rad(-135.0 + 3.0 * m)
			var dv := Vector2.from_angle(a)
			c.draw_line(qc + dv * (ro - 6.0 * s), qc + dv * (ro - 0.5 * s), Color(INK, 0.42 * q_vis), maxf(1.2 * s, 1.0))
			var long_t := m % 5 == 0
			var tl := (13.0 if long_t else 6.5) * s
			c.draw_line(qc + dv * (ri + 2.5 * s), qc + dv * (ri + 2.5 * s + tl),
				Color(INK, (0.60 if long_t else 0.32) * q_vis), maxf((2.0 if long_t else 1.2) * s, 1.0))

	# Crisp bone inner & outer hairlines snap in when the 4th quarter locks on Beat 3!
	if b >= 3.0:
		var hk := snap_out((b - 3.0) / 0.45) * vis
		c.draw_arc(center, ri - 2.5 * s, 0.0, TAU, 160, Color(BONE, 0.24 * hk), maxf(1.4 * s, 1.0), true)
		c.draw_arc(center, ro + 2.5 * s, 0.0, TAU, 160, Color(BONE, 0.14 * hk), maxf(1.4 * s, 1.0), true)

	# BEZEL wordmark types/slams in letter-by-letter on rhythmic half-beat hits (Beats 4.0..6.0)!
	var word := "BEZEL"
	var f_word := Fonts.ui(900)
	var fs_word := roundi(56.0 * s)
	var track := 13.0 * s
	var widths: Array[float] = []
	var total := 0.0
	for i in word.length():
		var w := f_word.get_string_size(word.substr(i, 1), HORIZONTAL_ALIGNMENT_LEFT, -1, fs_word).x
		widths.append(w)
		total += w + (track if i < word.length() - 1 else 0.0)
	var x := vs.x * 0.5 - total * 0.5
	var y_word := vs.y * 0.72
	for i in word.length():
		var lb := b - (4.0 + float(i) * 0.5)
		if lb >= 0.0:
			var k := back_out(lb / 0.22, 1.9)
			var lv := clampf(lb / 0.08, 0.0, 1.0) * vis
			var smear := clampf(1.0 - lb / 0.12, 0.0, 1.0)
			var dy := (1.0 - k) * 28.0 * s
			draw_slam_text(c, f_word, fs_word, word.substr(i, 1), Vector2(x, y_word + dy),
				Color(Color.WHITE, lv), 1.0, Vector2(0.0, 18.0 * s), smear)
		x += widths[i] + track

	# GAME OFF 2026 snaps in cleanly on Beat 7.0!
	if b >= 7.0:
		var sb := b - 7.0
		var sk := back_out(sb / 0.28, 1.2)
		var sv := clampf(sb / 0.12, 0.0, 1.0) * vis
		var f_sub := Fonts.ui(600)
		var fs_sub := roundi(17.0 * s)
		var sub := "GAME OFF 2026"
		var strack := 4.0 * s
		var sw := 0.0
		var swidths: Array[float] = []
		for i in sub.length():
			var w := f_sub.get_string_size(sub.substr(i, 1), HORIZONTAL_ALIGNMENT_LEFT, -1, fs_sub).x
			swidths.append(w)
			sw += w + (strack if i < sub.length() - 1 else 0.0)
		var sx := vs.x * 0.5 - sw * 0.5
		var sy := vs.y * 0.79 + (1.0 - sk) * 14.0 * s
		for i in sub.length():
			c.draw_string(f_sub, Vector2(sx, sy), sub.substr(i, 1), HORIZONTAL_ALIGNMENT_LEFT, -1, fs_sub, Color(BONE, 0.82 * sv))
			sx += swidths[i] + strack


# ---- 7. DELIBERATE BEZEL-RING IRIS WIPE (between worlds: zero hard white/black flash) -----------

## closing=true: closes smoothly from full screen (prog=0) to center lock (prog=1).
## closing=false: snaps open from center lock (prog=0) to full screen (prog=1).
static func draw_bezel_wipe(c: CanvasItem, vs: Vector2, s: float, prog: float, closing: bool) -> void:
	prog = clampf(prog, 0.0, 1.0)
	var center := vs * 0.5
	var max_r := vs.length() * 0.56
	var k := (1.0 - snap_in(prog)) if closing else snap_out(prog)
	var inner_r := maxf(max_r * k, 0.0)
	var outer_r := max_r + 80.0 * s

	# Outer ink iris mask outside inner_r
	if inner_r < 2.0:
		c.draw_rect(Rect2(Vector2.ZERO, vs), INK)
	else:
		var band_w := outer_r - inner_r
		c.draw_arc(center, inner_r + band_w * 0.5, 0.0, TAU, 96, INK, band_w, true)

	# 4-colour Bezel ring riding right on the aperture edge, rotating +45 deg across the cut!
	var rot_deg := lerpf(0.0, 45.0, prog) if closing else lerpf(45.0, 90.0, prog)
	var ring_w := 26.0 * s
	var ring_r := maxf(inner_r + ring_w * 0.45, ring_w * 0.55)
	if inner_r < max_r * 0.99:
		for i in 4:
			var col := Tuning.band_color(i)
			var a0 := deg_to_rad(-135.0 + 90.0 * i + GAP_DEG + rot_deg)
			var a1 := deg_to_rad(-135.0 + 90.0 * (i + 1) - GAP_DEG + rot_deg)
			c.draw_arc(center, ring_r, a0, a1, 48, col, ring_w, true)
		c.draw_arc(center, maxf(ring_r - ring_w * 0.5, 1.0), 0.0, TAU, 96, Color(BONE, 0.35), maxf(1.5 * s, 1.0), true)
