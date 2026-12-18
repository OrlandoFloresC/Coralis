"""Build the sounds of the track's instruments (organ, strings, flute, brass, woodwinds, harp, timpani) for Coralis' player.

The recordings are CC0 (public domain): «VCSL» (pipe organ) and «VSCO 2 Community Edition» (strings,
flute), by Versilian Studios — https://github.com/sgossner/VCSL, https://github.com/sgossner/VSCO-2-CE; the guitar
(«Spanish classical guitar», CC0) from FreePats — https://freepats.zenvoid.org/Guitar/acoustic-guitar.html.
Each one is measured (its real note, where it starts, its steady part), cut to a few seconds, made mono
and encoded as mp3; the player stretches long notes by playing the steady part again with crossfades.

    python tools/instrumentos.py <folder with raw/<instrument>/*.wav> [names…]
writes src/omr_coral/gui/instruments/<name>.js. Needs ffmpeg. Then raise SOUNDS_V in gui/index.html: the
window keeps the old files in its cache otherwise.
"""
import base64, json, math, re, subprocess, sys
from pathlib import Path

import numpy as np

RATE = 32000
HERE = Path(__file__).resolve().parents[1]
OUT = HERE / "src/omr_coral/gui/instruments"

# instrument → (folders, seconds kept, attack seconds before the steady part, mp3 kbps, lowest/highest midi kept)
SPEC = {
    "organ":   (["organ"], 4.0, 0.35, 80, 33, 90),
    "pedal":   (["pedal"], 4.0, 0.45, 80, 24, 52),
    "strings": (["cello", "viola", "violin"], 4.5, 0.9, 80, 33, 91),
    "flute":   (["flute"], 4.0, 0.5, 80, 58, 98),
    "trumpet": (["trumpet"], 4.0, 0.3, 80, 52, 84),
    "horn":    (["horn"], 4.0, 0.35, 80, 38, 79),
    "trombone": (["trombone"], 4.0, 0.3, 80, 36, 72),
    "tuba":    (["tuba"], 4.0, 0.35, 80, 24, 58),
    "oboe":    (["oboe"], 4.0, 0.3, 80, 56, 93),
    "clarinet": (["clarinet"], 4.0, 0.3, 80, 48, 94),
    "bassoon": (["bassoon"], 4.0, 0.3, 80, 32, 75),
    "harp":    (["harp"], 4.0, 0.15, 80, 26, 104),
    "timpani": (["timpani"], 3.5, 0.15, 80, 36, 60),
    "guitar":  (["guitar"], 3.5, 0.12, 80, 36, 88),
}
# plucked or struck: the sound dies away by itself (no even loudness, the player does not loop it)
PLUCKED = {"harp", "timpani", "guitar"}
# a section only in its own register (the violas would cover the violins' notes otherwise)
REGISTER = {"cello": (33, 57), "viola": (55, 66), "violin": (67, 91)}
CREDIT = {
    "organ": "Órgano de tubos: «VCSL» de Versilian Studios (dominio público, CC0).",
    "pedal": "Pedal del órgano: «VCSL» de Versilian Studios (dominio público, CC0).",
    "strings": "Cuerdas: «VSCO 2 Community Edition» de Versilian Studios (dominio público, CC0).",
    "flute": "Flauta: «VSCO 2 Community Edition» de Versilian Studios (dominio público, CC0).",
    "guitar": "Guitarra española: «Spanish classical guitar» del proyecto FreePats (dominio público, CC0).",
    **{k: f"{v}: «VSCO 2 Community Edition» de Versilian Studios (dominio público, CC0)." for k, v in {
        "trumpet": "Trompeta", "horn": "Corno", "trombone": "Trombón", "tuba": "Tuba", "oboe": "Oboe",
        "clarinet": "Clarinete", "bassoon": "Fagot", "harp": "Arpa", "timpani": "Timbales"}.items()},
}


def load(path: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def pitch(x: np.ndarray) -> float:
    """The fundamental (Hz) of a steady stretch, by autocorrelation (difference function, YIN-like)."""
    seg = x[: int(RATE * 0.4)]
    seg = seg - seg.mean()
    n = len(seg)
    lo, hi = int(RATE / 2100), int(RATE / 27)
    f = np.fft.rfft(seg, 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[:hi + 2]
    energy = np.cumsum(seg[::-1] ** 2)[::-1]
    d = ac[0] + np.concatenate([[ac[0]], energy[1:hi + 2] if len(energy) > hi + 2 else energy[1:]])[:hi + 2] - 2 * ac
    d = d[:hi + 2]
    cmnd = d.copy(); cmnd[0] = 1
    cmnd[1:] = d[1:] * np.arange(1, len(d)) / np.maximum(np.cumsum(d[1:]), 1e-12)
    tau = next((t for t in range(lo, hi) if cmnd[t] < 0.15 and cmnd[t] <= cmnd[t + 1]), None)
    if tau is None:
        tau = lo + int(np.argmin(cmnd[lo:hi]))
    a, b, c = cmnd[tau - 1], cmnd[tau], cmnd[tau + 1]   # parabolic refinement
    shift = 0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) else 0
    return RATE / (tau + shift)


def drum_pitch(x: np.ndarray) -> float:
    """A timpani's heard note (Hz): its partials are not harmonic, the «principal» tone is the lowest strong
    peak that has its companion about a fifth above (×1.5)."""
    seg = x[: int(RATE * 1.25)]
    seg = seg * np.hanning(len(seg))
    n = 1 << 20
    f = np.abs(np.fft.rfft(seg, n))
    fr = np.fft.rfftfreq(n, 1 / RATE)
    band = (fr > 50) & (fr < 420)
    peaks = []
    for i in np.argsort(f[band])[::-1]:
        hz = fr[band][i]
        if all(abs(hz - p) > 8 for p in peaks):
            peaks.append(hz)
        if len(peaks) == 6:
            break
    good = [p for p in peaks if any(abs(q / p - 1.5) < 0.07 for q in peaks)]
    return min(good) if good else peaks[0]


def flatten(x: np.ndarray, start: int) -> np.ndarray:
    """The steady part at an even loudness (a section's swells would pump when the player repeats it):
    its slow loudness curve is divided out, the attack stays as it was."""
    win = int(0.25 * RATE)
    power = np.convolve(x.astype(np.float64) ** 2, np.ones(win) / win, mode="same")
    rms = np.sqrt(np.maximum(power, 1e-12))
    target = np.median(rms[start:])
    gain = np.ones_like(rms)
    gain[start:] = np.clip(target / rms[start:], 0.5, 2.0)
    ramp = min(int(0.2 * RATE), len(x) - start)
    gain[start:start + ramp] = 1 + (gain[start:start + ramp] - 1) * np.linspace(0, 1, ramp)   # no jump after the attack
    return (x * gain).astype(np.float32)


def name_midi(name: str) -> int | None:
    m = re.search(r"_([A-G])(#?)(-?\d)(?:_|\.)", name)
    if not m:
        return None
    pc = "C D EF G A B".index(m.group(1)) + (1 if m.group(2) else 0)
    return 12 * (int(m.group(3)) + 1) + pc


def build(src: Path, name: str) -> dict:
    folders, keep, attack, kbps, lo, hi = SPEC[name]
    samples = {}
    for folder in folders:
        for wav in sorted((src / "raw" / folder).glob("*.wav")):
            x = load(wav)
            peak = np.abs(x).max()
            on = int(np.argmax(np.abs(x) > peak * 0.02))
            x = x[max(0, on - int(0.005 * RATE)):]
            steady = x[int(attack * RATE):]
            if len(steady) < RATE * 0.5:
                print("  too short", wav.name); continue
            hz = drum_pitch(steady) if name == "timpani" else pitch(steady)
            midi_f = 69 + 12 * math.log2(hz / 440)
            midi = round(midi_f)
            named = name_midi(wav.name)
            # the name's octave is not always the scientific one: trust the measure, the name only as a check
            if named is not None and (named - midi) % 12 not in (0,):
                print(f"  {wav.name}: measured {midi_f:.2f}, named {named} — pitch class disagrees, skipped")
                continue
            r_lo, r_hi = REGISTER.get(folder, (lo, hi))
            if not (lo <= midi <= hi and r_lo <= midi <= r_hi):
                continue
            cents = round((midi_f - midi) * 100)
            n = min(len(x), int(keep * RATE))
            clip = (x[:n] if name in PLUCKED else flatten(x[:n], int(attack * RATE))) / peak * 0.9
            fade = int(0.08 * RATE)
            clip[-fade:] *= np.linspace(1, 0, fade)
            loop = [round(attack + 0.1, 3), round(n / RATE - 0.25, 3)]
            if loop[1] - loop[0] < 0.8 and name not in PLUCKED:
                print("  steady part too short", wav.name); continue
            mp3 = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "1", "-i", "-",
                                  "-b:a", f"{kbps}k", "-f", "mp3", "-"], input=clip.astype(np.float32).tobytes(),
                                 capture_output=True, check=True).stdout
            if midi in samples and samples[midi]["len"] >= n:
                continue
            samples[midi] = {"src": "data:audio/mpeg;base64," + base64.b64encode(mp3).decode(), "loop": loop,
                             "cents": cents, "len": n, "from": wav.name}
            print(f"  {name} {midi:3d} ({cents:+d} c) {wav.name} {len(mp3) // 1024} KB")
    return samples


def main() -> None:
    src = Path(sys.argv[1])
    OUT.mkdir(parents=True, exist_ok=True)
    for name in (sys.argv[2:] or SPEC):
        s = build(src, name)
        body = {str(m): {"src": v["src"], "loop": v["loop"], "cents": v["cents"]} for m, v in sorted(s.items())}
        url = ("https://freepats.zenvoid.org/Guitar/acoustic-guitar.html" if name == "guitar"
               else "https://github.com/sgossner/VCSL · https://github.com/sgossner/VSCO-2-CE")
        js = (f"// {CREDIT[name]}\n// {url}\n"
              f"// Hecho con tools/instrumentos.py: una grabación por nota medida, recortada, mono, mp3.\n"
              f"window.CORALIS_SOUNDS = window.CORALIS_SOUNDS || {{}};\n"
              f"window.CORALIS_SOUNDS[{json.dumps(name)}] = {json.dumps(body)};\n")
        (OUT / f"{name}.js").write_text(js, encoding="utf-8")
        print(name, len(s), "notas,", len(js) // 1024, "KB")


if __name__ == "__main__":
    main()
