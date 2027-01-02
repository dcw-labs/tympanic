# Tympanic Studio — Ableton 12 Parity + Agentic MCP/AI Handoff

> **Goal:** Bring Tympanic Studio to genuine creative parity with Ableton Live 12 (Racks, Chains, Macro Variations, MIDI Device Chains, Groups, Capture MIDI, Comping, Follow Actions) while making it **agentic-first**—every new musical capability ships with first-class MCP tools, reviewable A/B proposals, and a real multi-turn local/MCP AI co-producer.

---

## Implementation update · 2026-12-31

Slices 1 and 2 plus per-track telemetry are implemented on top of `51ed759`. See [Ask](../LOCAL_MODEL.md), [MCP](../MCP.md) and [Racks](../RACKS.md). Commit `bf2983c` records the first two slices. [Slice 3](../PERFORMANCE.md) adds custom drum pads, live Scale, Chord, Arp, Velocity, Pitch and Random devices, and Capture MIDI. Commit `be2739a` records Slice 3. [Slice 4](../ARRANGEMENT.md) adds one-level groups, bus analysis, clip launch modes, Follow Actions and MIDI take comping. Commit `47748f8` records Slice 4. Commit `9dc00e1` records the [five-style generator](../MATH_OF_MUSIC.md) for native Studio projects and reviewable full-song proposals. [Note Length and CC Control](../PERFORMANCE.md#shape-note-length-and-controllers) extend the live chain, MIDI export, Review and Ask. [Macro randomization](../RACKS.md#randomize-mapped-macros) adds per-knob exclusions, gain protection and seeded variations in Device, MCP and Ask. Commit `f886f6e` records Macro randomization. [Linked notifications](../MCP.md#live-updates) now cover briefs, project changes and review decisions. Ask receives the last decision in its next turn.

Commit `045f155` records linked notifications. [Piano Roll tools](../MIDI_FX.md#piano-roll-tools) cover the Phase B transformations and generators below. `apply_note_tool`, Review and `ModelPlan.note_tool` share one implementation. The native inspector uses the proposal worker and preserves the roll geometry.

### Editor references

Live 12 manual pages 300–302 show the Transform and Generate panels beside the note editor. Pages 313–335 cover individual operations. Tympanic keeps the selection or loop scope, parameter controls and preview in the existing left sidebar. The [Logic Piano Roll](https://support.apple.com/guide/logicpro/overview-lgcpa9111b0d/10.7/mac/11.0) and [Bitwig Inspector](https://www.bitwig.com/userguide/latest/operators/) also keep selected-note controls beside the editor. The [Pro Tools MIDI editor toolbar](https://apps.avid.com/ProToolsHelp/versioncurrent/enu/Content/Pro%20Tools%20Reference%20Guide/Part6_MIDI/MIDI_Editor_Window_Toolbar.htm) informed the decision to preserve direct drawing and navigation controls above the grid. Tympanic uses its existing A/B proposal model for audition and undo. These are native interpretations of the tools, with the available parameters documented in the MIDI guide.

## 1. Original baseline (historical)

- **Branch:** `feat/studio-automation-assistant` @ `a1e70ed` (clean working tree, zero leftover worktrees, nothing pushed yet).
- **Toolchain:** Blood `0.0.28`, `wgpu-native v29.0.1.1` (Vulkan), `blood check` ok, `blood lint` **0 findings**, **454/454** tests passing, release binary at `out/tympanic-studio`.
- **Reference manual (gitignored):** `ref/live12-manual-en.pdf` (Ableton Live 12 Reference Manual, 1,056 pages, 110 MB — use `pdftotext -f <start> -l <end> ref/live12-manual-en.pdf -` to inspect specific chapters).
- **What just landed in the latest pass:**
  - **Starter beat retired to real MIDI (`d81ae8f`):** Track 6 `Circuit drums` (`DeepCircuit`) is an editable MIDI drum track; `DRUMS ON` removed from transport (legacy saved projects with `drums_on: true` remain compatible).
  - **5-workspace navigation + compact parity (`d81ae8f`):** `Compose | Sound | Mix | Co-producer | Project` with remembered sub-views; `1024×720` keeps `Ghosts`, `EXPORT`, and sidebar clip tools intact.
  - **Local LLM JSON hardening + track-name/undo cleanup (`d81ae8f`):** Strips `<think>` blocks, fences, and prose in `daw/model.blood`; preserves custom track names on preset swap; removed dead per-track undo stacks.
  - **PipeWire bridge and playhead sync (`fb22f7a`)**. `native/live_audio.c` opens PipeWire's ALSA PCM in 128-frame chunks with a `libpulse-simple` fallback. [Output buffering](../STUDIO.md#sharing-audio-with-other-apps) defaults to 24 ms, with 8 ms available through `--low-latency`. Views use `visual_playhead_tick()` with the ring and backend delay.
  - **Ableton-style Loop Brace + `LOOP` toggle (`e8018b5`, `a1e70ed`):** Draggable left/right handles, middle slide, sweep, click-to-toggle, sub-bar tick-accurate looping, transport `LOOP` button, `Ctrl+L` loop-selection in Roll, smooth glitch-free live dragging during playback, and `.tympanic.json` persistence.

---

## 2. Hard Invariants to Keep

1. **Zero-alloc audio path:** No heap allocations, file I/O, JSON, or locks inside `render_block_interleaved` or any synth/insert/rack DSP loop (`@budget(max_heap_allocs: 0)`).
2. **Editable MIDI + human approval:** AI/MCP proposals stage on a private snapshot with A/B preview and single-step undo (`EditHistory`), never silently mutating the live mix without permission.
3. **Every feature ships with MCP + AI parity in the same slice:** No UI-only features—expose clean typed schemas in `daw/mcp_server.blood`, `daw/review_link.blood`, and `daw/model.blood` alongside the UI & DSP.
4. **Gates:** `blood check && blood lint` (0 findings) + `BLOOD_TEST_TIMEOUT_MS=120000 blood test` + `blood build --release -o out/tympanic-studio` + visual check via `out/tympanic-studio studio-shot` at both wide (`1320×820`) and compact (`1024×720`).

---

## 3. Ableton 12 Feature Parity Roadmap (from `ref/live12-manual-en.pdf` ToC)

### Phase A — Racks, Parallel Chains & Macro Variations *(Live 12 Ch. 26)*
*Highest-leverage creative jump: turns Tympanic's 5 synth engines + 23 inserts into modular instruments and parallel mix rigs.*
- **Audio Effect Rack:** Replace/upgrade flat 4-slot serial inserts with rackable parallel chains (e.g., Dry + Wet shimmer/distortion/band-split chains), each with chain gain, pan, mute, solo, and ordered inserts.
- **Instrument Rack:** Layer multiple engines on one MIDI track (e.g., `TympVA` sub + `TympWT` body + `TympModal` attack) with **Key Zones**, **Velocity Zones**, **Chain Selector** crossfades, and per-chain FX.
- **Drum Rack:** Per-pad synthesized voice (`TympDrums` / `TympFM` / `TympModal` / `TympWT`), per-pad insert slot, pad choke groups, and per-pad room/echo sends—wired directly into `Beats`.
- **Rack Macro Controls & Macro Variations (Snapshots):** 8–16 assignable macros per rack (multi-target mapping with min/max ranges and curve), plus **Variation Snapshots** (save, recall, rename, randomize, and morph between snapshots—automatable!).

### Phase B — Non-Destructive MIDI Device Chains & Generative Tools *(Live 12 Ch. 12, 31)*
*Upgrade the single track Arpeggiator into a full pre-instrument MIDI rack.*
- **Live MIDI FX Chain per track:** Composable, reorderable non-destructive MIDI processors before the synth: **Scale** (live constrain/fold), **Chord**, **Arpeggiator**, **Velocity**, **Note Length**, **Pitch**, **Random**, and **CC Control**—with one-click **Print MIDI chain**.
- **Piano Roll Transform & Generate Tools (Ch. 12):** Interactive previewable tools right in Piano Roll (`Strum`, `Ornament`, `Span/Legato`, `Time Warp`, `Rhythm/Euclidean`, `Seed`, `Stacks`) that respect key/scale awareness and undo cleanly.

### Phase C — Groups, Capture MIDI & Comping *(Live 12 Ch. 3.18, 18, 19, 21, 22)*
- **Group Tracks / Sub-buses:** Folder tracks that sum child tracks through shared group inserts, sends, fader, solo/mute, and collapsible Arrange rows (e.g., Drum Bus, Lead Bus, Pad Bus).
- **Capture MIDI (Ch. 3.18):** Always-on rolling ring buffer of live keyboard/MIDI controller input while stopped or playing without Record armed—hit `Ctrl+Shift+C` to drop what you just played straight onto the track (auto-detecting tempo if project is empty).
- **Take Lanes & Comping (Ch. 22):** Loop-recording creates stacked take lanes on a track; audition lanes and swipe-select the best phrases into the main clip.
- **Bounce / Freeze Track (Ch. 21):** Render heavy tracks/groups to lossless internal audio buffers or stems on demand.

### Phase D — Session / Clip Launcher Depth & Browser/Expression *(Live 12 Ch. 4, 13, 16, 17, 28)*
- **Clip Launch Controls & Follow Actions (Ch. 17):** Launch quantization (1/4, 1 bar, 2 bars, Legato), clip launch modes, and programmable Follow Actions (Next / Prev / First / Random / Any after N bars).
- **Per-Clip Envelopes & Unlinked Loop Lengths (Ch. 28):** Polymetric clips and per-clip modulation envelopes.
- **Browser Tags, Collections & Sound Similarity (Ch. 4):** Multi-tag filtering, color Collections, and timbral similarity search across factory + user sounds/racks.
- **MPE Per-Note Expression & Tuning Systems (Ch. 13, 16):** Per-note pitch bend/slide/pressure lanes in Piano Roll + `.scl` microtonal tuning tables.

---

## 4. Bringing MCP & AI Co-Producer Up to Snuff (Agentic-First)

### Immediate Catch-Up Gaps (fix first!)
1. **Expose the new Loop Brace to MCP & Local Model:**
   - Add `loop_enabled`, `loop_start_tick`, `loop_end_tick` to `SessionInfo`, `SessionArgs` (`set_session`), `ModelInput`, and `ModelPlan` so agents can set sub-bar loops and toggle `LOOP`.
2. **In-App MCP & Local Model Configuration (no CLI flags required):**
   - Let users toggle `--mcp-review` / `--mcp` socket directly from Studio's Co-producer / Project panel (with one-click copy of the MCP client config & live connected-client status).
   - Add an in-app **Local Model picker** (auto-query `GET http://127.0.0.1:<port>/v1/models` or Ollama `/api/tags`, pick model + port in the UI instead of restarting from terminal).
3. **Real Local Model Testing + Multi-Turn Co-Producer (`daw/model.blood`):**
   - Evaluate and tune against **real local models** (Ollama: Qwen, Gemma, DeepSeek, Llama), not just the Python stub!
   - Replace the single-shot giant-schema JSON prompt (currently dumping all 23 inserts + 64 notes every turn) with a **compact multi-turn + tool-calling loop** (conversation memory across turns, on-demand read tools like `list_notes`/`get_inserts`/`get_rack`, streaming token status in the UI instead of blocking silently for 20s+).

### Agentic Superpowers Paired with Ableton Parity
4. **First-Class Rack, Macro & Variation MCP Tools:**
   - `get_rack` / `set_rack` / `add_rack_chain` / `set_chain_zones`
   - `map_macro` / `set_macro` / `save_macro_variation` / `recall_macro_variation` / `morph_variations`
   - `set_macro_randomization` / `randomize_macros`
   - Imagine asking the co-producer: *"Layer a warm FM pluck over this pad, split below C3 to a mono sub, add a parallel shimmer chain, and save 3 Macro Variations for Verse / Chorus / Breakdown."* — staged as a single A/B-previewable, one-undo proposal!
5. **First-Class MIDI Chain, Group & Take MCP Tools:**
   - `get_midi_fx` / `set_midi_fx` / `generate_midi` / `transform_midi`
   - `create_group_track` / `set_track_group` / `capture_midi` / `list_takes` / `comp_takes`
   - `set_clip_follow_action` / `find_similar_sounds`
6. **Perceptual Audio / Spectral Telemetry for AI & MCP:**
   - Add `analyze_track_spectrum` (6-band spectral energy, centroid, crest factor, stereo width, transient density per track/bus) and include compact summaries in `inspect_arrangement` / `ModelInput` so agents can reason about *actual timbre and mix translation* rather than guessing from MIDI notes alone.
7. **Live MCP Event Notifications** (implemented)
   - Linked clients subscribe to `notifications/resources/updated` for the session, brief, arrangement and master. Keep this opt-in. Playback frames and meters stay off the notification path.

---

## 5. Recommended Execution Order for the Next Thread

1. **Slice 1 — AI/MCP Foundation Catch-Up:** Expose `loop_enabled`/`loop_start_tick`/`loop_end_tick` in MCP + Model; add in-app Model picker (auto-discover local models) + MCP socket toggle; convert `Ask` to a multi-turn conversation + streaming/compact context and test live against a real local Ollama model.
2. **Slice 2 — Audio Effect & Instrument Racks + Macros + Variations (DSP + UI + MCP + Model):** Zero-alloc parallel rack chains, key/velocity zones, 8 assignable macros, and Variation Snapshots—wired simultaneously into Device view, automation lanes, MCP tools, and Co-producer proposals.
3. **Slice 3 — Drum Rack + MIDI FX Chain + Capture MIDI:** Upgrade `Beats`/kits to per-pad Drum Rack voices/chokes/sends, add composable live MIDI FX chain (Scale/Chord/Arp/Velocity/Random), and add always-on Capture MIDI (`Ctrl+Shift+C`).
4. **Slice 4 — Group Tracks + Spectral Track Telemetry + Follow Actions + Comping:** Bus grouping in Mixer/Arrange, per-track spectral telemetry for AI mixing, Clip Launcher Follow Actions, and Take Lanes.
