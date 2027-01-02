# Tympanic — Architecture, Engineering Notes & Composition Rules

The [RC1 release checklist](docs/RC1.md) covers packaging and hardware acceptance. The Arrange dock and full roll share draw_timeline, pitch_window and note gestures. Voice focus calls device_card on the live track. Keep layout preferences out of session history. Track ink uses color_rgb, and model knobs use apply_control on the proposal worker. Check normalized voice round trips before changing knob ranges.

[Tympanic Studio](docs/STUDIO.md) is a native MIDI workstation built with Blood 0.0.28. Its instruments use wavetable, FM including DX7, virtual analog, modal and drum synthesis. The [assistant](docs/MCP.md), [local model](docs/LOCAL_MODEL.md) and desktop edit the same session. The package also includes the MIDI composition and REAPER 7 session tools below.

Preserve editable MIDI and human review. Keep model calls, project copies, file operations and heap allocation outside the audio pump. A suggested edit stays separate until approved. Committed notes, curves, patches and the master chain belong in the Studio project.

---

## 1. Environment & Blood Toolchain (`0.0.28`)

- **Package:** `tympanic 0.1.0` (`package.blood`, entry `tympanic.main`, deps: `audio`, `flac`, `ui`, `mcp`, `mcp.stdio`, `jsonrpc`).
- **Native GPU build:** `wgpu-native` (`v29.0.1.1`) installed in `/usr/local/{include/webgpu,lib}` (`libwgpu_native.so` via `ldconfig`); plain `blood build --release -o out/tympanic-studio` links Vulkan natively. `native/live_audio.c` includes a constructor that defaults `WGPU_BACKEND=vulkan` when unset so Mesa EGL probe warnings stay silent.
- **[Verification](docs/VERIFY.md)** requires `blood check && blood lint && BLOOD_TEST_TIMEOUT_MS=120000 blood test` with zero lint findings. Also run the release, audio and live checks when changing DSP, editor behavior or MCP.
- **Skill / offline docs:** `$HOME/.blood/toolchains/v0.0.28/share/skill/SKILL.md`, `blood guide`, `blood map --sig`.

---

## 2. Core Modules

| Module | Responsibility |
|---|---|
| `synth/` | Voice engines, modulation, device effects, [23 inserts](docs/INSERTS.md), [master DSP](docs/MASTER_DSP.md) and meters. Preserve zero-heap budgets across every render path. |
| `daw/instrument.blood`, `device.blood`, `library.blood`, `user_sounds.blood` | Engine dispatch, patch editing, 135 stable factory indices, favorites and private user bank. Keep the preset identity and raw knob snapshot separate. |
| `daw/session.blood`, `conductor.blood`, `playback.blood`, `mixer.blood` | 16 strips, 64 bars, 480 PPQN and 48 kHz. Split 256-frame blocks at tempo, loop and clip boundaries. Preserve master history on loop wraps. Explicit seek resets limiter and monitor together. |
| `daw/project.blood`, `history.blood`, `recovery.blood` | Validated `tympanic.studio.v1` snapshots, grouped undo/redo, file conflict checks and private crash recovery. Revision and next note ID stay monotonic across undo. |
| `daw/ui.blood`, `studio_style.blood`, `workspace.blood`, `finder.blood` | Native views, [shared controls](docs/VERIFY.md#studio-control-styles), shortcuts and search. Use `ui.Window` and `ui.Session` to retain the OS key-repeat flag through focus routing. Normalize window-relative drag coordinates once. Pointer input is already local. Test presented hit boxes at 1024×720 and 1320×820. |
| `daw/note_tools.blood`, `note_inspector.blood` | [Piano Roll Transform and Generate](docs/MIDI_FX.md#piano-roll-tools) share a validated edit with MCP and Ask. Preserve selection IDs and exact brace ticks. Only explicit native previews switch to B automatically. |
| `daw/automation.blood`, `automation_shapes.blood`, `touch.blood`, `recording.blood` | [Up to 52 targets](docs/AUTOMATION.md), region splices, Touch and Latch, note and CC takes. Apply transient controls without modifying stored patches. |
| `daw/insights.blood`, `chords.blood`, `parts.blood`, `groove.blood` | Analysis, [artist chord pins](docs/CHORDS.md), generated parts and [timing transfer](docs/MIDI_FX.md#groove-transfer). Protect explicit rests and note IDs. |
| `seed.blood`, `daw/game_music.blood` | [Game music](docs/MATH_OF_MUSIC.md) shares a pure score between Studio and REAPER. Build full-song drafts on the worker. Only the REAPER adapter loads external presets. |
| `daw/groups.blood`, `follow.blood`, `comping.blood`, `arrangement_edits.blood` | [Group routing, clip rules and MIDI comping](docs/ARRANGEMENT.md). Prepare follow destinations and pass buffers before audio starts. |
| `daw/mcp_server.blood`, `live_mcp.blood`, `review_link.blood` | Stdio server and optional same-user Unix socket. Full mode has 89 tools. Review mode has 26 including schema lookup. Enforce permissions in Studio and check the nested edit allowlist. |
| `daw/studio_changes.blood`, `mcp_subscriptions.blood` | [Live subscriptions](docs/MCP.md#live-updates). The UI sends bounded change flags outside audio. The proxy owns JSON-RPC and listener filters. `mcp_presence.blood` tracks named clients separately. Keep the submitting identity with each worker job. Client names are display-only. Preserve the bit order in `STUDIO_URIS`. Review decisions remain session-only. |
| `daw/midi_chain.blood`, `drum_rack.blood`, `capture.blood`, `performance_edits.blood` | [Live MIDI, drum pads and Capture](docs/PERFORMANCE.md). Split the chain at the existing arp clock. Note Length keeps physical key state separate from monitored gates. CC Control supplies unautomated lane values. Snapshot recent keys for worker proposals only. Never serialize the input buffer. |
| `daw/racks.blood`, `rack_edits.blood`, `rack_view.blood`, `track_spectrum.blood` | [Parallel chains and variations](docs/RACKS.md). Prepare voices and inserts outside playback. Resolve seeded randomization once at edit time. Measure stems on the offline worker. |
| `daw/mono_tracker.blood`, `transcribe.blood`, `hum_input.blood` | [WAV transcription](docs/STUDIO.md#transcribe-a-wav-stem) and opt-in live [Hum-to-MIDI](docs/PERFORMANCE.md#hum-a-melody). Allocate one MonoTracker per stream. At 8 kHz the offline worker advances 80 samples per hop. Live input advances 24 samples, compares the newest YIN window against earlier samples and dates each event from its offset in the capture queue. The tracker reuses storage. HumInput owns the accepting track until note-off and controller reset. Reserve note, lane and point vectors for every take before recording. The worker maps confirmed boundaries to conductor ticks and stages notes and curves together. |
| `daw/model.blood`, `model_context.blood`, `model_io.blood`, `draft.blood`, `offline.blood` | Typed local proposals, revision checks and background work. Recheck the request and revision before publishing. |
| `daw/neural_io.blood`, `neural_import.blood`, `neural_cli.blood`, `neural_view.blood` | [Audio to MIDI](docs/AUDIO_TO_MIDI.md). Keep loopback configuration in StudioState. Only the offline worker reads WAVs, calls audio.cpp, imports MIDI and assembles a draft. File access requires Full MCP. |
| `daw/mastering.blood`, `mix_assist.blood`, `monitor.blood`, `stems.blood` | Offline analysis, mix and master suggestions, gain-matched monitoring, stereo bounces and pre-master stems. Keep audition and metronome out of export. |
| `daw/audio_out.blood`, `native/live_audio.c`, `native/live_audio_in.c`, `native/midi_input.c` | PulseAudio/PipeWire output ring, opt-in PipeWire/ALSA + PulseAudio mono microphone capture ring and opt-in ALSA MIDI input. Only the consumer advances the read position. A clear marks the last pre-seek write position. The opt-in microphone uses nonblocking ALSA or a timed libpulse mainloop. It filters at 3.1 kHz before decimating to 8 kHz. |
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
blood run -- arrange-midi sketch.mid out/field.tympanic.json --style field
blood run -- arrange-midi sketch.mid out/sketch.RPP [--style field|town|battle|boss|dungeon] [--fx dry|subtle|lush|dreamy] [--key "D Dorian"] [--chords "Dm|G|Am|Dsus4"]
blood run -- rpp-to-midi out/sketch.RPP out/sketch_edited.mid
scripts/render_rpp_clap.py out/sketch.RPP --spectral --check
python3 -B -m unittest discover -s scripts -v
```

Use `forge-ps1` to install the bank before arranging. Export one or two pitched tracks (`.mid` or `.RPP`) with their CCs, pitch bends, and aftertouch at one tempo and meter. Short takes are padded to four bars; the eight-bar limit includes end-of-track silence. The input and reprise preserve note timing, velocity, channel, controllers, pitch bends, and aftertouch at native PPQN, releasing any held sustain pedal and recentering pitch bend at section boundaries.

Harmony is decoded across all 9 modes using a Viterbi trellis over duration-weighted pitch classes, lowest sounding notes, and VGMIDI corpus transition priors (`corpus.blood`), splitting bars on meter-aware beat boundaries (`bar_split`). Pads and strings are voice-led above C4 (`>= MIDI 60`) to avoid low-mid mud. Companion `.mid` files are written beside the `.RPP`, and the detected key and bar-by-bar chord chart print to stdout.

The preview CLI accepts a file or directory, supports Flatpak or `--native` CLAP plugins (including `CHOWTapeModel`), `--solo`, `--stems`, `--dry`, `MUTESOLO`, channel pitch bend/aftertouch, and stepped tempo maps (`<TEMPOENVEX>`). `--spectral` prints six-band balance, crest factor, and stereo correlation; `--check` exits 1 outside −14 ±1 LUFS-I or above −1 dBTP, keeping the unnormalized render. An execution error exits 2.
