"""Independent fixtures for the SPC register snapshot analyzer."""
import cmath
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import spc_fx_analyze as spc


def snapshot(taps=(16,)*8, mvol=(100, 100), evol=(25, 25), edl=6, efb=64,
             eon=0x85, flags=0, tagged=True):
    raw = bytearray(66048)
    raw[:36] = b"SNES-SPC700 Sound File Data v0.30\x1a\x1a" + (b"\x1a" if tagged else b"\x1b")
    raw[0x2e:0x36] = b"Storm\0xx"
    raw[0x4e:0x55] = b"World  "
    regs = {0x0c: mvol[0], 0x1c: mvol[1], 0x2c: evol[0], 0x3c: evol[1],
            0x7d: edl, 0x0d: efb, 0x4d: eon, 0x6c: flags}
    regs.update(zip((15, 31, 47, 63, 79, 95, 111, 127), taps))
    for reg, value in regs.items():
        raw[0x10100+reg] = value & 255
    return bytes(raw)


class SnapshotTest(unittest.TestCase):
    def test_warm_echo_metadata_registers_and_dotted_timing(self):
        p = spc.parse_spc(snapshot(edl=0xfc) + b"extra", bpm=234.375)
        self.assertEqual((p["song"], p["game"]), ("Storm", "World"))
        self.assertEqual((p["edl"], p["delay_ms"]), (12, 192))
        self.assertEqual((p["quarter_notes"], p["nearest"], p["error_ms"]), (.75, "dotted 1/8", 0))
        self.assertEqual((p["efb"], p["feedback_pct"]), (64, 50))
        self.assertEqual((p["eon"], p["echo_voices"], p["echo_voice_count"]), (133, [0, 2, 7], 3))
        self.assertEqual(p["wet_dry_ratio"], [.25, .25])
        self.assertFalse(p["phase_inverted"])
        self.assertFalse(p["suggestion"]["bypass"])
        self.assertAlmostEqual(p["suggestion"]["wet_send_db"], 20*math.log10(.25))
        self.assertEqual(p["suggestion"]["feedback_pct"], 50)
        self.assertEqual(p["suggestion"]["delay_ms"], 192)
        self.assertEqual(p["fir"]["shape"], "low-pass")
        self.assertEqual(p["fir"]["gain_db"]["0"], 0)
        self.assertAlmostEqual(p["suggestion"]["lowpass_hz"], 1781.03, places=2)
        self.assertIsNone(p["suggestion"]["highpass_hz"])

    def test_inverted_wide_signed_mix_and_negative_feedback(self):
        p = spc.parse_spc(snapshot(mvol=(-128, 64), evol=(64, -16), efb=-32, eon=255, edl=255))
        self.assertEqual(p["mvol"], [-128, 64])
        self.assertEqual(p["evol"], [64, -16])
        self.assertEqual(p["wet_dry_ratio"], [.5, .25])
        self.assertAlmostEqual(p["stereo_wet_dry_ratio"], math.sqrt((64**2+16**2)/(128**2+64**2)))
        self.assertEqual(p["echo_voice_count"], 8)
        self.assertEqual(p["delay_ms"], 240)
        self.assertTrue(p["phase_inverted"])
        self.assertEqual(p["feedback_pct"], -25)
        self.assertEqual(p["suggestion"]["feedback_pct"], -25)
        self.assertIn("Invert wet R", p["suggestion"]["stereo_hint"])
        self.assertIn("mono", p["suggestion"]["stereo_hint"])

    def test_zero_mvol_and_zero_length_are_not_bypass(self):
        p = spc.parse_spc(snapshot(mvol=(0, 0), edl=0, tagged=False))
        self.assertIsNone(p["song"])
        self.assertIsNone(p["game"])
        self.assertEqual(p["delay_ms"], 0)
        self.assertIsNone(p["nearest"])
        self.assertEqual(p["wet_dry_ratio"], [None, None])
        self.assertIsNone(p["stereo_wet_dry_ratio"])
        self.assertIsNone(p["suggestion"]["wet_send_db"])
        self.assertFalse(p["suggestion"]["bypass"])
        self.assertEqual(spc.parse_spc(snapshot(mvol=(0, 50)))["wet_dry_ratio"], [None, .5])
        json.dumps(p, allow_nan=False)

    def test_dry_muted_and_write_disabled(self):
        for kwargs, reason in [({"eon": 0}, "no echo sends"), ({"evol": (0, 0)}, "zero echo return"),
                               ({"flags": 32}, "echo writes disabled"), ({"flags": 64}, "DSP muted"),
                               ({"taps": ()}, "zero FIR")]:
            with self.subTest(kwargs=kwargs):
                p = spc.parse_spc(snapshot(**kwargs))
                self.assertEqual(p["bypass_reasons"], [reason])
                self.assertTrue(p["suggestion"]["bypass"])
                self.assertIsNone(p["suggestion"]["wet_send_db"])
                json.dumps(p, allow_nan=False)

    def test_reject_malformed_and_bad_bpm(self):
        data = snapshot()
        for raw in (b"", data[:-1], b"x" + data[1:], data.replace(b"0.30", b"0.20")):
            with self.assertRaises(ValueError):
                spc.parse_spc(raw)
        for bpm in (-1, 0, math.nan, math.inf):
            with self.assertRaises(ValueError):
                spc.parse_spc(data, bpm)


class FilterTest(unittest.TestCase):
    def test_raw_taps_and_all_probes_against_direct_complex_sum(self):
        taps = [127, -128, 3, 61, -9, 11, 32, -20]
        f = spc.parse_spc(snapshot(taps))["fir"]
        self.assertEqual(f["taps"], taps)
        self.assertEqual(f["coefficients"], [t/128 for t in taps])
        for hz in (0, 250, 1000, 3000, 6000, 10000):
            h = sum(t/128 * cmath.exp(-2j * math.pi * hz * i / 32000) for i, t in enumerate(taps))
            self.assertAlmostEqual(f["gain_db"][str(hz)], 20 * math.log10(abs(h)), places=10)

    def test_high_pass_shimmer_and_exact_dc_null(self):
        p = spc.parse_spc(snapshot((64, -64)))
        f = p["fir"]
        self.assertEqual(f["shape"], "high-pass")
        self.assertIsNone(f["gain_db"]["0"])
        self.assertIsNone(f["lowpass_hz"])
        expected = 32000 / math.pi * math.asin(10**(-3/20))
        self.assertAlmostEqual(p["suggestion"]["highpass_hz"], expected, places=3)
        self.assertLess(f["gain_db"]["250"], f["gain_db"]["10000"])
        json.dumps(p, allow_nan=False)

    def test_band_pass_and_notch(self):
        f = spc.parse_spc(snapshot((64, 0, -64)))["fir"]
        self.assertEqual(f["shape"], "band-pass")
        self.assertAlmostEqual(f["highpass_hz"], 4006.05, places=2)
        self.assertAlmostEqual(f["lowpass_hz"], 11993.95, places=2)
        p = spc.parse_spc(snapshot((64, 0, 64)))
        self.assertEqual(p["fir"]["shape"], "notch")
        self.assertEqual(p["suggestion"]["notch_hz"], 8000)
        self.assertIsNone(p["fir"]["lowpass_hz"])

    def test_flat_silent_and_feedback_safety(self):
        flat = spc.parse_spc(snapshot((127,)))["fir"]
        self.assertEqual(flat["shape"], "flat")
        self.assertIsNone(flat["lowpass_hz"])
        self.assertAlmostEqual(flat["gain_db"]["10000"], 20*math.log10(127/128))
        silent = spc.parse_spc(snapshot(()))["fir"]
        self.assertEqual(silent["shape"], "silent")
        self.assertIsNone(silent["peak_db"])
        self.assertTrue(all(g is None for g in silent["gain_db"].values()))
        p = spc.parse_spc(snapshot((-128, -128), efb=-128))
        self.assertEqual(p["feedback_pct"], -100)
        self.assertAlmostEqual(p["suggestion"]["feedback_pct"], -47.5)


class CliTest(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-B", spc.__file__, *args], capture_output=True, text=True)

    def test_single_and_recursive_with_bad_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "nested"
            folder.mkdir()
            source = folder / "test.SPC"
            source.write_bytes(snapshot(evol=(-25, 25)))
            (root / "bad.spc").write_bytes(b"broken")
            (root / "ignore.bin").write_bytes(snapshot())
            (root / "flat.spc").write_bytes(snapshot((127,), edl=0))
            out, report = root/"out"/"stats.json", root/"docs"/"stats.md"
            r = self.run_cli(source, "--out", out, "--bpm", "150")
            self.assertEqual(r.returncode, 0, r.stderr)
            data = json.loads(out.read_text())
            self.assertEqual(len(data["profiles"]), 1)
            self.assertAlmostEqual(data["profiles"][0]["quarter_notes"], .24)
            r = self.run_cli(root, "--out", out, "--report", report)
            self.assertEqual(r.returncode, 0, r.stderr)
            data = json.loads(out.read_text())
            self.assertEqual([p["file"] for p in data["profiles"]], ["flat.spc", "nested/test.SPC"])
            self.assertEqual([p["file"] for p in data["skipped"]], ["bad.spc"])
            for fragment in ("Storm", "World", "bad.spc", "Invert wet L", "low-pass", "1781.03"):
                self.assertIn(fragment, report.read_text())

    def test_cli_rejects_empty_invalid_and_output_collisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "stats.json"
            self.assertEqual(self.run_cli(root, "--out", out).returncode, 2)
            source = root / "input.spc"
            source.write_bytes(b"bad")
            self.assertEqual(self.run_cli(source, "--out", out).returncode, 2)
            source.write_bytes(snapshot())
            self.assertEqual(self.run_cli(root, "--out", source).returncode, 2)
            self.assertEqual(self.run_cli(root, "--out", out, "--report", out).returncode, 2)
            self.assertEqual(source.read_bytes(), snapshot())
            self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
