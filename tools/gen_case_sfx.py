#!/usr/bin/env python3
"""Case-opening sounds for the Locker (owner 2026-11-24: "add sound effects for the case"),
synthesised here so there are no licensing questions. Funky / cyberpunk synth, no bells (owner's
soundtrack taste). Writes assets/audio/case_*.wav:
  case_tick     a card passing the line (short, plasticky; pitched per tick in the game)
  case_open     the latch and an airy rush as the reel starts
  case_still / case_drift / case_rush / case_redline   the reveal, bigger the rarer
  python3 -I tools/gen_case_sfx.py"""
import math, random, struct, wave
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "assets" / "audio"
SR = 44100
random.seed(24)
TAU = 2 * math.pi


def write(name, s, gain=0.9):
	peak = max(1e-9, max(abs(x) for x in s))
	with wave.open(str(OUT / name), "w") as w:
		w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
		w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, x / peak * gain)) * 32767)) for x in s))


def adsr(t, a, d, s, r, length):
	if t < a:
		return t / a
	if t < a + d:
		return 1 - (1 - s) * (t - a) / d
	if t < length:
		return s
	return max(0.0, s * (1 - (t - length) / r))


def saw(ph):
	return 2 * (ph - math.floor(ph + 0.5))


def stab(freqs, dur, cut0, cut1, detune=0.006, a=0.004, d=0.12, s=0.55, r=0.25, wob=0.0):
	"""A filtered detuned-saw chord stab: the filter opens to cut0 and closes toward cut1."""
	n = int(SR * (dur + r))
	out = [0.0] * n
	phs = [[random.random() for _ in range(3)] for _ in freqs]
	y1 = y2 = 0.0
	for i in range(n):
		t = i / SR
		v = 0.0
		for k, f in enumerate(freqs):
			for j, dt in enumerate((-detune, 0.0, detune)):
				ff = f * (1 + dt) * (1 + wob * math.sin(TAU * 5.5 * t))
				phs[k][j] += ff / SR
				v += saw(phs[k][j]) / 3
		v /= len(freqs)
		cut = cut1 + (cut0 - cut1) * math.exp(-t * 7)
		g = 1 - math.exp(-TAU * cut / SR)
		y1 += g * (v - y1)
		y2 += g * (y1 - y2)  # (two poles: 12 dB/oct)
		out[i] = y2 * adsr(t, a, d, s, r, dur)
	return out


def mix(dst, src, at=0.0, g=1.0):
	o = int(at * SR)
	need = o + len(src)
	if need > len(dst):
		dst.extend([0.0] * (need - len(dst)))
	for i, x in enumerate(src):
		dst[o + i] += x * g
	return dst


def noise_sweep(dur, f0, f1, a=0.02, rel=0.12):
	n = int(SR * dur)
	out = []
	y1 = y2 = 0.0
	for i in range(n):
		t = i / SR
		f = f0 * (f1 / f0) ** (t / dur)
		g = 1 - math.exp(-TAU * f / SR)
		y1 += g * (random.uniform(-1, 1) - y1)
		y2 += g * (y1 - y2)
		e = min(1, t / a) * (1 if t < dur - rel else max(0, (dur - t) / rel))
		out.append((y1 - y2) * e)  # (band-ish: the difference of the poles)
	return out


def sub_drop(dur, f0, f1):
	out = []
	ph = 0.0
	for i in range(int(SR * dur)):
		t = i / SR
		f = f0 * (f1 / f0) ** (t / dur)
		ph += f / SR
		out.append(math.sin(TAU * ph) * math.exp(-t * 4.0) * min(1, t / 0.004))
	return out


def hz(semi):  # semitones from A4
	return 440.0 * 2 ** (semi / 12)


# tick: a short plasticky click with a little body (pitched per card in the game)
tick = []
for i in range(int(SR * 0.045)):
	t = i / SR
	body = math.sin(TAU * 1900 * t) * math.exp(-t * 160)
	snap = random.uniform(-1, 1) * math.exp(-t * 900)
	tick.append(body * 0.8 + snap * 0.5)
write("case_tick.wav", tick, 0.8)

# open: a latch clack, then an airy rush that rises into the spin
op = []
mix(op, [random.uniform(-1, 1) * math.exp(-i / SR * 260) for i in range(int(SR * 0.04))])
mix(op, [math.sin(TAU * 220 * i / SR) * math.exp(-i / SR * 40) for i in range(int(SR * 0.08))], 0.0, 0.7)
mix(op, noise_sweep(0.55, 400, 5200, a=0.05, rel=0.25), 0.03, 1.4)
write("case_open.wav", op, 0.75)

# reveals: minor-ish cyberpunk chords, brighter and fuller up the tiers
C4 = -9
still = stab([hz(C4 + 12), hz(C4 + 19)], 0.18, 2200, 600, d=0.08, s=0.4, r=0.2)
write("case_still.wav", still, 0.7)

drift = []
mix(drift, stab([hz(C4 + 12), hz(C4 + 15), hz(C4 + 19)], 0.12, 2600, 700, r=0.12))
mix(drift, stab([hz(C4 + 14), hz(C4 + 17), hz(C4 + 21)], 0.22, 3200, 800, r=0.3), 0.13)
write("case_drift.wav", drift, 0.75)

rush = []
mix(rush, sub_drop(0.35, 110, 55), 0.0, 0.6)
for k, (semis, at) in enumerate([((12, 15, 19), 0.0), ((14, 17, 21), 0.1), ((15, 19, 22), 0.2), ((19, 22, 26), 0.3)]):
	mix(rush, stab([hz(C4 + s) for s in semis], 0.1 if k < 3 else 0.4, 3000 + k * 600, 900, r=0.12 if k < 3 else 0.45), at)
write("case_rush.wav", rush, 0.8)

red = []
mix(red, noise_sweep(0.5, 300, 7000, a=0.3, rel=0.05), 0.0, 1.2)  # the build-up
mix(red, sub_drop(0.9, 120, 40), 0.5, 1.0)  # the hit
mix(red, stab([hz(C4), hz(C4 + 7), hz(C4 + 12), hz(C4 + 15), hz(C4 + 19)], 0.9, 4800, 900, detune=0.009, r=0.9, wob=0.004), 0.5, 1.3)
for k, s in enumerate([24, 27, 31, 34, 36]):  # a quick run up on top
	mix(red, stab([hz(C4 + s)], 0.06, 6000, 2000, r=0.08), 0.55 + k * 0.07, 0.5)
write("case_redline.wav", red, 0.85)
print("wrote", sorted(p.name for p in OUT.glob("case_*.wav")))
