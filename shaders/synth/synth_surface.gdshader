shader_type spatial;
render_mode blend_mix, cull_back, depth_draw_opaque;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Synthwave building surfaces (metal cladding, concrete, corrugated panels, roofs, trims, painted
// chevrons). One shader, one material per texture set:
//   * PBR set (albedo, normal, roughness) box-projected from world space (the face's dominant axis),
//     offset per building so neighbours never line up;
//   * world-space grime masks: leak runs down the walls, rust patches with runs under them, chipped
//     paint, edge wear (from the face's own extent: UV = metres across the face, UV2 = its size);
//   * per-building tint (vertex COLOR.rgb) and seed (COLOR.a);
//   * the neon picked up on metal and wet surfaces from a baked colour field (no SSR on the
//     compatibility renderer), and on roofs (wet > 0) an even damp film catching the sky
//     gradient, the sun and smeared neon at grazing angles (no puddles);
#include "res://shaders/synth/synth_common.gdshaderinc"

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D rough_tex : hint_roughness_r, filter_linear_mipmap, repeat_enable;
uniform sampler2D neon_field : source_color, filter_linear, repeat_disable;
uniform vec4 field_rect = vec4(-40.0, -40.0, 560.0, 560.0);  // x0, z0, width, depth (m)
uniform vec2 field_y = vec2(-20.0, 120.0);                   // height = x + a * y
uniform vec2 tile = vec2(3.0, 3.5);       // metres per texture repeat
uniform float metallic = 0.0;
uniform float rough_scale = 1.0;
uniform float normal_depth = 1.0;
uniform float rust = 0.5;                 // rust patches + runs (metal)
uniform float leaks = 0.6;                // dark leak runs down walls
uniform float chips = 0.4;                // chipped paint showing bare metal / dark under-layer
uniform float edge_wear = 0.6;
uniform float wet = 0.0;                  // roofs: a damp film
uniform float tex_contrast = 1.0;          // < 1 flattens the albedo texture (roofs: no blotches)
uniform float neon_pick = 1.0;            // how much neon the surface picks up
uniform vec3 sun_dir = vec3(-0.98, 0.2, 0.18);

varying vec3 wpos;
varying vec3 wnrm;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	float seed = COLOR.a;
	vec3 an = abs(wnrm);
	bool flat_top = an.y > 0.7;
	// box projection: one sample per map (no triplanar blend)
	vec2 p = flat_top ? wpos.xz : (an.x > an.z ? vec2(wpos.z * sign(wnrm.x), wpos.y) : vec2(-wpos.x * sign(wnrm.z), wpos.y));
	vec2 off = vec2(s_hash(vec2(seed * 91.7, 3.1)), s_hash(vec2(seed * 53.3, 7.7)));
	vec2 tuv = p / tile + off;
	vec4 a = BZ_IN4(texture(albedo_tex, tuv));
	vec3 alb = mix(vec3(0.15), a.rgb, tex_contrast) * COLOR.rgb * 1.15;
	float rough = texture(rough_tex, tuv).r * rough_scale;
	float metal = metallic;
	vec3 nmap = texture(normal_tex, tuv).rgb;
	// ---- world-space grime ----
	// leak runs: vertical streaks hanging off ledges, strongest just under the roof line
	float u_h = flat_top ? 0.0 : (an.x > an.z ? wpos.z : wpos.x);
	float streak = s_noise(vec2(u_h * 1.7 + seed * 37.0, wpos.y * 0.06));
	float run = smoothstep(0.55, 0.85, streak) * (0.6 + 0.4 * s_noise(vec2(u_h * 0.4, wpos.y * 0.35)));
	if (!flat_top) {
		alb *= 1.0 - run * leaks * 0.55;
		rough = mix(rough, rough * 0.55, run * leaks);  // the runs read damp
	}
	// rust: patches from low-frequency noise, orange-brown, with runs bleeding below them
	float rp = smoothstep(0.66, 0.82, s_fbm2(p * 0.8 + seed * 11.0));
	float rrun = flat_top ? 0.0 : smoothstep(0.6, 0.9, s_noise(vec2(u_h * 3.1 + seed * 5.0, wpos.y * 0.12))) * smoothstep(0.4, 0.7, s_fbm2(vec2(p.x * 0.35, p.y * 0.35 + 1.5) + seed * 11.0));
	float rmask = clamp(rp + rrun * 0.7, 0.0, 1.0) * rust;
	vec3 rust_col = mix(vec3(0.16, 0.05, 0.02), vec3(0.42, 0.14, 0.04), s_noise(p * 3.0));
	alb = mix(alb, rust_col, rmask);
	rough = mix(rough, 0.85, rmask);
	metal = mix(metal, 0.1, rmask);
	// chipped paint: high-frequency blotches show the layer under the paint
	float ch = smoothstep(0.76, 0.8, s_fbm2(p * 4.5 + seed * 3.0)) * chips;
	alb = mix(alb, vec3(0.05, 0.05, 0.06) + alb * 0.3, ch);
	metal = mix(metal, 0.8, ch * step(0.3, metallic));
	// edge wear: the face's own edges (UV metres across it, UV2 its size), broken up by noise
	if (UV2.x > 0.01) {
		float de = min(min(UV.x, UV2.x - UV.x), min(UV.y, UV2.y - UV.y));
		float ew = (1.0 - smoothstep(0.04, 0.3, de)) * smoothstep(0.35, 0.7, s_noise(p * 4.0 + seed)) * edge_wear;
		alb = mix(alb, alb * 1.7 + 0.04, ew);
		rough = mix(rough, 0.35, ew);
		metal = mix(metal, 0.7, ew * step(0.3, metallic));
	}
	// ---- wet roofs: an even damp film (no puddles: owner 2026-11-20, "the fake puddles are ugly") ----
	if (wet > 0.0 && flat_top) {
		alb *= 1.0 - 0.2 * clamp(wet, 0.0, 1.0);
		rough = mix(rough, rough * 0.7, wet);
	}
	// ---- fake reflection: sky + the neon colour field ----
	vec3 n_w = flat_top ? vec3(0.0, sign(wnrm.y), 0.0) : wnrm;
	vec3 v_w = normalize(CAMERA_POSITION_WORLD - wpos);
	float fres = pow(1.0 - clamp(dot(n_w, v_w), 0.0, 1.0), 4.0);
	vec3 r_w = reflect(-v_w, n_w);
	vec3 nf = s_neon_field(neon_field, field_rect, field_y, wpos + n_w * 0.5);
	float gloss = (1.0 - clamp(rough, 0.0, 1.0));
	// (wet roofs: a damp sheen at grazing angles only)
	// neon in the wet: broken into streaks stretched toward the eye, as lights smear on wet tarmac
	vec2 fwd = normalize(wpos.xz - CAMERA_POSITION_WORLD.xz + vec2(1e-4));
	vec2 side = vec2(-fwd.y, fwd.x);
	float smear = s_noise(vec2(dot(wpos.xz, side) * 1.3, dot(wpos.xz, fwd) * 0.07)) * s_noise(vec2(dot(wpos.xz, side) * 0.4 + 5.0, dot(wpos.xz, fwd) * 0.03));
	vec3 nrefl = nf * (0.1 + fres * 0.8) * (0.3 + 1.6 * smear);
	vec3 refl = (s_sky(r_w, sun_dir) * (0.2 + fres) + nrefl) * (wet * fres * 0.45) + (s_sky(r_w, sun_dir) * 0.3 + nf * 0.4) * metal * gloss * 0.5;
	// a damp diffuse bounce of nearby neon on every surface (the city glows on its walls)
	vec3 bounce = nf * alb * 0.6;
	ALBEDO = alb;
	// (the engine's own sky reflection isn't this sky: wet and glossy spots use the fake above)
	SPECULAR = 0.5 * (1.0 - 0.6 * wet);
	ROUGHNESS = clamp(rough, 0.03, 1.0);
	METALLIC = metal;
	NORMAL_MAP = nmap;
	NORMAL_MAP_DEPTH = normal_depth;
	EMISSION = (refl + bounce) * neon_pick;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
