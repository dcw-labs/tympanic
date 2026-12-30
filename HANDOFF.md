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
| `midi.blood` | SMF Type 0/1 reader and Type 1 writer. Keeps per-event channels, CCs, end silence and key metadata. Flags tempo and meter changes on import. |
| `theory.blood` | Shared `Chord` with independent bass and root, voicings, seven diatonic modes, harmonic minor, Phrygian dominant and octave placement. |
| `arrange.blood` | Editable MIDI `Part`, sequential notes and rests, call and response, guitar and arpeggio patterns, PS1 drum grooves and paired CC11/CC1 curves. |
| `seed.blood` | `tympanic.seed.arrange` maps a short performance to a four-section project with 16 instruments and two returns. |
| `ps1_session.blood` | PS1 preset palette, track builder, Room and Hall returns and master chain shared by the packs and arranger. |
| `scripts/render_rpp_clap.py` | Python CLI and FFmpeg meter. Runs `_clap_host.py` and a temporary build of `_mix.c` inside the REAPER Flatpak. |
| `reaper.blood` | REAPER 7 `.RPP` serializer (`<SOURCE MIDI>`, `VELLANE`, `MARKER`, `AUXRECV`, `<TEMPOENVEX>` mixed-meter maps) + verified base64 CLAP `<STATE>` builders for Surge XT, Dexed, Dragonfly Room/Hall (100% wet), and active `master_me` (`-14 LUFS / -1.0 dBTP`). |
| `presets.blood` | Reusable Surge XT `.fxp` XML cloner (`reset_surge_osc` prevents leftover Classic defaults!) + 4,104-byte Yamaha DX7 `.syx` cartridge encoder + 48-patch SNES/Uematsu JRPG bank. |
| `ps1_presets.blood` | 48-patch PS1 Mitsuda × Uematsu toolkit (nylon/12-string guitars, tin whistle, accordion, solo fiddle, cello, fretless bass, JV-1080 glass pad, acoustic Kick/Snare/Shaker/Timpani kit). |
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
3. **DPF CLAP States (`Dragonfly Room/Hall`, `master_me`):**
   - NUL-delimited ASCII key/value tables terminated by `\xFE\x00`. Always set `dry_level=0` on reverb send buses so Track 17/18 never double dry audio.
   - `master_me` limits sample peaks. Iron Pendulum and Skyward Clipper use `brickwall_ceiling=-1.8` dBFS to leave room for peaks between samples. Keep the measured limit at −1 dBTP and the loudness target at −14 LUFS-I. Check the full render after mix changes.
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
blood run -- arrange-midi sketch.mid out/sketch.RPP
scripts/render_rpp_clap.py out/sketch.RPP --check
python3 -B -m unittest discover -s scripts -v
```

Use `forge-ps1` to install the bank before arranging. Export one or two pitched tracks with their CCs at one tempo and meter. Short takes are padded to four bars. The eight-bar limit includes end-of-track silence. The input and reprise preserve note timing, velocity, channel and controllers at native PPQN. The arranger releases an open sustain pedal at the end of each take. It omits pitch bends, aftertouch and program changes.

Harmony is inferred from duration-weighted pitch classes, lowest sounding notes and the key. Both halves of a bar need overlapping notes to score separate chord changes. The two variations transpose the upper line by whole octaves. Only the backing patterns are rescaled from 480 PPQN. The arranger uses +3 dB input gain on `master_me`. The authored packs retain 0 dB.

The preview CLI takes a file or directory and an optional output directory. It needs host Python 3, `cc`, FFmpeg and the REAPER Flatpak with the corresponding CLAP extensions. It supports Tympanic's inline MIDI instruments, post-fader sends, dedicated returns and active master effects at constant BPM, including mixed meter. Use `--force` to overwrite an existing preview or arrangement.

The default output is a 48 kHz stereo float WAV under `previews/`. `--check` exits 1 outside −14 ±1 LUFS-I or above −1 dBTP, keeping the unnormalized render. An execution error exits 2. Use full renders for loudness decisions. Short `--max-secs` excerpts help diagnose patch and routing issues.
