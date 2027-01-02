# Importing Standard MIDI into Studio

Press **Ctrl+O** and choose a MIDI file, or drop it on Studio. To enter a path, open **Project** and choose **Import MIDI**. You can also launch `tympanic studio --open sketch.mid` or call the MCP tool `import_midi` with `in_path`. Read the status line for any skipped events. A successful import opens an unsaved project with synthesized instruments. Choose a new Studio file on first save.

Studio reads a regular file up to 4 MiB and builds the replacement before changing the open project. Live MCP refuses to replace unsaved work or a pending review. The arrangement CLI keeps its separate, permissive MIDI reader.

**Export MIDI** writes a Type 1 file with all tracks, even muted ones. Enabled arpeggiators export their generated notes. Enabled starter drums become an extra GM percussion track. Printing them into the score first keeps the same rhythm and makes it editable. Channel 10 is reserved for drums. Extra kits and the sixteenth melodic part use a separate MIDI Port meta event. Players that ignore MIDI ports can combine those channels. A 16-track project with additional automatic drums exports 17 parts, so print the drums into an available strip before a Studio round trip.

Modes export with their parent key signature. For example, F♯ Dorian uses the four sharps of E major. Save a Studio project to preserve the exact mode, note IDs, native synthesis, insert effects, high-resolution curves and mastering chain.

## Timing and project bounds

- Type 0 and Type 1 with 1–32,767 ticks per quarter note are accepted. Convert SMPTE timecode or independent Type 2 sequences first. Each track needs a final end-of-track event. Overlapping strikes of the same key on the same channel pair with releases in onset order. EOT releases any remaining strikes.
- Studio reads [tempo and meter maps](CONDUCTOR.md). Tempo can change at any tick within 50–220 BPM. Meter changes must land on bar boundaries, with 1–8 quarter notes or 1–16 eighth notes per bar. A missing initial tempo or meter defaults to 120 BPM or 4/4.
- Both note endpoints and every control time are rounded independently to the nearest 480 PPQN tick, halfway up. A positive note shorter than the available resolution gets at least one tick. A note that cannot fit at the end of bar 64 fails. Velocities 1–127 and melodic pitches 24–108 remain unchanged.
- The longest source time, including releases, controls and EOT rests, determines the full-song loop. A partial bar rounds up. The 64-bar bound is checked before rounding, even for a fraction of a tick over the limit. A partial final bar therefore acquires silence on MIDI re-export.
- Studio permits 16 tracks after splitting, 4,096 notes per track, 4,096 points per lane and 16,384 points per track including any added initial values. The resulting project must also fit the 16 MiB save limit. Oversized input fails without returning a partial project.

## Tracks and sounds

Parts follow source track order, then ascending channel. Each note-bearing track/channel pair gets a separate instrument. A dedicated setup or controller track can address a unique note part by channel. When that association is ambiguous or missing, supported controls remain on their own editable track. A file needs at least one note or supported control.

A Type 0 sequence name or Type 1 conductor title supplies the project name. Split tracks gain a channel suffix. Empty names use the patch name. Labels fit the editor's single-line, 128-byte limit at UTF-8 boundaries. The initial major or minor signature sets the scale and tonic. Missing signatures use C major with scale folding off. Later key changes are reported and skipped.

Channel 10 uses the synthesized Dust Room kit on GM keys 35–81. Move melodic parts off that channel. The separate starter groove stays off. On other channels the last program at or before the first attack selects one factory sound. Later program changes are reported. With no program the part gets Felt Piano.

| Zero-based GM program | Native patch |
|---|---|
| 0, 4, 24, 32 | Felt Piano, Tine Keys, Nylon Guitar, Upright Bass |
| 40, 42, 46, 48 | Solo Violin, Arco Cello, Concert Harp, Silk Strings |
| 56, 60, 71, 73 | Solo Trumpet, French Horn, Solo Clarinet, Concert Flute |

The [program table](../daw/midi_import_gm.blood) covers all 128 programs. GM sound effects 120–127 use Dreamy Tape Keys with a status notice. The companion `studio_gm_program(preset: DawPresetId) -> Option<u8>` returns a preferred export program for each melodic factory patch and `.None` for kits. DX7 cartridge voices use the closest GM family. MIDI cannot carry the original patch settings, insert chain or exact cartridge identity. Use the Studio project format for those.

## Performance

| Message | Studio lane |
|---|---|
| CC1, CC7, CC10, CC11 | Mod wheel, volume, pan, expression |
| CC64 | Sustain, down from 64 |
| CC91, CC94 | Instrument reverb and echo mix, FX slots 3 and 2 |
| Channel pressure | Pressure |
| 14-bit pitch wheel | Pitch bend |

A lone volume or pan message at tick zero sets the static mixer control. Other messages become automation with outgoing Hold segments. Before a delayed first message, a tick-zero point preserves the track's base setting, including its existing FX mix. When messages land on the same Studio tick, the latest source tick wins. At equal source times, the last message wins.

Seven-bit values use `value / 127` and signed bend uses `0.5 + bend / 16384`. Studio exports sustain as 0 or 127 and releases a held pedal at song end. Interpolated Studio curves return as held MIDI values at the exported event times. Unsupported CCs, polyphonic pressure and SysEx appear in the skipped counts. A lane remains editable even on instruments that do not respond to that control.

Run `blood test --guard -k 'MIDI import'` for the focused tests.
