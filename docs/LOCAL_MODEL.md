# Ask a local model

For an instrument source, `synth_knobs` and `synth_values` use the same five slot indices as Device. A ModelPlan can combine `"knobs":[{"track_idx":0,"target":{"control":"synth","slot":2},"value":0.45}]` and `"mix":[{"track_idx":0,"color":"mint"}]`. These are normalized base values. Automation can override them on playback. Other supported knob targets are synth macros 0–7 on compatible engines and FX 0–3. A bad value rejects the batch. Verify the actual changes in Review before applying.

See [groups, clip launching and take comping](ARRANGEMENT.md) for the Studio controls, MCP arguments and Ask proposals.

Start a trusted local service with a model you already have. Studio supports the [Chat Completions interface](https://docs.ollama.com/api/openai-compatibility) with JSON object responses. The Linux client needs `/usr/bin/curl`.

Open **Co-producer → Ask** with **Ctrl+K**. The first visit checks port 11434 if no model is configured. Click the status next to **History** to open **Connections**. To use another port, enter it and choose **Scan**. Studio selects the first eligible model. Use **Next model** to cycle through the list, then **Done** to return. Switch **Proposals on** to **Answer only** to discard proposed edits even if a model returns them.

You can also specify a model at launch.

```sh
tympanic studio --model YOUR_LOCAL_MODEL
tympanic studio --model YOUR_LOCAL_MODEL --port 8080 --mcp-review "$XDG_RUNTIME_DIR/tympanic.sock"
```

1. Select a source track and optionally select notes.
2. Press **Ctrl+K** to open **Co-producer → Ask**. Choose the whole song or the current loop.
3. Choose an example to fill the draft or write your own request. Choose **Ask local** or press **Ctrl+Enter**. Try “Give the selected phrase a lighter touch and move the bass slightly left.” For mastering advice, run **Analyze** in **Master** first.
4. Compare **A** and **B**. Choose **Apply changes** for one undo step or **Reject** to discard the proposal. Use **Clear chat** to start over.

You can keep playing while Studio prepares a batch on a copy of the project. If an export is running, the batch waits for it. Editing, withdrawing the request or receiving an answer from another client prevents an old result from taking over.

The model can propose a native accompaniment, [measured expression changes](MIX_ASSIST.md), a measured master, or a batch of up to 16 edits. A batch can include notes, [unpinned chord cells](CHORDS.md), drum steps on a kit, a MIDI transform or [groove transfer](MIDI_FX.md#groove-transfer), mix settings, inserts, [parallel racks, macro variations](RACKS.md), tick-accurate loop changes, automation and tempo points. Groove transfer uses guide bars inside the chosen range and respects the original note selection. Tempo and envelope edits return to the existing arrangement at loop end. Inserts use free slots or adjust a named slot's settings. Mix and rack changes affect the whole track.

For [Piano Roll tools](MIDI_FX.md#piano-roll-tools), try “Add a Euclidean rhythm on MIDI pitch 60, three pulses every eight steps.” The plan field `"note_tool":{"kind":"euclidean","steps":8,"pulses":3,"pitch":60}` takes the same config as MCP. Studio binds the source track and exact tick range to the brief, including partial bars. Transforms use the original selection in that range when present. Generators add notes across the range. Review groove or MIDI FX separately. Only the native Preview button automatically switches to B.

Ask uses a focused example when it recognizes a single named Piano Roll operation. It rejects a different operation or additional edits in that response. A transform that explicitly requests selected notes requires a selection in range. Recognition uses English keywords. Mixed or unrecognized requests use the general planning prompt. Compare the actual notes during B before accepting.

For a master proposal, choose the whole song in **Master** and **Co-producer**, then run **Analyze**. The model can request the measured chain only if the analysis is usable and still current. Studio supplies the exact settings and shares [up to three measured bars](MASTERING.md#finding-trouble-by-bar) covering peaks, average energy and mono loss. A model cannot supply its own master gain or limiter parameters.

For [game music](MATH_OF_MUSIC.md), select a pitched sketch and ask “Arrange the loop as a Dungeon theme.” A plan such as `{"reply":"Try a quieter return.","game_music":"dungeon"}` requests its own A/B review. Choose `field`, `town`, `battle`, `boss` or `dungeon`. Studio uses up to eight bars of the chosen range. Choosing **Replace song** replaces the entire song and clears the quick-save path.

Changes are validated together. A stale or malformed plan never applies. **Withdraw** cancels a request. Editing the project also cancels it. An unsupported JSON response, service error or 90-second timeout appears in the status line.

When MCP is enabled, a linked client can read the current brief, including local Ask turns. Studio marks those turns with `local_model` and refuses MCP replies or proposals addressed to that brief ID. Choose **Send to MCP** to invite a connected assistant to answer instead. The [listener count](MCP.md#live-updates) shows subscriptions and does not guarantee a reply.

## Conversation and reads

Studio sends up to three previous question and answer pairs with a fresh summary. Rejected suggestions can remain in that conversation. The summary includes the current project revision and the most recent `last_review` outcome, with its proposal ID, title, action and revision. A conflicting edit marks the proposal `superseded`. A later undo can change the result. The current project determines what is actually committed. Changing the model, scanning again or opening another project clears the conversation.

Small local models can describe a different change from the one they emit. For arrangement requests, Studio supplies examples specific to the latest question. When the request and reply both name an arrangement command, Studio rejects an edit batch that omits it. Always check the actual routing, clip rule or notes during B. Use Answer only for questions that should never create a proposal.

See [live performance edits](PERFORMANCE.md) for Capture MIDI, drum pads and live MIDI chains. The model sees counts of recent keys, custom pads and MIDI devices. Try “Read my MIDI chain. Keep the current devices and add Note Length after Arp at 120 ticks with a 75% gate, then set CC Control to expression 96.” Review the device order and values before applying.

The first request includes up to six source notes and eight bars of context. The model can ask for up to three read-only follow-ups per turn. It can inspect `list_notes` (up to 64), `get_inserts`, `get_rack`, `get_midi_fx`, `get_drum_rack`, `get_capture_midi`, `performance_help`, `list_library`, `analyze_track_spectrum`, `plan_help` or `rack_help`. For example, try “Read get_rack on track_idx 3 first. Then propose adding one FM layer there with preset 8 and gain 0.25 using racks.” The stream counter shows received chunks and reads. Studio validates the complete JSON before displaying a proposal.

On a rack with a mapped pan or effect knob, try “Read get_rack on track_idx 3. Randomize the mapped macros by 25% using seed 73 and save a new variation called Bridge. Keep my exclusions.” Ask can propose [seeded variations](RACKS.md#randomize-mapped-macros) through `randomize_macros` and change participation through `set_macro_randomization` in the same ordered `racks` list. Audition B, compare A and apply or reject the whole proposal.

## Data boundary

- Discovery uses `GET /v1/models` on 127.0.0.1. It sends no project context. **Ask model** sends requests to `/v1/chat/completions` on the selected loopback port. Studio uses no shell, proxy settings, redirects, model downloads or API key. Check that your service runs locally. A proxy or cloud-backed model could forward requests.
- The request includes your text, track and patch names, mixer and insert settings, synth knob labels, timing, harmony, findings and current measurements. Studio excludes audio, project paths, undo history and file contents. Avoid putting private information into the brief or track names.
- Requests and replies live in memory. Any attached MCP client can read the current brief. Use [review access](MCP.md) to keep file operations and approval in Studio. **Send to MCP** publishes a brief without asking the configured model.
- Run `python3 -B scripts/check_local_model.py out/tympanic-studio` to exercise the window with an isolated stub service. This checks integration independently of model quality.
