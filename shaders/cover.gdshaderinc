// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// What's open to the sky (scripts/world/cover_map.gd): the highest solid top over a spot, from a
// top-down map built when a city loads. -1e9 where nothing's over it, off the map, or with no map.
global uniform sampler2D bz_cover : filter_nearest, repeat_disable;
global uniform vec4 bz_cover_rect;  // x0, z0, 1 / width m, 1 / depth m (zero: no map)

float bz_cover_top(vec2 xz) {
	if (bz_cover_rect.z <= 0.0) {
		return -1e9;
	}
	vec2 uv = (xz - bz_cover_rect.xy) * bz_cover_rect.zw;
	if (uv.x < 0.0 || uv.y < 0.0 || uv.x >= 1.0 || uv.y >= 1.0) {
		return -1e9;
	}
	return textureLod(bz_cover, uv, 0.0).r;
}

// A surface at world point p is open to the sky (snow settles, rain wets) when it is the top there.
bool bz_open(vec3 p) {
	return p.y >= bz_cover_top(p.xz) - 0.35;
}
