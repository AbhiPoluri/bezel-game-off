shader_type spatial;
render_mode unshaded, fog_disabled, depth_draw_never, depth_test_disabled, cull_disabled, shadows_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Synthwave screen grade (looks.gd "synthwave" swaps it in for post_ink on the camera's quad):
// magenta / cyan split toning, a little chromatic aberration toward the frame's edges, a faint
// scanline and VHS grain with a slow tracking band, a vignette. The bloom is the environment's
// glow (the look turns it up). 3 screen taps, no loops.
uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;
uniform vec4 tint_shadow : source_color = vec4(0.02, 0.18, 0.3, 1.0);   // cyan-teal shadows
uniform float tint_shadow_amt = 0.55;
uniform vec4 tint_high : source_color = vec4(1.0, 0.35, 0.75, 1.0);     // magenta highlights
uniform float tint_high_amt = 0.35;
uniform float saturation = 1.2;
uniform float contrast = 1.08;
uniform float black_lift = 0.012;
uniform float aberration = 0.0025;   // at the corners (uv units)
uniform float scanline = 0.035;
uniform float grain = 0.03;
uniform float tracking = 0.25;       // the slow VHS band
uniform float vignette = 0.45;

void vertex() {
	POSITION = vec4(VERTEX.xy, 1.0, 1.0);
}

float h(vec2 p) {
	return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453);
}

void fragment() {
	vec2 uv = SCREEN_UV;
	vec2 q = uv - 0.5;
	float r2 = dot(q, q);
	// tracking: a soft band rolls down the frame, nudging the picture sideways a hair
	float tb = smoothstep(0.0, 0.04, 0.04 - abs(fract(uv.y - TIME * 0.05) - 0.5));
	uv.x += tb * tracking * 0.002 * sin(uv.y * 400.0 + TIME * 30.0);
	vec2 ca = q * r2 * aberration * 8.0;
	vec3 src;
	src.r = texture(screen_tex, uv + ca).r;
	src.g = texture(screen_tex, uv).g;
	src.b = texture(screen_tex, uv - ca).b;
	float y = dot(src, vec3(0.2126, 0.7152, 0.0722));
	vec3 col = mix(vec3(y), src, saturation);
	// split toning by luma: shadows lean cyan, highlights magenta
	float ws = 1.0 - smoothstep(0.0, 0.35, y);
	float wh = smoothstep(0.35, 0.9, y);
	col = mix(col, BZ_IN4(tint_shadow).rgb * (y * 2.2 + 0.02), clamp(ws * tint_shadow_amt, 0.0, 1.0));
	col = mix(col, col * mix(vec3(1.0), BZ_IN4(tint_high).rgb * 1.6, tint_high_amt), wh);
	col = (col - 0.5) * contrast + 0.5;
	col = max(col, vec3(0.0)) + black_lift * vec3(0.4, 0.1, 0.6);
	// scanlines + grain (+ a little more of both in the tracking band)
	col *= 1.0 - scanline * (0.5 + 0.5 * sin(FRAGCOORD.y * 3.14159));
	float n = h(FRAGCOORD.xy + fract(TIME * 13.0) * 100.0);
	col += (n - 0.5) * (grain + tb * tracking * 0.05);
	col *= 1.0 - r2 * vignette * 1.8;
	ALBEDO = max(col, vec3(0.0));
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
