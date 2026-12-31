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
cc -std=c11 -Wall -Wextra -Werror -fsyntax-only native/live_audio.c native/midi_input.c scripts/_mix.c scripts/check_audio_ring.c
cc -std=c11 -O2 -pthread scripts/check_audio_ring.c -ldl -o out/check_audio_ring
out/check_audio_ring
blood build --release -o out/tympanic-studio
out/tympanic-studio wt-bench
```

Require zero lint findings, passing tests and zero heap allocations in the benchmark. The benchmark exercises one demanding wavetable patch. Its speed depends on CPU load. For native memory and bounds checks, run `blood test --release --asan`, `blood test --release --ubsan` and `blood test --release --guard=underflow` separately.

## Render and measure

Install FFmpeg with ffprobe. Both scripts run the built executable through stdio MCP and remove their temporary files on exit.

```sh
python3 -B scripts/check_studio_audio.py out/tympanic-studio
python3 -B scripts/check_delivery.py out/tympanic-studio
```

- [Mastering](MASTER_DSP.md) checks six projects after saving and reloading. FFmpeg must measure within 1 LU of target and no higher than the requested peak ceiling. To keep the MIDI, JSON, WAV and measurements for listening, pass `--out` with a fresh folder to the first script.
- [Delivery](STEMS.md) checks timing, preroll, the release tail, both wet returns, all eight stems, 24-bit quantization, FLAC checksums and the committed master. No external instrument or sample library is involved.

## Exercise the desktop

Install Xvfb, xauth, xdotool and a Vulkan driver such as Mesa lavapipe. The local model check needs `/usr/bin/curl` and runs a loopback stub. Each check opens a private X display and temporary Studio data directories with PulseAudio disconnected.

```sh
for check in live_studio roll finder recording local_model recovery
do
    python3 -B "scripts/check_$check.py" out/tympanic-studio || exit 1
done
python3 -B scripts/check_midi_port.py
```

The live check connects two clients, exports files and verifies [review-only permissions](MCP.md), including approval and undo from the desktop. The roll check clicks the top-left note before and after zoom, draws an envelope and checks the resulting MIDI and automation at both window sizes. The other checks exercise navigation, recording, mixer Touch, chat cancellation, crash recovery and file conflicts.

With access to the Linux ALSA sequencer, add a private virtual keyboard and test disconnects. No physical port is required.

```sh
python3 -B scripts/check_midi_port.py --loopback
TYMPANIC_TEST_MIDI=1 python3 -B scripts/check_recording.py out/tympanic-studio
```

For layout checks, capture the same view at both window sizes. Try `roll`, `automation`, `shapes`, `mixer`, `device-motion`, `review` or `master-bars`. Check labels and hit targets at each size.

```sh
out/tympanic-studio studio-shot out/automation.png automation
out/tympanic-studio studio-shot out/automation-compact.png automation compact
```

Before a hardware release, play rapid chords with a sustain pedal, drag a fader during playback, jump to a marker and compare loop transitions through headphones. Test an actual local model separately for musical usefulness.
