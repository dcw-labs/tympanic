# FX and mixing math for Tympanic

Use the MIDI scan to ask which mix instructions a file actually sends. Use the SPC scan to inspect the console's echo registers at one instant. To hear the result of a Tympanic mix, render its REAPER session with the instruments and returns enabled. Each measurement answers a different question.

## Reproduce the measurements

Run from the repository root with Python 3 and NumPy. Both analyzers read local inputs. Output directories are created as needed. The MIDI paths below refer to the locally extracted [VGMIDI](https://github.com/lucasnfe/vgmidi) splits used in [Math of Music](MATH_OF_MUSIC.md).

```sh
python3 -B scripts/corpus_analyze.py out/ps1_v2 \
  --meter-map '02_boss_iron_pendulum_7_8_bb_phrygian.mid=0:7/8,26880:4/4,42240:7/8' \
  --out out/fx/ps1.json --report out/fx/ps1.md

python3 -B scripts/corpus_analyze.py out/corpora/vgmidi/labelled/midi \
  --vgmidi-csv out/corpora/vgmidi/vgmidi_labelled.csv --project-labels \
  --compare-dir phrases=out/corpora/vgmidi_extracted/phrases \
  --compare-dir unlabelled=out/corpora/vgmidi_extracted/unlabelled \
  --out out/fx/vgmidi.json --report out/fx/vgmidi.md

# Substitute a local snapshot or directory. BPM is the quarter-note pulse.
python3 -B scripts/spc_fx_analyze.py /path/to/song.spc --bpm 125 \
  --out out/fx/song.json --report out/fx/song.md
python3 -B scripts/spc_fx_analyze.py /path/to/collection --bpm 120 \
  --out out/fx/spc.json --report out/fx/spc.md
```

The meter override restores the mixed meter of Iron Pendulum in exports containing only the initial signature. For converted sequences, `--split-channels` changes melodic grouping. FX always follows MIDI ports and channels. The SPC CLI scans subdirectories case-insensitively for `.spc`, records unreadable or malformed files under `skipped` and exits with an error if no snapshot is usable. Its default 120 BPM is an assumption. A directory run uses one BPM for all files.

## What the MIDI actually contains

Local scans counted files with at least one explicit write, including zero. Each row has its own denominator. The excerpts can overlap the full arrangements.

| Local input | Usable | Skipped | CC91 | CC93 | CC94 | CC10 | CC7 | CC11 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Labelled full arrangements | 204 | 0 | 22 | 3 | 0 | 157 | 166 | 1 |
| Extracted labelled phrases | 204 | 132 | 0 | 0 | 0 | 0 | 0 | 0 |
| Extracted unlabelled arrangements | 3,850 | 132 | 31 | 17 | 0 | 3,768 | 3,846 | 0 |
| PS1 v2 companion files at scan time | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 3 |

CC71 and CC74 were absent throughout. The 204 phrase files contained none of the eight controllers. In the full labelled arrangements, only one of the 22 CC91 adopters varied the send over time. Two of the three CC93 adopters wrote only zero. No CC91 or CC93 adopter in the unlabelled split automated that send. The typical pan among files with CC10 was one position at center. All three PS1 v2 files automated CC11, with a median within-channel range of 30 and 7.125 changes per bar across channels.

A piano reduction can convey dynamics through velocity and pedal alone. A short excerpt may omit the initialization events that occur before it. The scans establish what survived in these files, without establishing how the source game was mixed. In a multi-part GM/GS/XG sequence the instrument, pan, level and send for each part often need separate initialization. [VGMTrans's MIDI writer](https://github.com/vgmtrans/vgmtrans/blob/master/src/main/conversion/MidiFile.cpp) can also express sequence events such as pan, expression and reverb. Coverage depends on the game driver and converter. A MIDI export cannot identify an arbitrary eight-tap echo kernel. No multi-track rip population was measured here.

### Reading the JSON

[corpus_analyze.py](../scripts/corpus_analyze.py) keeps the original schema and adds `fx` to pieces and cohorts. A piece includes only observed keys such as `cc11`. Each cohort includes all eight keys.

- `files` counts adopters. `adoption_rate` divides that count by usable files. `dynamic_rate` divides files with any actual value change by adopters. Rates are fractions in JSON and percentages in Markdown. Undefined statistics are `null`.
- `median_value` is the median of writes in one file, then the median of those file medians among adopters. Each file gets one vote. A written zero and an absent controller have different meanings.
- For each controller, merge events by port and channel across tracks, including drum channels. The final write at a tick sets that lane's state. Initial values and repeated states do not count as changes. `dynamic_range` is the largest within-lane maximum minus minimum. Two instruments held at different static levels have zero dynamic range.
- `events_per_bar` counts all writes. `changes_per_bar` counts only state changes, summed across lanes. Both use the same bar count as the harmony analysis, including meter overrides and the existing exclusion of a trailing partial release bar. Cohort fields use the prefix `median_`.
- CC10 spread is `mean_abs_deviation = sum(abs(value - 64)) / writes` and `distinct_positions` counts unique values. Static hard left and hard right give 63.5 and two positions. This is event-weighted controller spread. Audio width also depends on patch stereo content, gain, duration and phase.

### MIDI and REAPER routing

Use the [MIDI Association controller definitions](https://midi.org/midi-1-0-control-change-messages) as the wire contract. Verify the receiving synth's implementation before assigning an effect.

| CC | Typical role | Translation in a mix |
|---|---|---|
| 91 | Effects 1 depth, commonly reverb | Set the part's room or hall send. A single value cannot encode two independent returns. |
| 93 | Effects 3 depth, commonly chorus | Set chorus depth on the receiving patch if supported. |
| 94 | Effects 4 depth | Some devices use delay, others variation. [Yamaha's MIDI data format](https://data.yamaha.com/download/files/2092393#page=142) specifies variation send in system mode. |
| 74 | Sound controller 5, brightness | Map to filter cutoff if the patch supports it. No universal Hz conversion applies. |
| 71 | Sound controller 2, timbre | Often resonance. Verify neutral position and range on the instrument. |
| 10 | Pan | 0 left, 64 center, 127 right. For normalized pan use `(v-64)/64` left of center and `(v-64)/63` on the right. |
| 7 | Channel volume | Set the initial part balance. Keep fader gain independent of performance gestures. |
| 11 | Expression | Shape phrases relative to that balance. A useful linear model is `(CC7/127) × (CC11/127)`, though synth curves vary. |

[Tympanic's SMF writer](../midi.blood) serializes a `MidiCc` as channel status `0xB0 | channel` plus controller and value. [The REAPER serializer](../reaper.blood) emits corresponding inline MIDI events on the track channel, or the original event channels with `preserve_channels`. [Expression curves](../arrange.blood) pair CC11 with CC1 for patches using the modulation wheel. The PS1 companion export assigns channels to parts. Parts sharing a port/channel share controller state in a GM player.

In an RPP, `VOLPAN` controls the audio track and `AUXRECV` on a return carries the send level. [PS1 sessions](../ps1_session.blood) use explicit sends to Dragonfly Room and Hall. A CC event by itself cannot create a CLAP return. Choose one owner for each gain or pan move to avoid applying it twice. Extracting inline MIDI from a session cannot recover the plug-in state or the audio routing.

## SNES echo from an SPC snapshot

[spc_fx_analyze.py](../scripts/spc_fx_analyze.py) reads the [v0.30 SPC layout](https://github.com/bazz1tv/snestracker/blob/master/doc/SPC_FILE_FORMAT/SPCFormat.txt). The minimum size is 66,048 bytes. Song and game are the 32-byte ID666 fields at `0x2E` and `0x4E` when the tag flag at `0x23` is `0x1A`. The 128-byte S-DSP table starts at `0x10100`. A snapshot captures one register state. It cannot reveal later driver changes or determine tempo.

| [S-DSP registers](https://snes.nesdev.org/wiki/S-DSP_registers) | Interpretation |
|---|---|
| MVOL L/R at $0C/$1C and EVOL L/R at $2C/$3C | Signed 8-bit dry and echo gains. Per side, `r = abs(EVOL) / abs(MVOL)`. Zero dry gain makes that ratio undefined. |
| EDL at $7D | `d = EDL & 15`. At 32,000 Hz the nominal delay is `512d` samples or `16d` ms, up to 240 ms. At zero the hardware still revisits one stereo frame. Zero alone does not bypass echo. |
| EFB at $0D | Signed feedback `g = EFB/128`. Values run from −100% to +99.21875%. A negative sign reverses polarity on each feedback pass. |
| EON at $4D | Bit `i` enables the send for voice `i`, numbered 0–7. Popcount measures routing, including voices currently silent. |
| FLG at $6C | Bit 5 inhibits echo writes. Old buffer contents can still be read. Bit 6 mutes the output. |
| FIR0…7 at $0F through $7F, stride $10 | Eight signed bytes divided by 128. Both sides use the same filter. |

### Transfer function and cutoff

For register values `c[k]`, form `h[k] = c[k]/128`. With taps ordered by sample age, the ideal linear response at frequency `f` is

```text
H(f) = Σ(k=0…7) h[k] exp(−j 2π f k / 32000)
gain_dB(f) = 20 log10 |H(f)|
H(0) = Σ h[k]
```

The analyzer uses register order. Reversing all taps changes phase but preserves magnitude for real coefficients. For sample-accurate phase use the actual history order and integer arithmetic, as in the [Snes9x DSP implementation](https://github.com/snes9xgit/snes9x/blob/master/apu/bapu/dsp/SPC_DSP.cpp). Zero-padding to 32,000 samples gives 1 Hz FFT spacing. The six reported bins are DC, 250, 1,000, 3,000, 6,000 and 10,000 Hz. A spectral zero has gain −∞ dB and appears as JSON `null`.

The shape estimate uses the peak magnitude times `10^(−3/20)`. If DC passes and Nyquist fails, follow the DC lobe to its first downward crossing. Reverse that logic for high-pass. If both fail, measure the edges of the strongest band. If both pass with an interior dip below threshold, report the deepest notch. Crossings use linear interpolation between adjacent magnitudes. A constant response is flat, a shallow ripple is broad and all-zero taps are silent. These labels summarize multi-lobed filters imperfectly.

Let `D = z^(−N)` be the delay, `X` the sum of enabled voices and `Y` the filtered signal before EVOL. The linear approximation gives `Y = HD(X + gY)`, so `Y/X = HD / (1 − gHD)`. Each repeat passes through the FIR again. At frequencies where `0 < |gH| < 1`, a useful decay estimate is `T60 ≈ delay_seconds × (−3 / log10 |gH|)`. With 96 ms and half gain at DC that gives about 0.96 s. Saturation, rounding and buffer timing limit this model.

### Translating the snapshot to a wet return

Start with a fully wet delay and filtering inside the feedback loop. The suggested send is `20 log10(hypot(EVOL_L, EVOL_R) / hypot(MVOL_L, MVOL_R))`. It measures register balance before filtering, source selection and repeats. It can exceed 0 dB. Reduce the return while auditioning. No dry reference produces a null dB suggestion. The analyzer recommends bypass for no sends, zero return, zero FIR, mute or disabled writes. Those are checks for new input, so an old tail can still be present.

The profile preserves signed hardware feedback. For a DAW starting point it limits the magnitude to `95% / max(1, peak |H|)` to leave feedback headroom. A missing LP, HP or notch frequency means leave that filter out. Matching one cutoff will not duplicate a custom FIR. Check the wet path in mono before committing the mix.

| Sound | Example and consequence |
|---|---|
| Warm hall-like echo | Eight taps of 16 give unity DC, about −10.33 dB at 3 kHz and a 1.78 kHz cutoff. EDL 6 and EFB 64 yield 96 ms and 50% feedback. EVOL 25 against MVOL 100 gives −12.04 dB. |
| Dotted repeat or slap | At 125 BPM a dotted sixteenth lasts 180 ms. EDL 11 gives 176 ms, 4 ms early. For a single slap, try EDL 5 (80 ms) with little feedback. |
| Wide echo or chorus-like color | Opposite EVOL signs satisfy `EVOL_L × EVOL_R < 0`. Invert one wet channel only. Identical wet signals then cancel in mono. A short delay can color the stereo image, while a moving chorus needs additional modulation. |
| Bright shimmer | Taps `[64, −64, 0, 0, 0, 0, 0, 0]` cancel DC and rise toward Nyquist. The −3 dB high-pass edge is about 8.01 kHz. |

## PS1 SPU and four studio returns

The [PS1 SPU reverb circuit](https://psx-spx.consoledev.net/soundprocessingunitspu/#spu-reverb-formula) takes selected voices into one shared stereo processor. It runs at 22,050 Hz per side, with same-side and cross-channel reflections, four weighted comb reads and two all-pass stages. A delay of `n` processing samples is `1000n / 22050` ms. The [ten familiar preset choices](https://docs.rs/libakao/latest/libakao/reverb/enum.ReverbPreset.html) include Off, Room, Studio A, Studio B, Studio C, Hall, Space, Echo, Delay and Pipe. They are parameter sets for the same hardware. Off removes the effect, the studio sizes vary reflection density and the longer spaces emphasize the tail.

For a modern session, these four independent returns are starting points. Room and Hall correspond to the established PS1 buses. Plate and filtered stereo echo are creative options. The suggested values below are mix decisions, independent of the measured MIDI and hardware settings.

| Return | Source and intent | Starting settings | Send × return |
|---|---|---|---|
| Room | Percussion and short strings, shared early reflections | 0.55 s, 8 ms predelay | 0.24 × 0.50 = −18.4 dB |
| Hall | Choir and long strings, depth behind the lead | 2.1 s, 28 ms predelay | 0.44 × 0.52 = −12.8 dB |
| Plate | Snare and solo accents, dense short tail | 1.2 s, 15 ms predelay | 0.20 × 0.50 = −20.0 dB |
| Filtered stereo echo | Sparse melodic answers, rhythmic repeats | Eighth L, dotted eighth R, 25% feedback, HP 250 Hz, LP 4 kHz | 0.16 × 0.50 = −21.9 dB |

Set `dry_level=0` on parallel reverb returns and leave the direct track audible. For post-fader sends the nominal path gain relative to the direct signal is `20 log10(send × return)`, before plug-in gain and pan law. The four paths add as waveforms. Measure the full mix instead of adding their dB readings. The [Abbey Road EQ technique](https://www.waves.com/ways-to-enhance-reverb-and-delay-with-compression-and-eq) starts with a high-pass near 600 Hz and a low-pass near 10 kHz **before** the reverb. Lower the high-pass if a sparse part loses body. Keep the kick and low bass mostly direct.

For a quarter-note tempo, `delay_ms = 60000 / BPM × {0.5, 0.75, 1.0}` gives eighth, dotted eighth and quarter respectively. At 120 BPM these are 250, 375 and 500 ms. All exceed the SNES 240 ms maximum. For an SPC match, use the exact register delay and inspect `quarter_notes`, `nearest` and `error_ms` before rounding to a grid. A DAW can follow longer subdivisions directly. Check both the loudest passage and the final tail against the project's −14 LUFS-I and −1 dBTP targets.
