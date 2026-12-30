This is a Blood package (`package.blood` + `.blood` files) for **Tympanic**, a pure-Blood MIDI composition, synthesizer preset forge (Surge XT `.fxp` + Yamaha DX7 `.syx`), and REAPER 7 `.RPP` session engine built on Blood's `pkg/audio` and `pkg/flac`.

Before making changes:
1. Read `HANDOFF.md` for architecture notes, CLAP serialization invariants, and musical composition rules.
2. Read the version-matched Blood skill at `$HOME/.blood/toolchains/v0.0.26/share/skill/SKILL.md` (or run `blood guide` / `blood guide std` / `blood guide list`).
3. Use `blood map --sig <file.blood>` and `blood show <symbol>` to inspect local or `audio` APIs offline.
4. Run `blood check && blood lint && blood test` after edits (0 lint findings required).
