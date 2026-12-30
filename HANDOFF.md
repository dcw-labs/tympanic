# Tympanic — Architecture, Engineering Notes & Composition Rules

**Purpose:** A human-directed, agent-assisted **MIDI composition, synth preset forging, and REAPER 7 session engine** built in [Blood](https://github.com/anomalyco/blood) (`0.0.26`).

**Core Philosophy:** **Authentic, editable MIDI and real synth patches—never black-box AI audio.** Music stays deterministic and inspectable as Blood code -> Standard MIDI (`.mid`) + pre-wired REAPER 7 `.RPP` sessions so the human composer remains in full creative control.

---

## 1. Environment & Blood Toolchain (`0.0.26`)

- **Package:** `tympanic 0.1.0` (`package.blood`, entry `tympanic.main`, deps: `audio`, `flac`).
- **Verification gate:** `blood check && blood lint && blood test` (Clang 21 + LLD 21 installed for native & WASM32 builds).
- **Skill / offline docs:** `$HOME/.blood/toolchains/v0.0.26/share/skill/SKILL.md`, `blood guide`, `blood map --sig`.

---

## 2. Core Modules

| Module | Responsibility |
|---|---|
| `midi.blood` | SMF Type-1 reader/writer with CC1/CC11 curves, key signatures, and arbitrary time signatures (`4/4`, `6/8`, `7/8`, etc.). |
| `reaper.blood` | REAPER 7 `.RPP` serializer (`<SOURCE MIDI>`, `VELLANE`, `MARKER`, `AUXRECV`, `<TEMPOENVEX>` mixed-meter maps) + verified base64 CLAP `<STATE>` builders for Surge XT, Dexed, Dragonfly Room/Hall (100% wet), and active `master_me` (`-14 LUFS / -1.0 dBTP`). |
| `presets.blood` | Reusable Surge XT `.fxp` XML cloner (`reset_surge_osc` prevents leftover Classic defaults!) + 4,104-byte Yamaha DX7 `.syx` cartridge encoder + 48-patch SNES/Uematsu JRPG bank. |
| `ps1_presets.blood` | 48-patch PS1 Mitsuda × Uematsu toolkit (nylon/12-string guitars, tin whistle, accordion, solo fiddle, cello, fretless bass, JV-1080 glass pad, acoustic Kick/Snare/Shaker/Timpani kit). |
| `ff6_pack.blood` | 5 SNES-era 10-track pure-MIDI `.RPP` + `.mid` sessions. |
| `ps1_pack.blood` | 5 PS1-era 16-track pure-MIDI `.RPP` + `.mid` sessions (dual Dragonfly Room/Hall + active `master_me`). |
| `ps1_v2.blood` | 3 anti-cliché modal & odd/mixed-meter PS1 showcase pieces (`6/8` Eb Lydian, `7/8->4/4->7/8` Bb Phrygian, E Mixolydian Airship). |
| `sfz_loader.blood`, `studio.blood`, `orchestra.blood` | Optional CC0 SFZ multisampler + studio DSP + VSCO-2 CE symphony renderer with LUFS mastering and Silent Critic QA. |

---

## 3. Verified CLAP & Preset Engineering Invariants

1. **REAPER 7 `<CLAP>` State Format:**
   - `<CLAP "CLAPi: Surge XT (Surge Synth Team)" org.surge-synth-team.surge-xt ""`
   - Followed by `CFG 0 0 0 ""` and `<STATE` with RFC-4648 base64 wrapped at **96 raw bytes (128 chars) per line**.
2. **Surge XT Oscillator Resets (`reset_surge_osc`):**
   - Always clone Surge XT's factory `Init Saw.fxp` (`$SURGE_XT_INIT_SAW` or standard install paths) and replace the full `<a_oscN_type>..<a_oscN_param6>` block whenever changing oscillator types (`Sine=1`, `FM2=6`, `Modern=8`), or stale `Classic` defaults will cause whining pulse widths or FM feedback artifacts.
3. **DPF CLAP States (`Dragonfly Room/Hall`, `master_me`):**
   - NUL-delimited ASCII key/value tables terminated by `\xFE\x00`. Always set `dry_level=0` on reverb send buses so Track 17/18 never double dry audio.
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

## 5. Next Development Ideas

- **Human MIDI-seed workflow:** Import a 4–8 bar `.mid` motif recorded in REAPER and arrange a full 16-track `.RPP` around the composer's actual notes.
- **Reusable `theory` / `arrange` library module:** Extract shared `Chord`, modal voice-leading, groove/drum-kit patterns, and phrasing helpers out of the individual song packs into clean `tympanic.theory` / `tympanic.arrange` modules.
- **Standalone CLI CLAP preview renderer** or live REAPER hot-reload workflow.
