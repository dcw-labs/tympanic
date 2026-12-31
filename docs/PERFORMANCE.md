# Live MIDI, Drum Rack and Capture MIDI

## Keep a phrase you just played

Open **Perform** with **Ctrl+M** and play on the computer keyboard, screen keys or a connected [MIDI input](MIDI_PORT.md). With Record off, click **Capture** or press **Ctrl+Shift+C**. The number on the button counts available notes. The captured notes are selected for editing. Undo removes the whole pass, including any tempo or song-length change.

Studio remembers up to 256 note attacks from the last 30 seconds in memory. Playing on another track or starting a new phrase in a different transport state starts a fresh buffer. The buffer holds source notes before the live devices. Use Record for controllers and pedal automation. Project saves and recovery files exclude the buffer. Capture leaves the buffer available, so invoking it twice can double the notes.

- During playback, onsets use latency-compensated song positions. Repeated loop passes can overlap.
- While stopped, the first key starts at the playhead. Later attacks use elapsed time. In an empty project with constant tempo, play three or more steady pulses to estimate BPM. Studio ignores very close chord attacks, checks the consistency of the intervals and folds the median pulse into 80–180 BPM. An ambiguous rhythm can yield half or double the intended tempo. Existing music keeps its tempo.
- Studio extends the song if needed, up to 64 bars. An out-of-range capture or full track fails as one edit.

## Build a live chain

Choose **Perform → MIDI FX**. Add **Chord**, then **Arp**. Hold one note. The arpeggiator now alternates the original note and its fifth. Select Chord and move it right with **>**. Each arpeggiator step now plays both notes together. Click the selected device's **On** button to bypass it.

The chain runs left to right with up to eight devices. **Print to notes** replaces the track's source notes with the output and clears the chain. Undo restores both. Printing refuses hidden material, an empty output or more than 4,096 notes. MIDI export renders the devices without changing the project.

| Device | What it does |
| --- | --- |
| Scale | Folds notes outside the selected major or natural minor scale down to the next scale tone. The root is a pitch class from 0 for C through 11 for B. |
| Chord | Adds a second voice at the chosen signed interval of 1–24 semitones. Stack up to three Chord devices. |
| Arp | Uses the track's [arpeggiator](MIDI_FX.md#live-arpeggiator). One clock serves the chain. Select **Edit arpeggiator** for timing, order and step controls. |
| Velocity | Adds a signed offset up to 126 and limits the result to 1–127. |
| Random | Shifts each note within a radius of 0–24 semitones. The seed, pitch and onset determine the result. Live keys use the strike sequence. |
| Pitch | Transposes up or down by up to 24 semitones. |

Transformed pitches outside 24–108 drop out. Kit tracks use 35–81. Devices before Arp shape the held chord at each step. Devices after it shape each generated note. Printing from either the Arp panel or the MIDI FX panel commits the whole chain.

## Customize a drum pad

Select a kit in **Beats** and click a row label, then **Drum Rack**. Use the arrows to choose the pad's instrument and **Play** to set its output pitch. Set gain, an insert and independent Room and Echo sends. Assign the same nonzero **Choke** number to two pads to cut the previous hit when the other sounds. For example, put 42 and 46 in group 1. **Reset pad** restores the shared kit voice.

Up to 16 of the 47 GM rows can have independent voices per kit. A custom pad defaults to the factory version of the track's kit. Unassigned pitches retain the shared patch. Each custom pad feeds the track before its parallel rack and serial inserts. The extra sends tap the pad after its own insert, before the shared effects, and follow the track level, pan and mute. Switching to a melodic track sound leaves the pad assignments dormant.

## MCP and local proposals

Read `get_midi_fx`, `get_drum_rack` or `get_capture_midi` with a zero-based `track_idx`. The capture read reports availability without returning the buffered performance. The four edits below support [Review](MCP.md) via `describe_edit` and `propose_edits`. The local model uses the same ordered entries in `performance` and can read `performance_help`.

- `set_midi_fx` replaces `devices`. Each entry accepts `kind`, `amount`, `minor`, `seed` and `bypass`. Include an `arp` entry at the desired position to enable the clock. The optional top-level `arpeggiator` supplies its timing settings.
- `print_midi_fx` takes just `track_idx`.
- `set_drum_pad` replaces one `pad`. Omit `preset` for the factory kit or use a zero-based `list_library` index. The optional `insert` accepts a native kind, bypass and four normalized parameters. Use `remove: true` with the pad pitch to reset it.
- `capture_midi` accepts optional `seconds` from 1 to 30, `start_tick` to relocate the first note and `detect_tempo` to control estimation. Studio snapshots the buffered keys when it queues the proposal. The artist can keep playing during review.

Example ordered edits for the starter project after playing on track 4

```json
[
  {"tool":"capture_midi","arguments":{"track_idx":3,"seconds":8}},
  {"tool":"set_midi_fx","arguments":{"track_idx":3,"devices":[{"kind":"chord","amount":7},{"kind":"arp"},{"kind":"velocity","amount":-10}]}},
  {"tool":"set_drum_pad","arguments":{"track_idx":5,"pad":{"pitch":46,"choke":1,"send_room":0.25,"insert":{"kind":"Tape"}}}},
  {"tool":"set_drum_pad","arguments":{"track_idx":5,"pad":{"pitch":42,"choke":1}}}
]
```
