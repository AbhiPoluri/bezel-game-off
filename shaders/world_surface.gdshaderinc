// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Textured world surfaces (owner: "the assets and environment look untextured and low effort").
// Real material sets (CC0, ambientCG) projected from three axes in world space, so any box gets
// them without UVs: one set for walls, one for floors. Their normal maps bend NORMAL, so the
// Deadlock-style lighting (deadlock_core.gdshaderinc) catches the relief. On top, from the box's
// own shape (box_half, set per box): worn lighter edges, grime at the base of walls, rain streaks
// under the top edge, dust on top faces near the edges.

#include "res://shaders/deadlock_core.gdshaderinc"
#include "res://shaders/cover.gdshaderinc"

global uniform vec4 dl_fog;
// Rain (owner 2026-11-23: "rain should add surface reflections"; scripts/world/weather.gd, set by
// level.gd): x how wet (0 dry), y how lit the reflected haze is. Tops go darker, reflect the lit
// haze and the sky's glow at low angles (fresnel), catch long glints from the moon and the lamps,
// and vary from damp to puddled with rings from the drops.
global uniform vec4 bz_wet;
// Snow (owner 2026-11-23: "can u make the snow pile up on the ground"): x how much has settled
// (it builds while you're in the city, level.gd). Up-facing faces whiten in drifts, thinner where
// the noise says the wind took it, the concrete's relief buried.
global uniform vec4 bz_snow;
varying vec3 bz_base;  // (Mobile renderer: the emitted colour, linear, for light()'s pass sum)
varying float dl_wet;  // this point's wetness (0 on walls and dry days), for light()
#ifdef CITY_ABYSS
// The abyss under a city-first district (owner: "at the bottom of the buildings a black foggy
// abyss"): this shader does its own fog (FOG), the level's haze (global dl_fog: rgb colour, a
// density) by distance as the engine would, a band of pale mist at the fog floor, and under it
// the haze gives way to black. Far off it all returns to haze, so it meets the horizon.
uniform float abyss_top = -6.0;    // the fog floor
uniform float abyss_depth = 28.0;  // black by this far under it
uniform float haze_gain = 1.75;    // the env's fog colour reads darker than the fog on screen
uniform float mist = 0.45;         // the mist band's strength at the floor
#endif

uniform sampler2D wall_col : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D wall_nrm : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D floor_col : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D floor_nrm : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float wall_scale = 3.0;   // metres per tile
uniform float floor_scale = 4.0;
uniform vec4 tint : source_color = vec4(0.54, 0.55, 0.57, 1.0);  // texture x tint = albedo; near-neutral concrete (design system 7.3)
uniform float saturation = 0.15;
uniform float self_glow = 0.0;  // a share of the albedo added as emission (DimLayer.paint_gear)
uniform float normal_strength = 1.0;
uniform vec3 box_half = vec3(0.0);  // half-size of this box; 0 turns the shape effects off
uniform float wear = 1.0;
uniform float grime = 1.0;
// City dressing (all default off, so other levels look as before):
uniform bool instanced = false;  // a MultiMesh of unit boxes: INSTANCE_CUSTOM = (half size xyz, tone)
uniform float tone = 1.0;        // value of this building's concrete (tone variation between buildings)
uniform float panels = 0.0;      // precast panel joints on walls (0 off, 1 full)
uniform vec2 panel_size = vec2(3.0, 3.4);  // metres between joints (along, up)
// Optional architectural direction overrides (all default 0.0 -> zero change for shipped maps):
uniform float top_shadow_lift = 0.0;  // lifts shadow-side brightness on running tops (roofs, ledges, landings)
uniform float sheen = 0.0;            // wet-looking grazing specular concrete highlights (no puddles)
uniform float rust_streaks = 0.0;     // warm mineral/rust weathering streaks below concrete panel joints
// Look polish (scripts/looks.gd "world"; all 0 = off, the look as it was): x "clean" flattens the
// photo texture toward its own average and drops the noisy grime, so the forms and the panel
// joints read as clean graphic lines; y lifts tops (roofs, ledges) over walls, so the floor you
// run on is the lighter plane; z, w: lit windows and band-roof fill (map_builder, licence_paint).
global uniform vec4 bz_look;
// Painted light (owner 2026-11-28: "up the visual quality and detail", from a painted-game
// reference): x how strongly walls darken toward the streets and lighten toward their crowns,
// y the height that's darkest (the fog floor), z the height that's lightest, w a soft darkening
// of inside corners where walls meet roofs and the street (contact shadow). 0: off.
global uniform vec4 bz_paint;
// Light from below: the streets' glow bouncing up onto undersides and the lower walls. rgb its
// colour, a its strength (0: off).
global uniform vec4 bz_bounce;

varying vec3 wpos;
varying vec3 wnrm;
varying vec3 lpos;
varying vec4 inst;

#ifdef CITY_ABYSS
// (rgb: the fog's colour here, a: how much of it). Done by hand, not with FOG: the Compatibility
// renderer leaves the light passes unfogged when FOG is written, so lit faces came out white.
vec4 abyss_fog(vec3 cam) {
	float d = length(wpos - cam);
	vec3 haze = dl_fog.rgb * haze_gain;
	float f = 1.0 - exp(-d * dl_fog.a);
	float under = clamp((abyss_top + 3.0 - wpos.y) / abyss_depth, 0.0, 1.0);
	float band = exp(-pow((wpos.y - abyss_top + 2.0) / 6.0, 2.0)) * mist;
	float far = 1.0 - exp(-d * dl_fog.a * 0.35);
	float dark = smoothstep(0.0, 1.0, under) * (1.0 - far);
	return vec4(mix(haze, vec3(0.006, 0.007, 0.008), dark), clamp(max(max(f, band), dark), 0.0, 1.0));
}
#endif

void vertex() {
	lpos = VERTEX;
	inst = vec4(box_half, tone);
	if (instanced) {
		inst = INSTANCE_CUSTOM;
		lpos = VERTEX * inst.xyz * 2.0;
		if (inst.x < 0.0) {
			// a batched city block (map_builder blocks_node): shaded like a merged CSG group, in
			// world space with no box edges, so stacked blocks show no seams.
			// x = -1 - (the faces no camera can see, scripts/maps/hidden_faces.gd): a hidden face
			// collapses to a point, so it draws no pixels and casts no shadow.
			int hide = int(-inst.x - 0.5);
			if (hide > 0) {
				vec3 an = abs(NORMAL);
				int f = an.x > 0.5 ? (NORMAL.x > 0.0 ? 0 : 1) : (an.y > 0.5 ? (NORMAL.y > 0.0 ? 2 : 3) : (NORMAL.z > 0.0 ? 4 : 5));
				if (((hide >> f) & 1) == 1) {
					VERTEX = vec3(0.0);
				}
			}
			inst.xyz = vec3(0.0);
			lpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
		}
	}
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

float hash(vec3 p) {
	p = fract(p * 0.3183099 + vec3(0.1, 0.2, 0.3));
	p *= 17.0;
	return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

float vnoise(vec3 x) {
	vec3 i = floor(x);
	vec3 f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x), mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y),
		mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x), mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}

void fragment() {
	vec3 n = normalize(wnrm);
	vec3 w = pow(abs(n), vec3(6.0));
	w /= w.x + w.y + w.z;
	bool top = n.y > 0.5;
	// Per-axis UVs. Walls read upright; floors use the floor set, ceilings the wall set.
	vec2 uvx = vec2(wpos.z, wpos.y) / wall_scale;
	vec2 uvz = vec2(wpos.x, wpos.y) / wall_scale;
	vec2 uvy = wpos.xz / (top ? floor_scale : wall_scale);
	vec3 cx = BZ_IN4(texture(wall_col, uvx)).rgb;
	vec3 cz = BZ_IN4(texture(wall_col, uvz)).rgb;
	vec3 cy = top ? BZ_IN4(texture(floor_col, uvy)).rgb : BZ_IN4(texture(wall_col, uvy)).rgb;
	vec3 col = cx * w.x + cy * w.y + cz * w.z;
	float clean = clamp(bz_look.x, 0.0, 1.0);
	if (clean > 0.0) {
		// each set's average colour (its smallest mip), so a cleaned surface keeps its value
		vec3 avg = (top ? BZ_IN4(textureLod(floor_col, vec2(0.5), 12.0)).rgb : BZ_IN4(textureLod(wall_col, vec2(0.5), 12.0)).rgb);
		col = mix(col, avg, clean);
	}
	// Whiteout-blended triplanar normals (tangent normals swizzled onto each axis).
	vec3 tx = texture(wall_nrm, uvx).xyz * 2.0 - 1.0;
	vec3 tz = texture(wall_nrm, uvz).xyz * 2.0 - 1.0;
	vec3 ty = (top ? texture(floor_nrm, uvy).xyz : texture(wall_nrm, uvy).xyz) * 2.0 - 1.0;
	float ns = normal_strength * (1.0 - clean * 0.85);
	tx.xy *= ns; ty.xy *= ns; tz.xy *= ns;
	vec3 nx = vec3(tx.xy * vec2(sign(n.x), 1.0) + n.zy, abs(tx.z) * n.x).zyx;
	vec3 ny = vec3(ty.xy * vec2(1.0, sign(n.y)) + n.xz, abs(ty.z) * n.y).xzy;
	vec3 nz = vec3(tz.xy * vec2(-sign(n.z), 1.0) + n.xy, abs(tz.z) * n.z);
	vec3 bn = normalize(nx * w.x + ny * w.y + nz * w.z);
	NORMAL = normalize((VIEW_MATRIX * vec4(bn, 0.0)).xyz);

	float lum = dot(col, vec3(0.299, 0.587, 0.114));
	vec3 c = mix(vec3(lum), col, saturation) * BZ_IN4(tint).rgb * 2.0 * inst.w;
	vec3 bh = inst.xyz;

	if (panels > 0.0 && abs(n.y) < 0.5) {
		// Precast panels: a joint grid in world space (2 cm dark grooves), each panel a touch
		// lighter or darker than its neighbours, and a stain running down under each joint.
		float along = abs(n.x) > abs(n.z) ? wpos.z : wpos.x;
		vec2 pc = vec2(along, wpos.y) / panel_size;
		vec2 f = fract(pc);
		vec2 dj = min(f, 1.0 - f) * panel_size;
		float joint = 1.0 - smoothstep(0.015, 0.04, min(dj.x, dj.y));
		vec2 id = floor(pc);
		float pv = hash(vec3(id, 7.0));
		c *= mix(1.0, 0.9 + pv * 0.16, panels * (1.0 - clean * 0.6));
		float run = vnoise(vec3(along * 1.7, wpos.y * 0.25, 3.0));
		// streaks hang from each horizontal joint, fading down the panel (cleaned: the joint
		// alone, a crisp line, a touch deeper)
		c *= 1.0 - panels * (joint * (0.55 + clean * 0.2) + f.y * f.y * smoothstep(0.55, 0.85, run) * 0.2 * (1.0 - clean));
		if (rust_streaks > 0.0) {
			float rmask = f.y * f.y * smoothstep(0.42, 0.82, vnoise(vec3(along * 1.1, wpos.y * 0.18, 9.0))) * rust_streaks;
			c = mix(c, vec3(0.56, 0.25, 0.13) * inst.w, clamp(rmask * 0.58, 0.0, 0.65));
		}
	}

	if (bh.x > 0.0) {
		vec3 e = bh - abs(lpos);
		float mn = min(e.x, min(e.y, e.z));
		float mx = max(e.x, max(e.y, e.z));
		float edge = e.x + e.y + e.z - mn - mx;  // distance to the nearest edge on this face
		float nz1 = vnoise(wpos * 3.1);
		float nz2 = vnoise(wpos * 0.7 + 4.0);
		// Worn edges: chipped back to lighter material, broken up by noise.
		float wv = smoothstep(0.16, 0.0, edge) * smoothstep(0.35, 0.65, nz1 * 0.6 + nz2 * 0.5) * wear * (1.0 - clean);
		c = mix(c, c * 1.9 + vec3(0.03), wv);
		bool vert = abs(n.y) < 0.5;
		if (vert) {
			// Grime collects at the foot of a wall.
			float foot = lpos.y + bh.y;
			c *= 1.0 - (1.0 - smoothstep(0.0, 1.4, foot)) * 0.45 * grime * (0.7 + 0.3 * nz2) * (1.0 - clean);
			// Rain streaks run down from the top edge.
			float head = bh.y - lpos.y;
			float streak = smoothstep(0.45, 0.8, vnoise(vec3((wpos.x + wpos.z) * 2.3, wpos.y * 0.12, 1.0)));
			c *= 1.0 - streak * (1.0 - smoothstep(0.0, 4.0, head)) * 0.4 * grime * (1.0 - clean);
		} else if (top) {
			// Dust and grit collect along the edges of roofs and ledges.
			c = mix(c, c * 0.7, (1.0 - smoothstep(0.0, 0.6, edge)) * 0.6 * grime * nz2 * (1.0 - clean));
		}
	}
	if (top) {
		c *= 1.0 + bz_look.y;
	}
	float hgt = 1.0;
	if (bz_paint.x > 0.0) {
		hgt = smoothstep(bz_paint.y, bz_paint.z, wpos.y);
		if (!top) {
			c *= mix(1.0 - bz_paint.x, 1.0 + bz_paint.x * 0.7, hgt);
		}
		if (bz_paint.w > 0.0 && bh.x > 0.0) {
			// contact shadow: the last metre of a wall above its foot, and a roof's rim next to a
			// parapet, go darker, so boxes sit in the world instead of on it
			if (abs(n.y) < 0.5) {
				c *= 1.0 - bz_paint.w * (1.0 - smoothstep(0.0, 1.2, lpos.y + bh.y));
			}
		}
	}
	// wet tops (rain): how wet here, darker concrete, and a rippled normal in the puddles
	float wetness = 0.0;
	vec3 wn = bn;
	bool open_sky = (bz_wet.x > 0.0 || bz_snow.x > 0.0) && bz_open(wpos);  // (nothing over it: cover.gdshaderinc)
	if (bz_wet.x > 0.0 && n.y > 0.7 && open_sky) {
		float pud = smoothstep(0.48, 0.72, vnoise(vec3(wpos.xz * 0.28, 11.0)) * 0.7 + vnoise(vec3(wpos.xz * 1.3, 5.0)) * 0.3);
		wetness = bz_wet.x * mix(0.55, 1.0, pud);
		c *= 1.0 - 0.38 * wetness;
		// puddles: flat (the texture's relief drowns) with rings from the drops
		vec2 cell = floor(wpos.xz * 2.0);
		vec2 fc = fract(wpos.xz * 2.0) - 0.5;
		float ph = fract(TIME * 0.9 + hash(vec3(cell, 3.0)));
		float ring = sin((length(fc) - ph * 0.5) * 60.0) * (1.0 - ph) * smoothstep(0.5, 0.2, length(fc));
		vec3 flat_n = normalize(vec3(fc.x * ring * 0.08, 1.0, fc.y * ring * 0.08));
		wn = normalize(mix(bn, flat_n, pud * bz_wet.x));
		NORMAL = normalize((VIEW_MATRIX * vec4(wn, 0.0)).xyz);
	}
	float snow_k = 0.0;  // (how much snow lies here: the lamps' light on it is toned down below)
	if (bz_snow.x > 0.0 && n.y > 0.55 && open_sky) {
		float drift = vnoise(vec3(wpos.xz * 0.33, 21.0)) * 0.6 + vnoise(vec3(wpos.xz * 1.9, 9.0)) * 0.4;
		float cover = smoothstep(0.55, 0.9, n.y) * smoothstep(0.62, 0.3, drift - bz_snow.x * 0.45) * clamp(bz_snow.x * 1.4, 0.0, 1.0);
		vec3 snowc = vec3(0.42, 0.45, 0.51) * (0.92 + 0.08 * vnoise(wpos * 7.0));  // (a grey-blue snow at night: 0.74..0.86 read as glare, owner 2026-11-30)
		c = mix(c, snowc, cover);
		snow_k = cover;
		wn = normalize(mix(wn, vec3(0.0, 1.0, 0.0), cover * 0.85));
		NORMAL = normalize((VIEW_MATRIX * vec4(wn, 0.0)).xyz);
	}
	dl_wet = wetness;
	dl_albedo = clamp(c, 0.0, 1.0);
	dl_fres = dl_fresnel_view(NORMAL);
	dl_up = dl_up_of(NORMAL, INV_VIEW_MATRIX);
	ALBEDO = vec3(1.0);
	ROUGHNESS = 1.0;
	EMISSION = dl_ambient_term(NORMAL, VIEW, dl_albedo, dl_fres, 0.0);
	if (sheen > 0.0) {
		// Wet-looking grazing concrete highlight (damp dusk stone sheen — no fake puddles or ripples).
		vec3 vw_s = normalize(CAMERA_POSITION_WORLD - wpos);
		float fr_s = pow(1.0 - clamp(dot(bn, vw_s), 0.0, 1.0), 3.2);
		float up_s = smoothstep(-0.2, 0.9, bn.y);
		vec3 sky_s = mix(dl_fog.rgb * 1.9, vec3(0.45, 0.65, 0.92), 0.45);
		EMISSION += sky_s * fr_s * sheen * (0.45 + 0.55 * up_s);
	}
	EMISSION += dl_albedo * self_glow;   // painted set-piece machinery reads even in shadow
	if (bz_lights_n.x > 0.0) {
		vec3 lamp = bz_lamps(wpos, bn);
		// On snow (owner 2026-11-30: "when a light is right above some snow it looks really blue"): snow is
		// twice concrete's brightness, so a lamp's pool on it came out at full strength in the lamp's own
		// colour (and saturated enough that the grade left it raw). Under snow the pool goes most of the way
		// to white and softer: a bright, faintly tinted pool, as lamplight on snow looks.
		float ll = dot(lamp, vec3(0.299, 0.587, 0.114));
		lamp = mix(lamp, vec3(ll), snow_k * 0.7) * (1.0 - snow_k * 0.35);
		EMISSION += dl_albedo * lamp;
	}
	if (bz_bounce.a > 0.0) {
		// the streets' glow from below: strongest on undersides, then low on the walls
		float under = clamp(-n.y, 0.0, 1.0);
		float low = 1.0 - hgt;
		EMISSION += dl_albedo * bz_bounce.rgb * bz_bounce.a * (under * 1.2 + (abs(n.y) < 0.5 ? low * 0.55 : 0.0));
	}
	if (wetness > 0.0) {
		// the reflection: the lit haze toward the horizon, darker overhead, by a fresnel that's
		// strong at the low angles you see a roof at while running
		vec3 vw = normalize(CAMERA_POSITION_WORLD - wpos);
		vec3 r = reflect(-vw, wn);
		float fr = 0.03 + 0.97 * pow(1.0 - clamp(dot(wn, vw), 0.0, 1.0), 5.0);
		vec3 haze = dl_fog.rgb * (1.75 + bz_wet.y);
		vec3 sky = mix(haze, haze * 0.18, smoothstep(0.02, 0.55, r.y));
		EMISSION += sky * fr * wetness * 1.4;
	}
#ifdef CITY_ABYSS
	vec4 fg = abyss_fog(CAMERA_POSITION_WORLD);
	EMISSION = mix(EMISSION, fg.rgb, fg.a);
#endif
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
	bz_base = EMISSION;
#endif
}

void light() {
	vec3 bz_d0 = DIFFUSE_LIGHT;
	float att = ATTENUATION;
	if (LIGHT_IS_DIRECTIONAL && dl_up > 0.5 && top_shadow_lift > 0.0) {
		// Keep sunlit running decks at exact shipped brightness (ATTENUATION == 1.0 -> unchanged),
		// while giving shadowed decks a readable floor so cast shadows never crush routes black.
		att = max(att, clamp(top_shadow_lift, 0.0, 0.45));
	}
#ifdef CITY_ABYSS
	float fa = abyss_fog(INV_VIEW_MATRIX[3].xyz).a;
	DIFFUSE_LIGHT += dl_light_term(NORMAL, LIGHT, VIEW, LIGHT_COLOR, att, dl_albedo, dl_fres, 0.0) * (1.0 - fa);
#else
	DIFFUSE_LIGHT += dl_light_term(NORMAL, LIGHT, VIEW, LIGHT_COLOR, att, dl_albedo, dl_fres, 0.0);
#endif
	if (dl_wet > 0.0) {
		// a wet glint: the moon or a lamp mirrored as a long streak running toward you (narrow
		// side to side, stretched in height), as lights smear on a wet street, plus a soft sheen
		vec3 nw = normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz);
		vec3 vw = normalize((INV_VIEW_MATRIX * vec4(VIEW, 0.0)).xyz);
		vec3 lw = normalize((INV_VIEW_MATRIX * vec4(LIGHT, 0.0)).xyz);
		vec3 r = reflect(-vw, nw);
		float az = 1.0 - dot(normalize(r.xz + vec2(1e-4)), normalize(lw.xz + vec2(1e-4)));
		float el = r.y - lw.y;
		float g = exp(-az / 0.0025) * exp(-el * el / 0.06) * 2.6 + pow(clamp(dot(r, lw), 0.0, 1.0), 16.0) * 0.18;
		DIFFUSE_LIGHT += LIGHT_COLOR / PI * ATTENUATION * g * dl_wet;
	}
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	if (LIGHT_IS_DIRECTIONAL && bz_moon_soft.z > 0.5) {
		DIFFUSE_LIGHT = bz_d0 + BZ_PASS_ADD(bz_base, max(DIFFUSE_LIGHT - bz_d0, vec3(0.0)));
	}
#endif
}
