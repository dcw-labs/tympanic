#!/usr/bin/env python3
"""Render Tympanic MIDI-only RPP files with the real CLAPs in REAPER's Flatpak."""

import argparse
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def projects(src, dest, force):
    if src.is_dir():
        files = sorted(p for p in src.iterdir() if p.is_file() and p.suffix.lower() == ".rpp")
    elif src.is_file() and src.suffix.lower() == ".rpp":
        files = [src]
    else:
        files = []
    if not files:
        raise ValueError(f"No .RPP projects found at {src}")
    directory = dest or files[0].parent / "previews"
    outputs = [directory / f"{p.stem}.wav" for p in files]
    if len(set(outputs)) != len(files):
        raise ValueError("Two projects have the same output name")
    for out in outputs:
        if os.path.lexists(out) and not force:
            raise ValueError(f"{out} already exists. Use --force to replace it.")
    return list(zip(files, outputs))


def measure(wav):
    # Read the input measurements only. Never apply the loudnorm output to disk.
    run = subprocess.run([
        "ffmpeg", "-hide_banner", "-nostdin", "-nostats", "-i", str(wav),
        "-af", "loudnorm=I=-14:TP=-1:LRA=11:print_format=json", "-f", "null", "-"
    ], capture_output=True, text=True, check=True)
    # Some FFmpeg builds print their muxer summary after the JSON object.
    stats, _ = json.JSONDecoder().raw_decode(run.stderr[run.stderr.rfind("{"):])
    return float(stats["input_i"]), float(stats["input_tp"])


def render(src, out, work, opts):
    print(f"\nRendering {src}", flush=True)
    project = work / "project.RPP"
    raw = work / "master.raw"
    shutil.copyfile(src, project)
    raw.unlink(missing_ok=True)
    # Only this private directory needs to be shared with the Flatpak. No DAW
    # session is started, and user paths outside the sandbox are fine.
    subprocess.run([
        "flatpak", "run", "--command=python3", f"--filesystem={work}",
        opts.app_id, "-I", str(work / "_clap_host.py"), str(project), str(raw),
        str(opts.sample_rate), str(opts.block_size), str(opts.tail), str(opts.max_secs)
    ], check=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".tympanic-") as stage:
        wav = Path(stage).resolve() / "preview.wav"
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-f", "f32le", "-ar", str(opts.sample_rate),
            "-ac", "2", "-i", str(raw), "-c:a", "pcm_f32le", str(wav)
        ], check=True)
        loudness, peak = measure(wav)
        if not math.isfinite(peak):
            raise ValueError(f"{src}: silent or invalid master")
        if opts.force:
            os.replace(wav, out)
        else:
            os.link(wav, out)
    passed = abs(loudness - opts.target_lufs) <= opts.tolerance and peak <= opts.max_peak
    print(f"{out}   {loudness:.2f} LUFS-I   {peak:.2f} dBTP   "
          f"{'in range' if passed else 'outside target'}", flush=True)
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Tympanic .RPP file or directory")
    parser.add_argument("out_dir", type=Path, nargs="?", help="default: previews/ beside the projects")
    parser.add_argument("--max-secs", type=float, default=0, help="cap duration including tail (0 = full song)")
    parser.add_argument("--tail", type=float, default=3, help="seconds after the last note or pedal release (default 3)")
    parser.add_argument("--sample-rate", type=int, default=48000, choices=[44100, 48000, 88200, 96000])
    parser.add_argument("--block-size", type=int, default=256, choices=[64, 128, 256, 512, 1024])
    parser.add_argument("--app-id", default="fm.reaper.Reaper", help="REAPER Flatpak application ID")
    parser.add_argument("--force", action="store_true", help="replace existing previews")
    parser.add_argument("--check", action="store_true", help="exit 1 for any measurement outside the targets")
    parser.add_argument("--target-lufs", type=float, default=-14, help="integrated target (default -14)")
    parser.add_argument("--tolerance", type=float, default=1, help="allowed LU either side of target (default 1)")
    parser.add_argument("--max-peak", type=float, default=-1, help="true peak ceiling in dBTP (default -1)")
    args = parser.parse_args()
    if (not all(map(math.isfinite, (args.tail, args.max_secs, args.target_lufs, args.tolerance, args.max_peak)))
            or min(args.tail, args.max_secs, args.tolerance) < 0
            or 0 < args.max_secs < 1 / args.sample_rate):
        parser.error("use finite values and non-negative lengths and tolerance")
    try:
        jobs = projects(args.source, args.out_dir, args.force)
        cc = os.environ.get("CC", "cc")
        for tool in (cc, "flatpak", "ffmpeg"):
            if not shutil.which(tool):
                raise ValueError(f"Missing required command: {tool}")
        here = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory(prefix="tympanic-") as folder:
            work = Path(folder).resolve()
            shutil.copyfile(here / "_clap_host.py", work / "_clap_host.py")
            subprocess.run([cc, "-O3", "-fPIC", "-shared", str(here / "_mix.c"),
                            "-o", str(work / "_mix.so"), "-lm"], check=True)
            passed = True
            for src, out in jobs:
                passed &= render(src, out, work, args)
            return int(args.check and not passed)
    except (OSError, ValueError, subprocess.CalledProcessError, KeyError) as exc:
        print(f"Preview failed: {exc}", file=sys.stderr)
        if getattr(exc, "stderr", None):
            print(exc.stderr, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
