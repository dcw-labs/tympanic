# Studio MIDI input on Linux

Press **Ctrl+M** for **Perform**. Choose a track, open **ALSA** or start with `tympanic studio --midi`. The port starts closed by default. Select all channels or a single input channel. A connected input plays the selected instrument through the track and master chain.

## MIDI Learn

Right-click a strip, insert or mapped device control to open its lane. Choose **Learn MIDI** and move one hardware knob. The button opens the ALSA input if needed. The first CC from the input channel binds to the selected lane. Press **Esc** to cancel, **×** to unlink, or click the CC number to reassign it. The purple line shows the live value. **P** writes that value at the playhead. **Ctrl+.** clears live overrides.

- Each track stores its own bindings in the project. One controller drives one lane. Moving an insert also moves its bindings. The eight modulation macros work on WT, VA, FM and DX7 instruments.
- A binding overrides the incoming controller's standard meaning. CC 120–127 stay reserved for channel mode. When recording with **Record CC** on, Studio captures the destination envelope, so playback needs no controller. Studio-only controls stay in the project during MIDI export.
- MCP clients inspect bindings with `get_automation` and edit them with `set_midi_mapping`. Supply `track_idx`, `target` and `cc` or `remove: true`. Optional `low` and `high` map the hardware endpoints and can be reversed. Set `reassign: true` to move an occupied CC.

## Capture MIDI

Press **Ctrl+Shift+C** after playing with Record off. See [Capture MIDI](PERFORMANCE.md) for timing, tempo detection and buffer limits.

## Recording a take

Click **1 pass** to record [two to eight passes](ARRANGEMENT.md#recording-and-comping) from the loop start. Use **Takes** to audition and combine phrases. The following punch behavior describes a single pass.

- **Rec** or **R** starts recording. From stop it records the loop brace even with Loop off. Set **Count-in** for a one-bar lead-in. A held key starts on the downbeat. During playback, a single pass starts immediately at the playhead if it’s inside the brace.
- The banner names the track and mode. Each gold segment marks one remaining count-in beat. The red bar shows progress through the current pass. A partial bar shows exact start and end ticks. The end tick is excluded. Held notes enter the count on the downbeat. **Click** switches the metronome on or off during a take.
- **Keep take**, **Stop**, **Space** or **R** keeps the take early. The last pass ends automatically. **Discard** or **Esc** drops all passes in the current take. **Ctrl+Z** undoes a kept take in one step. **Ctrl+.** releases stuck notes.
- On Linux, a held shortcut can send repeated presses without a release event. Studio ignores repeated **R** presses for 0.8 seconds and filters a continuing repeat stream. **Space** has the same guard after keeping a take. Use the banner or **Stop** to finish immediately.
- **Overdub** layers notes. **Replace** removes previous note attacks between punch-in and punch-out when the pass contains notes. **Snap** moves attacks to the roll grid and clips releases at the end of the take.
- **Record CC** captures wheel, volume, pan, expression, sustain, pressure and 14-bit pitch bend. A performed control takes over from its first recorded point to punch-out and then returns to the authored value. Bypassed lanes are protected.
- **Paste last take** uses the last nonempty performance at its original time on the currently selected track. Choose different Snap, Record CC and overdub settings to recover or layer a take. This temporary copy is cleared when a project is opened or closed.
- **Click** is for monitoring only. It is excluded from bounces, analysis and bus meters. A silent clock keeps the transport running when audio is unavailable.

Click or drag on the keyboard to play. Lower positions on each key play louder. The **A W S E D F T G Y H U J K O L P ;** row triggers chromatic notes from the current octave. **Typing** sets the gate length because the Blood 0.0.28 Linux host omits printable key-release events. For precise held lengths, use the mouse or a MIDI controller.

The input poll uses the current sample clock and compensates for frames waiting in Studio's output ring and the active mastering delay. The controller, OS and interface can add further latency. Simultaneous channels share a single target instrument. This is channel MIDI, without per-note MPE.

An attached MCP client can call `record_midi` with `status`, `start`, `keep`, `discard` or `panic`. The client cannot open the hardware port. Only a full-access link to Studio can start a pass remotely. Close open confirmation, History or Connections dialogs first. Project edits, renders and file replacements wait until the active recording finishes.

## External connection

When enabled, Studio publishes one ALSA Sequencer destination named **Tympanic Studio → MIDI In**. In your MIDI patchbay, connect the output of a controller or software sequencer to that destination. The address is the client ID returned by Studio and port 0, for example `128:0`. The client ID can change between runs.

The service opens no devices until requested. It never selects a source, subscribes to other ports, sends MIDI or starts a thread. Closing the client removes its destination and associated subscriptions. Linux builds use the kernel header `sound/asequencer.h`. At runtime the user needs read access to `/dev/snd/seq`. An unavailable sequencer produces a negative error on open.

## Blood interface

Provide `tympanic.daw.MidiPort` on the UI thread. Keep all three calls on that thread and out of the audio callback.

- `MidiPort.open() -> i32` returns the client ID or a negative errno. Repeated opens return the same ID until closed.
- `MidiPort.read_event() -> i32` reads at most one event without waiting. Limit calls per UI tick even when data keeps arriving. Stop on zero (idle) or a negative result.
- `MidiPort.close()` is safe after a failed open or an earlier close.

A positive result contains `status | (data1 << 8) | (data2 << 16)`. The low nibble of the status byte carries the zero-based MIDI channel. A note-on with zero velocity becomes note-off.

| Status | Data 1 | Data 2 |
| --- | --- | --- |
| `0x8n` / `0x9n` | Note | Release / attack velocity |
| `0xBn` | Controller number | Value |
| `0xDn` | Channel pressure | Zero |
| `0xEn` | Bend low 7 bits | Bend high 7 bits |

Pitch bend spans 0–16383 with center 8192. The kernel filter excludes unrelated traffic such as MIDI clock, program changes and SysEx. Source identity and timestamps are omitted.

On any negative read, release held notes and clear pedal state because a release may have been lost. A disconnected source (`-ENOTCONN`) or input overrun (`-ENOSPC`) leaves the destination open for the next poll. Malformed values return `-EPROTO`. A closed port returns `-ENODEV`. For a persistent device error, close the port and report the failure.

## Verification

Run `python3 -B scripts/check_recording.py out/tympanic-studio` for an isolated Xvfb check of the keyboard, mouse, recording, undo and cancel. Prefix it with `TYMPANIC_TEST_MIDI=1` to inject events from a temporary ALSA source addressed only to the test window, including a disconnect with a sustained key.

Run `python3 -B scripts/check_midi_port.py` for the device-free event tests. The Blood test also leaves ALSA closed.

Run `python3 -B scripts/check_midi_port.py --loopback` with read and write access to the sequencer for the integration check. It creates a private test source and the temporary Studio receiver, connects only those two ports and addresses every synthetic event directly to the receiver. It verifies ordering, filtering, overrun recovery, source disconnection and shutdown. The test runs without the Studio GUI, a synth or audio output.
