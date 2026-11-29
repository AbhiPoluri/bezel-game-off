shader_type spatial;
render_mode ambient_light_disabled, fog_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
varying vec3 bz_base;  // (Mobile renderer: the emitted colour, linear, for light()'s pass sum)
// Noir art style: every building surface of a noir map (bricks, stone, stucco, roofs, iron, the far
// level of detail), one material per family (assets/art/noir/materials). gl_compatibility, a fixed
// handful of texture reads, no loops.
//
//  * PBR set: colour, normal, roughness + AO (packed: R = AO, G = roughness) for two texture sets per
//    family, blended in big soft patches, plus rectangular repairs in the second set.
//  * World-space ageing done here, not baked: soot under the top edge, leaks down from cornices and
//    from every sill, dirt rising from the haze floor, worn corners and edges.
//  * Per building (vertex COLOR): rgb a tint (0.5 neutral), a a seed (texture offset, windows).
//  * Roofs (mode 1): rain-darkened, puddles smooth and mirror-dark, catching lamps and the sky.
//  * Windows: noir_windows.gdshaderinc. Light: its own (ambient from dl_ambient, lambert + a
//    roughness-driven highlight for the moon and lamps), then the layered night air (noir_common).
// Mesh data (tools/blender/art_noir/build_city.py): UV metres (walls: along the face from its left
// edge, down from the block's top), UV2 = (face width, window style).

#include "res://shaders/noir/noir_common.gdshaderinc"
#include "res://shaders/noir/noir_windows.gdshaderinc"

uniform int mode = 0;  // 0 walls, 1 roofs, 2 metal (projected), 3 far (no textures, windows only)
uniform sampler2D a_col : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D a_nrm : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D a_orm : hint_default_white, filter_linear_mipmap, repeat_enable;
uniform sampler2D b_col : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D b_nrm : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D b_orm : hint_default_white, filter_linear_mipmap, repeat_enable;
uniform vec2 a_tile = vec2(1.4, 1.4);
uniform vec2 b_tile = vec2(1.6, 1.6);
uniform float b_amount = 0.35;
uniform float patches = 0.12;            // share of rectangular repairs
uniform sampler2D grime_tex : hint_default_white, filter_linear_mipmap, repeat_enable;
uniform sampler2D leak_tex : hint_default_black, filter_linear_mipmap, repeat_enable;
uniform float grime = 0.5;
uniform float leak = 0.5;
uniform float soot = 0.45;
uniform float dirt = 0.5;
uniform float wear = 0.5;
uniform float wet = 0.0;
uniform vec4 base_tint : source_color = vec4(1.0, 1.0, 1.0, 1.0);
uniform float tint_mix = 1.0;
uniform float saturation = 1.0;
uniform float normal_strength = 1.0;
uniform float metallic = 0.0;
uniform vec4 far_col : source_color = vec4(0.3, 0.2, 0.16, 1.0);
uniform vec4 bounce_col : source_color = vec4(1.0, 0.52, 0.22, 1.0);  // warm light from the streets below
uniform float bounce = 0.0;
uniform float bounce_height = 45.0;
uniform vec4 sky_ref : source_color = vec4(0.09, 0.11, 0.2, 1.0);       // what wet surfaces and glass reflect
uniform vec4 glow_ref : source_color = vec4(0.9, 0.5, 0.22, 1.0);       // ...low down: the city's glow

varying vec3 wpos;
varying vec3 wnrm;
varying vec4 vcol;
varying vec2 face;
varying float air_a;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	vcol = COLOR;
	face = UV2;
}

vec3 unpack_n(vec4 t) {
	vec2 xy = (t.xy * 2.0 - 1.0) * normal_strength;
	return vec3(xy, sqrt(clamp(1.0 - dot(xy, xy), 0.0, 1.0)));
}

void fragment() {
	vec3 n = normalize(wnrm);
	float seed = vcol.a;
	vec2 off = vec2(seed * 37.31, seed * 11.97);
	vec2 uv = UV;
	bool vert = abs(n.y) < 0.6;
	// texture space: walls along the face and down the world (stacked blocks share brick courses),
	// tops in plan, metal on the dominant side axis
	vec2 tuv = vec2(uv.x, -wpos.y);
	if (mode == 1 || !vert) {
		tuv = wpos.xz;
	} else if (mode == 2) {
		tuv = abs(n.x) > abs(n.z) ? vec2(wpos.z, -wpos.y) : vec2(wpos.x, -wpos.y);
	}
	vec3 c;
	vec3 tn = vec3(0.0, 0.0, 1.0);
	float ao = 1.0;
	float rough = 0.85;
	float nz = n_noise(wpos * 0.11 + seed * 31.0) * 0.65 + n_noise(wpos * 0.37) * 0.35;
	if (mode == 3) {
		c = BZ_IN4(far_col).rgb * (0.8 + 0.4 * nz);
	} else {
		vec4 ca = BZ_IN4(texture(a_col, tuv / a_tile + off));
		vec4 cb = BZ_IN4(texture(b_col, tuv / b_tile + off * 1.7));
		vec4 na = texture(a_nrm, tuv / a_tile + off);
		vec4 nb = texture(b_nrm, tuv / b_tile + off * 1.7);
		vec4 oa = texture(a_orm, tuv / a_tile + off);
		vec4 ob = texture(b_orm, tuv / b_tile + off * 1.7);
		float bm = smoothstep(1.0 - b_amount - 0.06, 1.0 - b_amount + 0.06, nz);
		// rectangular repairs: a few wall cells laid in the second set
		vec2 pc = floor(tuv / vec2(2.1, 1.4) + seed * 13.0);
		bm = max(bm, step(1.0 - patches, n_hash(vec3(pc, seed * 7.0))) * step(0.4, n_noise(wpos * 0.5)));
		c = mix(ca.rgb, cb.rgb, bm);
		tn = normalize(mix(unpack_n(na), unpack_n(nb), bm));
		vec2 orm = mix(oa.rg, ob.rg, bm);
		ao = orm.r;
		rough = orm.g;
	}
	c = mix(vec3(dot(c, vec3(0.299, 0.587, 0.114))), c, saturation);
	c *= BZ_IN4(base_tint).rgb * mix(vec3(1.0), vcol.rgb * 2.0, tint_mix);
	float g = texture(grime_tex, tuv / 6.0 + off * 0.3).r;
	c *= mix(1.0, 0.72 + 0.42 * g, grime);
	float leakw = 0.0;
	vec3 emit = vec3(0.0);
	vec3 skyc = mix(BZ_IN4(glow_ref).rgb, BZ_IN4(sky_ref).rgb, clamp((wpos.y - abyss_top) / 60.0, 0.0, 1.0));
	if (vert && mode != 2) {
		float from_top = uv.y;
		float lk_tex = texture(leak_tex, vec2(uv.x / 3.2, uv.y / 7.0) + off).r;
		// soot under the top edge, blotchy
		c *= 1.0 - soot * (1.0 - smoothstep(0.0, 3.5, from_top)) * (0.5 + 0.5 * n_noise(vec3(uv.x * 0.8, from_top, seed * 5.0)));
		// leaks from the cornice
		leakw = (1.0 - smoothstep(0.0, 9.0, from_top)) * 0.7;
		// dirt rising from the haze floor
		float above = wpos.y - abyss_top;
		c *= 1.0 - dirt * (1.0 - smoothstep(0.0, 7.0, above + 3.0 * n_noise(vec3(uv.x * 0.5, 0.0, seed)))) * 0.6;
		// worn corners and the top edge: chipped lighter, rough
		float edge = min(min(uv.x, face.x - uv.x), from_top);
		if (face.x > 0.0) {
			float wv = (1.0 - smoothstep(0.0, 0.22, edge)) * smoothstep(0.45, 0.7, n_noise(wpos * 3.1) * 0.6 + nz * 0.5);
			c = mix(c, c * 1.7 + vec3(0.03), wv * wear);
		}
		if (mode != 3) {
			noir_window(uv, face, seed, skyc, c, emit, rough, leakw);
		} else {
			float r0 = rough;
			noir_window(uv, face, seed, skyc, c, emit, r0, leakw);
		}
		c *= 1.0 - leak * clamp(leakw, 0.0, 1.0) * lk_tex;
	}
	float wetm = 0.0;
	if (mode == 1 || (mode == 0 && !vert && n.y > 0.0)) {
		// rain: the whole roof a little darker and glossier, puddles dark and mirror-smooth
		float pud = smoothstep(0.5, 0.66, n_noise(vec3(tuv * 0.42, seed * 9.0)) * 0.75 + g * 0.35);
		wetm = wet * (0.35 + 0.65 * pud);
		c *= 1.0 - wetm * 0.55;
		rough = mix(rough, 0.06, wetm);
		tn = normalize(mix(tn, vec3(0.0, 0.0, 1.0), pud * wet));
	}
	if (bounce > 0.0) {
		float hb = clamp((wpos.y - abyss_top) / bounce_height, 0.0, 1.0);
		emit += c * BZ_IN4(bounce_col).rgb * bounce * (1.0 - hb) * (vert ? 1.0 : 0.5);
	}
	vec3 bn = n;
	if (mode != 3) {
		vec3 T = abs(n.y) > 0.9 ? vec3(1.0, 0.0, 0.0) : normalize(cross(vec3(0.0, 1.0, 0.0), n));
		vec3 B = normalize(cross(n, T));
		bn = normalize(T * tn.x + B * tn.y + n * tn.z);
	}
	NORMAL = normalize((VIEW_MATRIX * vec4(bn, 0.0)).xyz);
	// wet surfaces and glass mirror the sky and the city's glow (cheap: no reflection probe)
	// (what the reflection sees: the night sky up high, the city's glow toward the horizon)
	float fres = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 4.0);
	vec3 rv = reflect(-normalize((INV_VIEW_MATRIX * vec4(VIEW, 0.0)).xyz), bn);
	vec3 refl = mix(BZ_IN4(glow_ref).rgb, BZ_IN4(sky_ref).rgb, smoothstep(0.0, 0.35, rv.y));
	emit += refl * fres * (wetm * 0.9 + (rough < 0.2 ? 0.4 : 0.0));
	vec3 alb = clamp(c, 0.0, 1.0);
	ALBEDO = alb;
	ROUGHNESS = rough;
	METALLIC = metallic;
	AO = ao;
	vec4 air = noir_air(wpos, CAMERA_POSITION_WORLD);
	air_a = air.a;
	EMISSION = mix(alb * dl_ambient.rgb * ao + emit, air.rgb, air.a);
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
	bz_base = EMISSION;
#endif
}

void light() {
	vec3 bz_d0 = DIFFUSE_LIGHT;
	vec3 bz_s0 = SPECULAR_LIGHT;
	float ndl = max(dot(NORMAL, LIGHT), 0.0);
	float k = (1.0 - air_a) * ATTENUATION;
	DIFFUSE_LIGHT += LIGHT_COLOR * ndl * k / PI;
	vec3 h = normalize(LIGHT + VIEW);
	float r = max(ROUGHNESS, 0.04);
	float p = 2.0 / (r * r * r * r) - 2.0;
	float spec = pow(max(dot(NORMAL, h), 0.0), min(p, 2048.0)) * (p + 8.0) / (8.0 * PI);
	SPECULAR_LIGHT += LIGHT_COLOR * ndl * k * spec * mix(0.04, 1.0, METALLIC) / PI;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	if (LIGHT_IS_DIRECTIONAL && bz_moon_soft.z > 0.5) {  // (Compatibility's shadowed-light pass sum: bz_color)
		vec3 s = (DIFFUSE_LIGHT - bz_d0) * ALBEDO * (1.0 - METALLIC) + (SPECULAR_LIGHT - bz_s0);
		DIFFUSE_LIGHT = bz_d0;
		SPECULAR_LIGHT = bz_s0 + BZ_PASS_ADD(bz_base, max(s, vec3(0.0)));
	}
#endif
}
