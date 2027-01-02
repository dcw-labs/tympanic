# Studio master bus

Use one `tympanic.synth.MasterChain` for the 48 kHz stereo bus. Keep it across blocks and call `reset()` on a seek. The chain uses fixed storage, including its detectors, delay and meters.

```blood
let chain = tympanic.synth.MasterChain.new()
let cfg = tympanic.synth.MasterConfig {
    enabled: true, control_low: 0.3, control_mid: 0.0, control_high: 0.2,
}
chain.process_block(mut left, mut right, frames, cfg)
let bass_cut_db = chain.band_reduction_db(0)
let limiter_cut_db = chain.reduction_db()
```

`MasterConfig` defaults to disabled. An enabled flat chain applies peak protection and 192 frames of delay (4 ms). A disabled or invalid chain passes input straight through and clears pending audio on the next nonempty block. Validate edits with `cfg.valid()`. Configs contain only scalar values. Use `cfg.clone()` when storing a second owned copy.

## Dynamic EQ

The signal passes through trim, static tone, stereo width and side filtering, dynamic EQ, parallel glue, the dry audition crossfade, the oversampled exciter and the true-peak limiter. The exciter mix fades to zero for dry audition. The dynamic EQ adds no delay.

| Meter | JSON field | Range | Knee center, dBFS RMS | RMS / attack / release, ms |
| --- | --- | --- | ---: | ---: |
| 0 | `control_low` | Below 250 Hz | −24 | 20 / 18 / 120 |
| 1 | `control_mid` | 250 Hz to 4 kHz | −21 | 10 / 9 / 90 |
| 2 | `control_high` | Above 4 kHz | −28 | 5 / 4 / 65 |

Each amount is a finite `f32` from 0 to 1. Omitted fields load as zero. At 1, a band cuts 1 dB per 4 dB above threshold, with a 6 dB soft knee and a 3 dB cap. At 0.5, the maximum is 1.5 dB. Live amount changes ramp over 5 ms.

The detector splits both channels at 250 Hz and 4 kHz. It averages stereo power every millisecond, smooths it per band and drives the same gains for left and right. Gain envelopes advance every sample, independent of host block length. Two shelves relative to the mid gain shape the audio. At zero reduction the samples pass through exactly. With all controls at zero the detector also switches off.

`band_reduction_db(band)` reports the current positive cut at the EQ stage. Near a crossover, the audible cut blends neighboring settings. Invalid indices, fully dry monitoring and reset return zero. `reduction_db()` continues to show just the final limiter.

## Measured suggestions

Choose **Auto** to compare five chains on the current mix, then measure the winner over your full range. **Balanced** remains the starting style. The [Auto and peak protection notes](MASTER_DSP.md) explain the scoring, safety margins and limits.

`suggest_master(raw, style, target_lufs, ceiling_dbtp, strength)` measures the source, proposes tone and width, and runs the same band detectors at the initial peak-constrained trim. Read `report.reasons` for the measurements behind each proposed cut.

- The probe ignores milliseconds below −50 dBFS stereo RMS. It skips band control for sparse transients, under 120 ms of active audio, or zero strength.
- The average level uses mean band power. The loud-passage estimate weights each millisecond by its power, giving repeated surges more influence than a single maximum. For power `p`, its RMS is `sqrt(sum(p²) / sum(p))`.
- Control grows with loud-passage level, its rise above the average and time spent demanding at least 0.25 dB of cut at full control. A rise of at most 1.5 dB or at most 15 ms of demand leaves the band alone. Suggestions top out at `0.5 × strength` and omit amounts below 0.02.

The assistant then fits trim by rerendering the untouched source through the complete chain. `report.after` is measured on the selected render. Check `report.usable` before applying. The monitor uses the measured loudness difference and source peak for gain-matched A/B. Reanalyze after changing the mix or processing.

## Finding trouble by bar

Choose **By bar** after an analysis. Cyan and gold show the original mix and suggestion. Each bar shows stereo RMS with a line for its highest sample. Use **Overview** for integrated loudness and reconstructed true peak. These measurements reuse the chosen chain's final print and preserve continuous filter and limiter state across bars.

Click a bar or jump to the highest input peak, highest input RMS or greatest mono loss. Seeking leaves the loop and history intact. A changed project requires a fresh analysis. Red marks samples over 0 dBFS. Purple flags more than 4 dB of lost energy when summing to mono. The mono cue ignores bars below −60 dBFS RMS.

`analyze_master` returns `timeline.bars` with absolute zero-based bars, start frames, durations and both sets of measurements. Mono loss compares the averaged channels with the original mean channel power. Complete cancellation reads 120 dB. Silent bars have no loss. Each bar uses the project tempo and meter map, including partial-song analyses.

## Monitoring and printing

Keep `enabled` true for aligned A/B. Set `bypass` for dry monitoring and `gain_match` for level comparison. The limiter protects both paths. Print with both monitor flags false.

The Studio toolbar adds five temporary listening modes. Click the active mode again for full range. The meters and Scope follow what you hear. The project file, analysis, WAV, FLAC and stems ignore these switches.

| Mode | What you hear |
| --- | --- |
| Small | Mono through 220 Hz high-pass and 7 kHz low-pass filters |
| Phone | Mono through 450 Hz high-pass and 3.5 kHz low-pass filters |
| Sides | Half the left-minus-right difference in both ears |
| Bass | Mono through a 120 Hz low-pass filter |
| Delta | Wet minus the 192-frame-aligned input with a 6 dB listening pad |

Small and Phone are bandwidth checks. Delta needs an enabled master or active suggestion. Turn on **Match** to hear changes beyond level. The reference includes matching gain and headroom padding, so limiting remains audible in the difference. Filter states run continuously and listening modes crossfade over 5 ms. The ceiling describes the master output before these checks.

`process_master(raw, cfg)` discards the 192-frame lead-in, drains the chain and keeps the original stereo frame count. A final measurement attenuates the file only if cropping its tail exposes an intersample peak above the ceiling. This finite-file correction can make the print quieter than the otherwise identical live stream.

Run `blood test synth/master_tests.blood daw/mastering.blood --release --guard` for DSP, calibration, allocation, monitoring and project export checks.
