# Math of Music — Symbolic VGM Corpus Analysis

This document summarizes aggregate symbolic music-theory statistics extracted by [scripts/corpus_analyze.py](../scripts/corpus_analyze.py) across **4,054 video-game MIDI pieces** from Ferreira & Whitehead's ISMIR 2019 **VGMIDI** academic research dataset (`lucasnfe/vgmidi`) alongside **13 Tympanic MIDI exports (416 bars)**.

> **Strictly mathematical priors, zero copied music:** Only aggregate distributions (smoothed 12×12 tonic-relative transition tables, mode shares, register spacing, interval/contour ratios, and turnaround cadences) are retained here and embedded in [corpus.blood](../corpus.blood). Raw MIDI datasets stay gitignored under `out/corpora/`.

---

## Where to use the research

- **Develop a sketch** with `out/tympanic-studio arrange-midi sketch.mid out/field.RPP --style field --fx lush`. The input can also be a REAPER project. [The arranger](../seed.blood) preserves the sketch, develops a reply, clears space for a breakdown and brings the ensemble back. It writes an editable 20-track REAPER session and companion MIDI. Choose `field`, `town`, `battle`, `boss` or `dungeon`, or leave style on auto. Battle and Boss share the tense harmonic prior and differ in rhythm and orchestration.
- **Work inside Studio** with Co-producer → Ideas. [Arrangement analysis](../daw/insights.blood) passes the sounding notes and meter boundaries to the same harmony decoder. [Bass line, Chord voicings, Melodic reply and Backing duo](../daw/parts.blood) use this context for editable A/B proposals. MCP exposes those choices through `suggest_part`.
- **Generate a native song** in **Co-producer → Generate → Game music**. Select a pitched sketch, choose Whole song or Loop and click **Field**, **Town**, **Battle**, **Boss** or **Dungeon**. The panel shows which bars will be used. Compare A and B. Choosing **Replace song** replaces the entire arrangement in one undo step and clears the quick-save path. Save the result under a new name. Reject restores the sketch.

The [Studio generator](../daw/game_music.blood) and the REAPER exporter use the same four-section score. The corpus supplies aggregate tendencies. The section form, orchestration choices and grooves are authored rules. A strong sketch may yield the same harmony in more than one style.

| Style | Native arrangement cues |
|---|---|
| Field | Whistle, nylon guitar and a full pulse |
| Town | Flute, lighter percussion and acoustic backing |
| Battle | Brass, short string attacks and a driving kit |
| Boss | Overdriven lead, organ and slap bass |
| Dungeon | Pan flute, solo cello, dark choir and sparse percussion |

Studio takes the first eight bars at most of the chosen range, in one tempo and meter. It reads written notes before live MIDI effects, clips held notes at the boundaries, and carries expression, modulation, pedal, pitch bend and channel pressure into the opening and return. The project key and half-bar chord pins steer the score. A pinned rest needs a different range. Sketches shorter than four bars are padded. The result has 16 editable tracks, four markers, chord pins, and room and echo sends.

For a self-contained project from a one- or two-track file, run `out/tympanic-studio arrange-midi sketch.mid out/field.tympanic.json --style field`. Open it with `out/tympanic-studio studio --open out/field.tympanic.json`. Each source track becomes one instrument with its channels combined at 480 PPQN. Native synthesis and effects give a different mix from REAPER. The native output needs no plug-ins, sound bank installation or running model. See [MCP](MCP.md) and [Ask](LOCAL_MODEL.md) for proposal formats.

The embedded tables use 3,850 unlabelled pieces and 197 unambiguous mood examples from 204 labelled excerpts. The labelled report counts all 204 excerpts, with seven excluded from its mood tables. A separate local phrase analysis counts all 204 mood labels. Its results are not the tables currently in `corpus.blood`.

Existing local audition files, when present, live in the ignored `out/arrange_midi_fx/previews/` folder. Compare `bell_ferry_boss.wav` and `bell_ferry_lush.wav` against the input sketch in `out/arrange_midi_demo/`. These are examples from an earlier render.

## 1. Corpus Coverage

| Dataset split | Analyzed files | Skipped | Key slices |
|---|---:|---:|---|
| VGMIDI Labelled (Valence–Arousal) | 204 | 0 | 75 Bright/Field, 59 Calm/Town, 38 Tense/Battle-Boss, 25 Melancholic/Dungeon (34 SNES, 52 PS1, 20 NES, 98 Other) |
| VGMIDI Unlabelled (Full archive) | 3,850 | 132 | 317 SNES, 328 NES, 56 PS1, 39 Genesis, 3,110 Other |
| Tympanic local exports (comparison) | 13 | 0 | 5 `ff6_pack`, 5 `ps1_pack`, 3 `ps1_v2` |

*Note:* VGMIDI consists of piano arrangements of game soundtracks, so console slices capture **harmonic, modal, rhythmic, and melodic grammar** accurately while true hardware voice-allocation studies can also be run directly on local VGMTrans `.spc`/`.psf` conversions using `--split-channels`.

---

## 2. Register, Voice Spacing & Clarity ("The 8-Channel Lesson")

| Cohort | Files | Lead rest | Median bass | Bass gap (st) | Low triads (<C4) | Voices | Pitch classes | Syncopation |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **VGMIDI Overall (unlabelled)** | 3,850 | 10.3% | 48 (C3) | **12** | **8.1%** | 21.4 | 2.73 | 17.2% |
| **SNES (unlabelled)** | 317 | 9.1% | 45 (A2) | **14** | **5.7%** | 9.05 | 2.52 | 14.9% |
| **PS1 (unlabelled)** | 56 | 6.1% | 45 (A2) | **12** | **9.1%** | 31.0 | 2.88 | 21.2% |
| **NES (unlabelled)** | 328 | 8.0% | 52 (E3) | **15** | **2.1%** | 8.33 | 2.14 | 15.1% |
| **Genesis (unlabelled)** | 39 | 8.3% | 45 (A2) | **19** | **2.8%** | 2.59 | 2.08 | 15.2% |
| **SNES (labelled)** | 34 | 11.1% | 45 (A2) | **12** | **4.2%** | 8.50 | 2.98 | 19.5% |
| **PS1 (labelled)** | 52 | 13.4% | 50 (D3) | **12** | **4.8%** | 3.90 | 2.64 | 9.4% |
| Tympanic `ff6_pack` | 5 | 31.4% | 43 (G2) | 9 | 21.2% | 9.42 | 3.34 | 16.4% |
| Tympanic `ps1_pack` | 5 | 38.4% | 40 (E2) | 12 | **31.3%** | 13.68 | 3.32 | 19.3% |
| Tympanic `ps1_v2` | 3 | 59.1% | 41 (F2) | **5** | **30.8%** | 11.14 | 3.10 | 12.2% |

### Actionable Takeaways Wired into Tympanic

1. **Keep pads & strings out of octave 3 (< C4):** Across 3,850 VGM pieces — and especially SNES (**5.7%**) and PS1 (**4.8–9.1%**) — composers keep a full **octave to major-9th (12–14 semitone)** gap above the bass and almost never stack closed-position triads below middle C (MIDI 60). Tympanic's earlier PS1 packs spent **~31%** of time in low closed triads, directly explaining the `low_mid` (`250–800 Hz`) buildup seen in spectral QA. [theory.blood](../theory.blood) now provides `Chord.pad_voicing()` + `Chord.voice_lead(..., 60, 86)` used throughout [seed.blood](../seed.blood), paired with per-patch Surge XT `a_lowcut` high-pass filters and 3-band EQ in [ps1_presets.blood](../ps1_presets.blood).
2. **Don't double inner voices unnecessarily:** `ps1_pack` averaged **+4.25 more simultaneous pitched voices** than `ff6_pack` while expressing virtually the same pitch-class count (`3.32` vs `3.34`). Leaving breathing room lets solo countermelodies (`arrange.counter_line`) cut through cleanly.
3. **Preserve melodic rests for handoffs:** Tympanic's `ps1_v2` intentionally leaves generous solo rest (`59.1%` on the selected lead) for whistle/cello call-and-response. In [seed.blood](../seed.blood), Section II & IV now answer melodic rests with a dedicated diatonic countermelody rather than pasting identical lines across tracks.

---

## 3. Modes & Harmonic Grammar by Mood and Console

### Valence–Arousal Mood Quadrants (VGMIDI Labelled)

| Mood quadrant (Tympanic `--style`) | Files | Mode distribution | Outside scale | Top bar transitions | Top half-bar transitions |
|---|---:|---|---:|---|---|
| **Bright/Field** (`--style field`) | 75 | Ionian 25%, Aeolian 17%, Mixolydian 16%, HarmonicMinor 15%, Phrygian 11%, Lydian 7% | 11.7% | `I→IV`, `IV→I`, `V→I` | `I→IV`, `V→I`, `IV→I` |
| **Calm/Town** (`--style town`) | 59 | Aeolian 22%, Ionian 20%, **Lydian 15%**, **Mixolydian 15%**, Phrygian 12%, Dorian 10% | **7.9%** | `I→IV`, `IV→I`, `V→I` | `I→IV`, `IV→I`, `V→I` |
| **Tense/Battle-Boss** (`--style battle`/`boss`) | 38 | **HarmonicMinor 21%**, **Dorian 18%**, Aeolian 18%, **Phrygian 16%**, **PhrygianDominant 13%** (Ionian 3%) | **16.7%** | `I→IV`, **`I→bVI`**, `IV→I` | `I→IV`, `IV→I`, **`bVI→I`** |
| **Melancholic/Dungeon** (`--style dungeon`) | 25 | **Aeolian 40%**, PhrygianDominant 12%, Dorian 12%, Mixolydian 8%, Phrygian 8% | 12.6% | **`I→bVI`**, `IV→I`, **`bVI→I`** | **`I→bVII`**, **`bVII→I`**, `I→bVI` |

### Platform Profiles (VGMIDI Unlabelled — 3,850 Pieces)

| Platform | Files | Mode distribution | Outside scale | Top bar transitions |
|---|---:|---|---:|---|
| **SNES** | 317 | Ionian 21%, Aeolian 17%, Mixolydian 16%, **Dorian 14%**, Phrygian 11%, Lydian 7%, HarmonicMinor 6%, PhrygianDominant 5% | 10.8% | `I→IV` (888), `IV→I` (794), `V→I` (702) |
| **PS1** | 56 | **Aeolian 39%**, **Dorian 14%**, Ionian 12%, Mixolydian 12%, Phrygian 9%, Lydian 7% | 8.8% | `I→IV` (195), `IV→I` (152), `V→I` (112) |
| **NES** | 328 | Aeolian 21%, Ionian 19%, Mixolydian 17%, Phrygian 12%, HarmonicMinor 11%, Dorian 10% | 10.7% | `I→IV` (853), `V→I` (752), `IV→I` (742) |
| **Genesis** | 39 | Aeolian 28%, Ionian 23%, Dorian 13%, Mixolydian 13%, Phrygian 10% | 7.1% | `V→I` (105), **`bVII→I` (97)**, `I→V` (90) |

Notice that across **317 SNES pieces, 62% fit a mode other than plain Ionian/Aeolian**, and in **Tense/Battle-Boss music Ionian drops to 3%** while Harmonic Minor, Dorian, Phrygian, and `I ↔ bVI` motion dominate. That directly motivated upgrading [seed.blood](../seed.blood) from 2-mode greedy scoring to a **9-mode detector + Viterbi chord decoder** driven by the exact smoothed transition priors in [corpus.blood](../corpus.blood).

---

## 4. Blood Integration Contract (`corpus.blood`)

Each cohort emits separate `bar` and `half_bar` 12×12 tonic-relative transition tables (`row = prev_root_rel`, `col = next_root_rel`, flattened as `12 * prev + next`):

```text
P[i, j]         = (counts[i, j] + 1) / (sum(counts[i, :]) + 12)
log_prior[i, j] = round_to_even(100 * ln(P[i, j]))
```

- Use `half_bar = false` across barlines and `half_bar = true` for within-bar harmonic splits so harmonic rhythm isn't double-counted.
- `corpus.blood` embeds the 3,850-piece overall baseline (for `.Auto`) plus all four Valence–Arousal mood tables (`.Field`, `.Town`, `.Battle`/`.Boss`, `.Dungeon`) and their empirical 9-mode priors.

---

## 5. Reproducing or Analyzing Your Own SNES/PS1 Corpus

Point `scripts/corpus_analyze.py` at any local folder of `.mid` files (for example, VGMIDI or hardware-exact SNES `.spc` / PS1 `.psf` conversions from VGMTrans):

```sh
# Analyze VGMIDI emotion-labelled pieces alongside Tympanic's packs
scripts/corpus_analyze.py out/corpora/vgmidi/labelled/midi \
  --vgmidi-csv out/corpora/vgmidi/vgmidi_labelled.csv --project-labels \
  --compare-dir ff6_pack=out/ff6_pack --compare-dir ps1_pack=out/ps1_pack \
  --compare-dir ps1_v2=out/ps1_v2 \
  --meter-map 02_boss_iron_pendulum_7_8_bb_phrygian.mid=0:7/8,26880:4/4,42240:7/8 \
  --out out/corpora/math_of_music.json --report out/corpora/vgmidi_full_report.md

# Analyze VGMTrans hardware rips (consolidating split driver channels)
scripts/corpus_analyze.py /path/to/snes_vgmtrans_midis --split-channels \
  --out out/corpora/snes_rips.json --report out/corpora/snes_rips.md

# Run analyzer unit tests
python3 -B -m unittest discover -s scripts -p 'test_corpus_*.py' -v
```

### Citation

Ferreira, L. N. and Whitehead, J. (2019). *Learning to Generate Music with Sentiment*. Proceedings of the 20th International Society for Music Information Retrieval Conference (ISMIR 2019).
