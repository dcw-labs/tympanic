#!/usr/bin/env python3
"""Render synthesized Studio projects via stdio and cross-check with FFmpeg.

Usage: python3 scripts/check_studio_audio.py out/tympanic-studio [--out out/qa]
The test uses the included MIDI starter, factory instruments and native DSP.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import subprocess
import tempfile

from check_live_studio import Client, process


def measure(path, target, ceiling):
    stats = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-nostats", "-i", path, "-af",
         f"loudnorm=I={target}:TP={ceiling}:LRA=11:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, check=True, timeout=60,
    ).stderr
    data, _ = json.JSONDecoder().raw_decode(stats[stats.rindex("{"):])
    return float(data["input_i"]), float(data["input_tp"])


def scenario(client, case):
    library = client.call("list_library")["presets"]
    banks = {patch["name"]: patch["preset"] for patch in library}
    if case == "starter":
        return
    if case == "orchestra":
        instruments = ["Arco Cello", "Solo Clarinet", "French Horn", "Solo Violin",
                       "Concert Flute", "Solo Trumpet"]
        client.call("set_session", bpm=108, drums_on=False)
        # The starter's sixth track is now editable MIDI percussion.
        client.call("edit_track", action="delete", track_idx=5)
        client.call("edit_track", action="duplicate", track_idx=3)
        client.call("edit_clip", action="transpose", track_idx=3, semitones=-12)
        client.call("edit_clip", action="transpose", track_idx=2, semitones=-12)
        client.call("add_notes", track_idx=5, notes=[
            {"start_tick": bar * 1920 + 60, "dur_tick": 360, "pitch": pitch, "velocity": 80}
            for bar, pitch in enumerate((66, 63, 62, 61))])
        for i, pan in enumerate((-0.2, 0.25, -0.12, -0.32, 0.3, 0.17)):
            client.call("set_track_mix", track_idx=i, pan=pan)
            client.call("set_automation", track_idx=i, target={"control": "mod_wheel"},
                        points=[{"tick": 0, "value": 0.01, "curve": "smooth"},
                                {"tick": 5640, "value": 0.51}, {"tick": 7600, "value": 0.12}])
    else:
        tracks = client.call("session_info")["tracks"]
        assert len(tracks) == 6 and tracks[5]["note_count"] > 0
    if case == "chamber":
        instruments = ["Upright Bass", "Concert Harp", "Silk Strings", "Felt Piano", "Glass Vibes", "Dust Room"]
        client.call("set_session", bpm=112)
    elif case in ("devices", "auto"):
        instruments = ["Moog Sub Bass", "Crystal EP", "Juno Warm Pad", "Nylon Guitar",
                       "Cyber Bell Pluck", "Prism Kit"]
        client.call("set_session", bpm=132)
        for track, chain in [(0, ["AutoWah"]), (1, ["Phaser", "Plate"]),
                             (3, ["Amp", "DeEsser"]), (5, ["BitCrusher"])]:
            for slot, kind in enumerate(chain):
                client.call("set_insert", track_idx=track, slot=slot, kind=kind)
        if case == "auto":
            client.call("edit_region", action="duplicate_time", start_bar=0, bars=4)
            client.call("edit_region", action="mark", start_bar=4, label="Reprise")
            client.call("edit_region", action="clear", start_bar=3, track_idx=0)
            client.call("set_automation", track_idx=2, target={"control": "expression"},
                        points=[{"tick": 0, "value": 0.15, "curve": "smooth"},
                                {"tick": 8800, "value": 1}, {"tick": 15200, "value": 0.30}])
    elif case == "synth":
        instruments = ["Moog Sub Bass", "Crystal EP", "Juno Warm Pad", "Prog Lead FM", "Cyber Bell Pluck", "Neon Drive"]
        client.call("set_session", bpm=160)
        for slot, kind in enumerate(["Tape", "Compressor", "Stereo", "BeatDelay"]):
            client.call("set_insert", track_idx=3, slot=slot, kind=kind)
        client.call("set_track_mix", track_idx=3, sidechain=5)
        client.call("set_automation", track_idx=3, target={"control": "insert", "slot": 15},
                    points=[{"tick": 0, "value": 0.05, "curve": "smooth"}, {"tick": 5700, "value": 0.45}])
        client.call("set_automation", track_idx=1, target={"control": "pan"},
                    points=[{"tick": 0, "value": 0.15, "curve": "smooth"}, {"tick": 7500, "value": 0.85}])
    for i, patch in enumerate(instruments):
        client.call("edit_track", action="rename", track_idx=i, name=patch)
        client.call("set_track_mix", track_idx=i, daw_preset=banks[patch],
                    send_room=0.18 if i in (1, 2, 3) else 0.0, send_echo=0.12 if i == 1 else 0.0)


def verify(binary, out):
    out.mkdir(parents=True, exist_ok=True)
    report = {}
    for case, style, target, ceiling in [
        ("starter", "Balanced", -14, -1.2),
        ("chamber", "Open", -16, -1.5),
        ("synth", "Punch", -14, -1.2),
        ("orchestra", "Warm", -16, -1.5),
        ("devices", "Balanced", -14, -1.2),
        ("auto", "Auto", -14, -1.2),
    ]:
        with process(binary, "mcp") as proc:
            client = Client(proc)
            scenario(client, case)
            analysis = client.call("analyze_master", style=style, target_lufs=target, ceiling_dbtp=ceiling)
            result = analysis["report"]
            assert result["config"]["enabled"], result
            client.call("set_master", config=result["config"])
            path = out / f"{case}.wav"
            session = out / f"{case}.json"
            client.call("save_session_json", out_path=str(session))
            client.call("export_midi", out_path=str(out / f"{case}.mid"))
            client.call("load_session_json", in_path=str(session))
            mix = client.call("render_preview_wav", out_path=str(path), mode="project")
            loudness, peak = measure(path, target, ceiling)
            print(f"{case:<8} Studio {mix['lufs_i']:6.2f} LUFS {mix['true_peak_dbtp']:5.2f} dBTP"
                  f"    FFmpeg {loudness:6.2f} LUFS {peak:5.2f} dBTP")
            report[case] = {"analysis": analysis, "print": mix,
                            "ffmpeg": {"input_i": loudness, "input_tp": peak}}
            assert mix["frames"] > 0 and len(mix["spectrum_64"]) == 64
            assert all(math.isfinite(x) for x in mix["spectrum_64"])
            assert mix["lufs_i"] == result["after"]["lufs_i"]
            assert mix["true_peak_dbtp"] == result["after"]["true_peak_dbtp"]
            assert abs(loudness - mix["lufs_i"]) < 0.5
            assert peak <= ceiling and mix["true_peak_dbtp"] <= ceiling
            assert result["usable"] and abs(loudness - target) <= 1
    (out / "checks.json").write_text(json.dumps(report, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out:
        verify(args.binary.resolve(), args.out.resolve())
    else:
        with tempfile.TemporaryDirectory(prefix="tympanic-master-") as scratch:
            verify(args.binary.resolve(), Path(scratch))


if __name__ == "__main__":
    main()
