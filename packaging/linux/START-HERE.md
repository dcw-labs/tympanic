# Tympanic Studio 0.1.0 RC1

This is a Linux x86-64 test build. Extract the entire archive to a writable location and run **Tympanic-Studio**. You can also pass it one Studio project or MIDI file. For a menu entry, run `python3 install-menu.py` after choosing the final folder. Move the whole folder together and rerun the installer if its location changes.

The build includes the native GPU library and runs without the Blood compiler. It needs a modern Linux desktop with glibc 2.38 or newer, Vulkan, XCB, Wayland client, xkbcommon, HarfBuzz, FreeType and Fontconfig. Audio uses ALSA through PipeWire or the default PCM, with PulseAudio as a fallback. Hardware MIDI uses ALSA Sequencer. Local chat needs /usr/bin/curl and a separately installed model service. The bundled starter song and instruments work offline.

Studio requests a 24 ms buffer for everyday playback. For live recording, `./Tympanic-Studio --low-latency` requests 8 ms. If [other apps crackle](docs/STUDIO.md#sharing-audio-with-other-apps), relaunch without the flag.

## First session

To open another project or import MIDI, press **Ctrl+O** or drop one file on Studio. The file chooser uses KDialog or Zenity. If neither is installed, enter a filename in **Project → Path**. Find your last six projects in **Project → Recent projects**.

1. Press **Space** to play the example. Press **Ctrl+N** for an empty song. Use **Ctrl+Shift+S** to save a copy somewhere writable.
2. In **Compose → Arrange**, drag across bars and choose **MIDI** to edit the notes below. Drag the divider to resize the editor. Turn on **Track mix** and right-click Pan on an instrument for automation. **Esc** closes the dock.
3. In **Piano Roll**, click **Edit Synth** (**Synth** in narrow windows). Choose **Focus**, drag a dial and click the keys with playback stopped. **Fine** slows adjustments. Ctrl-click a dial to type a value. Try **Modulation** or **Effects** to expand another module. Right-click a mapped parameter to edit automation.
4. Open **Project** to change the workspace theme or the selected track's color. **Ctrl+P** searches sounds, commands and tracks. Open **History** to undo or redo several edits at once. Project Undo cannot restore a replaced User Bank sound.
5. Open **Co-producer** to propose a change. Compare **A Original** and **B Preview**. Choose **Apply changes** or **Reject**. **Replace song** accepts an entire arrangement in one undo step. For an external agent, click the status by **History** to open **Connections**, choose **Review** and copy the configuration. Full access allows direct edits. The CLI and MCP entry point is `bin/tympanic`.
6. Open **Sound → Perform** and press **Rec**. After the count-in, play the keys. **Keep take** or **Stop** keeps what you played. **Discard** cancels the take. Studio keeps it automatically when the last pass ends.

See the [Studio guide](docs/STUDIO.md), [recovery instructions](docs/RECOVERY.md) and [release checklist](docs/RC1.md). Keep a backup of important projects during testing.
