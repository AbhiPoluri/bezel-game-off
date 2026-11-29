shader_type spatial;
render_mode blend_mix, cull_back, depth_draw_opaque;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Synthwave windows, procedural (no texture grid that repeats): every bay of every floor is
// hashed from (building seed, column, floor) into dark / lit, a colour temperature (sodium amber,
// warm white, cold white, the odd TV-blue or neon-tinted room), blinds, a half-drawn curtain, a
// silhouette standing at the glass. Whole floors run lit or dark together now and then.
//   style 0: glass curtain wall (dark glass between thin mullions, spandrel bands, sky + neon
//            reflected in the glass)
//   style 1: punched windows in a wall (the wall is the building's concrete, box-projected)
// UV = metres across the face from its left edge (u) and up from its foot; UV2 = the face's size.
// Floors are counted in world height, so neighbouring blocks of one building line up.
#include "res://shaders/synth/synth_common.gdshaderinc"

uniform int style = 0;
uniform float bay = 1.6;
uniform float floor_h = 3.5;
uniform float lit = 0.34;
uniform float energy = 2.2;
uniform sampler2D wall_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D wall_normal : hint_normal, filter_linear_mipmap, repeat_enable;
uniform vec2 wall_tile = vec2(4.0, 4.0);
uniform sampler2D neon_field : source_color, filter_linear, repeat_disable;
uniform vec4 field_rect = vec4(-40.0, -40.0, 560.0, 560.0);
uniform vec2 field_y = vec2(-20.0, 120.0);
uniform vec3 sun_dir = vec3(-0.98, 0.2, 0.18);

varying vec3 wpos;
varying vec3 wnrm;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	float seed = COLOR.a;
	float W = max(UV2.x, bay);
	float ncol = max(floor(W / bay), 1.0);
	float u = (UV.x - (W - ncol * bay) * 0.5) / bay;      // centred bays
	float col = floor(u);
	float fu = fract(u);
	float fy = wpos.y / floor_h;
	float flr = floor(fy);
	float fv = fract(fy);
	bool in_face = col >= 0.0 && col < ncol;
	float h = s_hash3(vec3(col, flr, seed * 173.0));
	float h2 = s_hash3(vec3(col + 31.0, flr * 1.7, seed * 59.0));
	float h3 = s_hash3(vec3(col * 0.37, flr + 11.0, seed * 7.0));
	float floor_mood = s_hash(vec2(flr, seed * 97.0));       // some floors all lit, some all dark
	float p_lit = lit * (floor_mood < 0.15 ? 2.2 : (floor_mood > 0.85 ? 0.15 : 1.0));
	// opening shape
	vec2 o0, o1;
	if (style == 0) {
		o0 = vec2(0.04, 0.27);
		o1 = vec2(0.96, 0.97);
	} else {
		o0 = vec2(0.2, 0.2);
		o1 = vec2(0.8, 0.72);
	}
	float open = step(o0.x, fu) * step(fu, o1.x) * step(o0.y, fv) * step(fv, o1.y) * (in_face ? 1.0 : 0.0);
	vec2 q = vec2((fu - o0.x) / (o1.x - o0.x), (fv - o0.y) / (o1.y - o0.y));   // 0..1 in the opening
	// the room
	vec3 room = vec3(0.0);
	if (h < p_lit) {
		vec3 c;
		if (h2 < 0.5) c = vec3(1.0, 0.52, 0.2);           // sodium / tungsten amber
		else if (h2 < 0.72) c = vec3(1.0, 0.78, 0.55);    // warm white
		else if (h2 < 0.86) c = vec3(0.72, 0.86, 1.0);    // cold office white
		else if (h2 < 0.93) c = vec3(1.0, 0.25, 0.7);     // neon-tinted room
		else c = vec3(0.25, 0.9, 1.0);
		float lvl = 0.55 + 0.6 * h3;
		lvl *= 0.7 + 0.3 * q.y;                            // the ceiling light falls off downward
		float k = fract(h3 * 13.7);
		if (k < 0.28) {                                   // blinds
			lvl *= 0.4 + 0.6 * step(0.35, fract(q.y * 9.0));
		} else if (k < 0.42) {                            // curtain drawn part way across
			lvl *= mix(0.2, 1.0, step(fract(h * 7.3) * 0.7 + 0.15, q.x));
		} else if (k < 0.56) {                            // a silhouette at the glass
			float sx = fract(h2 * 5.1) * 0.6 + 0.2;
			float head = 1.0 - smoothstep(0.06, 0.075, length((q - vec2(sx, 0.62)) * vec2(1.0, 0.8)));
			float body = step(abs(q.x - sx), 0.12 - 0.05 * q.y) * step(q.y, 0.52);
			lvl *= 1.0 - 0.9 * clamp(head + body, 0.0, 1.0);
		} else if (k < 0.62) {                            // flicker of a TV in a dark room
			c = vec3(0.3, 0.45, 1.0);
			lvl *= 0.25 + 0.1 * sin(TIME * 7.0 + h * 40.0) * sin(TIME * 2.3 + h3 * 9.0);
		}
		room = c * lvl;
	} else if (h < p_lit + 0.06) {
		room = vec3(0.12, 0.04, 0.2) * 0.35;              // dim, just the city glow inside
	}
	// surfaces round the openings
	vec3 n_w = wnrm;
	vec3 v_w = normalize(CAMERA_POSITION_WORLD - wpos);
	float fres = pow(1.0 - clamp(dot(n_w, v_w), 0.0, 1.0), 3.0);
	vec3 nf = s_neon_field(neon_field, field_rect, field_y, wpos + n_w);
	vec3 alb;
	float rough;
	float metal;
	vec3 an = abs(wnrm);
	vec2 bp = (an.x > an.z ? vec2(wpos.z, wpos.y) : vec2(wpos.x, wpos.y)) / wall_tile + vec2(seed * 7.3, seed * 3.1);
	if (style == 0) {
		float spandrel = (in_face ? 1.0 : 1.0) * step(fv, o0.y);
		vec3 frame = vec3(0.06, 0.06, 0.075);
		alb = mix(frame, COLOR.rgb * 0.6, spandrel);
		alb = mix(alb, vec3(0.02, 0.022, 0.03), open);
		rough = mix(0.45, 0.08, open);
		metal = mix(0.6, 0.2, open);
	} else {
		vec3 wall = BZ_IN4(texture(wall_tex, bp)).rgb * COLOR.rgb * 1.15;
		float sill = step(o0.x - 0.04, fu) * step(fu, o1.x + 0.04) * step(o0.y - 0.06, fv) * step(fv, o0.y) * (in_face ? 1.0 : 0.0);
		wall = mix(wall, wall * 1.4, sill);
		// soot under every sill
		float soot = (1.0 - smoothstep(0.0, 0.18, o0.y - fv)) * step(fv, o0.y) * step(o0.x, fu) * step(fu, o1.x) * smoothstep(0.3, 0.7, s_noise(vec2(wpos.x + wpos.z, wpos.y) * 3.0));
		wall *= 1.0 - soot * 0.5;
		alb = mix(wall, vec3(0.015, 0.016, 0.02), open);
		rough = mix(0.85, 0.1, open);
		metal = 0.0;
		NORMAL_MAP = mix(texture(wall_normal, bp).rgb, vec3(0.5, 0.5, 1.0), open);
	}
	vec3 refl = (s_sky(reflect(-v_w, n_w), sun_dir) * (0.15 + fres) + nf * (0.4 + fres)) * open * (1.0 - clamp(length(room), 0.0, 1.0));
	// far away a bay is under a pixel: fade the cells to their average (no sparkle, no moire)
	float lod = smoothstep(0.3, 0.9, fwidth(u) + fwidth(fy));
	vec3 avg_room = vec3(1.0, 0.62, 0.38) * lit * 0.32 * (0.6 + 0.8 * floor_mood);
	vec3 e = mix(room * open, avg_room, lod);
	ALBEDO = mix(alb, vec3(dot(alb, vec3(0.33))), lod * 0.5);
	ROUGHNESS = rough;
	METALLIC = metal;
	SPECULAR = 0.5 * (1.0 - open);
	EMISSION = e * energy + refl * (1.0 - lod * 0.6) + nf * alb * 0.5;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
