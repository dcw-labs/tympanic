# Drawing automation

Press **A** in Piano Roll or **Arrange → MIDI**, pick a lane or right-click a knob. **X** expands the roll. Available lanes include volume, pan, expression, bend, modulation, sustain, channel pressure, two sends, five synth controls, four device effects, eight macros and four controls per loaded insert. A [parallel rack](RACKS.md) adds R1–R8, Select for the chain selector and Morph for saved variations.

- Click to add a point. Drag to adjust its time and value. Use **,** and **.** to step through points, arrows to nudge, Delete or right-click to remove. The curve button cycles the selected point’s outgoing segment through linear, hold, smooth, ease-in and ease-out.
- **B** toggles freehand drawing. **Snap** follows the current grid inside each bar. **P** captures the current value at the playhead, including a learned [MIDI control](MIDI_PORT.md).
- **Shapes** opens a second toolbar. Pick Line, Smooth, Sine, Tri, Saw, Pulse or Stairs and drag between the two corners of the desired envelope. The horizontal distance sets the duration and the two heights set the extremes. Use **−** and **+** for 1–64 cycles or steps. Line and Smooth always make a single ramp.
- **Range** selects time without writing. **Loop** selects the current loop. **Copy** captures the selected curve. **Paste** writes it at the playhead, including on another track or lane. **Dup** repeats it immediately, **Flip** inverts the values, **Rev** runs it backwards and **Reset** returns the selection to its base value.
- **Read** toggles playback of the lane. **Clear** removes the whole envelope. Each gesture or edit is a single undo step.

Times are absolute 480 PPQN ticks. Ranges include their start and exclude their end. Drawing a shape or pasting punches back into the previous envelope at the end. New lanes use the underlying knob value outside the drawn range. Cutting a nonlinear segment approximates only the cut part with up to 32 straight segments. Zooming out hides crowded handles without removing points.

## Record a mixer pass

In **Mixer**, click **Automation** or press **T** to cycle through **Read**, **Touch** and **Latch**. Start playback and drag a strip's fader, pan, Room, Echo or an insert knob. These modes work on one control at a time. Stopped edits and the shared returns adjust base values.

| Mode | What happens |
| --- | --- |
| Read | Play existing automation. Drag to change the underlying setting. |
| Touch | Write while dragging. Release to return to the old curve over 30 ms. |
| Latch | Keep writing the last value after release. Grab it again or choose **Finish**. |

**Esc** cancels the current pass. Stop, the loop boundary or a new edit finishes it. Leaving Mixer returns to Read. Right-click the control to see its lane in Roll. Previously disabled lanes must be enabled before recording. A full lane rejects the entire pass. **Ctrl+Z** restores the previous envelope.

The visible playhead follows Studio’s render clock. The monitor borrows the touched control for each audio block and gives it back to live MIDI afterward. Recording MIDI controllers in **Perform** uses the separate [MIDI input path](MIDI_PORT.md).

## MCP

Use `get_automation` to inspect a track. `set_automation` replaces one lane or merges explicit points. `draw_automation` writes a shape. Both work inside `propose_edits` for A/B review. The same shape format is available to the optional [local model](LOCAL_MODEL.md).

```json
{
  "track_idx": 0, "target": {"control": "expression"},
  "start_tick": 1920, "end_tick": 3840,
  "form": "sine", "cycles": 4, "from_value": 0.4, "to_value": 0.9
}
```

Values are normalized to 0–1. Fader unity is 0.8. Pan and pitch bend center at 0.5. Sustain switches at 0.5. Insert slot indices are `4 * device + knob`, both zero-based. Envelopes are limited to 4,096 points per lane and 16,384 per track. An over-capacity gesture leaves the original envelope intact.
