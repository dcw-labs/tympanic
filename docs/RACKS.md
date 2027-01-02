# Parallel racks and macro variations

Select a track and open **Sound → Device → Rack**. Try layering a quiet FM attack over a sustained pad.

1. Click **+ Instrument**. On an empty rack this keeps the original sound on **Dry** and adds a MIDI layer at half gain. Choose its preset, then narrow the key or velocity range to hear the attack only on higher or harder notes. Solo the layer to check the split.
2. Choose **+ Audio** for another copy of the original stereo instrument. Choose an insert slot and cycle the effect. Reduce gain before summing several copies. Each chain has its own balance, mute, solo and up to four serial effects. The sum feeds the regular track inserts, fader and sends. Bypassing the rack plays the original track.
3. Select a chain, pick **M1** and **Gain** in Mapping, then click **Map**. Choose a second destination and **Invert** to move it in the opposite direction. A knob can control several destinations. Each destination has one owner. Click **Unmap** to release it.
4. Turn M1 down, type a name and **Save**. Turn it up and save another name. Saving the same name replaces that snapshot. Cycle the saved names to recall or rename one. A variation stores the eight macro values. Changes to routing, zones, effects and mappings affect every variation.
5. Drag **Morph** or right-click it to draw an [automation lane](AUTOMATION.md). Positions are spaced evenly in save order. With three snapshots, 0 plays the first, 0.5 the second and 1 the last. Use a Hold segment for a jump. Individual macro lanes override the morph for those knobs. Live input takes priority.

The chain selector covers 0–127. Each chain plays inside its inclusive selector zone, with optional linear fades at either edge. Set opposite fades across the same overlap to crossfade two chains. MIDI layers also filter note-on by pitch (0–127) and velocity (1–127). Shared audio chains have already received the mixed notes and only use the selector.

## Randomize mapped macros

Map M1 to the layer's gain and M2 to its pan. The **Vary** row shows only mapped macros. Highlighted buttons move when you click **Randomize**. M2 starts on. M1 stays fixed because even one chain gain mapping protects the whole knob. Click M1 to opt in or M2 to exclude it. The project saves these choices. **Defaults** restores automatic protection for all eight slots.

**Amount** cycles through 25%, 50%, 75% and 100%. At the initial 50%, each eligible knob moves halfway from its stored value toward a random target. Each click uses a new seed shown in the status line. Randomizing leaves existing snapshots untouched.

Use **Randomize + save** to store the result as one undoable edit. Type a new variation name or leave the field empty for a free numbered name. A duplicate name or a full set of 16 variations leaves the rack unchanged. Adding a snapshot redistributes the positions along Morph. Existing automation points stay in place, and active automation can override the stored values during playback.

## Agent controls

Read `get_rack` with a zero-based `track_idx`. The project stores up to four chains, eight macro values, 64 mappings and 16 variations per track. `set_rack` replaces the full configuration, so pass back any fields you want to keep. An empty rack passes the original sound through. For an instrument split with no original sound, specify only preset chains.

Use [review access](MCP.md) to look up each edit with `describe_edit` and include it in `propose_edits`. The local model accepts the same ordered edits in its `racks` array. For example, on an empty rack on track 4, the following steps keep the original sound, add a layer and save two different levels.

```json
[
  {"tool":"add_rack_chain","arguments":{"track_idx":3,"chain":{"name":"Attack","preset":8,"gain":0.25}}},
  {"tool":"set_chain_zones","arguments":{"track_idx":3,"chain":1,"zones":{"velocity_low":80}}},
  {"tool":"map_macro","arguments":{"track_idx":3,"mapping":{"macro_idx":0,"chain":1,"target":"gain","min":0.1,"max":0.5,"curve":"smooth"}}},
  {"tool":"save_macro_variation","arguments":{"track_idx":3,"name":"Soft"}},
  {"tool":"set_macro","arguments":{"track_idx":3,"macro_idx":0,"value":1}},
  {"tool":"save_macro_variation","arguments":{"track_idx":3,"name":"Bright"}},
  {"tool":"recall_macro_variation","arguments":{"track_idx":3,"name":"Soft"}}
]
```

- Chain `preset` is a zero-based `list_library` index. Omit it for shared stereo audio. Gain ranges from 0 to 2 and pan from −1 to 1. Each insert takes a native `kind`, optional `bypass` and four normalized `params` or factory defaults.
- `set_chain_zones` replaces the zone. Supply `key_low`, `key_high`, `velocity_low`, `velocity_high`, `select_low`, `select_high`, `fade_in` and `fade_out` as needed. Omitted limits use the full range. The two fade lengths together must fit in the selector span.
- `map_macro` accepts `gain` or `pan` at slot 0, `synth` slots 0–4 and `fx` slots 0–3 on instrument layers, or `insert` at slot 4 × insert index + knob index. Normalized min and max can be reversed. Mapped gain covers 0–1×, pan covers left to right. Curves are `linear`, `hold`, `smooth`, `ease_in` and `ease_out`. Set `remove` on the edit to unmap.
- `morph_variations` sets the current values between any `from_name` and `to_name` with `amount` from 0 to 1. For playback, use the `variation`, `chain_selector` and `rack_macro` (slot 0–7) lane targets. The instrument's existing `macro` lanes remain separate.

With M1 on gain and M2 on pan, the artist can ask to lock M1 even if its mapping changes later, then try a subtle change to M2. Propose the two edits together.

```json
[
  {"tool":"set_macro_randomization","arguments":{"track_idx":3,"macro_idx":0,"mode":"exclude"}},
  {"tool":"randomize_macros","arguments":{"track_idx":3,"seed":73,"amount":0.25,"save_as":"Bridge"}}
]
```

The `randomization` field in `get_rack` lists modes in order from M1 to M8. Use `auto` for gain protection, `include` to opt in even with gain mappings or `exclude` to hold a knob fixed. Unmapped macros never move. Keep existing modes unless the artist asks to change them.

`randomize_macros` requires an unsigned 32-bit seed. The same seed gives each slot the same target, independent of the other slots' modes. The optional `amount` must be greater than 0 and at most 1. It defaults to 1. Omit `save_as` to change only the current values. A/B and Apply use the same proposed values.

## Listen before proposing an edit

Call `analyze_track_spectrum` with optional `track_idx`, `start_bar` and `bars`. Omit the track to compare the same range across all strips. The offline render measures post-fader audio before shared returns and mastering. The most recent result appears in `inspect_arrangement` and local model context for the same committed revision and bar range.

`energy_fraction` splits stereo power at 80, 250, 500, 2000 and 6000 Hz. Compare relative energy alongside `rms_dbfs`, `centroid_hz` and `crest_db`. `stereo_width` is the ratio of side to total RMS. `transients_per_second` estimates attacks from rising window energy. Silence returns −120 dBFS and zero descriptors. Similar band totals can come from notes at different times. Check simultaneous masking with `analyze_mix` and audition the proposal.
