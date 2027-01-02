# Studio sound bank · instruments 105–135

Search the Library by name or filter by WT, FM or VA. The rack arrows wrap
within each engine. The original 104 Library positions stay in place.

**Index** is the zero-based Studio and MCP index. The Library displays one
higher. **GM** is the zero-based MIDI program for export.
**Try** gives a single MIDI note in the instrument’s intended register.
All sounds use native synthesis. Unmarked instruments are polyphonic.

## TympWT

| Index | Instrument | GM | Try | Playing notes |
|---:|---|---:|---:|---|
| 104 | Kestrel Lead · mono | 79 | 72 | Connect notes for a smooth pipe melody. Pressure brings up the upper pipe. |
| 105 | Cirrus Pad | 94 | 67 | Hold for seven beats to hear the tables travel in opposite directions. Lift the wheel for more air. |
| 106 | Rain Glass Keys | 96 | 64 | Strike hard for a glassy octave. Macro 2 adds slow tremolo. |
| 107 | Wire Koto | 107 | 62 | Pressure bends the upper string independently. Macro 2 increases the comb resonance. |
| 108 | Ricochet Bass · mono | 37 | 38 | Leave room after the attack for a second filter snap. Macro 2 adds weight to the fundamental. |
| 109 | Latch Gate | 102 | 60 | Hold a chord for three uneven pulses every two beats. Macro 2 fills the gaps. |
| 110 | Arcade Fifth · mono | 86 | 69 | Play short accents for a pronounced fifth. Turn up Macro 2 to thin it out. |
| 111 | Tidal Bow Pad | 92 | 64 | A six-beat notch sweep crosses the bowed layer. The wheel brings out metallic partials. |

## TympFM

These eight voices use the native six-operator matrix. The wheel adds
vibrato, Macro 1 changes modulation depth and Macro 2 lifts the reverb mix.

| Index | Instrument | GM | Try | Playing notes |
|---:|---|---:|---:|---|
| 112 | Copper Reed · mono | 69 | 64 | Overlap notes to skip the reed’s initial rasp. Use pressure to brighten a held note. |
| 113 | Vesper Pad | 97 | 65 | Let the two detuned voices sustain until the upper partials fade in. Pressure intensifies the shimmer. |
| 114 | Dynamo Grand | 2 | 57 | Play lightly for the lower strings or dig in for hammer contact. Pressure adds room. |
| 115 | Tin Lantern | 114 | 72 | Hit hard to hear the mallet scoop into tune. Pressure changes the ring of the bowl. |
| 116 | Fretless Bass · mono | 35 | 40 | Overlap notes for a slide. Separate them to bring back the finger attack. |
| 117 | Paper Shamisen | 106 | 62 | A short skin strike leads into the buzzing string. Add pressure for a small upward bend. |
| 118 | Orbit Relay | 103 | 67 | Hold through the dotted-eighth pulse and four-beat pan. Pressure adds echo. |
| 119 | Overpass Lead · mono | 30 | 64 | Pressure pushes the saturation. The bend range is four semitones in either direction. |

## TympVA

Macro 1 and pressure open the low-pass filter. Macro 2 raises the reverb mix.

| Index | Instrument | GM | Try | Playing notes |
|---:|---|---:|---:|---|
| 120 | Beacon Lead · mono | 83 | 73 | Hit firmly for a puff of air, then hold for delayed vibrato. The wheel adds echo. |
| 121 | Dusk Strings | 50 | 65 | Let the two filters open out around a chord. Pressure brings up the moving pulse wave. |
| 122 | Rotor Keys | 17 | 60 | The third harmonic drops back after the key click. Use the wheel to add a fast rotation. |
| 123 | Palm Pluck | 28 | 55 | Play short, muted strokes. Pressure uncovers the octave behind the pick. |
| 124 | Ember Bass · mono | 33 | 36 | Accent the filter with velocity. Push the wheel for a more resonant attack. |
| 125 | Canal Accordion | 23 | 64 | Ride the wheel like bellows to lift the level and widen the beating between the reeds. |
| 126 | Switchyard Poly | 90 | 60 | Hold a chord for three filter levels per beat. Pressure adds a stereo echo. |
| 127 | Vector Brass | 63 | 62 | Play short accents for the bright octave or sustain for a rounder saw tone. |

## EDM and modern analog

| Index | Instrument | GM | Try | Playing notes |
|---:|---|---:|---:|---|
| 128 | Horizon Hypersaw · WT | 51 | 67 | Raise the wheel to spread the 16 saws over a centered lower octave. |
| 129 | Undercurrent Neuro Bass · WT mono | 39 | 38 | Connect two low notes to glide. Listen for the sine sub underneath the moving FM partials. |
| 130 | Steel Cable Bass · WT mono | 37 | 40 | Play short notes to expose the metallic attack and pitched comb decay. |
| 131 | Prism OTT Pluck · WT | 85 | 69 | Leave gaps for the sync sweep and stereo repeats. Lower OTT depth to compare the tail. |
| 132 | Furnace Ladder Bass · VA mono | 34 | 36 | Play softly, then hard, to open the resonant ladder. |
| 133 | Flare Brass · VA | 59 | 60 | Hold a chord past the opening swell. Add wheel vibrato as it settles. |
| 134 | Night Tide Pad · VA | 95 | 65 | Sustain for two seconds for the pulse-width drift and four-pole sweep. |

General MIDI has eight bass programs. On MIDI reimport, Undercurrent selects Neuro Growl Bass and Steel Cable selects Ricochet Bass. Save a Studio project to keep the exact patches. GM 101 (Goblins) and 104 (Sitar) retain their polyphonic parts. Existing factory keys and DX7 cartridge slots stay in place. See the [DSP audit](EDM_SYNTH_DSP_AUDIT.md) for the measurements and listening procedure.

## Recall and measurement

For MCP, copy the preset object from `list_library` into
`set_track_mix.daw_preset`, or pass the index to `edit_track` when adding a
track. Save a Studio session to preserve the complete patch and FX. MIDI
programs recall the corresponding factory sounds in Studio.

Run `blood test -k 'Sound bank' --show-output` for the individual stereo
measurements. The test holds the indicated note for one second at velocity
0.82, then measures three seconds of release before the monitor limiter.
It also checks patch recall, compares the voices at the same pitch, and
tests strong playing with wheel and pressure.
