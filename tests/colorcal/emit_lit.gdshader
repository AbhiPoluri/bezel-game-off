shader_type spatial;
render_mode ambient_light_disabled, specular_disabled;
uniform float e = 0.25;
uniform float alb = 1.0;
void fragment() { ALBEDO = vec3(alb); EMISSION = vec3(e); }
void light() { DIFFUSE_LIGHT += LIGHT_COLOR / PI * 0.5; }
