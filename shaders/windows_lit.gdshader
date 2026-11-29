shader_type spatial;
render_mode unshaded, cull_disabled, shadows_disabled, fog_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Recessed architectural windows (Round 5): analytic tangent-space ray-box parallax recess
// (~0.48–0.74 m deep), four concrete-toned reveals (darker lintel & shadow-side jamb, sunlit sill
// & lit jamb, soft corner & depth AO), near-black glass back plane with faint cool sky sheen and
// soft lintel + jamb contact shadows. Zero lit/glowing panes; distance-faded past ~60 m so zero
// shimmer at speed. Calibrated to midnight grade (exposure=0.72 + post_ink ramp_hi=0.5, gamma=1.7,
// contrast=1.18, black_crush=0.06 -> zero floor at ALBEDO~0.22, sunlit wall at ALBEDO~0.52).
// Pure analytic math (zero loops, zero extra textures) — Compatibility / GLES3 / WebGL2 safe.

global uniform vec4 dl_fog;
global uniform vec4 dl_ambient;

uniform vec3 sun_dir = vec3(-0.686, 0.588, 0.429);  // unit vector toward key moon/sun
uniform vec3 reveal_tint : source_color = vec3(0.54, 0.56, 0.59);
uniform float recess_depth = 0.68;                 // nominal depth in metres (0.48–0.74 m)
uniform float floor_y = -6.0;                      // abyss fog floor
uniform float abyss_depth = 0.0;                   // > 0: sink to black under floor_y

varying vec3 wpos;
varying vec3 wnrm;
varying vec3 wtan;
varying vec2 win_sz;

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	float a = hash12(i);
	float b = hash12(i + vec2(1.0, 0.0));
	float c = hash12(i + vec2(0.0, 1.0));
	float d = hash12(i + vec2(1.0, 1.0));
	return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	// All city windows stand upright (local +Y == world +Y), so cross(UP, N) is exact local +X.
	vec3 t = cross(vec3(0.0, 1.0, 0.0), wnrm);
	wtan = length(t) > 0.001 ? normalize(t) : vec3(1.0, 0.0, 0.0);
	win_sz = max(UV2, vec2(0.35, 0.35));
}

void fragment() {
	vec3 to_frag = wpos - CAMERA_POSITION_WORLD;
	float cam_d = length(to_frag);
	vec3 ray_w = to_frag / max(cam_d, 1e-4);

	// Fade parallax smoothly to a flat dark shadowed recess past ~45–68 m (zero distance shimmer)
	float p_fade = 1.0 - smoothstep(45.0, 68.0, cam_d);

	// Ray in physical window tangent space (+X right, +Y up, +Z inward into the recess)
	float rx = dot(ray_w, wtan);
	float ry = ray_w.y;
	float in_z = max(-dot(ray_w, wnrm), 0.16);

	// Recess depth scales gently with opening size (0.48–0.74 m) so slits & wide bays both read deep
	float depth = clamp(min(win_sz.x, win_sz.y) * 0.56, 0.48, min(0.74, recess_depth + 0.06)) * p_fade;

	// Current position on the outer opening plane in physical metres [0..win_sz]
	vec2 pos = clamp(UV, vec2(0.0), vec2(1.0)) * win_sz;

	// Exact analytic ray-box hit distances to back glass, left/right jambs, and sill/lintel
	float t_back = depth / in_z;
	float t_x = rx > 1e-4 ? (win_sz.x - pos.x) / rx : (rx < -1e-4 ? -pos.x / rx : 1e5);
	float t_y = ry > 1e-4 ? (win_sz.y - pos.y) / ry : (ry < -1e-4 ? -pos.y / ry : 1e5);
	float t_hit = min(t_back, min(t_x, t_y));

	vec2 hit_xy = clamp(pos + vec2(rx, ry) * t_hit, vec2(0.0), win_sz);
	float z_hit = clamp(t_hit * in_z, 0.0, max(depth, 1e-4));
	float z_frac = depth > 0.01 ? (z_hit / depth) : 1.0;

	// Subtle outer concrete chamfer lip (~3.5–5.5 cm) so head-on and 26 m openings catch sill light
	float edge_l = pos.x;
	float edge_r = win_sz.x - pos.x;
	float edge_b = pos.y;
	float edge_t = win_sz.y - pos.y;
	float rim_w = clamp(min(win_sz.x, win_sz.y) * 0.040, 0.034, 0.056) * p_fade;
	float aa = max(fwidth(pos.x) + fwidth(pos.y), 0.008);

	// Facade sunlight factor: shadowed facades stay dark shadowed concrete (never brighter than wall)
	vec3 sdir = normalize(sun_dir);
	float wall_sun = max(dot(wnrm, sdir), 0.0);
	float sun_f = smoothstep(0.0, 0.50, wall_sun);
	vec3 conc_hue = normalize(max(BZ_IN3(reveal_tint), vec3(0.25)) * vec3(0.95, 1.00, 1.06)) * 1.732;

	// Target pre-exposure ALBEDO calibrated for midnight (exposure 0.72 -> post_ink zero floor ~ 0.225):
	// - Sill (+Y): brightest concrete reveal (0.50 sunlit / 0.36 shadowed at lip -> ~[108] / [42] sRGB)
	// - Lit jamb: moonlit concrete reveal (0.46 / 0.33 at lip -> ~[86] / [28] sRGB)
	// - Shadow jamb: clearly concrete-toned shadow reveal (0.39 / 0.30 at lip -> ~[54] / [16] sRGB)
	// - Lintel (-Y): darkest underside overhang (0.28 / 0.24 at lip -> ~[12] / [4] sRGB)
	float jl_sun = max(dot(wtan, sdir), 0.0);
	float jr_sun = max(dot(-wtan, sdir), 0.0);
	float sill_v = mix(0.27, 0.50, sun_f);
	float lintel_v = mix(0.18, 0.28, sun_f);
	float jamb_l_v = mix(0.235, 0.385 + 0.085 * jl_sun, sun_f);
	float jamb_r_v = mix(0.235, 0.385 + 0.085 * jr_sun, sun_f);

	// Subtle mottled concrete weathering on reveals matching precast wall texture (fades by 24 m)
	float grain_fade = 1.0 - smoothstep(10.0, 24.0, cam_d);
	vec2 m_uv = vec2(hit_xy.x + hit_xy.y * 0.35, z_hit * 2.6 + wpos.y * 0.45);
	float mottle = mix(1.0, 0.85 + 0.30 * vnoise(m_uv * 2.8 + wpos.xz * 0.25), grain_fade * 0.72);

	// Soft corner & depth ambient occlusion inside the concrete cavity
	float corner_x = smoothstep(0.0, 0.22, min(hit_xy.x, win_sz.x - hit_xy.x));
	float corner_y = smoothstep(0.0, 0.22, min(hit_xy.y, win_sz.y - hit_xy.y));
	float depth_ao = mix(1.0, 0.58, pow(z_frac, 0.85));

	// Back glass plane: near-black glass with faint cool sky sheen + soft lintel & jamb contact shadow
	// ALBEDO ~ 0.19 (pitch-black under lintel) .. 0.305 (faint cool sky sheen on lower glass, ~22/255 sRGB)
	vec3 refl = reflect(ray_w, wnrm);
	float fres = 0.42 + 0.58 * pow(1.0 - in_z, 2.0);
	float v_grad = clamp(1.0 - hit_xy.y / max(win_sz.y, 0.1), 0.0, 1.0);
	float top_dist = win_sz.y - hit_xy.y;
	float lintel_sh = smoothstep(0.06, min(0.88, win_sz.y * 0.55), top_dist);
	float sun_side_d = (dot(wtan, sdir) < 0.0) ? hit_xy.x : (win_sz.x - hit_xy.x);
	float jamb_sh = smoothstep(0.02, min(0.45, win_sz.x * 0.36), sun_side_d);
	float edge_ao = smoothstep(0.0, min(0.18, win_sz.x * 0.16), min(hit_xy.x, win_sz.x - hit_xy.x));
	float glass_lit = lintel_sh * mix(0.45, 1.0, jamb_sh) * mix(0.75, 1.0, edge_ao);
	float sky_amt = (0.065 + 0.068 * clamp(refl.y * 0.6 + 0.35 + v_grad * 0.35, 0.0, 1.0)) * fres * glass_lit * mix(0.42, 1.0, sun_f);
	vec3 glass_col = mix(vec3(0.145, 0.152, 0.168), vec3(0.185, 0.195, 0.215), sun_f) + vec3(0.68, 0.88, 1.22) * sky_amt;

	// Select concrete reveal vs back glass cleanly with anti-aliased inner seam
	vec3 col = glass_col;
	bool hit_jamb = (t_x < t_back) && (t_x <= t_y);
	bool hit_vert = (t_y < t_back) && (t_y < t_x);

	if (depth > 0.01 && (hit_jamb || hit_vert)) {
		float val;
		float c_ao;
		if (hit_jamb) {
			// rx < 0 hits x=0 (left jamb, normal +wtan); rx > 0 hits x=win_sz.x (right jamb, normal -wtan)
			val = (rx < 0.0) ? jamb_l_v : jamb_r_v;
			c_ao = mix(0.82, 1.0, corner_y);
		} else {
			// ry < 0 hits y=0 (sill, normal +Y); ry > 0 hits y=win_sz.y (lintel, normal -Y)
			val = (ry < 0.0) ? sill_v : lintel_v;
			c_ao = mix(0.84, 1.0, corner_x);
		}
		vec3 rev_col = conc_hue * (val * c_ao * depth_ao * mottle);
		float glass_blend = smoothstep(-aa * 2.0, aa * 2.0, (min(t_x, t_y) - t_back) * in_z);
		col = mix(rev_col, glass_col, glass_blend);
	}

	// Crisp outer bevel lip (catches moonlight on sill & lit jamb even dead head-on at 0 deg)
	if (rim_w > 0.004) {
		float b_lip = 1.0 - smoothstep(rim_w - aa, rim_w + aa, edge_b);
		float t_lip = 1.0 - smoothstep(rim_w - aa, rim_w + aa, edge_t);
		float l_lip = 1.0 - smoothstep(rim_w * 0.72 - aa, rim_w * 0.72 + aa, edge_l);
		float r_lip = 1.0 - smoothstep(rim_w * 0.72 - aa, rim_w * 0.72 + aa, edge_r);
		vec3 sill_col = conc_hue * (sill_v * 1.02 * mottle);
		vec3 lint_col = conc_hue * (lintel_v * 0.88 * mottle);
		vec3 jl_col = conc_hue * (jamb_l_v * 0.94 * mottle);
		vec3 jr_col = conc_hue * (jamb_r_v * 0.94 * mottle);
		col = mix(col, jl_col, l_lip * 0.82);
		col = mix(col, jr_col, r_lip * 0.82);
		col = mix(col, lint_col, t_lip * 0.92);
		col = mix(col, sill_col, b_lip * 0.92);
	}

	// Distance & abyss haze integration so recessed windows blend seamlessly into midnight fog
	float fog_f = 1.0 - exp(-cam_d * dl_fog.a * 0.85);
	vec3 haze = dl_fog.rgb * 1.65;
	col = mix(col, haze, clamp(fog_f, 0.0, 0.92));
	if (abyss_depth > 0.0) {
		float under = clamp((floor_y + 2.0 - wpos.y) / abyss_depth, 0.0, 1.0);
		col = mix(col, vec3(0.005, 0.006, 0.008), smoothstep(0.0, 1.0, under));
	}

	ALBEDO = col;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
