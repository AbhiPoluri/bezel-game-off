extends RefCounted
## World looks (owner 2026-11-20: "more noir and saturated ... match the soundtrack"): a named
## preset of the night grade (shaders/post_ink.gdshader uniforms), the environment's glow and the
## haze / sky / moon tints over the per-band colours (level.gd _apply_env). "base" is the grade as
## it was. Pick one with --look=<name> on the command line, or F7 in a run to cycle (saved to
## user://look.cfg).

const ORDER := ["base", "sodium", "neon_rain", "smoke_red", "midnight", "noir", "polish_a", "polish_b", "polish_c", "liminal_night", "liminal_4am", "liminal_fluoro"]
const CFG := "user://look.cfg"
const DEFAULT := "midnight"  ## the owner's pick (2026-11-20: sodium, then midnight, darker)

const PRESETS := {
	"base": {},
	# Streetlamp jazz (owner's pick 2026-11-20, "go with sodium but less dirty"): clean amber light on
	# the buildings, teal-navy shadows, a cool clear haze (no brown), little grain.
	"sodium": {
		"shader": {"tint_shadow": Color("#0a3346"), "tint_shadow_amt": 0.75, "tint_mid": Color("#c99560"), "tint_mid_amt": 0.3,
			"tint_high": Color("#ffb04a"), "tint_high_amt": 0.8, "chroma": 0.25, "loud_sat": 1.3, "black_crush": 0.03,
			"vignette": 0.3, "grain": 0.018, "contrast": 1.14},
		"fog": [Color("#22323a"), 0.4], "bg": [Color("#070a0e"), 0.6], "sky": [Color("#2a2a2c"), 0.45],
		"moon": [Color("#ffb867"), 0.7], "amb": [Color("#ffd2a0"), 0.3],
		"glow": {"intensity": 0.6, "bloom": 0.03, "threshold": 1.0},
	},
	# Neo-noir neon: blue-black shadows, magenta mids, cyan highlights, wet bloom.
	"neon_rain": {
		"shader": {"tint_shadow": Color("#0b1648"), "tint_shadow_amt": 0.9, "tint_mid": Color("#b0308c"), "tint_mid_amt": 0.4,
			"tint_high": Color("#7ff0ff"), "tint_high_amt": 0.4, "chroma": 0.45, "loud_sat": 1.45, "black_crush": 0.03,
			"vignette": 0.4, "grain": 0.04, "contrast": 1.06},
		"fog": [Color("#2a1248"), 0.65], "bg": [Color("#07061a"), 0.7], "sky": [Color("#3a1050"), 0.7],
		"moon": [Color("#9fd8ff"), 0.5], "amb": [Color("#d8a8ff"), 0.35],
		"glow": {"intensity": 0.95, "bloom": 0.1, "threshold": 0.85},
	},
	# Classic noir with a red pulse: hard blacks, cream highlights, a smoky crimson haze; the
	# accents (licence paint, lamps, band trims) pop out of a near-monochrome world.
	"smoke_red": {
		"shader": {"tint_shadow": Color("#1a0608"), "tint_shadow_amt": 0.6, "tint_mid": Color("#8a6f62"), "tint_mid_amt": 0.2,
			"tint_high": Color("#ffe4c0"), "tint_high_amt": 0.5, "chroma": 0.1, "loud_sat": 1.7, "black_crush": 0.08,
			"vignette": 0.6, "grain": 0.065, "contrast": 1.18},
		"fog": [Color("#3e0c12"), 0.55], "bg": [Color("#060304"), 0.7], "sky": [Color("#2e080c"), 0.6],
		"moon": [Color("#ffe8d0"), 0.4], "amb": [Color("#e8d6c8"), 0.3],
		"glow": {"intensity": 0.55, "bloom": 0.02, "threshold": 1.05},
	},
	# Night blue (owner 2026-11-20: "midnight lowkey better needs to be more night like"): deep navy
	# dark, a dim moon, a low skyline glow, warm light only where it's lit.
	"midnight": {
		"shader": {"tint_shadow": Color("#1a2644"), "tint_shadow_amt": 0.7, "tint_mid": Color("#4a5c80"), "tint_mid_amt": 0.4,
			"tint_high": Color("#ffd9a8"), "tint_high_amt": 0.25, "chroma": 0.55, "loud_sat": 1.35, "black_crush": 0.06,
			"vignette": 0.5, "grain": 0.02, "contrast": 1.18,
			"edge_light": 0.35, "edge_light_col": Color("#cdd6ea")},
		"fog": [Color("#18223a"), 0.65], "bg": [Color("#030509"), 0.85], "sky": [Color("#121a2e"), 0.75],
		"moon": [Color("#a8bce6"), 0.5], "amb": [Color("#aebcdc"), 0.35],
		"glow": {"intensity": 0.7, "bloom": 0.04, "threshold": 0.95},
		"exposure": 0.72, "moon_energy": 0.52, "sky_glow": 0.6, "amb_mul": 0.92,
		# painted light (2026-11-28 quality pass): walls dark at the streets, lighter at their
		# crowns (heights over the fog floor), contact shadow at wall feet; a warm street glow
		# from below on undersides and the low walls
		"paint": [0.3, 0.0, 38.0, 0.3], "bounce": [Color("#d08a4a"), 0.35],
		# a soft moon (owner: "soften the moon shadows too"): light wrapping round the form, shadows
		# keeping a third of the moonlight, blurred shadow edges
		"moon_soft": [0.45, 0.35], "shadow_blur": 2.5,
	},
	# Liminal (owner 2026-11-28 experiment: "make the game feel liminal, visually"): a place between
	# places at an hour nobody's out. Flat sourceless light (a weak moon, a lifted fill), a thick
	# pale haze that swallows the distance, washed low contrast with lifted blacks, a soft halation
	# glow, grain, soft ink lines. The ambience goes still with it (no birds or steam: ambience.gd).
	# Night (owner: "keep it dark"): midnight's dark with the warmth drained out. Cold grey-green
	# tones, no glow from the skyline (nobody's home), a thicker dark haze, no lit windows, and the
	# only light cold fluorescent pools along the route (the route mask, as polish_c's lamp pools).
	"liminal_night": {
		"shader": {"tint_shadow": Color("#0b1213"), "tint_shadow_amt": 0.6, "tint_mid": Color("#4c5856"), "tint_mid_amt": 0.35,
			"tint_high": Color("#d6efe6"), "tint_high_amt": 0.35, "chroma": 0.0, "loud_sat": 0.9, "black_crush": 0.04,
			"vignette": 0.55, "grain": 0.035, "contrast": 1.05, "ink_strength": 0.7,
			"route_pool": 0.85, "route_pool_col": Color("#cfeee2"), "route_pool_band": 0.0, "route_edge": 0.3, "route_band": 0.0},
		"fog": [Color("#182222"), 0.8], "bg": [Color("#020404"), 0.9], "sky": [Color("#0e1616"), 0.85],
		"moon": [Color("#c8d8d4"), 0.5], "amb": [Color("#b4c8c2"), 0.4],
		"glow": {"intensity": 0.8, "bloom": 0.06, "threshold": 0.85},
		"exposure": 0.7, "moon_energy": 0.45, "sky_glow": 0.05, "fog_mul": 1.8,
		"world": {"win_lit": 0.0}, "route": true,
	},
	# 4 a.m.: an overcast pale lavender-grey, the sky the colour of the haze.
	"liminal_4am": {
		"shader": {"tint_shadow": Color("#5c6070"), "tint_shadow_amt": 0.55, "tint_mid": Color("#b8b2c4"), "tint_mid_amt": 0.35,
			"tint_high": Color("#e8e2ea"), "tint_high_amt": 0.4, "chroma": 0.0, "loud_sat": 0.85, "black_crush": 0.0,
			"vignette": 0.32, "grain": 0.045, "contrast": 0.82},
		"post": {"ramp_lo": 0.1, "ramp_hi": 0.62, "dark_grey": 0.38, "ramp_gamma": 1.25, "ink_strength": 0.4},
		"fog": [Color("#a9a5b6"), 0.92], "bg": [Color("#8e8b9c"), 0.95], "sky": [Color("#b6b0c0"), 0.97],
		"moon": [Color("#f2eee8"), 0.5], "amb": [Color("#d8d4e2"), 0.7],
		"glow": {"intensity": 0.75, "bloom": 0.08, "threshold": 0.92},
		"exposure": 0.78, "moon_energy": 0.35, "sky_glow": 0.15, "sky_fog": 1.0, "fog_mul": 4.0, "amb_mul": 1.5, "fog_level": 3.2,
	},
	# Fluorescent: the sickly yellow-green hum of a lit hall at night, carried out over the roofs.
	"liminal_fluoro": {
		"shader": {"tint_shadow": Color("#4c5238"), "tint_shadow_amt": 0.55, "tint_mid": Color("#c6c59a"), "tint_mid_amt": 0.4,
			"tint_high": Color("#ecebc8"), "tint_high_amt": 0.45, "chroma": 0.0, "loud_sat": 0.8, "black_crush": 0.0,
			"vignette": 0.38, "grain": 0.05, "contrast": 0.84},
		"post": {"ramp_lo": 0.1, "ramp_hi": 0.62, "dark_grey": 0.36, "ramp_gamma": 1.25, "ink_strength": 0.45},
		"fog": [Color("#b4b58a"), 0.92], "bg": [Color("#8e8f6a"), 0.95], "sky": [Color("#c2c19a"), 0.97],
		"moon": [Color("#f4f6e0"), 0.5], "amb": [Color("#e6e6c2"), 0.7],
		"glow": {"intensity": 0.8, "bloom": 0.1, "threshold": 0.9},
		"exposure": 0.75, "moon_energy": 0.3, "sky_glow": 0.1, "sky_fog": 1.0, "fog_mul": 3.5, "amb_mul": 1.4, "fog_level": 3.0,
	},
	# The Gauntlet's training hall (owner 2026-11-21: "stylise it clean white and bright"): a lit
	# white interior, soft shadows, a pale haze, no grain or crush; the gear colours stay the accents.
	"white": {
		"shader": {"tint_shadow": Color("#56627a"), "tint_shadow_amt": 0.5, "tint_mid": Color("#d8dde6"), "tint_mid_amt": 0.15,
			"tint_high": Color("#ffffff"), "tint_high_amt": 0.2, "chroma": 0.0, "loud_sat": 1.25, "black_crush": 0.02,
			"vignette": 0.28, "grain": 0.0, "contrast": 1.14},
		"fog": [Color("#cfd6e0"), 0.8], "bg": [Color("#dfe4ec"), 1.0], "sky": [Color("#e6eaf0"), 1.0],
		"moon": [Color("#ffffff"), 1.0], "amb": [Color("#c8d0dc"), 0.9],
		"glow": {"intensity": 0.25, "bloom": 0.0, "threshold": 1.2},
		"exposure": 0.78, "moon_energy": 1.1, "moon_pitch": -58.0, "sky_glow": 0.0,
		"world": {"clean": 0.35},  # (owner: "add texture to the white": the concrete shows through, softly)
	},
	# Concrete polish options (owner 2026-11-20: "polish the concrete look"; previews, not the
	# default). Each leads with one idea. Keys past the grade: "world" (clean concrete, roof lift,
	# lit-window rhythm, gear-roof fill: global bz_look), "route" (the route mask for route
	# accents), "moon_pitch" (the key's height), "band_haze" (the gear's hue in haze and sky).
	# A "Hard Moon": form and value. One high cool key, roofs the lightest plane, walls mid, the
	# depth in a grey haze; concrete cleaned to its panel joints; every roof lip a crisp bone line.
	"polish_a": {
		"shader": {"tint_shadow": Color("#141a24"), "tint_shadow_amt": 0.45, "tint_mid": Color("#7a8494"), "tint_mid_amt": 0.15,
			"tint_high": Color("#f2ede4"), "tint_high_amt": 0.2, "chroma": 0.1, "loud_sat": 1.3, "black_crush": 0.02,
			"vignette": 0.35, "grain": 0.012, "contrast": 1.12,
			"edge_light": 0.9, "edge_light_col": Color("#e6e4de"), "route_edge": 1.0, "route_band": 0.0},
		"fog": [Color("#2a3038"), 0.7], "bg": [Color("#05070a"), 0.85], "sky": [Color("#1c222c"), 0.75],
		"moon": [Color("#dfe6f2"), 0.6], "amb": [Color("#b8c0cc"), 0.35],
		"glow": {"intensity": 0.5, "bloom": 0.02, "threshold": 1.0},
		"exposure": 0.85, "moon_energy": 1.0, "moon_pitch": -55.0, "sky_glow": 0.5,
		"world": {"clean": 0.75, "roof_lift": 0.15, "win_lit": 0.0}, "route": true,
	},
	# B "Gear Wash": the gear colour does the work. A neutral graphite city; the route's lips
	# drawn and its roofs pooled in the current gear's colour, the gear's own roofs glowing, the
	# haze and sky turning with the gear (the shift wave carries it across the city).
	"polish_b": {
		"shader": {"tint_shadow": Color("#15171b"), "tint_shadow_amt": 0.6, "tint_mid": Color("#6e7278"), "tint_mid_amt": 0.2,
			"tint_high": Color("#e6e4de"), "tint_high_amt": 0.1, "chroma": 0.0, "loud_sat": 1.5, "black_crush": 0.03,
			"vignette": 0.4, "grain": 0.015, "contrast": 1.15, "ramp_mid": 0.12,
			"route_edge": 1.0, "route_band": 1.0, "route_pool": 0.6, "route_pool_band": 1.0},
		"fog": [Color("#1e2126"), 0.6], "bg": [Color("#040506"), 0.85], "sky": [Color("#181a1e"), 0.6],
		"moon": [Color("#d8dce4"), 0.6], "amb": [Color("#c0c4cc"), 0.4],
		"glow": {"intensity": 0.8, "bloom": 0.03, "threshold": 0.95},
		"exposure": 0.8, "moon_energy": 0.85, "moon_pitch": -48.0, "sky_glow": 0.4, "band_haze": 0.06,
		"world": {"clean": 0.5, "roof_lift": 0.05, "band_fill": 0.45, "win_lit": 0.0}, "route": true,
	},
	# C "Lamp Rhythm": light as a graphic. Flat posterised value steps, heavier ink, the route
	# lit by a beat of warm lamp pools, lit floors striping the towers; concrete fully cleaned.
	"polish_c": {
		"shader": {"tint_shadow": Color("#0d1220"), "tint_shadow_amt": 0.6, "tint_mid": Color("#5a6478"), "tint_mid_amt": 0.2,
			"tint_high": Color("#ffe2b8"), "tint_high_amt": 0.45, "chroma": 0.05, "loud_sat": 1.35, "black_crush": 0.05,
			"vignette": 0.45, "grain": 0.01, "contrast": 1.2, "poster": 4.0, "poster_amt": 0.85, "line_px": 1.5,
			"ink_strength": 1.0, "route_pool": 1.0, "route_pool_col": Color("#ffb867"), "route_pool_band": 0.0,
			"route_edge": 0.6, "route_band": 0.0, "edge_light_col": Color("#ffe2b8")},
		"fog": [Color("#141c2c"), 0.7], "bg": [Color("#030509"), 0.85], "sky": [Color("#121a2e"), 0.75],
		"moon": [Color("#a8bce6"), 0.5], "amb": [Color("#aebcdc"), 0.35],
		"glow": {"intensity": 0.9, "bloom": 0.05, "threshold": 0.9},
		"exposure": 0.8, "moon_energy": 0.8, "sky_glow": 0.6,
		"world": {"clean": 1.0, "roof_lift": 0.0, "win_lit": 0.0}, "route": true,
	},
	# 1940s noir (the noir art style's maps, assets/art/noir): warm amber light from windows, signs
	# and lamps against a cool navy night; brick and stone keep their colour, blacks stay inky.
	"noir": {
		"post_shader": "res://shaders/noir/noir_post.gdshader",
		"shader": {"tint_shadow": Color("#0e1a36"), "tint_shadow_amt": 0.6, "tint_mid": Color("#8c6e58"), "tint_mid_amt": 0.12,
			"tint_high": Color("#ffb25e"), "tint_high_amt": 0.22, "black_crush": 0.02, "vignette": 0.5, "grain": 0.03, "contrast": 1.15},
		"post": {"halation": 0.6, "halation_threshold": 0.5, "ink_strength": 0.3, "saturation": 1.05, "toe": 0.03},
		"fog": [Color("#1a2342"), 0.75], "bg": [Color("#04060e"), 0.9], "sky": [Color("#1b2040"), 0.8],
		"moon": [Color("#8fa6dc"), 0.7], "amb": [Color("#7d8cb8"), 0.5],
		"glow": {"intensity": 0.9, "bloom": 0.06, "threshold": 0.85},
		"exposure": 0.9, "moon_energy": 0.4, "sky_glow": 0.9,
	},
	# Synthwave (the synth art style's maps, assets/art/synth): its own sky (indigo to magenta, a
	# banded sun low on the horizon, drawn in the sky so always behind every tower) and its own
	# screen grade (shaders/synth/synth_post.gdshader: cyan/magenta split toning, aberration,
	# scanlines, VHS grain); magenta haze, the glow turned up for the neon.
	"synthwave": {
		"sky_shader": "res://shaders/synth/synth_sky.gdshader",
		"post_shader": "res://shaders/synth/synth_post.gdshader",
		"post": {"tint_shadow": Color("#063a5a"), "tint_shadow_amt": 0.5, "tint_high": Color("#ff4fb4"), "tint_high_amt": 0.3,
			"saturation": 1.2, "contrast": 1.08, "aberration": 0.0012, "scanline": 0.03, "grain": 0.025, "vignette": 0.45},
		"fog": [Color("#4a1a5e"), 0.85], "bg": [Color("#12052a"), 0.9], "sky": [Color("#5a1a5a"), 0.8],
		"moon": [Color("#ff7ab8"), 0.7], "amb": [Color("#9a70ff"), 0.6],
		"glow": {"intensity": 1.1, "bloom": 0.06, "threshold": 0.85},
		"exposure": 1.0, "moon_energy": 0.45, "sky_glow": 0.0, "sky_fog": 0.25, "fog_level": 0.55,
		"synth_sky": {"top": Color("#0d0624"), "mid": Color("#3a0f55"), "hor": Color("#c22a78"), "haze": Color("#ff5a8c"),
			"sun_dir": Vector3(-1.0, 0.2, 0.18), "sun_size": 0.17, "sun_top": Color("#ffe07a"), "sun_bot": Color("#ff2a8a"),
			"sun_energy": 1.35, "stars": 0.5, "grid": 0.35},
	},
	# Round 3 Canted Brutalism art directions (C1-C4): same C geometry, four distinct non-noir/non-synthwave worlds.
	# C1 Blue hour: cold cobalt dusk sky, warm sodium windows, wet-looking grazing concrete sheen (no puddles).
	"c1_blue_hour": {
		"shader": {"tint_shadow": Color("#081d3d"), "tint_shadow_amt": 0.82, "tint_mid": Color("#3c6294"), "tint_mid_amt": 0.45,
			"tint_high": Color("#ffbb68"), "tint_high_amt": 0.58, "chroma": 0.48, "loud_sat": 1.35, "black_crush": 0.02,
			"vignette": 0.28, "grain": 0.015, "contrast": 1.12, "grade_mix": 0.82,
			"edge_light": 0.32, "edge_light_col": Color("#b8d4f0"), "route_edge": 0.55, "route_band": 0.0},
		"fog": [Color("#1d3b62"), 0.82], "bg": [Color("#071329"), 0.90], "sky": [Color("#285284"), 0.85],
		"moon": [Color("#8ab4eb"), 0.65], "amb": [Color("#8cb4e6"), 0.60],
		"glow": {"intensity": 0.68, "bloom": 0.035, "threshold": 0.95},
		"exposure": 0.90, "moon_energy": 0.88, "sky_glow": 0.85,
		"world": {"clean": 0.25, "roof_lift": 0.22}, "route": true,
	},
	# C2 Painted brutalism: crisp clean concrete + big flat band-colour civic supergraphic fields (no text/logos).
	"c2_painted": {
		"shader": {"tint_shadow": Color("#18202c"), "tint_shadow_amt": 0.48, "tint_mid": Color("#7c8490"), "tint_mid_amt": 0.14,
			"tint_high": Color("#ede8de"), "tint_high_amt": 0.18, "chroma": 0.58, "loud_sat": 1.38, "black_crush": 0.015,
			"vignette": 0.22, "grain": 0.010, "contrast": 1.08, "grade_mix": 0.48, "ink_strength": 0.95,
			"edge_light": 0.32, "edge_light_col": Color("#e6e4de"), "route_edge": 0.50, "route_band": 0.0},
		"fog": [Color("#252d38"), 0.72], "bg": [Color("#0b1018"), 0.85], "sky": [Color("#273242"), 0.72],
		"moon": [Color("#e8ecf2"), 0.68], "amb": [Color("#c6cdd8"), 0.52],
		"glow": {"intensity": 0.42, "bloom": 0.015, "threshold": 1.12},
		"exposure": 0.86, "moon_energy": 0.82, "sky_glow": 0.52,
		"world": {"clean": 0.55, "roof_lift": 0.18}, "route": true,
	},
	# C3 Fog & floodlight: dense misty low fog, dark concrete silhouettes, hard white/sodium floodlight cones raking faces.
	"c3_fog_flood": {
		"shader": {"tint_shadow": Color("#111b24"), "tint_shadow_amt": 0.65, "tint_mid": Color("#4a5c6c"), "tint_mid_amt": 0.34,
			"tint_high": Color("#e8f0f6"), "tint_high_amt": 0.42, "chroma": 0.36, "loud_sat": 1.35, "black_crush": 0.008,
			"vignette": 0.30, "grain": 0.020, "contrast": 1.10, "grade_mix": 0.68, "dark_grey": 0.24,
			"edge_light": 0.42, "edge_light_col": Color("#cfdce6"), "route_edge": 0.65, "route_band": 0.0},
		"fog": [Color("#364756"), 0.90], "bg": [Color("#0e161e"), 0.88], "sky": [Color("#2a3a48"), 0.85],
		"moon": [Color("#c8d8e6"), 0.62], "amb": [Color("#8fa4b8"), 0.60],
		"glow": {"intensity": 0.92, "bloom": 0.06, "threshold": 0.78},
		"exposure": 0.86, "moon_energy": 0.58, "sky_glow": 0.55,
		"world": {"clean": 0.30, "roof_lift": 0.22}, "route": true,
	},
	# C4 Dawn concrete: low warm golden-apricot sunrise, soft shadows, pale morning sky, bone & rust weathering.
	"c4_dawn": {
		"shader": {"tint_shadow": Color("#3c4c68"), "tint_shadow_amt": 0.56, "tint_mid": Color("#c49a7e"), "tint_mid_amt": 0.36,
			"tint_high": Color("#f8dac0"), "tint_high_amt": 0.58, "chroma": 0.55, "loud_sat": 1.25, "black_crush": 0.0,
			"vignette": 0.18, "grain": 0.012, "contrast": 1.03, "grade_mix": 0.40, "dark_grey": 0.32, "ramp_hi": 0.68,
			"edge_light": 0.22, "edge_light_col": Color("#f5e6d2")},
		"fog": [Color("#8c7770"), 0.88], "bg": [Color("#3b4c68"), 0.92], "sky": [Color("#bd927e"), 0.90],
		"moon": [Color("#fabc7e"), 0.84], "amb": [Color("#dec2b0"), 0.70],
		"glow": {"intensity": 0.38, "bloom": 0.018, "threshold": 1.15},
		"exposure": 0.86, "moon_energy": 0.88, "sky_glow": 1.05,
		"world": {"clean": 0.18, "roof_lift": 0.14}, "route": false,
	},
}


## prefer: a map's own look (an art style's), over the saved one but not over --look=.
static func current(prefer := "") -> String:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--look="):
			var n := a.substr(7)
			if PRESETS.has(n):
				return n
	if PRESETS.has(prefer):
		return prefer
	var cf := ConfigFile.new()
	if cf.load(CFG) == OK:
		var n: String = cf.get_value("look", "name", DEFAULT)
		if PRESETS.has(n):
			return n
	return DEFAULT


static func save(n: String) -> void:
	var cf := ConfigFile.new()
	cf.set_value("look", "name", n)
	cf.save(CFG)


static func next(n: String) -> String:
	return ORDER[(ORDER.find(n) + 1) % ORDER.size()]


## A per-band env dict (level.gd _env_for) with the look's tints mixed over it.
static func tint_env(e: Dictionary, n: String) -> Dictionary:
	var p: Dictionary = PRESETS.get(n, {})
	for k in ["fog", "bg", "sky", "amb"]:
		if p.has(k) and e.has(k if k != "sky" else "fog"):
			var base: Color = e.get(k, e["fog"])
			var t: Array = p[k]
			# (keep the band's brightness: tint the hue, not the level)
			var c: Color = t[0]
			var lb := base.get_luminance()
			var lc := maxf(c.get_luminance(), 0.01)
			var tc := Color(c.r / lc * lb, c.g / lc * lb, c.b / lc * lb, 1.0) if k != "bg" else c
			e[k] = base.lerp(tc, float(t[1]))
	if p.has("band_haze") and e.has("band"):  # (the gear's hue in the haze, sky and dark: polish_b)
		var b: Color = e["band"]
		var l := b.get_luminance()
		var hv := Vector3(b.r - l, b.g - l, b.b - l).normalized() * float(p["band_haze"])
		var hc := Color(hv.x, hv.y, hv.z, 0.0)
		for k in ["fog", "sky"]:
			e[k] = (e.get(k, e["fog"]) as Color) + hc
			e[k] = Color(maxf(e[k].r, 0.0), maxf(e[k].g, 0.0), maxf(e[k].b, 0.0), 1.0)
		e["bg"] = (e["bg"] as Color) + hc * 0.25
	if p.has("fog_level"):  # (a look that wants its haze darker than the band's: synthwave)
		e["fog"] = (e["fog"] as Color) * float(p["fog_level"])
		e["sky"] = (e.get("sky", e["fog"]) as Color) * float(p["fog_level"])
	return e
