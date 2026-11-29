shader_type spatial;
render_mode unshaded, fog_disabled, depth_draw_never, depth_test_disabled, cull_disabled, shadows_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Noir art style: the screen pass (the "noir" look, scripts/looks.gd "post"). Replaces post_ink's
// monochrome band ramp with a film grade:
//  * split toning: cool navy shadows, warm amber highlights, the colour of brick and lamplight kept
//  * a filmic S-curve and a soft toe (inky blacks that still hold detail)
//  * halation: light bleeding red-amber round bright windows, signs and lamps (two mip reads of
//    the screen, no loop)
//  * faint ink outlines where depth jumps (Deadlock-like, thin), fading into the haze
//  * grain, vignette, dither; the gear band's hue a whisper in the shadows (the gear still reads)
// Drawn on a quad on the camera (level.gd _add_ink); keep the uniform names the viewmodel copies.

uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;
uniform sampler2D depth_tex : hint_depth_texture, filter_nearest;
uniform vec4 band_col : source_color = vec4(0.494, 0.91, 0.863, 1.0);
uniform float band_shadow = 0.04;
uniform vec4 tint_shadow : source_color = vec4(0.06, 0.1, 0.2, 1.0);
uniform float tint_shadow_amt = 0.55;
uniform vec4 tint_mid : source_color = vec4(0.55, 0.45, 0.38, 1.0);
uniform float tint_mid_amt = 0.1;
uniform vec4 tint_high : source_color = vec4(1.0, 0.7, 0.38, 1.0);
uniform float tint_high_amt = 0.35;
uniform float contrast = 1.15;
uniform float toe = 0.035;           // lift of the deepest blacks (film base)
uniform float black_crush = 0.02;
uniform float saturation = 1.0;
uniform float chroma = 0.0;          // (kept for the viewmodel's grade copy)
uniform float loud_sat = 1.0;
uniform vec4 halation_col : source_color = vec4(1.0, 0.42, 0.18, 1.0);
uniform float halation = 0.55;
uniform float halation_threshold = 0.55;
uniform float halation_lod = 3.5;
uniform vec4 ink : source_color = vec4(0.01, 0.01, 0.018, 1.0);
uniform float ink_strength = 0.35;
uniform float edge_threshold = 0.08;
uniform float max_dist = 90.0;
uniform float grain = 0.03;
uniform float vignette = 0.45;
uniform float dither = 0.018;

void vertex() {
	POSITION = vec4(VERTEX.xy, 1.0, 1.0);
}

float lin(vec2 uv, mat4 inv_proj) {
	float d = texture(depth_tex, uv).r;
	vec4 ndc = vec4(uv * 2.0 - 1.0, d, 1.0);
	vec4 v = inv_proj * ndc;
	return -v.z / v.w;
}

float luma(vec3 c) {
	return dot(c, vec3(0.2126, 0.7152, 0.0722));
}

vec3 colourise(vec3 tint, float l) {
	return tint / max(luma(tint), 0.02) * l;
}

void fragment() {
	vec2 uv = SCREEN_UV;
	vec3 src = texture(screen_tex, uv).rgb;
	// halation: bright light bleeding through the film, warm, from blurred mips
	vec3 b1 = textureLod(screen_tex, uv, halation_lod).rgb;
	vec3 b2 = textureLod(screen_tex, uv, halation_lod + 1.5).rgb;
	vec3 bright = max(b1 * 0.6 + b2 * 0.4 - vec3(halation_threshold), vec3(0.0));
	vec3 col = src + BZ_IN4(halation_col).rgb * luma(bright) * halation + bright * 0.25 * halation;
	// ink outlines from depth (thin, faint, gone in the haze)
	if (ink_strength > 0.0) {
		vec2 px = 1.0 / VIEWPORT_SIZE;
		float c = lin(uv, INV_PROJECTION_MATRIX);
		float l = lin(uv - vec2(px.x, 0.0), INV_PROJECTION_MATRIX);
		float r = lin(uv + vec2(px.x, 0.0), INV_PROJECTION_MATRIX);
		float u = lin(uv - vec2(0.0, px.y), INV_PROJECTION_MATRIX);
		float d = lin(uv + vec2(0.0, px.y), INV_PROJECTION_MATRIX);
		float lap = abs(l + r + u + d - 4.0 * c) / max(c, 0.001);
		float edge = smoothstep(edge_threshold, edge_threshold * 2.5, lap) * (1.0 - smoothstep(max_dist * 0.4, max_dist, c));
		col = mix(col, BZ_IN4(ink).rgb, edge * ink_strength);
	}
	// split toning by luma: navy shadows, a warm-neutral middle, amber highlights
	float y = luma(col);
	float w_s = 1.0 - smoothstep(0.0, 0.35, y);
	float w_h = smoothstep(0.5, 1.0, y);
	float w_m = clamp(1.0 - w_s - w_h, 0.0, 1.0);
	vec3 bl = BZ_IN4(band_col).rgb - vec3(luma(BZ_IN4(band_col).rgb));
	col = mix(col, colourise(BZ_IN4(tint_shadow).rgb, y) + bl * band_shadow * w_s, clamp(tint_shadow_amt * w_s, 0.0, 1.0));
	col = mix(col, colourise(BZ_IN4(tint_mid).rgb, y), clamp(tint_mid_amt * w_m, 0.0, 1.0));
	col = mix(col, colourise(BZ_IN4(tint_high).rgb, y), clamp(tint_high_amt * w_h, 0.0, 1.0));
	col = max(mix(vec3(luma(col)), col, saturation), vec3(0.0));
	// filmic S-curve round mid grey, a soft toe, then the crush
	col = clamp(col, 0.0, 4.0);
	vec3 over = max(col - vec3(0.75), vec3(0.0));
	col = min(col, vec3(0.75)) + over / (1.0 + over * 2.5);   // highlights roll off (glow pushes past 1)
	col = max((col - 0.4) * contrast + 0.4, vec3(0.0));
	col = col * col / (col + vec3(toe));                       // a soft toe: inky but not clipped
	col = max(col - vec3(black_crush), vec3(0.0)) / (1.0 - black_crush);
	ivec2 ip = ivec2(mod(FRAGCOORD.xy, 4.0));
	int bi = ip.x + ip.y * 4;
	float bayer[16] = float[](0.0, 8.0, 2.0, 10.0, 12.0, 4.0, 14.0, 6.0, 3.0, 11.0, 1.0, 9.0, 15.0, 7.0, 13.0, 5.0);
	col += (bayer[bi] / 16.0 - 0.5) * dither;
	float n = fract(sin(dot(uv * VIEWPORT_SIZE + TIME * 61.0, vec2(12.9898, 78.233))) * 43758.5453);
	col += (n - 0.5) * grain * (1.2 - luma(col));   // film grain shows most in the mids and darks
	vec2 q = uv - 0.5;
	col *= 1.0 - dot(q, q) * vignette * 1.6;
	ALBEDO = max(col, vec3(0.0));
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
