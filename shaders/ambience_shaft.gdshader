shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, shadows_disabled, fog_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// A floodlight's shaft in the haze (scripts/world/ambience.gd): shaders/light_shaft.gdshader's
// open cone, brightest at its source, fading down its length and toward its silhouette, plus gone
// near the eye, so running past or through a beam never washes the screen out.
uniform vec4 color : source_color = vec4(1.0, 0.88, 0.7, 1.0);
uniform float strength = 0.6;
uniform float near_fade = 9.0;

void fragment() {
	float along = 1.0 - UV.y;
	float edge = abs(dot(normalize(NORMAL), normalize(VIEW)));
	float near = smoothstep(1.5, near_fade, -VERTEX.z);
	float a = pow(along, 2.0) * pow(smoothstep(0.0, 1.0, edge), 2.5) * strength * near;
	ALBEDO = BZ_IN4(color).rgb * a;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
