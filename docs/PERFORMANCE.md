# Live MIDI, Drum Rack and Capture MIDI

## Keep a phrase you just played

Open **Perform** with **Ctrl+M** and play on the computer keyboard, screen keys or a connected [MIDI input](MIDI_PORT.md). With Record off, click **Capture** or press **Ctrl+Shift+C**. The number on the button counts available notes. The captured notes are selected for editing. Undo removes the whole pass, including any tempo or song-length change.

Studio remembers up to 256 note attacks from the last 30 seconds in memory. Playing on another track or starting a new phrase in a different transport state starts a fresh buffer. The buffer holds source notes before the live devices. Use Record for controllers and pedal automation. Project saves and recovery files exclude the buffer. Capture leaves the buffer available, so invoking it twice can double the notes.

- During playback, onsets use latency-compensated song positions. Repeated loop passes can overlap.
- While stopped, the first key starts at the playhead. Later attacks use elapsed time. In an empty project with constant tempo, play three or more steady pulses to estimate BPM. Studio ignores very close chord attacks, checks the consistency of the intervals and folds the median pulse into 80–180 BPM. An ambiguous rhythm can yield half or double the intended tempo. Existing music keeps its tempo.
- Studio extends the song if needed, up to 64 bars. An out-of-range capture or full track fails as one edit.

## Hum a melody

With **Perform** open, click **Enable hum** in the **Hum to MIDI** section. The microphone opens only when you enable it and closes on disable, disconnect or app exit. Humming drives the selected track through the same live-key path as MIDI controllers, so it auditions the instrument, feeds **Capture**, and records into **Take Lanes**. **Disable hum** and **All notes off** release any held hum note immediately.

- The **Level** meter shows the live input and its gold tick marks the noise gate. **Noise gate** raises the RMS threshold to reject room noise. Higher **Sensitivity** needs fewer confirmations before a note starts. Brief clicks and breath noise do not open a note.
- **Scale snap** folds detected pitches to the project's active key and mode. **Expression** switches between **Notes only** and **Notes + Bend + CC11**, which follows vibrato and glides on the pitch wheel and vocal volume on CC11. At release, bend returns to center and CC11 to full expression. Existing automation then takes over. Held values carry across the count-in and each take boundary.
- The live note readout shows the detected pitch and cents. With scale snap on, the arrow shows the sounding scale note. Live microphone state, buffers and preferences stay out of the project document, undo history and recovery files.

## Build a live chain

Choose **Perform → MIDI FX**. Add **Chord**, then **Arp**. Hold one note. The arpeggiator now alternates the original note and its fifth. Select Chord and move it right with **>**. Each arpeggiator step now plays both notes together. Click the selected device's **On** button to bypass it.

The chain runs left to right with up to eight devices. **Print chain** replaces source notes with the output, writes controller values to editable lanes and clears the devices. Undo restores all three together. Printing refuses hidden material, an empty output or more than 4,096 notes. MIDI export renders the devices without changing the project.

| Device | What it does |
| --- | --- |
| Scale | Folds notes outside the selected major or natural minor scale down to the next scale tone. The root is a pitch class from 0 for C through 11 for B. |
| Chord | Adds a second voice at the chosen signed interval of 1–24 semitones. Stack up to three Chord devices. |
| Arp | Uses the track's [arpeggiator](MIDI_FX.md#live-arpeggiator). One clock serves the chain. Select **Edit arpeggiator** for timing, order and step controls. |
| Velocity | Adds a signed offset up to 126 and limits the result to 1–127. |
| Random | Shifts each note within a radius of 0–24 semitones. The seed, pitch and onset determine the result. Live keys use the strike sequence. |
| Pitch | Transposes up or down by up to 24 semitones. |
| Note Length | Sets a fixed beat duration, scaled by a gate percentage. |
| CC Control | Supplies a starting value for mod wheel, expression, sustain, channel pressure or pitch bend. |

Transformed pitches outside 24–108 drop out. Kit tracks use 35–81. Devices before Arp shape the held chord at each step. Devices after it shape each generated note. Printing from either the Arp panel or the MIDI FX panel commits the whole chain.

## Shape note length and controllers

For short eighths, add **Note Length**, click the division until it reads **1/8** and set **Gate** to **50%**. A 240-tick eighth now sounds for 120 ticks. Use the first minus and plus buttons for single ticks. Gate changes in five-point steps. The device follows tempo changes. A short tap can ring out and a held key can stop early. Recording and Capture keep the actual key presses.

Before **Arp**, Note Length determines how long an input belongs to the held chord. After **Arp**, it sets the output gate up to the next step. The last active Note Length on each side wins. When Arp is off, the last active length applies to the whole chain. This version triggers on note-on and uses beat time. Millisecond timing, release triggers and latch are outside this implementation.

Click **CC Control** and cycle the destination with the leftmost parameter button. Fine adjustments change the value by one and coarse adjustments by eight. Sustain has a pedal toggle. Pitch bend is centered at 64. The last active device for a destination supplies its base value. An enabled automation lane overrides it during playback. A live controller takes priority over both. Print preserves enabled curves and refuses to overwrite a disabled curve. Export includes the resulting MIDI events. These controls feed Studio instruments and MIDI files. External hardware output and arbitrary CC assignments are outside this implementation.

## Customize a drum pad

Select a kit in **Beats** and click a row label, then **Drum Rack**. Use the arrows to choose the pad's instrument and **Play** to set its output pitch. Set gain, an insert and independent Room and Echo sends. Assign the same nonzero **Choke** number to two pads to cut the previous hit when the other sounds. For example, put 42 and 46 in group 1. **Reset pad** restores the shared kit voice.

Up to 16 of the 47 GM rows can have independent voices per kit. A custom pad defaults to the factory version of the track's kit. Unassigned pitches retain the shared patch. Each custom pad feeds the track before its parallel rack and serial inserts. The extra sends tap the pad after its own insert, before the shared effects, and follow the track level, pan and mute. Switching to a melodic track sound leaves the pad assignments dormant.

## MCP and local proposals

Read `get_midi_fx`, `get_drum_rack`, `get_capture_midi` or `get_hum_input` with a zero-based `track_idx` where required. The capture read reports availability without returning the buffered performance, and `get_hum_input` reports microphone state, level, detected note and settings without audio buffers. The four edits below support [Review](MCP.md) via `describe_edit` and `propose_edits`. The local model uses the same ordered entries in `performance` and can read `performance_help`.

Full access can call `set_hum_input` to change `noise_gate`, `sensitivity`, `scale_snap` or `expression` (`notes` or `expressive`). It never opens the microphone and does not edit project history; the desktop **Enable hum** toggle remains the explicit microphone opt-in. Review clients can read `get_hum_input` but cannot change it.

- `set_midi_fx` replaces `devices`. Each entry accepts `kind`, `amount`, `minor`, `seed` and `bypass`. Use `{"kind":"note_length","amount":240,"gate":50}` for a duration of 1–7680 ticks scaled by 1–200% (default 100%). Use `{"kind":"cc_control","controller":"expression","amount":95}` for a value of 0–127. Destinations are `mod_wheel`, `expression`, `sustain`, `pressure` and `pitch_bend`. Include an `arp` entry at the desired position to enable the clock. The optional top-level `arpeggiator` supplies its timing settings.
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
