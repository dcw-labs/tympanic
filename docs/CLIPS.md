# Clip launcher

Open **Arrange → Clips** or press **Ctrl+Shift+G**. Choose a loop in Arrange first. The launcher reads the existing notes and envelopes. No audio clips or external assets are involved.

- Choose **1, 2, 4 or 8 bars** per column. Click a tile to repeat its phrase on one track. Click a column header for the whole scene, including its rests. A dash means no notes in that cell. A named marker at the column start appears in the heading.
- The first launch starts at the loop brace. While playing, **Now**, **Beat**, **1/4**, **Bar**, **2 bars** and **Loop** choose when changes land. Green marks active clips. Gold marks the queued change. Select more cells before the boundary to launch them together. **Cancel** keeps the current mix.
- **Song** follows the original arrangement on that row. **Stop clip** silences the sequenced notes there. The starter drum track is normal MIDI, so it follows the song like every other row.
- **Notes + lanes** follows the clip's automation. **Notes only** leaves the destination envelopes in place. The first lane is drawn over the notes. Instruments, inserts, MIDI effects and mixer settings stay on their tracks.
- **Song** (A) auditions the original arrangement. **Clips** (B) returns to the active clips. **Backspace** resets every row. **Esc** returns to Arrange.

By default, playback stays aligned to the loop start. A scene change halfway through a two-bar phrase enters the second bar. Clip durations follow the source meter in ticks. A 7/8 clip can repeat against a 4/4 clip under the destination tempo map. A partial last cell wraps at song end. Notes crossing an edge are clipped to the cell. The song loop cuts off any partial final repeat.

Set the selected source’s [launch mode and Follow Action](ARRANGEMENT.md#clip-launcher) along the bottom edge.

## Keep a mix

Use **Insert after loop** to create a new section with the loop's meter, tempo changes and markers. Later material shifts right. **Replace loop** writes in place. The original tracks feed every cell, so one print cannot change another cell's source. Both actions are one undo step. The project limit is 64 bars.

Live selections are temporary. Leaving the launcher, recording or editing the project ends the audition. Save, export, analysis and recovery use the underlying arrangement. Print first to keep the mix.

## MCP

Use `get_clips` with `{"clip_bars":1}` to see the columns, note counts, active choices and queued launch. A linked full-access client can use `launch_clips` with the following arguments.

```json
{
  "mix": {
    "clip_bars": 1,
    "automation": true,
    "sources": [{"track_idx": 0, "start_bar": 2}, {"track_idx": 1}]
  },
  "quantize": "bar"
}
```

The first track repeats bar three. The second stops its sequenced notes. Other tracks follow the arrangement. An empty `sources` list returns to the song. Use `print_clips` with the same `mix` and `new_section: true` to insert, or `false` to replace. A [review client](MCP.md) can inspect clips and propose a print for approval.
