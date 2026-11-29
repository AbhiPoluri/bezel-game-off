shader_type spatial;
// Inverted-hull outline: the mesh again, pushed out along its normals, back faces only, in a
// dark ink colour. Thin, so the faceted mannequin reads as drawn without looking like a toy.
render_mode unshaded, cull_front;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"

uniform vec4 ink : source_color = vec4(0.06, 0.06, 0.09, 1.0);
uniform float width = 0.004;

void vertex() {
	VERTEX += NORMAL * width;
}

void fragment() {
	ALBEDO = BZ_IN4(ink).rgb;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
