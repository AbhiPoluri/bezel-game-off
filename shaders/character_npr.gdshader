shader_type spatial;
render_mode ambient_light_disabled, specular_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
varying vec3 bz_base;  // (Mobile renderer: the emitted colour, linear, for light()'s pass sum)
// Lit by its own unshadowed lights in its own world (the first-person arms, RenderMatch.own_lights):
// Compatibility drew those in the base pass, so no pass sum whatever the moon does.
uniform bool own_lights = false;
// The player model in the Deadlock style (see deadlock_core.gdshaderinc; GPL-3.0 port).
// A thin ink outline (character_outline.gdshader) is added as a next pass by CourierRig.

#include "res://shaders/deadlock_core.gdshaderinc"

uniform vec4 albedo : source_color = vec4(0.8, 0.8, 0.8, 1.0);

void fragment() {
	dl_albedo = BZ_IN4(albedo).rgb * COLOR.rgb;
	dl_fres = dl_fresnel_view(NORMAL);
	dl_up = dl_up_of(NORMAL, INV_VIEW_MATRIX);
	ALBEDO = vec3(1.0);
	ROUGHNESS = 1.0;
	EMISSION = dl_ambient_term(NORMAL, VIEW, dl_albedo, dl_fres, dl_up);
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
	bz_base = EMISSION;
#endif
}

void light() {
	vec3 bz_d0 = DIFFUSE_LIGHT;
	DIFFUSE_LIGHT += dl_light_term(NORMAL, LIGHT, VIEW, LIGHT_COLOR, ATTENUATION, dl_albedo, dl_fres, dl_up);
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	if (LIGHT_IS_DIRECTIONAL && bz_moon_soft.z > 0.5 && !own_lights) {  // (Compatibility's shadowed-light pass sum: bz_color)
		DIFFUSE_LIGHT = bz_d0 + BZ_PASS_ADD(bz_base, max(DIFFUSE_LIGHT - bz_d0, vec3(0.0)));
	}
#endif
}
