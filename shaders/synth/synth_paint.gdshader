shader_type spatial;
render_mode blend_mix, cull_back, depth_draw_opaque;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Synthwave hazard paint (chevrons at jump edges on route roofs): the atlas's alpha cuts the worn
// shapes out (UV = the gear's row), damp like the roof under it, a faint self-light so the cue
// reads at night, the neon field glancing off it.
#include "res://shaders/synth/synth_common.gdshaderinc"

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform sampler2D neon_field : source_color, filter_linear, repeat_disable;
uniform vec4 field_rect = vec4(-40.0, -40.0, 560.0, 560.0);
uniform vec2 field_y = vec2(-20.0, 120.0);
uniform float glow = 0.35;

varying vec3 wpos;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec4 a = BZ_IN4(texture(albedo_tex, UV));
	float grit = s_noise(wpos.xz * 6.0);
	ALBEDO = a.rgb * (0.75 + 0.25 * grit);
	ALPHA = a.a * step(0.18, grit + 0.4);
	ALPHA_SCISSOR_THRESHOLD = 0.5;
	ROUGHNESS = 0.55;
	EMISSION = a.rgb * glow + s_neon_field(neon_field, field_rect, field_y, wpos) * 0.3;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
