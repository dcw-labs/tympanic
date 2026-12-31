# Studio conductor

A conductor maps musical ticks to audio frames and bars. Tempo changes take
effect at individual ticks. Meter changes take effect at bar starts. Both hold
until the next point. The map has no playhead, loop or song-length state.

## Building a map

The types are in `tympanic.daw`. This example starts in 4/4 at 120 BPM, slows
at tick 721, then enters 7/8 at bar 1 and 6/8 at bar 3.

```blood
let c = Conductor.new(120.0, [
    TempoPoint { tick: 721, bpm: 100.0 },
    TempoPoint { tick: 5280, bpm: 150.0 }
], [
    MeterPoint { bar: 1, num: 7, den: 8 },
    MeterPoint { bar: 3, num: 6, den: 8 }
])?
assert c.bar_start(1) == 1920
assert c.bar_start(3) == 5280
assert c.bar_start(4) == 6720
assert c.frame_at(721.0) == 36050
assert c.frame_at(722.0) == 36110
```

- Studio uses 480 ticks per quarter note at 48 kHz. A new `Conductor {}`
  defaults to Studio's 126 BPM and 4/4. Missing SMF timing defaults to
  120 BPM and 4/4.
- The initial BPM and all `TempoPoint.bpm` values are finite `f32` in 50–220.
  At most 4,096 tempo points follow the initial value. Each `tick` is an
  absolute `u32` greater than zero and less than `c.bar_start(64)`.
- `MeterPoint.bar` is a zero-based `u32` from 0 through 63. The `u8` fields
  `num` and `den` are literal. Valid numerators are 1–8 over 4 and 1–16 over 8.
  Bar zero may override the initial 4/4.
- Both input lists must be strictly increasing. Invalid data fails with
  `StudioError` before the caller replaces the live map. Save the initial
  `c.tempo_at(0)`, `c.tempo_points()` and `c.meter_points()`. The two point
  types support JSON and JSON Schema. Rebuild the derived data on recall.
- The session owns its visible 1–64 bars. Use `c.bar_start(song_bars)` as
  the exclusive song end and subtract two bar starts for a loop duration.
  Shortening a song can hide changes. The 64-bar capacity is 122,880 ticks
  in 4/4 and at most `CONDUCTOR_END` (245,760 ticks) in any legal map.

## Playback and rounding

Compile maps outside the render callback. Construction copies the point lists
and prepares one phase record per tempo point and 65 bar boundaries. Lookups
borrow this data. Bar starts are direct lookups. Tempo, frame and variable
meter searches use binary partitioning. `set_base_bpm(bpm)` updates cached
phases in place in linear time, clamps finite inputs and ignores non-finite
inputs. It leaves every authored point intact, including repeated values.

| Query | Contract |
| --- | --- |
| `frame_at(tick: f64) -> u64` | First whole sample at or after a tick, including fractional ticks. Negative values and NaN produce zero. |
| `tick_at(frame: u64) -> f64` | Continuous position at the sample, including the fraction elapsed since a rounded onset. Both time conversions saturate at the global tick horizon. |
| `next_tick(frame: u64) -> u32` | First integer tick with onset at or after this frame. Returns 245,761 for frames beyond the horizon. |
| `tempo_at(tick)`, `ticks_per_frame(tick)` | BPM and local slope including any change at this tick. |
| `next_tempo_tick(tick)` | Strictly later authored point or `CONDUCTOR_END`. A point repeating the current BPM remains an editable boundary. |
| `bar_index(tick)`, `bar_start(bar)` | Zero-based containing bar and absolute first tick. The exclusive end reports bar 64. Requests beyond it saturate there. |
| `meter_at(bar)`, `ticks_per_bar(bar)` | Most recent meter point and the width of that bar. The returned point keeps its original bar number. |
| `beat_start(tick)`, `next_beat_tick(tick)` | Absolute start and exclusive end of the current click group, clipped to the map end. |

For a block beginning at frame `f` with `n` samples, process integer onsets
in `[c.next_tick(f), c.next_tick(f + n))`. The event's sample offset is
`c.frame_at(tick.to_f64()) - f`. This includes a one-sample downbeat at a loop
wrap and avoids replaying it in the next block. For the integer tick active
on sample `f`, use `c.next_tick(f + 1) - 1`. Keep the frame counter authoritative.
Use `tick_at` for continuous automation and display. Split tempo-synced DSP
at the frame of the next authored change, bounded by the block and loop ends.

Constant-tempo projects retain Studio's original operation order,
`ceil(tick / ((bpm / 60) * 480 / 48000))`, including at floating-point ties.
Meter changes and repeated tempo values alone leave that path intact. On a
variable map each span lasts `delta_ticks * 6000 / bpm` samples. The compiler
stores its first whole frame and the fractional distance from its exact start
to that frame. Subtracting this distance from the next span's remainder
prevents a sample of rounding error at every join. Cancellation within
4,097 double-precision epsilons (less than 10⁻¹² sample) counts as a whole
sample. For example, one tick at 90 BPM and ten at 180 BPM end on frame 400.

## Metronome

Accent a group's first tick when it equals the bar start. For a one-bar
count-in use the target bar's meter and the entry tempo. The local
`meter.beat_bounds(in_bar)` returns the group's half-open tick interval,
and `meter.beat_offset(in_bar)` returns just its onset. At or past the end
both boundaries equal `meter.ticks_per_bar()`.

| Meter | Click groups |
| --- | --- |
| 1/4 through 8/4 | Quarter notes, 480 ticks |
| 1/8 through 3/8 | Eighth notes, 240 ticks |
| 6/8, 9/8, 12/8, 15/8 | Dotted quarters, 720 ticks |
| Other eighth-note meters | Pairs with a final group of three for odd counts, e.g. 5/8 groups as 2+3 and 7/8 as 2+2+3 |

## Standard MIDI Files

`tympanic.midi.decode_smf` strictly parses Type 0 and Type 1. The arrangement
CLI's `read_midi` keeps its permissive handling of older files, including
short meter payloads, missing end-of-track events and running status across
metadata. Both readers return the effective tick-zero `bpm`, `time_num` and
`time_den_pow2`. A late first event leaves the standard defaults in force
until that event.

| Wire event | Decoded data |
| --- | --- |
| FF 51 | `tempo_changes: Vec<MidiTempo>` with native `tick` and `bpm: f64`. SMF stores an integer number of microseconds per quarter note. |
| FF 58 | `meter_changes: Vec<MidiMeter>` with native `tick`, `time_num`, `time_den_pow2`, `clocks_per_click` and `notated_32nds`. A denominator of 8 uses exponent 3. The auxiliary bytes are also retained at tick zero. |

Changes are sorted at positive absolute source ticks. For each event kind,
the last message at a tick wins. A later track chunk wins an exact tie across
tracks. This applies at zero too. Explicit repeats at different ticks survive.
`timing_changes` flags an effective BPM or signature change after zero.
An auxiliary click-byte change alone leaves the flag clear. For authored
vectors, `tempos_by_time()` and `meters_by_time()` return canonical lists
including tick zero. An explicit tick-zero vector entry overrides the scalar
initial value. Studio documents use the stricter construction rules above.

`encode_smf` and `encode_smf_with_cc` write Type 1 with a separate conductor.
`encode_smf_type0` merges parts onto one track, preserving channel numbers.
Use Type 1 for independent names and port routing. At a shared tick the
writer emits meter, tempo, markers in input order, then Type 0 channel
events. Tick zero may include a title and key signature. Long delta gaps
are bridged with empty sequencer-specific events. End-of-track silence is
retained. Positive tempos are rounded to the 24-bit wire range. Invalid
nonpositive or non-finite writer inputs fall back to 120 BPM.

### Studio translation

`Conductor.from_midi(file)` accepts 1–32,767 PPQN. It validates BPM before
narrowing to `f32`, allowing the exact wire representation of 220 BPM
(272,727 microseconds per quarter). It sorts before rescaling, rounds tempo
positions halfway up and keeps the latest source tick on a collision.
A positive source tick that rounds to zero can therefore replace the base BPM.
An unresolved `timing_changes` flag without timing events fails import.

Meter changes must fall exactly on the bar grid established by the preceding
meters. The comparison uses the native division before tick rounding. Aligned
repeats stay editable. A redundant off-grid signature or click-byte update
cannot force a new downbeat. Initial 4/4 is implicit. For every source
endpoint, including releases and rests, `c.bars_for_source_tick(tick, ppqn)`
returns the required bar count or fails above 64 bars, even for sub-tick excess.

`c.write_midi(mut file, end_tick)` sets 480 PPQN, end time and conductor
fields for the half-open range from zero to `end_tick`, capped at
`c.bar_start(64)`. Supply notes, controls and markers already trimmed to the
export range and expressed in Studio ticks. The method leaves those vectors alone.
Studio derives the FF 58 click byte from the first group of the bar. A single
byte cannot express every unequal group of 7/8. Save the Studio points to
preserve native tempo precision across edits.

## Range edits

Validate visible song length and track content separately. `c.edit_time(e)`
returns a compiled candidate for a `RegionEdit`. Use the original bar starts
for all source ranges and the new map for destinations. Changes beyond the
visible song move with the tail. An insertion that would push a hidden point
past bar 63 fails before any live state changes.

- **InsertTime** adds empty bars under the preceding meter and tempo. At bar
  zero it uses the initial values. A change at the insertion point moves with
  its original music.
- **DeleteTime** joins to the state at the old exclusive right edge, even when
  a point inside the cut established that state.
- **DuplicateTime** repeats the selected meters and tempo offsets after the
  range, then resumes the original tail.
- Content-only operations leave the map unchanged. `c.slice_bars(first, count)`
  extracts a range at local tick zero with its inherited initial state. The
  caller owns the extracted length.

## Verification

Run `blood test --guard -k 'Conductor'` for the focused cases. The integer
reference checks every tick up to the global horizon over 4,096 changes.
The dense-map wrappers disallow heap allocations and buffer copies during
lookup and base-tempo updates. Run `blood test --engine vm -k 'Conductor bounded dense'`
to exercise the lookup step budget. The package gate is
`blood check && blood lint && blood test` with the existing SFZ fixtures.
