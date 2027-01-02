# Chords in Studio

**Ctrl+H** opens **Co-producer → Chords**. The chart at right shows two cells per bar. Gold marks a pinned symbol or rest. Cyan is the harmony estimated from audible pitched notes. Click a cell to hear and edit that half.

1. Choose **Whole**, **First** or **Second**. The split follows the nearest beat boundary to mid-bar. In 7/8 grouped 2+2+3, the second cell begins after four eighths.
2. Try the seven in-key pads. Switch between triads and sevenths, or choose any root, quality and bass. Matching the bass to the root removes a slash bass. **Hear** plays a short synthesized electric piano voicing. Turn off **Auto listen** for quiet editing.
3. **Pin** or **Enter** saves the chord. **Rest** leaves space in future parts. **Auto** or **Delete** clears the instruction and restores estimation. **Advance** steps after writing. Arrow keys move the target and **Seek** moves the transport.
4. Stage **Bass**, **Keys** or **Bass + keys**. Compare the proposal with the original, then apply or reject. An empty project needs only a few pinned chords to get started. An answering melody requires a source phrase.

Pins guide future MIDI generation. Existing notes and exported audio stay unchanged until a part is applied. The Studio project stores pins with the bar and half, so changing meter moves the split. Whole-song time edits carry the chart. A single-track edit leaves it alone. A Standard MIDI file exports the resulting notes, without Studio's editable chart.

## Assistant access

MCP `inspect_arrangement` returns the two chord names, pin flags and exact split tick for each requested bar. `edit_chords` sets both halves when `half` is omitted. The same command works inside `propose_edits`.

```json
{
  "changes": [
    {"bar": 0, "symbol": "Ebmaj7/G"},
    {"bar": 1, "half": 0, "symbol": "Gsus4"},
    {"bar": 1, "half": 1, "symbol": "rest"},
    {"bar": 2, "symbol": "auto"}
  ]
}
```

Bars and halves are zero-based. A batch covers 1–128 changes and cannot address a cell twice. The local chat planner may propose up to 16 changes in the request range and cannot replace a pin. Review shows both halves of each changed bar.

The parser accepts major, minor, suspended, augmented and diminished triads, sixths, sevenths and slash chords. Use `dim` for a diminished triad and `dim7` for the fully diminished seventh. Earlier builds treated both as `dim7`. Use `M7` or `maj7` for major seventh and `m7` for minor seventh. Unicode sharps and flats are stored as `#` and `b`.
