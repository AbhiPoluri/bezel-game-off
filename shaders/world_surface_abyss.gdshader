shader_type spatial;
render_mode ambient_light_disabled, specular_disabled, fog_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// world_surface with its own fog: haze above, a mist band at the fog floor, black below
// (city-first districts, map "concrete": {"abyss": ...}).
#define CITY_ABYSS
#include "res://shaders/world_surface.gdshaderinc"
