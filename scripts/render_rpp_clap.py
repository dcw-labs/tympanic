#!/usr/bin/env python3
"""Render Tympanic MIDI-only RPP files with REAPER Flatpak or native CLAPs."""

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
        check_output(out, force)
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


BANDS = ("sub", "bass", "low_mid", "mid", "pres", "air")


def spectral(samples, rate):
    """Stereo power, never a mono fold-down. Bound memory for long renders."""
    import numpy as np

    size = 8192
    # Overlapping square-root Hann windows give every sample equal power
    # weight, including transients near frame boundaries.
    window = np.sqrt(np.hanning(size + 1)[:-1, None])
    power = np.zeros(size // 2 + 1)
    sums = np.zeros(3)
    peak = 0.0
    # Zero-pad both ends so the first and last samples get a full window.
    frame = np.zeros((size, 2))
    half = size // 2
    for start in range(0, len(samples) + half, half):
        frame[:half] = frame[half:]
        frame[half:] = 0
        chunk = samples[start:start + half]
        if len(chunk):
            chunk = np.asarray(chunk, dtype=np.float64)
            frame[half:half + len(chunk)] = chunk
            left, right = chunk.T
            sums += (left @ left, right @ right, left @ right)
            peak = max(peak, float(np.abs(chunk).max()))
        fft = np.fft.rfft(frame * window, axis=0)
        power += (np.abs(fft) ** 2).sum(axis=1)
    power[1:-1] *= 2  # negative frequencies, except DC and Nyquist
    total = float(power.sum())
    edges = np.searchsorted(np.fft.rfftfreq(size, 1 / rate), [0, 80, 250, 800, 2500, 6000, 16000])
    bands = {}
    for name, lo, hi in zip(BANDS, edges, edges[1:]):
        ratio = float(power[lo:hi].sum()) / total if total else 0
        bands[name] = 10 * math.log10(max(ratio, 1e-24))
    ll, rr, lr = sums
    rms = math.sqrt((ll + rr) / (2 * len(samples)))
    corr = lr / math.sqrt(ll * rr) if ll and rr else 0
    return {"bands_db": bands, "crest_db": 20 * math.log10(peak / rms) if rms else 0,
            "correlation": float(max(-1, min(1, corr)))}


def spectral_line(stats):
    bands = "  ".join(f"{k} {v:.1f}" for k, v in stats["bands_db"].items())
    return (f"  dB rel. RMS   {bands}   |  crest {stats['crest_db']:.1f} dB  "
            f"corr {stats['correlation']:+.3f}")


def stem_outputs(project, out, opts):
    from _clap_host import parse_rpp, select_tracks

    directory = out.with_name(out.stem + "_stems")
    if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
        raise ValueError(f"Expected a real stem directory at {directory}")
    _, tracks, _ = parse_rpp(project)
    active = select_tracks(tracks, opts.solo, opts.dry)
    outputs = [directory / (tr.stem_name + ".wav") for tr in active if not tr.receives]
    for path in outputs:
        check_output(path, opts.force)
    return outputs


def check_output(path, force):
    if os.path.lexists(path) and not force:
        raise ValueError(f"{path} already exists. Use --force to replace it.")
    if path.is_dir():
        raise ValueError(f"Expected an output file at {path}")


def publish(staged, out, force):
    if force:
        os.replace(staged, out)
    else:
        os.link(staged, out)


def render(src, out, work, opts, reports):
    print(f"\nRendering {src}", flush=True)
    project = work / "project.RPP"
    raw = work / "master.raw"
    shutil.copyfile(src, project)
    stems = stem_outputs(project, out, opts) if opts.stems else []
    # Only this private directory needs to be shared with the Flatpak.
    cmd = ([sys.executable] if opts.native else
           ["flatpak", "run", "--command=python3", f"--filesystem={work}", opts.app_id])
    cmd.extend(["-I", str(work / "_clap_host.py"), str(project), str(raw),
                str(opts.sample_rate), str(opts.block_size), str(opts.tail), str(opts.max_secs)])
    if opts.solo is not None:
        cmd.append(f"--solo={opts.solo}")
    if opts.dry:
        cmd.append("--dry")
    if opts.stems:
        cmd.append("--stems")
    subprocess.run(cmd, check=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".tympanic-") as stage:
        staged = []
        for i, dest in enumerate([out, *stems]):
            pcm = raw if i == 0 else work / (dest.stem + ".raw")
            wav = Path(stage).resolve() / f"{i}.wav"
            subprocess.run([
                "ffmpeg", "-nostdin", "-v", "error", "-f", "f32le", "-ar", str(opts.sample_rate),
                "-ac", "2", "-i", str(pcm), "-c:a", "pcm_f32le", str(wav)
            ], check=True)
            report = {"path": str(dest)}
            if i == 0:
                loudness, peak = measure(wav)
                if not math.isfinite(peak):
                    raise ValueError(f"{src}: silent or invalid master")
                passed = abs(loudness - opts.target_lufs) <= opts.tolerance and peak <= opts.max_peak
                report.update(lufs_i=loudness if math.isfinite(loudness) else None,
                              true_peak_dbtp=peak, passed=passed)
            if opts.analyze:
                import numpy as np
                # Same stereo float samples as the WAV, before FFmpeg adds the header.
                samples = np.memmap(pcm, dtype="<f4", mode="r").reshape(-1, 2)
                report.update(spectral(samples, opts.sample_rate))
                del samples
            pcm.unlink()
            staged.append((wav, dest, report))

        # Finish every conversion before publishing any file. Publish the master last.
        if stems:
            stems[0].parent.mkdir(exist_ok=True)
        for wav, dest, _ in reversed(staged):
            publish(wav, dest, opts.force)
        print(f"{out}   {loudness:.2f} LUFS-I   {peak:.2f} dBTP   "
              f"{'in range' if passed else 'outside target'}", flush=True)
        for _, dest, report in staged:
            reports.append(report)
            if dest != out:
                print(f"  Stem {dest}")
            if opts.spectral and opts.analyze:
                print(spectral_line(report))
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
    parser.add_argument("--native", action="store_true", help="use host Python and native CLAPs (CLAP_PATH)")
    parser.add_argument("--solo", metavar="SUBSTRING", help="filter active instruments by name, ignoring case")
    parser.add_argument("--dry", action="store_true", help="disable return sends, retaining track and master effects")
    parser.add_argument("--stems", action="store_true", help="save pre-master tracks with their inserts and returns")
    parser.add_argument("--spectral", action="store_true", help="print six-band balance, crest and stereo correlation")
    parser.add_argument("--json", type=Path, metavar="PATH", help="save measurements for all outputs to a JSON file")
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
        if args.json:
            check_output(args.json, args.force)
            if args.json.suffix.lower() in (".wav", ".rpp"):
                raise ValueError("Use a separate JSON path outside the RPP and WAV files")
        args.analyze = bool(args.spectral or args.json)
        if args.analyze:
            try:
                import numpy
            except ImportError:
                print("NumPy unavailable, skipping spectral analysis.", file=sys.stderr)
                args.analyze = False
        # The native host resolves the active plugins and diagnoses any missing files.
        args.native = args.native or not shutil.which("flatpak")
        cc = os.environ.get("CC", "cc")
        for tool in (cc, "ffmpeg"):
            if not shutil.which(tool):
                raise ValueError(f"Missing required command: {tool}")
        here = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory(prefix="tympanic-") as folder:
            work = Path(folder).resolve()
            shutil.copyfile(here / "_clap_host.py", work / "_clap_host.py")
            subprocess.run([cc, "-O3", "-fPIC", "-shared", str(here / "_mix.c"),
                            "-o", str(work / "_mix.so"), "-lm"], check=True)
            passed = True
            reports = []
            for src, out in jobs:
                passed &= render(src, out, work, args, reports)
            if args.json:
                args.json.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(dir=args.json.parent) as stage:
                    report = Path(stage) / "metrics.json"
                    report.write_text(json.dumps(reports, indent=2, allow_nan=False) + "\n")
                    publish(report, args.json, args.force)
            return int(args.check and not passed)
    except (OSError, ValueError, subprocess.CalledProcessError, KeyError, IndexError) as exc:
        print(f"Preview failed: {exc}", file=sys.stderr)
        if getattr(exc, "stderr", None):
            print(exc.stderr, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
