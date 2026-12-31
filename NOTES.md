# Tympanic — Progress Notes & Next Direction

*Logged: 2026-12-30 (branch `feat/math-of-music-v2`)*

---

## 1. Current Milestone (Verified & Ear-Audited)

- **Math of Music (`corpus.blood`, `scripts/corpus_analyze.py`, `docs/MATH_OF_MUSIC.md`):**
  - Analyzed 4,054 VGMIDI tracks + Tympanic packs for empirical modal distributions, 12×12 bar/half-bar root transitions, bass-gap / low-triad spacing, melodic rest rates, and loop turnarounds.
  - Upgraded `seed.blood` to 9-mode detection, Viterbi chord decoding, 5 game-music styles (`field`, `town`, `battle`, `boss`, `dungeon`), register-clean (`>= C4`) voice-led pads, meter-aware bar splits, deterministic humanization, and two-way `.RPP` round-trip (`rpp-to-midi`).
- **FX & Mixing Math (`fx.blood`, `ps1_session.blood`, `scripts/spc_fx_analyze.py`, `docs/FX_AND_MIXING_MATH.md`):**
  - Upgraded `ps1_v2` and `arrange-midi` to a **20-track, 4-bus studio FX rig**: Acoustic Room (`Dragonfly Room`), Concert Hall + Abbey-Road `LSP Para EQ x8`, glossy Lead Plate (`Dragonfly Plate`) + EQ, and tempo-locked asymmetric L/R Stereo Echo (`LSP Art Delay Stereo`), plus Master Clarity EQ ahead of active `master_me` (`-14 LUFS`, `<= -1.0 dBTP`).
  - Added `--fx dry|subtle|lush|dreamy`, sketch `CC91`/`CC94` reading, dynamic companion `.mid` FX CCs (`CC10/91/93/94/74`), and an SNES `.spc` S-DSP echo/8-tap FIR analyzer.
  - All 7 live CLAP renders (*Saltwind Moor*, *Iron Pendulum*, *Skyward Clipper*, *Bell Ferry* lush/dreamy/boss, *Copper Mill 3/4*) passed `--spectral --check` (`-14.10` to `-14.76 LUFS-I`, `-1.17` to `-1.80 dBTP`) and ear-audit — Matt confirmed all three sound great.
  - Local checks green: 36/36 Blood tests (0 lint findings), 54/54 Python tests, strict C11 clean.

---

## 2. Friction Observed

- **REAPER MIDI editing is rough:** Using REAPER as the primary MIDI editing surface adds real creative friction (piano roll ergonomics, brittle external plugin state wiring, Flatpak sandbox plumbing, waiting for external CLAP plugin init).
- **External plugin lock-in:** Embedding Surge XT / Dexed / LSP / Dragonfly states in `.RPP` works, but keeps Tympanic dependent on a third-party DAW and third-party CLAPs instead of owning its sound engine and editing loop end-to-end.

---

## 3. Blood Toolchain Check

- Current pin in `package.blood`: **`blood 0.0.26`**
- Latest available release: **`blood 0.0.28`** (released 2026-12-30; `0.0.27` added `pkg/mcp/*` client/server suite, `pkg/font`, linear `Box`; `0.0.28` added AWS-LC TLS/crypto, smooth `pkg/ui` scrolling, and `pkg/audio` fixes).
- Upgrade path when ready: `blood toolchain install 0.0.28 && blood toolchain use 0.0.28 && blood pkg update`.

---

## 4. North Star — Tympanic as a FOSS, AI-Enhanced Native DAW

*Goal: Human + AI collaboration that produces something greater than the sum of the parts — 100% FOSS, pure Blood core, zero opaque plugin lock-in.*

- **Responsive MIDI & Piano Roll (Ableton 12 ergonomics):**
  - Fast, responsive native GPU piano roll (`pkg/ui` + `v.canvas`) where moving, stretching, slicing, velocity-ramping, scale-folding, and jamming MIDI notes feels effortless — solving the REAPER MIDI pain directly.
  - Shared live project model so the human in the piano roll/knobs and the AI over `pkg/mcp` operate on the exact same notes, synth parameters, automation curves, and mixer buses with instant undo/A-B audition.
- **Unified Native Synth Suite (shared mod matrix, voice engine, preset format & FX rack):**
  1. **Wavetable Synth (Phase 1 — Blood DSP stress test):** Serum-inspired crunchy, powerful wavetable engine — FFT-mipmapped anti-aliased tables, real-time phase/spectral warp modes (Sync, Bend, PWM, Mirror, Quantize/Crunch, FM-from-B, AM/RM, Formant), `simd<f32, 4>` stereo unison (up to 16 voices), multi-mode filters (ZDF Ladder2x, SVF, Comb/Flange, Formant), drawable MSEGs/LFOs, and compiler-enforced `@budget(max_heap_allocs: 0)` audio kernel.
  2. **FM Synth (Phase 2):** Modern multi-operator FM/PM engine (custom ratios, algorithms, feedback, per-op envelopes, optional wavetable carriers/modulators).
  3. **Subtractive Analog Synth (Phase 2):** Warm polyphonic dual-osc + sub + nonlinear ZDF ladder/SVF + analog drift + ensemble chorus (building on `pkg/audio`'s `AnalogPolySynth`).
- **Native Visual Studio Mixing & Mastering Suite (FOSS, GPU-visualized):**
  - **Visual Parametric EQ** with live pre/post FFT spectrum analyzer overlay.
  - **Spectral, Oscilloscope, Stereo Correlation & LUFS/dBTP Metering** built into the mixer & master.
  - **Visual Compression & Dynamics** (single-band compressor with live gain-reduction trace, 3-band OTT multiband cruncher, lookahead true-peak limiter).
  - **Full FX Rack:** Wavefolder/diode/tube/bitcrush distortion, Hyper/Dimension chorus, phaser/flanger, tempo-synced ping-pong echo, and Room/Hall/Plate/Convolution reverb.
- **Open Bridges Kept Intact:** Standard `.mid`, `.wav`/stem bounces, `.RPP` export (optional), and native `--emit cdylib` `.clap` plugin export when wanted.
