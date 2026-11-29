shader_type canvas_item;
// Menu backdrop: the frozen frame behind, blurred, darkened and pulled towards grey, so the
// quiet white type reads (v2 pause / results mockups).
uniform sampler2D screen : hint_screen_texture, filter_linear_mipmap;
uniform float radius = 7.0;   // px at the 720 base
uniform float dim = 0.45;     // how much of the frame's brightness is kept
uniform float amount = 1.0;   // 0..1, for the open fade
uniform float desat = 0.35;   // pull towards grey
uniform float vignette = 0.0; // darken towards the edges (title)
uniform vec4 tint : source_color = vec4(0.02, 0.022, 0.03, 1.0);

void fragment() {
	vec3 c;
	if (radius <= 0.0) {
		// (the bezel's glass: the world sharp, only greyed and dimmed; scripts/ui/bezel_fx.gd)
		c = textureLod(screen, SCREEN_UV, 0.0).rgb;
	} else {
		vec2 px = SCREEN_PIXEL_SIZE * radius * amount;
		vec3 acc = vec3(0.0);
		float w = 0.0;
		for (int y = -3; y <= 3; y++) {
			for (int x = -3; x <= 3; x++) {
				float k = exp(-float(x * x + y * y) / 8.0);
				acc += textureLod(screen, SCREEN_UV + vec2(float(x), float(y)) * px, 2.0 * amount).rgb * k;
				w += k;
			}
		}
		c = acc / w;
	}
	float l = dot(c, vec3(0.299, 0.587, 0.114));
	c = mix(c, vec3(l), desat * amount);
	c = mix(c, c * dim + tint.rgb * (1.0 - dim), amount);
	float e = smoothstep(0.25, 0.85, length((SCREEN_UV - 0.5) * vec2(1.4, 1.0)));
	c *= 1.0 - vignette * e * amount;
	COLOR = vec4(c, 1.0);
}
