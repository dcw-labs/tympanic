# Tympanic

**Pure-Blood MIDI composition, synthesizer preset forging, and REAPER 7 session engine.**

Tympanic is a human-directed, code-as-DAW music creation toolkit built in [Blood](https://github.com/anomalyco/blood). Instead of black-box AI audio generation, music lives as deterministic, version-controlled code that outputs authentic, editable **Standard MIDI (`.mid`)** and **REAPER 7 (`.RPP`)** projects—complete with pre-loaded **Surge XT**, **Dexed**, **Dragonfly Reverb**, and **`master_me` (`-14 LUFS`)** CLAP plugin states ready to play or edit the moment you open your DAW.

---

## Features

- **Standard MIDI** reads Type 0 and 1 files and writes Type 1 with notes, controller events, key signatures and time signatures.
- **Sketch arranger** builds an editable 16-instrument PS1 session from a short melody or chord performance.
- **Offline CLAP preview** renders a session or folder through the installed plugins and checks integrated loudness and true peak.
- **REAPER 7 `.RPP` Generator (`reaper.blood`):** Emits clean MIDI-only REAPER projects (`<SOURCE MIDI>`, `VELLANE`, section `MARKER`s, `AUXRECV` send buses, mixed-meter `<TEMPOENVEX>` maps) with exact REAPER-canonical base64 CLAP `<STATE>` injection for:
  - **Surge XT** (`sub3` XML `.fxp` state extraction)
  - **Dexed** (`VC2!` + JUCE XML + custom base64 32-voice SysEx & 161-byte unpacked program state)
  - **Dragonfly Room & Hall Reverb** (true 100%-wet `Dry = 0%` DPF send bus states)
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

- **Blood toolchain `0.0.26+`** (`blood` + Clang 16+ / LLD)
- **For opening `.RPP` sessions:** REAPER 7 + open-source CLAP plugins:
  - [Surge XT](https://surge-synthesizer.github.io/) (`org.surge-synth-team.surge-xt`)
  - [Dexed](https://asb2m10.github.io/dexed/) (`com.digital-suburban.dexed`)
  - [Dragonfly Reverb](https://michaelwillis.github.io/dragonfly-reverb/) (`michaelwillis.dragonfly.room` / `.hall`)
  - [master_me](https://github.com/trummerschlunk/master_me) (`trummerschlunk.master_me`)
  - *(Optional)* [CHOWTapeModel](https://chowdsp.com/products.html#tape) (`org.chowdsp.CHOWTapeModel`)

> All `.mid` files work in any DAW or MIDI player without plugins.

---

## Quickstart

```bash
# Verify build, lint, and unit tests
blood check && blood lint && blood test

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

## Arrange a MIDI sketch

Export one or two pitched MIDI tracks from REAPER as a single Type 0 or Type 1 file. Use one tempo and one meter, and keep controller data on the corresponding note track. For separate parts, put the melody first for piano and chords second for electric piano. Run `blood run -- forge-ps1` once to install the required presets.

```bash
blood run -- arrange-midi sketch.mid out/sketch.RPP
scripts/render_rpp_clap.py out/sketch.RPP --check
```

Tympanic rounds the sketch up to a whole bar, counts trailing silence and pads anything shorter than four bars. More than eight bars returns an error. Four passes give you 16–32 bars with section markers, 16 instrument tracks, two wet reverb returns and an active master.

1. The opening keeps your notes, velocities, channels, controller events and original tick resolution.
2. A whistle takes the upper line over guitars, bass and drums.
3. Fiddle and harp take over while drums and guitars drop out.
4. The original takes return with strings and the full rhythm section.

The arranger estimates chords from note duration, bass and key signature, or estimates a key if none is present. Review the harmony in REAPER, especially for a single-note melody. A held sustain pedal is released at section boundaries. Pitch bend, aftertouch and program changes are omitted. Use `--force` to replace an existing output.

## Render and measure a preview

The optional Linux preview tool needs Python 3.8+, a C compiler (`cc` or `$CC`), FFmpeg, Flatpak and REAPER (`fm.reaper.Reaper`). Install the matching `org.freedesktop.LinuxAudio.Plugins` extensions for Surge-XT, Dexed, DragonflyReverb and master_me.

```bash
# Render all projects in a directory, with a custom output folder
scripts/render_rpp_clap.py out/ps1_v2 out/listening --check

# Audition just the first ten seconds
scripts/render_rpp_clap.py out/sketch.RPP out/excerpts --max-secs 10
scripts/render_rpp_clap.py --help
```

By default the tool writes a 48 kHz stereo float WAV under `previews/` beside the project, with three seconds of tail. It runs a small CLAP host inside the REAPER Flatpak and loads the project's embedded states. The DAW stays closed. The WAV contains the unscaled master. FFmpeg measures that audio without applying normalization.

`--check` exits 1 if any render misses −14 LUFS-I by more than 1 LU or exceeds −1 dBTP. The WAV is kept for listening. Use `--target-lufs`, `--tolerance` and `--max-peak` to change those limits. A render error exits 2. Existing files require `--force`.

Use this with Tympanic's pre-wired sessions. The host supports one inline MIDI item at project start per instrument, post-fader sends to dedicated returns, and meter changes at constant BPM. Use REAPER for tempo automation, audio clips, extra processors or more complex routing.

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
| `midi.blood` | SMF Type 0/1 import, Type 1 export, note and controller timing, key and meter |
| `theory.blood` | Explicit chords, triads, open voicings, modal scales and nearest-octave placement |
| `arrange.blood` | MIDI parts, rests, call and response, guitar patterns, arpeggios, drum grooves and CC11/CC1 curves |
| `seed.blood` | Sketch validation, chord estimation, motif variations and four-section arrangement |
| `ps1_session.blood` | Preset palette, track construction, effects returns and mastering shared by PS1 projects |
| `scripts/render_rpp_clap.py` | CLI for offline CLAP previews and FFmpeg loudness checks |
| `reaper.blood` | REAPER 7 `.RPP` encoder, `<TEMPOENVEX>` mixed-meter maps, CLAP `<STATE>` & DPF builders |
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
