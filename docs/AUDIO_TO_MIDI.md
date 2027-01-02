# Local audio to MIDI

Use **Project → Audio to MIDI** or **Co-producer → Audio** to turn a WAV file or a folder of aligned WAV stems into editable Studio tracks. A local server does the inference. Studio needs no model libraries or weights. This feature starts disabled.

## Set up the server

Run a trusted [audio.cpp server](https://github.com/0xShug0/audio.cpp/blob/main/app/server/README.md) on this computer. Register the models you plan to use with the IDs below. The server must support [POST /v1/tasks/run](https://github.com/0xShug0/audio.cpp/blob/main/app/server/api.md#post-v1tasksrun) with inline WAV input and base64 output.

| ID | Use |
|---|---|
| `dettato` | Default for chords, multiple instruments and drums |
| `muscriptor` | Alternative music transcription |
| `rosvot` | Isolated singing voice |
| `beat_this` | Optional shared beat and downbeat reference |
| `htdemucs`, `htdemucs_6stems`, `bs_roformer` | Optional separation before transcribing a mix |

Enter the loopback host and port, for example `127.0.0.1:8080`. Studio also accepts `localhost` (mapped to IPv4) and `[::1]`. An optional `http://` prefix is allowed. Clear the field to disable future requests. The address and workflow settings last for this launch and stay outside projects, recovery and undo.

Studio invokes `/usr/bin/curl` on the offline worker without a shell, proxies, redirects or curl configuration. The request contains the chosen WAV bytes, model ID and output options. Use a service you trust with the recording. A Full MCP client can request transcription once you configure the endpoint.

## Review a take

1. Choose **WAV file…** or **Stem folder…**. You can also enter a path or drop a WAV while the Audio tab is open. Selecting a source leaves the audio on disk until you request transcription.
2. Cycle **Model**. Leave **Split** off for isolated audio or a folder. For a mix, choose a separator. Folder and separation batches use ROSVOT for vocal stems and the selected music model for other stems. If you selected ROSVOT, other stems use Dettato.
3. Optionally turn on **Beat This**. Studio uses the mixed WAV or the folder’s drum file, falling back to the first WAV. It maps successive beats to quarter notes, anchoring the first detected downbeat to a 4/4 bar and allowing pickup time. A new song adopts the tempo changes. Adding tracks keeps the open song’s conductor. With alignment off, added notes follow the original elapsed time.
4. Leave **Tracks** blank to keep everything, or enter numbers such as `1,3`. Counting starts at 1 across sorted filenames or the separator’s output order, then MIDI track and channel. Selection happens after transcription. All included WAV files are sent to the local server.
5. Choose **Stage tracks** to add at the start of the open song or **Review as new song** for a replacement. Compare **A Original** with **B Preview**. **Reject** leaves the music alone. **Apply changes** or **Replace song** commits one undo step. A replacement clears the old save destination, so use Save As.

A pending proposal blocks another request. If you edit during transcription, Studio discards the stale result. A failed stem cancels the whole proposal. Each stem uses the [standard MIDI importer](MIDI_IMPORT.md), including General MIDI instruments, channel ten kits and supported controls. Names like `vocals.wav`, `bass.wav`, `drums.wav` and `guitar.wav` help map single parts to native instruments.

## Command line and MCP

```sh
out/tympanic-studio studio --open song.tympanic.json --audio-server 127.0.0.1:8080 --transcribe stems --audio-tracks 1,3
out/tympanic-studio studio --audio-server 127.0.0.1:8080 --transcribe mix.wav --split htdemucs --beat-this --new-project
out/tympanic-studio transcribe-audio voice.wav take.tympanic.json --audio-server 127.0.0.1:8080 --audio-model rosvot
out/tympanic-studio mcp --audio-server 127.0.0.1:8080
```

`studio --transcribe` starts a review at launch. The headless `transcribe-audio` command creates a new project in an existing directory and refuses to overwrite files.

For a linked [Full MCP](MCP.md) client, set the endpoint in the Studio window or its launch arguments. For standalone MCP, use the launch option above. Read `session_info` and call `transcribe_audio_neural` with the current revision. Only `in_path` and `expected_revision` are required.

```json
{"in_path":"/music/mix.wav","expected_revision":0,"model":"dettato","split":"htdemucs","beat_this":true,"tracks":[1,3],"new_project":false}
```

The result is a proposal. Use `review_edits` for A/B, rejection or approval. The tool cannot set a server address. Review access excludes file uploads, including attempts through `propose_edits`.

## Limits and troubleshooting

- Use regular RIFF WAV files up to 64 MiB each. A folder includes up to 16 visible WAV files in its top directory. Extract archives first. The finished song must fit 16 tracks and 64 bars.
- Allow enough server request space for base64 expansion, about a third more than the WAV. Each HTTP call has a two-second connection timeout and a 90-second total timeout. MIDI and beat replies may use up to 8 MiB, separation replies up to 256 MiB and decoded MIDI up to 4 MiB per file.
- Check the host, port, model IDs, sample rate and body limit if a request fails. Compatible servers must return a `midi` artifact with `payload`, Beat This timestamps in `custom_schema_output.data`, and separated WAVs in `named_audio_outputs`. A single BS-RoFormer `audio` output is treated as vocals.
- For a grid outside 50–220 BPM or over 256 beats, trim the audio or disable Beat This. Try a shorter excerpt if the original MIDI already exceeds Studio’s import limits.
