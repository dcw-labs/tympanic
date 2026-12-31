# Studio stem and FLAC export

Use **float WAV** when the files need to recombine exactly at the pre-master bus. Use **FLAC** for smaller deliveries when every printed channel fits within full scale. Both paths render the Studio document's own MIDI instruments and synthesized drums offline at 48 kHz stereo. They load no external audio files or sample banks. Live voices, audition, monitor settings and click stay out of the export.

For grouped tracks the group stem replaces its member files. It contains the post-fader sum through the bus effects. Printing the children as well would count the same signal twice. The shared return stems include sends from children and groups.

## Request a set of stems

`export_stems(doc, args)` takes a `StudioSessionDoc` snapshot and a `StemArgs` request. Both `StemArgs` and `StemReport` derive `std.Json` and `std.JsonSchema`. Unknown request fields fail decoding.

```json
{
  "out_dir": "out/bridge-take-01",
  "start_bar": 4,
  "bars": 2,
  "tail_seconds": 1.5,
  "format": "wav"
}
```

| Field | Meaning |
| --- | --- |
| `out_dir` | Required new folder name or path. The parent must already exist. |
| `start_bar` | Zero-based arrangement bar. Defaults to 0. |
| `bars` | Positive count fitting in the remaining song. Omit for all remaining bars. |
| `tail_seconds` | Additional release time from 0 through 12 seconds. Defaults to 0. |
| `format` | `"wav"` by default, or `"flac"`. |

The report gives `out_dir`, `format`, `sample_rate`, `frames`, `start_bar`, resolved `bars`, `tail_seconds` and an ordered `files` array. Each file has a path, role, optional zero-based `track_idx` (null for shared buses), and a linear pre-conversion absolute sample `peak`. All files have the same first frame and duration, including the requested tail.

| Role | WAV example | What to mix |
| --- | --- | --- |
| `track` | `01-felt-piano.wav` | The instrument with its own effects, inserts, automated level, expression and pan. |
| `room` | `return-room.wav` | Combined wet room return after its return level. |
| `echo` | `return-echo.wav` | Combined wet echo return after its return level. |
| `beat` | `starter-beat.wav` | The hidden starter rhythm in legacy projects at its drum level. Present only when `drums_on` is enabled. |

Track numbers follow project order, starting at 01. Names use short, lower-case ASCII labels separated by hyphens. Empty or non-ASCII-only labels use `track`. The ordinal keeps duplicate and sanitized labels distinct. No track label is used as a directory.

To recombine, line up the files at the same sample, set every stereo channel to unity and add them in report order. Leave additional panning, inserts, sends, normalization and mastering off. The reference is the same range and tail from `raw_mix` or the stereo bounce's `mix` mode. A committed master can change this sound and should be applied only once, after summing.

Every output comes from the same mixer pass. An unsoloed compressor key can still drive a soloed channel, a muted key is silent, and muted or solo-excluded strips retain their place as silent files. The shared wet returns remain separate so their feedback is counted once. An ordinary MIDI drum track is already in its numbered file.

## Deliver a stereo FLAC

Inside `tympanic.daw`, call `render_flac_doc(doc, args)` with the same `RenderArgs` as WAV and a new `.flac` file. It returns a `PreviewInfo` measured on the converted PCM. `render_flac(doc, args)` is the pure in-memory version returning `(PreviewInfo, Vec<u8>)`.

```json
{
  "out_path": "out/bridge-reference.flac",
  "start_bar": 4,
  "bars": 2,
  "tail_seconds": 1.5,
  "mode": "mix"
}
```

- `mix` prints the pre-master signal.
- `project` prints the committed master when enabled, otherwise the raw mix.
- `preview` is the default. It uses the committed master, or the existing preview normalization when the master is disabled.

WAV stores finite IEEE float32 samples, including peaks above 1. FLAC losslessly stores signed 24-bit PCM. Conversion rounds to the nearest multiple of 1/8,388,608 with no dither. Negative full scale maps to −8,388,608 and positive full scale maps to 8,388,607. Values outside [−1, 1] fail the FLAC delivery. Lower the offending level or select WAV. Independent quantization of multiple stems can leave a small residual when summed. Each FLAC file carries final frame counts and a PCM checksum in its STREAMINFO header.

## Filesystem and worker integration

Use `check_export_destination(path)` for early, read-only feedback. For a stereo FLAC also call `check_flac_path(path)` to validate the suffix. Pass the entire new destination, such as `out/my-take`, after preparing the trusted parent `out`. A preflight never reserves a name. Both writers check again when they create the actual destination. Surface `StudioError.detail` to the caller unchanged. It identifies missing parents, collisions, bad paths, range errors and encoding or write failures.

These functions accept absolute or relative paths. Empty components, dot segments, trailing slashes, control characters, surrounding whitespace and reserved path punctuation fail validation. Symbolic links cannot serve as parent directories. On Linux each component opens without following links, and a held directory descriptor under `/proc/self/fd` anchors child operations through the host filesystem service. The native path requires Linux procfs and permission for native child operations. Blood's virtual filesystems use their own paths.

The exporter exclusively creates a private directory and new files. It checks output lengths, flushes data, closes all file handles and verifies the destination again before success. On a returned failure it attempts to remove only entries it created and can still identify, then the empty folder. It never recursively deletes the target or replaces existing files. The folder is visible during a render. A crash, a changed file identity or failed filesystem cleanup can leave partial files. Preserve any cleanup warning in the UI. Use the successful report as the completion signal and choose a new name for a retry.

Run on an offline worker that owns a snapshot. Declare `needs { std.sys.Fs }` on the worker entry and its caller. Blood passes the filesystem service into `std.sys.Thread.spawn`. The worker can return the report alone, with no song-length per-track buffers crossing to the UI. A stereo FLAC uses one whole mix for mastering and metering. The stem path streams separate files using one block of taps, a small PCM buffer per file and a shared encoded-packet scratch buffer. The live session leaves the tap vector empty.

## Shared timing and mixer integration

`begin_mix_pass(doc, start, bars, tail_seconds)` validates the range and creates a fresh session with the full arrangement as the loop. `next_mix_block` prerolls from zero, yields the printed slice of each block, and stops scheduling notes at the requested end before rendering releases. Song-time blocks remain aligned even when a requested start cuts through a block. Earlier sustain, sidechain state and feedback therefore reach the first printed sample.

`mix_bar_frame(s, bar)` resolves each absolute bar boundary through the conductor. The first sample at or after each boundary belongs to the following interval. Start and exclusive end are resolved independently, including across tempo or meter changes. Split blocks preserve their original tap offsets.

The stereo renderer can use the same iterator with the tap vector left empty.

```blood
let (s, pass) = begin_mix_pass(doc, start, bars, tail_seconds)?
let samples: Vec<f32> = Vec.with_capacity(2 * (pass.length - pass.offset))
while next_mix_block(mut s, mut pass)? is .Some(span) {
    let (skip, n) = span
    for i in skip..n {
        samples.push(s.mix_l[i])
        samples.push(s.mix_r[i])
    }
}
audio.Buffer { sample_rate: audio.SR, samples }
```

`stereo_print_buffer(doc, args)` and `stereo_print_info(path, buf)` are reusable for the WAV mode selection and metering steps.

## Verification

Run `blood test daw/stems_tests.blood --release --guard` for the export suite. Tests decode the delivered files, compare each channel against the pre-master reference, check the compressor key under solo, and inject partial writes, header, sync and close errors. Two host workers also contend for one destination.

Run `python3 -B scripts/check_delivery.py out/tympanic-studio` with FFmpeg and ffprobe. This compares a 7/8 to 5/4 excerpt against uninterrupted playback, checks the release tail, sums six instrument files and both stereo returns, and verifies the mastered FLAC and every FLAC checksum. It uses a temporary folder.

For a manual check, export matching WAV and FLAC sets plus a stereo `mix` reference over the same range and tail. Inspect 48 kHz stereo and exact frame counts with `ffprobe`. Decode WAV as `f32le` and FLAC as `s24le` with FFmpeg. Compare the ordered float32 sum with the unmastered reference, sign-extend each 24-bit sample and divide by 8,388,608. The per-sample FLAC error is at most half a step away from the positive endpoint, where the bound is one step. The MD5 of the decoded interleaved PCM must match STREAMINFO.
