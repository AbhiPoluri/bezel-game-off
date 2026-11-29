shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, shadows_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Dust in the light (scripts/world/ambience.gd): fine grit hanging in the air round the runner.
// Each mote is a tiny billboard that stretches along the way it slides past the camera, so at
// speed the air streaks; standing still it just glints. Fades in close to the eye and far off.

uniform vec4 tint : source_color = vec4(1.0, 0.78, 0.5, 1.0);
uniform vec3 cam_vel = vec3(0.0);   // the camera's velocity in the world (m/s)
uniform float size = 0.034;
uniform float streak = 0.016;       // streak length per m/s of relative speed
uniform float streak_max = 0.55;
uniform float energy = 0.8;
uniform float far_fade = 16.0;

varying float v_a;

float h1(float n) { return fract(sin(n * 12.9898) * 43758.5453); }

void vertex() {
	vec3 c = (MODELVIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 vel = (VIEW_MATRIX * vec4(-cam_vel, 0.0)).xyz;   // how the mote moves past the eye
	vec3 n = normalize(c);
	vec3 s = vel - dot(vel, n) * n;                        // its motion across the view
	float L = clamp(length(s) * streak, 0.0, streak_max);
	vec3 along = length(s) > 0.05 ? normalize(s) : vec3(0.0, 1.0, 0.0);
	vec3 across = normalize(cross(along, n));
	vec3 p = c + across * VERTEX.x * size + along * VERTEX.y * (size + L);
	POSITION = PROJECTION_MATRIX * vec4(p, 1.0);
	float id = float(INSTANCE_ID);
	float tw = 0.55 + 0.45 * sin(TIME * (1.3 + 2.0 * h1(id)) + h1(id + 3.1) * 6.28);
	float d = -c.z;
	v_a = tw * smoothstep(0.35, 1.4, d) * (1.0 - smoothstep(far_fade * 0.7, far_fade, d)) / (1.0 + L / size * 0.25);
}

void fragment() {
	vec2 q = UV * 2.0 - 1.0;
	float r = 1.0 - smoothstep(0.2, 1.0, length(q));
	ALBEDO = BZ_IN4(tint).rgb * energy;
	ALPHA = r * v_a * BZ_IN4(tint).a;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
