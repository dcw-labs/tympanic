# Electronic and analog synthesis audit

This pass targets clean high partials, a stable bass fundamental under modulation and controlled nonlinear drive. Serum and Diva describe listening goals. The numerical references here are generated signals. There was no plug-in null test or human listening sign-off.

## Reference boundary and implementation

- **Surge XT.** The [scene manual](https://surge-synth-team.org/surge-xt/manual/scene-controls/) describes selectable oscillators including Modern, Wavetable, Window, Twist and FM, unison spread, filter routing and waveshaping. The [filter overview](https://surge-synthesizer.github.io/sst-docs/docs/sst-filters/) lists SIMD-based vintage ladder, OB-Xd, K35 and diode families. The [technical reference](https://surge-synth-team.org/surge-xt/manual/technical-reference/) exposes oversampling and interpolation choices on the string oscillator. No internal rate is assumed for the other algorithms. The [effects manual](https://surge-synth-team.org/surge-xt/manual/effects/) separates scene inserts, sends and global processing. Study was limited to architecture, public documentation and the [WT format specification](https://raw.githubusercontent.com/surge-synthesizer/surge/main/resources/data/wavetables/WT%20fileformat.txt). No GPLv3 DSP implementation, coefficients, presets or tables were ported.
- **Dexed and MSFA.** [Dexed](https://github.com/asb2m10/dexed) is GPLv3. The underlying Google MSFA engine carries Apache-2.0 headers. The comparison used MSFA's [feedback](https://github.com/google/music-synthesizer-for-android/blob/master/app/src/main/jni/fm_op_kernel.cc), [envelopes](https://github.com/google/music-synthesizer-for-android/blob/master/app/src/main/jni/env.cc), [key scaling](https://github.com/google/music-synthesizer-for-android/blob/master/app/src/main/jni/dx7note.cc) and [LFO](https://github.com/google/music-synthesizer-for-android/blob/master/app/src/main/jni/lfo.cc) mathematics. The Blood renderer uses its own floating-point matrix and editable envelopes throughout.
- **Tympanic.** The baseline at `f7c27d1` already had 15 FFT mips, two-cycle spectral morphing, a basic WAV reader, a nonlinear `audio.Ladder2x`, a four-lane unison oscillator and a six-operator FM matrix. The changes address processing after mip selection, circuit choice, file interchange, crossover phase and DX parameter mapping. No new runtime dependency is required.

### Oscillators and files

[WT](../synth/wt_synth.blood) previously warped phase once per sample. A mip limits the input spectrum, while phase modulation creates new sidebands. The new clock runs both oscillators and the sub together at 2× for nonlinear maps and at 4× for Sync and Mirror. Unwarped playback and intentional Quantize keep the base clock. Mip choice accounts for phase slope. Four lanes share the lookup and morph adjacent taps before Hermite interpolation. The signed power-1.5 detune distribution holds the center steady. The sub starts at a defined phase and can bypass filtering.

[Table preparation](../synth/wavetable.blood) retains complex spectral morphing and adds fundamental-anchored harmonic stretch, a moving three-bin magnitude envelope and seeded phase dispersion consistent across frames. Set `spectral` and `spectral_amount` (−1 to 1) per oscillator before building the bank. All transforms and mip construction happen outside rendering.

[Import](../synth/wt_import.blood) accepts complete 2048-sample cycles in [Serum-style WAV](https://surge-synth-team.org/surge-xt/manual-rack/vco/) and little-endian Surge `vawt` files. It supports float32, legacy and full-range signed 16-bit WT, ignores trailing flagged metadata and rejects sample mode, non-finite input and partial frames. WAV geometry determines frame boundaries. It does not interpret loop markers, resample audio or import plug-in patches. The [Studio drop workflow](DEVICES.md#tympwt) replaces A. Both A and B can carry embedded mono float32 sources in v1 JSON. Missing sources select the factory table.

### Filters and rack

[Analog circuits](../synth/dsp/analog.blood) follow the trapezoidal integrator approach in [Zavalishin, The Art of VA Filter Design](https://www.native-instruments.com/fileadmin/ni_media/downloads/pdf/VAFilterDesign_2.1.0.pdf). At 2×, use a bounded cubic saturator with analytic slope, estimate the current feedback return, apply a Newton correction and commit state once. Vintage uses four saturating poles. Diode uses unequal positive and negative rails. OB 12 and 24 use one or two damped state-variable sections. K35 feeds the difference of two RC outputs back into the input. These are topology-inspired low-pass models with bounded solver work.

WT evaluates each voice separately and feeds 2× oscillator pairs with fresh noise directly into the selected circuit. Dry decimators run at full wet so a mix change has continuous history. [VA](../synth/va_synth.blood) defaults to Classic. Blood's AnalogPolySynth exposes only a stereo sum, so the new VA choices open the native ladder and process that sum with the latest note's key, velocity and envelope. Cutoff also follows both LFOs of the newest active voice, including delay and held values. Chords share drive and cutoff. Independent per-note circuit selection in VA would require a pre-filter voice tap upstream.

[Crunch](../synth/fx.blood) replaces ramp interpolation, one-pole smoothing and boxcar decimation with [polyphase allpass stages](../synth/dsp/oversampling.blood) and [first-order ADAA](../synth/dsp/adaa.blood), following [Parker, Zavalishin and Le Bivic](https://dafx.de/paper-archive/2016/dafxpapers/20-DAFx-16_paper_41-PN.pdf). At 4×, difference successive antiderivatives and divide by the input increment. Use the midpoint transfer near zero increment. The four primitives are log-cosh, piecewise quadratic/linear, integrated sine and asymmetric scaled log-cosh. Dry and wet share the IIR phase response. ADAA adds half an internal sample. The outer halfband coefficients fit a half-sample branch phase difference by least squares at 450 frequencies through 0.958π. Tube and Bitcrush retain their own paths.

OTT splits at 125 Hz and 2.5 kHz. Summing another high crossover's two outputs on the low branch matches the high split's allpass phase. Partial depth uses the aligned sum as dry. Detection blends 60% stereo RMS and 40% peak. The eight patch effects keep their histories when moved. Missing or invalid slot permutations restore the original order. Mixer inserts remain separate.

### DX7 behavior

[FM](../synth/fm_synth.blood) evaluates feed-forward edges with the current sample and self or imported stack feedback with the last two completed samples averaged. For feedback 1–7 the return depth is `2^(feedback−8)` cycles. Zero disconnects it. User-authored reverse edges retain one sample of delay.

The imported rate index is `floor(41 × rate / 64)`. Four mantissas per octave set the reference time for an eight-octave decay at 44.1 kHz. The keyboard offset uses `floor(clamp(floor(note/3)−7, 0, 31) × sensitivity / 8)` quarter-octaves. The breakpoint counts semitones from MIDI 21. Depth and curve fields control left/right level scaling. Keyboard boosts stop at unity or the edited operator gain, whichever is greater. Rate scaling preserves shorter user-edited durations. Above the low-level knee, eight level units double amplitude. LFO speed follows the segmented MSFA rate curve. Low-level and exponential curves, segment duration caps, the triangle LFO, velocity and the 32-frame modulation clock remain approximations. All 64 original cartridge voices are imported and rendered under the allocation budget.

## Ownership and compatibility

| Layer | Responsibility |
|---|---|
| Existing Blood `pkg/audio` | HalfbandPoly, AllpassStage, Lr8Split, FFT, WAV decoding, legacy ladder, oscillators and level analysis |
| Local `synth/dsp` | Steep cascaded halfbands, ADAA state and saturating TPT circuits. Candidates for upstream reuse after separating patch enums and testing more sample rates |
| Synth and Studio | Warp clocks, mip and unison policy, WT file validation, DX mapping, detector tuning, rack order, preset identity, editor and history |

The `tympanic.studio.v1`, `tympanic.wt.v1` and `tympanic.va.v1` readers accept older documents. New fields have defaults. Recall keeps explicit parameter values. Updated DSP changes the sound of affected modes. Cyber Comb Pluck's factory gain fell from 0.76 to 0.32 after a headroom failure. [Factory indices](SOUND_BANK.md#edm-and-modern-analog) 0–127 remain fixed. New patches occupy 128–134. Incoming GM programs 34, 51, 59, 85 and 95 select new voices. Undercurrent and Steel Cable share bass programs 39 and 37 on export, preserving polyphony for incoming Goblins and Sitar parts.

## Reproduction and limits

The full suite uses the existing FreePats accordion and VSCO-2 violin SFZ test fixtures under `assets/sfz`. Studio synthesis and the seven new examples use no SFZ assets.

```sh
blood check && blood lint && BLOOD_TEST_TIMEOUT_MS=120000 blood test
BLOOD_TEST_TIMEOUT_MS=120000 blood test --release --guard --show-output
blood build --release -o out/tympanic-studio
taskset -c 3 out/tympanic-studio edm-bench
for run in 1 2 3 4 5; do taskset -c 3 out/tympanic-studio wt-bench; done
out/tympanic-studio edm-demo out/edm
```

[FFT tests](../synth/edm_tests.blood) discard 4096 samples and analyze the next 4096 at coherent frequencies. They sum the fraction of non-DC power outside integer harmonics across each sweep, then compare with the same nonlinear transfer or phase map at 1×. The test cannot detect alias components landing on harmonic bins. The ratios apply to the selected tones.

- The worst warped ratio was about 0.0471 of the 1× result (Bend, limit 0.10). Sync fell from 1.7364 to 0.0312 across four tones. Its octave partial stayed within 2% of the midrange reference from 12 to 20 kHz.
- The worst Crunch ratio was 0.00000784 (HardClip, limit 0.001). An undriven 0.25-peak sine stayed between −15.75 and −14.95 dB RMS across 12–20 kHz. OTT's neutral partial-depth sum stayed within 0.05 dB across seven tones including both crossover regions.

### Quiet-core release benchmark

On 2027-01-02, the standard Blood 0.0.28 release build at `9c6784e` (rebased onto `bddd2c4`) ran on logical CPU 3 of a Ryzen 7 5800X. The two benchmarks ran sequentially. Process sampling detected no concurrent builds or tests. CPU 3 and its SMT sibling 11 were 3.02% and 3.98% busy in the preceding two seconds. The sibling recorded no busy ticks during the run.

Each pass renders 48,000 stereo frames in blocks of up to 256 frames with four notes × eight unison lanes, FM from B, sub, noise, SineFold, OTT, Hyper, EQ and Glue. [`edm-bench`](../synth/edm_bench.blood) takes the median of five fresh instruments per circuit. It times and counts allocations from note-on through the last block, excluding setup and analysis. Each new mode must take at most 100 ms and allocate nothing.

| Circuit | Median ms | Real time | Heap allocations across five runs |
|---|---:|---:|---:|
| VintageLadder | 82.97 | 12.05× | 0 |
| ObXd12 | 73.28 | 13.65× | 0 |
| ObXd24 | 88.95 | 11.24× | 0 |
| K35 | 79.62 | 12.56× | 0 |
| DiodeAcid | 88.75 | 11.27× | 0 |
| Ladder2x (legacy) | 138.02 | 7.25× | 0 |

All five new circuits cleared 10× on this workload. [`wt-bench`](../synth/preset.blood) uses the legacy ladder and the default effect order. Its timer starts after note-on. The five separate invocations took 137.74, 138.01, 138.32, 138.02 and 138.14 ms. The table gives 1,000 divided by the median in milliseconds. This forced polyphonic bass chord reached +1.18 dBTP before limiting. The different rack order and timing boundaries limit direct comparisons of filter cost.

### Earlier measurements under load

The review added continuous dry decimation, fresh 2× noise and finite-input checks. To measure their cost, I rebuilt `8ab3f39` and the revised code with `blood build --release` and ran them consecutively on logical CPU 3. All logical CPUs were about 80% busy before and after the comparison. Both builds missed 10× under this load, with zero heap allocations. The paired runs give a local comparison under contention.

| Circuit | Before review | After review |
|---|---:|---:|
| Vintage ladder | 8.60× | 8.34× |
| OB-Xd 12 | 9.79× | 9.32× |
| OB-Xd 24 | 8.21× | 8.02× |
| K35 | 8.78× | 8.66× |
| Diode Acid | 8.29× | 8.03× |

A separate native-CPU build with `--opt 3 --lto thin` and profile feedback from the seven `edm-demo` renders measured 8.95×–10.55× under similar load. Only OB-Xd 12 cleared 10× in that run.

The legacy benchmark took 141.07 ms (7.1×) before review and 176.51 ms (5.7×) during the loaded recheck, both with zero allocations. Other polyphony, 4× Sync and effect combinations need separate measurements.

### Listening sheet

The demo writes seven raw float WAVs, each held one second at velocity 0.82 with three seconds of release. Use the [playing notes](SOUND_BANK.md#edm-and-modern-analog) to check the bass in mono, listen for high-frequency splash during movement and compare chord attacks at matched listening level. These baselines precede the monitor limiter. FFmpeg’s EBU R128 meter agreed within 0.05 LU and 0.05 dB at the displayed precision. Band columns show relative energy in dB. Automated checks require true peaks below −2 dBTP for these notes and below −1 dBTP for strong solos and chord probes. Human timbre approval is still open.

| Index | LUFS-I | dBTP | Sub | Bass | Low mid | Mid | Presence | Air |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 128 | -20.39 | -10.89 | -74.0 | -14.4 | -0.8 | -9.6 | -18.3 | -27.9 |
| 129 | -16.46 | -4.17 | -2.4 | -9.0 | -8.5 | -8.7 | -15.8 | -38.3 |
| 130 | -20.85 | -6.46 | -5.4 | -5.6 | -4.8 | -9.6 | -28.7 | -47.4 |
| 131 | -30.01 | -10.65 | -27.3 | -38.0 | -16.4 | -0.5 | -10.7 | -28.3 |
| 132 | -12.47 | -3.09 | -5.0 | -1.9 | -14.4 | -28.9 | -60.3 | -73.7 |
| 133 | -22.30 | -11.14 | -46.9 | -5.9 | -2.4 | -8.4 | -17.0 | -29.5 |
| 134 | -18.88 | -10.30 | -47.4 | -7.7 | -1.9 | -8.0 | -17.2 | -47.6 |
