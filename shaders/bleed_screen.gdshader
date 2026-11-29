shader_type canvas_item;
// Bleed: the watch is past (or near the top of) its band, and the next one bleeds through as
// glitch at the screen edges: torn rows, displaced blocks, a chromatic split, flickering
// scanlines and digital snow in the next band's colour. The centre (where you look) stays clean.
// A short pulse on every shift. Shifting stays manual (rule A): the bleed is the prompt.
// Owner, 2026-11-14: the colour-burn hatch was too much -> back to the glitch; edges only.
// Owner, 2026-11-21: "add the glitchy filter back to the vignette": the glitch had faded to a
// faint split; blocks, snow and line flicker are back. Then "too aggressive": all of it
// toned down (fewer, smaller blocks, little snow, light lines, a wider clean centre).

uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;
uniform float bleed = 0.0;
uniform float pulse = 0.0;
uniform vec4 tint : source_color = vec4(1.0, 0.7, 0.3, 1.0);
uniform float wash = 0.14;        // the next band's tint at the edges at full bleed
uniform float edge_start = 0.30;  // distance from centre where the glitch begins (0.5 = mid-edge)
uniform float edge_full = 0.66;   // and where it's at full strength

float h1(float n) { return fract(sin(n) * 43758.5453); }
float h2(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }

void fragment() {
	vec2 c0 = SCREEN_UV - 0.5;
	float edge = smoothstep(edge_start, edge_full, length(c0 * vec2(1.0, 0.8)));
	float g = clamp(bleed + pulse * 0.6, 0.0, 1.0) * edge;   // glitch strength here
	vec2 uv = SCREEN_UV;
	float t = floor(TIME * 14.0);
	// Torn rows: a few rows slide sideways.
	float row = floor(uv.y * 54.0);
	float tear = step(1.0 - (0.04 + bleed * 0.18), h1(row * 7.13 + t * 3.7));
	uv.x += tear * g * 0.03 * (h1(row + t) - 0.5);
	// Displaced blocks: coarse cells jump to a nearby patch of the frame.
	vec2 cell = floor(SCREEN_UV * vec2(14.0, 9.0));
	float blk = step(1.0 - g * 0.12, h2(cell + t * 0.37));
	uv += blk * (vec2(h2(cell * 1.7 + t), h2(cell * 2.3 - t)) - 0.5) * vec2(0.03, 0.01) * g;
	// Chromatic split, wider on torn rows and blocks.
	vec2 d = uv - 0.5;
	float ca = (0.004 + bleed * 0.011 + pulse * 0.014) * edge * (1.0 + 0.5 * (tear + blk));
	vec3 c;
	c.r = texture(screen_tex, uv + d * ca + vec2(ca * 0.25, 0.0)).r;
	c.g = texture(screen_tex, uv).g;
	c.b = texture(screen_tex, uv - d * ca - vec2(ca * 0.25, 0.0)).b;
	// Flickering scanlines and digital snow in the next band's colour.
	float line = 0.5 + 0.5 * sin(SCREEN_UV.y / SCREEN_PIXEL_SIZE.y * 1.6 + TIME * 40.0);
	c *= 1.0 - g * 0.08 * line;
	float snow = step(1.0 - g * 0.012, h2(floor(SCREEN_UV / SCREEN_PIXEL_SIZE / 3.0) + t * 1.31));
	c = mix(c, tint.rgb, snow * 0.5);
	c = mix(c, tint.rgb, (blk * 0.12 + wash * bleed + pulse * 0.15) * edge);
	c += tint.rgb * pulse * 0.04 * edge;
	COLOR = vec4(c, 1.0);
}
