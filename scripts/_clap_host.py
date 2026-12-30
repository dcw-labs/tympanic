"""Stereo CLAP host for Tympanic, native or inside the REAPER Flatpak."""

import argparse
import base64
import ctypes
from contextlib import ExitStack
from dataclasses import dataclass, field, replace
from fractions import Fraction
import math
import os
from pathlib import Path
import re
import sys

CLAP_CORE_EVENT_SPACE_ID = 0
CLAP_EVENT_MIDI = 10


class ClapVersion(ctypes.Structure):
    _fields_ = [
        ("major", ctypes.c_uint32),
        ("minor", ctypes.c_uint32),
        ("revision", ctypes.c_uint32),
    ]


class ClapHost(ctypes.Structure):
    pass


HOST_GET_EXT_FN = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.POINTER(ClapHost), ctypes.c_char_p)
HOST_REQ_FN = ctypes.CFUNCTYPE(None, ctypes.POINTER(ClapHost))

ClapHost._fields_ = [
    ("clap_version", ClapVersion),
    ("host_data", ctypes.c_void_p),
    ("name", ctypes.c_char_p),
    ("vendor", ctypes.c_char_p),
    ("url", ctypes.c_char_p),
    ("version", ctypes.c_char_p),
    ("get_extension", HOST_GET_EXT_FN),
    ("request_restart", HOST_REQ_FN),
    ("request_process", HOST_REQ_FN),
    ("request_callback", HOST_REQ_FN),
]


class ClapPlugin(ctypes.Structure):
    pass


class ClapAudioBuffer(ctypes.Structure):
    _fields_ = [
        ("data32", ctypes.POINTER(ctypes.POINTER(ctypes.c_float))),
        ("data64", ctypes.c_void_p),
        ("channel_count", ctypes.c_uint32),
        ("latency", ctypes.c_uint32),
        ("constant_mask", ctypes.c_uint64),
    ]


class ClapEventHeader(ctypes.Structure):
    _fields_ = [
        ("size", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("space_id", ctypes.c_uint16),
        ("type", ctypes.c_uint16),
        ("flags", ctypes.c_uint32),
    ]


class ClapEventMidi(ctypes.Structure):
    _fields_ = [
        ("header", ClapEventHeader),
        ("port_index", ctypes.c_uint16),
        ("data", ctypes.c_uint8 * 3),
    ]


class ClapInputEvents(ctypes.Structure):
    pass


IN_EV_SIZE_FN = ctypes.CFUNCTYPE(ctypes.c_uint32, ctypes.POINTER(ClapInputEvents))
IN_EV_GET_FN = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.POINTER(ClapInputEvents), ctypes.c_uint32)

ClapInputEvents._fields_ = [
    ("ctx", ctypes.c_void_p),
    ("size", IN_EV_SIZE_FN),
    ("get", IN_EV_GET_FN),
]


class ClapOutputEvents(ctypes.Structure):
    pass


OUT_EV_PUSH_FN = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.POINTER(ClapOutputEvents), ctypes.c_void_p)

ClapOutputEvents._fields_ = [
    ("ctx", ctypes.c_void_p),
    ("try_push", OUT_EV_PUSH_FN),
]


class ClapProcess(ctypes.Structure):
    _fields_ = [
        ("steady_time", ctypes.c_int64),
        ("frames_count", ctypes.c_uint32),
        ("transport", ctypes.c_void_p),
        ("audio_inputs", ctypes.POINTER(ClapAudioBuffer)),
        ("audio_outputs", ctypes.POINTER(ClapAudioBuffer)),
        ("audio_inputs_count", ctypes.c_uint32),
        ("audio_outputs_count", ctypes.c_uint32),
        ("in_events", ctypes.POINTER(ClapInputEvents)),
        ("out_events", ctypes.POINTER(ClapOutputEvents)),
    ]


PLUGIN_INIT_FN = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.POINTER(ClapPlugin))
PLUGIN_VOID_FN = ctypes.CFUNCTYPE(None, ctypes.POINTER(ClapPlugin))
PLUGIN_ACTIVATE_FN = ctypes.CFUNCTYPE(
    ctypes.c_bool, ctypes.POINTER(ClapPlugin), ctypes.c_double, ctypes.c_uint32, ctypes.c_uint32
)
PLUGIN_PROCESS_FN = ctypes.CFUNCTYPE(
    ctypes.c_int32, ctypes.POINTER(ClapPlugin), ctypes.POINTER(ClapProcess)
)
PLUGIN_GET_EXT_FN = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.POINTER(ClapPlugin), ctypes.c_char_p)

ClapPlugin._fields_ = [
    ("desc", ctypes.c_void_p),
    ("plugin_data", ctypes.c_void_p),
    ("init", PLUGIN_INIT_FN),
    ("destroy", PLUGIN_VOID_FN),
    ("activate", PLUGIN_ACTIVATE_FN),
    ("deactivate", PLUGIN_VOID_FN),
    ("start_processing", PLUGIN_INIT_FN),
    ("stop_processing", PLUGIN_VOID_FN),
    ("reset", PLUGIN_VOID_FN),
    ("process", PLUGIN_PROCESS_FN),
    ("get_extension", PLUGIN_GET_EXT_FN),
    ("on_main_thread", PLUGIN_VOID_FN),
]


class ClapPluginFactory(ctypes.Structure):
    _fields_ = [
        ("get_plugin_count", ctypes.CFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p)),
        ("get_plugin_descriptor", ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32)),
        (
            "create_plugin",
            ctypes.CFUNCTYPE(
                ctypes.POINTER(ClapPlugin),
                ctypes.c_void_p,
                ctypes.POINTER(ClapHost),
                ctypes.c_char_p,
            ),
        ),
    ]


class ClapPluginEntry(ctypes.Structure):
    _fields_ = [
        ("clap_version", ClapVersion),
        ("init", ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_char_p)),
        ("deinit", ctypes.CFUNCTYPE(None)),
        ("get_factory", ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_char_p)),
    ]


class ClapIStream(ctypes.Structure):
    pass


ISTREAM_READ_FN = ctypes.CFUNCTYPE(
    ctypes.c_int64, ctypes.POINTER(ClapIStream), ctypes.c_void_p, ctypes.c_uint64
)
ClapIStream._fields_ = [("ctx", ctypes.c_void_p), ("read", ISTREAM_READ_FN)]


class ClapOStream(ctypes.Structure):
    pass


OSTREAM_WRITE_FN = ctypes.CFUNCTYPE(
    ctypes.c_int64, ctypes.POINTER(ClapOStream), ctypes.c_void_p, ctypes.c_uint64
)
ClapOStream._fields_ = [("ctx", ctypes.c_void_p), ("write", OSTREAM_WRITE_FN)]


class ClapPluginState(ctypes.Structure):
    _fields_ = [
        (
            "save",
            ctypes.CFUNCTYPE(
                ctypes.c_bool, ctypes.POINTER(ClapPlugin), ctypes.POINTER(ClapOStream)
            ),
        ),
        (
            "load",
            ctypes.CFUNCTYPE(
                ctypes.c_bool, ctypes.POINTER(ClapPlugin), ctypes.POINTER(ClapIStream)
            ),
        ),
    ]


TAPE = "org.chowdsp.CHOWTapeModel"
PLUGIN_MAP = {
    TAPE: "/app/extensions/Plugins/CHOWTapeModel/clap/CHOWTapeModel.clap",
    "org.surge-synth-team.surge-xt": "/app/extensions/Plugins/Surge-XT/clap/Surge XT.clap",
    "com.digital-suburban.dexed": "/app/extensions/Plugins/Dexed/clap/Dexed.clap",
    "michaelwillis.dragonfly.hall": "/app/extensions/Plugins/DragonflyReverb/clap/DragonflyHallReverb.clap",
    "michaelwillis.dragonfly.room": "/app/extensions/Plugins/DragonflyReverb/clap/DragonflyRoomReverb.clap",
    "trummerschlunk.master_me": "/app/extensions/Plugins/master_me/clap/master_me.clap",
}
FLATPAK_PLUGINS = Path("/app/extensions/Plugins")


def locate_plugin(plugin_id):
    """Only load known filenames, even when searching user-provided roots."""
    expected = Path(PLUGIN_MAP[plugin_id])
    if expected.is_file():
        return expected
    for path in sorted(FLATPAK_PLUGINS.glob(f"*/clap/{expected.name}")):
        if path.is_file():
            return path
    roots = [Path(p).expanduser() for p in os.getenv("CLAP_PATH", "").split(os.pathsep) if p]
    roots.extend((Path.home() / ".clap", Path("/usr/lib/clap"), Path("/usr/local/lib/clap")))
    for root in roots:
        for path in sorted(root.rglob(expected.name)):
            if path.is_file():
                return path.absolute()
    raise RuntimeError(f"Missing {expected.name} ({plugin_id}). Install the Flatpak extension "
                       "or set CLAP_PATH to a native plugin directory.")


_LOADED_LIBS = {}
_HOST_REFS = []


def make_host():
    def _get_ext(host, ext_id):
        return None

    def _noop(host):
        pass

    cb_ext = HOST_GET_EXT_FN(_get_ext)
    cb_req = HOST_REQ_FN(_noop)
    host = ClapHost(
        ClapVersion(1, 2, 0),
        None,
        b"TympanicRenderer",
        b"Tympanic",
        b"https://github.com/dcw-labs/tympanic",
        b"1.0",
        cb_ext,
        cb_req,
        cb_req,
        cb_req,
    )
    _HOST_REFS.append((host, cb_ext, cb_req))
    return host


def get_factory(plugin_id: str):
    path = str(locate_plugin(plugin_id))
    if path not in _LOADED_LIBS:
        lib = ctypes.CDLL(path)
        entry = ClapPluginEntry.in_dll(lib, "clap_entry")
        ok = entry.init(path.encode("utf-8"))
        if not ok:
            raise RuntimeError(f"clap_entry.init failed for {path}")
        fac_ptr = entry.get_factory(b"clap.plugin-factory")
        if not fac_ptr:
            raise RuntimeError(f"No plugin factory for {path}")
        factory = ctypes.cast(fac_ptr, ctypes.POINTER(ClapPluginFactory)).contents
        _LOADED_LIBS[path] = (lib, entry, fac_ptr, factory)
    return _LOADED_LIBS[path][2], _LOADED_LIBS[path][3]


def load_state(plugin_ptr, state_bytes: bytes):
    if not state_bytes:
        return True
    ext_ptr = plugin_ptr.contents.get_extension(plugin_ptr, b"clap.state")
    if not ext_ptr:
        return False
    state_ext = ctypes.cast(ext_ptr, ctypes.POINTER(ClapPluginState)).contents
    pos = [0]

    def _read(stream, buf, size):
        rem = len(state_bytes) - pos[0]
        if rem <= 0:
            return 0
        n = min(rem, size)
        ctypes.memmove(buf, state_bytes[pos[0] : pos[0] + n], n)
        pos[0] += n
        return n

    cb = ISTREAM_READ_FN(_read)
    istream = ClapIStream(None, cb)
    return bool(state_ext.load(plugin_ptr, ctypes.byref(istream)))


INSTRUMENTS = {"org.surge-synth-team.surge-xt", "com.digital-suburban.dexed"}


@dataclass
class Track:
    name: str = ""
    volume: float = 1.0
    pan: float = 0.0
    receives: list = field(default_factory=list)
    effects: list = field(default_factory=list)
    events: list = field(default_factory=list)
    ppqn: int = 0
    mute: bool = False
    solo: bool = False
    number: int = 0

    @property
    def stem_name(self):
        name = self.name.removeprefix(f"{self.number:02d}. ")
        label = re.sub(r"[^\w.-]+", "_", name).strip("._")[:50] or "instrument"
        return f"{self.number:02d}_{label}"


def channel_event(words):
    if len(words) not in (4, 5) or any(not re.fullmatch("[0-9a-fA-F]{2}", w) for w in words[2:]):
        raise ValueError("Malformed MIDI channel event")
    delta = int(words[1])
    status, *data = (int(w, 16) for w in words[2:])
    kind = status >> 4
    # Tympanic can also write a trailing 00 for a two-byte message.
    if kind in (12, 13):
        if len(data) == 1:
            data.append(0)
        elif data[1] != 0:
            raise ValueError("Invalid MIDI padding")
    if delta < 0 or not 8 <= kind <= 14 or len(data) != 2 or max(data) > 127:
        raise ValueError("Invalid MIDI channel event")
    return delta, status, data[0], data[1]


def tempo_value(word, *, time=False):
    value = float(word)
    if not math.isfinite(value) or value < 0 or (not time and value == 0):
        raise ValueError(f"Invalid tempo {'time' if time else 'BPM'}: {word}")
    return Fraction(word)


def parse_rpp(path):
    """Read the subset emitted by reaper.blood. Reject unsupported routing."""
    stack, tracks, master = [], [], []
    bpm = None
    points = {}
    bypass = False
    plugin = None
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        parent = stack[-1] if stack else ""
        if line == ">":
            if not stack:
                raise ValueError("Unexpected closing bracket")
            stack.pop()
            if parent == "CLAP" and not bypass:
                if plugin not in PLUGIN_MAP:
                    raise ValueError(f"Unsupported active CLAP {plugin}")
                state = base64.b64decode("".join(encoded), validate=True)
                if not state and plugin != TAPE:
                    raise ValueError(f"Missing state for {plugin}. Forge the presets and re-export.")
                chain = master if stack[-1] == "MASTERFXLIST" else tracks[-1].effects
                chain.append((plugin, state))
            continue
        if parent == "STATE":
            encoded.append(line)
            continue
        words = line.split()
        tag = words[0]
        if tag.startswith("<"):
            stack.append(tag[1:])
            if tag == "<TRACK":
                tracks.append(Track(number=len(tracks) + 1))
            elif tag == "<CLAP":
                match = re.match(r'^<CLAP\s+"[^"]*"\s+(\S+)', line)
                if not match:
                    raise ValueError("Malformed CLAP header")
                plugin, encoded = match[1], []
            elif tag == "<SOURCE":
                if words[1] != "MIDI" or tracks[-1].ppqn:
                    raise ValueError("Expected one inline MIDI item per instrument")
                tick = 0
            elif parent in ("FXCHAIN", "MASTERFXLIST"):
                raise ValueError(f"Unsupported processor {tag}")
            continue
        if tag == "BYPASS":
            bypass = words[1] != "0" or words[2] != "0"
        elif parent == "REAPER_PROJECT" and tag == "TEMPO":
            bpm = tempo_value(words[1])
        elif parent == "TEMPOENVEX" and tag == "PT":
            # Tympanic writes square points. Interpret all points as steps.
            points[tempo_value(words[1], time=True)] = tempo_value(words[2])
        elif parent == "TRACK":
            track = tracks[-1]
            if tag == "NAME":
                track.name = line[5:].strip('"')
            elif tag == "VOLPAN":
                track.volume, track.pan = map(float, words[1:3])
            elif tag == "AUXRECV":
                if words[2] != "0" or float(words[4]) != 0:
                    raise ValueError("Only post-fader, centered receives are supported")
                track.receives.append((int(words[1]), float(words[3])))
            elif tag == "MUTESOLO":
                track.mute, track.solo = (int(v) != 0 for v in words[1:3])
        elif parent == "ITEM" and tag == "POSITION" and float(words[1]) != 0:
            raise ValueError("Expected MIDI items at project start")
        elif parent == "SOURCE":
            if tag == "HASDATA":
                tracks[-1].ppqn = int(words[2])
            elif tag in ("E", "e"):
                delta, *msg = channel_event(words)
                tick += delta
                tracks[-1].events.append((tick, *msg))
    if stack or not tracks or bpm is None:
        raise ValueError("Invalid or incomplete Tympanic project")
    for track in tracks:
        if len(track.effects) != 1:
            raise ValueError(f"{track.name}: expected one active CLAP instrument or return")
        is_synth = track.effects[0][0] in INSTRUMENTS
        if is_synth:
            if track.receives or track.ppqn <= 0 or not track.events:
                raise ValueError(f"{track.name}: missing MIDI or unsupported routing")
        elif track.events or not track.receives:
            raise ValueError(f"{track.name}: expected an effect return")
        for source, _ in track.receives:
            if not 0 <= source < len(tracks) or tracks[source].receives:
                raise ValueError("Expected a direct send from an instrument")
    if any(plugin in INSTRUMENTS for plugin, _ in master):
        raise ValueError("Instrument on master")
    points.setdefault(Fraction(0), bpm)
    return sorted(points.items()), tracks, master


def select_tracks(tracks, solo=None, dry=False):
    """Keep project track numbers for filenames, remap sends to the active mix."""
    soloed = any(t.solo for t in tracks)
    indices = {}
    active = []
    for i, track in enumerate(tracks):
        if track.receives or track.mute or (soloed and not track.solo):
            continue
        if solo is not None and solo.casefold() not in track.name.casefold():
            continue
        indices[i] = len(active)
        active.append(track)
    if not active:
        if solo is not None:
            raise ValueError(f"No active instrument tracks match --solo {solo!r}")
        raise ValueError("No active instrument tracks after MUTESOLO")
    if not dry:
        for track in tracks:
            sends = [(indices[i], gain) for i, gain in track.receives if i in indices and gain]
            if sends and not track.mute:
                active.append(replace(track, receives=sends))
    return active


def timeline(tempos, tracks, sr, tail, limit):
    # Integrate quarter notes through each segment, retaining fractional ticks
    # and samples until the final rounding of each event.
    segments = []
    beat = Fraction(0)
    for time, bpm in tempos:
        if segments:
            beat += (time - prev_time) * prev_bpm / 60
        segments.append((beat, time * sr, 60 * sr / bpm))
        prev_time, prev_bpm = time, bpm
    last = None
    for track in tracks:
        if not track.events:
            continue
        index = 0
        timed = []
        pedal = set()
        for tick, status, key, value in track.events:
            beat = Fraction(tick, track.ppqn)
            while index + 1 < len(segments) and beat >= segments[index + 1][0]:
                index += 1
            first, start, samples = segments[index]
            frame = round(start + (beat - first) * samples)
            # REAPER writes a CC123 at the item end, one buffer bar past the music.
            if status >> 4 in (8, 9):
                last = max(last or 0, frame)
            elif status >> 4 == 11 and key == 64:
                channel = status & 15
                if value >= 64:
                    pedal.add(channel)
                elif channel in pedal:
                    pedal.remove(channel)
                    if last is not None:
                        last = max(last, frame)
            timed.append((frame, status, key, value))
        track.events = timed
    if not last:
        raise ValueError("No playable notes")
    frames = last + round(tail * sr)
    return min(frames, round(limit * sr)) if limit else frames


def stereo(size, dtype=ctypes.c_float):
    return ((dtype * size)(), (dtype * size)())


def audio_buffer(pair):
    ptrs = (ctypes.POINTER(ctypes.c_float) * 2)(*pair)
    return ClapAudioBuffer(ptrs, None, 2, 0, 0)


class Plugin:
    """Hold callback and sample buffers alive through the final process call."""

    def __init__(self, stack, fx, rate, block, events=None):
        self.name, state = fx
        host = make_host()
        factory_ptr, factory = get_factory(self.name)
        ptr = factory.create_plugin(factory_ptr, ctypes.byref(host), self.name.encode())
        if not ptr:
            raise RuntimeError(f"Cannot create {self.name}")
        self.ptr = ptr
        plugin = ptr.contents
        stack.callback(plugin.destroy, ptr)
        if not plugin.init(ptr) or not load_state(ptr, state):
            raise RuntimeError(f"Cannot initialize or restore state for {self.name}")
        if not plugin.activate(ptr, rate, 1, block):
            raise RuntimeError(f"Cannot activate {self.name}")
        stack.callback(plugin.deactivate, ptr)
        if not plugin.start_processing(ptr):
            raise RuntimeError(f"Cannot start {self.name}")
        stack.callback(plugin.stop_processing, ptr)
        self.events = events or []
        self.cursor = 0
        self.pool = []
        pool = self.pool
        inputs = ClapInputEvents(
            None, IN_EV_SIZE_FN(lambda _: len(pool)),
            IN_EV_GET_FN(lambda _, i: ctypes.addressof(pool[i]) if i < len(pool) else None),
        )
        outputs = ClapOutputEvents(None, OUT_EV_PUSH_FN(lambda *_: True))
        self.input = stereo(block) if events is None else None
        self.output = stereo(block)
        self.proc = ClapProcess(
            0, block, None,
            ctypes.pointer(audio_buffer(self.input)) if self.input else None,
            ctypes.pointer(audio_buffer(self.output)), int(self.input is not None), 1,
            ctypes.pointer(inputs), ctypes.pointer(outputs),
        )

    def process(self, start, size, source=None):
        self.pool.clear()
        while self.cursor < len(self.events):
            pos, status, key, value = self.events[self.cursor]
            if pos >= start + size:
                break
            event = ClapEventMidi()
            event.header = ClapEventHeader(ctypes.sizeof(event), pos - start,
                                           CLAP_CORE_EVENT_SPACE_ID, CLAP_EVENT_MIDI, 0)
            event.data[:] = status, key, value
            self.pool.append(event)
            self.cursor += 1
        if source is not None:
            for dst, src in zip(self.input, source):
                ctypes.memmove(dst, src, size * 4)
        for buf in self.output:
            ctypes.memset(buf, 0, size * 4)
        self.proc.steady_time = start
        self.proc.frames_count = size
        if self.ptr.contents.process(self.ptr, ctypes.byref(self.proc)) == 0:
            raise RuntimeError(f"Process failed for {self.name}")
        return self.output


def mix_lib():
    lib = ctypes.CDLL(str(Path(__file__).with_name("_mix.so")))
    ptr = ctypes.c_void_p
    lib.mix_add.argtypes = [ptr, ptr, ptr, ptr, ctypes.c_size_t, ctypes.c_double, ctypes.c_double, ptr]
    lib.mix_add.restype = None
    lib.to_float.argtypes = [ptr, ptr, ctypes.c_size_t]
    lib.to_float.restype = None
    lib.interleave.argtypes = [ptr, ptr, ptr, ctypes.c_size_t]
    lib.interleave.restype = ctypes.c_int
    return lib


def render(project, output, rate, block, tail, limit, solo=None, dry=False, stems=False):
    tempos, tracks, master = parse_rpp(project)
    tracks = select_tracks(tracks, solo, dry)
    frames = timeline(tempos, tracks, rate, tail, limit)
    lib = mix_lib()
    bpm = float(tempos[0][1])
    changes = sum(a[1] != b[1] for a, b in zip(tempos, tempos[1:]))
    extra = f" ({changes} changes)" if changes else ""
    print(f"{bpm:g} BPM{extra}, {frames / rate:.3f} s at {rate} Hz", flush=True)
    with ExitStack() as stack:
        instruments = [tr for tr in tracks if not tr.receives]
        returns = [tr for tr in tracks if tr.receives]
        for tr in tracks:
            tr.stats = (ctypes.c_double * 2)()
            tr.gain = (tr.volume * min(1, 1 - tr.pan), tr.volume * min(1, 1 + tr.pan))
        for tr in instruments:
            tr.plugin = Plugin(stack, tr.effects[0], rate, block, tr.events)
        chain = [Plugin(stack, fx, rate, block) for fx in master]

        # Share the actual instrument take. Each stem needs independent wet
        # return state, and taps the mix before nonlinear master processing.
        mixes = []
        indices = [None]
        if stems:
            indices.extend(range(len(instruments)))
        for index in indices:
            path = Path(output)
            sources = instruments
            if index is not None:
                sources = [instruments[index]]
                path = path.with_name(sources[0].stem_name + ".raw")
            buses = []
            for tr in returns:
                sends = [(instruments[i], gain) for i, gain in tr.receives
                         if index is None or i == index]
                if not sends:
                    continue
                # A return fed by just this instrument already has the exact
                # wet signal for its stem, including any randomized modulation.
                if index is not None and len(sends) == len(tr.receives):
                    buses.append((tr, [], tr.plugin))
                else:
                    plugin = Plugin(stack, tr.effects[0], rate, block)
                    if index is None:
                        tr.plugin = plugin
                    buses.append((tr, sends, plugin))
            mixes.append((stack.enter_context(path.open("wb")), sources, buses, index is None))

        mix = stereo(block, ctypes.c_double)
        bus = stereo(block, ctypes.c_double)
        master_in = stereo(block)
        pcm = (ctypes.c_float * (block * 2))()
        for pos in range(0, frames, block):
            n = min(block, frames - pos)
            for tr in instruments:
                tr.plugin.process(pos, n)
            for raw, sources, buses, is_master in mixes:
                for buf in mix:
                    ctypes.memset(buf, 0, n * 8)
                for tr in sources:
                    lib.mix_add(*mix, *tr.plugin.output, n, *tr.gain, tr.stats if is_master else None)
                for tr, sends, plugin in buses:
                    if sends:
                        for buf in bus:
                            ctypes.memset(buf, 0, n * 8)
                        for source, send in sends:
                            l, r = source.gain
                            lib.mix_add(*bus, *source.plugin.output, n, l * send, r * send, None)
                        for dst, src in zip(plugin.input, bus):
                            lib.to_float(dst, src, n)
                        plugin.process(pos, n)
                    lib.mix_add(*mix, *plugin.output, n, *tr.gain, tr.stats if is_master else None)
                for dst, src in zip(master_in, mix):
                    lib.to_float(dst, src, n)
                data = master_in
                if is_master:
                    for effect in chain:
                        data = effect.process(pos, n, data)
                if not lib.interleave(pcm, *data, n):
                    raise RuntimeError(f"Non-finite samples in {raw.name}")
                raw.write(ctypes.string_at(pcm, n * 8))
        for tr in tracks:
            sq, peak = tr.stats
            rms_db = 10 * math.log10(max(sq / (frames * 2), 1e-24))
            peak_db = 20 * math.log10(max(peak, 1e-12))
            print(f"{tr.name:<38} RMS {rms_db:6.1f} dB   peak {peak_db:6.1f} dBFS")
        print("Active master:", ", ".join(p.name for p in chain) or "none", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("project")
    parser.add_argument("output")
    parser.add_argument("rate", type=int)
    parser.add_argument("block", type=int)
    parser.add_argument("tail", type=float)
    parser.add_argument("limit", type=float)
    parser.add_argument("--solo")
    parser.add_argument("--dry", action="store_true")
    parser.add_argument("--stems", action="store_true")
    try:
        render(**vars(parser.parse_args()))
    except (OSError, ValueError, RuntimeError, IndexError) as exc:
        sys.exit(f"CLAP render failed: {exc}")
    finally:
        for _, entry, _, _ in reversed(list(_LOADED_LIBS.values())):
            entry.deinit()
