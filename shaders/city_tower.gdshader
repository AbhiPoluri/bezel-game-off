shader_type spatial;
render_mode unshaded, cull_back;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Megastructure silhouettes: near-black masses that the fog turns into layered haze. A faint
// lift on faces that look up into the sky glow, and big quiet panel seams for scale. No windows.
global uniform vec4 dl_ambient;
uniform vec4 facade : source_color = vec4(0.012, 0.014, 0.026, 1.0);
uniform sampler2D detail_tex : hint_default_white, filter_linear_mipmap, repeat_enable;

varying vec3 wpos;
varying vec3 wnrm;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec3 n = abs(wnrm);
	vec3 c = BZ_IN4(facade).rgb;
	// Tops catch the sky; sides get a slow gradient up the height (lighter higher, where the
	// haze is lit), so tall shapes read as tall.
	c += dl_ambient.rgb * (n.y > 0.5 ? 0.35 : clamp(wpos.y / 600.0, 0.0, 0.25));
	// Big seams every few floors.
	float seam = 1.0 - smoothstep(0.0, 0.06, abs(fract(wpos.y / 14.0) - 0.5) - 0.44);
	c *= 1.0 - seam * 0.35 * (1.0 - n.y);
	vec2 uv = n.y > 0.5 ? wpos.xz : (n.x > n.z ? wpos.zy : wpos.xy);
	c *= mix(1.0, texture(detail_tex, uv / 30.0).r * 2.0, 0.7);
	ALBEDO = c;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
