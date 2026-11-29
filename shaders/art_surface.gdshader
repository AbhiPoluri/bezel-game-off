shader_type spatial;
render_mode ambient_light_disabled, specular_disabled, fog_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
varying vec3 bz_base;  // (Mobile renderer: the emitted colour, linear, for light()'s pass sum)
// Art-kit surfaces (docs/ART_HOOK.md): the meshes an art style exports for a map (Blender .glb
// chunks), drawn in the world's own lighting (deadlock_core: dl_ambient, the sun and lamps) and the
// city's abyss fog, so they sit with the game's remaining pieces. Style-agnostic: a style is a set
// of materials (.tres) that pick textures, tints and window colours for this one shader.
//
// What the mesh carries (written by the exporter, e.g. tools/blender/art_noir/build_city.py):
//   UV    metres. Walls: (along the face, down from the block's top); along runs to the right
//         looking at the face (cross(up, normal)). Roofs: plan metres. mode 2: box-projected metres.
//   UV2   (face width m, window style): 0 none, 1 punched, 2 piers + spandrels, 3 ribbon, 4 shopfront
//   COLOR rgb: the building's tint (0.5 = neutral), a: its seed (window pattern, texture offset).
// Windows are drawn here, not modelled: a bay grid fitted to the face, lit rooms from an
// interiors atlas, dark glass, frames, sills, lintels (no triangles, no protrusions).

#include "res://shaders/deadlock_core.gdshaderinc"

global uniform vec4 dl_fog;
#include "res://shaders/cover.gdshaderinc"
global uniform vec4 bz_snow;  // settled snow (level.gd; as world_surface.gdshaderinc): tops whiten
uniform bool use_abyss = true;
uniform float abyss_top = -6.0;
uniform float abyss_depth = 28.0;
uniform float haze_gain = 1.75;
uniform float mist = 0.45;

uniform int mode = 0;  // 0 walls, 1 roofs, 2 box-projected (metal, trim), 3 far (untextured, windows only)
uniform sampler2D a_col : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D a_nrm : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D b_col : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D b_nrm : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec2 a_tile = vec2(1.4, 1.4);  // metres one texture repeat covers
uniform vec2 b_tile = vec2(1.6, 1.6);
uniform float b_amount = 0.35;          // share of the surface the second set takes, in big patches
uniform sampler2D grime_tex : hint_default_white, filter_linear_mipmap, repeat_enable;
uniform sampler2D leak_tex : hint_default_black, filter_linear_mipmap, repeat_enable;
uniform float grime = 0.5;
uniform float leak = 0.5;
uniform float wet = 0.0;                // roofs: dark wet patches
uniform vec4 base_tint : source_color = vec4(1.0, 1.0, 1.0, 1.0);
uniform float tint_mix = 1.0;           // how much the vertex tint counts
uniform float saturation = 1.0;
uniform float normal_strength = 1.0;
uniform vec4 far_col : source_color = vec4(0.3, 0.2, 0.16, 1.0);

uniform sampler2D interiors : source_color, filter_linear_mipmap, repeat_enable;
uniform float atlas_n = 4.0;
uniform vec4 lit_warm : source_color = vec4(1.0, 0.6, 0.26, 1.0);
uniform vec4 lit_cool : source_color = vec4(0.6, 0.85, 1.0, 1.0);
uniform float lit_energy = 2.4;
uniform float lit_share = 0.3;
uniform float cool_share = 0.1;
uniform vec4 glass_col : source_color = vec4(0.025, 0.03, 0.045, 1.0);
uniform vec4 frame_col : source_color = vec4(0.045, 0.04, 0.035, 1.0);
uniform vec4 trim_col : source_color = vec4(0.62, 0.57, 0.5, 1.0);     // sills, lintels
uniform vec4 spandrel_col : source_color = vec4(0.16, 0.11, 0.07, 1.0); // deco spandrels
uniform float floor_h = 3.4;
uniform vec4 bounce_col : source_color = vec4(1.0, 0.55, 0.25, 1.0);  // warm light from the streets below
uniform float bounce = 0.0;          // its strength at the haze floor
uniform float bounce_height = 45.0;  // m above the haze floor it fades out by
uniform float halo = 0.35;           // warm spill on the wall round a lit window
uniform float top_band = 1.3;  // no windows this far under a block's top (parapet / cornice zone)

varying vec3 wpos;
varying vec3 wnrm;
varying vec4 vcol;
varying vec2 face;

vec4 abyss_fog(vec3 cam) {
	float d = length(wpos - cam);
	vec3 haze = dl_fog.rgb * haze_gain;
	float f = 1.0 - exp(-d * dl_fog.a);
	if (!use_abyss) {
		return vec4(haze, clamp(f, 0.0, 1.0));
	}
	float under = clamp((abyss_top + 3.0 - wpos.y) / abyss_depth, 0.0, 1.0);
	float band = exp(-pow((wpos.y - abyss_top + 2.0) / 6.0, 2.0)) * mist;
	float far = 1.0 - exp(-d * dl_fog.a * 0.35);
	float dark = smoothstep(0.0, 1.0, under) * (1.0 - far);
	return vec4(mix(haze, vec3(0.006, 0.007, 0.008), dark), clamp(max(max(f, band), dark), 0.0, 1.0));
}

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	vcol = COLOR;
	face = UV2;
}

float hash3(vec3 p) {
	p = fract(p * 0.3183099 + vec3(0.1, 0.2, 0.3));
	p *= 17.0;
	return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

float vnoise(vec3 x) {
	vec3 i = floor(x);
	vec3 f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mix(hash3(i), hash3(i + vec3(1, 0, 0)), f.x), mix(hash3(i + vec3(0, 1, 0)), hash3(i + vec3(1, 1, 0)), f.x), f.y),
		mix(mix(hash3(i + vec3(0, 0, 1)), hash3(i + vec3(1, 0, 1)), f.x), mix(hash3(i + vec3(0, 1, 1)), hash3(i + vec3(1, 1, 1)), f.x), f.y), f.z);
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
	// texture space (metres): walls run along the face and down the world's y (no seams where
	// blocks stack); tops in plan; mode 2 projected on the dominant side axis
	vec2 tuv = vec2(uv.x, -wpos.y);
	if (mode == 1 || !vert) {
		tuv = wpos.xz;
	} else if (mode == 2) {
		tuv = abs(n.x) > abs(n.z) ? vec2(wpos.z, -wpos.y) : vec2(wpos.x, -wpos.y);
	}
	vec3 tn = vec3(0.0, 0.0, 1.0);
	vec3 c;
	float bmask = 0.0;
	if (mode == 3) {
		c = BZ_IN4(far_col).rgb;
	} else {
		vec4 ca = BZ_IN4(texture(a_col, tuv / a_tile + off));
		vec4 na = texture(a_nrm, tuv / a_tile + off);
		vec4 cb = BZ_IN4(texture(b_col, tuv / b_tile + off * 1.7));
		vec4 nb = texture(b_nrm, tuv / b_tile + off * 1.7);
		// big soft patches of the second set (weathered areas, repairs, a different batch)
		float pm = vnoise(wpos * 0.11 + seed * 31.0) * 0.65 + vnoise(wpos * 0.37) * 0.35;
		bmask = smoothstep(1.0 - b_amount - 0.06, 1.0 - b_amount + 0.06, pm);
		c = mix(ca.rgb, cb.rgb, bmask);
		tn = normalize(mix(unpack_n(na), unpack_n(nb), bmask));
	}
	c = mix(vec3(dot(c, vec3(0.299, 0.587, 0.114))), c, saturation);
	c *= BZ_IN4(base_tint).rgb * mix(vec3(1.0), vcol.rgb * 2.0, tint_mix);
	// grime: a stained-concrete scan, large scale, darkening in blotches; more toward the foot
	float g = texture(grime_tex, tuv / 6.0 + off * 0.3).r;
	c *= mix(1.0, 0.55 + 0.6 * g, grime);
	if (vert && mode == 0) {
		// leaks running down from the top edge and from every sill
		float lk = texture(leak_tex, vec2(uv.x / 3.2, uv.y / 7.0) + off).r;
		float head = 1.0 - smoothstep(0.0, 9.0, uv.y);
		c *= 1.0 - leak * lk * (0.35 + 0.65 * head);
	}
	if (mode == 1) {
		// roofs: tar patches and standing water (dark, flat)
		float pud = smoothstep(0.55, 0.62, vnoise(vec3(tuv * 0.45, seed * 9.0)));
		c *= 1.0 - wet * pud * 0.55;
		tn = normalize(mix(tn, vec3(0.0, 0.0, 1.0), pud * wet));
	}

	vec3 emit = vec3(0.0);
	int style = int(face.y + 0.5);
	if (style > 0 && vert) {
		float w = max(face.x, 0.5);
		float bw = mix(2.6, 3.5, fract(seed * 7.13));
		if (style == 3) bw = 1.6;
		float nb = max(1.0, floor(w / bw));
		bw = w / nb;
		float u = uv.x;
		float bay = floor(u / bw);
		float fx = (fract(u / bw) - 0.5) * bw;  // metres from the bay's centre
		float vv = uv.y - top_band;
		float fl = floor(vv / floor_h);
		float fy = vv - fl * floor_h;           // metres down from the floor's top
		float ww = style == 2 ? bw * 0.62 : style == 3 ? bw - 0.1 : style == 4 ? bw - 0.5 : clamp(bw * 0.42, 0.9, 1.5);
		float y0 = style == 2 ? 0.35 : style == 3 ? 0.95 : style == 4 ? 0.3 : 0.65;
		float y1 = style == 2 ? 2.6 : style == 3 ? 2.25 : style == 4 ? 2.9 : 2.5;
		bool ends = style == 3 && (u < 0.6 || u > w - 0.6);
		// spill: this bay's window lit? glow on the wall round it, fading over ~0.8 m
		if (vv > 0.0 && !ends) {
			vec3 hc = vec3(seed * 977.0, bay + floor(seed * 50.0), fl);
			float hm = hash3(vec3(seed * 311.0, fl, 7.0));
			float hs = lit_share * (hm > 0.7 ? 2.2 : hm < 0.25 ? 0.25 : 1.0);
			if (hash3(hc) < hs) {
				float dx = max(abs(fx) - ww * 0.5, 0.0);
				float dy = max(max(y0 - fy, fy - y1), 0.0);
				float dd = length(vec2(dx, dy));
				vec3 lc0 = hash3(hc + 5.7) < cool_share ? BZ_IN4(lit_cool).rgb : BZ_IN4(lit_warm).rgb;
				emit += c * lc0 * halo * (1.0 - smoothstep(0.0, 0.9, dd)) * step(0.001, dd);
			}
		}
		bool col_in = abs(fx) < ww * 0.5 && !ends;
		if (vv > 0.0 && col_in) {
			if (fy > y0 && fy < y1) {
				vec2 wl = vec2((fx / ww) + 0.5, (fy - y0) / (y1 - y0));  // 0..1 across the opening
				float fr = 0.06;
				bool frame = abs(fx) > ww * 0.5 - fr || fy < y0 + fr || fy > y1 - fr || abs(wl.x - 0.5) < 0.012;
				vec3 cell = vec3(seed * 977.0, bay + floor(seed * 50.0), fl);
				float r = hash3(cell);
				// a floor's mood: some floors mostly lit, others dark (offices after hours)
				float mood = hash3(vec3(seed * 311.0, fl, 7.0));
				float share = lit_share * (mood > 0.7 ? 2.2 : mood < 0.25 ? 0.25 : 1.0);
				if (frame) {
					c = BZ_IN4(frame_col).rgb;
				} else if (r < share) {
					float t = floor(hash3(cell + 3.1) * atlas_n * atlas_n);
					vec2 tile = vec2(mod(t, atlas_n), floor(t / atlas_n));
					vec3 room = BZ_IN4(texture(interiors, (tile + clamp(wl, 0.02, 0.98)) / atlas_n)).rgb;
					vec3 lc = hash3(cell + 5.7) < cool_share ? BZ_IN4(lit_cool).rgb : BZ_IN4(lit_warm).rgb;
					emit = room * lc * lit_energy * (0.55 + 0.9 * hash3(cell + 9.3));
					c = room * lc * 0.25;
					// the reveal's shadow under the lintel
					emit *= smoothstep(0.0, 0.18, fy - y0);
				} else {
					// dark glass: a faint cool sheen toward the top
					c = BZ_IN4(glass_col).rgb * (1.0 + 0.6 * (1.0 - wl.y));
				}
			} else if (style == 1 && fy >= y1 && fy < y1 + 0.13 && abs(fx) < ww * 0.5 + 0.1) {
				c = BZ_IN4(trim_col).rgb * (0.8 + 0.3 * g);  // stone sill
			} else if (style == 1 && fy > y0 - 0.16 && fy <= y0 && abs(fx) < ww * 0.5 + 0.06) {
				c = BZ_IN4(trim_col).rgb * 0.75 * (0.8 + 0.3 * g);  // lintel
			} else if (style == 2) {
				c = BZ_IN4(spandrel_col).rgb * (0.7 + 0.5 * g);  // recessed spandrel panel
			}
		}
	}

	if (bounce > 0.0 && mode != 1) {
		float hb = clamp((wpos.y - abyss_top) / bounce_height, 0.0, 1.0);
		emit += c * BZ_IN4(bounce_col).rgb * bounce * (1.0 - hb) * (1.0 - hb) * (vert ? 1.0 : 0.4);
	}
	if (mode != 3) {
		vec3 T = abs(n.y) > 0.9 ? vec3(1.0, 0.0, 0.0) : normalize(cross(vec3(0.0, 1.0, 0.0), n));
		vec3 B = normalize(cross(n, T));
		if (abs(n.y) > 0.9) {
			B = normalize(cross(n, T));
		}
		vec3 bn = normalize(T * tn.x + B * tn.y + n * tn.z);
		NORMAL = normalize((VIEW_MATRIX * vec4(bn, 0.0)).xyz);
	}
	if (bz_snow.x > 0.0 && wnrm.y > 0.55 && bz_open(wpos)) {
		float sdrift = vnoise(vec3(wpos.xz * 0.33, 21.0)) * 0.6 + vnoise(vec3(wpos.xz * 1.9, 9.0)) * 0.4;
		float scover = smoothstep(0.55, 0.9, wnrm.y) * smoothstep(0.62, 0.3, sdrift - bz_snow.x * 0.45) * clamp(bz_snow.x * 1.4, 0.0, 1.0);
		c = mix(c, vec3(0.74, 0.78, 0.86) * (0.92 + 0.08 * vnoise(wpos * 7.0)), scover);
	}
	dl_albedo = clamp(c, 0.0, 1.0);
	dl_fres = dl_fresnel_view(NORMAL);
	dl_up = dl_up_of(NORMAL, INV_VIEW_MATRIX);
	ALBEDO = vec3(1.0);
	ROUGHNESS = 1.0;
	EMISSION = dl_ambient_term(NORMAL, VIEW, dl_albedo, dl_fres, 0.0) + emit;
	if (bz_lights_n.x > 0.0) {
		EMISSION += dl_albedo * bz_lamps(wpos, normalize(wnrm));
	}
	vec4 fg = abyss_fog(CAMERA_POSITION_WORLD);
	EMISSION = mix(EMISSION, fg.rgb, fg.a);
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
	bz_base = EMISSION;
#endif
}

void light() {
	vec3 bz_d0 = DIFFUSE_LIGHT;
	float fa = abyss_fog(INV_VIEW_MATRIX[3].xyz).a;
	DIFFUSE_LIGHT += dl_light_term(NORMAL, LIGHT, VIEW, LIGHT_COLOR, ATTENUATION, dl_albedo, dl_fres, 0.0) * (1.0 - fa);
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	if (LIGHT_IS_DIRECTIONAL && bz_moon_soft.z > 0.5) {  // (Compatibility's shadowed-light pass sum: bz_color)
		DIFFUSE_LIGHT = bz_d0 + BZ_PASS_ADD(bz_base, max(DIFFUSE_LIGHT - bz_d0, vec3(0.0)));
	}
#endif
}
