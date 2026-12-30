"""Independent, synthetic fixtures for the local symbolic analyzer."""
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

import numpy as np

import corpus_analyze as ca


def vlq(n):
    out = [n & 127]
    while n > 127:
        n >>= 7
        out.insert(0, 128 | (n & 127))
    return bytes(out)


def track(*events, tail=0):
    data = b"".join(vlq(delta) + bytes(msg) for delta, *msg in events)
    data += vlq(tail) + b"\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(data)) + data


def smf(*tracks, ppq=96, fmt=None):
    if fmt is None:
        fmt = int(len(tracks) > 1)
    return struct.pack(">4sIHHH", b"MThd", 6, fmt, len(tracks), ppq) + b"".join(tracks)


def blocks():
    # Parallel test sonorities with a known within-file edge count.
    events = []
    for root in (48, 53, 55, 48):
        for status in (144, 128):
            for offset in (0, 4, 7):
                events.append((384 if status == 128 and offset == 0 else 0, status, root+offset, 70))
    return smf(track(*events))


class MidiTest(unittest.TestCase):
    def test_running_overlap_velocity_zero_and_vlq(self):
        song = ca.parse_smf(smf(track((0, 192, 2), (1, 3), (0, 208, 8), (0, 144, 62, 85),
                                      (130, 62, 90), (20, 62, 0), (10, 128, 62, 1), tail=200)))
        self.assertEqual(song.notes, [ca.Note(1, 151, 62), ca.Note(131, 161, 62)])
        self.assertEqual(song.end, 361)
        self.assertEqual(ca.vlq(vlq(0xfffffff), 0), (0xfffffff, 4))

    def test_meta_conductor_sustain_and_channel_isolation(self):
        meta = track((0, 255, 81, 3, 7, 161, 32), (0, 255, 89, 2, 253, 1),
                     (0, 255, 88, 4, 6, 3, 36, 8), (288, 255, 88, 4, 5, 2, 24, 8),
                     (0, 255, 81, 3, 6, 26, 128), tail=480)
        cc = track((0, 176, 64, 64), (300, 64, 63))
        notes = track((0, 255, 3, 3, 65, 66, 67), (0, 144, 56, 1), (0, 145, 70, 1),
                      (20, 128, 56, 0), (0, 129, 70, 0), (10, 144, 56, 1), (15, 56, 0))
        song = ca.parse_smf(smf(meta, cc, notes))
        self.assertEqual(song.notes, [ca.Note(0, 20, 70, 1, 2), ca.Note(0, 300, 56, 0, 2),
                                      ca.Note(30, 300, 56, 0, 2)])
        self.assertEqual(song.names[2], "ABC")
        self.assertEqual(song.tempos, {0: 500000, 288: 400000})
        self.assertEqual(song.keys, {0: (-3, 1)})
        self.assertEqual(ca.bar_grid(song), [(0, 288, 6, 8), (288, 768, 5, 4)])
        self.assertEqual(ca.analyze(song)["meters"], {"6/8": 1, "5/4": 1})

    def test_overlaps_on_shared_channel_keep_track_identity(self):
        song = ca.parse_smf(smf(track((0, 144, 50, 1), (96, 50, 0)),
                                track((1, 144, 50, 1), (24, 50, 0))))
        self.assertEqual(song.notes, [ca.Note(0, 96, 50), ca.Note(1, 25, 50, 0, 1)])

    def test_smpte_tempo_change_and_open_pedal(self):
        song = ca.parse_smf(smf(track((0, 176, 64, 127), (0, 144, 60, 100), (10, 60, 0),
                                      (490, 255, 81, 3, 15, 66, 64), tail=1000), ppq=0xe728))
        self.assertEqual(song.notes[0].end, 2 * song.ppq)

    def test_sysex_skip_and_port_isolation(self):
        song = ca.parse_smf(smf(track((0, 240, 2, 1, 247), (0, 247, 1, 3), (0, 176, 64, 127), tail=200),
                                track((0, 255, 33, 1, 1), (0, 144, 60, 1), (50, 60, 0))))
        self.assertEqual(song.notes[0].end, 50)

    def test_reject_corrupt_data_and_type_two(self):
        for data in [b"", smf(track(), fmt=2), smf(track(), ppq=0), blocks()[:-1],
                     smf(track((0, 144, 60, 100), (1, 255, 1, 0), (0, 60, 0))),
                     smf(track((0, 144, 60, 128))), smf(track((0, 255, 88, 4, 0, 2, 24, 8))),
                     smf(track((0, 240, 80, 1))), smf(track((0x10000000, 144, 61, 1)))]:
            with self.subTest(data=data[:18]), self.assertRaises(ValueError):
                ca.parse_smf(data)


class MathTest(unittest.TestCase):
    def test_modes_all_transpositions(self):
        for name, offsets in ca.MODES.items():
            for tonic in range(12):
                h = np.zeros(12)
                h[list(offsets)] = 1
                h[0] = 4
                h = np.roll(h, tonic)
                root, mode, rate = ca.mode_fit(h, h)
                self.assertEqual((root, mode), (tonic, name))
                self.assertAlmostEqual(rate, 0)
        h = np.array([4, .2, 1, 0, 1, 1, 0, 1, 0, 1, 0, 1])
        self.assertAlmostEqual(ca.mode_fit(h, h)[2], .2/10.2)

    def test_all_chord_templates_and_inversion(self):
        for name, offsets in ca.CHORDS.items():
            hist = np.zeros(12)
            hist[list(offsets)] = 1
            low = np.eye(12)[0]
            self.assertEqual(ca.chord_fit(hist, low, 5), (7, name, False))
        h = np.zeros(12)
        h[[0, 4, 7]] = 1
        self.assertEqual(ca.chord_fit(h, np.eye(12)[4], 0), (0, "maj", True))
        self.assertIsNone(ca.chord_fit(np.eye(12)[0], low, 0))

    def test_no_crossing_unknown_windows_or_loop_edge(self):
        chords = [(0, "maj", False), None, (3, "maj", True), (7, "maj", False)]
        s = ca.harmony(chords)
        self.assertEqual(s["edges"], {(3, 7): 1})
        self.assertEqual((s["slash"], s["thirds"], s["chromatic"]), (1, 1, 1))
        self.assertEqual(ca.turnaround(chords), "bIII->V->I")
        self.assertIsNone(ca.turnaround(chords[:3]))
        for a, b, expected in [(2, 7, "ii->V->I"), (8, 10, "bVI->bVII->I")]:
            self.assertEqual(ca.turnaround([(x, "min", False) for x in (0, a, b)]), expected)

    def test_two_resolutions_cadence_and_priors(self):
        row = ca.analyze(ca.parse_smf(blocks()))
        result = ca.summarize([row, row])
        self.assertEqual(result["bar"]["transitions"]["observations"], 6)
        self.assertEqual(result["half_bar"]["transitions"]["observations"], 14)
        self.assertEqual(result["cadences"], {"I->I": 2})
        table = ca.transition_table({(7, 0): 2, (7, 5): 1})
        np.testing.assert_allclose(np.sum(table["probability"], axis=1), 1)
        self.assertEqual(table["probability"][7][0], 3/15)
        self.assertEqual(table["log_prior"][7][0], round(100*math.log(3/15)))
        self.assertEqual(table["log_prior"][6], [-248]*12)
        self.assertIsNone(ca.summarize([])["bar"]["transitions"])

    def test_spacing_duration_doubling_and_c4(self):
        notes = [ca.Note(0, 384, 48), ca.Note(0, 96, 52), ca.Note(0, 96, 55),
                 ca.Note(96, 384, 60), ca.Note(96, 384, 60)]
        row = ca.analyze(ca.Song(96, 384, notes))
        self.assertEqual((row["bass"], row["gap"], row["voices"], row["pitch_classes"]), (48, 12, 3, 1.5))
        self.assertEqual(row["low_triad_rate"], .25)
        self.assertTrue(ca.closed_low([40, 43, 48]))
        self.assertFalse(ca.closed_low([52, 55, 60]))
        self.assertFalse(ca.closed_low([36, 52, 55]))

    def test_rest_union_phrases_and_split_channels(self):
        notes = [ca.Note(0, 96, 72, 1), ca.Note(0, 384, 40), ca.Note(48, 144, 74, 1),
                 ca.Note(240, 288, 76, 1, 2)]
        song = ca.Song(96, 384, notes)
        self.assertEqual(ca.melody(notes, song, False)["rest_ratio"], 0)
        row = ca.analyze(song, split=True)
        self.assertEqual(row["melody_group"], 1)
        self.assertEqual(row["rest_ratio"], .5)
        self.assertEqual(row["intervals"], {"step": 1})
        self.assertEqual(row["contour"], {"up": 1})
        self.assertEqual(row["phrase_quarters"], 1)
        self.assertEqual(row["climax"], 240/384)

    def test_offbeat_vs_sustained_and_release_tail(self):
        notes = [ca.Note(48, 96, 64), ca.Note(144, 193, 66), ca.Note(288, 410, 68)]
        row = ca.analyze(ca.Song(96, 410, notes))
        self.assertEqual((row["off"], row["sync"]), (2, 1))
        self.assertEqual(row["meters"], {"4/4": 1})
        self.assertEqual(row["slots"]["4/4"], {"1": 1, "3": 1, "6": 1})
        self.assertIsNone(ca.summarize([row])["bar"]["transitions"])

    def test_drum_controls(self):
        s = ca.Song(96, 96, [ca.Note(0, 96, 42, 9)], names={0: "Fretless Bass"})
        self.assertEqual(ca.analyze(s)["bass"], 42)
        with self.assertRaises(ValueError):
            ca.analyze(s, drums="gm")
        s.names[0] = "Kick"
        with self.assertRaises(ValueError):
            ca.analyze(s)
        self.assertEqual(ca.analyze(s, drums="keep")["voices"], 1)


class CliTest(unittest.TestCase):
    def test_platforms(self):
        for name, expected in [("Super Nintendo Entertainment System", "SNES"), ("foo.spc.mid", "SNES"),
                               ("PlayStation", "PS1"), ("PSX/title", "PS1"), ("PlayStation 2", "Other"),
                               ("title.psf.mid", "PS1"), ("NES_title", "NES"), ("Mega Drive", "Genesis")]:
            self.assertEqual(ca.platform(name), expected)

    def test_metadata_only_does_not_train_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            meta = root / "metadata"
            meta.mkdir()
            (root / "sample.mid").write_bytes(blocks())
            out = root / "stats.json"
            run = [sys.executable, "-B", ca.__file__, str(meta), "--out", str(out),
                   "--compare-dir", "pack="+str(root)]
            self.assertEqual(subprocess.run(run, capture_output=True).returncode, 2)
            subprocess.run(run+["--allow-empty-reference"], capture_output=True, check=True)
            groups = json.loads(out.read_text())["cohorts"]
            for name in ["overall", *ca.MOODS.values()]:
                self.assertEqual(groups[name]["pieces"], 0)
                self.assertIsNone(groups[name]["bar"]["transitions"])
                self.assertIsNone(groups[name]["half_bar"]["transitions"])
            self.assertEqual(groups["compare:pack"]["bar"]["transitions"]["observations"], 3)

    def test_real_cli_labels_isolation_skip_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref, pack = root/"inputs", root/"pack"
            ref.mkdir()
            pack.mkdir()
            labels = root/"labels.csv"
            labels.write_text("midi,console,valence,arousal\nlabelled/phrases/A_0.mid,SNES,1,1\n"
                              "B_0.mid,PS1,-1,1\nB_1.mid,PS1,1,-1\nC_0.mid,NES,-1,-1\n")
            for name in ("A_0.MID", "B.mid", "C.midi"):
                (ref/name).write_bytes(blocks())
            (ref/"bad.mid").write_bytes(b"bad")
            (pack/"A_0.MID").write_bytes(blocks())
            out = root/"stats.json"
            md = root/"stats.md"
            run = [sys.executable, "-B", ca.__file__, str(ref), "--out", str(out), "--report", str(md),
                   "--vgmidi-csv", str(labels), "--compare", "demo="+str(pack), "--project-labels",
                   "--meter-map", "B.mid=0:4/4,768:2/4"]
            subprocess.run(run, check=True, capture_output=True)
            data = json.loads(out.read_text())
            groups = data["cohorts"]
            self.assertEqual(len(data["skipped"]), 1)
            self.assertEqual(groups["overall"]["pieces"], 3)
            self.assertEqual(groups["platform:SNES"]["pieces"], 1)
            self.assertEqual(groups["compare:demo"]["pieces"], 1)
            self.assertEqual(groups["Bright/Field"]["pieces"], 1)
            self.assertEqual(groups["Melancholic/Dungeon"]["pieces"], 1)
            self.assertEqual(groups["Tense/Battle-Boss"]["pieces"], 0)
            self.assertEqual(groups["Calm/Town"]["pieces"], 0)
            self.assertEqual(data["labels"]["ambiguous_titles"], 1)
            self.assertIn("2/4", groups["overall"]["meters"])
            self.assertIn("demo", md.read_text())
            self.assertNotIn('"notes"', out.read_text())
            self.assertNotIn("transitions", data["pieces"][0]["bar"])


if __name__ == "__main__":
    unittest.main()
