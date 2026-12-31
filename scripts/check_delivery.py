#!/usr/bin/env python3
"""Decode a mixed-meter excerpt, eight stems and a mastered delivery with FFmpeg.

Usage: python3 scripts/check_delivery.py out/tympanic-studio
Requires ffmpeg and ffprobe. All intermediate files live in a temporary directory.
"""
from __future__ import annotations

import argparse
from array import array
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

from check_live_studio import Client, process
from check_studio_audio import scenario

RATE = 48000
TEMPOS = [(0, 160), (611, 137), (2521, 109), (4159, 179)]
SPAN = dict(start_bar=1, bars=2, tail_seconds=0.29)
STEP = 2 ** -23


def frame(tick):
    """Integrate from tick zero, rounding once at the requested boundary."""
    total = Fraction(0)
    for i, (start, bpm) in enumerate(TEMPOS):
        if start >= tick:
            break
        end = min(tick, TEMPOS[i + 1][0]) if i + 1 < len(TEMPOS) else tick
        total += Fraction((end - start) * RATE * 60, 480 * bpm)
    return math.ceil(total)


def decode(path, frames):
    """Check the container, decode PCM independently and verify FLAC STREAMINFO."""
    probe = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-of", "json", path
    ], timeout=20)
    stream, = json.loads(probe)["streams"]
    flac = path.suffix == ".flac"
    assert stream["codec_name"] == ("flac" if flac else "pcm_f32le"), path
    assert int(stream["sample_rate"]) == RATE and stream["channels"] == 2, path
    raw = subprocess.check_output([
        "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", path,
        "-f", "s24le" if flac else "f32le", "-"
    ], timeout=20)
    if flac:
        assert stream["bits_per_raw_sample"] == "24" and len(raw) == frames * 6, path
        with path.open("rb") as src:
            header = src.read(42)
        assert header[:4] == b"fLaC" and header[4] & 127 == 0, path
        assert int.from_bytes(header[5:8], "big") == 34, path
        assert int.from_bytes(header[18:26], "big") & ((1 << 36) - 1) == frames, path
        assert hashlib.md5(raw, usedforsecurity=False).digest() == header[26:42], path
        # Left align each signed 24-bit value in a little-endian int32.
        padded = bytearray(frames * 8)
        for i in range(3):
            padded[i + 1::4] = raw[i::3]
        samples = array("i", padded)
    else:
        assert len(raw) == frames * 8, path
        samples = array("f", raw)
    if sys.byteorder != "little":
        samples.byteswap()
    if flac:
        samples = array("f", (n / (1 << 31) for n in samples))
    assert len(samples) == frames * 2 and all(map(math.isfinite, samples)), path
    return samples


def residual(reference, signals):
    return max(abs(ref - sum(parts)) for ref, *parts in zip(reference, *signals, strict=True))


def verify(client, root):
    scenario(client, "synth")
    client.call("set_conductor", bpm=TEMPOS[0][1],
                tempos=[dict(tick=t, bpm=b) for t, b in TEMPOS[1:]],
                meters=[dict(bar=1, num=7, den=8), dict(bar=2, num=5, den=4),
                        dict(bar=3, num=4, den=4)])
    # The example has an empty bell track. Probe an attack carried into the
    # excerpt and a second attack immediately after its exclusive endpoint.
    client.call("add_notes", track_idx=4, notes=[
        dict(start_tick=1900, dur_tick=400, pitch=72, velocity=85),
        dict(start_tick=6000, dur_tick=400, pitch=72, velocity=100)])
    config = client.call("analyze_master", style="Auto")["report"]["config"]
    assert config["enabled"]
    client.call("set_master", config=config)
    # Skip 4/4, print 7/8 and 5/4. Both endpoints fall within mixer blocks.
    start = 4 * 480
    end = start + 7 * 240 + 5 * 480
    frames = frame(end) - frame(start) + round(SPAN["tail_seconds"] * RATE)
    assert frame(start) % 256 and frame(end) % 256
    print(f"Checking {frames} stereo frames from tick {start} through {end} plus tail")

    def stereo(mode, ext):
        path = root / f"{mode}.{ext}"
        tool = "export_flac" if ext == "flac" else "render_preview_wav"
        result = client.call(tool, out_path=str(path), mode=mode, **SPAN)
        assert result["frames"] == frames, (path, result["frames"], frames)
        return decode(path, frames)

    mix = stereo("mix", "wav")
    full_path = root / "whole.wav"
    full = client.call("render_preview_wav", mode="mix", out_path=str(full_path))
    whole = decode(full_path, full["frames"])
    first, last = frame(start) * 2, frame(end) * 2
    assert mix[:last - first] == whole[first:last], "preroll differed from continuous play"
    assert mix[last - first:] != whole[last:last + len(mix) - (last - first)]
    master = stereo("project", "wav")
    assert residual(mix, [master]) > 0.001, "master was bypassed"
    error = residual(master, [stereo("project", "flac")])
    assert error <= STEP / 2, error
    print(f"Mastered FLAC peak error {error:.3g}")
    wav = []
    for fmt in ("wav", "flac"):
        folder = root / fmt
        export = client.call("export_stems", out_dir=str(folder), format=fmt, **SPAN)
        assert export["frames"] == frames and export["sample_rate"] == RATE
        files = export["files"]
        assert [f["role"] for f in files] == ["track"] * 6 + ["room", "echo"]
        signals = []
        for i, file in enumerate(files):
            path = Path(file["path"])
            assert path.parent == folder and path.suffix == "." + fmt
            channel = decode(path, frames)
            peak = max(map(abs, channel))
            assert peak > 0 and abs(peak - file["peak"]) <= STEP, (path, peak, file["peak"])
            if fmt == "flac":
                assert residual(wav[i], [channel]) <= STEP / 2, path
            signals.append(channel)
        error = residual(mix, signals)
        if fmt == "wav":
            wav = signals
        # Float summation order can differ from the mixer's running accumulation.
        assert error <= 2 * STEP + (len(files) * STEP / 2 if fmt == "flac" else 0), error
        print(f"Summed {len(files)} {fmt.upper()} stems, peak error {error:.3g}")

    # Both child tracks disappear from the manifest. Preserve their wet sends
    # and recombine the bus exactly once, including its shared insert and pan.
    bus = client.call("create_group_track", name="Shared", members=[0, 1])["index"]
    client.call("set_track_mix", track_idx=bus, volume=0.68, pan=-0.31, send_room=0.14)
    client.call("add_rack_chain", track_idx=bus, chain={"name": "Color", "inserts": [{"kind": "Tape"}]})
    grouped = root / "grouped.wav"
    client.call("render_preview_wav", mode="mix", out_path=str(grouped), **SPAN)
    reference = decode(grouped, frames)
    files = client.call("export_stems", out_dir=str(root / "grouped"), format="wav", **SPAN)["files"]
    assert [f["track_idx"] for f in files if f["role"] == "track"] == [2, 3, 4, 5, bus]
    assert residual(mix, [reference]) > 0.001
    error = residual(reference, [decode(Path(f["path"]), frames) for f in files])
    assert error <= 2 * STEP, error
    print(f"Summed {len(files)} grouped stems, peak error {error:.3g}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="tympanic-delivery-") as scratch:
        with process(args.binary.resolve(), "mcp") as proc:
            verify(Client(proc), Path(scratch))


if __name__ == "__main__":
    main()
