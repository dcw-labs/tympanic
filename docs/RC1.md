# Tympanic Studio 0.1.0 RC1

The candidate targets Linux x86-64. Extract the folder, keep its contents together and run **Tympanic-Studio**. The first launch opens an editable example. **Ctrl+N** starts an empty eight-bar project. Save copies of existing projects during RC testing.

Use **Open…** or **Ctrl+O** to choose a project or MIDI file. **Ctrl+Shift+S** saves a copy. Studio uses KDialog or Zenity and falls back to **Project → Path** if neither is installed. You can also drop a file on Studio. **Project → Recent projects** remembers the last six Studio files under the same user data directory as the sound bank.

## Try these workflows

- In **Compose → Arrange**, select bars on a track and click **MIDI**. Drag a new note in the lower editor, edit its velocity and press **Ctrl+Z**. Change the selected bars above it. Drag the divider or press **X** to resize. Turn on **Track mix**, right-click Pan and edit an automation point below the notes. Press **Enter** to open the full roll or **Esc** to restore the arrangement controls. The top row's time commands still edit the whole song.
- In **Mix → Mixer**, turn off **Inserts**, check the stereo peak meters and use **FX** on a different strip to reopen its inserts.
- In **Piano Roll**, use **Edit Synth → Focus** (**Synth** in narrow windows). Switch between oscillators, filter and envelopes, or explore the FM phase matrix. Switch to **Effects → Equalizer** and Ctrl-click Frequency to enter a value. Try **Fine**, right-click a mapped control to open its automation lane, and audition a patch while stopped. The audition keyboard plays short notes. Use **Perform** to sustain or record.
- Adjust a track fader twice and open **History**. Check the track and final gain on both rows. Click **Undo 2**, reopen **History** and select the **Redo** tab. Click **Redo 2** to restore both changes. In Piano Roll, try **Clear all…** and press **Esc** to keep the notes.
- Open **Project** to choose a theme or give the selected track a color. Save, restart, then reopen another song. Track colors belong to the song. Theme belongs to the user.
- Open **Co-producer → Ask** and click the status beside **History**. In **Connections**, choose a local model or connect a Review client. Check the client name, then send a draft. Propose a change to a synth knob and track color together. Compare **A** and **B** in Device. Review the changes in Co-producer before applying. One undo restores the previous patch and color. Review access starts off, and built-in tools work offline.

## Scope and remaining checks

Studio records MIDI and renders its own instruments. Comping uses MIDI takes. The Arrange dock shares velocity and automation editing with Piano Roll. Focus expands a module in the Studio window. The themes change the main surfaces, roll and navigation, retaining the functional colors of meters and device controls.

Before publishing, check a fresh installation on another supported machine, including a real display at its normal scaling. Listen through a physical audio output while playing fast chords, using sustain, changing patches, looping and previewing a proposal. Test ALSA device reconnect, MIDI Learn, hot unplug and recovery of a real working project. Check exported files in a second DAW. The automated tests use isolated displays and file comparisons.

## Build and verify

Use Blood 0.0.28, wgpu-native v29.0.1.1, Python 3, GNU coreutils, ldd and patchelf. The package check uses `nm` from binutils to verify both Linux drop handlers in the extracted executable. The executable uses a relative library search path so a separately launched MCP client finds the bundled GPU runtime. A build on a newer distribution may require a newer glibc. The RC1 build from Ubuntu 26.04 references glibc 2.38. Desktop and audio dependencies are listed in the included START-HERE guide.

Run the [verification suite](VERIFY.md) first. From the repository root, package the same verified executable and check a clean extraction.

```sh
set -e
python3 -B scripts/package_studio.py --binary out/tympanic-studio
bundle=Tympanic-Studio-0.1.0-rc1-linux-x86_64
(cd out/rc1 && sha256sum -c "$bundle.tar.gz.sha256")
work=$(mktemp -d)
tar -xzf "out/rc1/$bundle.tar.gz" -C "$work"
bin="$work/$bundle/bin/tympanic"
for check in package live_studio local_model recovery recording subscriptions finder music_menu project_files roll device console studio_audio delivery
do
    python3 -B "scripts/check_$check.py" "$bin"
done
```

The package contains the CLI, launcher, optional per-user menu installer, documentation, checksums and license notices. Local models, machine settings, external samples, the reference manual and personal projects stay outside it.

## Interaction references

Live 12 manual pages 185–186 and 400–409 informed the shared track controls, optional mixer sections and separate level meters. Pages 207–209 informed the selection-driven editor below Arrange. Pages 771–774 show how Operator keeps the instrument structure visible while a selected module gets the detailed controls. The [Pro Tools docked editor](https://apps.avid.com/ProToolsHelp/version2025.12/enu/Content/Pro%20Tools%20Reference%20Guide/Part3_Sessions_Projects_Tracks/Docked_Displays_in_the_Edit_Window.htm) also keeps MIDI editing in the arrangement window. [Dexed](https://asb2m10.github.io/dexed/) and [FM8](https://www.native-instruments.com/products/fm8/?tab=feature-details) informed the operator bank and matrix, and [Serum](https://support.xferrecords.com/article/50-getting-started-with-serum) informed oscillator and filter grouping.
