shader_type spatial;
// A hat's "glow" parts (scripts/cosmetics/hat.gd): lit in the gear you're in, brighter for a moment
// when you shift (bz_gear_glow: rgb the gear's colour, a the flare; set by the viewmodel).
render_mode unshaded;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
global uniform vec4 bz_gear_glow;
uniform float fade = 1.0;  // (out with its runner near the camera: scripts/cosmetics/hat.gd)

void fragment() {
	ALBEDO = bz_gear_glow.rgb * (1.3 + 1.6 * bz_gear_glow.a);
	if (fade < 0.99) {
		ALPHA = fade;
	}
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
