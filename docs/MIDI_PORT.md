# Studio MIDI input on Linux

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

Run `python3 -B scripts/check_midi_port.py` for the device-free event tests. The Blood test also leaves ALSA closed.

Run `python3 -B scripts/check_midi_port.py --loopback` with read and write access to the sequencer for the integration check. It creates a private test source and the temporary Studio receiver, connects only those two ports and addresses every synthetic event directly to the receiver. It verifies ordering, filtering, overrun recovery, source disconnection and shutdown. The test runs without the Studio GUI, a synth or audio output.
