shader_type spatial;
render_mode unshaded;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Bone/ink chevron stripes for lips and edges. Not yellow: yellow means Drift (design system 7.3).
uniform vec4 a : source_color = vec4(0.902, 0.894, 0.871, 1.0);
uniform vec4 b : source_color = vec4(0.0196, 0.0196, 0.0235, 1.0);
varying vec3 wpos;
void vertex() { wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; }
void fragment() {
	float s = step(0.5, fract((wpos.x + wpos.z + wpos.y) * 1.6));
	ALBEDO = mix(BZ_IN4(b).rgb, BZ_IN4(a).rgb, s);
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
