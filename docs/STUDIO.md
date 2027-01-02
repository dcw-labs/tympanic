# Tympanic Studio

For the [Linux RC1 bundle](RC1.md), run **Tympanic-Studio**. In **Project**, choose **Slate**, **Ink** or **Ember** to change the workspace. This saves a per-user preference beside the sound bank. The eight track color swatches change the selected track and follow it through save, reopen and undo.

See [groups, clip launching and take comping](ARRANGEMENT.md) for the Studio controls, MCP arguments and Ask proposals.

Build and run from the project root with [Blood 0.0.28 and wgpu-native](../README.md#requirements).

```sh
mkdir -p out
blood build --release -o out/tympanic-studio
out/tympanic-studio studio
```

Press **Space** to hear the example. **Ctrl+N** starts a blank eight-bar piano project.

## Open and save projects

Click **Open…** beside **Save**, press **Ctrl+O**, or drop one local file on Studio. Choose a Studio project (`.tympanic.json` or `.json`) or a [MIDI file](MIDI_IMPORT.md) (`.mid` or `.midi`). Opening MIDI starts an unsaved project. You can also launch `studio --open sketch.mid`.

Playback continues while you choose a file. Press **Esc** to cancel. If the chooser stops responding, switch back to Studio and click **Cancel** beside **Save**. If you or a connected client edit the project while choosing, Studio keeps the edits and asks you to choose again.

**Ctrl+S** asks for a filename on the first save. After that it saves to the same file. **Ctrl+Shift+S** opens **Save As…**. A name without a JSON extension gets `.tympanic.json`. Save the Studio project to keep instruments, automation, chords and mix settings. [Recovery](RECOVERY.md) keeps unsaved work on this computer.

**Project → Recent projects** lists the last six Studio files you opened or saved. Click a filename to reopen it. **Clear list** leaves the files on disk. If Studio can’t read or update the list, it keeps a temporary list for this session. Before replacing unsaved work or a pending proposal, Studio asks for confirmation. **Cancel** leaves the current save destination unchanged.

**Ctrl+Shift+O** goes to **Project**. If no desktop chooser is available, use **Path** to enter a project filename and click **Open path** or **Save to path**. For a MIDI path use **Import MIDI** on the right.

## Transcribe a WAV stem

In **Project → Transcribe WAV**, click **Browse…** or enter the path of one solo voice, bass or lead. Studio reads mono or stereo PCM16, PCM24 and float32 WAV at 8–192 kHz, up to 64 MiB. Stereo channels are averaged. Use a clean recording of one pitch at a time. Chords, drums, strong room reflections and phase cancellation can confuse the detector.

1. Choose **New track** for a separate Felt Piano part, or select the named instrument to add notes alongside its existing MIDI. The file starts at bar 1, including any leading silence. Studio follows the tempo map and extends the song if needed, up to 64 bars.
2. **Pitch bend** keeps vibrato and short slides. **Expression CC11** traces changes in level within each note. On an existing track these controls affect all notes and replace the corresponding automation from the first detected attack to the last release. Turn either off to keep that lane untouched.
3. **Snap to scale** uses the project key and mode. Click **Quantize** to cycle from 0% to 100% in 25% steps. The grid restarts at each bar. Short notes keep their timing if both ends would land on the same grid line.
4. Click **Create proposal**. Compare **A Original** and **B Preview**, then **Apply** or **Dismiss**. One Undo restores the previous project. A conflicting edit during analysis discards the result. After applying, use Piano Roll to correct uncertain notes.

The tracker measures a new frame every 10 ms and filters out gates shorter than four frames. It targets fundamentals from 32 to 1400 Hz. A longer glide can start another note once it approaches the two-semitone wheel limit.

Each track holds up to 4,096 notes and each lane up to 4,096 points. Studio simplifies dense curves to fit around existing automation, giving priority to attacks and releases. If a lane has no room, the proposal tells you which control will stay unchanged. Choose **New track** to give both curves the full point budget.

### Transcribe from the command line

```sh
out/tympanic-studio transcribe-stem lead.wav out/lead.mid --bpm 112 --pitch-bend --expression
out/tympanic-studio arrange-midi out/lead.mid out/lead.tympanic.json --style field
```

Choose a new output path. The default is notes only at 120 BPM, 4/4 and 480 ticks per quarter. Use `--key "D Dorian"` to snap pitches and `--strength 75 --grid 120` to move note edges 75% toward sixteenths. The default grid is 120 ticks with 0% strength. The arranger accepts sketches up to eight bars including trailing silence.

## Transcribe chords or multiple stems

Choose **Project → Audio to MIDI…** or **Co-producer → Audio** for [optional audio.cpp transcription](AUDIO_TO_MIDI.md). A local server converts a WAV or folder of aligned stems into a proposal. You can review selected tracks or a whole song.

Dropping a WAV into either transcription panel fills its input field. Elsewhere a WAV drop targets the selected [TympWT oscillator](DEVICES.md). WT files always target the oscillator.

## Quick Find

**Ctrl+P** or **F1** opens **Quick Find**. Type a tab name such as `Instruments` or `MIDI FX`, a marker or track name, or try `bar 3`, `expression` or `Rose Marimba`. Choose with ↑ and ↓, then press Enter. Esc returns to your previous view. A sound opens in the browser for audition. **Load on track** changes the track.

Type `actions` to see available commands and shortcuts. You can play or stop, mute or solo the selected track, toggle Loop, undo, redo or save. Check the track name or edit label in the result before pressing Enter. Search for `Open project`, `Recent projects` or `Save As` to work with files.

If a result says **Refresh**, choosing it updates the list without running the command. For example, if the song ends while you’re searching for Stop, Quick Find shows **Already stopped**. Check the refreshed result before pressing Enter again.

**Ctrl+1** through **Ctrl+9** select tracks by number without changing pages. **Ctrl+Page Up** and **Ctrl+Page Down** step through all 16 possible tracks and wrap at either end. Selecting a track keeps any pending proposal. Missing track numbers do nothing. Leave the text field before using track shortcuts. On Mac, use Cmd in place of Ctrl.

## Key, mode, grid and tempo

Click a value in the top bar, or use **F6** for key, **F7** for mode, **F8** for grid and **F9** for tempo. A dot marks the current choice. Click a new value or move with the arrow keys and press Enter. Esc or a click outside closes the menu. Each change takes one Undo step.

**Grid** offers straight, dotted and triplet divisions. Projects with a custom grid show its tick count. You can change the grid on either side of an A/B preview. Return to A before changing key, mode or tempo. Those changes withdraw a pending proposal.

Click **BPM** and type a number from 50 to 220, including decimals such as `126.5`. Enter sets the tempo and Esc cancels. On a song with [tempo changes](CONDUCTOR.md), the field shows the initial tempo or the bar and tick of the active change. That point stays selected while you type, even if playback moves on.

## Play and record

**Play** starts playback. **Stop** leaves the playhead in place. `|<` returns to the loop start if Loop is on, or to the song start if it’s off. **Space** switches between play and stop. When you type in a text field, Space and R enter text. The − and + buttons beside BPM change tempo by two beats per minute. The separate −4 and +4 buttons change song length in bars.

Select an instrument and press **Rec** or **R**. The take banner shows the track and recording mode. The top row shows the punch range, pass, progress, notes and controller lanes. **Stop**, **Keep take**, **Space** and **R** finish early and keep what you played. **Discard** or **Esc** drops all passes in this recording. Studio keeps the take automatically when the last pass ends. **Undo** removes a kept take in one step.

Set up count-in, passes, Overdub or Replace under [Sound → Perform](MIDI_PORT.md#recording-a-take). Open Perform with **Ctrl+M** or **F4** while recording.

## Sharing audio with other apps

Studio requests a 24 ms output buffer at launch. Keep this setting when listening in a browser or playing audio from another app. PipeWire can shorten the processing interval for every stream on the same output when one asks for a small buffer.

For a more responsive keyboard while recording, start `out/tympanic-studio studio --low-latency` or use `./Tympanic-Studio --low-latency` in the Linux bundle. This requests 8 ms for that launch, including while stopped. If you hear crackling, close Studio and reopen it without the flag. Opening MIDI with `--midi` and pressing **Record** both leave the buffer setting alone.

The buffer request is only part of the delay you hear. For a custom target, set `TYMPANIC_AUDIO_LATENCY_MS` to a positive whole number of milliseconds, limited to 4–40. The launch flag takes precedence. `TYMPANIC_NO_AUDIO=1` disables both output backends even in low-latency mode. The silent transport, MIDI input and offline exports still work.

## Build a phrase

In **Piano Roll**, the header counts selected notes on the active track within the song. Use **Ctrl+A** to select all those notes, **Ctrl+I** to invert the selection, or **Esc** to deselect. The sidebar groups **Edit**, **Pitch** and **Velocity**, **Timing**, **Clipboard** and **Grid**. Hover over a control for help and its shortcut. Dimmed commands are unavailable. The result of the last action stays beside the workspace tabs, even with the rack hidden.

**Arrange → MIDI** opens the piano roll under the arrangement. Drag across bars on an instrument track to frame them below. Drag the horizontal divider to resize the editor or press **X** to switch heights. **Full roll** opens the full editor with the Transform and Generate panels.

Use **A** to switch between velocity and [automation](AUTOMATION.md). With an automation point selected, Delete removes the point and the arrow keys nudge it. Otherwise they edit notes. Ctrl+D duplicates notes and Ctrl+L loops the selected notes. **Esc** cancels MIDI Learn or closes an open lane picker first. Press it again to close the dock and return to region shortcuts.

With the MIDI dock closed, **Delete** and **Backspace** do the same thing as **Clear selection**. They clear the chosen bars on the indicated track or **All tracks** and leave the song length alone. **Notes + lanes** includes automation. With **All tracks**, Clear, Copy and Move also affect markers and chord pins. Use **Lanes on/off** to include or exclude automation.

The **All tracks** controls on the right edit song time. **Insert** adds space before the range. **Duplicate** (Ctrl+D with the dock closed) repeats the range. **Delete time…** shows which bars will disappear and the resulting length before you confirm. Later material shifts left, including automation, markers, chords and tempo changes. Esc cancels and one Undo restores a confirmed edit.

| In Studio | Try this |
| --- | --- |
| **Perform** · Ctrl+M | Play the on-screen keys or [connect MIDI](MIDI_PORT.md). **R** records, Space keeps the take and Esc discards it. **Ctrl+.** releases held notes. **Ctrl+Shift+C** [captures recent playing](PERFORMANCE.md). |
| **Roll** | Press **1–4** for Draw, Box, Split or Erase. Drag note ends to resize. Use **S** for snap, **G** for division and **T** for straight, triplet or dotted timing. **Ctrl+U** quantizes selected notes. Quantize and Legato report how many selected notes changed. |
| **Roll** | **Ctrl+plus/minus** zooms, **0** fits the song, **X** expands the editor and **H** shows other tracks. Cut, copy and paste use Ctrl+X/C/V. Ctrl+Shift+V pastes in place. Ctrl+D duplicates. Ctrl+E splits selected notes at the playhead. Ctrl+J joins selected notes of the same pitch. |
| **Roll** | [Transform or Generate](MIDI_FX.md#piano-roll-tools) in the sidebar. Try **Span** at 100% for legato or **Euclidean** for a rotating rhythm. Compare A/B in the editor before applying. |
| **Beats** · Ctrl+B | Pick a synthesized kit and open [Drum Rack](PERFORMANCE.md) to customize a pad. Draw steps, velocity, repeats and swing. The example’s Circuit drums track is editable MIDI from the start; legacy projects with a hidden starter beat still offer **Project → Print drums to MIDI**. |
| **Arrange** · Ctrl+G | Select bars and right-click a destination. Ctrl+L sets the loop. Try [Clips](CLIPS.md) with Ctrl+Shift+G. Print a scene to keep it. |
| **Tempo** · Ctrl+T | Draw a [tempo map](CONDUCTOR.md), ramp or change meter at a bar line. Home returns to loop start. |

## Review and undo edits

When a proposal arrives, the strip beside the page tabs shows its source and title. Switch between **A Original** and **B Preview** where you are working. **Open** shows the full comparison in Co-producer. **Dismiss** returns to A. **Apply** accepts the proposal as one edit. For a whole-song proposal this button reads **Replace song**.

You can mute or solo a track, toggle the loop or change the grid on either side. For example, preview a pan change, solo the instrument and switch between A and B. Apply, then Undo once to restore the old pan while keeping the solo. Undo again to remove the solo. Listening changes on a track that exists only in B stay with that proposal. Dismissing it drops them too.

Studio withdraws a proposal if you change a setting it also changes. Return to A before editing notes, key or other musical content. Those edits also withdraw the proposal. The status line explains why. You can adjust the loop brace on A when both versions share the range, meter and song length.

Open **History** in the top row of workspaces to see up to 32 project edits. **Undo 3** reverses the three most recent edits, including the one named on that row. **Redo** works in the other direction. Use **Ctrl+Z** to undo one step and **Ctrl+Y** or **Ctrl+Shift+Z** to redo it on any page. While typing, these shortcuts stay in the text field. Dimmed Undo and Redo buttons are unavailable. A new edit clears Redo. Moving through history dismisses the current Co-producer request and proposal.

With no automation point selected, **Delete** in the Piano Roll removes selected notes. **Clear all…** asks before removing every note on the track, even beyond the current song end. Automation stays. **Project → Remove track…** also removes the track’s automation and effects. Esc cancels either dialog. One Undo restores a confirmed edit. [User Bank saves](DEVICES.md#personal-sounds) stay on disk.

| Control | What it changes |
| --- | --- |
| **Song length** (**Song** when space is tight) | How many bars the song spans. The adjacent −4 and +4 buttons change it by four bars. MCP calls this setting `loop_bars`. |
| **Loop** | Whether playback repeats the range marked by the loop brace. |
| **Fold to scale** (**Scale only** when space is tight) | Which pitch rows appear in the Piano Roll. Press **F** to switch. |
| **Co-producer → Ask** | Send a request to the local model or choose **Send to MCP** for a linked client. |
| **Co-producer → Generate** | Preview a built-in idea. Change **Seed** to try another variation of a generated part. |
| **A Original / B Preview** | Compare the current song with a proposal. **Apply changes** accepts it as one edit. **Replace song** accepts a whole arrangement. |
| **Keep take** and **Print** | Keep a recorded take or write a performance such as a clip scene into the arrangement. |

## Balance tracks while arranging

**Rows − / +** sizes all tracks together. The stereo meters next to Mute and Solo stay visible at every height. Turn on **Track mix** to adjust volume and pan. Right-click either slider on an instrument to edit that lane in the dock. Group automation opens in the full roll. These controls share the same mix and automation data as Mixer, MCP and Co-producer. Layout changes leave the song and undo history alone.

In **Mix → Mixer**, switch **Inserts** off for longer faders and a peak reading on each strip. Gain is in dB. Track, Room return, Echo return and master peaks are in dBFS. The scale beside each stereo meter runs from 0 to −54 dBFS. The white tick beside the fader marks unity gain. Click a meter to select its strip without moving the fader. **FX** reopens the selected strip’s insert controls. **Read** plays saved automation. For recorded fader moves, use [Touch or Latch](AUTOMATION.md) in Mixer.

## Develop the arrangement

- Select a melody and open **Co-producer → Generate → Game music**. Choose [Field, Town, Battle, Boss or Dungeon](MATH_OF_MUSIC.md). Studio uses up to eight bars from the song or loop. **B Preview** plays the new 16-track arrangement. Choose **Replace song** to accept the whole song in one undo step. Save it under a new name.

- **Ctrl+H** opens [Chords](CHORDS.md). Pin harmony or rests. Generate a bass or keyboard part and compare it to the original before applying. **Ctrl+Shift+H** opens [Groove](MIDI_FX.md#groove-transfer) to borrow another track’s timing and accents.
- Try a [sound](SOUND_BANK.md), adjust its [device](DEVICES.md), then save it to your personal bank. Open **Perform → MIDI FX** to [chain live devices](PERFORMANCE.md) around the [arpeggiator](MIDI_FX.md#live-arpeggiator).
- **Ctrl+K** opens **Ask**. From Quick Find it copies the query into an empty draft. Choose an example to edit it before sending. Use **Ask local** (Ctrl+Enter) for a [local model](LOCAL_MODEL.md) or **Send to MCP** for a [linked client](MCP.md). Anyone linked to this session can read the current request.
- Click the connection status next to **History** to open **Connections**. This is where you choose a model, enable Review access or copy the MCP configuration. **Generate** and **Inspect** work offline.
- Read the request and reply on the left. The **Proposal** on the right names the source and summarizes what would change. A reply can come from a different client. For mix changes, compare the original and proposed settings on each affected track. For MIDI, compare the note strips. Use **Play**, **A Original** and **B Preview** to listen before deciding. **History** identifies the source of an accepted proposal.

## Finish the mix

1. Right-click a control to open its lane. **A** shows automation in Roll. **B** toggles the pencil. Draw a shape or [record a mixer pass](AUTOMATION.md) with Touch or Latch.
2. Add [inserts](INSERTS.md) and sends. Choose your lead and press **Ctrl+Shift+M** to [make space](MIX_ASSIST.md). Check phase and loudness in [Scope](SCOPE.md).
3. In [Master](MASTERING.md), choose **Auto**, set the loudness and peak targets and analyze the whole song. Compare at matched gain and check the loudest bars. Apply the chain before printing.
4. Use **Project** to export MIDI, a stereo WAV or FLAC, or [pre-master stems](STEMS.md). Monitor filters and metronome stay out of the print.

Studio supports 16 tracks, 64 bars, 4,096 notes per track and 480 ticks per quarter note. Its instruments synthesize audio at 48 kHz. The optional offline SFZ renderer and REAPER session tools are separate CLI workflows.
