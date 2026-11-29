shader_type canvas_item;
// Retro filters (owner 2026-11-21: "experiment with different retro filters like a ps2 filter"):
// one full-screen pass over the world, the hands and the HUD; the menus draw above it, clean.
// Settings -> Video -> Filter, or F8 in a run to cycle. Post only: no vertex wobble or affine
// textures (those would need the materials), just the screen of each era.
//   1 PS2      ~448 lines, soft bilinear, 16-bit colour with fine dither, interlaced fields, glow
//   2 PS1      240 lines, hard pixels, 15-bit colour with a coarse 4x4 dither
//   3 VHS      smeared chroma, line wobble, a tracking band, grain, lifted blacks
//   4 CRT      curved glass, scanlines, an RGB aperture mask, glow
//   5 Pocket   144 lines, four shades of the Still band's teal

uniform sampler2D near_tex : hint_screen_texture, filter_nearest;
uniform sampler2D lin_tex : hint_screen_texture, filter_linear_mipmap;
uniform int mode = 0;

float h2(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }

float bayer4(vec2 p) {
	ivec2 i = ivec2(mod(p, 4.0));
	int idx = i.x + i.y * 4;
	int m[16] = int[](0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5);
	return (float(m[idx]) + 0.5) / 16.0 - 0.5;
}

vec3 quant(vec3 c, float levels, float dith) {
	return floor(c * levels + dith + 0.5) / levels;
}

void fragment() {
	vec2 uv = SCREEN_UV;
	vec2 res = 1.0 / SCREEN_PIXEL_SIZE;
	float aspect = res.x / res.y;
	vec3 c;
	if (mode == 1) {
		// PS2: a 448-line frame, bilinear up-scaled and a touch soft.
		vec2 lo = vec2(448.0 * aspect, 448.0);
		vec2 q = (floor(uv * lo) + 0.5) / lo;
		c = texture(lin_tex, q).rgb * 0.6;
		c += texture(lin_tex, q + vec2(0.5, 0.0) / lo).rgb * 0.2;
		c += texture(lin_tex, q + vec2(0.0, 0.5) / lo).rgb * 0.2;
		vec3 glow = textureLod(lin_tex, uv, 3.0).rgb;
		c += max(glow - 0.55, 0.0) * 0.45;
		c = mix(vec3(dot(c, vec3(0.299, 0.587, 0.114))), c, 1.12);
		c = quant(c, 31.0, bayer4(floor(uv * lo)) * 0.6);
		float field = mod(floor(uv.y * lo.y) + floor(TIME * 60.0), 2.0);
		c *= 1.0 - field * 0.07;
	} else if (mode == 2) {
		// PS1: 240 lines, nearest, 15-bit with a strong dither.
		vec2 lo = vec2(floor(240.0 * aspect), 240.0);
		vec2 q = (floor(uv * lo) + 0.5) / lo;
		c = texture(near_tex, q).rgb;
		c = quant(c, 31.0, bayer4(floor(uv * lo)) * 1.4);
	} else if (mode == 3) {
		// VHS: luma a bit soft, chroma smeared sideways and shifted, lines wobble, a tracking band.
		float wob = sin(uv.y * 180.0 + TIME * 3.0) * 0.0007 + (h2(vec2(floor(uv.y * 240.0), floor(TIME * 24.0))) - 0.5) * 0.0012;
		float band = smoothstep(0.03, 0.0, abs(fract(uv.y - TIME * 0.07) - 0.85));
		wob += band * (h2(vec2(floor(uv.y * 120.0), TIME)) - 0.5) * 0.02;
		vec2 p = uv + vec2(wob, 0.0);
		vec3 l = texture(lin_tex, p).rgb * 0.5 + texture(lin_tex, p + vec2(SCREEN_PIXEL_SIZE.x * 1.5, 0.0)).rgb * 0.5;
		float y = dot(l, vec3(0.299, 0.587, 0.114));
		vec3 ch = vec3(0.0);
		for (int i = 0; i < 6; i++) {
			ch += texture(lin_tex, p + vec2(SCREEN_PIXEL_SIZE.x * (float(i) * 3.0 + 2.0), 0.0)).rgb;
		}
		ch /= 6.0;
		float cy = dot(ch, vec3(0.299, 0.587, 0.114));
		c = y + (ch - cy) * 0.85;
		c = mix(vec3(0.06, 0.05, 0.07), vec3(1.0, 0.97, 0.94), c);
		c += (h2(uv * res + TIME * 91.0) - 0.5) * 0.06;
		c += band * 0.12;
	} else if (mode == 4) {
		// CRT: barrel-curved glass, scanlines, an aperture mask, a soft glow and vignette.
		vec2 cc = uv * 2.0 - 1.0;
		cc *= 1.0 + vec2(0.035, 0.05) * dot(cc, cc) * vec2(aspect * 0.6, 1.0);
		vec2 p = cc * 0.5 + 0.5;
		float inside = step(0.0, p.x) * step(p.x, 1.0) * step(0.0, p.y) * step(p.y, 1.0);
		p = clamp(p, 0.0, 1.0);
		c = texture(lin_tex, p).rgb;
		c += textureLod(lin_tex, p, 2.5).rgb * 0.18;
		float lines = 360.0;
		float s = 0.5 + 0.5 * cos(p.y * lines * 6.28318);
		c *= mix(1.0, 0.68, s);
		float col = mod(floor(uv.x * res.x), 3.0);
		vec3 mask = col < 1.0 ? vec3(1.0, 0.78, 0.78) : (col < 2.0 ? vec3(0.78, 1.0, 0.78) : vec3(0.78, 0.78, 1.0));
		c *= mask * 1.22;
		float v = smoothstep(1.25, 0.55, length(cc * vec2(0.85, 1.0)));
		c *= v * inside;
	} else if (mode == 5) {
		// Pocket: 144 lines, four shades of teal.
		vec2 lo = vec2(floor(144.0 * aspect), 144.0);
		vec2 q = (floor(uv * lo) + 0.5) / lo;
		float y = dot(texture(near_tex, q).rgb, vec3(0.299, 0.587, 0.114));
		y = pow(clamp(y * 1.15, 0.0, 1.0), 0.8) + bayer4(floor(uv * lo)) * 0.18;
		float k = clamp(floor(y * 4.0), 0.0, 3.0);
		vec3 pal[4] = vec3[](vec3(0.04, 0.09, 0.10), vec3(0.16, 0.36, 0.37), vec3(0.39, 0.70, 0.68), vec3(0.78, 0.96, 0.92));
		c = pal[int(k)];
	} else {
		c = texture(lin_tex, uv).rgb;
	}
	COLOR = vec4(clamp(c, 0.0, 1.0), 1.0);
}
