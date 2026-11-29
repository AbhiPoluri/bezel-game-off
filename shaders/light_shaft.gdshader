shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, shadows_disabled, fog_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// A fake volumetric shaft: an open cone, brightest at its source (UV.y = 0 at the top), fading
// out down its length and toward its silhouette edges.
uniform vec4 color : source_color = vec4(0.8, 0.85, 1.0, 1.0);
uniform float strength = 0.35;

void fragment() {
	float along = 1.0 - UV.y;
	float edge = abs(dot(normalize(NORMAL), normalize(VIEW)));
	float a = pow(along, 2.0) * pow(smoothstep(0.0, 1.0, edge), 2.5) * strength;
	ALBEDO = BZ_IN4(color).rgb * a;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
