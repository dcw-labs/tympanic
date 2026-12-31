#!/usr/bin/env python3
"""Measure S-DSP echo settings in a local SPC snapshot or directory. No playback."""
import argparse
import json
import math
from pathlib import Path

import numpy as np


SIGNATURE = b"SNES-SPC700 Sound File Data v0.30"
SPC_SIZE = 0x10200
DSP_OFFSET = 0x10100
SAMPLE_RATE = 32000
PROBES = (0, 250, 1000, 3000, 6000, 10000)
SUBDIVISIONS = {
    "1/64": 1/16, "1/32 triplet": 1/12, "dotted 1/64": 3/32,
    "1/32": 1/8, "1/16 triplet": 1/6, "dotted 1/32": 3/16,
    "1/16": 1/4, "1/8 triplet": 1/3, "dotted 1/16": 3/8,
    "1/8": 1/2, "1/4 triplet": 2/3, "dotted 1/8": 3/4,
    "1/4": 1, "1/2 triplet": 4/3, "dotted 1/4": 1.5, "1/2": 2,
}


def db(gain):
    # JSON has no -infinity. Keep exact nulls distinct from very quiet bins.
    return 20 * math.log10(gain) if gain else None


def fir_response(taps):
    """Register order, FIR0 to FIR7. Time reversal leaves magnitude unchanged."""
    coeff = np.asarray(taps, dtype=float) / 128
    # One second of zero padding puts each integer Hz on an exact FFT bin.
    mag = np.abs(np.fft.rfft(coeff, n=SAMPLE_RATE))
    mag[mag < 1e-14] = 0  # floating point residue at spectral zeros
    peak = float(mag.max())
    result = dict(taps=taps, coefficients=coeff.tolist(), peak_db=db(peak),
                  gain_db={str(hz): db(mag[hz]) for hz in PROBES},
                  lowpass_hz=None, highpass_hz=None, notch_hz=None)
    if not peak:
        return dict(result, shape="silent")

    threshold = peak * 10**(-3/20)
    passed = mag >= threshold
    if passed.all():
        shape = "flat" if np.ptp(mag) < 1e-12 else "broad"
    elif passed[0] and passed[-1]:
        shape = "notch"
        result["notch_hz"] = int(mag.argmin())
    else:
        # Follow the passband touching DC or Nyquist. For a band-pass,
        # follow the strongest lobe. Secondary lobes can have other edges.
        center = 0 if passed[0] else len(mag)-1 if passed[-1] else int(mag.argmax())
        below = np.flatnonzero(~passed)
        left, right = below[below < center], below[below > center]

        def crossing(i, step):
            fraction = (threshold - mag[i]) / (mag[i+step] - mag[i])
            return float(i + step * fraction)

        if left.size:
            result["highpass_hz"] = crossing(left[-1], 1)
        if right.size:
            result["lowpass_hz"] = crossing(right[0], -1)
        shape = "low-pass" if passed[0] else "high-pass" if passed[-1] else "band-pass"
    return dict(result, shape=shape)


def timing(delay_ms, bpm):
    if not math.isfinite(bpm) or bpm <= 0:
        raise ValueError("BPM must be finite and positive")
    quarters = delay_ms / 60000 * bpm
    nearest = min(SUBDIVISIONS, key=lambda k: abs(SUBDIVISIONS[k] - quarters)) if delay_ms else None
    return dict(bpm=bpm, delay_ms=delay_ms, quarter_notes=quarters, nearest=nearest,
                error_ms=delay_ms - 60000 * SUBDIVISIONS[nearest] / bpm if nearest else None)


def parse_spc(raw, bpm=120.0):
    if len(raw) < SPC_SIZE:
        raise ValueError(f"truncated SPC (need at least {SPC_SIZE} bytes)")
    if not raw.startswith(SIGNATURE):
        raise ValueError("expected SNES-SPC700 Sound File Data v0.30")

    def tag(offset):
        if raw[0x23] == 0x1a:  # text and binary ID666 share these fields
            data = raw[offset:offset+32].split(b"\0", 1)[0]
            return data.decode("latin-1").strip() or None
        return None

    dsp = raw[DSP_OFFSET:DSP_OFFSET+128]

    def signed(reg):
        return dsp[reg] if dsp[reg] < 128 else dsp[reg] - 256

    mvol = [signed(0x0c), signed(0x1c)]
    evol = [signed(0x2c), signed(0x3c)]
    ratios = [abs(w/d) if d else None for w, d in zip(evol, mvol)]
    dry = math.hypot(*mvol)
    ratio = math.hypot(*evol) / dry if dry else None
    inverted = evol[0] * evol[1] < 0
    edl, efb, eon, flags = dsp[0x7d] & 15, signed(0x0d), dsp[0x4d], dsp[0x6c]
    voices = [i for i in range(8) if eon & (1 << i)]
    fir = fir_response([signed(i) for i in range(0x0f, 128, 16)])
    feedback = efb / 128 * 100
    delay = timing(edl * 16, bpm)

    # A snapshot can still contain a tail or old buffer data. These checks
    # describe routing of fresh input, not the instantaneous audio output.
    reasons = []
    if flags & 0x40:
        reasons.append("DSP muted")
    if flags & 0x20:
        reasons.append("echo writes disabled")
    if not voices:
        reasons.append("no echo sends")
    if not any(evol):
        reasons.append("zero echo return")
    if fir["shape"] == "silent":
        reasons.append("zero FIR")
    phase = ("Invert wet L" if evol[0] < 0 else "Invert wet R") if inverted else (
        "Invert both wet channels" if min(evol) < 0 else "Normal wet polarity")
    if inverted:
        phase += ", check mono cancellation"
    # Gain at the return controls, before FIR coloration or recirculation.
    # Bound loop gain below unity even if the FIR boosts a band.
    peak = 10**(fir["peak_db"]/20) if fir["peak_db"] is not None else 0
    safe_limit = 95 / max(1, peak)
    suggestion = dict(bypass=bool(reasons), delay_ms=delay["delay_ms"],
                      feedback_pct=max(-safe_limit, min(safe_limit, feedback)),
                      highpass_hz=fir["highpass_hz"], lowpass_hz=fir["lowpass_hz"],
                      notch_hz=fir["notch_hz"], wet_send_db=None if reasons else db(ratio),
                      stereo_hint=phase)
    return dict(song=tag(0x2e), game=tag(0x4e), mvol=mvol, evol=evol,
                wet_dry_ratio=ratios, stereo_wet_dry_ratio=ratio, phase_inverted=inverted,
                edl=edl, **delay, efb=efb, feedback_pct=feedback, eon=eon,
                echo_voices=voices, echo_voice_count=len(voices), flags=flags,
                bypass_reasons=reasons, fir=fir, suggestion=suggestion)


def collect(path, bpm):
    if path.is_file():
        files = [path]
    elif path.is_dir():
        files = sorted(p for p in path.rglob("*") if p.suffix.lower() == ".spc" and p.is_file())
    else:
        raise ValueError(f"missing input {path}")
    profiles, skipped = [], []
    for file in files:
        name = file.name if file == path else file.relative_to(path).as_posix()
        try:
            with file.open("rb") as stream:
                profile = parse_spc(stream.read(SPC_SIZE), bpm)
        except (OSError, ValueError) as exc:
            skipped.append(dict(file=name, reason=str(exc)))
            continue
        profiles.append(dict(file=name, **profile))
    if not profiles:
        detail = skipped[0]["reason"] if skipped else "no .spc files found"
        raise ValueError(f"no usable SPC in {path} ({detail})")
    return dict(schema_version=1, input=str(path), bpm=bpm, profiles=profiles, skipped=skipped)


def report(data):
    def cell(value):
        return " ".join(value.split()).replace("|", "\\|") if value else "—"

    def fmt(number):
        return f"{number:.2f}" if number is not None else "—"

    lines = ["# SPC echo snapshots", "",
             f"{len(data['profiles'])} analyzed at {data['bpm']:g} BPM, {len(data['skipped'])} skipped.",
             "", "Gains are dB. A dash means a spectral zero, undefined ratio or unavailable setting. "
             "Voice indices start at zero. The timing error is hardware minus grid.", ""]
    for p in data["profiles"]:
        fir, s = p["fir"], p["suggestion"]
        grid = f"{p['nearest']} ({p['error_ms']:+.2f} ms)" if p["nearest"] else "minimum buffer"
        voices = ", ".join(map(str, p["echo_voices"])) or "none"
        ratios = " / ".join(map(fmt, p["wet_dry_ratio"]))
        gains = ", ".join(f"{hz} Hz {fmt(gain)}" for hz, gain in fir["gain_db"].items())
        state = "Bypass (" + ", ".join(p["bypass_reasons"]) + ")" if s["bypass"] else "Wet return"
        lines += [f"## {cell(p['file'])}", "", f"{cell(p['game'])} / {cell(p['song'])}", "",
                  f"- MVOL {p['mvol']}, EVOL {p['evol']}, wet/dry L/R {ratios}.",
                  f"- EON 0x{p['eon']:02X} routes {p['echo_voice_count']} voices ({voices}). "
                  f"EDL {p['edl']} gives {p['delay_ms']} ms, nearest {grid}. "
                  f"EFB {p['efb']} gives {p['feedback_pct']:.2f}%.",
                  f"- FIR {fir['taps']} / 128, {fir['shape']}. {gains}.",
                  f"- **{state}**. Delay {s['delay_ms']} ms, feedback {s['feedback_pct']:.2f}%, "
                  f"HP {fmt(s['highpass_hz'])} Hz, LP {fmt(s['lowpass_hz'])} Hz, "
                  f"notch {fmt(s['notch_hz'])} Hz, send {fmt(s['wet_send_db'])} dB. {s['stereo_hint']}.", ""]
    if data["skipped"]:
        lines += ["## Skipped", ""]
        lines += [f"- {cell(r['file'])} — {cell(r['reason'])}" for r in data["skipped"]]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--bpm", type=float, default=120, help="quarter notes per minute (default 120)")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    targets = [p.resolve() for p in (args.out, args.report) if p]
    if (len(set(targets)) != len(targets) or args.input.resolve() in targets
            or any(p.suffix.lower() == ".spc" for p in targets)):
        parser.error("use distinct output paths outside the SPC inputs")
    try:
        timing(0, args.bpm)
        data = collect(args.input, args.bpm)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(report(data), encoding="utf-8")
        print(f"Analyzed {len(data['profiles'])} files, skipped {len(data['skipped'])}. Stats in {args.out}")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
