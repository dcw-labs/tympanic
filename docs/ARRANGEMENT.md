# Group tracks, clip launching and comping

## Group tracks

In **Mix → Mixer**, select an instrument with **FX** and click **+ Group**. Studio adds a group strip and routes that instrument to it. On another instrument, click **Out** to cycle through the available groups and Main. Use **Fold group** in Arrange to hide the members. The group row shows the bars occupied by its members. Deleting a group returns its members to Main. Moving strips preserves the routing.

Each child feeds the group after its own inserts, level and pan. Audio effect chains, four inserts, automation, fader, pan and sends on the bus process the sum. Soloing a child opens its path through the group. Soloing the group opens its children. Group mute silences the inputs, including their sends. Child sends still go directly to the shared returns, independently of the group fader.

A group occupies one of the 16 strips. Routing is one level deep. Keep MIDI, instrument layers and external compressor key sources on instrument strips. A group compressor can listen to an instrument. Spectrum analysis can inspect each member and the post-fader bus separately. [Stem export](STEMS.md) prints the group and omits its children so the sum stays correct.

## Clip launcher

Click a [clip](CLIPS.md) to select its track and source bar. Use the bottom controls to cycle through modes, actions and delays. Editing a rule ends the current audition. Launch again to use the rule.

- **Legato** keeps the loop phase. **Trigger** starts at the beginning of the source when launched. **Toggle** stops the selected clip on the next click. **Gate** follows a held pointer. The launch grid also governs the stop.
- **1/4** waits for a quarter note. **Beat** follows the conductor's beat grouping. **Bar**, **2 bars** and **Loop** wait for the corresponding boundary, with the loop end as the latest launch point.
- Each source bar has a saved rule. **Next**, **Prev** and **First** navigate columns at the current cell length. **Random** avoids the current column when possible. **Any** includes it. **Stop** silences the row. Empty cells count. A destination's own rule takes over. Automatic transitions use the loop phase.
- A delay counts 1–64 bars from launch, including across loop wraps. It measures each bar in ticks using the meter at the start of that interval. The player prepares destinations before the first callback and rejects banks exceeding 131,072 additional note and controller events.
- Printing uses the currently selected source on each row for the whole bar range. It does not transcribe a performance of Follow Actions. Rules stay attached to absolute source bar numbers.

## Recording and comping

1. Set a loop, select an instrument and open **Sound → Perform**. Click **1 pass** to cycle through the available pass counts. Single-pass recording retains its usual punch and **Paste last take** behavior.
2. For 2–8 passes, recording starts at the exact loop start. Count-in runs once. A key held across the wrap is split between lanes. **Keep take**, **Stop**, Space or R keeps the passes so far, including a partial final pass. **Discard** or Esc drops the recording.
3. Each nonempty pass saves raw notes and captured controller points, up to eight lanes per track. The last nonempty pass goes onto the score with the chosen Overdub, Replace and Snap settings. If a protected envelope or a full score blocks that edit, the raw passes remain available. Undo removes the recording as one edit.
4. Open **Takes**. Click ▶ to audition a whole lane or drag across a phrase in either direction. Each row spans its own recorded interval. Compare **A** and **B**, then **Keep phrase** or **Cancel**. Keep multiple phrases in succession to build a comp. Delete removes a lane and leaves the score intact.
5. The selection includes its left tick and excludes its right tick. Notes crossing the boundary retain their outside pieces. Controller curves take over from the first recorded point in scope. A controller-only pass leaves the notes alone. The original performances keep their absolute tick positions when editing song time.

This records MIDI and controllers. There is no audio-file take lane.

## Agent access

All indices are zero based. `session_info` exposes `bus`, `folded`, `group`, `take_count` and `follows`. `get_clips` includes saved rules. `list_takes` returns raw lanes for a `track_idx`. `analyze_track_spectrum` accepts a bus index. For live recording, full-access desktop clients can use `record_midi` with `{"action":"start","settings":{"passes":3}}`. Status includes `pass_number`.

Review clients can read these musical details and use `describe_edit` for the commands below. Send the array as `edits` in a revision-checked `propose_edits` request. In Ask the same array goes under `arrangement` in a ModelPlan. The model can read `arrangement_help`, `get_clips` and `list_takes` before proposing edits. The model's take summary includes up to 24 notes per pass and omits controller points.

For a six-track song, this creates strip 6, adds a second member and configures a cell.

```json
[
  {"tool":"create_group_track","arguments":{"name":"Rhythm","members":[0]}},
  {"tool":"set_track_group","arguments":{"track_idx":5,"group_idx":6}},
  {"tool":"set_group_fold","arguments":{"track_idx":6,"folded":true}},
  {"tool":"set_clip_follow_action","arguments":{"track_idx":5,"rule":{"start_bar":0,"mode":"legato","action":"next","after_bars":2}}}
]
```

To route directly to Main, set `group_idx` to -1. To clear a rule use `off` and `legato`. The following edit takes only notes from lane 1. Omit the endpoints for the entire lane. `delete_take` takes just `track_idx` and `take_idx` and renumbers subsequent lanes.

```json
{"tool":"comp_takes","arguments":{"track_idx":3,"take_idx":1,"start_tick":480,"end_tick":960,"controllers":false}}
```
