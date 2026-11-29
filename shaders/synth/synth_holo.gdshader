shader_type spatial;
render_mode unshaded, fog_disabled, blend_add, depth_draw_never, cull_disabled, shadows_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Synthwave holo panels: a wordless mark from the sign atlas (4 x 4 cells, UV), tinted by vertex
// COLOR.rgb, see-through (additive, a faint fill so the panel reads as a pane), a scanline
// shimmer rolling up it, a horizontal tear now and then, and per panel (COLOR.a seed) a slow
// pulse or the mark scrolling through its cell.
global uniform vec4 dl_fog;
uniform sampler2D atlas : source_color, filter_linear_mipmap, repeat_disable;
uniform float energy = 3.0;
uniform float fill = 0.06;

varying vec3 wpos;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float hsh(float x) {
	return fract(sin(x * 91.345) * 47453.5453);
}

void fragment() {
	float seed = COLOR.a;
	vec2 cell = floor(UV * 4.0);
	vec2 lc = fract(UV * 4.0);
	// tear: a thin band slides sideways for a moment
	float tb = floor(TIME * 3.0 + seed * 10.0);
	float tear = step(0.93, hsh(tb + seed * 31.0)) * step(abs(lc.y - hsh(tb)), 0.06);
	lc.x = fract(lc.x + tear * 0.08);
	if (seed > 0.7) {
		lc.y = fract(lc.y - TIME * 0.12);       // scrolling mark
	}
	vec2 uv = (cell + clamp(lc, 0.01, 0.99)) / 4.0;
	vec3 m = BZ_IN4(texture(atlas, uv)).rgb;
	float scan = 0.7 + 0.3 * sin(wpos.y * 70.0 - TIME * 9.0);
	float roll = 0.85 + 0.15 * smoothstep(0.9, 1.0, fract(wpos.y * 0.25 - TIME * 0.4));
	float pulse = seed < 0.35 ? 0.75 + 0.25 * sin(TIME * 2.2 + seed * 30.0) : 1.0;
	vec3 c = (m + COLOR.rgb * fill) * mix(vec3(1.0), COLOR.rgb * 1.5, 0.35);
	c *= scan * roll * pulse * energy;
	float d = length(wpos - CAMERA_POSITION_WORLD);
	float f = clamp(1.0 - exp(-d * dl_fog.a * 0.6), 0.0, 1.0);
	ALBEDO = c * (1.0 - f);
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
