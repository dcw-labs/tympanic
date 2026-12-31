# MIDI effects

These effects turn a selection into editable piano-roll notes. They use the song's 480 ticks per quarter note. No audio engine or playback state is involved.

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
