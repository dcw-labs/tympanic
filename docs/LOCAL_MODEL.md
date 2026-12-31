# Ask a local model

Start a trusted local service with a model you already have. Studio supports the [Chat Completions interface](https://docs.ollama.com/api/openai-compatibility) with JSON object responses. The Linux client needs `/usr/bin/curl`.

```sh
tympanic studio --model YOUR_LOCAL_MODEL
tympanic studio --model YOUR_LOCAL_MODEL --port 8080 --mcp-review "$XDG_RUNTIME_DIR/tympanic.sock"
```

1. Select a source track and optionally select notes.
2. Press **Ctrl+K** to open **Co-producer → Ask**. Choose the whole song or the current loop.
3. Write a request and press **Ctrl+Enter**. Try “Give the selected phrase a lighter touch and move the bass slightly left.” For mastering advice, run **Analyze** in **Master** first.
4. Compare **A** and **B**. Choose **Apply** for one undo step or **Reject** to discard the proposal. An advice-only reply leaves the project alone.

You can keep playing while Studio prepares a batch on a copy of the project. If an export is running, the batch waits for it. Editing, withdrawing the request or receiving an answer from another client prevents an old result from taking over.

The model can propose a native accompaniment, [measured expression changes](MIX_ASSIST.md), a measured master, or a batch of up to 16 edits. A batch can include notes, [unpinned chord cells](CHORDS.md), drum steps on a kit, a MIDI transform or [groove transfer](MIDI_FX.md#groove-transfer), mix settings, inserts, automation and tempo points. Groove transfer uses guide bars inside the chosen range and respects the original note selection. Tempo and envelope edits return to the existing arrangement at loop end. Inserts use free slots or adjust a named slot's settings. Mix and rack changes affect the whole track.

For a master proposal, choose the whole song in **Master** and **Co-producer**, then run **Analyze**. The model can request the measured chain only if the analysis is usable and still current. Studio supplies the exact settings and shares [up to three measured bars](MASTERING.md#finding-trouble-by-bar) covering peaks, average energy and mono loss. A model cannot supply its own master gain or limiter parameters.

Changes are validated together. A stale or malformed plan never applies. **Withdraw** cancels a request. Editing the project also cancels it. An unsupported JSON response, service error or 90-second timeout appears in the status line.

## Data boundary

- With no `--model`, Studio makes no model requests. Local ideas, MIDI effects, analysis and mastering work offline.
- **Ask model** sends a single request to `http://127.0.0.1:11434/v1/chat/completions` by default. The optional port is numeric. Studio uses no shell, proxy settings, redirects, model downloads or API key. Verify your service and model run locally. A proxy or cloud-backed model could forward requests.
- The request includes your text, track and patch names, mixer and insert settings, synth knob labels, timing, harmony, findings, up to 64 source notes and current mix or mastering measurements. Audio, project paths, edit history and file contents are excluded. Avoid putting private information into the brief or track names.
- Requests and replies live in memory. Any MCP client attached to Studio can read the current brief. Use [review access](MCP.md) to keep file operations and approval in Studio. **Post to MCP** publishes a brief without asking the configured model.
- Run `python3 -B scripts/check_local_model.py out/tympanic-studio` to exercise the window with an isolated stub service. This checks the integration independently of model quality.
