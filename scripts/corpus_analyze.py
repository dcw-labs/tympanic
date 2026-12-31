#!/usr/bin/env python3
"""Measure local SMF files. Only unordered statistics leave the analyzer."""
import argparse
import csv
import json
import math
import re
import struct
from bisect import bisect_right
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from statistics import mean, median

import numpy as np


MODES = {
    "Ionian": (0, 2, 4, 5, 7, 9, 11), "Dorian": (0, 2, 3, 5, 7, 9, 10),
    "Phrygian": (0, 1, 3, 5, 7, 8, 10), "Lydian": (0, 2, 4, 6, 7, 9, 11),
    "Mixolydian": (0, 2, 4, 5, 7, 9, 10), "Aeolian": (0, 2, 3, 5, 7, 8, 10),
    "Locrian": (0, 1, 3, 5, 6, 8, 10), "HarmonicMinor": (0, 2, 3, 5, 7, 8, 11),
    "PhrygianDominant": (0, 1, 4, 5, 7, 8, 10),
}
CHORDS = {
    "maj": (0, 4, 7), "min": (0, 3, 7), "maj7": (0, 4, 7, 11),
    "min7": (0, 3, 7, 10), "dom7": (0, 4, 7, 10), "sus4": (0, 5, 7),
    "sus2": (0, 2, 7), "dim7": (0, 3, 6, 9), "m7b5": (0, 3, 6, 10),
}
DEGREES = "I bII ii bIII iii IV #IV V bVI vi bVII vii".split()
MOODS = {(1, 1): "Bright/Field", (1, -1): "Calm/Town",
         (-1, 1): "Tense/Battle-Boss", (-1, -1): "Melancholic/Dungeon"}
FX_CCS = {91: "Reverb", 93: "Chorus", 94: "Delay/variation", 74: "Brightness",
          71: "Resonance", 10: "Pan", 7: "Volume", 11: "Expression"}


@dataclass(frozen=True)
class Note:
    start: int
    end: int
    pitch: int
    channel: int = 0
    track: int = 0


@dataclass
class Song:
    ppq: int
    end: int
    notes: list
    meters: dict = field(default_factory=lambda: {0: (4, 4)})
    tempos: dict = field(default_factory=lambda: {0: 500000})
    keys: dict = field(default_factory=dict)
    names: dict = field(default_factory=dict)
    ccs: dict = field(default_factory=dict)


def vlq(buf, pos):
    value = 0
    for _ in range(4):
        if pos >= len(buf):
            raise ValueError("truncated VLQ")
        byte = buf[pos]
        pos += 1
        value = (value << 7) | (byte & 127)
        if byte < 128:
            return value, pos
    raise ValueError("overlong VLQ")


def read_track(buf, track, song, events):
    pos = tick = status = port = 0
    while pos < len(buf):
        delta, pos = vlq(buf, pos)
        tick += delta
        if pos >= len(buf):
            raise ValueError("missing status")
        if buf[pos] >= 128:
            status = buf[pos]
            pos += 1
        if 128 <= status < 240:
            code, ch = status >> 4, status & 15
            size = 1 if code in (12, 13) else 2
            if pos + size > len(buf) or max(buf[pos:pos+size]) > 127:
                raise ValueError("bad channel data")
            if code in (8, 9, 11):
                events.append((tick, track, port, ch, code, buf[pos], buf[pos+1]))
            pos += size
            continue
        if status not in (240, 247, 255):
            raise ValueError("missing running status or invalid SMF event")
        meta = status == 255
        status = 0
        if meta and pos >= len(buf):
            raise ValueError("missing meta type")
        kind = buf[pos] if meta else None
        pos += int(meta)
        size, pos = vlq(buf, pos)
        data = buf[pos:pos+size]
        if len(data) != size:
            raise ValueError("truncated meta/SysEx")
        pos += size
        if kind == 47:
            break
        if kind == 3:
            song.names[track] = data.decode("utf-8", "replace")
        elif kind == 33 and size:
            port = data[0]
        elif kind == 81 and size >= 3:
            tempo = int.from_bytes(data[:3], "big")
            if not tempo:
                raise ValueError("zero tempo")
            song.tempos[tick] = tempo
        elif kind == 88 and size >= 4:
            if not data[0] or data[1] > 15:
                raise ValueError("invalid meter")
            song.meters[tick] = (data[0], 1 << data[1])
        elif kind == 89 and size >= 2:
            song.keys[tick] = struct.unpack("bB", data[:2])
    song.end = max(song.end, tick)


def convert_smpte(song, events, division):
    fps, sub = 256 - (division >> 8), division & 255
    if fps not in (24, 25, 29, 30) or not sub:
        raise ValueError("invalid SMPTE division")
    rate = (30000 / 1001 if fps == 29 else fps) * sub
    song.ppq = 9600
    times = sorted(song.tempos)
    slopes = [song.ppq * 1e6 / rate / song.tempos[t] for t in times]
    offsets = [0.]
    for i, t in enumerate(times[1:]):
        offsets.append(offsets[-1] + (t - times[i]) * slopes[i])

    def convert(t):
        i = bisect_right(times, t) - 1
        return round(offsets[i] + (t - times[i]) * slopes[i])

    song.end = convert(song.end)
    for attr in ("meters", "tempos", "keys"):
        setattr(song, attr, {convert(t): v for t, v in getattr(song, attr).items()})
    return [(convert(e[0]), *e[1:]) for e in events]


def parse_smf(raw):
    if len(raw) < 14 or raw[:4] != b"MThd":
        raise ValueError("missing MThd")
    size, fmt, count, division = struct.unpack_from(">IHHH", raw, 4)
    if size < 6 or fmt not in (0, 1) or not count or (fmt == 0 and count != 1) or not division:
        raise ValueError("expected SMF 0 or 1 with valid division")
    song = Song(division, 0, [])
    events = []
    pos, track = 8 + size, 0
    while track < count:
        if pos + 8 > len(raw):
            raise ValueError("missing track")
        kind, length = struct.unpack_from(">4sI", raw, pos)
        pos += 8
        if pos + length > len(raw):
            raise ValueError("truncated chunk")
        if kind == b"MTrk":
            read_track(raw[pos:pos+length], track, song, events)
            track += 1
        pos += length
    if division & 0x8000:
        events = convert_smpte(song, events, division)

    # Independent voices can share a channel. Pair locally first, with a
    # cross-track fallback for split note-offs. CC64 is port/channel-wide.
    held = defaultdict(deque)
    deferred = defaultdict(list)
    pedal = set()

    def finish(note, end):
        start, pitch, ch, tr = note
        if end > start:
            song.notes.append(Note(start, end, pitch, ch, tr))

    for tick, tr, port, ch, code, a, b in sorted(events, key=lambda e: e[0]):
        bus = (port, ch)
        if code == 9 and b:
            held[bus, a].append((tick, a, ch, tr))
        elif code in (8, 9):
            queue = held[bus, a]
            if queue:
                note = next((n for n in queue if n[3] == tr), queue[0])
                queue.remove(note)
                if bus in pedal:
                    deferred[bus].append(note)
                else:
                    finish(note, tick)
        elif a in FX_CCS:
            song.ccs.setdefault(a, []).append((tick, port, ch, b))
        elif a == 64 and b >= 64:
            pedal.add(bus)
        elif a in (64, 120, 121, 123):
            if a in (64, 121):
                pedal.discard(bus)
            if a in (120, 123):
                for (key, _), queue in held.items():
                    if key == bus:
                        deferred[bus].extend(queue)
                        queue.clear()
            if a == 120 or bus not in pedal:
                for note in deferred.pop(bus, []):
                    finish(note, tick)
    for queue in (*held.values(), *deferred.values()):
        for note in queue:
            finish(note, song.end)
    song.notes.sort(key=lambda n: (n.start, -n.pitch))
    return song


def bar_grid(song):
    # Each signature change starts a new bar, even mid-measure.
    ticks = sorted(t for t in song.meters if t < song.end)
    bars = []
    for t, stop in zip(ticks, ticks[1:] + [song.end]):
        num, den = song.meters[t]
        length = song.ppq * 4 * num / den
        if len(bars) + (stop - t) / length > 100000:
            raise ValueError("excessive bar count")
        while t < stop:
            bars.append((t, min(t + length, stop), num, den))
            t += length
    return bars


def profile(templates):
    labels, vectors = [], []
    for name, offsets in templates.items():
        for root in range(12):
            labels.append((root, name))
            vectors.append([int((pc - root) % 12 in offsets) for pc in range(12)])
    return labels, np.array(vectors, dtype=float)


MODE_LABELS, SCALES = profile(MODES)
CHORD_LABELS, TONES = profile(CHORDS)
CHORD_WEIGHTS = TONES / np.sqrt(TONES.sum(axis=1, keepdims=True))


def mode_fit(hist, bass, key=None):
    mass = hist / hist.sum()
    roots = np.arange(len(MODE_LABELS)) % 12
    score = SCALES @ mass + .35 * mass[roots] + .08 * mass[(roots + 7) % 12]
    score += .32 * bass[roots] / max(1, bass.sum())
    if key:
        sharps, minor = key
        score += .01 * (roots == (7 * sharps + 9 * minor) % 12)
    i = int(score.argmax())
    return (*MODE_LABELS[i], max(0., 1 - float(SCALES[i] @ mass)))


def chord_fit(hist, bass, tonic):
    if np.count_nonzero(hist) < 2:
        return None
    low = int(bass.argmax())
    score = CHORD_WEIGHTS @ hist
    # A small bass preference disambiguates symmetric/suspended voicings.
    score[low::12] += .035 * hist.sum()
    root, quality = CHORD_LABELS[int(score.argmax())]
    return (root - tonic) % 12, quality, low != root


def harmony(chords):
    edges, roots, qualities = Counter(), Counter(), Counter()
    slash = thirds = chromatic = 0
    prev = None
    for chord in chords:
        if chord:
            root, quality, inverted = chord
            roots[str(root)] += 1
            qualities[quality] += 1
            slash += inverted
            if prev:
                edges[prev[0], root] += 1
                if (root - prev[0]) % 12 in (3, 4, 8, 9):
                    thirds += 1
                    family = {"maj": "M", "maj7": "M", "dom7": "M", "min": "m", "min7": "m"}
                    chromatic += quality in family and family[quality] == family.get(prev[1])
        prev = chord
    return dict(edges=edges, roots=roots, qualities=qualities, slash=slash,
                thirds=thirds, chromatic=chromatic, windows=len(chords))


def turnaround(chords):
    if len(chords) < 3 or not all((chords[-2], chords[-1], chords[0])):
        return None
    return "->".join(DEGREES[c[0]] for c in (chords[-2], chords[-1], chords[0]))


def transition_table(edges):
    counts = np.zeros((12, 12), dtype=np.int64)
    for pair, count in edges.items():
        counts[pair] = count
    p = (counts + 1) / (counts.sum(axis=1, keepdims=True) + 12)
    return dict(counts=counts.tolist(), probability=p.tolist(),
                log_prior=np.rint(100 * np.log(p)).astype(np.int64).tolist(),
                observations=int(counts.sum()))


def voice_slices(notes):
    changes = defaultdict(Counter)
    for n in notes:
        changes[n.start][n.pitch] += 1
        changes[n.end][n.pitch] -= 1
    active = Counter()
    times = sorted(changes)
    for t, end in zip(times, times[1:]):
        active.update(changes[t])
        for p in changes[t]:
            if active[p] == 0:
                del active[p]
        if active:
            yield t, end, sorted(active.elements())


# All inversions of major, minor, diminished and augmented triads.
CLOSE = {(a, b) for a in (3, 4) for b in (3, 4)}
CLOSE |= {(b, 12-a-b) for a, b in CLOSE} | {(12-a-b, a) for a, b in CLOSE}


def closed_low(pitches):
    low = set(p for p in pitches if p < 60)
    return len(low) >= 3 and any(p+a in low and p+a+b in low for p in low for a, b in CLOSE)


def melody(notes, song, split):
    groups = defaultdict(list)
    for n in notes:
        groups[n.channel if split else n.track].append(n)

    def rank(group):
        # Reward active, high, mostly monophonic parts. Avoid isolated accents.
        line = groups[group]
        count = len({n.start for n in line})
        name = song.names.get(line[0].track, "") if not split else ""
        hint = bool(re.search(r"\b(lead|melody|solo|whistle|flute)\b", name, re.I))
        return (median(n.pitch for n in line) + 18 * hint + 6 * bool(re.search(r"\blead\b", name, re.I)) + 20 * count / len(line)
                + 6 * math.log2(count) - 24 * (count == 1))

    group = max(groups, key=rank)
    line = groups[group]
    top = {}
    duration = last = 0
    for n in line:
        duration += max(0, n.end - max(last, n.start))
        last = max(last, n.end)
        top.setdefault(n.start, n)  # highest simultaneous attack
    attacks = list(top.values())
    intervals, contour = Counter(), Counter()
    phrases = []
    start, end = attacks[0].start, attacks[0].end
    for a, b in zip(attacks, attacks[1:]):
        if b.start - end >= song.ppq:
            phrases.append((end - start) / song.ppq)
            start = b.start
        else:
            delta = b.pitch - a.pitch
            intervals[("unison", "step", "third", "fourth_fifth", "wide")[
                bisect_right([1, 3, 5, 8], abs(delta))]] += 1
            contour["up" if delta > 0 else "down" if delta < 0 else "level"] += 1
        end = max(end, b.end)
    phrases.append((end - start) / song.ppq)
    return dict(melody_group=group, rest_ratio=1-duration/song.end,
                climax=max(attacks, key=lambda n: n.pitch).start/song.end,
                phrase_quarters=median(phrases), intervals=intervals, contour=contour)


def rhythm(notes, bars, ppq):
    slots = defaultdict(Counter)
    meters = Counter()
    for _, _, num, den in bars:
        meters[f"{num}/{den}"] += 1
    i = off = sync = 0
    for n in notes:
        while n.start >= bars[i][1]:
            i += 1
        t, end, num, den = bars[i]
        pos = (n.start - t) / ppq
        length = math.ceil(8 * num / den)
        slot = min(length - 1, int(pos * 2 + .5))
        slots[f"{num}/{den}"][str(slot)] += 1
        beat = 1.5 if den == 8 and num > 3 and num % 3 == 0 else 1.
        if abs(pos - round(pos / beat) * beat) > 1/32:
            off += 1
            sync += n.end > min(end, t + (math.floor(pos / beat) + 1) * beat * ppq)
    return dict(meters=meters, slots=dict(slots), off=off, sync=sync, onsets=len(notes))


def measure_fx(song, bars):
    result = {}
    for cc, events in song.ccs.items():
        # The final write at one tick sets the state heard until the next.
        # Count all writes for adoption and pan, only state changes for motion.
        lanes = defaultdict(dict)
        values = []
        for tick, port, ch, value in events:
            lanes[port, ch][tick] = value
            values.append(value)
        changes = span = 0
        for lane in lanes.values():
            states = list(lane.values())  # parse_smf merged tracks in tick order
            changes += sum(a != b for a, b in zip(states, states[1:]))
            span = max(span, max(states) - min(states))
        stats = dict(events=len(values), median_value=median(values), dynamic=bool(changes),
                     dynamic_range=span, events_per_bar=len(values)/bars,
                     changes_per_bar=changes/bars)
        if cc == 10:
            stats.update(mean_abs_deviation=mean(abs(v - 64) for v in values),
                         distinct_positions=len(set(values)))
        result[f"cc{cc}"] = stats
    return result


def summarize_fx(rows):
    result = {}
    for cc in FX_CCS:
        key = f"cc{cc}"
        files = [r["fx"][key] for r in rows if key in r["fx"]]

        def middle(field):
            return median(f[field] for f in files) if files else None

        stats = dict(files=len(files), adoption_rate=len(files)/len(rows) if rows else None,
                     median_value=middle("median_value"),
                     dynamic_rate=mean(f["dynamic"] for f in files) if files else None,
                     median_dynamic_range=middle("dynamic_range"),
                     median_events_per_bar=middle("events_per_bar"),
                     median_changes_per_bar=middle("changes_per_bar"))
        if cc == 10:
            stats.update(median_mean_abs_deviation=middle("mean_abs_deviation"),
                         median_distinct_positions=middle("distinct_positions"))
        result[key] = stats
    return result


def analyze(song, split=False, drums="auto"):
    def pitched(n):
        if drums == "keep":
            return True
        name = song.names.get(n.track, "")
        if drums == "auto" and re.search(r"\b(drum\w*|timpani|kick|snare|shaker|hihat|congas|bodhran|soft coastal pulse)\b", name, re.I):
            return False
        return n.channel != 9 or (drums == "auto" and bool(re.search(r"\b(bass|fretless)\b", name, re.I)))

    notes = [n for n in song.notes if pitched(n)]
    if not notes:
        raise ValueError("no pitched notes")
    bars = bar_grid(song)
    windows = [boundary for t, end, num, den in bars
               for boundary in (min(end, t + song.ppq*2*num/den), end)]
    hist, bass = np.zeros((len(windows), 12)), np.zeros((len(windows), 12))
    gaps, lows = Counter(), Counter()
    voices = pcs = closed = duration = idx = 0
    for t, end, pitches in voice_slices(notes):
        dt = end - t
        duration += dt
        lows[pitches[0]] += dt
        if len(pitches) > 1:
            gaps[pitches[1]-pitches[0]] += dt
        voices += dt * len(pitches)
        chroma = [p % 12 for p in pitches]
        pcs += dt * len(set(chroma))
        closed += dt * closed_low(pitches)
        weights = np.bincount(chroma, minlength=12)
        while t < end:
            while windows[idx] <= t:
                idx += 1
            stop = min(end, windows[idx])
            hist[idx] += weights * (stop-t)
            bass[idx, chroma[0]] += stop-t
            t = stop
    tonic, mode, color = mode_fit(hist.sum(0), bass.sum(0), song.keys.get(0))
    half = [chord_fit(h, b, tonic) for h, b in zip(hist, bass)]
    full = [chord_fit(h, b, tonic) for h, b in zip(
        hist.reshape(-1, 2, 12).sum(1), bass.reshape(-1, 2, 12).sum(1))]
    t, stop, num, den = bars[-1]
    if len(bars) > 1 and stop - t < song.ppq * 4 * num / den and notes[-1].start < t:
        # Ignore a final partial bar of releases only in bar-based statistics.
        bars.pop()
        full.pop()
        del half[-2:]
    return dict(tonic=tonic, mode=mode, color_rate=color, fx=measure_fx(song, len(bars)),
                bass=weighted_median(lows), gap=weighted_median(gaps),
                voices=voices/duration, pitch_classes=pcs/duration, low_triad_rate=closed/duration,
                bar=harmony(full), half_bar=harmony(half), turnaround=turnaround(full),
                **melody(notes, song, split), **rhythm(notes, bars, song.ppq))


def weighted_median(counts):
    remaining = sum(counts.values()) / 2
    for key in sorted(counts):
        remaining -= counts[key]
        if remaining <= 0:
            return key
    return None


def shares(counts):
    total = sum(counts.values())
    return {k: v / total for k, v in counts.items()} if total else {}


def pool(items):
    counts = Counter()
    for item in items:
        counts.update(item)
    return counts


def summarize_harmony(rows, matrices):
    edges = pool(row["edges"] for row in rows)
    qualities = pool(row["qualities"] for row in rows)
    roots = pool(row["roots"] for row in rows)
    n = sum(edges.values())
    windows = sum(row["windows"] for row in rows)
    known = sum(roots.values())
    changes = {f"{DEGREES[a]}->{DEGREES[b]}": c for (a, b), c in edges.items() if a != b}
    stats = dict(windows=windows, classified=known, roots=shares(roots), qualities=shares(qualities),
                 slash_rate=sum(r["slash"] for r in rows)/known if known else None,
                 third_motion_rate=sum(r["thirds"] for r in rows)/n if n else None,
                 chromatic_mediant_rate=sum(r["chromatic"] for r in rows)/n if n else None,
                 change_rate=sum(changes.values())/n if n else None)
    if matrices:
        stats["transitions"] = transition_table(edges) if n else None
        stats["top_changes"] = dict(Counter(changes).most_common(8))
    return stats


def summarize(rows, matrices=True):
    if not rows:
        return {"pieces": 0, "bar": {"transitions": None}, "half_bar": {"transitions": None},
                "fx": summarize_fx(rows)}
    result = {"pieces": len(rows), "fx": summarize_fx(rows) if matrices else rows[0]["fx"]}
    for name in ("bass", "gap", "rest_ratio", "climax", "phrase_quarters", "voices",
                 "pitch_classes", "low_triad_rate", "color_rate"):
        values = [r[name] for r in rows if r[name] is not None]
        aggregate = median if name in ("bass", "gap", "phrase_quarters") else mean
        result[name] = aggregate(values) if values else None
    result["modes"] = shares(Counter(r["mode"] for r in rows))
    result["tonics"] = shares(Counter(str(r["tonic"]) for r in rows))
    for key in ("intervals", "contour", "meters"):
        result[key] = shares(pool(r[key] for r in rows))
    for level in ("bar", "half_bar"):
        result[level] = summarize_harmony([r[level] for r in rows], matrices)
    if matrices:
        seams = Counter(r["turnaround"] for r in rows if r["turnaround"])
        result["seams"] = dict(seams)
        result["cadences"] = dict(pool({k.split("->", 1)[1]: v} for k, v in seams.items()))
    else:
        result["melody_group"] = rows[0]["melody_group"]
    result["onsets"] = sum(r["onsets"] for r in rows)
    result["offbeat_rate"] = sum(r["off"] for r in rows)/result["onsets"]
    result["syncopation_rate"] = sum(r["sync"] for r in rows)/result["onsets"]
    result["eighth_slots"] = {}
    for meter in result["meters"]:
        slots = pool(r["slots"].get(meter, {}) for r in rows)
        num, den = map(int, meter.split("/"))
        probs = shares(slots)
        result["eighth_slots"][meter] = [probs.get(str(i), 0.) for i in range(math.ceil(8*num/den))]
    return result


def platform(text):
    # Match complete tokens to avoid classifying PS2, SNES-like names or "business" as NES.
    text = re.sub(r"[^a-z0-9]+", " ", text.lower())
    for pattern, label in [
        (r"snes|sfc|spc|super nintendo(?: entertainment system)?|super famicom", "SNES"),
        (r"ps1|psx|psf|minipsf|playstation 1|playstation(?! (?:[2-5]|portable|vita)\b)", "PS1"),
        (r"nes|nintendo entertainment system|famicom", "NES"),
        (r"genesis|mega drive|megadrive", "Genesis"),
    ]:
        if re.search(r"\b(?:" + pattern + r")\b", text):
            return label
    return "Other"


def read_labels(path):
    exact, projected = {}, defaultdict(set)
    if path:
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            if not {"midi", "valence", "arousal"} <= set(reader.fieldnames or []):
                raise ValueError("expected midi,valence,arousal columns")
            for row in reader:
                if any(not row.get(k) for k in ("midi", "valence", "arousal")):
                    raise ValueError(f"incomplete CSV row {reader.line_num}")
                stem = Path(row["midi"].replace("\\", "/")).stem.casefold()
                v, a = float(row["valence"]), float(row["arousal"])
                if not (math.isfinite(v) and math.isfinite(a) and v and a):
                    continue
                label = (MOODS[1 if v > 0 else -1, 1 if a > 0 else -1], row.get("console", ""))
                if stem in exact and label != exact[stem]:
                    raise ValueError("conflicting CSV labels for same basename")
                exact[stem] = label
                projected[re.sub(r"_\d+$", "", stem)].add(label)
    return exact, projected


def meter_map(value):
    name, spec = value.split("=", 1)
    result = {}
    for point in spec.split(","):
        tick, meter = point.split(":")
        num, den = map(int, meter.split("/"))
        if int(tick) < 0 or not 1 <= num <= 255 or not 1 <= den <= 32768 or den & (den-1):
            raise ValueError("invalid meter map")
        result[int(tick)] = (num, den)
    if 0 not in result:
        raise ValueError("meter map must start at tick 0")
    return name, result


def collect(args):
    labels, projected = read_labels(args.vgmidi_csv)
    maps = dict(meter_map(value) for value in args.meter_map)
    applied = Counter()
    datasets = {"overall": args.midi_dir}
    for spec in args.compare_dir:
        name, sep, folder = spec.partition("=")
        if not sep or not name or not folder or "compare:"+name in datasets:
            raise ValueError("expected unique NAME=DIR")
        datasets["compare:"+name] = Path(folder)
    cohorts = defaultdict(list)
    pieces, skipped = [], []
    for name in ["overall", *MOODS.values(), *datasets]:
        cohorts[name] = []
    for name, folder in datasets.items():
        if not folder.is_dir():
            raise ValueError(f"missing directory {folder}")
        files = sorted(f for f in folder.rglob("*") if f.suffix.lower() in (".mid", ".midi") and f.is_file())
        for path in files:
            rel = path.relative_to(folder).as_posix()
            try:
                song = parse_smf(path.read_bytes())
                if path.name in maps:
                    applied[path.name] += 1
                    song.meters = maps[path.name]
                row = analyze(song, args.split_channels, args.drums)
            except (ValueError, OSError) as exc:
                skipped.append(dict(dataset=name, file=rel, reason=str(exc)))
                continue
            cohorts[name].append(row)
            piece = dict(dataset=name, file=rel, **summarize([row], False))
            if name == "overall":
                stem = path.stem.casefold()
                mood, console = labels.get(stem, (None, ""))
                if mood:
                    piece["label_source"] = "exact"
                elif args.project_labels and len(projected.get(stem, ())) == 1:
                    mood, console = next(iter(projected[stem]))
                    piece["label_source"] = "projected"
                if mood:
                    piece["mood"] = mood
                    cohorts[mood].append(row)
                piece["platform"] = platform(console or folder.name + "/" + rel)
                cohorts["platform:"+piece["platform"]].append(row)
            pieces.append(piece)
        if not cohorts[name] and not (name == "overall" and args.allow_empty_reference and not files):
            raise ValueError(f"no usable MIDI in {folder} ({len(files)} files)")
    if any(applied[k] != 1 for k in maps):
        raise ValueError("each meter override must match exactly one MIDI basename")
    if not pieces:
        raise ValueError("no usable MIDI")
    return dict(schema_version=1, datasets={k: str(v) for k, v in datasets.items()},
                options=dict(split_channels=args.split_channels, drums=args.drums,
                             meter_map=args.meter_map, project_labels=args.project_labels),
                labels=dict(csv=str(args.vgmidi_csv) if args.vgmidi_csv else None,
                            excerpts=len(labels), titles=len(projected),
                            ambiguous_titles=sum(len(x) > 1 for x in projected.values()),
                            mood_counts=dict(Counter(v[0] for v in labels.values())),
                            platform_counts=dict(Counter(platform(v[1]) for v in labels.values()))),
                prior=dict(alpha=1, scale=100, log="natural", degrees=DEGREES),
                cohorts={k: summarize(rows) for k, rows in cohorts.items()},
                pieces=pieces, skipped=skipped)


def fx_report(active):
    if not all("fx" in r for _, r in active):
        return []  # Saved schema-v1 reports predate FX telemetry.
    lines = ["", "## FX telemetry", "",
              "Each controller shows adoption across files / median of file medians / dynamic share of adopters. "
              "Motion counts changes over time on a port/channel. Pan and expression columns are file medians among adopters.",
              "", "| Cohort | " + " | ".join(f"CC{cc} {name}" for cc, name in FX_CCS.items()) +
              " | Pan deviation / positions | CC11 range / changes per bar |",
              "|---|" + "---:|" * (len(FX_CCS) + 2)]
    for k, r in active:
        fx = r["fx"]
        cells = [k]
        for cc in FX_CCS:
            s = fx[f"cc{cc}"]
            cells.append(f"{s['adoption_rate']:.1%} / {s['median_value']:g} / {s['dynamic_rate']:.1%}"
                         if s["files"] else "0% / — / —")
        pan, expr = fx["cc10"], fx["cc11"]
        cells.append(f"{pan['median_mean_abs_deviation']:.2f} / {pan['median_distinct_positions']:g}"
                     if pan["files"] else "—")
        cells.append(f"{expr['median_dynamic_range']:g} / {expr['median_changes_per_bar']:.2f}"
                     if expr["files"] else "—")
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def report(data):
    groups = data["cohorts"]
    lines = ["# Math of Music", "", f"Analyzed {len(data['pieces'])} MIDI files. Skipped {len(data['skipped'])}."]
    if not groups["overall"]["pieces"]:
        lines += ["", "**No reference MIDI was supplied.** All musical measurements below describe the comparison packs. No mood or console priors were estimated."]
    labels = data["labels"]
    if labels["csv"]:
        lines += ["", f"The CSV has {labels['excerpts']} labelled excerpts across {labels['titles']} title stems. "
                  f"{labels['ambiguous_titles']} stems have conflicting labels. Counts below separate metadata from analyzed MIDI.",
                  "", "| Mood | CSV excerpts | Analyzed |", "|---|---:|---:|"]
        for name in MOODS.values():
            lines.append(f"| {name} | {labels['mood_counts'].get(name, 0)} | {groups[name]['pieces']} |")
    lines += ["", "## Register and space", "",
              "| Cohort | Files | Lead rest | Median bass | Median gap | Low triad | Voices | Pitch classes | Syncopation |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    active = [(k, r) for k, r in groups.items() if r["pieces"]]
    for k, r in active:
        gap = r["gap"] if r["gap"] is not None else "—"
        lines.append(f"| {k} | {r['pieces']} | {r['rest_ratio']:.1%} | {r['bass']} | {gap} | "
                     f"{r['low_triad_rate']:.1%} | {r['voices']:.2f} | {r['pitch_classes']:.2f} | {r['syncopation_rate']:.1%} |")
    lines += fx_report(active)
    lines += ["", "## Estimated harmony", "",
              "Root labels indicate semitone offsets from the fitted tonic. Counts exclude repeated roots in the ranked changes only.",
              "", "| Cohort | Modes | Outside scale | Top bar changes | Top half-bar changes | Most common seam ending |",
              "|---|---|---:|---|---|---|"]
    for k, r in active:
        modes = ", ".join(f"{m} {v:.0%}" for m, v in Counter(r["modes"]).most_common())
        def top(counts):
            return ", ".join(f"{p} ({c})" for p, c in Counter(counts).most_common(3)) or "—"
        lines.append(f"| {k} | {modes} | {r['color_rate']:.1%} | {top(r['bar']['top_changes'])} | "
                     f"{top(r['half_bar']['top_changes'])} | {top(r['cadences'])} |")
    if len(active) > 1:
        lines += ["", "## Differences", ""]
        base, ref = active[0]
        for k, r in active[1:]:
            lines.append(f"- {k} versus {base} averages {r['voices']-ref['voices']:+.2f} pitched voices, "
                         f"{100*(r['rest_ratio']-ref['rest_ratio']):+.1f} percentage points of lead silence and "
                         f"{100*(r['low_triad_rate']-ref['low_triad_rate']):+.1f} points of low triads.")
    lines += ["", "## Reading the measurements", "",
              "Each file gets one global mode fit. Lead silence measures one estimated part over the entire file. "
              "Register statistics weight sounding slices by duration, then give files equal weight. "
              "Bass and gap are medians of file medians. A gap of zero means doubled unison bass. "
              "Low triads count any complete close triad below MIDI 60. Syncopation counts offbeat attacks sustained across the next pulse.",
              "", "Transition rows are source roots and columns are destinations in semitones modulo 12 relative to the tonic. "
              "Each cell uses add-one smoothing and the integer prior is round(100 × ln(probability)). "
              "A null table means no observed pairs. Skip it when scoring. Seams are separate from learned transitions."]
    if data["options"]["meter_map"]:
        lines += ["", "Meter overrides in absolute ticks", ""] + [f"- `{s}`" for s in data["options"]["meter_map"]]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("midi_dir", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--vgmidi-csv", type=Path)
    parser.add_argument("--compare-dir", "--compare", action="append", default=[], metavar="NAME=DIR")
    parser.add_argument("--split-channels", action="store_true",
                        help="group lead candidates by channel across tracks instead of by track")
    parser.add_argument("--drums", choices=("auto", "gm", "keep"), default="auto",
                        help="exclude GM channel 10 and named percussion, GM only, or keep everything")
    parser.add_argument("--meter-map", action="append", default=[], metavar="FILE=0:N/D,TICK:N/D",
                        help="override an incomplete time signature map by unique MIDI basename")
    parser.add_argument("--allow-empty-reference", action="store_true", help="permit comparisons with metadata only")
    parser.add_argument("--project-labels", action="store_true",
                        help="project unambiguous excerpt labels onto matching full titles")
    args = parser.parse_args(argv)
    targets = [p.resolve() for p in (args.out, args.report) if p]
    if len(set(targets)) != len(targets) or any(p.suffix.lower() in (".mid", ".midi") for p in targets):
        parser.error("use distinct output paths outside the MIDI inputs")
    if args.vgmidi_csv and args.vgmidi_csv.resolve() in targets:
        parser.error("cannot overwrite the input CSV")
    try:
        data = collect(args)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(report(data), encoding="utf-8")
        print(f"Analyzed {len(data['pieces'])} files, skipped {len(data['skipped'])}. Stats in {args.out}")
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
