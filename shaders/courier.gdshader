shader_type spatial;
render_mode ambient_light_disabled, specular_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
varying vec3 bz_base;  // (Mobile renderer: the emitted colour, linear, for light()'s pass sum)
// Lit by its own unshadowed lights in its own world (the first-person arms, RenderMatch.own_lights):
// Compatibility drew those in the base pass, so no pass sum whatever the moon does.
uniform bool own_lights = false;
// The courier (BEZEL_COURIER=1): character_npr.gdshader's Deadlock light, plus the courier's
// baked atlas (tools/blender/courier_bake.py) and a few materials drawn on top of it:
//   shell      white satin plates: faint mottling, rubbed edges, a soft highlight
//   undersuit  matte technical weave (a tiling pattern under the fabric mask)
//   grip       knurled rubber on the palms, finger pads and soles
//   visor      glossy black with a sky-strip reflection
//   bands      Still / Drift / Rush / Redline accents, glowing faintly
// Hue comes from the vertex colours (crisp boundaries at any distance); the atlas carries
// everything else. The mannequin keeps character_npr.gdshader untouched.

#include "res://shaders/deadlock_core.gdshaderinc"

uniform vec4 albedo : source_color = vec4(1.0);
// R mottle (0.5 = x1), G edge wear, B glow mask.
uniform sampler2D detail_map : hint_default_black, filter_linear_mipmap;
uniform sampler2D normal_map : hint_normal, filter_linear_mipmap;
// R ambient occlusion, G roughness, B fabric mask, A grip mask.
uniform sampler2D orm_map : hint_default_white, filter_linear_mipmap;

uniform float normal_strength = 1.0;
uniform float shell_normal = 0.3;   // share of the baked normal kept on the shell plates
uniform float ao_strength = 0.9;
uniform vec3 wear_shell : source_color = vec3(0.74, 0.72, 0.69);   // rubbed shell edge (sRGB)
uniform vec3 wear_fabric : source_color = vec3(0.26, 0.27, 0.30);  // scuffed undersuit edge (sRGB)
uniform float wear_amount = 0.6;
uniform float glow = 0.9;
uniform float weave_scale = 1400.0;  // threads per atlas unit (under a millimetre on the arms)
uniform float weave_depth = 0.06;
uniform float knurl_scale = 650.0;   // diamonds per atlas unit (~2 mm)
uniform float knurl_depth = 0.04;
uniform float spec_strength = 0.55;
uniform float sky_strength = 1.6;    // the visor's reflection
uniform float ambient_scale = 0.45;  // the ambient's share (1.0 before 2026-11-20)

varying float c_rough;
// Gloves (scripts/cosmetics; owner 2026-11-24): the arm meshes carry a hand mask in CUSTOM0 (r: the
// hand and fingers, g: the fingertips; CourierRig.mask_hands), the glove takes those.
// Clean panels (owner 2026-11-24: "the gloves look less interesting because of the player's base
// texture, paint the base character with white panels"): the shell plates a clean white, the
// undersuit graphite, the seams from the bake's occlusion, little mottle or wear.
uniform bool clean = true;
uniform vec3 panel_col : source_color = vec3(0.92, 0.92, 0.9);
uniform vec3 suit_col : source_color = vec3(0.13, 0.135, 0.15);
uniform bool glove_on = false;
uniform vec3 glove_a : source_color = vec3(0.17, 0.18, 0.2);
uniform vec3 glove_b : source_color = vec3(0.1, 0.1, 0.12);
uniform int glove_pattern = 0;  // 0 solid, 1 stripes, 2 camo, 3 weave
uniform bool glove_cut = false;  // fingerless: the tips stay bare
// a designed glove: a colour and a material per zone (0 cuff, 1 back, 2 palm, 3 knuckles, 4 finger
// backs, 5 finger grips, 6 tips; CourierRig.mask_hands: one-hot in CUSTOM1 / CUSTOM2), stitched seams
// where zones meet.
// zone_pat: 0 leather, 1 stripes, 2 camo, 3 carbon weave, 4 grip dots, 5 hard armour, 6 mesh
uniform bool glove_zones = false;
uniform vec4 zone_col[7] : source_color;
uniform int zone_pat[7];
uniform vec4 stitch_col : source_color = vec4(0.85, 0.85, 0.8, 1.0);
// the rarest gloves glow in the gear you're in (owner 2026-11-24: "gear colour glow only in highly
// rare ones"): how much each zone glows, the stitching too; rgb = the gear's colour, a = the flare on
// a shift (Viewmodel sets bz_gear_glow). zone_pat 7: circuit traces (only the traces glow),
// 8: chevrons running toward the fingertips.
uniform float zone_glow[7];
uniform float stitch_glow = 0.0;
global uniform vec4 bz_gear_glow;
varying float v_glove;
varying float v_tip;
varying vec4 v_zone_a;  // zone weights, one-hot per vertex (CUSTOM1: zones 0-3, CUSTOM2: 4-6)
varying vec3 v_zone_b;

void vertex() {
	v_glove = CUSTOM0.r;
	v_tip = CUSTOM0.g;
	v_zone_a = CUSTOM1;
	v_zone_b = CUSTOM2.rgb;
}

float g_hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float g_noise(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3.0 - 2.0 * f);
	return mix(mix(g_hash(i), g_hash(i + vec2(1, 0)), f.x), mix(g_hash(i + vec2(0, 1)), g_hash(i + vec2(1, 1)), f.x), f.y);
}
varying float c_mot;  // fake-material strength for the stylised highlight (0 matte .. 1 gloss)

// Fade a tiling detail out once a period gets near a pixel, so it never shimmers.
float detail_fade(vec2 p) {
	vec2 w = fwidth(p);
	return 1.0 - smoothstep(0.18, 0.5, max(w.x, w.y));
}

// Tangent-space slope of a basket weave: threads along u on one checker, along v on the other.
vec2 weave_slope(vec2 p) {
	vec2 c = floor(p);
	vec2 f = fract(p);
	float along_u = mod(c.x + c.y, 2.0);
	// Thread profile sin(pi f) across, a gentle rise and fall along (over/under).
	vec2 s;
	if (along_u > 0.5) {
		s = vec2(0.35 * PI * cos(PI * f.x) * sin(PI * f.y), PI * cos(PI * f.y));
	} else {
		s = vec2(PI * cos(PI * f.x), 0.35 * PI * cos(PI * f.y) * sin(PI * f.x));
	}
	return s;
}

// Diamond knurl: h = sin(2 pi a) sin(2 pi b), a = u + v, b = u - v.
vec2 knurl_slope(vec2 p) {
	float a = TAU * (p.x + p.y);
	float b = TAU * (p.x - p.y);
	float da = cos(a) * sin(b);
	float db = sin(a) * cos(b);
	return TAU * vec2(da + db, da - db);
}

void fragment() {
	vec4 det = texture(detail_map, UV);
	vec4 orm = texture(orm_map, UV);
	float fabric = orm.b;
	float grip = orm.a;

	// Colour: vertex colour x mottle, rubbed edges, then AO in the gaps.
	vec3 c = BZ_IN4(albedo).rgb * COLOR.rgb;
	if (clean) {
		// (the accents keep their own colour: they're the vertex colour's saturated bits)
		vec3 vc = BZ_IN4(albedo).rgb * COLOR.rgb;
		float sat = max(vc.r, max(vc.g, vc.b)) - min(vc.r, min(vc.g, vc.b));
		vec3 base = mix(BZ_IN3(panel_col), BZ_IN3(suit_col), max(fabric, grip * 0.85));
		c = mix(base, vc, smoothstep(0.2, 0.45, sat));
		c *= 0.97 + 0.06 * det.r;
		c = mix(c, mix(BZ_IN3(wear_shell), BZ_IN3(wear_fabric), fabric), det.g * wear_amount * 0.2);
	} else {
		c *= 0.9 + 0.2 * det.r;
		vec3 worn = mix(BZ_IN3(wear_shell), BZ_IN3(wear_fabric), fabric);
		c = mix(c, worn * mix(1.0, 0.6, fabric), det.g * wear_amount);
		c *= mix(0.86, 1.0, 1.0 - grip);  // rubber reads a touch darker than the suit
	}
	// Glass (roughness near 0, the visor) takes no AO: it reflects, and its thin overlay bakes
	// blotchy occlusion against the head underneath.
	float glass = 1.0 - smoothstep(0.06, 0.14, orm.g);
	float ao = mix(1.0, orm.r, ao_strength * (1.0 - glass));
	float gm = glove_on ? clamp(v_glove * 1.6 - 0.3, 0.0, 1.0) * (glove_cut ? 1.0 - smoothstep(0.3, 0.42, v_tip) : 1.0) : 0.0;
	vec3 glow_e = vec3(0.0);  // (a rare glove's glow)
	vec3 glove_col = vec3(0.0);  // (the glove's own colour, lifted a little so it reads in the dark)
	float armor = 0.0;
	if (gm > 0.0 && glove_zones) {
		// the strongest zone here, and the runner-up's weight for the seam
		float zw[7] = float[7](v_zone_a.x, v_zone_a.y, v_zone_a.z, v_zone_a.w, v_zone_b.x, v_zone_b.y, v_zone_b.z);
		int z = 0;
		for (int k = 1; k < 7; k++) { if (zw[k] > zw[z]) { z = k; } }
		float second = 0.0;
		for (int k = 0; k < 7; k++) { if (k != z) { second = max(second, zw[k]); } }
		int pat = zone_pat[z];
		vec3 gc = BZ_IN4(zone_col[z]).rgb;
		float trace = 1.0;  // (where in the zone it glows: all of it, or the pattern's lines)
		if (pat == 1) { gc = mix(gc, vec3(0.05), step(0.5, fract(UV.y * 70.0 + UV.x * 70.0))); }
		else if (pat == 2) { gc *= mix(0.55, 1.15, step(0.5, g_noise(UV * 150.0) * 0.7 + g_noise(UV * 380.0) * 0.3)); }
		else if (pat == 3) { vec2 w = floor(UV * 900.0); gc *= 0.75 + 0.35 * mod(w.x + w.y, 2.0); }
		else if (pat == 4) { vec2 d = fract(UV * 520.0) - 0.5; gc *= mix(1.0, 0.55, smoothstep(0.22, 0.18, length(d))); }
		else if (pat == 5) { armor = 1.0; gc *= 1.05; }
		else if (pat == 6) { vec2 d = fract(UV * 700.0) - 0.5; gc *= mix(1.0, 0.45, step(0.3, max(abs(d.x), abs(d.y)))); }
		else if (pat == 7) {
			vec2 q = UV * 140.0;
			float tr = max(step(0.9, fract(q.x)) * step(0.45, fract(q.y * 0.25 + floor(q.x) * 0.37)),
				step(0.9, fract(q.y)) * step(0.45, fract(q.x * 0.25 + floor(q.y) * 0.53)));
			trace = tr;
			gc *= 0.85;
		}
		else if (pat == 8) {
			float ch = fract(UV.y * 60.0 - TIME * 1.6 + abs(fract(UV.x * 30.0) - 0.5) * 1.4);
			trace = smoothstep(0.62, 0.7, ch) * (1.0 - smoothstep(0.86, 0.94, ch));
			gc *= 0.85;
		}
		else { gc *= 0.93 + 0.12 * g_noise(UV * 900.0); }  // leather grain
		// seams: where the zone changes, a darker welt with stitches along it
		float seam = 1.0 - smoothstep(0.0, 0.22, zw[z] - second);
		float stitch = seam * step(0.55, fract((UV.x + UV.y) * 900.0));
		gc = mix(gc, gc * 0.45, seam * 0.7);
		gc = mix(gc, BZ_IN4(stitch_col).rgb, stitch * 0.9);
		gc *= 0.92 + 0.12 * det.r;
		float gl = max(zone_glow[z] * trace, stitch * stitch_glow) * gm;
		if (gl > 0.0) {
			gc = mix(gc, bz_gear_glow.rgb, gl);
			glow_e = bz_gear_glow.rgb * gl * (1.3 + 2.2 * bz_gear_glow.a);
		}
		c = mix(c, gc, gm);
		glove_col = gc * gm;
	} else if (gm > 0.0) {
		float k = 0.0;
		if (glove_pattern == 1) { k = step(0.5, fract(UV.y * 90.0 + UV.x * 40.0)); }
		else if (glove_pattern == 2) { k = step(0.52, g_noise(UV * 160.0) * 0.7 + g_noise(UV * 420.0) * 0.3); }
		else if (glove_pattern == 3) { vec2 w = floor(UV * 900.0); k = mod(w.x + w.y, 2.0) * 0.6; }
		vec3 gc = mix(BZ_IN3(glove_a), BZ_IN3(glove_b), k) * (0.9 + 0.2 * det.r);
		c = mix(c, gc, gm);
		glove_col = gc * gm;
	}
	dl_albedo = c * ao;

	// Normal: the baked map (gaps, grooves, the sculpt's curvature), then weave / knurl.
	vec3 nt;
	nt.xy = texture(normal_map, UV).xy * 2.0 - 1.0;
	nt.z = sqrt(max(0.0, 1.0 - dot(nt.xy, nt.xy)));
	// The shell plates are boxy on the game mesh and rounded on the sculpt, so their baked
	// normal bends hard near the borders and the satin highlight turns it into crinkles: keep
	// a little of it there. Gaps, fabric, rubber and glass take it at full strength.
	float shell = smoothstep(0.30, 0.34, orm.g) * (1.0 - smoothstep(0.52, 0.58, orm.g)) * (1.0 - fabric) * (1.0 - grip);
	nt.xy *= normal_strength * mix(1.0, shell_normal, shell) * (1.0 - 0.8 * gm);  // (a glove is smooth)
	vec2 pw = UV * weave_scale;
	vec2 pk = UV * knurl_scale;
	vec2 slope = (weave_slope(pw) * (weave_depth * fabric * (1.0 - grip) * detail_fade(pw))
		+ knurl_slope(pk) * (knurl_depth * grip * detail_fade(pk))) * (1.0 - gm);
	nt.xy -= slope;
	vec3 n = normalize(TANGENT * nt.x + BINORMAL * nt.y + NORMAL * nt.z);
	vec3 n_geo = NORMAL;
	NORMAL = n;

	c_rough = clamp(orm.g, 0.03, 1.0);
	c_rough = mix(c_rough, mix(0.75, 0.28, armor), gm * (glove_zones ? 1.0 : 0.0));  // (leather matte, armour shines)
	c_mot = 1.0 - c_rough;

	dl_fres = dl_fresnel_view(n_geo);
	dl_up = dl_up_of(n_geo, INV_VIEW_MATRIX);
	ALBEDO = vec3(1.0);
	ROUGHNESS = 1.0;
	// (ambient_scale: the white shell read as lit in the city's shadows, owner 2026-11-20: "the
	// player model doesnt react to the lighting"; the sun and lamps do the lighting, the ambient
	// only lifts the darks)
	vec3 e = dl_ambient_term(n, VIEW, dl_albedo, dl_fres, dl_up) * ambient_scale;

	// Sky reflection: brighter as the reflected ray turns up, strong on the visor, a faint
	// sheen on the satin shell, nothing on fabric and rubber. A soft gradient rather than a
	// sharp strip, so the visor's few facets don't show as steps.
	vec3 r = (INV_VIEW_MATRIX * vec4(reflect(-VIEW, n), 0.0)).xyz;
	float gloss = pow(c_mot, 6.0);
	float band = smoothstep(-0.35, 0.65, r.y);
	float fr = pow(1.0 - clamp(dot(n, VIEW), 0.0, 1.0), 3.0);
	e += dl_ambient.rgb * sky_strength * gloss * band * (0.35 + 0.65 * fr) * ao;

	// The band accents glow faintly in the dark city.
	e += BZ_IN4(albedo).rgb * COLOR.rgb * det.b * glow * (1.0 - gm);
	e += glow_e;
	e += glove_col * 0.4;  // (a glove keeps its colour in shadow and in a night city: the hand's often backlit, and the grade inks dark lumas)
	EMISSION = e;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
	bz_base = EMISSION;
#endif
}

void light() {
	vec3 bz_d0 = DIFFUSE_LIGHT;
	DIFFUSE_LIGHT += dl_light_term(NORMAL, LIGHT, VIEW, LIGHT_COLOR, ATTENUATION, dl_albedo, dl_fres, dl_up);
	// Stylised highlight: a soft-edged blob whose size and strength follow the roughness.
	vec3 h = normalize(LIGHT + VIEW);
	float ndh = max(dot(NORMAL, h), 0.0);
	float ndl = max(dot(NORMAL, LIGHT), 0.0);
	float expo = exp2(mix(7.0, 2.0, c_rough));
	float s = pow(ndh, expo);
	s = smoothstep(0.12, 0.9, s) * ndl;  // soft-edged: a hard edge traces every ripple
	float k = spec_strength * c_mot * c_mot;
	DIFFUSE_LIGHT += s * k * ATTENUATION * LIGHT_COLOR / PI * light_scale;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	if (LIGHT_IS_DIRECTIONAL && bz_moon_soft.z > 0.5 && !own_lights) {  // (Compatibility's shadowed-light pass sum: bz_color)
		DIFFUSE_LIGHT = bz_d0 + BZ_PASS_ADD(bz_base, max(DIFFUSE_LIGHT - bz_d0, vec3(0.0)));
	}
#endif
}
