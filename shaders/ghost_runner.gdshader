// A ghost runner: a flat tint brighter at the rim, see-through, fading out as the camera nears it
// (so running through a ghost never fills the screen). Drawn after the world, no shadow, depth
// written so only its front shows (a translucent body over itself reads as mush).
shader_type spatial;
render_mode unshaded, depth_draw_always, cull_back, shadows_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"

uniform vec4 tint : source_color = vec4(0.9, 0.9, 0.87, 1.0);
uniform float alpha = 0.55;
uniform float near_fade = 1.0;  // m: gone this close
uniform float far_fade = 4.0;   // m: full from here
uniform float fade = 1.0;       // the whole ghost (on/off, in/out)
// a co-op friend's gloves (scripts/cosmetics): the arm meshes' hand mask (CUSTOM0, CourierRig.mask_hands)
uniform bool glove_on = false;
uniform vec3 glove_a : source_color = vec3(0.2);
varying float v_glove;

void vertex() {
	v_glove = CUSTOM0.r;
}

void fragment() {
	float rim = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 2.0);
	vec3 base = glove_on ? mix(BZ_IN4(tint).rgb, BZ_IN3(glove_a) * 1.6 + 0.08, clamp(v_glove * 1.6 - 0.3, 0.0, 1.0)) : BZ_IN4(tint).rgb;
	ALBEDO = base * (0.8 + 1.0 * rim);
	float d = length(VERTEX);
	ALPHA = alpha * (0.4 + 0.6 * rim) * smoothstep(near_fade, far_fade, d) * fade;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
