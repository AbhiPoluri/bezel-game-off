"""Read the playtest feedback (server/playtest): prints every form, newest first.

    python3 -I tools/playtest_feedback.py [--json]

The key is in ~/.bezel-playtest-key (made at deploy; also the project's FEEDBACK_KEY env var).
"""
import json
import pathlib
import sys
import subprocess

URL = "https://bezel-playtest.vercel.app/api/feedback?key="


def main():
    key = (pathlib.Path.home() / ".bezel-playtest-key").read_text().strip()
    # (curl, not urllib: this Mac's python.org Python has no CA bundle)
    out = json.loads(subprocess.run(["curl", "-sf", URL + key], capture_output=True, check=True, text=True).stdout)
    if "--json" in sys.argv:
        print(json.dumps(out, indent=2))
        return
    print(f"{out['count']} responses\n")
    for e in out["entries"]:
        print("—", e.pop("at"), "·", e.pop("name", "") or "anonymous")
        dev = e.pop("device", "")
        for k, v in e.items():
            if v:
                print(f"  {k}: {v}")
        print(f"  device: {dev}\n")


if __name__ == "__main__":
    main()
