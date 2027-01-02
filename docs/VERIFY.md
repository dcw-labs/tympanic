# Verify a Studio build

Run these commands from the repository root on Linux. Use [the pinned Blood toolchain and wgpu-native](../README.md#requirements). The Python unit tests also use NumPy. Keep Python assertions enabled.

## Build and test

```sh
set -e
mkdir -p out
export BLOOD_TEST_TIMEOUT_MS=120000
blood check && blood lint && blood test
blood test --release --guard
python3 -B -m unittest discover -s scripts
cc -std=c11 -Wall -Wextra -Werror -fsyntax-only native/live_audio.c native/live_audio_in.c native/midi_input.c native/file_drop.c scripts/_mix.c scripts/check_audio_ring.c scripts/check_audio_in_ring.c
cc -std=c11 -O2 -pthread scripts/check_audio_ring.c -ldl -o out/check_audio_ring
out/check_audio_ring
cc -std=c11 -O2 -pthread scripts/check_audio_in_ring.c -ldl -lm -o out/check_audio_in_ring
out/check_audio_in_ring
for sanitizer in thread address undefined; do
    cc -std=c11 -Wall -Wextra -Werror -O1 -g -fno-omit-frame-pointer -fsanitize="$sanitizer" -fno-sanitize-recover=all scripts/check_audio_in_ring.c -pthread -ldl -lm -o "out/capture-$sanitizer"
    "out/capture-$sanitizer"
done
blood test --release --guard -k Hum
blood build --release -o out/tympanic-studio
out/tympanic-studio wt-bench
out/tympanic-studio edm-bench
out/tympanic-studio edm-demo out/edm
```

Require zero lint findings, passing tests and zero heap allocations in the benchmark. The original benchmark exercises a wavetable patch with Ladder2x. Run the [EDM benchmark](EDM_SYNTH_DSP_AUDIT.md) on a quiet CPU. It checks 10× real time and zero allocations for each new circuit. The demo prints loudness, true peak and six-band balance for the seven WAV files. For native memory and bounds checks, run `blood test --release --asan`, `blood test --release --ubsan` and `blood test --release --guard=underflow` separately.

## Render and measure

Install FFmpeg with ffprobe. Both scripts run the built executable through stdio MCP and remove their temporary files on exit.

```sh
python3 -B scripts/check_studio_audio.py out/tympanic-studio
python3 -B scripts/check_delivery.py out/tympanic-studio
```

- [Mastering](MASTER_DSP.md) checks six projects after saving and reloading. FFmpeg must measure within 1 LU of target and no higher than the requested peak ceiling. To keep the MIDI, JSON, WAV and measurements for listening, pass `--out` with a fresh folder to the first script.
- [Delivery](STEMS.md) checks timing, preroll, the release tail, both wet returns, the eight original stems and seven files after grouping two tracks, 24-bit quantization, FLAC checksums and the committed master. No external instrument or sample library is involved.

## Exercise the desktop

Install Xvfb, xauth, xdotool and a Vulkan driver such as Mesa lavapipe. The local model check needs `/usr/bin/curl` and runs a loopback stub. The shared `run_isolated` helper uses a private X display, temporary Studio data directories and `TYMPANIC_NO_AUDIO=1`. The silent transport keeps running without opening ALSA or PulseAudio. Redirecting `PULSE_SERVER` alone leaves the PipeWire ALSA path active.

To check [shared playback](STUDIO.md#sharing-audio-with-other-apps), run `pw-top` with another stream playing. The GUI checks below should never add a Studio playback stream. Separately, launch Studio normally and then with `--low-latency`, closing it between runs. Compare the output's QUANT and changes in the other stream's ERR counter during each run. The 24 ms and 8 ms settings are buffer requests. The actual processing interval depends on the server and other clients.

```sh
for check in live_studio subscriptions roll device console finder music_menu project_files recording local_model recovery
do
    python3 -B "scripts/check_$check.py" out/tympanic-studio || exit 1
done
python3 -B scripts/check_midi_port.py
```

The project file check needs Python GTK 3 bindings (PyGObject) and KDialog or Zenity (with xclip). It uses a temporary home, an isolated X display and a private data directory. It saves a copy, cancels from both windows, checks that playback advances with the chooser open and rejects a selection after a linked edit. It also opens a recent project after relaunch, rejects an oversized drop and drags a project, MIDI file, WAV and Surge WT from another window. It verifies both tables through MCP and undoes each drop. Set `TYMPANIC_TEST_CHOOSER=zenity` to test Zenity when both helpers are installed.

Test native Wayland drops under a nested KWin display with a private session bus. These checks need `kwin_wayland`, `dbus-run-session` and the Python bindings for the drag source. Run them against the extracted package too. Studio and the drag source run without an X display.

```sh
python3 -B scripts/check_wayland_drop.py out/tympanic-studio       # GTK 3
python3 -B scripts/check_wayland_drop.py out/tympanic-studio --qt  # PyQt6
```

The live check connects two clients, exports files and verifies [review-only permissions](MCP.md), including approval and undo of a 16-track game arrangement from the desktop. The subscription check verifies that the reply and proposal show the submitting client and that **Connections → Off** disconnects it. It uses both protocol formats, splits a request across notifications, fills the listener slots and checks a native brief, Review approval, undo and disconnect. At both window sizes, the recording check clicks Rec, Keep take, Discard and Stop and verifies the resulting notes and undo state. It checks a quick R punch, held R and Space, Project playback and typing in Ask. During a remote recording, Space keeps the take even if Ask had focus. It uses Quick Find immediately after a remote discard and clicks Discard immediately after a remote start. It also exercises two-pass MIDI, raw take retrieval, reviewed comping, unarmed capture, Ctrl+Shift+C, a combined MIDI device and drum pad proposal, preview, rejection and undo. With the private ALSA pair it also captures a held note through source disconnect. The roll check clicks the top-left note before and after zoom, draws an envelope and checks the resulting MIDI and automation at both window sizes. With no selection, Ctrl+U and a click on Quantize must preserve MIDI and revision. The check also verifies that **Clear all…** blocks Delete, that Esc cancels, and that **History** restores the exact MIDI after confirmation. The console check compares Delete with **Clear selection** and verifies that **Delete time…** waits for confirmation, shortens all tracks and undoes in one step. It then drags the MIDI divider, draws in the resized grid and verifies Arrange volume and pan automation through MCP. The Device check types a fractional percentage, reads it back over MCP and verifies that picking a slider, canceling and undoing leave the original patch intact. It also cancels and confirms a User Bank replacement, then checks that project Undo leaves the saved file intact. The other checks exercise navigation, recording, mixer Touch, chat cancellation, crash recovery and file conflicts.

The music menu check picks a key, mode and grid by mouse and keyboard at both window sizes. It corrects an invalid BPM, cancels with Esc and checks the revision and Undo after each selection. Holding Enter on a key change must leave the chord chart untouched. A linked seek while typing must leave the new playhead’s tempo point untouched.

The Quick Find check opens **Instruments** by its tab name, selects track six and wraps to the first track and back. It verifies that typing in **Ask** keeps history and track shortcuts inside the field. It checks Undo and Redo on Instruments, Project and Ask, then reads play, stop, mute, solo and loop changes back through MCP. When a linked client starts playback with Play selected, holding Enter must refresh the result once and leave playback running. A fresh press stops playback.

The subscription check also runs the Mixer comparison at both window sizes. A Review client proposes a pan change. The musician clicks **B Preview**, solos the track, compares A and B, then clicks **Apply**. One Undo restores the original pan and leaves Solo on. A second Undo clears Solo. The check reads back a grid change during preview through both the brief and session subscriptions, rejects a stale reply and verifies that a conflicting edit reports `superseded`.

With access to the Linux ALSA sequencer, add a private virtual keyboard and test disconnects. No physical port is required.

```sh
python3 -B scripts/check_midi_port.py --loopback
TYMPANIC_TEST_MIDI=1 python3 -B scripts/check_recording.py out/tympanic-studio
```

For layout checks, capture the same view at both window sizes. Try `roll`, `transform`, `generate`, `automation`, `shapes`, `mixer`, `device-motion`, `device-rack`, `midi-chain`, `drum-rack`, `brief`, `review` or `master-bars`. Check labels and hit targets at each size.

```sh
out/tympanic-studio studio-shot out/automation.png automation
out/tympanic-studio studio-shot out/automation-compact.png automation compact
for page in perform count-in recording brief offline request connections review history clear-notes delete-time user-sounds device-save device-replace focus console arrange-mix dock-lane group-mixer groups clips takes transform generate dock device-focus device-fm-focus device-va-focus device-lfo-focus device-routing-focus device-eq-focus device-compare-focus project transcribe audio-to-midi ink ember
do
    out/tympanic-studio studio-shot "out/$page.png" "$page"
    out/tympanic-studio studio-shot "out/$page-compact.png" "$page" compact
done
```

Check **Mixer** with Inserts open. The automation hint belongs inside FX returns. Compare **Arrange** with Track mix off and on. Check that Crystal JRPG Lead fits and longer group names leave both Mute and Solo accessible. Set Phrygian Dominant, a 1/32T grid, 64 bars and 219.75 BPM. The values must fit at both sizes with the transport buttons in place. Open **F8**, move the selection and check that the current value still has a dot.

For [Piano Roll tools](MIDI_FX.md#piano-roll-tools), check that all four compact track rows and the full Quantize label fit. Hover over Quantize before and after selecting notes. The shortcut should appear without obscuring the last edit result. With the rack hidden, verify the selection count and feedback still update. In the MIDI dock, check the Delete hint with and without a selected automation point. Select one note and preview Ornament, compare A and B, then cancel. Set a partial-bar loop and preview Euclidean. The first pulse at rotation zero starts on the brace and the final release stays inside it. Apply and undo once. Check that a Review client can describe and propose the operation while direct calls remain blocked.

Open **Connections** with two initialized clients and no subscriptions. Check both names, close one client, then close the other. The count should drop to one and then zero. Open **Full access**, dismiss the confirmation, and verify the original permissions still apply. Compare a mix-only proposal with a note edit. Only the note edit should show the MIDI strips.

Test **Save as new sound** with a disposable name. Change a knob, reopen Save and cancel **Replace in User Bank…**. Reload the saved copy and verify the original value. Repeat and confirm replacement. Verify the new value survives project Undo and a restart.

### Studio control styles

Use [studio_style.blood](../daw/studio_style.blood) for the shared palette, typography, buttons, fields and panels. Use `studio_text` with `.Caption` for hints, `.Body` for ordinary text, `.Heading` for sections and `.Title` for a page or selected sound. Reserve `.Dial` for small knob labels and `.Readout` or `.Meter` for prominent numbers. Pass `mono: true` for numeric readouts.

Use `pill_btn` for the 24-point toolbar controls. Use `control_style` when the grid owns the button dimensions. Active settings have an outline. Solid fills identify the active workspace, live signals, audition pads and primary actions. Track and meter colors still carry musical information. Keep the focus border visible and check the text against every interactive background.

Run `blood test -k "Studio shared"` to check the shared text contrast floor of 4.5 to 1 and the default layouts of all 14 pages at both sizes. The layout test checks four common targets per page. Also exercise the changed view in the running application and inspect the GPU captures for clipped labels, canvas alignment and state changes.

## Rack and local model checks

For [RC1](RC1.md), verify the extracted launcher with `scripts/check_package.py`. Pass the extracted bin/tympanic path to each check. With a trusted local model, `python3 -B scripts/check_ollama_voice.py out/tympanic-studio` requests a combined voice and color proposal. It checks that preview leaves the other four controls alone, then rejects and compares to the original. It uses the same model and port overrides as the note check.

Use a fresh starter session. Open Sound → Device → Rack and add an instrument. Check for Dry plus the new layer. Map M1 to gain, save a named variation, move M1 and save another variation. Check recall, undo and the right-click Morph lane during playback.

Map M2 to pan. Under **Vary**, M2 should be highlighted and M1 should stay fixed. Set Amount to 25% and click **Randomize + save** with a fresh name. Check that only M2 moves and undo restores both the values and the snapshot list. Try an existing name and check that neither changes. Enable M1, then use **Defaults** to restore gain protection.

For an opt-in two-turn check, run `python3 -B scripts/check_ollama_notes.py out/tympanic-studio` with a locally served model. Defaults are `TYMPANIC_TEST_MODEL=qwen2.5:3b` and `TYMPANIC_TEST_PORT=11434`. The script opens the starter project in an isolated window, selects a lead note and checks 24 Euclidean hits followed by one short ornament. It rejects both proposals and checks the original notes. It fails on extra edits, including an unrelated loop change. This tests a particular model's responses and stays separate from the deterministic suite.

For a real model check, run a trusted Ollama service with a local model such as `qwen2.5:3b`. Open Studio without flags and press Ctrl+K. Scan the service port and select the model. Enable MCP Review and check the copied client config against the running socket.

- Ask for a loop from tick 240 through tick 1440 exclusive. Verify the staged edges and reject it. Switch to **Answer only**, ask for the previous ticks and verify that there is no proposal.
- With **Proposals on**, ask the model to read `get_rack` for track index 3 and add a layer with preset 8 and gain 0.25. Inspect the actual chain changes before auditioning. Reject the proposal.
- On a rack with M1 on gain and M2 on pan, ask for a `get_rack` read followed by macro randomization at 25% with seed 73 and a new variation called Bridge. In B, verify that M1 stays fixed and Bridge matches the current values. Reject the proposal and check that Bridge disappears.
- Ask for a Rhythm group containing track indices 0 and 5. Preview, verify both outputs and reject. In the same conversation, request `set_clip_follow_action` for track 3, source bar 0, Next after two bars. Check the actual rule in `get_clips` during B. Watch for a repeated group proposal from the prior turn.
- Record two different passes on track index 3. Ask for `list_takes` and a `comp_takes` proposal using take index 0. Compare the actual note timing and pitch with the first raw pass, then reject. The score should return to the last pass.
- In a fresh session, ask the model to read `analyze_track_spectrum` on track index 3 and report `centroid_hz`. Compare its reply with a direct call for the same track and bar range. Model output can vary, so keep the measured values separate from the model's interpretation.

Before a hardware release, play rapid chords with a sustain pedal, drag a fader during playback, jump to a marker and compare loop transitions through headphones. Test an actual local model separately for musical usefulness.
