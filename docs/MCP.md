# Connect an assistant to Studio

Track entries in `session_info` report `color`. Use `set_track_mix` with `track_idx` and a color from `rose`, `cyan`, `violet`, `gold`, `mint`, `orange`, `blue` or `pink`. An existing custom RGB value reads as `custom`. Use `get_automation` to inspect the five synth targets and their base and current values. `set_knob` takes the corresponding target and a normalized value in 0–1. Review clients use `describe_edit` and include both operations in one `propose_edits` batch. For tracks that keep the same slot, name and preset, Studio compares the five synth controls, eight patch macros and four FX controls before and after the batch. Changed values appear as percentages in the proposal’s `changes` rows. **Device → Focus** also shows both settings beside changed voice sliders during A/B review. Theme and panel layout stay local.

See [groups, clip launching and take comping](ARRANGEMENT.md) for the Studio controls, MCP arguments and Ask proposals.

Press **Ctrl+K**, then click the connection status near **History**. In **Connections**, select **Review**. Choose **Copy config** and paste the JSON into your MCP host. When the host connects, its name or the number of clients appears in the status button. **Off** closes the listener. **Full access** requires a second click and permits direct editing and file operations. Copy the configuration again after changing modes.

**Connections** lists linked clients, subscriptions, current requests and the socket path. A client can read the song without subscribing. One listener represents one proxy with at least one subscription. A connected client may be idle. A posted request stays available until you withdraw it, replace it or edit the project.

For a custom socket path, launch Studio with a socket in your private runtime directory. Leave it open.

```sh
out/tympanic-studio studio --mcp-review "$XDG_RUNTIME_DIR/tympanic.sock"
```

Give your MCP host the following stdio command. In a host that launches a program directly, use absolute paths for the executable and socket. Shell variables expand only in a shell.

```sh
out/tympanic-studio mcp --connect "$XDG_RUNTIME_DIR/tympanic.sock"
```

| Studio launch option | Client access |
| --- | --- |
| No MCP flag | No socket at startup |
| `--mcp-review SOCKET` | Read the music, instruments, mix and brief. Analyze the master, reply and stage changes. The musician controls transport, preview, approval and files. |
| `--mcp SOCKET` | Full editing, recording, transport, history, proposal review, personal sound bank and file access with the permissions of the Studio process |

Choose **one** socket mode at launch. The proxy discovers it on connection. Studio checks every request, including direct socket messages. The local Unix socket uses mode 0600 and checks the peer's user ID. Any process that can connect under the same user can use the selected access. Only use full access with clients you trust. Clients can share what they read with their own services. Review mode still exposes the music and any text in your project.

Run `out/tympanic-studio mcp` by itself for a separate, in-memory session with the full tool set. It never attaches to a window. Save its output before closing the client.

[Local audio transcription](AUDIO_TO_MIDI.md#command-line-and-mcp) is a Full tool. Configure an audio server in Studio or launch standalone MCP with `--audio-server 127.0.0.1:8080`. Call `transcribe_audio_neural` with `in_path` and `expected_revision` to stage a single proposal from a WAV or stem folder. The tool cannot change the endpoint.

## Review a request

1. Select a track and optionally select some notes. Press **Ctrl+K**, choose loop or whole song, write the brief and choose **Send to MCP**.
2. Ask your client to run the **co-produce** prompt. **arrangement-check**, [**mix-check**](MIX_ASSIST.md) and **master-check** work without a posted brief.
3. Read the changes in **Co-producer**. Compare **A Original** and **B Preview**, then **Apply changes** as a single undo step or **Reject**. Unapproved changes stay out of automatic recovery.

Studio shows the sender of each reply separately from the source of a proposal. These are display names supplied by the client. Studio uses the socket access mode to decide which operations are allowed. Keep Review enabled unless you trust every client with direct edits and files.

| Proposal field | Meaning |
| --- | --- |
| `source` | `built_in`, `local_model` or `mcp` |
| `source_client` | Local model or client name when available, otherwise an empty string |
| `brief_id` and `requested` | The matched request ID and original text, or null for an independent suggestion |
| `summary` | A description derived from the project differences. Use `changes` for the individual values. |
| `replaces_song` | True for a whole-song replacement. Approving clears the quick-save path. |

These fields accompany the existing proposal response and session resource. Clients continue to supply `expected_revision` and, when answering a posted request, `brief_id`. The brief includes `model_name` for local requests and `reply_client` when available. The session keeps this information out of saved projects.

Compatible mute, solo, playback loop and grid changes preserve the pending proposal ID and the artist's request. Refresh the proposal's `base_revision` and the brief's `revision` before responding. An earlier `expected_revision` still fails. During B, Full clients may use `set_track_mix` with just `track_idx` and mute or solo flags, or `set_session` with only `loop_enabled` and/or `grid_ticks`. Review clients still leave these controls and approval to the musician. A track added by the proposal can be soloed in B without changing an unrelated track in A.

Use `tools/list` for current argument schemas. The four read-only resources are `tympanic://studio/session`, `/arrangement`, `/master` and `/brief` under the same prefix. Tool results include JSON in both structured and text form.

## Live updates

Linked clients in Review and Full can subscribe to the four resources. Resource subscriptions require a link to a Studio window. Standalone clients can read all four resources on demand. Subscribe first, read the current state, then read again on each `notifications/resources/updated`. Each notification identifies a resource URI. Project data stays in the read response.

| Resource under `tympanic://studio/` | When to refresh |
| --- | --- |
| `brief` | New request, replacement, reply, revision change or clearing an active brief |
| `session` | Project edit, save state, transport start/stop, recording, track selection, proposal, A/B or decision |
| `arrangement` | Project revision, A/B change or new track spectra |
| `master` | Project revision, A/B change, monitor setting or new Studio master analysis |

For a client using the initialization handshake, send one request per URI, one line at a time. Use `resources/unsubscribe` with the same URI to stop listening.

```jsonl
{"jsonrpc":"2.0","id":11,"method":"resources/subscribe","params":{"uri":"tympanic://studio/brief"}}
{"jsonrpc":"2.0","id":12,"method":"resources/subscribe","params":{"uri":"tympanic://studio/session"}}
```

Clients using the Blood library's `2026-07-28` protocol can send `subscriptions/listen` with `params.notifications.resourceSubscriptions`. Check the acknowledged URIs. Updates include the opening request ID in `params._meta["io.modelcontextprotocol/subscriptionId"]`. Send `notifications/cancelled` with that `requestId` to stop the stream.

- Treat an update as a reason to refresh. Studio combines changes within 40 ms and skips playhead and meter frames. A busy proxy can deliver updates after its current call finishes. Only the latest state is available.
- On a brief update, use `get_brief`. Skip missing, answered or `local_model` requests. Deduplicate by brief ID and revision so your own reply cannot start another turn. Use the current `expected_revision` and include `brief_id` when staging an answer.
- On a session update, compare `proposal.id`, `proposal.previewing` and `last_review`. The last outcome records proposal ID, title, `action` and revision. An explicit decision gives `apply` or `reject`. A conflicting setting, musical edit or move through history gives `superseded`. This is a result only. It cannot be sent to `review_edits`. Undo can change the project afterward. Read the current revision before proposing more changes.
- The linked proxy reports its display name from `initialize.clientInfo.name` or the client metadata on a newer tool call. Studio tracks up to eight such proxies on separate presence sockets. Closing the proxy removes its name. Unnamed or older connections may still make requests without appearing in the list. Client identity follows the individual call through background processing.
- Studio reserves four listener slots separately from eight active requests. A proxy shares one slot across its subscriptions. If all slots are busy, a subscription can fail while ordinary reads remain available. Switching access, closing Studio or a stalled reader can close a stream. Reconnect, subscribe and refresh after disconnect. Use a pipe for live stdio input.

## Client workflow

- Call `session_info` and `get_brief`. Use zero-based tracks and bars, exclusive loop ends and 480 ticks per quarter note. `loop_bars` is the song length. `loop_start_bar` and `loop_end_bar` set playback boundaries within it. For precise looping, pass `loop_enabled`, `loop_start_tick` and `loop_end_tick` to `set_session`. Use either ticks or bars for the edges in one call. Disabling playback looping retains the brace. For changing meters use `get_conductor` to look up exact bar ticks.
- Read both halves of each bar with `inspect_arrangement`. Use [edit_chords](CHORDS.md) to guide new parts. Pinned rests protect space in the chart.
- With **Full access**, call `transcribe_stem` directly to [transcribe a solo WAV](STUDIO.md#transcribe-a-wav-stem). For example, `{"in_path":"/music/lead.wav","expected_revision":0,"new_track":true,"pitch_bend":true,"expression":true,"snap_scale":true,"strength":50}` stages a new track for A/B review. Pass the actual revision. Omit `new_track` to add notes to the selected instrument, or supply `track_idx` for a specific instrument. Curves and scale snapping default off. Grid strength is 0–100 percent and defaults to zero. The tool returns a proposal ID for `review_edits`. Review clients and nested edit batches cannot read stem files.
- To stage a [game music arrangement](MATH_OF_MUSIC.md), call `suggest_game_music` directly in Review or Full mode with e.g. `{"expected_revision":0,"style":"town","track_idx":0,"start_bar":0,"bars":4}`. Supply the actual revision. Optionally add `second_track_idx` for a second pitched voice. Style accepts `field`, `town`, `battle`, `boss`, `dungeon` or `auto`. The tool has its own schema in `tools/list` and always stages a whole-song replacement. Review clients cannot apply it.
- Read `list_notes` before proposing [`apply_note_tool`](MIDI_FX.md#shared-note-tool-arguments). A posted brief includes `note_start_tick`, `note_end_tick` and `selected_ids`. Use these tick bounds to preserve partial bars. Omit `ids` for generators. Review exposes the config through `describe_edit` and allows the tool inside `propose_edits` only.
- Measure a MIDI performance with [inspect_groove](MIDI_FX.md#groove-transfer), then stage `apply_groove` on target notes. A muted guide works.
- Inspect `get_midi_fx`, `get_drum_rack`, `get_capture_midi` and `get_hum_input` before proposing [live performance edits](PERFORMANCE.md). `get_hum_input` is review-safe; only Full can update its gate, sensitivity, scale snap or expression mode with `set_hum_input`, and the microphone still opens only from the desktop toggle.
- For [Note Length and CC Control](PERFORMANCE.md#shape-note-length-and-controllers), read `get_midi_fx` first. Stage the complete ordered device list through `set_midi_fx`. Review exposes the same device fields through `describe_edit`. Use `get_automation` to check for an overriding lane.
- Use `get_rack` and `analyze_track_spectrum` before proposing [chains, macro mappings or variations](RACKS.md). Both reads are available in Review. To [randomize mapped macros](RACKS.md#randomize-mapped-macros), propose `randomize_macros` with a seed and optional amount and new variation name (`save_as`). Only use `set_macro_randomization` when asked to change a knob's participation.
- Inspect notes, lane targets and controls before editing. In review mode, `describe_edit` with `{"tool":"draw_automation"}` returns the schema of the nested edit without running it.
- Reply with `reply_to_artist` using the brief's `id` and `expected_revision`. Stage up to 32 validated edits on a private copy with `propose_edits`. Include `brief_id` when answering a specific request. Only one proposal can be pending. Refresh on a changed revision.
- Inspect MIDI cells and [launch or propose a clip mix](CLIPS.md) with `get_clips`, `launch_clips` and `print_clips`.
- In the desktop, `propose_edits` prepares and compares snapshots on the same worker as exports and analysis. Other clients can inspect the live session while it works. A conflicting job returns a busy error. A changed revision, active take, gesture or withdrawn brief prevents publication.
- In full access, `monitor_master` accepts `dry`, `gain_match`, `mono`, `suggestion` and `listen` (`full`, `small`, `phone`, `sides`, `bass`, `delta`). Delta requires a wet chain. Pass `{}` to return to project playback. See [monitor modes](MASTERING.md#monitoring-and-printing).
- Measure the entire song with `analyze_master` before proposing `set_master`. Check `report.usable`, loudness, true peak and warnings. Review-mode analysis returns measurements without changing the artist's monitor or active comparison.
- Full access can call editing tools directly. `save_session_json` needs explicit `overwrite: true` for an unrelated or externally changed file. See [save protection](RECOVERY.md) and [export behavior](STEMS.md).

Example `propose_edits` arguments for a fresh project at revision zero

```json
{
  "title": "Open the first phrase",
  "reason": "Bring expression up gradually during the first two quarter notes.",
  "expected_revision": 0,
  "edits": [{
    "tool": "draw_automation",
    "arguments": {
      "track_idx": 0, "target": {"control": "expression"},
      "start_tick": 0, "end_tick": 960, "form": "smooth",
      "from_value": 0.55, "to_value": 1.0
    }
  }]
}
```

Run `python3 -B scripts/check_live_studio.py out/tympanic-studio` to test both modes on a private Xvfb display.
