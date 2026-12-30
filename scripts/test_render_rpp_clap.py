"""Offline tests for the parts that do not load native CLAP binaries."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from _clap_host import parse_rpp, timeline
from render_rpp_clap import measure, projects


RPP = """<REAPER_PROJECT
  TEMPO 120 7 8
  <TEMPOENVEX
    PT 0 120 1 524295
    PT 7 120 1 262148
  >
  <MASTERFXLIST
    BYPASS 1 0 0
    <CLAP "Tape" unknown ""
    >
  >
  <TRACK 1
    NAME "Take"
    <FXCHAIN
      BYPASS 0 0 0
      <CLAP "Dexed" com.digital-suburban.dexed ""
        <STATE
          YWJj
        >
      >
    >
    <ITEM
      POSITION 0
      <SOURCE MIDI
        HASDATA 1 960 QN
        E 123 93 40 54
        E 837 83 40 00
        E 9600 b0 7b 00
      >
    >
  >
>
"""


class PreviewTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "My sketch.rpp"
        self.path.write_text(RPP)

    def test_timing_and_state(self):
        bpm, tracks, master = parse_rpp(self.path)
        self.assertFalse(master)
        self.assertEqual(tracks[0].effects[0][1], b"abc")
        self.assertEqual(timeline(bpm, tracks, 48000, 3, 0), 168000)
        self.assertEqual(tracks[0].events[1][0], 24000)
        self.assertEqual(tracks[0].events[0][1], 0x93)

    def test_reject_incomplete_or_unsupported_sessions(self):
        for bad in (RPP.replace("YWJj", ""), RPP.replace("7 120", "7 140"),
                    RPP.replace("E 837", "E -1"), RPP.replace("93 40", "93 ff"),
                    RPP.replace("BYPASS 1", "BYPASS 0"), RPP.rstrip()[:-1]):
            self.path.write_text(bad)
            with self.assertRaises(ValueError):
                parse_rpp(self.path)

    def test_pedal_extends_tail_and_limit_caps_it(self):
        self.path.write_text(RPP.replace("E 837", "E 0 b3 40 7f\n        E 837")
                             .replace("E 9600", "E 960 b3 40 00\n        E 9600"))
        for limit, expected in [(0, 192000), (1.5, 72000)]:
            bpm, tracks, _ = parse_rpp(self.path)
            self.assertEqual(timeline(bpm, tracks, 48000, 3, limit), expected)

    @patch("render_rpp_clap.subprocess.run")
    def test_measure_uses_input_values_even_with_a_trailing_ffmpeg_summary(self, run):
        run.return_value.stderr = (
            'loudnorm\n{"input_i":"-16.2","input_tp":"-0.8","output_i":"-14"}\n[out] done'
        )
        self.assertEqual(measure(self.path), (-16.2, -0.8))

    def test_batch_and_existing_preview(self):
        out = self.path.parent / "previews" / "My sketch.wav"
        self.assertEqual(projects(self.path.parent, None, False), [(self.path, out)])
        out.parent.mkdir()
        out.touch()
        with self.assertRaises(ValueError):
            projects(self.path, None, False)
        self.assertEqual(projects(self.path, None, True)[0][1], out)


if __name__ == "__main__":
    unittest.main()
