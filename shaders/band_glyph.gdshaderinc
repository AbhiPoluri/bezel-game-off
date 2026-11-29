// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Band symbols (owner's pick, set B, 2026-11-14): Still a dot, Drift a triangle, Rush a double
// chevron, Redline a cross. p is in glyph space, about -0.5..0.5. Returns 0/1 coverage.
float band_glyph(vec2 p, int id) {
	if (id == 0) {
		return step(length(p), 0.42);
	} else if (id == 1) {
		float inside = step(-0.4, p.y) * step(p.y, 0.5) * step(abs(p.x), (0.5 - p.y) * 0.56);
		return inside;
	} else if (id == 2) {
		float c1 = step(abs(p.y - (0.32 - abs(p.x) * 0.8)), 0.09);
		float c2 = step(abs(p.y - (-0.06 - abs(p.x) * 0.8)), 0.09);
		return max(c1, c2) * step(abs(p.x), 0.48);
	}
	float x = step(abs(abs(p.x) - abs(p.y)), 0.12);
	return x * step(max(abs(p.x), abs(p.y)), 0.44);
}

// Tiled across a surface: one glyph per cell (metres), glyph `size` metres across.
float band_glyph_tiled(vec2 surf, float cell, float size, int id) {
	vec2 c = fract(surf / cell) - 0.5;
	return band_glyph(c * cell / size, id);
}
