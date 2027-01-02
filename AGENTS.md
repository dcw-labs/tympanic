This is a Blood package (`package.blood` + `.blood` files) for **Tympanic**, a pure-Blood native GPU DAW (`Tympanic Studio`), synthesis suite (`TympWT`, `TympFM` + native DX7 `.syx`, `TympVA`, modal instruments and drum kits), stdio MCP AI co-producer server, MIDI composition & preset forge, and REAPER 7 `.RPP` session engine built on Blood `0.0.28` (`pkg/audio`, `pkg/flac`, `pkg/ui`, `pkg/mcp`).

Before making changes:
1. Read `HANDOFF.md` for architecture notes, zero-alloc audio invariants, CLAP serialization details, and musical composition rules.
2. Read the version-matched Blood skill at `$HOME/.blood/toolchains/v0.0.28/share/skill/SKILL.md` (or run `blood guide` / `blood guide std` / `blood guide list`).
3. Use `blood map --sig <file.blood>` and `blood show <symbol>` to inspect local or `audio`/`ui`/`mcp` APIs offline.
4. Run `blood check && blood lint && blood test` after edits (0 lint findings required).
