# Tympanic

[Linux release candidate](docs/RC1.md) · [Build and verify](docs/VERIFY.md)

Tympanic Studio is a native MIDI workstation written in [Blood](https://github.com/anomalyco/blood). Record a phrase, develop it in the piano roll, automate the synths and mixer, then export MIDI, stereo audio or aligned stems. Studio generates its instruments and effects locally. No plug-ins, samples or model service are required.

[Studio guide](docs/STUDIO.md) · [Groups, Follow Actions and takes](docs/ARRANGEMENT.md) · [Recording and MIDI Learn](docs/MIDI_PORT.md) · [Drawing automation](docs/AUTOMATION.md) · [Clips](docs/CLIPS.md) · [Groove](docs/MIDI_FX.md#groove-transfer) · [Mix assistant](docs/MIX_ASSIST.md) · [Audio to MIDI](docs/AUDIO_TO_MIDI.md) · [Local AI](docs/LOCAL_MODEL.md) · [MCP](docs/MCP.md) · [Mastering](docs/MASTER_DSP.md)

## Studio

- **Write and arrange** up to 16 tracks over 64 bars. Edit regions, tempo, meter, markers, notes, velocity and drum steps. Import and export [Standard MIDI](docs/MIDI_IMPORT.md) or [transcribe a solo WAV](docs/STUDIO.md#transcribe-a-wav-stem) into editable notes, pitch bend and expression. Try [Capture MIDI, live device chains and custom drum pads](docs/PERFORMANCE.md) or apply [14 MIDI effects](docs/MIDI_FX.md).
- **Play and design sounds** with 135 factory presets across wavetable, FM with DX7 cartridges, virtual analog, [modal instruments](docs/MODAL.md) and synthesized drum kits. Try the [seven electronic and analog patches](docs/SOUND_BANK.md#edm-and-modern-analog), import 2048-sample tables and reorder effects in [Devices](docs/DEVICES.md). See the [DSP audit](docs/EDM_SYNTH_DSP_AUDIT.md) for measurements.
- **Mix** with four serial slots per strip, [23 insert effects](docs/INSERTS.md), sidechain compression, two sends, [parallel racks and variations](docs/RACKS.md) and up to 52 automation targets per track. Draw curves or record Touch and Latch passes. Check the result with the [spectrum, phase and loudness meters](docs/SCOPE.md).
- **Master** with measured suggestions, dynamic EQ, stereo shaping, compression and a true-peak limiter. [Inspect each bar and audition the difference](docs/MASTERING.md), compare at matched loudness and print the committed chain or [export pre-master stems](docs/STEMS.md).
- **Co-produce** with [editable chord charts](docs/CHORDS.md), offline harmony analysis and accompaniment, an optional local chat service or Studio’s stdio MCP server linked to the open project. Audition proposed edits, compare the original and accept them in one undo step.
- **Save** portable Studio projects that embed patches and automation. [Crash recovery](docs/RECOVERY.md) keeps private snapshots of unsaved work.

## Composition and REAPER tools

- **Math-of-Music & FX corpus analyzers (`scripts/corpus_analyze.py`, `scripts/spc_fx_analyze.py`, `corpus.blood`):** Extracts aggregate modal, harmonic-transition, register-spacing, contour, loop-turnaround, and MIDI FX controller (`CC91/93/94/74/71/10/7/11`) math from VGM MIDI corpora—plus SNES `.spc` S-DSP echo & 8-tap FIR filter frequency responses ([docs/FX_AND_MIXING_MATH.md](docs/FX_AND_MIXING_MATH.md))—and compiles smoothed harmonic priors into Blood.
- **[Corpus-driven sketch arranger](docs/MATH_OF_MUSIC.md)** builds an editable 16-track Studio project (`.tympanic.json`) or a 20-track REAPER session (16 instruments + 4 FX returns, `.RPP` + companion `.mid`) from a short `.mid` or `.RPP` performance across five game-music styles (`field`, `town`, `battle`, `boss`, `dungeon`) and four wet-FX profiles (`--fx dry|subtle|lush|dreamy`).
- **Two-way REAPER `.RPP` round-trip (`rpp-to-midi`, `arrange-midi edited.RPP`)** extracts edited inline MIDI, CCs, pitch bends, and aftertouch back out of REAPER projects.
- **Offline CLAP preview & mix QA (`scripts/render_rpp_clap.py`)** renders a session, folder, solo track, or full pre-master stems through Flatpak or native CLAP plugins (with chained track/return FX, CLAP 1.2 BPM transport, stepped tempo maps, LSP EQ/Delay, Dragonfly Plate, and `CHOWTapeModel`) and checks integrated loudness, true peak, and six-band spectral balance.
- **REAPER 7 `.RPP` Generator (`reaper.blood`):** Emits clean MIDI-only REAPER projects (`<SOURCE MIDI>`, `VELLANE`, section `MARKER`s, `AUXRECV` send buses, mixed-meter `<TEMPOENVEX>` maps) with exact REAPER-canonical base64 CLAP `<STATE>` injection for:
  - **Surge XT** (`sub3` XML `.fxp` state extraction)
  - **Dexed** (`VC2!` + JUCE XML + custom base64 32-voice SysEx & 161-byte unpacked program state)
  - **Dragonfly Room, Hall & Plate Reverb** (true 100%-wet `Dry = 0%` DPF send bus states)
  - **LSP Parametric EQ x8 & Artistic Delay Stereo** (binary `LSP ` v2 CLAP states for Abbey-Road return EQ, tempo-locked stereo ping-pong echo, and master clarity EQ)
  - **`master_me`** (active `-14 LUFS / -1.0 dBTP` mastering chain + optional bypassed `CHOWTapeModel`)
- **Native Binary Synth Preset Forges (`presets.blood`, `ps1_presets.blood`):**
  - Generates **Surge XT `.fxp`** patches directly from Blood (cloning factory `Init Saw.fxp` with clean oscillator resets).
  - Encodes exact **4,104-byte Yamaha DX7 `.syx` 32-voice bulk-dump cartridges** with valid 7-bit Yamaha checksums.
  - Ships two 48-patch JRPG banks: **SNES/Uematsu JRPG** (`forge-jrpg`) and **PS1 Mitsuda × Uematsu** (`forge-ps1`).
- **Showcase MIDI Packs (`ff6_pack.blood`, `ps1_pack.blood`, `ps1_v2.blood`, `orchestra.blood`):**
  - `ff6-pack`: 5 SNES-era 10-track JRPG `.RPP` + `.mid` sessions (Title, World Map, Battle, Boss, Beach Town).
  - `ps1-pack`: 5 wider PS1-era 16-track `.RPP` + `.mid` sessions with acoustic drums/guitars, dual reverbs, and active `-14 LUFS` mastering.
  - `ps1-v2`: 3 odd/mixed-meter modal showcase tracks (`6/8` *Eb Lydian*, `7/8 -> 4/4 -> 7/8` *Bb Phrygian*, and *E Mixolydian* Airship).
- **Optional CC0 SFZ Symphony Renderer (`sfz_loader.blood`, `studio.blood`, `orchestra.blood`):** Load CC0 SFZ multisample banks (e.g. VSCO-2 CE via `scripts/fetch_sfz.sh`) and render offline WAV stems with Blood's `pkg/audio` LUFS mastering and Silent Critic QA.

---

## Requirements

- **Blood toolchain `0.0.28+`** (`blood` + Clang 16+ / LLD)
- **Tympanic Studio on Linux** uses `wgpu-native` installed in `/usr/local/{include/webgpu,lib}` (`libwgpu_native.so`). Live audio tries PipeWire and the default PCM through ALSA (`libasound.so.2`), then PulseAudio (`libpulse-simple.so.0`). Studio can also run silently.
- **Open and Save As** use KDialog or Zenity on Linux. **Project → Path** works without either helper. Native file drops use the Wayland and XCB client libraries and their development headers at build time.
- **Optional Studio inputs** use the Linux ALSA sequencer for hardware MIDI and `/usr/bin/curl` for a configured loopback chat service.
- **For opening `.RPP` sessions (optional):** REAPER 7 + open-source CLAP plugins:
  - [Surge XT](https://surge-synthesizer.github.io/) (`org.surge-synth-team.surge-xt`)
  - [Dexed](https://asb2m10.github.io/dexed/) (`com.digital-suburban.dexed`)
  - [Dragonfly Reverb](https://michaelwillis.github.io/dragonfly-reverb/) (`michaelwillis.dragonfly.room` / `.hall` / `.plate`)
  - [LSP Plugins](https://lsp-plug.in/) (`in.lsp-plug.para_equalizer_x8_stereo` / `in.lsp-plug.art_delay_stereo`)
  - [master_me](https://github.com/trummerschlunk/master_me) (`trummerschlunk.master_me`)
  - *(Optional)* [CHOWTapeModel](https://chowdsp.com/products.html#tape) (`org.chowdsp.CHOWTapeModel`)

> All `.mid` files work in any DAW or MIDI player without plugins.

---

## Quickstart

Press **Ctrl+P** or **F1** in Studio to find tools, tracks, bars, presets and automation. For release checks, see [Verification](docs/VERIFY.md).

```bash
# Verify build, lint, and unit tests
blood check && blood lint && BLOOD_TEST_TIMEOUT_MS=120000 blood test

# Build & launch the native Vulkan GPU DAW (zero external plugins)
mkdir -p out
blood build --release -o out/tympanic-studio
./out/tympanic-studio studio

# Optional for live recording. Request 8 ms for this launch. The shared playback default is 24 ms.
./out/tympanic-studio studio --low-latency

# Open a MIDI sketch or a Studio JSON file, with a live MCP connection
./out/tympanic-studio studio --open sketch.mid --mcp-review "$XDG_RUNTIME_DIR/tympanic.sock"

# Run the following from your MCP host while that window is open
./out/tympanic-studio mcp --connect "$XDG_RUNTIME_DIR/tympanic.sock"

# For a separate headless project
./out/tympanic-studio mcp

# Render pure-Blood TympWT/FM/VA showcase WAVs & run the zero-alloc DSP benchmark
blood run -- wt-demo
blood run -- wt-bench

# See all CLI commands
blood run -- help

# 1. Forge the Surge XT (.fxp) + Dexed (.syx) patch banks
#    (If Surge XT is installed in a custom path, set SURGE_XT_INIT_SAW="/path/to/Init Saw.fxp")
blood run -- forge-jrpg
blood run -- forge-ps1

# 2. Export pre-wired pure-MIDI REAPER 7 (.RPP) + .mid sessions
blood run -- ff6-pack     # -> out/ff6_pack/
blood run -- ps1-pack     # -> out/ps1_pack/
blood run -- ps1-v2       # -> out/ps1_v2/

# 3. Wrap a Standard MIDI file in a REAPER 7 session
blood run -- midi-to-rpp song.mid song.RPP
```

---

## Arrange a MIDI or REAPER sketch

Export one or two pitched MIDI tracks from REAPER as a `.mid` file — or feed a REAPER `.RPP` sketch straight in. Use one tempo and one meter, and keep controller data on the corresponding note track. For a native project, choose `.tympanic.json`. The 16 instruments and the room and echo returns run inside Studio. For REAPER output, run `blood run -- forge-ps1` once to install its presets.

In Studio, select a pitched sketch track and go to **Co-producer → Generate → Game music**. Choose **Field**, **Town**, **Battle**, **Boss** or **Dungeon**. Compare A and B before replacing the song, then save the result under a new name.

```bash
# Native project with editable MIDI, harmony and section markers
blood run -- arrange-midi sketch.mid out/town.tympanic.json --style town
blood run -- studio --open out/town.tympanic.json

# Auto-detect mode (all 9 modes), style, and Viterbi chord progression
blood run -- arrange-midi sketch.mid out/sketch.RPP

# Steer the style, wet-FX depth, key/mode, or exact bar-by-bar chord chart (also accepts .RPP input!)
blood run -- arrange-midi sketch.RPP out/boss_sketch.RPP \
  --style boss --fx lush --key "Bb Phrygian" --chords "Bbm | B/Bb | Ab | F7" --force

# Extract edited MIDI back out of any REAPER .RPP session
blood run -- rpp-to-midi out/sketch.RPP out/sketch_edited.mid

# Audition and verify loudness + six-band spectral balance
scripts/render_rpp_clap.py out/sketch.RPP --spectral --check
```

Tympanic rounds the sketch up to a whole bar, counts trailing silence and pads anything shorter than four bars (up to eight bars). For REAPER it writes both `<out.RPP>` and a companion `<out.mid>`, printing the detected key/mode, chosen style, and bar-by-bar chord chart.

- **Corpus-guided harmony:** Uses a 9-mode key detector and a Viterbi chord decoder backed by smoothed VGMIDI transition priors ([corpus.blood](corpus.blood), documented in [docs/MATH_OF_MUSIC.md](docs/MATH_OF_MUSIC.md)), with meter-aware bar subdivisions (`3/4` splits `2+1`, `5/4` splits `3+2`, `7/8` splits `4+3`).
- **Four sections with real contrast:** Opens with your exact takes (preserving notes, CCs, pitch bends, and aftertouch, automatically detecting melody vs. chords), develops through a style-matched lead + diatonic answering countermelody, opens into a percussion-free breakdown with register-clean (`>= C4`) voice-led pads and harp, and returns with full orchestration.
- **Five styles (`--style`) & four FX depths (`--fx`):** `auto`, `field`, `town`, `battle`, `boss`, `dungeon` — choosing appropriate grooves (`Folk4`, `Waltz3`, `Lilt6`, `Odd5`, `Prog7`, `Rock4`, `DoubleKick4`, `HalfTime4`), instrument palettes, and hall/plate decay — paired with `--fx dry|subtle|lush|dreamy` (default `lush`) driving 4 parallel 100%-wet returns (Acoustic Room, Hall + Abbey-Road EQ, Lead Plate + EQ, tempo-locked Stereo Ping-Pong Echo), Master Clarity EQ, and mirrored companion MIDI CCs (`CC10/91/93/94/74`). Explicit `CC91`/`CC94` events in an imported sketch also scale wetness automatically. Use `--no-humanize` to keep strictly quantized backing parts and `--force` to replace existing outputs.

## Render, solo, stems and spectral QA

The optional Linux preview tool needs Python 3.8+, a C compiler (`cc` or `$CC`), FFmpeg, and either Flatpak REAPER (`fm.reaper.Reaper` with `org.freedesktop.LinuxAudio.Plugins` extensions) or native system CLAP plugins (`--native`). NumPy enables six-band spectral balance diagnostics.

```bash
# Render all projects in a directory with LUFS + spectral balance checks
scripts/render_rpp_clap.py out/ps1_v2 out/listening --spectral --check

# Solo a track (substring match) or export aligned stereo stems
scripts/render_rpp_clap.py out/sketch.RPP out/debug --solo fiddle --max-secs 15 --force
scripts/render_rpp_clap.py out/sketch.RPP out/stems --stems --force

# Run with native system CLAPs (no Flatpak) and write JSON metrics
scripts/render_rpp_clap.py out/sketch.RPP --native --spectral --json out/qa.json
scripts/render_rpp_clap.py --help
```

By default the tool writes a 48 kHz stereo float WAV under `previews/` beside the project, with three seconds of tail. It loads the project's embedded CLAP states (Surge XT, Surge XT Effects, Dexed, Dragonfly Room/Hall/Plate/Early, LSP Parametric EQ & Artistic/Slap Delay, `master_me`, and active `CHOWTapeModel`), executes chained track and return FX, honors `MUTESOLO` flags, preserves channel pitch bend/aftertouch, and sends CLAP 1.2 transport events for stepped tempo changes in `<TEMPOENVEX>`. The WAV contains the unscaled master; FFmpeg measures integrated loudness and true peak without normalization.

`--check` exits 1 if any render misses −14 LUFS-I by more than 1 LU or exceeds −1 dBTP. `--spectral` reports six musical bands (`sub`, `bass`, `low_mid`, `mid`, `pres`, `air` in dB relative to broadband RMS), crest factor, and stereo correlation. A render error exits 2. Existing files require `--force`.

## Writing a part in Blood

Both PS1 packs use `tympanic.theory` for pitch and `tympanic.arrange` for timing. Each `Part` collects ordinary MIDI notes in `.notes`. Patterns take an absolute start tick at 480 ticks per quarter. A 6/8 bar spans 1,440 ticks, a 7/8 bar spans 1,680, and a 4/4 bar spans 1,920.

This one-bar example puts a quarter-note rest between two voices. The raised fourth comes from the E-flat Lydian scale.

```blood
let eb = tympanic.theory.scale(63, .Lydian)
let whistle = tympanic.arrange.Part {}
let cello = tympanic.arrange.Part {}
let end = tympanic.arrange.call_and_response(mut whistle, mut cello, 0,
    [.Note(240, eb[0], 86), .Note(240, eb[3], 94), .Rest(480)],
    [.Note(480, eb[2] - 12, 82)])
```

`.Note` takes duration, pitch, and velocity. `.Rest` advances the clock without writing an event. The returned `end` is 1,440, ready for the next phrase. For independent parts, use `part.note`, `part.chord`, or `part.phrase`. Chord constructors take bass first and root second, so `tympanic.theory.maj(39, 53)` spells F over E-flat.

## Module Layout

| File | Role |
|---|---|
| `daw/ui.blood`, `daw/workspace.blood` | Native GPU pages, pointer geometry, shortcuts and desktop lifecycle |
| `daw/session.blood`, `daw/playback.blood`, `daw/conductor.blood` | Multi-track model, live audio pump and mixed-meter clock |
| `daw/project.blood`, `daw/history.blood`, `daw/recovery.blood` | Validated projects, grouped edits and recovery |
| `daw/instrument.blood`, `daw/mixer.blood`, `daw/mastering.blood` | Instrument dispatch, routing, mix analysis and delivery |
| `daw/mcp_server.blood`, `daw/live_mcp.blood`, `daw/model.blood` | Shared MCP catalog, live bridge and typed local model proposals |
| `daw/audio_out.blood`, `native/live_audio.c` | Lock-free SPSC ring-buffered PipeWire/PulseAudio live output (`dlopen`) + Mesa EGL Vulkan constructor guard |
| `synth/` | Pure-Blood synth suite (`wavetable.blood`, `mod.blood`, `wt_synth.blood`, `fm_synth.blood`, `va_synth.blood`, `fx.blood`, `meter.blood`, `preset.blood`) |
| `midi.blood` | SMF Type 0/1 import, Type 1 export, note/CC/pitch-bend/aftertouch timing, key and meter |
| `theory.blood` | Explicit/extended chords, chord symbol parser, pad voicings, voice leading, and 9 modal scales |
| `corpus.blood` | Empirical VGMIDI harmonic transition & modal priors (bar + half-bar, 4 mood quadrants + overall) |
| `arrange.blood` | MIDI parts, meter-aware bar splits, deterministic humanization, countermelody, rests, grooves, and CC11/CC1 curves |
| `fx.blood` | MIDI FX CCs (`CC10/91/93/94/74`), `--fx` wetness profiles (`dry`/`subtle`/`lush`/`dreamy`), sketch CC91/94 reader, and tempo-locked stereo echo math |
| `seed.blood` | Sketch validation, 9-mode detection, Viterbi harmony decoding, 5 game-music styles, 4-bus studio FX wiring, and four-section arrangement |
| `ps1_session.blood` | Env-configurable preset palette, track builder, 4-bus studio returns (Room, Hall+EQ, Plate+EQ, Stereo Echo) and Master Clarity EQ + `master_me` chain |
| `scripts/corpus_analyze.py` | Pure-Python/NumPy symbolic "Math of Music" & MIDI FX telemetry analyzer for VGM MIDI corpora (see [docs/MATH_OF_MUSIC.md](docs/MATH_OF_MUSIC.md)) |
| `scripts/spc_fx_analyze.py` | SNES `.spc` S-DSP echo register & 8-tap FIR FFT response analyzer (see [docs/FX_AND_MIXING_MATH.md](docs/FX_AND_MIXING_MATH.md)) |
| `scripts/render_rpp_clap.py` | CLI for Flatpak/native CLAP previews (chained FX, CLAP 1.2 transport, `--solo`, `--stems`, stepped tempo maps, LUFS and spectral QA) |
| `reaper.blood` | REAPER 7 `.RPP` encoder & MIDI extractor (`decode_rpp_midi`), `<TEMPOENVEX>`, CLAP `<STATE>` & DPF builders |
| `presets.blood` | Surge XT `.fxp` & Yamaha DX7 `.syx` binary forge + 48-patch SNES/Uematsu JRPG bank |
| `ps1_presets.blood` | 48-patch PS1 Mitsuda × Uematsu bank (nylon/12-string guitars, whistle, fiddle, acoustic kit) |
| `ff6_pack.blood` | 5 SNES-era 10-track pure-MIDI `.RPP` + `.mid` showcase pieces |
| `ps1_pack.blood` | 5 PS1-era 16-track pure-MIDI `.RPP` + `.mid` showcase pieces |
| `ps1_v2.blood` | 3 odd/mixed-meter modal PS1 pieces (`6/8` Eb Lydian, `7/8->4/4` Bb Phrygian, E Mixolydian) |
| `orchestra.blood` | Orchestral MIDI/RPP & optional CC0 VSCO-2 SFZ symphony demo |
| `sfz_loader.blood` | Host SFZ/WAV/FLAC loader for `pkg/audio` |
| `studio.blood` | Studio DSP strip & synth helpers on `pkg/audio` |

---

## License

Code is released under the [MIT License](LICENSE). Optional external SFZ sample banks listed in [LICENSE_SOURCES.md](LICENSE_SOURCES.md) are CC0 1.0 Universal.
