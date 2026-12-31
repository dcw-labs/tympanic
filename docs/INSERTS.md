# Native track inserts

Use one `tympanic.synth.InsertRack.new(sr)` per track. Process the stereo instrument output before volume and pan. Pass four `InsertConfig` values in signal order on each call. Swapping entries reorders the chain. Repeated kinds are independent. All slots default to Off.

```blood
let rack = tympanic.synth.InsertRack.new(audio.SR_F32)
let slots: [tympanic.synth.InsertConfig; 4] = [
    tympanic.synth.InsertKind.Compressor.defaults(),
    tympanic.synth.InsertKind.Tape.defaults(),
    tympanic.synth.InsertKind.BeatDelay.defaults(),
    tympanic.synth.InsertConfig {},
]
```

Pass the same live rack on every block.

```blood
rack.process_block(mut l, mut r, side_l, side_r, frames, bpm, slots)
```

- All compressors use the same external stereo key. Supply two empty slices for self detection. A silent stereo key leaves the compressor untriggered. Where either key channel runs short, detection falls back to the signal entering that slot. The key is never mixed into the output.
- Slot and knob indices are zero-based. `reduction_db(slot)` returns positive gain reduction at the end of the block, including Mix. It reads zero on boosts, invalid indices and non-dynamics effects.
- Call `reset()` to discard tails on a seek or hard stop. For natural decay, keep processing silent input after the last note. Skipping callbacks freezes the rack.
- Build the rack off the audio thread. It reserves four stereo histories of `floor(1.5 × sr) + 4` frames each, about 2.2 MiB of sample capacity at 48 kHz. Short modulation lines use at most 21 ms plus four frames. Reset invalidates all taps without clearing sample buffers.
- Sample rates are bounded to 8–192 kHz, with a 48 kHz fallback. Tempo is bounded to 40–240 BPM, with a 120 BPM fallback. Processing stops at the shortest of `frames`, left length and right length. Non-finite input samples become silence. Active processors bound internal input to ±32. The rack does no master limiting.

## Knobs

All four `params` values must be finite and in [0, 1]. Use `kind.defaults()` on assignment. Index 3 is always linear dry/wet Mix from 0 to 100%. At zero Mix the effect continues to track audio. Bypass fades to dry and discards its state. Changing kind fades the old effect out and the new one in. State belongs to the slot position. Each control ramps independently over 6 ms. The first block after construction or reset starts directly at the requested values.

| Kind | 0 | 1 | 2 |
| --- | --- | --- | --- |
| Compressor | Threshold −50 to 0 dBFS | Ratio 1 to 20, quadratic | Release 20–1000 ms, log |
| Gate | Threshold −80 to −10 dBFS | Hold 0–250 ms | Release 5–500 ms, log |
| Transient | Attack −12 to +12 dB | Sustain −12 to +12 dB | Body time 8–128 ms, log |
| Tape | Drive 0–24 dB | Warmth 0–100%, tone pole 18 to 2.25 kHz | Trim −12 to +12 dB |
| Chorus | Rate 0.05–5 Hz, log | Swing 0–6 ms around 14 ms | Feedback −75 to +75% |
| Flanger | Rate 0.05–5 Hz, log | Swing 0–2 ms around 2.5 ms | Feedback −75 to +75% |
| AutoPan | Rate 0.05–20 Hz, log | Constant-power depth 0–100% | Sine to rounded square |
| Tremolo | Rate 0.05–20 Hz, log | Amplitude depth 0–100% | Sine to rounded square |
| BeatDelay | Grid division | Feedback 0–88% | Crossfeed 0–100% |
| Filter | Cutoff 25 Hz–18 kHz, log, capped at 42% of sample rate | Q 0.5–6, quadratic | Low-pass at 0, band-pass at 0.5, high-pass at 1 |
| Stereo | Width 0–200%, mono at 0 | Balance left to right, center at 0.5 | Gain −12 to +12 dB |

The compressor uses a 4 ms peak attack and a 6 dB soft knee. The gate has 6 dB of hysteresis. Both use the louder channel to drive one stereo gain. Tape uses an antialiased soft saturation curve with level compensation near −14 dBFS. The filter morphs continuously between responses.

BeatDelay rounds `8 × params[0]` to select `1/32, 1/16T, 1/16, 1/8T, 1/16D, 1/8, 1/4T, 1/8D, 1/4` in order. T means triplet and D means dotted. The first repeat stays on its input channel. Crossfeed and treble roll-off affect subsequent repeats. Tempo and division changes crossfade two fixed read positions over 20 ms. During a fade the latest new request wins.

## Session and automation

Store only configurations in session data. Blood 0.0.28 lacks fixed-array JSON derivation. `InsertConfig` implements `std.Json` through a private document type, with a strict four-element parameter array. A session document can use `Vec<InsertConfig>` and validate the slot count before copying into the runtime array. Validate each config with `valid()` before applying edits. Invalid snapshots fade to bypass.

```json
{"kind":"BeatDelay","bypass":false,"params":[0.875,0.42,0.8,0.25]}
```

Use `insert_kinds()`, `label()`, `param_labels()` and `value_text(knob)` on the control thread. Split a callback at automation boundaries and pass aligned signal and sidechain slices. Processing, reset and metering are covered by a zero-allocation, zero-buffer-copy test. Run `blood test synth/inserts_tests.blood` and `blood bench -k bench_insert_rack synth/inserts_tests.blood` for the signal tests and a 128-frame, four-effect automation benchmark.
