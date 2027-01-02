# MIDI effects

These effects turn a selection into editable piano-roll notes. They use the song's 480 ticks per quarter note. No audio engine or playback state is involved.

## Piano Roll tools

Open **Compose → Piano Roll** and choose **Transform** or **Generate** in the left sidebar. **Ctrl+P** also finds individual tools by name. Use **Tracks** to switch the active track.

- **Transform** acts on selected notes. With no selection it uses notes that start inside the loop brace. Press Esc to clear the selection. The sidebar shows which scope will be used.
- **Generate** adds notes within the brace, even when looping is switched off. Set the pitch, step, gate and velocity. The small strip above Steps shows one Euclidean cycle. Existing notes win if a new note would overlap the same key.
- **Preview** opens B on the roll. Press Space to listen, switch between **A Original** and **B Preview**, then **Apply changes** to keep one undoable edit or **Cancel** to return to the settings. A pending assistant proposal must be resolved first.

| Tool | Result |
| --- | --- |
| Strum up / down | Space simultaneous notes from low to high or high to low. Spread is a percentage of the step. Releases stay fixed. |
| Ornament | Take time from the beginning of a note for a softer neighboring scale tone. Grace is a percentage of the step, capped at half the note. Held keys and very short notes can leave no room for a grace note. |
| Span | Set duration as a percentage of the distance to the next attack. At 100% notes connect. Step supplies the length for the last attack. |
| Time warp | Move internal attacks and releases together. Below 50% plays earlier and above 50% plays later. The endpoints stay fixed. A collision with a held key stops the edit. |
| Euclidean | Spread pulses across a cycle of steps. Rotation shifts the pattern later. The pitch is exact so drum pads keep their assignments. |
| Seed | Choose density and a repeatable seed for single notes near a scale anchor. |
| Stacks | Build two to five voices in scale thirds per step. The seed varies the chord roots. |

### Shared note tool arguments

MCP `apply_note_tool` requires a track, inclusive start, exclusive end and `config`. To transform particular notes, add a nonempty `ids` list of distinct note IDs in the range. Generators take no IDs. In Review mode, pass the following edit inside `propose_edits.edits`.

```json
{"tool":"apply_note_tool","arguments":{"track_idx":3,"start_tick":240,"end_tick":1200,"config":{"kind":"euclidean","steps":8,"pulses":3,"pitch":60}}}
```

The configuration requires `kind`. Use `strum_up`, `strum_down`, `ornament`, `span`, `time_warp`, `euclidean`, `seed` or `stacks`. The native inspector starts Span at 100%, Ornament at 25% and Stacks at a quarter note. Send these values explicitly to match those presets.

| Optional field | Wire default | Accepted range |
| --- | --- | --- |
| `amount` | 65 | 1–100 percent for transforms or Seed density |
| `step_ticks` | 120 | 1–1920 |
| `pitch` / `velocity` | 60 / 96 | 24–108 / 1–127 |
| `gate` | 80 | 1–100 percent |
| `steps` / `pulses` / `rotation` | 8 / 3 / 0 | 1–32 steps, 1–steps pulses, rotation from 0 through steps minus one |
| `voices` | 3 | 2–5 |
| `seed` | 1 | Unsigned 32-bit integer |

The worker rejects invalid configurations, more than 4,096 grid positions or more than 4,096 notes on the resulting track. A no-op leaves the session and its undo history untouched.

## Controls

Only `kind` is required in a `MidiFxConfig`. For a descending harmony a diatonic third below the melody at half its velocity, use

```json
{"kind":"harmonize","degree_steps":-2,"amount":0.5}
```

| Field | Default | Range |
|---|---|---|
| `amount` | 0.6666667 | 0–1, interpreted by each effect below |
| `step_ticks` | 120 | 1–1920. Use 120 for sixteenths, 160 for eighth-note triplets or 240 for eighths. |
| `seed` | 1 | Any unsigned 32-bit integer. The same selection and settings give the same result. |
| `degree_steps` | 2 | −14 to +14, excluding zero. Used by `harmonize`. |

The decoder rejects unknown fields. Every field must stay in range even when the chosen effect ignores it.

| Kind | Musical behavior |
|---|---|
| `arp_up`, `arp_down`, `arp_up_down`, `arp_random` | Play held notes at `step_ticks` intervals. Amount sets the sounding fraction of a step, with a minimum of one tick. Up/down skips repeated endpoints. Random shuffles each pass using the seed. |
| `scale` | Fit each chord to distinct pitches in the song's key and mode, minimizing squared pitch movement without crossing voices. Equal-cost fits favor lower notes below 0.5 and higher notes from 0.5 up. Held keys stay reserved. An impossible fit returns an error. |
| `harmonize` | Keep the original and add a voice offset from the nearest scale degree, rounding ties down. Two steps give a diatonic third and seven give an octave. Amount scales the added velocity, with zero adding no voice. |
| `chord` | Add the diatonic third and fifth using the same level control. Both harmony effects fold out-of-range pitches by octaves, skip busy keys and end added voices before the next source attack on that key. |
| `swing` | Warp both attacks and releases within pairs of steps anchored at tick zero. Amount moves the second step from 50% to 75% of the pair. The default gives a 2-to-1 swing. |
| `strum_up`, `strum_down` | Spread simultaneous attacks from low to high or high to low over up to `amount × step_ticks` ticks. Keep the releases fixed and finish the strum before the next attack or shortest release. |
| `humanize` | Use the seed and each note ID to vary timing and dynamics. Full amount allows ±16 velocity and ±⅙ step, capped at 30 ticks. Adjacent hits on one key retain their order and trim conflicting tails. |
| `repeat` | Subdivide each held note starting at its own onset. Amount sets linear velocity loss by the final hit, down to a minimum velocity of 1. A partial last step stops at the original release. |
| `velocity` | Reshape dynamics while preserving 1 and 127. Above 0.5 lifts quieter notes, below 0.5 softens them and 0.5 leaves every velocity unchanged. |
| `reverse` | Mirror full note spans between the earliest attack and latest release. Applying it twice restores the clipped selection. Amount has no effect. |

Each new attack starts an arpeggio phrase that includes keys still sounding. A release alone leaves the pulse in place. When a short chord cannot fit, fresh attacks take priority over held voices. The first pass compresses if a new voice would miss its release, stacking attacks if there are fewer ticks than voices. The next pass resumes on the phrase grid. Rests stay silent.

## Calling the library

Use `tympanic.daw.midi_fx_kinds()`, `kind.label()`, `kind.defaults()` and `config.valid()` to build controls. Call `process_midi_fx(notes, config, root_pc, mode, end_tick)` outside the audio callback.

- Supply just the notes to transform, with unique positive IDs, pitches 24–108, velocities 1–127, positive durations and onsets before the exclusive end tick. Supply a pitch class 0–11 and a positive end tick. The effect clips tails at that boundary. An empty slice returns an empty result.
- Results are sorted by attack, pitch and ID. Each input ID occurs once. Additional notes use ID zero and inherit their source's selection flag. The caller must allocate new IDs before reusing the result as input.
- Both input and output are limited to 4,096 notes. On `StudioError` the caller has no partial result to commit. Check the combined track size and available IDs before replacing the selection. Notes outside the supplied slice do not participate in voicing or collision checks.

## Live arpeggiator

Use [Perform → MIDI FX](PERFORMANCE.md) to place devices before and after the arpeggiator.

Open **Perform** with **Ctrl+M**, then **Arpeggiator**. Enable it on the current track. It listens to the piano roll and held keys. At rest the first key starts a repeating bar at the tempo under the playhead. During playback the device follows the song clock, including meter changes and swung subdivisions. Replace recording monitors only the live keys.

Choose Up, Down, Up/down, Outside in or seeded Random. Set a division, gate length, swing, octave range and transposition. Click each of the 16 steps to cycle through hit, accent and rest. The mask repeats every 16 steps and restarts on each downbeat. Accents add 20 velocity points up to 127. Rests advance the order. The device reads keys held at each grid onset. Short notes entirely between onsets can be silent.

Recording stores the original key presses. The project saves the device settings. **Print chain** replaces the track's chords with generated notes, writes [controller lanes](PERFORMANCE.md#shape-note-length-and-controllers) and clears the full live chain. Undo restores the original. Printing refuses an empty pattern or hidden notes. MIDI export always writes the audible sequence of enabled devices, including the step mask, independent of incoming keys.

MCP `session_info` includes each track's `arpeggiator`. Pass a complete setting to `set_arpeggiator`, or `track_idx` alone to `print_arpeggiator`. Both are reviewable via `propose_edits`. The local model can propose a live configuration.

```json
{
  "track_idx": 0,
  "config": {
    "enabled": true, "step_ticks": 120, "order": "up_down",
    "gate": 65, "swing": 54, "octaves": 2,
    "transpose": 0, "pattern": 65535, "accents": 4369, "seed": 1
  }
}
```

The masks are 16-bit integers with bit zero on the downbeat. Gate is 5–100 percent of the swung step. Swing ranges from 50 to 75. Octaves range from 1 to 4, transpose from −24 to +24 semitones. Notes outside the playable range drop out. Overlapping notes of the same pitch use their highest velocity.

## Groove transfer

**Ctrl+Shift+H** opens **Co-producer → Groove**. Choose the destination in the top track selector. Choose a **Guide** at left. Muted MIDI tracks work. **All keys** cycles through the pitches in the source, useful for isolating the hi-hat in a kit.

1. Choose the first guide bar with the arrows or **At cursor**. Choose one to four bars and a grid. Use 1/16 for sixteenths or 1/8T for eighth-note triplets.
2. Read timing above the baseline for early attacks and below for late attacks. The violet bars show velocity. Each occupied step averages its attacks. A full chord and a single note each contribute one step to the average.
3. Set **Timing** to pull the destination toward the measured attacks. Set **Accents** to scale its velocities relative to the guide’s average. At 100%, a guide velocity of 80 against an average of 100 multiplies the destination by 0.8. A flat guide preserves dynamics.
4. Choose **Whole track**, **Selection** or **Loop starts**. The guide begins on the first target bar and repeats by bar through meter changes. With a selection, the first selected attack sets the starting bar. **Review groove** stages the edit. Compare and apply or reject.

The tool uses the written notes before the live arpeggiator. Empty steps and pickups closer to the next downbeat stay untouched. Attacks stay in their original bars. A same-key neighbor can limit timing or shorten a gate. Existing overlaps retain their timing. A note held beyond the target range keeps its original release. IDs, pitches and selection stay intact.

Use MCP `inspect_groove` with the inner `guide` object first. Then use `apply_groove` directly or inside a proposal. This example transfers two bars of closed hats on track 1 to four bars of track 0. Add `ids` to restrict the target to specific notes.

```json
{
  "track_idx": 0, "start_bar": 4, "bars": 4,
  "guide": {"track_idx": 1, "pitch": 42, "start_bar": 0, "bars": 2, "step_ticks": 120},
  "timing": 85, "accents": 50
}
```
