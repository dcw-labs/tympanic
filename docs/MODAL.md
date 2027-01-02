# TympModal orchestral voices

`tympanic.synth.orchestral_factory_list()` returns `[ModalFactoryPatch; 6]` in the order below. Pass each value to `factory_modal_patch`. The original ten enum names and the `tympanic.modal.v1` schema are unchanged. Performance state belongs to the live synth and never enters preset JSON.

| Kind | Label | Sound | Attack | Release to −60 dB |
| --- | --- | --- | ---: | ---: |
| `.ConcertFlute` | Concert Flute | Strong fundamental and a sustained air jet | 19.7 ms | 338 ms |
| `.SoloClarinet` | Solo Clarinet | Hollow odd harmonics and a short reed transient | 13.0 ms | 323 ms |
| `.FrenchHorn` | French Horn | Rounded low resonance and slowly rising overtones | 34.8 ms | 449 ms |
| `.SoloTrumpet` | Solo Trumpet | Quick tongue attack and prominent second through fourth harmonics | 8.0 ms | 308 ms |
| `.SoloViolin` | Solo Violin | Bright bridge resonance, bow friction and quicker vibrato | 28.4 ms | 493 ms |
| `.ArcoCello` | Arco Cello | Low body resonance and slower bow engagement | 42.0 ms | 471 ms |

Attack is the time constant of the rise, about 63% of its final amplitude. Release times approximate the dry amplitude envelope at factory Ring. The rack’s reverb has a separate tail.

## Performance

Call the methods on `TympModalSynth` or on `TympModalInstrument.synth` at the event boundary. They work on the original patches as well as the six orchestral voices.

| Method | Input | Behavior |
| --- | --- | --- |
| `set_sustain(down)` | `bool`, CC64 ≥ 64 | Latches key releases until pedal-up. Natural losses on struck modes continue. |
| `set_pitch_bend(normalized)` | `f32`, −1 to +1 | ±2 semitones around zero, preserving oscillator phase. |
| `set_mod_wheel(amount)` | `f32`, 0 to 1 | CC1 adds up to approximately ±21 cents of vibrato to the patch’s own motion. |
| `set_pressure(amount)` | `f32`, 0 to 1 | Channel pressure opens up to 42% of the remaining Tone range and increases pre-saturation gain by up to 30%. |

Bend, wheel and pressure move independently over 6 ms on sounding voices. Repeated values leave an in-progress ramp alone. Set controllers before the first note to start directly at those values. Repeated keys release in strike order. A stolen voice leaves a short stereo fade. `all_notes_off()` clears the pedal and damps all voices quickly.

## Sound and controls

Each solo voice uses up to 16 harmonics with a register-dependent response calculated at note-on. Filtered, deterministically seeded noise supplies the breath or bow. Upper modes arrive later and fade faster than the fundamental. The original patches retain their secondary course. All modes taper with instantaneous frequency from about 39.3% to 46% of the sample rate, including bends and vibrato. Muted modes within downward bend range keep advancing in phase.

The five normalized controls remain in their original order. Tone changes the balance of upper modes and noise. Attack sets a cubic rise time from 0.22 to 355.22 ms. Ring scales both natural losses and release damping. Width scales the stereo difference down to mono at zero. Gain feeds the existing soft saturation stage.

## Verification

Run `blood test --release --guard -k TympModal --show-output` for the native engine tests. These use synthesized signals only. They cover note pairing, held expression, block splits, harmonic balance, bend foldback, control extremes, JSON and an eight-voice render through the rack under a zero-heap budget. The pitch sweep covers MIDI 24–108 at 44.1, 48 and 96 kHz.

The full package suite separately requires `assets/sfz/button-accordion-HN/PRESET Button Accordion HN tuned.sfz` and `assets/sfz/vsco2/SViolinSpic.sfz` with their referenced audio. Git ignores those fixtures, so a fresh worktree can lack them.
