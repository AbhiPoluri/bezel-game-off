shader_type spatial;
render_mode unshaded, cull_disabled, shadows_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Birds (scripts/world/ambience.gd): dark silhouettes, each a body and two wings that flap.
// The wing tips (|x| large) swing up and down; each bird has its own phase (INSTANCE_CUSTOM.x)
// and beat (INSTANCE_CUSTOM.y: 0 gliding .. 1 flapping hard, as when scared off).

uniform vec4 col : source_color = vec4(0.05, 0.045, 0.04, 1.0);

void vertex() {
	float span = abs(VERTEX.x);
	float beat = INSTANCE_CUSTOM.y;
	float f = sin(TIME * mix(5.0, 15.0, beat) + INSTANCE_CUSTOM.x * 6.283);
	VERTEX.y += f * span * mix(0.25, 0.9, beat);
}

void fragment() {
	ALBEDO = BZ_IN4(col).rgb;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
