# Studio Scope

Open **Scope** and play the project. The page measures the 48 kHz stereo monitor after the master chain, A/B gain matching and mono switch. It sees effect tails, previews and overloads before the monitor click and the audio driver's ±1 clamp. Scope controls leave the mix, transport, project file and undo history alone.

- **Freeze** keeps the entire display still while the music continues. Inspect the captured spectrum or change the display scales. **Resume** starts fresh analysis windows and keeps the accumulated peaks and history.
- **Clear peaks** clears the gold spectrum trace and the L/R maxima, including overload warnings. The live readings and loudness history remain.
- **Reset** clears all measurements and the pinned cursor, resumes capture and keeps the display settings.

Capture runs while Scope is open. A frozen display survives navigation. A return to live capture starts new FFT, phase and loudness windows so samples from different visits cannot combine. The time axis counts captured audio, including silence. Gaps while the windows refill are intentional.

## Spectrum

The cyan trace spans **20 Hz to 20 kHz** on a logarithmic axis. The range buttons set the bottom of the graph to −48, −72 or −96 dBFS. **Peak hold** toggles the gold maximum trace. Maxima continue accumulating while hidden. The white point follows the strongest spectral peak. Click or drag to pin a display band and read its center frequency, level and maximum. Use **Follow peak** or right-click the plot to release it.

For an EQ check, clear the peaks, play one phrase, then freeze. Inspect the region of interest. After editing the EQ, resume and reset for a fresh pass over the same phrase.

### Calibration

A periodic Hann window covers 8,192 samples (170.7 ms). Updates are 2,048 samples apart (42.7 ms). The FFT spacing is 5.859375 Hz. One complex transform packs left into the real input and right into the imaginary input. With transform `Z` and size `N`, each positive-frequency bin uses

```
P[k] = (4 / N²) × (|Z[k]|² + |Z[N−k]|²)
A[k] = (P[k−1] + P[k] + P[k+1]) / 1.5
dBFS = 10 log10(A[k])
```

Mirrored powers preserve opposite-polarity signals. The normalization compensates for Hann gain and the three-bin main lobe. A bin-centered full-scale sine on both channels reads 0 dBFS in phase or in anti-phase. The same sine on just one channel reads −3.01 dBFS. A broadband signal can put several partials in one main lobe.

The plot has 257 log-spaced points. Wide cells take the largest local power. Empty cells and the 20 Hz boundary interpolate adjacent powers. The peak-frequency estimate uses three neighboring magnitudes and works best for an isolated tone. The graph reports local spectral levels. Use the L/R meters to check sample headroom.

## Stereo image

The trace shows the last 2,048 sample intervals (42.7 ms). **Auto** fits that trail to the circle with a gain cap of about 15×. The fixed 1×, 2× and 4× buttons allow direct visual comparisons. Points outside the circle stop at its rim. Scaling affects only the drawing.

- A centered mono signal draws vertically. Hard left and hard right follow the marked diagonals.
- Opposite polarity draws horizontally. A sustained negative correlation indicates possible cancellation when summed to mono.
- The correlation reading uses a full 100 ms of unweighted samples. A dash means the window is incomplete or a channel is below the meter floor.

## Loudness and output

The green **LUFS-M** trace measures 400 ms. Violet **LUFS-S** measures 3 seconds. Both use the Studio bus meter's K-weighting and update every 100 ms. Each reading waits for its first complete window. Select **10 s**, **30 s** or **60 s** without clearing history. The dashed gold line follows the Master assistant's target. **±6 LU** zooms around that reference.

Each L/R bar spans −48 to 0 dBFS. **Now** shows the greater sample peak of the current partial and last complete 100 ms interval. **Max** holds the largest absolute sample since capture began or peaks were cleared. Red warns of samples over 0 dBFS. For integrated LUFS and oversampled true peak in dBTP, use the [Master analysis](MASTERING.md).

## Integration and verification

Construct the session's private `meter_scope` with `new_scope()`. On navigation call `scope_listen(mut state.session.meter_scope, page == .Scope)`. In the existing playback loop, call `scope_push(mut s.meter_scope, l, r)` only when `s.meter_scope.active` is true, beside the existing loudness tap. Keep offline renders separate. Route `StudioMsg.Scope { action }` to `scope_action` outside the edit journal, and pass the full viewport dimensions to `draw_scope` below the shared navigation.

Session construction allocates fixed-length sample, window, FFT, display and 600-entry history buffers. The tap has zero heap-allocation and buffer-copy budgets. At 48 kHz at most one transform falls in a 256-frame block. Invalid input samples become zero in the analyzer, and its input is bounded to ±64 for finite power calculations. The audio path receives the original samples.

```sh
blood check && blood lint && blood test
blood test --release --show-output daw/scope_meter_tests.blood daw/scope_view_tests.blood daw/scope_profile_tests.blood
mkdir -p out
blood build --release -o out/tympanic-scope
out/tympanic-scope studio-shot out/scope.png scope
out/tympanic-scope studio-shot out/scope-compact.png scope compact
```

The screenshot fixture uses the synthesized starter project, enables the ±6 LU view and advances the normal playback path to fill the history. The timing probe measures only the analyzer, including FFT blocks, independently of synthesis and GPU drawing.
