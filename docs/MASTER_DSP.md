# Auto mastering and peak protection

Auto is an optional starting point for the [Studio master bus](MASTERING.md). Balanced remains the default. The search runs locally on the dry 48 kHz stereo mix. It uses deterministic DSP and needs no reference audio, model or network access.

```blood
let report = tympanic.synth.suggest_master(raw, .Auto, -14.0, -1.2, 0.75)
```

The same option is available through `analyze_master` with `{"style":"Auto","target_lufs":-14,"ceiling_dbtp":-1.2,"strength":0.75}`. Analysis leaves the project unchanged. Check `report.usable` and `report.reasons`, audition at matched gain, then keep or edit `report.config`. The saved chain uses the existing scalar controls.

## How a chain wins

1. Measure the entire selection. Up to three seconds, the trials use the original audio. On longer material, take a one-second window around the largest sample peak and one around the most energetic 100 ms in each other third. Fade internal cuts over 5 ms. These excerpts can miss unusual passages.
2. Render trim alone and the four named styles through the same latency-compensated processor as export. Try up to two trim settings per chain. Fit the requested **change** in integrated loudness so a loud passage stays louder than the program average.
3. Prefer small loudness error, true-peak headroom, gentle correction of audible band ratios, preserved crest factor and mono compatibility. The score considers correlation and the fraction of bass energy in the side channel. Strength scales the tonal goals and the processing amounts. Trim alone wins close calls.
4. If the winning render still has a measurable imbalance, test one more EQ adjustment. Move each band by at most 0.45 dB times strength, within the existing suggestion limits. Keep this change only if the complete score improves.
5. Fit the winning chain to the absolute target over the **whole selection**. For long input, try up to three full-length trim settings, replaying the best one if necessary. Both report snapshots cover the entire selection. Printing the same dry mix, range and tail with the proposed configuration reproduces the reported Studio measurements.

The excerpt search is bounded. Full measurements and the final render still scale with duration. Use a representative section to iterate, then analyze the full song before committing.

## When to review the source

- Silence, a signal below the loudness gate, or correlation below −0.25 leaves the chain disabled. Auto also declines very quiet material below −55 LUFS-I with peaks below −30 dBTP. Even +24 dB of trim would leave it outside the quietest target's 1 LU tolerance.
- Under 400 ms, Auto offers only a trim and peak-protection preview. Zero strength also leaves the tone, dynamics and image alone.
- Auto limits pre-EQ drive above the ceiling to 3–5 dB according to strength, or 2 dB for sparse transients and short clips. It declines overloads that exceed that allowance even at −36 dB trim. A miss over 1 LU makes the result preview-only. Check repeated peaks and polarity before requesting more level.

## Two peak checks

The linked limiter checks both the native 12-tap meter response and a 32-tap Kaiser-windowed sinc at 4×. Their respective margins are 0.10 and 0.06 dB. The 148-frame smoothed attack and 31 frames of filter history fit within the existing 181-frame lookahead. Total chain latency stays at 192 frames. The release slows for repeated hits after 10–200 ms below limiting, then returns to its regular speed.

Finite exports check the cropped waveform again with zero-padded and reflected boundaries. A crossing on either check attenuates the whole file with a 0.02 dB margin. Trial scores use the higher peak. The published dBTP value comes from Studio's native meter after the guard, so an independent resampler can report a different peak, especially on abrupt edges and high frequencies.

Run `blood test synth/master_tests.blood synth/master_auto_tests.blood synth/master_safety_tests.blood daw/mastering.blood --release --guard`. To cross-check a printed float WAV independently, use `ffmpeg -hide_banner -i print.wav -af ebur128=peak=true:framelog=verbose -f null -` and inspect the final summary.
