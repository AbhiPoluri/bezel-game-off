shader_type spatial;
render_mode unshaded, fog_disabled, cull_back;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Noir art style: the city round the district (scripts/city/city_backdrop.gd masses, swapped in by
// the art hook's manifest "backdrop_shader"). Dark brick-brown towers with a scatter of lit amber
// windows (a cell hash per storey and bay, some floors awake), sinking into the navy night and the
// amber canyon haze (noir_common), black under the abyss floor. Same uniforms as backdrop_haze.
#include "res://shaders/noir/noir_common.gdshaderinc"
// (the art hook sets abyss_top from the map; city_backdrop sets floor_y, kept for its API)

uniform vec4 base : source_color = vec4(0.05, 0.035, 0.03, 1.0);
uniform float floor_y = -16.5;
uniform float floor_depth = 30.0;
uniform float abyss_depth_b = 0.0;
uniform float max_haze = 0.88;
uniform float density_scale = 0.75;
uniform sampler2D detail_tex : hint_default_white, filter_linear_mipmap, repeat_enable;
uniform vec4 win_col : source_color = vec4(1.0, 0.58, 0.25, 1.0);
uniform float win_energy = 1.6;
uniform float win_share = 0.16;

varying vec3 wpos;
varying vec3 wnrm;
varying vec3 org;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	org = MODEL_MATRIX[3].xyz;
}

void fragment() {
	vec3 n = abs(wnrm);
	float r = n_hash(floor(org / 9.0) + 0.37);
	vec3 c = BZ_IN4(base).rgb * mix(0.6, 1.5, r) * (n.y > 0.5 ? 0.7 : (n.x > n.z ? 0.85 : 1.0));
	vec2 uv = n.y > 0.5 ? wpos.xz : (n.x > n.z ? wpos.zy : wpos.xy);
	c *= mix(1.0, texture(detail_tex, uv / 30.0).r * 2.0, 0.35);
	vec3 emit = vec3(0.0);
	if (n.y < 0.5) {
		// windows: 3.2 m bays, 4 m storeys; lit ones scattered, whole floors now and then
		vec2 cell = floor(vec2(uv.x / 3.2, wpos.y / 4.0));
		vec2 f = fract(vec2(uv.x / 3.2, wpos.y / 4.0));
		float inwin = step(0.3, f.x) * step(f.x, 0.7) * step(0.3, f.y) * step(f.y, 0.78);
		float h = n_hash(vec3(cell, r * 91.0));
		float floor_on = step(0.86, n_hash(vec3(0.0, cell.y, r * 53.0)));
		float lit = step(h, win_share + floor_on * 0.5);
		float aa = 1.0 - smoothstep(0.08, 0.3, fwidth(uv.x / 3.2));   // fade the grid out where it'd shimmer
		emit = BZ_IN4(win_col).rgb * win_energy * inwin * lit * (0.5 + h) * aa;
		c = mix(c, vec3(0.012, 0.014, 0.022), inwin * (1.0 - lit) * aa);
		// lit specks still read far off (where the grid is gone): a faint warm average
		emit += BZ_IN4(win_col).rgb * win_energy * win_share * 0.12 * (1.0 - aa);
	}
	vec4 air = noir_air(wpos, CAMERA_POSITION_WORLD);
	float a = min(air.a * density_scale, max_haze);
	ALBEDO = mix(c + emit, air.rgb, a);
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
