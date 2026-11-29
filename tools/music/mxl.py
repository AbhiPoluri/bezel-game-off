"""Tiny MusicXML writer for Bezel's soundtrack generator.

Time is in ticks, 12 per quarter note (so straight 8ths = 6, 16ths = 3, 8th-triplets = 4,
16th-triplets = 2). Each beat must use either the straight grid (multiples of 3) or the
triplet grid (multiples of 2 that are not 3-aligned); notes that cross beats are tied.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from xml.sax.saxutils import escape

Q = 12  # ticks per quarter
BAR = 4 * Q

STEP = ["C", "C", "D", "E", "E", "F", "F", "G", "A", "A", "B", "B"]
ALTER = [0, 1, 0, -1, 0, 0, 1, 0, -1, 0, -1, 0]  # C C# D Eb E F F# G Ab A Bb B

TYPES = {  # ticks -> (type, dots, tuplet)
    48: ("whole", 0, False), 36: ("half", 1, False), 24: ("half", 0, False),
    18: ("quarter", 1, False), 12: ("quarter", 0, False), 9: ("eighth", 1, False),
    6: ("eighth", 0, False), 3: ("16th", 0, False),
    8: ("quarter", 0, True), 4: ("eighth", 0, True), 2: ("16th", 0, True),
}


@dataclass
class Note:
    t: int  # start tick
    d: int  # duration ticks
    p: list[int]  # MIDI pitches (drums: GM note numbers); empty = rest
    vel: int | None = None  # 0-127-ish -> note dynamics attribute
    art: str | None = None  # "accent" | "staccato" | "tenuto" | "marcato"


@dataclass
class Part:
    pid: str
    name: str
    sound: str  # MusicXML instrument-sound id
    program: int = 1
    clef: str = "G"  # G, F, perc
    drums: bool = False
    notes: list[Note] = field(default_factory=list)
    words: dict[int, str] = field(default_factory=dict)  # tick -> staff text
    dyn: dict[int, str] = field(default_factory=dict)  # tick -> "p", "mf", ...

    def add(self, t, d, p, vel=None, art=None):
        if isinstance(p, int):
            p = [p]
        self.notes.append(Note(t, d, list(p), vel, art))


DRUM_NAMES = {35: "Acoustic Bass Drum", 36: "Bass Drum", 37: "Side Stick", 38: "Snare",
              42: "Closed Hi-Hat", 44: "Pedal Hi-Hat", 46: "Open Hi-Hat", 49: "Crash Cymbal",
              51: "Ride Cymbal", 53: "Ride Bell", 59: "Ride Cymbal 2", 45: "Low Tom",
              47: "Mid Tom", 50: "High Tom", 41: "Low Floor Tom", 55: "Splash Cymbal",
              57: "Crash Cymbal 2"}
# Display positions on the 5-line perc staff (step, octave) -- cosmetic only.
DRUM_POS = {35: ("E", 4), 36: ("F", 4), 37: ("C", 5), 38: ("C", 5), 42: ("G", 5),
            44: ("D", 4), 46: ("G", 5), 49: ("A", 5), 51: ("F", 5), 53: ("F", 5),
            59: ("F", 5), 45: ("A", 4), 47: ("B", 4), 50: ("E", 5), 41: ("G", 4),
            55: ("A", 5), 57: ("A", 5)}


def _split(t: int, d: int):
    """Split [t, t+d) into notatable pieces aligned to beats/bars."""
    out = []
    end = t + d
    while t < end:
        beat_end = (t // Q + 1) * Q
        if t % Q == 0 and end - t >= Q:
            bar_end = (t // BAR + 1) * BAR
            span = min(end, bar_end) - t
            beats = span // Q
            # notatable runs from this beat
            pos = (t % BAR) // Q
            if beats >= 4 and pos == 0:
                n = 4
            elif beats >= 3 and pos in (0, 1):
                n = 3
            elif beats >= 2 and pos in (0, 1, 2):
                n = 2 if pos != 1 or beats < 3 else 2
            else:
                n = 1
            out.append((t, n * Q))
            t += n * Q
            continue
        piece = min(end, beat_end) - t
        if piece not in TYPES:
            # break into grid-friendly chunks
            for unit in (9, 8, 6, 4, 3, 2):
                if unit <= piece and (t % unit == 0 or unit in (9, 8)):
                    if (t + unit) <= beat_end:
                        piece = unit
                        break
            else:
                raise ValueError(f"cannot notate piece at {t} len {min(end, beat_end) - t}")
        out.append((t, piece))
        t += piece
    return out


def _pitch_xml(m: int) -> str:
    s, a = STEP[m % 12], ALTER[m % 12]
    o = m // 12 - 1
    alt = f"<alter>{a}</alter>" if a else ""
    return f"<pitch><step>{s}</step>{alt}<octave>{o}</octave></pitch>"


def _part_xml(part: Part, bars: int, tempo: float, swing: tuple[int, int] | None, key_fifths: int) -> str:
    # Build a per-tick event list of (start, dur, pitches, vel, art, tie_start, tie_stop)
    pieces = []
    for n in sorted(part.notes, key=lambda n: n.t):
        segs = _split(n.t, n.d)
        for i, (st, du) in enumerate(segs):
            pieces.append(dict(t=st, d=du, p=n.p, vel=n.vel, art=n.art if i == 0 else None,
                               tstart=i < len(segs) - 1, tstop=i > 0))
    pieces.sort(key=lambda x: x["t"])
    # fill rests
    full = []
    cur = 0
    for pc in pieces:
        if pc["t"] < cur:
            raise ValueError(f"{part.name}: overlapping notes at tick {pc['t']} (cur {cur})")
        if pc["t"] > cur:
            for st, du in _split(cur, pc["t"] - cur):
                full.append(dict(t=st, d=du, p=[], vel=None, art=None, tstart=False, tstop=False))
        full.append(pc)
        cur = pc["t"] + pc["d"]
    if cur < bars * BAR:
        for st, du in _split(cur, bars * BAR - cur):
            full.append(dict(t=st, d=du, p=[], vel=None, art=None, tstart=False, tstop=False))
    # mark tuplets per beat
    by_beat: dict[int, list] = {}
    for pc in full:
        if TYPES[pc["d"]][2]:
            by_beat.setdefault(pc["t"] // Q, []).append(pc)
    for grp in by_beat.values():
        grp[0]["tup_start"] = True
        grp[-1]["tup_stop"] = True

    out = [f'<part id="{part.pid}">']
    idx = 0
    for b in range(bars):
        out.append(f'<measure number="{b + 1}">')
        if b == 0:
            clef = {"G": "<sign>G</sign><line>2</line>", "F": "<sign>F</sign><line>4</line>",
                    "perc": "<sign>percussion</sign>"}[part.clef]
            out.append(f"<attributes><divisions>{Q}</divisions><key><fifths>{key_fifths}</fifths>"
                       f"<mode>minor</mode></key><time><beats>4</beats><beat-type>4</beat-type></time>"
                       f"<clef>{clef}</clef></attributes>")
            snd = f'<sound tempo="{tempo}">'
            if swing:
                snd += (f"<swing><first>{swing[0]}</first><second>{swing[1]}</second>"
                        f"<swing-type>eighth</swing-type></swing>")
            snd += "</sound>"
            out.append(f'<direction placement="above"><direction-type><metronome><beat-unit>quarter'
                       f'</beat-unit><per-minute>{tempo:g}</per-minute></metronome></direction-type>{snd}</direction>')
        bar_t0 = b * BAR
        # directions at ticks inside this bar
        for tk in sorted(set(part.words) | set(part.dyn)):
            if bar_t0 <= tk < bar_t0 + BAR:
                pass  # placed inline below
        pos = bar_t0
        while idx < len(full) and full[idx]["t"] < bar_t0 + BAR:
            pc = full[idx]
            for tk, txt in sorted(part.words.items()):
                if pos <= tk <= pc["t"] and tk >= bar_t0 and not pc.get("_w"):
                    pass
            # emit directions that start exactly at this piece
            for tk, dy in part.dyn.items():
                if tk == pc["t"]:
                    out.append(f'<direction placement="below"><direction-type><dynamics><{dy}/></dynamics>'
                               f'</direction-type></direction>')
            for tk, txt in part.words.items():
                if tk == pc["t"]:
                    out.append(f'<direction placement="above"><direction-type><words>{escape(txt)}</words>'
                               f'</direction-type></direction>')
            typ, dots, tup = TYPES[pc["d"]]
            chord = pc["p"] if pc["p"] else [None]
            for ci, m in enumerate(chord):
                attrs = f' dynamics="{pc["vel"] / 90 * 100:.0f}"' if pc["vel"] is not None and m is not None else ""
                x = [f"<note{attrs}>"]
                if ci > 0:
                    x.append("<chord/>")
                if m is None:
                    x.append("<rest/>")
                elif part.drums:
                    st, oc = DRUM_POS.get(m, ("C", 5))
                    x.append(f"<unpitched><display-step>{st}</display-step><display-octave>{oc}</display-octave></unpitched>")
                else:
                    x.append(_pitch_xml(m))
                x.append(f"<duration>{pc['d']}</duration>")
                if pc["tstop"] and m is not None:
                    x.append('<tie type="stop"/>')
                if pc["tstart"] and m is not None:
                    x.append('<tie type="start"/>')
                if part.drums and m is not None:
                    x.append(f'<instrument id="{part.pid}-I{m}"/>')
                x.append("<voice>1</voice>")
                x.append(f"<type>{typ}</type>" + "<dot/>" * dots)
                if tup:
                    # every note of a beat's triplet shares the eighth-triplet base (3:2 of eighths)
                    x.append("<time-modification><actual-notes>3</actual-notes><normal-notes>2</normal-notes>"
                             "<normal-type>eighth</normal-type></time-modification>")
                if part.drums and m is not None:
                    x.append("<notehead>x</notehead>" if m in (42, 44, 46, 49, 51, 53, 55, 57, 59) else "")
                nots = []
                if pc["tstop"] and m is not None:
                    nots.append('<tied type="stop"/>')
                if pc["tstart"] and m is not None:
                    nots.append('<tied type="start"/>')
                if ci == 0 and pc.get("tup_start"):
                    nots.append('<tuplet type="start" bracket="yes"/>')
                if ci == 0 and pc.get("tup_stop"):
                    nots.append('<tuplet type="stop"/>')
                if pc["art"] and m is not None and ci == 0:
                    tag = {"accent": "accent", "staccato": "staccato", "tenuto": "tenuto",
                           "marcato": "strong-accent"}[pc["art"]]
                    nots.append(f"<articulations><{tag}/></articulations>")
                if nots:
                    x.append("<notations>" + "".join(nots) + "</notations>")
                x.append("</note>")
                out.append("".join(x))
            pos = pc["t"] + pc["d"]
            idx += 1
        out.append("</measure>")
    out.append("</part>")
    return "\n".join(out)


# Part names MuseScore's MusicXML import turns into choir voices (instrumentId voice.*), whatever the
# instrument-sound says (2026-11-25: the drafts' "Bass" and "Alto" were sung by Muse Choir).
VOICE_NAMES = {"alto", "tenor", "soprano", "bass", "baritone", "mezzo-soprano", "contralto", "voice", "choir", "vocals"}


def write_score(path: str, title: str, parts: list[Part], bars: int, tempo: float,
                swing: tuple[int, int] | None = None, key_fifths: int = -3) -> None:
    for p in parts:
        if p.name.strip().lower() in VOICE_NAMES or "choir" in p.name.lower() or "voice" in p.name.lower():
            raise ValueError(f"part name {p.name!r} would import as a choir voice: name the instrument in full")
    pl = ["<part-list>"]
    for p in parts:
        pl.append(f'<score-part id="{p.pid}"><part-name>{escape(p.name)}</part-name>')
        if p.drums:
            # declare the whole kit: with one piece the importer picks a single-cymbal
            # instrument (e.g. ride-cymbal) that Muse Sounds has no match for
            used = sorted(set(DRUM_NAMES) | {m for n in p.notes for m in n.p})
            for m in used:
                pl.append(f'<score-instrument id="{p.pid}-I{m}"><instrument-name>{DRUM_NAMES.get(m, str(m))}'
                          f'</instrument-name><instrument-sound>{p.sound}</instrument-sound></score-instrument>')
            for m in used:
                pl.append(f'<midi-instrument id="{p.pid}-I{m}"><midi-channel>10</midi-channel>'
                          f'<midi-program>1</midi-program><midi-unpitched>{m + 1}</midi-unpitched></midi-instrument>')
        else:
            pl.append(f'<score-instrument id="{p.pid}-I1"><instrument-name>{escape(p.name)}</instrument-name>'
                      f'<instrument-sound>{p.sound}</instrument-sound></score-instrument>'
                      f'<midi-instrument id="{p.pid}-I1"><midi-program>{p.program}</midi-program></midi-instrument>')
        pl.append("</score-part>")
    pl.append("</part-list>")
    body = "\n".join(_part_xml(p, bars, tempo, swing, key_fifths) for p in parts)
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 '
           'Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd">\n<score-partwise version="4.0">'
           f"<work><work-title>{escape(title)}</work-title></work>"
           "<identification><creator type=\"composer\">Bezel (original)</creator></identification>\n"
           + "\n".join(pl) + "\n" + body + "\n</score-partwise>\n")
    with open(path, "w") as f:
        f.write(xml)
