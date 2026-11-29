shader_type spatial;
render_mode unshaded, cull_back;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// A train's window band, lit from inside (owner: "the trains are a weak spot"; they were black
// slabs with blown-out strips). Dim cold cabin light behind mullions; some windows dead, some
// flickering, set per car so every car differs. A dead city's empty trains.

uniform vec4 cabin : source_color = vec4(0.42, 0.52, 0.58, 1.0);
uniform float windows = 9.0;  // across the band
uniform float seed = 0.0;
uniform float glow = 1.0;

float h(float n) { return fract(sin(n * 91.345 + seed * 17.13) * 43758.5453); }

void fragment() {
	float u = UV.x * windows;
	float w = floor(u);
	float f = fract(u);
	float mullion = step(0.08, f) * step(f, 0.92) * step(0.12, UV.y) * step(UV.y, 0.88);
	float r = h(w);
	float lit = r < 0.22 ? 0.0 : 1.0;                       // dead windows
	if (r > 0.86) {
		lit *= 0.35 + 0.65 * step(0.5, fract(TIME * (3.0 + r * 9.0) + r * 7.0));  // a failing tube
	}
	float grad = 0.75 + 0.25 * (1.0 - abs(UV.y - 0.45) * 2.0);  // brighter at the middle of the pane
	vec3 c = mix(vec3(0.015, 0.018, 0.022), BZ_IN4(cabin).rgb * grad * glow, lit * mullion);
	ALBEDO = c;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
