# Studio Device editor

Choose **Edit Synth** in the Piano Roll (**Synth** in narrow windows) to open the track instrument. Choose **Focus** to expand one module and keep the five automatable voice controls and audition keys visible. **Voice**, **Modulation** and **Effects** each remember the last module you selected. Use **Overview** for the four-panel layout. Rack keeps its own chain view.

- In **Voice**, select an oscillator, filter or envelope. In FM you can change operators from the envelope and matrix pages.
- In **Modulation**, select **LFO editor**, **Routing** or **Patch macros**. Select a route to adjust its depth.
- In **Effects → Equalizer**, read frequency from left to right on the logarithmic scale and gain in dB vertically. Click to add a band, drag a point to tune it and use **Remove** to delete the selected band.
- Click low on a key for a stronger strike. With a proposal pending, switch between **A Original** and **B Preview**. Changed voice sliders show both values and mark the other setting on the bar. Play the transport to hear B. Accept or reject in Co-producer.

Select a track and open **Device**. Use the arrows beside **Track** to keep the editor open while moving between instruments. **Instruments** is where you load a different preset. Device edits the current track's patch in place, retaining its original bank, preset key and track name.

## Set a value

**Ctrl-click** a dial, slider or FM matrix cell, or choose **Type value** and click the control. The field shows the current setting and allowed range. Enter a percentage as `61.25` or `61.25%`, a frequency as `1250` or `1.25 kHz`, or a time as `500 ms` or `0.5 s`. Beat lengths use sixteenth-of-a-beat increments. Press **Enter** to set the value or **Esc** to cancel. One undo restores the previous value. If another edit changes the project, select the control again.

**Fine** slows dial and slider drags to one eighth speed. A fine slider drag starts at its current value. Drag dials and FM matrix cells vertically. Click or drag along a horizontal slider to set its value. Use the arrows beside a name to cycle choices. Click a highlighted toggle to turn it off.

Play the arrangement to hear edits in context. With playback stopped, **Test C4** plays a short note on a WT, FM or VA track. The modeled instruments and drum kits have audition pads on **Voice**. Auditions follow the track's mute, solo and effects, leave the playhead in place and add no notes.

## Rack

Open [Rack](RACKS.md) to layer instruments, split notes by key or velocity, run parallel effects and automate eight rack macros and their saved variations.

## Voice

### TympWT

Each oscillator has an independent table, position, warp mode and amount, level, pan, unison, detune and tuning. The display shows the interpolated table frame before warp and effects. Use **Blend / width / phase** on either oscillator to edit its unison balance, stereo spread and phase randomization. Select a stack to add octaves or chord intervals. Play a fresh note to hear changes that initialize a stack at note-on.

Click **FFT** beside Stack to cycle through Off, Stretch, Formant and Phase. Phase disperses harmonic phases with a repeatable pattern. Each click rebuilds that oscillator from its original source and updates the waveform. The first active mode uses 50% when the saved amount is zero. Preset JSON accepts a signed `spectral_amount` from −1 to 1.

To load your own table, stop the transport and select a TympWT track. Drop one local **.wav** or **.wt** on Studio. For WAV files, close either transcription panel first. Oscillator A changes to **Imported**. Undo restores the previous table. Choosing a built-in table replaces the imported data. The project embeds the cycles, so you can move the original file.

Use 1–256 complete frames of 2048 samples each, up to 8 MiB per input file. Studio converts WAV to mono and accepts float and integer Surge WT tables. A full 256-frame table adds about 2.67 MiB to a project. Projects have a 16 MiB limit. The User Bank's 256 KiB patch limit fits only small tables.

The filter panel contains the filter model, cutoff, resonance, drive, key tracking and dry/wet mix. Sub and noise each have a **Direct** switch to bypass the voice filter. Envelope 1 shapes amplitude. Envelopes 2 and 3 are available as modulation sources. The contour uses a square-root time scale to keep short attacks visible. The sustain width is illustrative.

### TympFM and native DX7 voices

Select an operator to edit its waveform, ratio or fixed frequency, fine tuning, velocity response, level, output and envelope. **Harmonic** steps between whole ratios, with a half-frequency setting below 1. Wavetable operators share one table. Changing it affects every operator using that waveform.

The phase matrix measures depth in radians. **Columns send and rows receive.** To make OP 2 modulate OP 1, drag up in row OP 1, column OP 2. The diagonal controls feedback. Increase OP 2's **Level** for more modulation. Leave its **Output** at zero to keep it out of the carrier mix. A positive output also sends the operator to the speakers.

DX7 patches with four-level envelopes expose T1 through T4 as times in milliseconds or seconds and L1 through L4 as levels. L3 is the sustain level. T2 moves from L1 to L2. L4 is the start and release target. The project stores the edited native FM patch and retains the cartridge and voice index. The original SysEx data stays untouched.

### TympVA

Choose a waveform for each oscillator and tune in semitones and cents. Pulse width affects pulse waves. Oscillator 1's lower panel controls sub and noise. Oscillator 2's lower panel sets unison detune, width and pan spread. **Voice LFO 1** and **Voice LFO 2** reveal the analog engine's pitch, pulse-width and filter modulation. These work alongside the four LFOs on **Modulation**.

Use the arrows next to **Low pass** to switch from Classic to Vintage Ladder, OB-Xd 12 or 24, K35 or Diode Acid. TympWT offers the same five models in its filter menu. In VA, the new models process the stereo sum and follow the most recent key. Both Voice LFO cutoff controls modulate the selected circuit using the newest active voice’s clocks. Classic keeps independent low-pass filters per voice.

The amp ADSR shapes loudness. The mod ADSR can move the ladder low pass, high pass and pitch. Set the high-pass cutoff to its minimum to bypass it. VA uses the preset's mono or poly voice allocation.

### Models and synthesized kits

The resonator panel edits tone, attack, ring, width and gain. Compare four pitches at three velocities to hear how the model responds. The drum panel edits tuning, decay, snap, tone and gain across the kit. The twelve pads audition representative General MIDI pitches. These engines store five shared controls per patch and keep their factory mode and pad assignments. Both panels include direct access to EQ, echo, reverb and automation lanes.

## Modulation

WT, FM and VA patches have four multi-stage LFOs, eight macros and up to 32 routes.

1. Pick an LFO and choose a starting shape. Drag a point to move it. **+ Point** splits the selected segment and **− Point** removes an interior point. Each curve holds two to eight points. **Curve** changes the bend of the segment beginning at the selected point, or the last segment when the end is selected.
2. Set **Sync** in quarter-note beats. A value of 0.5 gives an eighth-note cycle. Set Sync to zero for **Free rate** in Hz. Trigger, Free and One shot control how the LFO responds to note-on.
3. Click **+ Route**. The new route starts at zero depth. Choose a source and destination, then raise **Amount**. Pitch uses semitones and filter cutoff uses octaves.
4. To control the movement from one knob, set **Scale by** to Macro 1 and turn up that macro. A second source multiplies the route's depth. **Bipolar source** maps a 0–1 input to −1–1. Leave this off when the LFO already outputs a bipolar signal.

FM envelopes 1–3 follow operators 1–3. VA envelopes 1 and 2 follow the amp and mod envelopes, and envelope 3 is an accent. Destination choices follow the engine. For example, FM can modulate phase depth, and VA can modulate pulse width.

## Effects and automation

The native patch rack runs before the track inserts described in [Native track inserts](INSERTS.md). The default order is Crunch, Hyper chorus and dimension, OTT, phaser, EQ, echo, reverb and glue. In **Effects → Dynamics**, drag a name in **Signal flow** onto the position where you want it. The other effects shift to make room. Undo restores the previous order. Saving the patch or project keeps the new order.

- Select a Crunch mode and raise its mix. Turn on OTT and increase Depth for three-band compression. The gain readouts follow the live processors.
- Click empty space on the EQ graph to add a bell, or drag a point to change frequency and gain. Select a band to change its type and Q or remove it. There are eight slots. WT numbers its active bands consecutively.
- Echo times use quarter-note beats. Set left and right to 0.5 and 0.75 for eighth and dotted-eighth repeats.
- Booth, Room, Hall and Cloud change reverb timing, damping, size and low cut. They preserve the wet level, so raise **Wet level** to hear the room. Adjusting the room keeps the existing delay lines.

Right-click a mapped control to open its Piano Roll automation lane. The five existing synth lanes map to the following controls.

| Engine | 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- | --- |
| WT | A position | A warp | Cutoff | Resonance | Drive |
| FM and DX7 | OP 2 level | OP 6 feedback | OP 3 level | Pan spread | Master gain |
| VA | Oscillator 2 level | Unison detune | LP cutoff | Resonance | Drive |
| Model | Tone | Attack | Ring | Width | Gain |
| Kit | Tune | Decay | Snap | Tone | Gain |

All engines also expose OTT depth, Crunch mix, echo mix and reverb wet level. Active automation can override the base setting during playback. Other controls are saved patch parameters. The editor adds no new lane types.

## Saving and verification

**Save** stores the voice, modulation and effects with the project. Each completed drag or discrete edit uses one session undo step if the patch changed. Selecting a tab, operator or envelope and playing a test note leave history untouched. Session recall rebuilds changed instruments from their patch documents, so running voices and effect tails are transient.

Run the focused Scene, audio, allocation and project tests with `blood test daw/device_tests.blood`. To capture both layouts with a native build, use the following commands.

```sh
mkdir -p out
blood build --release -o out/studio-device
out/studio-device studio-shot out/device.png device
out/studio-device studio-shot out/device-compact.png device compact
```

Other capture pages are `device-fm`, `device-dx`, `device-va`, `device-model`, `device-kit`, `device-motion` and `device-fx`.

## Personal sounds

In **Sound → Device**, use **Save** beside the patch name. Choose **Rename in project** or press **Enter** to rename just the patch and track in this project. **Save as new sound** also writes a copy to the User Bank.

If the name already exists, the button changes to **Replace in User Bank…**. Check the name and choose **Replace sound**, or cancel and enter a different name to keep both. Studio checks for changes by another window before replacing a sound and preserves its favorite setting. **Project Undo can reverse the rename, but cannot recover a replaced sound.**

In **Sound → Instruments**, name the current track instrument and choose **Save copy**. This captures the patch, voice count, macros and its built-in effects. **User** lists these sounds. Star a factory or personal sound to pin it in **Favorites**. Search works within each bank. **Refresh** reads changes made by another Studio or MCP session.

**Preview** uses a separate voice. **Load on track** changes the instrument and track name while keeping the existing MIDI, automation, insert rack and sends. **+ New track** keeps the original track intact. Undo works for both. Projects embed a complete copy of the loaded instrument.

Studio keeps up to 256 unique names in `$XDG_DATA_HOME/tympanic/sounds.json`, falling back to `~/.local/share/tympanic/sounds.json`. Bank writes use a lock and atomic replacement. **Save copy** and MCP saves require a new name. Favorites and bank writes are separate from project history. Back up this file to move your library.

MCP exposes `list_user_sounds`, `save_user_sound` and `load_user_sound`. Save and load take `track_idx` and `name`. A proposed load keeps a copy of the patch for review. Saving to the library is a separate explicit call.
