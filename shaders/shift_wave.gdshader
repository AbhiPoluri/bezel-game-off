shader_type spatial;
// The shift wave's front (scripts/dims/shift_world.gd): a tall ring that runs out from the runner
// in the new gear's colour. Additive, so it can only lighten the night; a bright lip at mid
// height, a soft wash above and below, fine scan lines running up it.
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, shadows_disabled, fog_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"

uniform vec4 tint : source_color = vec4(1.0);
uniform float fade = 1.0;

void fragment() {
	float v = UV.y;
	float body = smoothstep(0.0, 0.35, v) * (1.0 - smoothstep(0.55, 1.0, v));
	float lip = exp(-pow((v - 0.42) * 26.0, 2.0));
	float scan = 0.65 + 0.35 * step(0.5, fract(v * 60.0 - TIME * 3.0));
	float a = (body * 0.22 * scan + lip * 0.9) * fade;
	ALBEDO = BZ_IN4(tint).rgb * a;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
