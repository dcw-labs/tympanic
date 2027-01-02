"""Offline tests for the parts that do not load native CLAP binaries."""
from array import array
import ctypes
from fractions import Fraction
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import _clap_host as host
from _clap_host import (ART_DELAY, ClapEventTransport, ClapProcess, Plugin, TAPE,
                        locate_plugin, parse_rpp, select_tracks, stereo, timeline,
                        transport_blocks)
from render_rpp_clap import measure, projects, publish, spectral, stem_outputs

try:
    import numpy as np
except ImportError:
    np = None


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

EQ = "in.lsp-plug.para_equalizer_x8_stereo"
PLATE = "michaelwillis.dragonfly.plate"
ROOM = "michaelwillis.dragonfly.room"
HALL = "michaelwillis.dragonfly.hall"
DEXED = "com.digital-suburban.dexed"


def fx(name, state=""):
    preset = f"<STATE\n{state}\n>\n" if state else ""
    return f'BYPASS 0 0 0\n<CLAP "FX" {name} ""\n{preset}>\n'


def studio_project():
    source = RPP[RPP.index("  <TRACK"):RPP.rindex(">")].replace(
        "    >\n    <ITEM", fx(EQ) + "    >\n    <ITEM")
    second = source.replace('"Take"', '"Lead"').replace("YWJj", "ZGVm")
    project = ('<REAPER_PROJECT\nTEMPO 120 3 4\n<TEMPOENVEX\nPT .25 60 1\n>\n'
               '<MASTERFXLIST\n' + fx(TAPE) + '>\n' + source + second)
    for name, plugin in zip(("Room", "Hall", "Plate", "Echo"), (ROOM, HALL, PLATE, ART_DELAY)):
        project += f'<TRACK\nNAME "{name}"\nAUXRECV 0 0 0.5 0\n'
        if plugin != ROOM:
            project += "AUXRECV 1 0 0.25 0\n"
        project += "<FXCHAIN\n" + fx(plugin, "YWJj" if plugin in (ROOM, HALL) else "")
        project += fx(EQ) + ">\n>\n"
    return project + ">\n"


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
        for bad in (RPP.replace("YWJj", ""), RPP.replace("7 120", "7 nan"),
                    RPP.replace("E 837", "E -1"), RPP.replace("93 40", "93 ff"),
                    RPP.replace("BYPASS 1", "BYPASS 0"), RPP.rstrip()[:-1]):
            self.path.write_text(bad)
            with self.assertRaises(ValueError):
                parse_rpp(self.path)

    def test_channel_messages_reach_clap_with_channel_and_block_offsets(self):
        events = """e 0 e9 00 40
        E 1 af 40 7f
        E 0 d4 34
        E 0 d3 35 00
        e 1 c2 45
        E 835"""
        self.path.write_text(RPP.replace("E 837", events))
        tempos, tracks, _ = parse_rpp(self.path)
        expected = [(123, 0xe9, 0, 64), (124, 0xaf, 64, 127),
                    (124, 0xd4, 52, 0), (124, 0xd3, 53, 0), (125, 0xc2, 69, 0)]
        self.assertEqual(tracks[0].events[1:6], expected)
        timeline(tempos, tracks, 48000, 0, 0)
        plugin = Plugin.__new__(Plugin)
        plugin.delay_state = None
        plugin.events, plugin.pool, plugin.cursor = tracks[0].events, [], 0
        plugin.proc, plugin.output = ClapProcess(), stereo(64)
        plugin.ptr = SimpleNamespace(contents=SimpleNamespace(process=lambda *_: 1))
        event = next(transport_blocks(tempos, 48000, 64, 64))[2]
        plugin.process(3072, 64, ctypes.pointer(event))
        self.assertEqual([e.header.type for e in plugin.pool], [10] * len(plugin.pool))
        self.assertEqual([(e.header.time, *e.data) for e in plugin.pool[1:]],
                         [(tick * 25 - 3072, *data) for tick, *data in expected])

    def test_reject_malformed_channel_messages(self):
        for message in ("f1 00", "c0 01 02", "d0 80", "e0 7f", "e0 0 040",
                        "a0 gg 00", "90 12 80", "00 00 00", "c0"):
            with self.subTest(message=message), self.assertRaises(ValueError):
                self.path.write_text(RPP.replace("93 40 54", message))
                parse_rpp(self.path)

    def test_art_delay_refreshes_saved_settings_only_at_bpm_changes(self):
        self.path.write_text(studio_project())
        tempos, _, _ = parse_rpp(self.path)
        plugin = Plugin.__new__(Plugin)
        plugin.name, plugin.delay_state = ART_DELAY, b"saved taps"
        plugin.events, plugin.pool, plugin.cursor = [], [], 0
        plugin.proc, plugin.output = ClapProcess(), stereo(16)
        plugin.ptr = SimpleNamespace(contents=SimpleNamespace(process=lambda *_: 1))
        with patch.object(host, "load_state", return_value=True) as load:
            for pos, n, event in transport_blocks(tempos, 128, 16, 96):
                plugin.process(pos, n, ctypes.pointer(event))
                self.assertEqual(load.call_count, int(pos >= 32))
            load.assert_called_once_with(plugin.ptr, b"saved taps")

    def test_tempo_steps_are_sorted_and_integrated_without_rounding_ticks(self):
        # At .1251 s the change lands at tick 240.192. The next 240 ticks
        # run at 60 BPM, then the remaining 479.808 at 240 BPM.
        self.path.write_text(RPP.replace("PT 7 120 1", "PT .3751 240 1\n    PT .1251 60 1")
                             .replace("E 837", "E 357 e0 00 40\n        E 480"))
        tempos, tracks, _ = parse_rpp(self.path)
        self.assertEqual(timeline(tempos, tracks, 48000, 0, 0), 24002)
        # Tick 480 is just before the second step, at .3749 seconds.
        self.assertEqual([e[0] for e in tracks[0].events[:3]], [3075, 17995, 24002])

    def test_no_envelope_and_invalid_tempo_points(self):
        self.path.write_text(RPP[:RPP.index("  <TEMPOENVEX")] + RPP[RPP.index("  <MASTERFXLIST"):])
        tempos, tracks, _ = parse_rpp(self.path)
        self.assertEqual(timeline(tempos, tracks, 48000, 0, 0), 24000)
        for pt in ("0 inf", "0 nan", "1 0", "1 -5", "nan 100", "-1 100"):
            with self.subTest(pt=pt), self.assertRaises(ValueError):
                self.path.write_text(RPP.replace("PT 7 120", "PT " + pt))
                parse_rpp(self.path)

    def test_transport_layout_and_stepped_tempo_with_meter_change(self):
        self.assertEqual(ctypes.sizeof(ClapEventTransport), 104)
        self.assertEqual([field.offset for field in (
            ClapEventTransport.flags, ClapEventTransport.song_pos_beats,
            ClapEventTransport.tempo, ClapEventTransport.bar_start,
            ClapEventTransport.bar_number, ClapEventTransport.tsig_denom)],
            [16, 24, 40, 88, 96, 102])
        self.path.write_text(RPP.replace("PT 0 120 1 524295", "PT 1 60 1")
                             .replace("PT 7 120", "PT 2.5 180"))
        tempos, _, _ = parse_rpp(self.path)
        blocks = list(transport_blocks(tempos, 100, 64, 450))
        self.assertEqual([(p, n) for p, n, _ in blocks],
                         [(0, 64), (64, 36), (100, 64), (164, 64), (228, 22),
                          (250, 64), (314, 64), (378, 64), (442, 8)])
        for pos, _, event in blocks:
            h = event.header
            self.assertEqual((h.size, h.time, h.space_id, h.type, h.flags), (104, 0, 0, 9, 0))
            self.assertEqual((event.flags, event.tempo_inc), (31, 0))
            self.assertEqual(event.tempo, 120 if pos < 100 else 60 if pos < 250 else 180)
            seconds = Fraction(pos, 100)
            beat = 2 * seconds if pos < 100 else seconds + 1 if pos < 250 else 3 * seconds - 4
            self.assertEqual(event.song_pos_beats, round(beat * (1 << 31)))
            self.assertEqual(event.song_pos_seconds, round(seconds * (1 << 31)))
            self.assertEqual((event.tsig_num, event.tsig_denom), (7, 8) if pos < 250 else (4, 4))
            bar = 0 if pos < 250 else 1 if pos < 384 else 2
            self.assertEqual(event.bar_number, bar)
            self.assertEqual(event.bar_start, (0, 7 << 30, 15 << 30)[bar])

    def test_subsample_step_preserves_elapsed_beats(self):
        self.path.write_text(RPP.replace("PT 7 120 1 262148", "PT .1251 60 1"))
        tempos, _, _ = parse_rpp(self.path)
        pos, n, event = list(transport_blocks(tempos, 48000, 256, 6006))[-1]
        self.assertEqual((pos, n, event.tempo), (6005, 1, 60))
        self.assertEqual(event.song_pos_beats,
                         round((Fraction(6005, 48000) + Fraction(".1251")) * (1 << 31)))
        for invalid in (RPP.replace("7 8", "0 8"), RPP.replace("524295", "7")):
            self.path.write_text(invalid)
            with self.assertRaisesRegex(ValueError, "time signature"):
                parse_rpp(self.path)

    def routing(self, flags="0 0", bus="0 0"):
        second = RPP[RPP.index("  <TRACK"):RPP.rindex(">")].replace(
            'NAME "Take"', f'NAME "Tin Whistle"\n    MUTESOLO {flags} 0')
        self.path.write_text(RPP[:RPP.rindex(">")] + second + f"""  <TRACK
    NAME "Room"
    MUTESOLO {bus} 0
    AUXRECV 0 0 0.2 0
    AUXRECV 1 0 0.3 0
    <FXCHAIN
      BYPASS 0 0 0
      <CLAP "Room" michaelwillis.dragonfly.room ""
        <STATE
          YWJj
        >
      >
    >
  >
>
""")
        return parse_rpp(self.path)[1]

    def test_project_solo_and_mute_remap_return_sources(self):
        tracks = select_tracks(self.routing("0 2"))
        self.assertEqual([t.name for t in tracks], ["Tin Whistle", "Room"])
        self.assertEqual(tracks[1].receives, [(0, 0.3)])
        tracks = select_tracks(self.routing("1 0"))
        self.assertEqual(tracks[1].receives, [(0, 0.2)])
        self.assertEqual(len(select_tracks(self.routing(bus="1 0"))), 2)
        with self.assertRaisesRegex(ValueError, "No active"):
            select_tracks(self.routing("1 1"))

    def test_instrument_and_return_chains_and_invalid_orders(self):
        project = studio_project()
        self.path.write_text(project)
        _, tracks, master = parse_rpp(self.path)
        self.assertEqual(master, [(TAPE, b"")])
        self.assertEqual([[name for name, _ in t.effects] for t in tracks],
                         [[name, EQ] for name in (DEXED, DEXED, ROOM, HALL, PLATE, ART_DELAY)])
        self.assertEqual(tracks[-1].effects, [(ART_DELAY, b""), (EQ, b"")])
        for bad in (project.replace(fx(EQ), fx(DEXED, "YWJj"), 1),
                    project.replace(DEXED, EQ, 1).replace(fx(EQ), fx(DEXED, "YWJj"), 1),
                    project.replace(fx(PLATE), fx(PLATE) + fx(DEXED, "YWJj")),
                    project.replace(fx(PLATE), fx(DEXED, "YWJj")),
                    project.replace(fx(ART_DELAY) + fx(EQ), ""),
                    project.replace(fx(TAPE), fx(DEXED, "YWJj"))):
            self.path.write_text(bad)
            with self.assertRaises(ValueError):
                parse_rpp(self.path)

    def test_four_bus_mix_solo_and_stems_use_post_insert_audio(self):
        # Run the real mixer and Plugin.process with deterministic CLAP callbacks.
        root = self.path.parent
        self.path.write_text(studio_project())
        subprocess.run([os.getenv("CC", "cc"), "-shared", "-fPIC",
                        str(Path(host.__file__).with_name("_mix.c")),
                        "-o", str(root / "_mix.so"), "-lm"], check=True)
        calls = []

        def init(plugin, stack, effect, rate, block, events=None):
            plugin.name, state = effect
            plugin.delay_state = None
            plugin.events, plugin.pool, plugin.cursor = events or [], [], 0
            plugin.input = stereo(block) if events is None else None
            plugin.output, plugin.proc = stereo(block), ClapProcess()

            def process(ptr, proc):
                block_info = ctypes.cast(proc, ctypes.POINTER(ClapProcess)).contents
                calls.append((plugin.name, block_info.steady_time, block_info.transport.contents.tempo))
                for ch, buf in enumerate(plugin.output):
                    for i in range(block_info.frames_count):
                        if plugin.name == DEXED:
                            buf[i] = (1 if state == b"abc" else 4) * (ch + 1)
                        else:
                            gain = {EQ: 2, ROOM: 1, HALL: 2, PLATE: 3, ART_DELAY: 4, TAPE: .5}
                            buf[i] = plugin.input[ch][i] * gain[plugin.name]
                return 1

            plugin.ptr = SimpleNamespace(contents=SimpleNamespace(process=process))

        def check(file, left):
            data = array("f", (root / file).read_bytes())
            self.assertEqual(data.tolist(), [left, 2 * left] * 96)

        with (patch.object(Plugin, "__init__", init), patch.object(host, "__file__", str(root / "host.py")),
              patch("builtins.print"), patch("time.sleep") as sleep):
            def run(**kwargs):
                calls.clear()
                host.render(self.path, root / "mix.raw", 128, 64, 0, 0, **kwargs)
                for name, pos, bpm in calls:
                    self.assertEqual(bpm, 120 if pos in (-1, 0) else 60)

            # Two post-EQ signals (2, 8), sent at .5 and .25, with another
            # x2 EQ after each return. Only the master goes through Tape.
            run(stems=True)
            check("01_Take.raw", 2 + 2 * 10)
            check("02_Lead.raw", 8 + 4 * 9)
            check("mix.raw", 33)
            self.assertEqual(calls.count((ROOM, 0, 120)), 1)
            self.assertEqual(calls.count((ART_DELAY, 0, 120)), 3)
            self.assertEqual(calls.count((ART_DELAY, -1, 120)), 3)
            sleep.assert_called_once()
            run(solo="lead", stems=True)
            check("mix.raw", 22)
            check("02_Lead.raw", 44)
            self.assertEqual(calls.count((ART_DELAY, 0, 120)), 1)
            run(solo="take")
            check("mix.raw", 11)
            run(dry=True)
            check("mix.raw", 5)
            self.assertNotIn(ART_DELAY, [name for name, _, _ in calls])

    def test_solo_filters_only_active_instruments_and_dry_omits_returns(self):
        tracks = self.routing()
        self.assertEqual(select_tracks(tracks, "WHIST")[1].receives, [(0, 0.3)])
        self.assertEqual(select_tracks(tracks, "tin", dry=True), [tracks[1]])
        self.assertEqual(len(select_tracks(tracks, "t")), 3)
        for pattern in ("room", "missing"):
            with self.assertRaisesRegex(ValueError, "--solo"):
                select_tracks(tracks, pattern)
        with self.assertRaisesRegex(ValueError, "--solo"):
            select_tracks(self.routing("0 1"), "take")

    def test_stem_collision_and_atomic_publication(self):
        self.routing()
        out = self.path.with_suffix(".wav")
        opts = SimpleNamespace(solo="whistle", dry=False, force=False)
        stem, = stem_outputs(self.path, out, opts)
        self.assertEqual(stem, out.parent / "My sketch_stems/02_Tin_Whistle.wav")
        stem.parent.mkdir()
        stem.write_bytes(b"keep")
        with self.assertRaisesRegex(ValueError, "--force"):
            stem_outputs(self.path, out, opts)
        staged = out.parent / "new.wav"
        staged.write_bytes(b"new")
        with self.assertRaises(FileExistsError):
            publish(staged, stem, False)
        self.assertEqual(stem.read_bytes(), b"keep")
        publish(staged, stem, True)
        self.assertEqual(stem.read_bytes(), b"new")

    def test_tape_can_use_default_state_and_alternate_plugin_locations(self):
        self.path.write_text(RPP.replace("BYPASS 1", "BYPASS 0").replace("unknown", TAPE))
        self.assertEqual(parse_rpp(self.path)[2], [(TAPE, b"")])
        root = self.path.parent
        native = root / "native/vendor/CHOWTapeModel.clap"
        extension = root / "plugins/ChowTapeModel/clap/CHOWTapeModel.clap"
        with (patch.dict(os.environ, CLAP_PATH=f"{root}/empty:{root}/native"),
              patch("_clap_host.FLATPAK_PLUGINS", root / "plugins"),
              patch.dict("_clap_host.PLUGIN_MAP", {TAPE: str(root / "missing/CHOWTapeModel.clap")})):
            native.parent.mkdir(parents=True)
            native.touch()
            self.assertEqual(locate_plugin(TAPE), native)
            extension.parent.mkdir(parents=True)
            extension.touch()
            self.assertEqual(locate_plugin(TAPE), extension)

    def test_studio_discovery_and_shared_lsp_factory(self):
        root = self.path.parent
        names = {PLATE: "DragonflyPlateReverb.clap",
                 "michaelwillis.dragonfly.early": "DragonflyEarlyReflections.clap",
                 "org.surge-synth-team.surge-xt-fx": "Surge XT Effects.clap"}
        lsp = (ART_DELAY, EQ, "in.lsp-plug.para_equalizer_x16_stereo", "in.lsp-plug.slap_delay_stereo")
        names.update(dict.fromkeys(lsp, "lsp-plugins.clap"))
        native = root / "native" / "vendor"
        native.mkdir(parents=True)
        with (patch.dict(os.environ, CLAP_PATH=str(native.parent)),
              patch.object(host, "FLATPAK_PLUGINS", root / "plugins"),
              patch.dict(host.PLUGIN_MAP, {k: str(root / v) for k, v in names.items()})):
            for plugin, filename in names.items():
                (native / filename).touch()
                self.assertEqual(locate_plugin(plugin), native / filename)
            factory = host.ClapPluginFactory()
            entry = SimpleNamespace(init=lambda _: True, get_factory=lambda _: ctypes.addressof(factory))
            with (patch.object(host, "_LOADED_LIBS", {}), patch("ctypes.CDLL") as load,
                  patch.object(host.ClapPluginEntry, "in_dll", return_value=entry)):
                factories = [host.get_factory(name)[1] for name in lsp]
                self.assertTrue(all(f is factories[0] for f in factories))
                load.assert_called_once_with(str(native / "lsp-plugins.clap"))
            extension = root / "plugins" / "LSP" / "clap" / "lsp-plugins.clap"
            extension.parent.mkdir(parents=True)
            extension.touch()
            self.assertEqual(locate_plugin(EQ), extension)
        for plugin, filename in names.items():
            self.assertEqual(Path(host.PLUGIN_MAP[plugin]).name, filename)

    @unittest.skipIf(np is None, "NumPy unavailable")
    def test_stereo_spectral_energy_crest_and_phase(self):
        t = np.arange(48000) / 48000
        for name, hz in (("sub", 40), ("bass", 150), ("low_mid", 500),
                         ("mid", 1500), ("pres", 4000), ("air", 10000)):
            with self.subTest(band=name):
                tone = np.sin(2 * np.pi * hz * t)
                stats = spectral(np.column_stack((tone, -tone)), 48000)
                self.assertAlmostEqual(stats["bands_db"][name], 0, delta=0.05)
                self.assertAlmostEqual(stats["crest_db"], 3.01, delta=0.02)
                self.assertAlmostEqual(stats["correlation"], -1)
        pair = np.column_stack((tone, np.sin(2 * np.pi * 500 * t)))
        stats = spectral(pair, 48000)
        self.assertAlmostEqual(stats["correlation"], 0)
        for band in ("low_mid", "air"):
            self.assertAlmostEqual(stats["bands_db"][band], -3.01, delta=0.02)
        self.assertEqual(spectral(np.zeros((420, 2)), 48000)["correlation"], 0)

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
