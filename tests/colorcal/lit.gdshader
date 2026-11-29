shader_type spatial;
render_mode ambient_light_disabled, specular_disabled;
void fragment() { ALBEDO = vec3(1.0); }
void light() { DIFFUSE_LIGHT += LIGHT_COLOR / PI * 0.5; }
