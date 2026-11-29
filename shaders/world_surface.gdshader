shader_type spatial;
render_mode ambient_light_disabled, specular_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Textured world surfaces: the body is in world_surface.gdshaderinc (shared with the city's abyss
// variant, world_surface_abyss.gdshader).
#include "res://shaders/world_surface.gdshaderinc"
