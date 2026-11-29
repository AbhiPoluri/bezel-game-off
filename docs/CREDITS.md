# Bezel: credits

## Fonts (SIL Open Font License 1.1)

- Inter, by Rasmus Andersson
- Martian Mono, by Evil Martians
- Doto, by Óliver Lalan

Licences are in assets/fonts/*/OFL.txt.

## Sound effects (CC0, public domain)

All edited for the game: trimmed, filtered, level-matched, and looped where needed.

| In game | Source | Author |
|---|---|---|
| step_1..3.wav (footsteps: takes 1, 2, 6, trimmed to 130 ms) | "Footsteps", opengameart.org/content/footsteps-0 | gboxmikefozzy |
| land.wav | "Jump Landing Sound", opengameart.org/content/jump-landing-sound | qubodup |
| wind.wav | "wind whoosh loop", opengameart.org/content/wind-whoosh-loop | sketchman3 |
| siren.wav | "Sirens and Alarm Noise", opengameart.org/content/sirens-and-alarm-noise | aquinn |
| slide.wav (thrusterFire, low-passed), drone.wav (spaceEngineLow), shift.wav (forceField) | "Sci-fi Sounds", opengameart.org/content/sci-fi-sounds | Kenney (kenney.nl) |
| click.wav (bezel turn: wind take B, slowed to 75%, rebuilt as a 7-tooth turn, pitched to 65%, played at 2×), ui_tick.wav (one tooth of the same) | "Clock Wind Sounds", opengameart.org/content/clock-wind-sounds | bmaczero |
| jam.wav (error), ui_open.wav (open), ui_confirm.wav (confirmation) | "Interface Sounds", opengameart.org/content/interface-sounds | Kenney (kenney.nl) |


| Textures | Source | Author |
|---|---|---|
| Tiles010 (route 2 station and tunnel walls, darkened) | ambientcg.com/view?id=Tiles010 | ambientCG (CC0) |

train_rumble.wav and train_horn.wav are synthesized for the game (numpy; no source recordings).

CC0 asks for no attribution; this list is a courtesy, and so the sources can be found again.

## Music (original compositions)

Written for Bezel and generated as notation by tools/music (Python writing MusicXML), then
rendered with Muse Sounds instruments (Muse Hub packs) through the MuseScore 4 command line.
No quoted tunes, no loops or samples from elsewhere, and no AI music services.

| In game | Piece | Instruments (Muse Sounds) |
|---|---|---|
| assets/music/menu_night_shift.ogg | "Night Shift", menu ballad, C minor, 75 bpm, 24 bars | Tenor Saxophone (Woodwinds), Piano (Keys), Contrabasses pizz. (Strings), drum kit (Percussion) |
| assets/music/run_still/drift/rush/redline.ogg | "Rooftop Changes", run cue, C minor, 175 bpm, 32-bar AABA, four gear stems | Electric Bass (Guitars Vol 1), drum kit (Percussion), Piano (Keys), muted Trumpet (Brass), Tenor Saxophone (Woodwinds) |
| assets/music/concrete/menu_low_rent.ogg | "Low Rent", concrete-city menu theme (cyber-funk), D dorian, 84 bpm, 16 bars | Wurlitzer (Keys), Electric Bass (Guitars Vol 1), drum kit (Percussion); synthesized neon pad, saw lead with echoes, hats, rain hiss |
| assets/music/concrete/run_still/drift/rush/redline.ogg | "Live Wire", concrete-city run cue (cyber-funk), D dorian, 126 bpm, 32 bars, four gear stems | Electric Bass (Guitars Vol 1), Wurlitzer (Keys), drum kit (Percussion); synthesized kick, hats, clap, sidechained saw pad, 16th arp, saw-brass stabs, saw lead hook, noise risers |

The bebop set plays in the noir art maps; the concrete set everywhere else (Settings → Sound →
Soundtrack can pin either). The concrete set's synthesized layers are made in numpy/scipy by
tools/music/synth.py (additive saws and squares, filtered noise, a synthetic room impulse response):
no samples or recordings from anywhere. Build: `python3 -I tools/music/build_concrete.py`.

