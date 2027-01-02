# Make space for a part

Choose **Mix → Make space** or **Ctrl+Shift+M**. Pick the track that should stay clear, then select **Whole song** or **Loop**. Start with the default 3 dB maximum cut. **Analyze mix** measures an isolated render while Studio stays usable.

- **RMS** and **Peak** are the strip's average level and sample peak in dBFS. **Overlap** estimates how much energy occupies the same frequencies at the same time as the focus part, separately for each stereo channel. Doubling a melody on purpose can score high. Use your ears before applying a change.
- Colored dips show proposed expression cuts. Other rows show notes. Click the graph to seek to a bar. The **Cut** column is the largest suggested reduction.
- Up to three eligible tracks are included initially. Click **Included** to leave one out or **Include** to add one. You can choose up to four. Existing expression lanes, even bypassed ones, and MIDI Learn assignments to expression are protected.
- **Review** stages the combined edit in Co-producer. Compare **A Original** and **B Preview**. Choose **Apply changes** for one undo step or **Reject** to leave the mix alone. To refine the result, open the track's **Expression** lane in the piano roll. Mastering should follow any mix changes.

## What Studio measures

A worker renders from song start to preserve sounding notes and effect tails. It measures only the requested bars. Every instrument tap follows its inserts, fader, expression and pan, before the shared returns and master. The starter drum kit is an ordinary track and is included; a legacy hidden starter beat stays outside the comparison until printed to MIDI.

The analyzer uses 2,048-frame stereo Hann windows with 50% overlap at 48 kHz. For each of 16 frequency bands and each channel it sums the lesser of the focus power and the other strip's power. The fraction relative to the focus is a similarity measure. It cannot identify the part you intend to hear. The selected track supplies that choice.

Studio groups the evidence into 120-tick cells. It ignores very quiet passages, reduces the response during decays, and draws smooth CC11 curves returning to unity at the range edges. Cuts never boost the signal or exceed the chosen cap. The curves affect the same strip's sends. Faders, notes, pan and the focus part remain unchanged.

## Assistants

- In **Co-producer → Ask**, select the same track and range after measuring. The optional local model receives a summary of current results. It can request the selected curves with `use_measured_mix`. Studio rechecks the selection, range and revision before staging anything.
- Run the **mix-check** MCP prompt or call `analyze_mix` with `{"track_idx":3,"max_cut_db":2.5,"max_tracks":2}`. Optional `start_bar` and `bars` limit the range. Use `propose:true` and the current `expected_revision` to request a pending edit. Include `brief_id` when responding to an artist request. If nothing qualifies there is no proposal.
- The model, MCP and desktop use the same measured curves. No audio leaves Studio through the analysis tools. A separate full-access client can use the file export tools.
