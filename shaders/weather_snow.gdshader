shader_type spatial;
#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled;
#else
render_mode unshaded, blend_premul_alpha, depth_draw_never, cull_disabled, shadows_disabled;  // (bz_color BZ_MIX_FIX)
#endif
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Snowflakes (scripts/world/weather.gd); the body's in weather_drop.gdshaderinc.
#include "res://shaders/weather_drop.gdshaderinc"
