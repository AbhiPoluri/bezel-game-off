shader_type spatial;
render_mode ambient_light_disabled, specular_disabled;
uniform float v = 0.5;
void fragment() { ALBEDO = vec3(0.0); EMISSION = vec3(v); }
