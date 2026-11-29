"""A hand-made straight course with the moves the next district builder strings together, to check
the route bot can do each one and to measure what the envelope doesn't hold (climb exit speed,
where a run-off drop lands):

    run-up 90 m -> run-off drop 6 m -> jump gap 6 m -> climb face 3.5 m -> wall-run over a 13 m
    gap onto a Drift-only roof -> run-off drop 8 m onto a Rush-only roof -> goal

    python3 -I tools/procgen/moves_fixture.py
    SCORE_MAP=moves_fixture bash tests/run.sh score
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from map_kit import Map  # noqa: E402

W = 5.0
DEEP = -40.0
m = Map("moves_fixture", look="city", seed=1)
m.data["merge_solids"] = True
m.data["kill_y"] = DEEP - 5.0
WP = []


def roof(z0, z1, top, band=-1):
    """A building whose roof runs from z0 to z1 (z0 > z1, running toward -z)."""
    m.block((0, (top + DEEP) / 2, (z0 + z1) / 2), [W, top - DEEP, z0 - z1], band=band)


def walk(z0, z1, y, step=4.0, **f):
    z = z0
    while z > z1:
        WP.append([0.0, y, round(z, 2), dict(f)])
        z -= step


# A: run-up
roof(2, -90, 0.0)
walk(-2, -86, 0.0)
WP.append([0.0, 0.0, -89.0, {}])                       # run off the lip (no jump)
# B: 6 m lower, 3 m out
roof(-93, -125, -6.0)
walk(-108, -121, -6.0)
WP.append([0.0, -6.0, -123.0, {"jump": True}])          # jump gap 6 m
# C
roof(-131, -160, -6.0)
walk(-134, -154, -6.0)
WP.append([0.0, -6.0, -157.0, {}])
WP.append([0.0, -2.5, -161.5, {"climb": True}])         # climb the 3.5 m face of D
# D: 3.5 m up, its face is the wall you climb
roof(-160, -190, -2.5)
walk(-165, -186, -2.5)
WP.append([0.0, -2.5, -188.0, {"jump": True, "gear": 1}])   # wall-run lip
# The wall: right of the run, from the lip over the 13 m gap
off = W / 2 + 0.6
m.block((off, -2.5, -197.0), [0.6, 11.0, 18.0])
for z in (-191.0, -194.0, -197.0, -200.0):
    WP.append([W / 2 + 0.45, -1.7, z, {"gear": 1}])
# E: Drift-only landing
roof(-203, -216, -2.5, band=1)
WP.append([0.0, -2.5, -206.0, {"gear": 1}])
WP.append([0.0, -2.5, -210.0, {"gear": 1}])
WP.append([0.0, -2.5, -214.0, {"gear": 1}])
WP.append([0.0, -2.5, -217.0, {"gear": 1}])
# F: common, then run off onto a Rush-only roof 8 m down
roof(-216, -246, -2.5)
walk(-219, -232, -2.5)
walk(-232, -244, -2.5, gear=2)
WP.append([0.0, -2.5, -245.0, {"gear": 2}])
roof(-249, -272, -10.5, band=2)
walk(-262, -270, -10.5, gear=2)
# G: common to the goal
roof(-272, -300, -10.5)
walk(-274, -292, -10.5)
WP.append([0.0, -10.5, -295.0, {}])
m.spawn((0, 0.05, 0), yaw=0.0)
m.trigger("start", (0, 0, 0), (8, 4, 8), name="start")
m.trigger("goal", (0, -10.5, -296), (6, 4, 6), name="goal")   # pos is the box's base
m.data["atmos"] = {"ambient": 0.4, "moon": 0.75}
print("wrote", m.save())
(ROOT / "tests/moves_fixture_routes.json").write_text(json.dumps({"_meta": {"auto_up": True}, "r1": WP}))
