shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, shadows_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Rain streaks (scripts/world/weather.gd); the body's in weather_drop.gdshaderinc.
#define FALL_ALIGNED
#include "res://shaders/weather_drop.gdshaderinc"
