# Tympanic — Native FOSS Synth Suite & AI-Enhanced DAW Plan

*Status: Draft Architecture for Discussion (Blood `0.0.28`, branch `feat/synth-suite`)*

---

## 1. Vision — Greater Than the Sum of the Parts

Tympanic's next phase turns it from an external-DAW `.RPP` generator into a **100% FOSS, pure-Blood, AI-enhanced music creation suite** where human musicality and AI speed collaborate on the exact same live state:

- **One readable, zero-blob project format:** Notes, harmony, automation, wavetable math, synth patches, mod matrices, visual EQ curves, compression, and bus routing live in deterministic, git-diffable Blood/JSON (`@derive(std.Json)`).
- **Responsive Ableton-12-grade MIDI & Piano Roll (`pkg/ui` + `v.canvas`):** Scale-folding, instant drag/resize/slice/velocity-ramp/strum, and clip jamming at 60+ FPS — eliminating REAPER MIDI friction.
- **Native Synth & Visual Studio Suite:** Three first-party pure-Blood synths (**Wavetable**, **FM**, **Subtractive**) + **Visual Parametric EQ**, **Spectral/LUFS/Phase Analyzer**, **Visual Compression & 3-Band OTT**, and full spatial/distortion FX — all sharing one zero-allocation DSP kernel.
- **Live Human + AI Collaboration (`pkg/mcp/*`):** Built directly on Blood `0.0.28`'s first-party MCP server so you can jam in the piano roll and twist knobs while an AI co-producer sculpts wavetables, answers a motif, carves EQ space, or checks LUFS/spectrum on the same live session.
- **Open escape hatches preserved:** Standard `.mid`, `.wav`/stems, optional `.RPP`, and native `--emit cdylib` `.clap` plugin export when desired.

---

## 2. Shared Pure-Blood DSP Architecture (Zero Duplication)

Rather than three disconnected synths with separate envelopes and effects, every synth in the suite shares a single real-time-safe kernel built directly on Blood `0.0.28`'s `pkg/audio` (`simd<f32, 4>`, radix-2 FFT/IFFT, `hermite4`, `Ladder2x`, `CytomicSvf`, `Lr8Split`, `FormantFilter`, `TapeSaturator4x`, `GritFx`, `GlueCompressor`, `EnsembleChorus`, `FdnReverb`, `StereoConvolver`, `apply_true_peak_limiter`, `measure_lufs`, `analyze_critic`).

### Core Invariants (Non-Negotiable)
1. **Zero allocations in the audio path:** Every per-block render entry (`render_block`) is verified with `@budget(max_heap_allocs: 0)` in tests.
2. **Anti-aliased by construction:** Mipmapped FFT wavetables + oversampled nonlinearities (`Ladder2x`, `TapeSaturator4x`, 4× wavefolder/clipper) so loud, crunchy patches stay punchy without harsh digital foldback.
3. **UI & AI Telemetry Built In:** Every EQ, compressor, filter, and wavetable exposes cheap read-only snapshots (transfer function `H(f)`, gain-reduction dB, live waveform/spectrum ring buffers, active mod values) for both `pkg/ui` GPU visualizers and `pkg/mcp` inspection.
4. **Real-Time Throughput Gate:** Benchmark every synth voice engine (`blood bench` / timed render tests) targeting **≥ 10× real-time** on a single core at 48 kHz under heavy polyphony + unison + FX.

### Planned Module Layout

```text
synth/
  mod.blood        # Shared DAHDSR envs, 4x MSEG/LFOs, 8 Macros, 32-slot Mod Matrix, Voice Allocator (poly/legato/MPE)
  fx.blood         # Shared reorderable FX rack: Crunch/Wavefold, Hyper/Dimension, 3-band OTT, Visual 8-band EQ,
                   #   Comb/Phaser/Flanger, Tempo Stereo Echo, Room/Hall/Plate Reverb, Visual Compressor + Limiter
  meter.blood      # Real-time 6-band + full-FFT spectrum, oscilloscope, stereo correlation/goniometer, LUFS/dBTP
  wavetable.blood  # FFT-mipmapped 2048xN wavetable bank, formula/harmonic/WAV-import builders, spectral morph
  wt_synth.blood   # Synth 1: TympWT (Serum-inspired crunchy dual-osc + sub + noise wavetable synth)
  fm_synth.blood   # Synth 2: TympFM (6-op matrix PM/FM + wavetable-carrier hybrid + DX7 .syx bridge)
  va_synth.blood   # Synth 3: TympVA (lush polyphonic analog wrapping/extending audio.AnalogPolySynth)
  preset.blood     # Unified @derive(std.Json) patch & wavetable serialization + curated factory banks
```

---

## 3. Synth 1 — `TympWT` (Crunchy Wavetable Synth — Phase 1 Stress Test)

This is the centerpiece Blood DSP stress test — designed for modern crunchy basses, ripping FM growls, shimmering hypersaws, crystalline JRPG bells, and evolving cinematic pads.

### Signal Flow (Per Voice -> Stereo FX Rack)

```text
[Osc A: 2048xN Mip WT + Warp + 1-16x SIMD Unison] --+
[Osc B: 2048xN Mip WT + Warp + 1-16x SIMD Unison] --+--> [Filter 1 (Voice)] --> [Voice VCA + Pan]
[Sub Osc: Sine/Tri/Saw/Sq (-2..0 oct, direct opt)]--+         |
[Noise/Attack Osc: White/Pink/Sample one-shot]    --+         v
                                                     (Poly Voice Sum)
                                                              |
                                                              v
  [Reorderable FX Rack: Distortion/Fold -> Hyper/Dim -> 3-Band OTT -> Filter 2 / Phaser ->
                        Visual 8-Band EQ -> Tempo Stereo Echo -> Studio Reverb -> Limiter]
```

### Key Technical Specs
- **Mipmapped Wavetables (`wavetable.blood`):**
  - `2048` samples/frame × up to `256` frames (default `64` for fast startup, `256` supported).
  - Precomputed via `audio.fft_radix2_inplace` / `ifft_radix2_inplace` into **10 octave mip levels** (cutting partials above `Nyquist / 2^mip`), indexed per-sample from oscillator phase increment `dt` with bilinear mip+frame crossfade and **cubic Hermite (`audio.hermite4`)** sample lookup.
  - **Built-in Table Recipes:** Classic Analog (`Init Saw/Pulse/Tri/Sine`), **Acid/Reso**, **Digital Growl / Monster**, **Spectral Formant Vocal**, **FM Metallic Glass**, **PWM Sweep**, **Harmonic Organ/Drawbar**, **Chebyshev Fold**, plus **`.wav` single-cycle/multi-frame importer** and a **formula/harmonic editor** so both humans and AI can author brand-new wavetables cleanly.
- **Real-Time Warp Modes (per Oscillator, modulatable!):**
  - `None`, `Sync` (windowed hard-sync 1×..16×), `BendPlus`, `BendMinus`, `BendBoth`, `Pwm`, `Asym`, `Mirror`, `Quantize` (gritty bit/sample phase crush), **`FmFromB` / `FmFromSub`** (audio-rate phase modulation — key to Serum growls & metallic plucks!), **`AmFromB` / `RmFromB`**, and `PhaseDistort`.
- **Hardware SIMD Unison (`simd<f32, 4>`):**
  - `1..16` unison voices processed in 4-wide SIMD lanes with configurable `detune_cents`, `blend` (center vs. side weighting), `stereo_width`, `rand_phase`, and `stack_mode` (`Center`, `+1 Oct`, `+7 Semi`, `PowerChord`).
- **Voice Filter (`Filter 1`):**
  - `LadderLP24` / `LadderLP12` (`audio.Ladder2x` nonlinear drive + resonance)
  - `SvfLP12` / `SvfHP12` / `SvfBP12` / `SvfNotch` / `SvfPeak` (`audio.CytomicSvf`)
  - **`CombPlus` / `CombMinus` / `Flange`** (pitch-tracked fractional Hermite delay resonator — essential for crunchy metallic/vocal/neuro bass grit)
  - **`Formant`** (vowel-morphing `audio.FormantFilter`)
  - **`DiodeAcid`** (high-drive asymmetric resonant ladder)
- **Modulation Matrix (`mod.blood`):**
  - 3× DAHDSR Envelopes (curved attack/decay/release)
  - 4× Breakpoint MSEG / LFOs (up to 16 control points each with per-segment curve tension; free, sync, trigger, or one-shot envelope mode)
  - 8× Macros (`M1..M8`), Velocity, Keytrack, Mod Wheel, Pitch Bend, Aftertouch, Note-Random
  - 32-slot matrix routing any source to Osc A/B WT-pos, Warp, Level, Detune, Pitch, Filter Cutoff/Res/Drive, or FX Rack parameters (with bipolar range + optional aux depth source).
- **Crunchy FX Rack (`fx.blood`):**
  - **Distortion (`4× oversampled`):** Tube, SoftClip, HardClip, **Sine Wavefolder**, Diode, Downsample/Bitcrush (pre/post filter toggle).
  - **3-Band OTT (`audio.Lr8Split`):** Downward compression + upward expansion across Low/Mid/High bands with `depth`, `time`, per-band gains, and live GR metering.
  - **Hyper/Dimension:** Micro-detuned stereo unison chorus + 4-tap Haas dimension expander.
  - **Visual 8-Band Parametric EQ:** `CytomicSvf` filters + exact complex frequency-response evaluator `eq_response_db(hz)` for GPU UI plotting.
  - **Phaser/Flanger, Tempo Stereo Ping-Pong Echo, Studio Reverb (FDN/Hall/Plate/IR)**.

---

## 4. Synth 2 & Synth 3 (Phase 2 — After `TympWT` Proves the Kernel)

Because `mod.blood`, `fx.blood`, `meter.blood`, and `preset.blood` are shared from Day 1, adding the next two synths is super clean:

- **`TympFM` (Modern 6-Op FM/PM):**
  - 6 operators with a full `6×6` modulation matrix (arbitrary algorithms + self-feedback on any op), ratio/fixed-Hz modes, per-op waveform choice (Sine, Half-Sine, Abs-Sine, Saw-ish, or a **single-frame Wavetable operator**!), per-op DAHDSR, plus DX7 `.syx` cartridge import so our existing 64 forged JRPG patches play natively inside Tympanic without Dexed!
- **`TympVA` (Lush Polyphonic Subtractive Analog):**
  - Built directly on `audio.AnalogPolySynth` (`Ladder2x`, `UnisonSupersaw`, `WarmSubOsc`, component drift, `EnsembleChorus`, `TapeDrift`) connected to the unified MSEG/Mod Matrix, Preset JSON, and FX Rack.

---

## 5. Phased Execution Plan (Proof Before Expansion)

| Phase | Deliverable | Hard Proof Gate |
|---|---|---|
| **Phase 1A** | `wavetable.blood` + `mod.blood` + `wt_synth.blood` core (mipmaps, warps, SIMD unison, filters, mod matrix) | `@budget(max_heap_allocs: 0)` passes; zero-aliasing FFT sweep test; benchmark ≥ 10× real-time; ear-audit raw oscillators/filters/FM growls |
| **Phase 1B** | `fx.blood` + `meter.blood` + `preset.blood` (4× distortion/wavefold, 3-band OTT, Visual 8-band EQ, Hyper/Dimension, Echo, Reverb, JSON presets + 12+ factory patches) | Zero-alloc FX rack; 3-band OTT & EQ transfer-curve unit tests; ear-audit full crunchy Wavetable showcase (neuro/FM bass, supersaw anthem, comb pluck, vocal morph pad, JRPG crystal lead) via Blood-native WAV + LUFS/spectral QA |
| **Phase 2** | `fm_synth.blood` (+ DX7 `.syx` native playback!) + `va_synth.blood` on shared kernel | Ear-audit all 3 synths playing a full multi-track Tympanic arrangement **100% pure Blood — zero Surge XT / Dexed / REAPER needed!** |
| **Phase 3** | Live low-latency audio bridge (small C FFI to PipeWire/ALSA/`miniaudio`) + **Tympanic MCP Server (`pkg/mcp`)** | Live real-time audition & AI co-producer tool loop (edit notes/patches/EQ -> hear in <50 ms -> inspect spectrum/LUFS) |
| **Phase 4** | **Native GPU DAW UI (`pkg/ui` + `v.canvas`)**: Ableton-12-style responsive MIDI Piano Roll, Live Wavetable/MSEG Synth Rack, Visual Parametric EQ + Spectrum, Visual Compressor/OTT, Master Meters | 60+ FPS zero-alloc frame verification (`std.perf.heap_allocs()`), smooth human + AI simultaneous editing on one live project |
| **Optional** | Native `.clap` export (`blood build --emit cdylib`) | Load `TympWT.clap` directly inside any external DAW |

---

## 6. Open Design Decisions to Confirm Before Phase 1A

1. **Wavetable resolution default:** `2048` samples × `64` frames (~5 MB per bank with 10 mipmaps — instant build, super crisp) with optional `256`-frame mode? *(Recommended: yes — 2048×64 covers 99% of Serum tables with fast load times and scales cleanly to 256.)*
2. **Real-time live audio strategy for Phase 3:** Single-header `miniaudio.h` via Blood FFI (cross-platform Linux PipeWire/ALSA + macOS CoreAudio + Windows WASAPI in ~100 lines of C) vs. Linux-only `libpipewire`? *(Recommended: `miniaudio.h` — MIT/Unlicense FOSS, zero system-header headaches, works everywhere Blood runs.)*
3. **First sonic stress-test target for Phase 1B:** Build a diverse 5-patch showcase + 1 full mini-track rendered **100% pure Blood** (e.g., FM Growl Bass, 16-voice Hypersaw Lead, Pitched-Comb Cyber Pluck, Vocal Formant Morph Pad, Crunchy OTT Breakbeat/Synthwave Groove) so we hear immediately whether `TympWT` actually delivers Serum-grade crunch & weight.
