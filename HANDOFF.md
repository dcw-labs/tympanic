# Tympanic — Architecture, Engineering Notes & Composition Rules

**Purpose:** A human-directed, AI-enhanced **native GPU DAW (`Tympanic Studio`), pure-Blood 3-synth suite (`TympWT`, `TympFM` + DX7, `TympVA`), stdio MCP AI co-producer, MIDI composition engine, and REAPER 7 session forge** built in [Blood](https://github.com/anomalyco/blood) (`0.0.28`).

**Core Philosophy:** **Authentic, editable MIDI, zero-alloc pure-Blood DSP, and inspectable synth patches—never black-box AI audio.** Human composers and AI agents edit the exact same live multi-track DAW model with full undo/redo, JSON synth patches, and deterministic `.mid` / `.wav` / `.RPP` outputs.

---

## 1. Environment & Blood Toolchain (`0.0.28`)

- **Package:** `tympanic 0.1.0` (`package.blood`, entry `tympanic.main`, deps: `audio`, `flac`, `ui`, `mcp`, `mcp.stdio`).
- **Native GPU build:** `wgpu-native` (`v29.0.1.1`) installed in `/usr/local/{include/webgpu,lib}` (`libwgpu_native.so` via `ldconfig`); plain `blood build --release -o out/tympanic-studio` links Vulkan natively. `native/live_audio.c` includes a constructor that defaults `WGPU_BACKEND=vulkan` when unset so Mesa EGL probe warnings stay silent.
- **Verification gate:** `blood check && blood lint && blood test` (0 lint findings required; Clang 21 + LLD 21 installed).
- **Skill / offline docs:** `$HOME/.blood/toolchains/v0.0.28/share/skill/SKILL.md`, `blood guide`, `blood map --sig`.

---

## 2. Core Modules

| Module | Responsibility |
|---|---|
| `synth/` (`wavetable`, `mod`, `wt_synth`, `fm_synth`, `va_synth`, `fx`, `meter`, `preset`) | Zero-alloc (`@budget(max_heap_allocs: 0)`) pure-Blood 3-synth engine (`TympWT` 8.5× RT, `TympFM` + DX7 `.syx` 16.6× RT, `TympVA` 7.5× RT), studio FX rack (Crunch, Hyper, 3-band OTT, Phaser, 8-band Visual EQ, Echo, FDN Reverb, Glue), and BS.1770 LUFS / 6-band spectral / 64-bin FFT metering. |
| `daw/instrument.blood` | Unified `DawInstrument` polymorphic wrapper (single-slot `Vec` fields for zero-copy `&mut` dispatch) uniting `TympWT`, `TympFM`, `TympVA`, and all 64 forged SNES/PS1 JRPG DX7 `.syx` voices with contextual knobs, waveform scopes, live EQ band editing, and JSON hot-swap. |
| `daw/session.blood` | Multi-track `DawSession` (1–64 bars, independent loop brace, scale folding, live drums, clip edit/undo/redo, live audition, MIDI export). |
| `daw/ui.blood` | Native GPU `Tympanic Studio` UI (`pkg/ui` + `pkg/ui/app`): Ableton-12 Piano Roll with local `DragEvent` coordinate normalization, Linux `MOD_PRIMARY` (`cmd: true`) shortcuts, H/V zoom & overview pan, left/right note resize, labeled keys, 3-synth + 64-DX7 rack switcher, interactive draggable 8-band Visual EQ, and offscreen PNG screenshot capture. |
| `daw/mcp_server.blood` | Pure-Blood `pkg/mcp` + `pkg/mcp/stdio` AI Co-Producer server (`tympanic mcp`) exposing 14 typed tools with atomic validation, single-step batch undo, 3-synth JSON patch editing, `-14 LUFS` WAV preview QA, and `tympanic.studio.v1` session save/load. |
| `daw/audio_out.blood`, `native/live_audio.c` | C11 `dlopen("libpulse-simple.so.0")` + `pthread` lock-free SPSC stereo ring buffer for low-latency PipeWire/PulseAudio playback (graceful headless fallback). |
| `midi.blood` | SMF Type 0/1 reader and Type 1 writer. Keeps per-event channels, CCs, pitch bends, aftertouch, end silence and key metadata. Flags tempo and meter changes on import. |
| `theory.blood` | Shared `Chord` (`maj/min/maj7/min7/dom7/sus2/sus4/m7b5/dim7/aug/6`), chord symbol parser/formatter, register-clean `pad_voicing` (`>= C4`), `voice_lead`, 9 modal scales and octave placement. |
| `corpus.blood` | Empirical VGMIDI harmonic transition & modal priors (bar + half-bar smoothed log-priors across 3,850 overall + 4 Valence–Arousal mood quadrants; see `docs/MATH_OF_MUSIC.md`). |
| `arrange.blood` | Editable MIDI `Part`, meter-aware `bar_split`, deterministic `humanize`, `counter_line`, sequential notes/rests, call-and-response, guitar/arpeggio patterns, 10 PS1 drum grooves (incl. `Waltz3`, `Odd5`) and paired CC11/CC1 curves. |
| `fx.blood` | Standard MIDI FX CC helpers (`CC10/91/93/94/74`), `--fx` wetness profiles (`Dry`/`Subtle`/`Lush`/`Dreamy`), `analyze_sketch_fx` (reads sketch CC91/CC94), and BPM/meter-locked stereo ping-pong echo math (`stereo_echo_times`). |
| `seed.blood` | `tympanic.seed.arrange_with` / `arrange`: 9-mode key detection, Viterbi chord decoding with VGMIDI priors, 5 distinct styles (`field`/`town`/`battle`/`boss`/`dungeon`), `--fx`/`--key`/`--chords` overrides, 4-bus studio FX + companion `.mid` FX CCs, and register-clean four-section arrangement. |
| `ps1_session.blood` | Env-configurable (`TYMPANIC_SURGE_PS1_DIR`, `TYMPANIC_DEXED_PS1_SYX`) PS1 preset palette, track builder, 4-bus studio returns (`room_bus`, `hall_bus_eq`, `plate_bus`, `echo_bus`) and `master_chain_studio` (LSP Clarity EQ + `master_me`). |
| `scripts/corpus_analyze.py` | Symbolic "Math of Music" & MIDI FX telemetry analyzer (pure Python + NumPy) extracting mode shares, transition matrices, bass gap / low-triad rate, melodic contour/rests, loop seams, syncopation, and `CC91/93/94/74/71/10/7/11` statistics. |
| `scripts/spc_fx_analyze.py` | SNES `.spc` S-DSP 128-byte register + 8-tap FIR FFT frequency-response analyzer and DAW echo/EQ translator (documented in `docs/FX_AND_MIXING_MATH.md`). |
| `scripts/render_rpp_clap.py` | Python CLI + FFmpeg meter + NumPy 6-band spectral QA. Supports Flatpak and `--native` CLAPs, chained instrument/return FX, Dragonfly Plate, LSP EQ & Art/Slap Delay, Surge XT FX, CLAP 1.2 BPM transport (event ID `9`), `--solo`, `--stems`, `--dry`, `--spectral`, `--json`, `MUTESOLO`, stepped `<TEMPOENVEX>`, `CHOWTapeModel`, and pitch bend/aftertouch. |
| `reaper.blood` | REAPER 7 `.RPP` serializer (`<SOURCE MIDI>`, `VELLANE`, `MARKER`, `AUXRECV`, `<TEMPOENVEX>`, pitch bend/aftertouch), two-way `.RPP` MIDI extractor (`decode_rpp_midi` / `read_rpp_as_midi`), and verified base64 CLAP `<STATE>` builders (Surge XT, Dexed, Dragonfly Room/Hall/Plate, LSP Para EQ x8 & Art Delay Stereo, `master_me`, `CHOWTapeModel`). |
| `presets.blood` | Reusable Surge XT `.fxp` XML cloner (`reset_surge_osc` + `SurgeEq3`/`SurgeChorus` FX slots) + 4,104-byte Yamaha DX7 `.syx` cartridge encoder + 48-patch SNES/Uematsu JRPG bank. |
| `ps1_presets.blood` | 48-patch PS1 Mitsuda × Uematsu toolkit with per-patch Surge `a_lowcut` high-pass, 3-band EQ, silky strings/pad chorus, smoothed solo fiddle, and balanced snare/shaker presence. |
| `ff6_pack.blood` | 5 SNES-era 10-track pure-MIDI `.RPP` + `.mid` sessions. |
| `ps1_pack.blood` | 5 PS1-era 16-track pure-MIDI `.RPP` + `.mid` sessions (dual Dragonfly Room/Hall + active `master_me`). |
| `ps1_v2.blood` | 3 anti-cliché modal & odd/mixed-meter PS1 showcase pieces (`6/8` Eb Lydian, `7/8->4/4->7/8` Bb Phrygian, E Mixolydian Airship). |
| `sfz_loader.blood`, `studio.blood`, `orchestra.blood` | Optional CC0 SFZ multisampler + studio DSP + VSCO-2 CE symphony renderer with LUFS mastering and Silent Critic QA. |

Both PS1 packs pass absolute start ticks to the shared patterns at 480 PPQN. The packs own the chord charts, orchestration, meter changes and send levels. `arrange.expression_curve` places its final target at the specified tick. The five original projects reach it at the start of zero-based bar 28 and hold for four bars. V2 spans each project's total ticks, including the meter changes in Iron Pendulum.

---

## 3. Verified CLAP & Preset Engineering Invariants

1. **REAPER 7 `<CLAP>` State Format:**
   - `<CLAP "CLAPi: Surge XT (Surge Synth Team)" org.surge-synth-team.surge-xt ""`
   - Followed by `CFG 0 0 0 ""` and `<STATE` with RFC-4648 base64 wrapped at **96 raw bytes (128 chars) per line**.
2. **Surge XT Oscillator Resets (`reset_surge_osc`):**
   - Always clone Surge XT's factory `Init Saw.fxp` (`$SURGE_XT_INIT_SAW` or standard install paths) and replace the full `<a_oscN_type>..<a_oscN_param6>` block whenever changing oscillator types (`Sine=1`, `FM2=6`, `Modern=8`), or stale `Classic` defaults will cause whining pulse widths or FM feedback artifacts.
3. **DPF & LSP CLAP States (`Dragonfly Room/Hall/Plate`, `LSP Para EQ x8`, `LSP Art Delay Stereo`, `master_me`):**
   - **DPF:** NUL-delimited ASCII key/value tables terminated by `\xFE\x00`. Always set `dry_level=0` on reverb send buses (`early_level` is the wet control on `Dragonfly Plate`) so return tracks never double dry audio.
   - **LSP binary v2:** `"LSP "` + `u32_le(2)` + `[u8 key_len][ascii key]['f'][f32_le raw_value]` records. In `para_equalizer_x8_stereo`, band gain `g_N` is linear gain (`10^(dB/20)`). In `art_delay_stereo`, set `dry_on=0`, `wet_on=1`, `drywet=100`, `trefK=0` + explicit BPM-computed `daddK`/`fbaddK` seconds, and `fbsK/fbbK/fbmK/fbpK/fbtK=1.0`; LSP 1.2.35 initializes delay memory asynchronously so `_clap_host.py` runs one silent preroll block + 100 ms wait before audio.
   - **CLAP 1.2 Transport:** Event type ID is `9` (104-byte `clap_event_transport_t`), not `12` (MIDI 2).
   - **`master_me` headroom:** `master_me` limits sample peaks; with Master Clarity EQ active, `ps1_v2` uses `brickwall_ceiling=-1.8` dBFS and `seed.blood` uses `-2.0` dBFS to hold true peak cleanly under −1.0 dBTP at −14 LUFS-I. Check full renders after mix changes.
4. **Always Ear-Audit:**
   - Render new patches and `.RPP` sessions through the actual CLAP plugins (`Surge XT.clap`, `Dexed.clap`, `DragonflyRoomReverb.clap`, `DragonflyHallReverb.clap`, `master_me.clap`) and verify both ITU-R BS.1770 LUFS/True Peak and musical balance by ear before shipping.

---

## 4. Musical Composition Discipline (Anti-Cliché Rules)

To avoid generic LLM "composer gravity well" templates across projects:
- **Silence and rests are as powerful as melody:** Leave genuine melodic rests, call-and-response gaps between distinct instruments, and full-band sparse drops (letting 12 of 16 tracks go completely silent so entrances actually hit).
- **Ban harmonic autopilot:** Avoid reaching by default for Pachelbel (`I-V/7-vi-iii-IV-I/3-ii-V`) or Andalusian (`i-bVII-bVI-V7`) loops. Use explicit `Chord { bass, root, third, fifth, sev }` tables to get slash chords, suspensions, modal shifts (Lydian `#4`, Dorian natural 6, Mixolydian `b7`, Phrygian `b2`), and chromatic mediants right on the first try.
- **Vary keys and meters deliberately:** Leave `C/D/E/G/A` `4/4` comfort zones—use remote flat/sharp keys (`Eb`, `Bb`, `F#`, `Db`), compound meters (`6/8`, `3/4`), and odd/mixed meters (`7/8 -> 4/4`, `5/4`) with REAPER `<TEMPOENVEX>`.
- **Develop real motifs:** Build melodies around distinct interval cells, pickups, and syncopations rather than continuous stepwise scale climbs.

---

## 5. Arrange, listen and verify

```bash
blood run -- arrange-midi sketch.mid out/sketch.RPP [--style field|town|battle|boss|dungeon] [--fx dry|subtle|lush|dreamy] [--key "D Dorian"] [--chords "Dm|G|Am|Dsus4"]
blood run -- rpp-to-midi out/sketch.RPP out/sketch_edited.mid
scripts/render_rpp_clap.py out/sketch.RPP --spectral --check
python3 -B -m unittest discover -s scripts -v
```

Use `forge-ps1` to install the bank before arranging. Export one or two pitched tracks (`.mid` or `.RPP`) with their CCs, pitch bends, and aftertouch at one tempo and meter. Short takes are padded to four bars; the eight-bar limit includes end-of-track silence. The input and reprise preserve note timing, velocity, channel, controllers, pitch bends, and aftertouch at native PPQN, releasing any held sustain pedal and recentering pitch bend at section boundaries.

Harmony is decoded across all 9 modes using a Viterbi trellis over duration-weighted pitch classes, lowest sounding notes, and VGMIDI corpus transition priors (`corpus.blood`), splitting bars on meter-aware beat boundaries (`bar_split`). Pads and strings are voice-led above C4 (`>= MIDI 60`) to avoid low-mid mud. Companion `.mid` files are written beside the `.RPP`, and the detected key and bar-by-bar chord chart print to stdout.

The preview CLI accepts a file or directory, supports Flatpak or `--native` CLAP plugins (including `CHOWTapeModel`), `--solo`, `--stems`, `--dry`, `MUTESOLO`, channel pitch bend/aftertouch, and stepped tempo maps (`<TEMPOENVEX>`). `--spectral` prints six-band balance, crest factor, and stereo correlation; `--check` exits 1 outside −14 ±1 LUFS-I or above −1 dBTP, keeping the unnormalized render. An execution error exits 2.
