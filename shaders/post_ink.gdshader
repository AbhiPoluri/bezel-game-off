shader_type spatial;
render_mode unshaded, fog_disabled, depth_draw_never, depth_test_disabled, cull_disabled, shadows_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Screen pass: ink outlines from depth discontinuities, plus grade, grain and vignette. Drawn
// on a quad parented to the camera; the vertex shader pins it to the whole screen.

uniform sampler2D screen_tex : hint_screen_texture, filter_linear;  // (read at mip 0 only: a mipmapped hint made the renderer build the screen's mip chain every frame)
uniform sampler2D depth_tex : hint_depth_texture, filter_nearest;
uniform vec4 ink : source_color = vec4(0.0196, 0.0196, 0.0235, 1.0);  // #050506
uniform float ink_strength = 0.9;
uniform float edge_threshold = 0.05;   // relative depth jump that draws a line
uniform float max_dist = 140.0;        // lines fade out into the haze
uniform float grain = 0.035;
uniform float vignette = 0.25;
uniform float contrast = 1.0;          // the ramp does the contrast now

// Grade (docs/DESIGN_SYSTEM.md 7.1): a gradient map from luma, ink -> band-tinted dark ->
// concrete -> bone, so the world is mostly monochrome and the band colour lives in the darks
// and in loud accents. Saturated, bright pixels (lamps, licence paint, signage) pass through.
uniform vec4 band_col : source_color = vec4(0.494, 0.91, 0.863, 1.0);
uniform vec4 concrete : source_color = vec4(0.541, 0.553, 0.569, 1.0);  // #8a8d91
uniform vec4 bone : source_color = vec4(0.902, 0.894, 0.871, 1.0);      // #e6e4de
uniform float ramp_lo = 0.0;   // tuned on in-engine captures (spec 0.16/0.74 was for the old brighter env): dark 45%, median v 0.21
uniform float ramp_hi = 0.5;
uniform float ramp_gamma = 1.7;
uniform float ramp_mid = 0.06;  // band hue in the tinted darks (raw band colour at 0.32 read as mud in Drift)
uniform float dark_grey = 0.24; // the dark stop's brightness (the old teal mix was ~0.29)
uniform float grade_mix = 1.0;
uniform float dither = 0.021;
// Looks (scripts/looks.gd): split toning by graded luma (each tint's alpha unused; *_amt 0 = off),
// source chroma put back into the grade, accent saturation, black crush. Defaults: the old grade.
uniform vec4 tint_shadow : source_color = vec4(0.0, 0.0, 0.0, 1.0);
uniform float tint_shadow_amt = 0.0;
uniform vec4 tint_mid : source_color = vec4(0.5, 0.5, 0.5, 1.0);
uniform float tint_mid_amt = 0.0;
uniform vec4 tint_high : source_color = vec4(1.0, 1.0, 1.0, 1.0);
uniform float tint_high_amt = 0.0;
uniform float chroma = 0.0;
uniform float loud_sat = 1.0;
uniform float black_crush = 0.0;
// Look polish (scripts/looks.gd; every default off = the grade as it was):
//   edge_light: where a line runs along the lip of an up-facing surface (a roof or ledge edge,
//     seen from above), draw it light instead of ink: the jumpable edges read as crisp bright lines.
//   route_*: the route's own lips and floors (the route mask, bz_route_*: scripts/route_mask.gd)
//     get edge colour (route_band 0 the edge colour .. 1 the gear's) and pools of light.
//   poster: flat value steps (0 off), for a graphic, posterised light.
uniform float line_px = 1.0;
uniform float edge_light = 0.0;
uniform vec4 edge_light_col : source_color = vec4(0.902, 0.894, 0.871, 1.0);
uniform float route_edge = 0.0;
uniform float route_band = 0.0;
uniform float route_pool = 0.0;
uniform vec4 route_pool_col : source_color = vec4(1.0, 0.72, 0.42, 1.0);
uniform float route_pool_band = 0.0;
uniform float poster = 0.0;
uniform float poster_amt = 0.0;
// Lamps in the air (gta-lamp-haze; scripts/world/ambience.gd _haze_fill): each lamp's light scattered
// toward the eye by the city's haze, everywhere along the view ray up to the surface it meets. The
// single-scattering integral for a point light in a uniform medium has a closed form, so it's a few
// operations a lamp, no marching: with h the ray's closest pass to the lamp and t0 how far along that
// is, integral of 1 / (h^2 + (t - t0)^2) dt from 0 to D = (atan((D - t0) / h) + atan(t0 / h)) / h.
// A wall in front of a lamp cuts its ray short, so the glow stops where the wall does.
global uniform sampler2D bz_haze : filter_nearest, repeat_disable;
global uniform vec4 bz_haze_n;
uniform float haze_density = 0.012;  // how thick the air is: the glow's strength
uniform float haze_core = 0.45;      // m: the closest a ray counts as passing (the glow's hot core)
uniform float haze_fade = 0.0045;    // per m: light lost on its way to the eye (far lamps fade)
uniform float haze_far = 650.0;      // m: how far a ray into the sky counts
uniform float haze_halo = 0.0;      // > 0: only the air within this much of a lamp's reach is lit (0.4: halos round each lamp); 0: the whole haze carries every lamp's colour (owner 2026-11-30: picked the full wash)
// gta_fx (scripts/world/gta_fx.gd): x pools on, y glare on, z exposure.
global uniform vec4 bz_fx;
global uniform sampler2D bz_pools : filter_nearest, repeat_disable;
global uniform vec4 bz_pools_n;  // x how many, y the highest piece's underside
global uniform sampler2D bz_glare : filter_nearest, repeat_disable;
global uniform vec4 bz_glare_n;
uniform float pool_strength = 0.55;
uniform float pool_depth = 14.0;    // m under a piece its light reaches
uniform float pool_soft = 1.8;      // m: the pool's edge blurs this far past the piece's footprint
uniform float glare_strength = 0.9;
global uniform sampler2D bz_route_tex : filter_linear;
global uniform vec4 bz_route_rect;  // x0, z0, size x, size z (0: no mask)

// The haze on a grid (the speed work, owner 2026-11-30: "doesn't bother me, looks good"): the quad is a
// grid (Level._add_ink, a cell about 16 px); each corner works out the lamps' haze along its view ray
// at seven depths (2 m to the sky), no sharper than about two cells, and each pixel blends the two
// depths either side of its own (so the glow stops where a wall does). Each corner also names up to
// four lamps whose core is near it, and the pixels add those cores' sharp part exactly. About 0.8 ms
// less than every pixel doing every lamp, at the full Retina screen. haze_grid 0: per pixel, as before.
uniform int haze_grid = 1;
varying vec3 hz0;
varying vec3 hz1;
varying vec3 hz2;
varying vec3 hz3;
varying vec3 hz4;
varying vec3 hz5;
varying vec3 hz6;
varying flat vec4 hz_core;  // up to four lamps whose core is near this corner (-1: none)
const float HZ_CELL = 0.02;  // rad: about two grid cells; the grid holds each lamp no sharper than this
const float HZ_D0 = 2.0;
const float HZ_D1 = 6.0;
const float HZ_D2 = 15.0;
const float HZ_D3 = 35.0;
const float HZ_D4 = 80.0;
const float HZ_D5 = 200.0;

void vertex() {
	POSITION = vec4(VERTEX.xy, 1.0, 1.0);
	hz0 = vec3(0.0); hz1 = vec3(0.0); hz2 = vec3(0.0); hz3 = vec3(0.0); hz4 = vec3(0.0); hz5 = vec3(0.0); hz6 = vec3(0.0);
	hz_core = vec4(-1.0);
	int nc = 0;
	if (haze_grid == 1 && bz_haze_n.x > 0.0) {
		vec4 vv = INV_PROJECTION_MATRIX * vec4(VERTEX.xy, 1.0, 1.0);
		vec3 dir = normalize((INV_VIEW_MATRIX * vec4(vv.xyz / vv.w, 0.0)).xyz);
		vec3 cam = INV_VIEW_MATRIX[3].xyz;
		int hn = int(bz_haze_n.x);
		for (int i = 0; i < 48; i++) {
			if (i >= hn) {
				break;
			}
			vec4 a = texelFetch(bz_haze, ivec2(i, 0), 0);
			vec4 lc = texelFetch(bz_haze, ivec2(i, 1), 0);
			vec3 to = a.xyz - cam;
			float t0 = dot(to, dir);
			float dl = length(to);
			float hr = sqrt(max(dl * dl - t0 * t0, 0.0));
			float hg = max(haze_core, dl * HZ_CELL);  // (no sharper than the grid can hold)
			float h = max(hr, hg);
			if (hr < hg * 2.5 && nc < 4 && t0 > 0.0) {
				hz_core[nc] = float(i);  // (its core is near: the pixels add the sharp part)
				nc++;
			}
			float near = haze_halo > 0.0 ? exp(-h / max(a.w * haze_halo, 0.1)) : 1.0;
			vec3 k = lc.rgb * (lc.a * near / h);
			float hh = h * h;
			hz0 += k * atan(HZ_D0 * h, hh - t0 * (HZ_D0 - t0));
			hz1 += k * atan(HZ_D1 * h, hh - t0 * (HZ_D1 - t0));
			hz2 += k * atan(HZ_D2 * h, hh - t0 * (HZ_D2 - t0));
			hz3 += k * atan(HZ_D3 * h, hh - t0 * (HZ_D3 - t0));
			hz4 += k * atan(HZ_D4 * h, hh - t0 * (HZ_D4 - t0));
			hz5 += k * atan(HZ_D5 * h, hh - t0 * (HZ_D5 - t0));
			hz6 += k * atan(haze_far * h, hh - t0 * (haze_far - t0));
		}
	}
}

// The grid's haze at this pixel's distance D: between the two depths either side (in log distance).
vec3 hz_at(float D) {
	if (D <= HZ_D0) return hz0 * (D / HZ_D0);
	float l = log(D);
	if (D <= HZ_D1) return mix(hz0, hz1, (l - log(HZ_D0)) / (log(HZ_D1) - log(HZ_D0)));
	if (D <= HZ_D2) return mix(hz1, hz2, (l - log(HZ_D1)) / (log(HZ_D2) - log(HZ_D1)));
	if (D <= HZ_D3) return mix(hz2, hz3, (l - log(HZ_D2)) / (log(HZ_D3) - log(HZ_D2)));
	if (D <= HZ_D4) return mix(hz3, hz4, (l - log(HZ_D3)) / (log(HZ_D4) - log(HZ_D3)));
	if (D <= HZ_D5) return mix(hz4, hz5, (l - log(HZ_D4)) / (log(HZ_D5) - log(HZ_D4)));
	return mix(hz5, hz6, clamp((l - log(HZ_D5)) / (log(haze_far) - log(HZ_D5)), 0.0, 1.0));
}

// The two renderers' screens differ (the mobile-renderer branch, measured): Compatibility's 8-bit
// screen holds the scene sRGB encoded (clamped, not yet tone mapped), and what this pass writes it
// reads as an sRGB colour, decodes, then tone maps. The Mobile renderer's screen holds the linear scene,
// and what this pass writes it takes as linear. So on Mobile the pass encodes what it reads and decodes
// what it writes, and the grade between sees the same numbers either way.
uniform float cal_const = -1.0;  // (calibration only: >= 0 outputs that grey)
uniform int cal_raw = 0;         // (calibration only: 1 outputs the screen as read)
uniform int cal_view = 0;        // (calibration only: 1 the ink's distance / 100, 2 its edge mask, 3 its relative laplacian x 4, 4 the raw depth)
uniform int cal_ramp = 0;        // (calibration only: 1 outputs 256 grey steps across, 0..1 above, 0..0.25 below)
// (the Mobile renderer: Compatibility's scene, as this pass read it, sat lower than Mobile's; the
// screen read goes through scripts/world/render_match.gd's curve, a 256 x 1 LUT on display values)
uniform sampler2D match_lut : filter_linear, repeat_disable;
uniform int match_on = 0;
// (and what this pass writes goes through OUT_CURVE there: Compatibility crushed the darks it wrote)
uniform sampler2D match_out_lut : filter_linear, repeat_disable;

vec3 match_out(vec3 c) {
	vec3 k = clamp(c, 0.0, 1.0) * (255.0 / 256.0) + 0.5 / 256.0;
	return vec3(texture(match_out_lut, vec2(k.r, 0.5)).r, texture(match_out_lut, vec2(k.g, 0.5)).r,
		texture(match_out_lut, vec2(k.b, 0.5)).r) + max(c - 1.0, vec3(0.0));
}

vec3 to_srgb(vec3 c) {
	c = clamp(c, 0.0, 1.0);
	return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(vec3(0.0031308), c));
}

vec3 from_srgb(vec3 c) {
	c = max(c, vec3(0.0));
	return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(vec3(0.04045), c));
}

vec3 screen_at(vec2 uv) {
	vec3 c = textureLod(screen_tex, uv, 0.0).rgb;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	c = to_srgb(c);
	if (match_on == 1) {
		vec3 k = c * (255.0 / 256.0) + 0.5 / 256.0;
		c = vec3(texture(match_lut, vec2(k.r, 0.5)).r, texture(match_lut, vec2(k.g, 0.5)).r, texture(match_lut, vec2(k.b, 0.5)).r);
	}
#endif
	return c;
}

// The depth this pass reads. Godot 4.7's Compatibility renderer reverses depth too (1 near .. 0 far,
// the same values as Mobile's, measured: cal_view 8, 9), but sky_at and lin below were written for
// 0 near .. 1 far, so on Compatibility no pixel was ever sky and lin() came out nearly the same
// everywhere: no depth lines. That is the look the game was tuned to and shipped with (the
// mobile-renderer branch, 2026-11-30), so with depth_compat on (the default) the Mobile renderer
// reads them the same way. depth_compat 0: the lines and the sky as they were meant.
uniform int depth_compat = 1;

float depth_at(vec2 uv) {
	return texture(depth_tex, uv).r;
}

// Sky (nothing drawn here): the depth's far end, 0 (reversed depth). (On Compatibility this test was
// never true: see depth_compat.)
bool sky_at(float d) {
#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
	return d >= 0.99999;
#else
	return depth_compat == 1 ? d >= 0.99999 : d <= 0.00001;
#endif
}

float lin(vec2 uv, mat4 inv_proj) {
	float d = depth_at(uv);
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	if (depth_compat == 1) {
		d = d * 0.5 + 0.5;  // (Compatibility's projection takes 2 d - 1, so it saw this depth here)
	}
#endif
	vec4 ndc = vec4(uv * 2.0 - 1.0, d, 1.0);
	vec4 v = inv_proj * ndc;
	return -v.z / v.w;
}

// The true distance in front of the camera at uv (Compatibility's projection takes the depth as
// 2 d - 1, so it's remapped first, as world_at does).
float view_z(vec2 uv, mat4 inv_proj) {
	float d = depth_at(uv);
#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
	vec3 ndc = vec3(uv, d) * 2.0 - 1.0;
#else
	vec3 ndc = vec3(uv * 2.0 - 1.0, d);
#endif
	vec4 v = inv_proj * vec4(ndc, 1.0);
	return -v.z / v.w;
}

vec3 world_at(vec2 uv, mat4 inv_proj, mat4 inv_view) {
	float d = depth_at(uv);
#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
	vec3 ndc = vec3(uv, d) * 2.0 - 1.0;
#else
	vec3 ndc = vec3(uv * 2.0 - 1.0, d);
#endif
	vec4 v = inv_proj * vec4(ndc, 1.0);
	return (inv_view * vec4(v.xyz / v.w, 1.0)).xyz;
}

void fragment() {
	vec2 uv = SCREEN_UV;
	vec2 px = line_px / VIEWPORT_SIZE;
	float c = lin(uv, INV_PROJECTION_MATRIX);
	float l = lin(uv - vec2(px.x, 0.0), INV_PROJECTION_MATRIX);
	float r = lin(uv + vec2(px.x, 0.0), INV_PROJECTION_MATRIX);
	float u = lin(uv - vec2(0.0, px.y), INV_PROJECTION_MATRIX);
	float d = lin(uv + vec2(0.0, px.y), INV_PROJECTION_MATRIX);
	// Second difference: catches silhouettes and creases, not smooth slopes.
	float lap = abs(l + r + u + d - 4.0 * c) / max(c, 0.001);
	float edge = smoothstep(edge_threshold, edge_threshold * 2.5, lap) * (1.0 - smoothstep(max_dist * 0.5, max_dist, c));
	vec3 src = screen_at(uv) * bz_fx.z;
	float y = dot(src, vec3(0.2126, 0.7152, 0.0722));
	float t = pow(clamp((y - ramp_lo) / (ramp_hi - ramp_lo), 0.0, 1.0), ramp_gamma);
	if (poster > 0.0) {
		// (near surfaces only: the sky's soft gradients would step into rings and a flat disc, and
		// the far city into one flat dark)
		float sky = (sky_at(depth_at(uv)) ? 1.0 : 0.0);
		t = mix(t, floor(t * poster + 0.5) / poster, poster_amt * (1.0 - sky) * (1.0 - smoothstep(90.0, 200.0, c)));
	}
	// The tinted dark stop: neutral graphite plus only the band's hue (its colour minus its own
	// luma), so a light band like Drift's yellow tints as gently as Rush's violet instead of mud.
	float bl = dot(BZ_IN4(band_col).rgb, vec3(0.2126, 0.7152, 0.0722));
	vec3 hue = BZ_IN4(band_col).rgb - vec3(bl);
	hue = hue / max(length(hue), 1e-4);  // unit hue: every band tints with the same strength
	vec3 dark = max(vec3(dark_grey) + hue * ramp_mid, vec3(0.0));
	vec3 mid = BZ_IN4(concrete).rgb + hue * 0.025;
	vec3 graded = t < 0.3 ? mix(BZ_IN4(ink).rgb, dark, t / 0.3)
			: (t < 0.68 ? mix(dark, mid, (t - 0.3) / 0.38) : mix(mid, BZ_IN4(bone).rgb, (t - 0.68) / 0.32));
	// split toning: each tint takes the graded pixel's luma (a colourise), weighted by where it sits
	float gl = dot(graded, vec3(0.2126, 0.7152, 0.0722));
	float w_s = 1.0 - smoothstep(0.0, 0.42, gl);
	float w_h = smoothstep(0.38, 0.85, gl);
	float w_m = clamp(1.0 - w_s - w_h, 0.0, 1.0);
	vec3 ts = BZ_IN4(tint_shadow).rgb / max(dot(BZ_IN4(tint_shadow).rgb, vec3(0.2126, 0.7152, 0.0722)), 0.02) * gl;
	vec3 tm = BZ_IN4(tint_mid).rgb / max(dot(BZ_IN4(tint_mid).rgb, vec3(0.2126, 0.7152, 0.0722)), 0.02) * gl;
	vec3 th = BZ_IN4(tint_high).rgb / max(dot(BZ_IN4(tint_high).rgb, vec3(0.2126, 0.7152, 0.0722)), 0.02) * gl;
	graded = mix(graded, ts, clamp(tint_shadow_amt * w_s, 0.0, 1.0));
	graded = mix(graded, tm, clamp(tint_mid_amt * w_m, 0.0, 1.0));
	graded = mix(graded, th, clamp(tint_high_amt * w_h, 0.0, 1.0));
	graded = max(graded + (src - vec3(y)) * chroma, vec3(0.0));
	src = max(mix(vec3(y), src, loud_sat), vec3(0.0));
	float mx = max(src.r, max(src.g, src.b));
	float sat = mx > 0.001 ? (mx - min(src.r, min(src.g, src.b))) / mx : 0.0;
	float loud = smoothstep(0.5, 0.7, sat) * smoothstep(0.55, 0.75, mx);
	vec3 col = mix(src, mix(graded, src, loud), grade_mix);
	float lip = 0.0;
	vec3 lip_col = BZ_IN4(edge_light_col).rgb;
	if (edge_light > 0.0 || route_edge > 0.0 || route_pool > 0.0) {
		// The surface under this pixel: world position, and a normal from the neighbour on the
		// same side of any depth jump (so a lip pixel gets its roof's normal, not the drop's).
		vec3 wc = world_at(uv, INV_PROJECTION_MATRIX, INV_VIEW_MATRIX);
		vec3 wl = world_at(uv - vec2(px.x, 0.0), INV_PROJECTION_MATRIX, INV_VIEW_MATRIX);
		vec3 wr = world_at(uv + vec2(px.x, 0.0), INV_PROJECTION_MATRIX, INV_VIEW_MATRIX);
		vec3 wu = world_at(uv - vec2(0.0, px.y), INV_PROJECTION_MATRIX, INV_VIEW_MATRIX);
		vec3 wd = world_at(uv + vec2(0.0, px.y), INV_PROJECTION_MATRIX, INV_VIEW_MATRIX);
		vec3 dx = abs(l - c) < abs(r - c) ? wc - wl : wr - wc;
		vec3 dy = abs(u - c) < abs(d - c) ? wc - wu : wd - wc;
		vec3 nrm = normalize(cross(dx, dy));
		vec3 cam = INV_VIEW_MATRIX[3].xyz;
		nrm *= dot(nrm, cam - wc) < 0.0 ? -1.0 : 1.0;
		float upf = smoothstep(0.75, 0.95, nrm.y);
		float front = step(0.0, l + r + u + d - 4.0 * c);  // this pixel is the near side of the jump
		float onr = 0.0;
		float pool = 0.0;
		if (bz_route_rect.z > 0.0) {
			vec4 rt = texture(bz_route_tex, (wc.xz - bz_route_rect.xy) / bz_route_rect.zw);
			float dy_r = abs(wc.y - (rt.g * 120.0 - 60.0));
			float h = 1.0 - smoothstep(1.2, 3.0, dy_r);
			onr = smoothstep(0.3, 0.55, rt.r) * h;
			pool = smoothstep(0.2, 0.8, rt.r) * smoothstep(0.45, 1.0, rt.b) * h * upf * route_pool;
		}
		lip = edge * front * upf * max(edge_light, route_edge * onr);
		lip_col = mix(BZ_IN4(edge_light_col).rgb, mix(BZ_IN4(edge_light_col).rgb, BZ_IN4(band_col).rgb, route_band), onr);
		vec3 pc = mix(BZ_IN4(route_pool_col).rgb, BZ_IN4(band_col).rgb, route_pool_band);
		col += pc * pool * (0.35 + col);
	}
	col = mix(col, BZ_IN4(ink).rgb, edge * ink_strength * (1.0 - clamp(lip * 4.0, 0.0, 1.0)));
	col = mix(col, lip_col, clamp(lip, 0.0, 1.0));
	// gta-lamp-haze: the haze, the gear pools and the lamps' glare, sharing one look at where this
	// pixel is in the world (one depth read, one unprojection)
	bool want_haze = bz_haze_n.x > 0.0;
	bool want_pools = bz_fx.x > 0.5 && bz_pools_n.x > 0.0;
	if (want_haze || want_pools) {
		vec3 cam = INV_VIEW_MATRIX[3].xyz;
		bool sky = sky_at(depth_at(uv));
		vec3 wp = world_at(uv, INV_PROJECTION_MATRIX, INV_VIEW_MATRIX);
		if (want_haze) {
			vec3 ray = wp - cam;
			float D = length(ray);
			vec3 dir = ray / max(D, 1e-4);
			if (sky) {
				D = haze_far;
			}
			vec3 air = vec3(0.0);
			int hn = haze_grid == 1 ? 0 : int(bz_haze_n.x);
			if (haze_grid == 1) {
				air = hz_at(D);
				// the sharp cores the grid can't hold: exact minus what the grid has, for its few near lamps
				for (int c = 0; c < 4; c++) {
					float id = hz_core[c];
					if (id < 0.0) {
						break;
					}
					vec4 a = texelFetch(bz_haze, ivec2(int(id), 0), 0);
					vec4 lc = texelFetch(bz_haze, ivec2(int(id), 1), 0);
					vec3 to = a.xyz - cam;
					float t0 = dot(to, dir);
					float dl = length(to);
					float hg = max(haze_core, dl * HZ_CELL);
					float hr = max(sqrt(max(dl * dl - t0 * t0, 0.0)), haze_core);
					if (hr >= hg) {
						continue;
					}
					float ie = atan(D * hr, hr * hr - t0 * (D - t0)) / hr;
					float ig = atan(D * hg, hg * hg - t0 * (D - t0)) / hg;
					float ne = haze_halo > 0.0 ? exp(-hr / max(a.w * haze_halo, 0.1)) : 1.0;
					float ng = haze_halo > 0.0 ? exp(-hg / max(a.w * haze_halo, 0.1)) : 1.0;
					air += lc.rgb * lc.a * (ie * ne - ig * ng);
				}
			}
			for (int i = 0; i < 48; i++) {
				if (i >= hn) {
					break;
				}
				vec4 a = texelFetch(bz_haze, ivec2(i, 0), 0);
				vec4 lc = texelFetch(bz_haze, ivec2(i, 1), 0);  // (colour already times intensity and reach: ambience.gd)
				vec3 to = a.xyz - cam;
				float t0 = dot(to, dir);
				float h = max(sqrt(max(dot(to, to) - t0 * t0, 0.0)), haze_core);
				// atan((D - t0) / h) + atan(t0 / h) as one angle: atan(D h, h^2 - t0 (D - t0))
				float I = atan(D * h, h * h - t0 * (D - t0)) / h;
				float near = haze_halo > 0.0 ? exp(-h / max(a.w * haze_halo, 0.1)) : 1.0;
				air += lc.rgb * (I * lc.a * near);  // (lc.a: the fade on the way to the eye, from ambience.gd)
			}
			air *= haze_density * bz_haze_n.y;
			col += air / (1.0 + max(max(air.r, air.g), air.b) * 0.6);  // (stacked glows roll off, not burn out)
		}
		// coloured glass tints the light under it: each see-through gear piece (the ones whose light can
		// reach the screen: gta_fx.gd) throws a soft pool of its colour under its footprint. Nothing
		// above the highest piece's underside (bz_pools_n.y) can be lit: those pixels skip the loop.
		if (want_pools && !sky && wp.y < bz_pools_n.y + 0.05) {
			vec3 pl = vec3(0.0);
			int pn = int(bz_pools_n.x);
			for (int i = 0; i < 16; i++) {
				if (i >= pn) {
					break;
				}
				vec4 lo = texelFetch(bz_pools, ivec2(i, 0), 0);
				float dy = lo.y - wp.y;
				if (dy < -0.05 || dy > pool_depth) {
					continue;
				}
				vec4 hi = texelFetch(bz_pools, ivec2(i, 1), 0);
				vec2 out_xz = max(max(lo.xz - wp.xz, wp.xz - hi.xz), vec2(0.0));
				float foot = 1.0 - smoothstep(0.0, pool_soft + dy * 0.12, length(out_xz));
				if (foot <= 0.0) {
					continue;
				}
				float f1 = 1.0 - dy / pool_depth;
				pl += texelFetch(bz_pools, ivec2(i, 2), 0).rgb * (foot * f1 * f1);
			}
			col += pl * pool_strength * (0.18 + col);
		}
	}
	if (bz_fx.y > 0.5 && bz_glare_n.x > 0.0) {
		// the film's flare on lamps in view: a small star and a long sideways streak. gta_fx.gd sends only
		// the lamps on screen that nothing stands in front of (one physics ray each, ten times a second),
		// so it's all arithmetic here
		vec2 vp = VIEWPORT_SIZE;
		vec3 gl = vec3(0.0);
		int gn = int(bz_glare_n.x);
		for (int i = 0; i < 16; i++) {
			if (i >= gn) {
				break;
			}
			vec4 a = texelFetch(bz_glare, ivec2(i, 0), 0);
			vec4 vpos = VIEW_MATRIX * vec4(a.xyz, 1.0);
			if (vpos.z > -0.5) {
				continue;
			}
			vec4 cp = PROJECTION_MATRIX * vpos;
			vec2 dp = (uv - (cp.xy / cp.w * 0.5 + 0.5)) * vp;
			float sz = 1.0 / (1.0 - vpos.z / 45.0);
			float core = exp(-length(dp) / (7.0 * sz + 1.0));
			float streak = exp(-abs(dp.x) / (180.0 * sz + 20.0)) * exp(-abs(dp.y) / 1.6);
			float spike = exp(-abs(dp.y) / (55.0 * sz + 8.0)) * exp(-abs(dp.x) / 1.3) * 0.45;
			gl += texelFetch(bz_glare, ivec2(i, 1), 0).rgb * ((core * 1.2 + streak * 0.55 + spike) * sz);
		}
		col += gl * glare_strength;
	}
	col = (col - 0.5) * contrast + 0.5;
	col = max(col - vec3(black_crush), vec3(0.0)) / (1.0 - black_crush);
	// Bayer 4x4 dither: keeps the dark ramp from banding on the web build.
	ivec2 ip = ivec2(mod(FRAGCOORD.xy, 4.0));
	int bi = ip.x + ip.y * 4;
	float bayer[16] = float[](0.0, 8.0, 2.0, 10.0, 12.0, 4.0, 14.0, 6.0, 3.0, 11.0, 1.0, 9.0, 15.0, 7.0, 13.0, 5.0);
	col += (bayer[bi] / 16.0 - 0.5) * dither;
	float n = fract(sin(dot(uv * VIEWPORT_SIZE + TIME * 61.0, vec2(12.9898, 78.233))) * 43758.5453);
	col += (n - 0.5) * grain;
	vec2 q = uv - 0.5;
	col *= 1.0 - dot(q, q) * vignette * 1.6;
	ALBEDO = max(col, vec3(0.0));
	if (cal_const >= 0.0) {
		ALBEDO = vec3(cal_const);
	}
	if (cal_raw == 1) {
		ALBEDO = screen_at(uv);
	}
	if (cal_view == 1) {
		ALBEDO = vec3(fract(c / 100.0));
	} else if (cal_view == 2) {
		ALBEDO = vec3(edge);
	} else if (cal_view == 3) {
		ALBEDO = vec3(clamp(lap * 4.0, 0.0, 1.0));
	} else if (cal_view == 4) {
		ALBEDO = vec3(depth_at(uv));
	} else if (cal_view == 5) {
		ALBEDO = vec3(sky_at(depth_at(uv)) ? 0.8 : 0.2);
	} else if (cal_view == 7) {
		float dv = length(world_at(uv, INV_PROJECTION_MATRIX, INV_VIEW_MATRIX) - INV_VIEW_MATRIX[3].xyz);
		ALBEDO = vec3(clamp(dv * 4.0, 0.0, 1.0), fract(dv), clamp(dv / 200.0, 0.0, 1.0));
	} else if (cal_view == 8) {
		float dd = depth_at(uv);
		ALBEDO = vec3(clamp(dd * 20.0, 0.0, 1.0), fract(dd * 200.0), clamp(dd, 0.0, 1.0));
	} else if (cal_view == 9) {
		float dv = length(world_at(uv, INV_PROJECTION_MATRIX, INV_VIEW_MATRIX) - INV_VIEW_MATRIX[3].xyz);
		ALBEDO = vec3(clamp(dv / 20.0, 0.0, 1.0), clamp(dv / 200.0, 0.0, 1.0), clamp(dv / 2000.0, 0.0, 1.0));
	} else if (cal_view == 6) {
		float dd = depth_at(uv);
		ALBEDO = vec3(isnan(dd) ? 0.9 : (dd > 0.5 ? 0.6 : 0.3), clamp(dd, 0.0, 1.0) * 0.5 + 0.25, 0.1);
	}
	if (cal_ramp == 1) {
		float st = floor(uv.x * 256.0) / 255.0;
		ALBEDO = vec3(uv.y < 0.5 ? st : st * 0.25);
	}
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALPHA = 1.0;  // (Mobile: a transparent material, drawn after the opaque world and the sky, so it can read them)
#endif
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	if (match_on == 1) {
		ALBEDO = match_out(ALBEDO);
	}
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
