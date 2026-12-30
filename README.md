# Tympanic

**Pure-Blood MIDI composition, synthesizer preset forging, and REAPER 7 session engine.**

Tympanic is a human-directed, code-as-DAW music creation toolkit built in [Blood](https://github.com/anomalyco/blood). Instead of black-box AI audio generation, music lives as deterministic, version-controlled code that outputs authentic, editable **Standard MIDI (`.mid`)** and **REAPER 7 (`.RPP`)** projects—complete with pre-loaded **Surge XT**, **Dexed**, **Dragonfly Reverb**, and **`master_me` (`-14 LUFS`)** CLAP plugin states ready to play or edit the moment you open your DAW.

---

## Features

- **Standard MIDI Type-1 Engine (`midi.blood`):** Pure-Blood SMF reader/writer with CC1 (Modwheel) and CC11 (Expression) automation, key signatures, and arbitrary time signatures (`4/4`, `3/4`, `6/8`, `7/8`, etc.).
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

# 3. Convert any Standard MIDI file into a REAPER 7 session
blood run -- midi-to-rpp song.mid song.RPP
```

---

## Module Layout

| File | Role |
|---|---|
| `midi.blood` | Standard MIDI Type-1 reader/writer with CC1/CC11 and time/key signatures |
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
