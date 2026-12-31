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
- Slot and knob indices are zero-based. `reduction_db(slot)` returns positive gain reduction at the end of the block, including Mix. For DeEsser it reports reduction at the center of the selected band. It reads zero on boosts, invalid indices and non-dynamics effects.
- Call `reset()` to discard tails on a seek or hard stop. For natural decay, keep processing silent input after the last note. Skipping callbacks freezes the rack.
- Build the rack off the audio thread. It reserves four stereo histories of `floor(1.5 × sr) + 4` frames each, about 2.2 MiB of sample capacity at 48 kHz or 35.2 MiB for 16 tracks. The rack itself fits in 4 KiB. Each slot uses only the portion of history its current device needs. At 48 kHz, Chorus and Flanger use 1,012 stereo entries, Doubler 2,500, Rotary 296 and Plate 12,904. Reset invalidates all taps without clearing sample buffers.
- The rack adds zero frames of lookahead or block latency. Dry audio stays on its original frame. Filters, saturation and Ring Mod's oversampling have their own phase response. Chorus, Flanger, BeatDelay, Plate, Doubler and Rotary intentionally delay the wet signal. Plate's first wet tap is about 8.77 ms after a left input (421 frames at 48 kHz).
- Sample rates are bounded to 8–192 kHz, with a 48 kHz fallback. Tempo is bounded to 40–240 BPM, with a 120 BPM fallback. Processing stops at the shortest of `frames`, left length and right length. Non-finite input samples become silence. Active processors bound internal input to ±32. The rack does no master limiting.

## Knobs

All four `params` values must be finite and in [0, 1]. Use `kind.defaults()` on assignment. Index 3 is always linear dry/wet Mix from 0 to 100%. At zero Mix the effect continues to track audio. Bypass fades to dry and discards its state. Changing kind fades the old effect out and the new one in. State belongs to the slot position. Controls ramp independently over 6 ms, except for the delay tap crossfades described below. The first block after construction or reset starts directly at the requested values.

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
| Phaser | Rate 0.05–5 Hz, log | Depth 0–100%, up to ±2.25 octaves | Feedback −75 to +75% |
| AutoWah | Sensitivity −24 to +24 dB | Q 1–6, quadratic | Release 35–560 ms, log |
| BitCrusher | Bits 2–16, rounded | Rate 1/64 to full sample rate, log | Tone 0–100%, dark to open |
| Amp | Drive 0–36 dB | Tone 0–100%, cabinet cutoff 1.8–7.2 kHz | Trim −12 to +12 dB |
| DeEsser | Frequency 3–12 kHz, log | Threshold −54 to −6 dBFS | Range 0–18 dB of maximum cut |
| Plate | Decay 0.15–2.4 s, log | Damping 0–100%, feedback pole 16 to 1 kHz | Width 0–100%, mono to stereo |
| BellEQ | Frequency 25 Hz–18 kHz, log | Gain −18 to +18 dB | Q 0.25–16, log |
| TiltEQ | Pivot 100 Hz–6.4 kHz, log | Tilt −9 to +9 dB | Trim −12 to +12 dB |
| Doubler | Detune 0–20 cents each way | Center delay 14–38 ms | Width 0–100%, mono to stereo |
| Rotary | Horn speed 0.5–8 Hz, log | Depth 0–100% | Microphone spread 0–120° |
| Resonator | Tune 55–3,520 Hz, log | Decay 0.05–3.2 s, log | Color 0–100% |
| RingMod | Carrier frequency 5–5,120 Hz, log | Right carrier phase 0–180° | Input low-pass 500 Hz–18 kHz, log |

The compressor uses a 4 ms peak attack and a 6 dB soft knee. The gate has 6 dB of hysteresis. Both use the louder channel to drive one stereo gain. Tape uses an antialiased soft saturation curve with level compensation near −14 dBFS. The filter morphs continuously between responses.

BeatDelay rounds `8 × params[0]` to select `1/32, 1/16T, 1/16, 1/8T, 1/16D, 1/8, 1/4T, 1/8D, 1/4` in order. T means triplet and D means dotted. The first repeat stays on its input channel. Crossfeed and treble roll-off affect subsequent repeats. Tempo and division changes crossfade two fixed read positions over 20 ms. During a fade the latest new request wins.

### Device tips

- **Phaser** sweeps six all-pass stages per channel around 900 Hz. The right oscillator leads by a quarter cycle. Start at 50% Mix for deep notches. Set Feedback to its midpoint for an uncolored sweep.
- **Auto Wah** follows the louder channel with a 4 ms attack. The resonant band sweeps up from 185 Hz over 4.25 octaves. Raise Sens for quiet notes or shorten Release for faster runs.
- **Bit Crusher** starts at 8 bits and 25% Rate (12 kHz at 48 kHz). It captures both channels together, with a quantization step of `2^(1 − bits)`. Lower Rate for more aliasing. Lower Tone to soften the held steps.
- **Amp** tightens the bass before antialiased saturation and adds even harmonics with an asymmetric output stage. A resonant 95 Hz high-pass and variable low-pass model the cabinet analytically. No impulse response or sample playback is required.
- **De-Esser** follows a stereo-linked band at Q 1.4 with a 0.6 ms attack and 50 ms release. It attenuates that band alone. Start at 6 kHz, −30 dBFS threshold and 9 dB range. The wah and de-esser always detect their own inputs. Their filters and the amp cabinet cap cutoff at 42% of sample rate.
- **Plate** diffuses both inputs through four all-pass stages into an eight-line feedback network. The decay control sets the nominal time to fall by 60 dB before treble damping. A 110 Hz input roll-off keeps the low end clear. Increase Damp for a darker tail or narrow Width to keep it centered.
- **Bell EQ** starts at 1 kHz, +3 dB, Q 1. Raise Q to isolate a ringing frequency, then pull Gain below zero to cut it. At full Mix, opposite gains at the same frequency and Q cancel. Stack two slots to adjust two bands independently.
- **Tilt EQ** pivots around 800 Hz by default. Positive Tilt raises the treble and cuts the bass by the same number of dB at the frequency extremes. The pivot stays at unity before Trim. Try −2 dB for a softer top, then level-match with Trim. Both EQs cap frequency at 42% of sample rate.
- **Doubler** raises the left voice and lowers the right by the same number of cents. Start at ±7 cents, 20 ms and 35% Mix. Width folds the wet voices toward mono. Each channel crossfades two moving taps over 40 ms, with staggered handovers between channels. At zero detune only the fixed center tap remains. Delay edits crossfade stationary centers over 20 ms, with the latest request queued during a fade.
- **Rotary** splits at 800 Hz. The horn and bass drum turn in opposite directions, with the drum running at 80% of the horn rate. Speed changes accelerate the horn at up to 12 Hz/s and the heavier drum at up to 4 Hz/s. Depth controls both the Doppler shift and the change in level as each beam passes. Spread places the two mics around the cabinet. Try full Mix on organ and automate Speed between 0.7 and 6 Hz.
- **Resonator** rings at the selected pitch. Set Tune to `(MIDI note − 33) / 72` for notes A1 through A7. The midpoint is A4 at 440 Hz. Decay sets the time for the fundamental to fall by 60 dB. Color adds the second and third harmonics, which decay twice and three times as fast. Upper modes fade out between 37% and 44% of sample rate. A stereo detector emphasizes attacks and backs off as the resonance builds. Start at 35% Mix on short percussion and leave headroom for sustained notes at the tuned pitch.
- **Ring Mod** runs the sine multiplication at twice the host sample rate, filters the result before downsampling and removes DC. At full Mix a 1 kHz sine with the default 160 Hz carrier yields 840 and 1,160 Hz. Phase offsets the right carrier. Use 0° to keep a mono source centered, or try 90° for stereo movement. Tone softens the input before modulation. Carrier and Tone are capped at 42% of sample rate.

## Session and automation

Store only configurations in session data. Blood 0.0.28 lacks fixed-array JSON derivation. `InsertConfig` implements `std.Json` through a private document type, with a strict four-element parameter array. A session document can use `Vec<InsertConfig>` and validate the slot count before copying into the runtime array. Validate each config with `valid()` before applying edits. Invalid snapshots fade to bypass.

```json
{"kind":"BeatDelay","bypass":false,"params":[0.875,0.42,0.8,0.25]}
```

Use `insert_kinds()`, `label()`, `param_labels()` and `value_text(knob)` on the control thread. The table follows the selector order after Off. Off through Plate keep indices 0–17. BellEQ through RingMod occupy indices 18–23. Serialized kinds use the spellings in the first column. Split a callback at automation boundaries and pass aligned signal and sidechain slices.

Run `blood test --release --guard --show-output synth/insert*_tests.blood` for measured signal responses and zero-allocation, zero-buffer-copy checks on processing, reset and metering. The integration tests feed all five engines and both native DX7 banks through each new kind in every slot. To stress invalid data and changing parameters, run `blood test --release --guard --seeds 256 -k 'insert finite fuzz' synth/insert_integration_tests.blood`. Run `blood bench -k bench_insert synth/inserts_tests.blood` for 128-frame, four-effect automation benchmarks at 48 and 192 kHz.
