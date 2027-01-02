# Tympanic Studio — UX / IA Review

_Perspective: a musician opening the app for the first time, with the Ableton Live 12 Reference Manual as the reference for layout, structure and behaviour. Written without breaking any MCP capability._

## 1. What already works (keep it)

- **Control bar is genuinely Ableton-like.** Transport on the left (Rec / Stop / position / BPM / length / Loop), context on the right (key, mode, Fold, grid, Undo, Redo, Export). `daw/ui.blood:1236`.
- **Five workspaces + sub-tabs** (`daw/workspace.blood:60-110`) match the Arrange / Clip / Device 3.12 mental model: everything has one home.
- **Bottom status line + contextual hints** (`daw/ui.blood`, `daw/co_view.blood:316`, `daw/project_panel.blood:408`) — the manual's Status Bar concept (3.2).
- **Device → Focus is very close to Live's Device View**: device chain / tabs, waveform, macros, keyboard, FX returns, master scope. The new Piano Roll (`out/ux4/roll-normal.png`) is clearly a DAW editor.
- **Unified review contract.** One pending proposal, A/B with matched preview, Apply is one undo step, revision guard, Review vs Full access. This is a real asset — do not weaken it.
- **Playhead/loop/quality cues** ("PipeWire live", loop brace, ghost notes, "Drag velocity · Right-click any knob to automate").

---

## 2. Structure map (as implemented)

```
CONTROL BAR   Rec | Stop | Bar 1.2 | 126 BPM - + | -4  8 bars  +4 | Loop || F# Dorian Fold F 1/16 | Undo Redo Export | Find Save
WORKSPACES    Compose      Sound            Mix                       Co-producer        Project
sub-tabs      Roll Beats   Instruments      Mixer Make-                (single page)      (single page)
              Arrange      Device           space Master Scope
              Clips Tempo  Perform
```

---

## 3. Confusing parts (ranked)

### A. Naming is inconsistent on the same surface

| Thing | Names in the product today | Where |
| --- | --- | --- |
| The AI workspace | **Co-producer** (tab) / **Review •** (tab when a proposal exists) / `.Assistant` (page enum) / **Artist brief** (panel heading) | `workspace.blood:64`, `co_view.blood:261` |
| Sending a request | **Ask**, **Post to MCP**, **Advice only**, **Withdraw**, **Request N · Revision N** | `co_view.blood:270-279` |
| Local generation | **Local ideas**, **Variation 1**, **Each idea opens for review.** | `co_view.blood:239-246` |
| The mix helper | sub-tab **Make space**, page enum `.Focus`, header **Focus**, docs **Mix assistant** | `workspace.blood:107`, `focus_view.blood:26,89` |
| Applying | **Apply**, **Keep**, **Print…**, **Stage a part** | `assistant.blood`, `ui.blood:1243`, `co_view.blood:249` |
| A/B | **A Original / B Preview** in Review, **A • Arrangement / B • Clips** in Clips, **A Room / B Echo** returns | `co_view.blood:388`, `clip_panel.blood:102`, `mixer_view.blood:219` |
| Track length | **8 bars** with `-4/+4` buttons, **loop_bars** in the JSON, **Whole song** in Co-producer, **Loop 2–3** in the toolbar | `ui.blood:1253-1256`, `project_panel.blood:378` |

**Why it hurts:** the same word (`Review`, `Loop`, `A/B`, `Apply`) means three different things, and a single workspace has three names. A musician can't build a mental model; an agent can't reliably refer to a feature in prose.

**Fix:** one name per concept, used in the tab, the header, the status line, the docs and the MCP prompt. Suggested table:

| Concept | Call it | Don't also call it |
| --- | --- | --- |
| The workspace | **Co-producer** | Assistant, Review, AI |
| The text box | **Ask** | Brief, Artist brief, Request |
| The card on the right | **Proposal** (when pending) / **Inspect** (when idle) | Review • |
| The local generator | **Generate** (with **Seed**, not Variation) | Local ideas |
| The mix helper | **Make space** everywhere | Focus, Mix assistant |
| Applying a proposal | **Apply** (proposal) / **Keep** (a recorded take only) | Print, Stage |
| Song length | **Song length**; loop range is **Loop** | bars, loop_bars |

### B. The AI surface is split across two places and shows plumbing first

- **Inspect vs Ask vs Proposal** are three modes in one two-column page (`co_view.blood:396-432`). When nothing is pending the right card shows "Arrangement check" (a bar chart). When something is pending the right card becomes A/B review. Users never see "I asked for something" and "I can compare" together.
- **Connection plumbing is on the main panel**: `127.0.0.1`, a Port field, `Scan`, `Next model`, `MCP Off/Review/Full`, `Copy config`, `1 listener · /run/user/1000/tympanic.sock`, `Revision`, `Request id`. All useful for an operator, all noise for a musician.
- **"Review lets clients inspect and propose. You approve edits here."** is the only sentence explaining what the connection does, and it's at the bottom (`co_view.blood:331`).
- **"Advice only"** is an unlabeled mode switch whose state is reflected only by button tint (`co_view.blood:271`).
- **Two parallel sources of truth.** Either the local model or MCP can be attached; the header prints `Model + MCP` or `OFFLINE` (`co_view.blood:263`), but nothing tells the user **where a proposal came from** on the proposal card itself.

**Fix:**
- Split the page into an obvious three-part flow: **left = what you ask** (Ask box + Generate presets), **right = what will happen** (Proposal card, or the inspection summary when idle), **top-right = a single status chip** that opens a **Connections** popover on click. Move IP / port / Scan / MCP mode / socket / listeners / Copy config into that popover.
- Contextual status chip: `Local model · ready`, `MCP · Connected (2 clients)`, `Offline` — one line, click to configure.
- On the proposal card add **Source** (`Local model`, `MCP client name` from the JSON-RPC `clientInfo`, or `Built-in`), **Requested:** the quoted brief, and **Replaces whole song** warning when the proposed track count differs.

### C. Effect communication is sparse where the change is biggest

Ableton's rule (3.2, 5.4.2, 27.2): the *status bar* names the thing under the pointer, and the *undo history* names every action so you can jump back to before it. Tympanic has the status line, but:

- **Undo/Redo are two pills with no history.** `studio_changes`/`history.blood` already records a labelled frame per edit (`EditFrame.label`), but nothing shows the list. A musician can't see "what did the agent do?" — the single most important question for AI collaboration.
- **The proposal title is the only description of the edit** until you read "Changes · 1". Changes are three small columns (item, before, after) with no grouping, e.g. `7  New track  -  Solo Clarinet / …` (`co_view.blood:352-380`). A track add looks like a table row.
- **Apply has no confirmation**, and for `suggest_game_music` it replaces the whole song. It is undoable, but nothing on the button or card says so; the reassurance only appears in the doc, not in the UI.
- **Status messages are sometimes operator language**: `"MCP measurements sent to MCP"` (`focus_panel.blood:46`), `"Request available to the connected MCP client"` (`brief.blood:57`), `"Review • Melodic reply"`, `"B • ..."`, `"MCP •"` top-bar badge.
- **Bare numbers on the mixer**: `A Room -40.5`, `B Echo -54.1` (`mixer_view.blood:219`) are meter dB values with no unit and read like gain. `Master · Bypass` is a two-state label whose action is unclear ("bypassing what?").
- **"Loop" is used for two concepts**: transport loop enable, loop start bar, and song length. The header shows `8 bars` and a separate `Loop` pill; the Arrange toolbar has `Bars 2–3 | Loop | Full song`. Three different loop syntaxes.
- **Keyboard hints duplicate the bottom bar** and sometimes conflict (Piano Roll has a whole row of `Legato Quantize Dup Snap`, `-12 +12 Delete Clear Even`, `Cut Copy Paste Join Fit`, `Velocity -4 +4 Split at head`, `Space · Play / stop` — 18 buttons with one-word verbs, no grouping label).

**Fix — one "what just happened / what will happen" contract:**
1. Every edit goes through `EditFrame.label`; show an **Undo history** popover from the Undo pill (list of labels, click to jump). This instantly answers "what did the agent do?"
2. Proposal card gets a **summary line in plain music terms** generated from the same change data: e.g. `Adds track 7 "Solo Clarinet" with 3 notes in bars 1–4` / `Raises Expression on Crystal JRPG Lead in bars 1–4` / `Replaces the whole song (16 tracks)`. Keep the detailed table under a disclosure.
3. `Apply` becomes `Apply changes` and, when the edit is destructive/whole-song, the card shows `Undo restores the current song` right next to it.
4. Always report units and target: `Room return · -40.5 dB`, `Master chain · Bypassed (click to compare)`.
5. Reserve the word **Loop** for the transport range; rename the song-length control **Song length**, and the `loop_bars` field in prose to **song length**.
6. Group Piano Roll action rows under small captions (Edit / Pitch / Time / Clipboard), or collapse them into an overflow menu. The grid is the point of the page.

### D. Agents are invisible until they do something

- The top bar shows `MCP •` or `MCP review` (`workspace.blood:75`), and the Ask panel shows `listeners`, but there is no persistent cue that a client is **watching and can propose**. Users are surprised by a card appearing.
- MCP Review / Full are toggle pills (`co_view.blood:322-323`) where "Full" is dangerous-sounding and confirmed by a second click ("Allow full"). The two modes aren't explained as **what can happen** (Read + propose vs. Read + edit).
- After an MCP proposal is applied/rejected, the client learns via `session_info.last_review` (`brief.blood` / `assistant.blood:159`), but the UI only flashes a status for one line; there is no "MCP client noticed" or resume of the thread.
- A posted brief is a **one-shot request**; "Withdraw" is the only action, and when the client replies the panel auto-shows the reply but not the resulting proposal title together.

**Fix (keeps power, adds comprehension):**
- Connection chip should read as capability: `MCP · Can read + suggest (Review)` or `MCP · Can edit directly` with a lock icon, and tooltip listing the top 5 permission categories (Read / Propose / Edit / Transport / Files). Double-confirm only for the edit category.
- When a client is connected, show a passive **"Co-producer connected"** chip that glows when a request is received and when a proposal arrives (`Proposal from <client name>`).
- Make the **client name** visible: capture `clientInfo.name` in the MCP initialize handshake and store it for the status chip and the proposal source line. MCP has the identity already; the UI simply discards it today.
- Keep the brief one-shot but show **Request → Reply → Proposal → Apply/Reject** as a small vertical timeline in the right card when a brief is active for the selected revision. That is the whole agent loop on one screen.

### E. A few precise misfits with DAW conventions

- **Rec / Play / Stop** — when a take exists, `Rec` turns into `Keep` (`ui.blood:1243`) without warning; there is no `Discard` visible in the transport (Esc discards). Live's control bar has fixed Rec/Play/Stop shapes. Keep the `Keep / Discard` flow in a visible **Take** banner instead of mutating the Rec button's label.
- **Mode toggles that are just tinted text**: `Advice only`, `Track mix`, `Ghosts`, `Snap`, `Log`, `Fold F` (Fold to scale). Live uses consistent "off = neutral pill, on = coloured pill" plus text that includes the target (`Fold to scale`). `Fold F` is cryptic.
- **The `1/16` grid without label** and the `-4 / +4 / 8 bars` trio: in the top bar `-4` looks like "minus four bars" but the button directly left of the length, while `-  +` around `126 BPM` duplicates the same visual grammar for tempo. Fine once you know it; consider using `–` / `+` buttons attached to the value (`8 bars ▾`) rather than free-floating buttons.
- **`Bars 2–3 | Track 4 | Notes + lanes`** row in Arrange reads like state but also acts as buttons; there is no visual clue which parts are editable vs. read-only. In Live, selection scope is the brace on the ruler, not a toolbar of state chips.
- **"Play" appears 5 times on one screen** (transport Play, Space hint, playhead, preview, audition). Not a defect, but the status bar should say the *effect* (`Playing loop 2–3`, not `B • original`).
- **"Make space"** is a good verb for a mixing action but the page also does inspection and lane generation; "Focus" and "Mix assistant" should disappear from all copy in favour of Make space + one sentence (`Finds overlapping parts and suggests expression cuts.`) visible at the top, not only in an empty-state hint (`focus_view.blood:154`).

---

## 4. Proposed target structure (small, not a redesign)

Keep the control bar and five workspaces. Change within them:

```
CONTROL BAR  [Transport] [Position] [Tempo] [Song length ▾] [Loop ◧] ... [Key][Scale][Fold to scale][Grid ▾] [Undo ▾ history][Redo][Export] ... [● Local model / MCP: Review ▾][Find][Save]

COMPOSE      Piano Roll  Beats  Arrange  Clips  Tempo
SOUND        Instruments  Device  Perform         (tabs: Voice Modulation Rack Effects Stage)
MIX          Mixer  Make space  Master  Scope
CO-PRODUCER  Ask          |  Right card:  Inspect (idle) or Proposal (pending)
             Generate     |    - Source / requested brief / plain-language summary
             Connections▾ |    - A Original / B Preview / Reject / Apply changes
PROJECT      Project  MIDI + Audio  Recovery
```

Key moves:
1. **Co-producer right card is always the "effect" card.** Idle → "Arrangement check" stays but gets a one-line "No proposal pending. Ask or Generate to create one." Pending → Proposal with source, request, plain summary, A/B.
2. **Connections popover** owns IP, port, Scan, model picker, MCP Off/Review/Full, socket path, listeners, Copy config. The header only shows a chip: `Offline` / `Local model` / `MCP review` / `MCP full`.
3. **Generate** section holds Answer / Bass / Voicings / Duo and the five game styles; it uses the word **Seed**, and its buttons say `Generate` → the proposal appears on the right.
4. **Undo history popover** from the Undo pill (labels already exist).
5. **Playable proposals**: clicking A/B should also optionally solo/play the proposed track (already possible via Play), but the card should say `Audition B` and show what will be heard.

---

## 5. How to keep MCP and agentic power intact

The proposal model is the right spine. Only the presentation changes:

- **Tool names stay** (`propose_edits`, `review_edits`, `get_brief`, `reply_to_artist`, etc.). Add a **`source.client_name`** field to `ProposalInfo` and `SessionInfo`, from MCP `clientInfo`; the UI then says "Proposal from Claude Desktop" rather than "Proposal 1".
- **Add one read tool** `explain_proposal` (or include a `summary` string in `ProposalInfo`): plain-language description generated from the same `ProjectChange` list the UI uses. Agents get a natural-language label to speak, the UI gets a consistent one to show. Keep `changes` structured for clients.
- **UX9A preserves the `expected_revision` and `brief_id` checks.** The session-only [`last_review` receipt](../MCP.md#live-updates) records `apply`, `reject` or `superseded`. Studio reports `superseded` when an edit withdraws a proposal. Only Full clients can call `review_edits`, which accepts `preview`, `original`, `apply` or `reject`.
- **Connection chip = the only UI change agents need**: `ClientInfo.name`, mode, and last request time. Everything else can remain in the JSON over the wire.
- **Multi-client visibility:** if a second client connects, show `+1` on the chip and list names in the popover. Listeners already counted (`s.listeners`).
- **Tool descriptions are read by models, not users** — leave them, but make sure the UI and tool descriptions use the same nouns (Proposal, Apply, Song length) so a model quoting tool output matches what the screen says.

---

## 6. Top 10 changes, in order

1. One name per thing (table in §3A). Pure copy, biggest comprehension win.
2. Undo history popover from the existing `EditFrame.label`.
3. Co-producer: move connection plumbing into a popover; header chip shows only mode.
4. Proposal card: Source + requested text + plain-language summary + "Undo restores current song".
5. Surface `clientInfo.name` from MCP on the chip and proposal card.
6. Rename "Variation" → "Seed", "Advice only" → "Answer only (no edits)", "Local ideas" → "Generate".
7. Units and targets on every meter label (Room/Echo dB, Master state).
8. Keep/Rec: move take decisions to a visible banner; transport buttons keep shape.
9. Group Piano Roll action rows under captions (Edit / Pitch / Time / Clipboard) and give `Fold to scale`, `Grid 1/16` labels.
10. Make `Make space` the single name and always show its one-line purpose at top.

## 7. Files to touch

- `daw/workspace.blood` — nav labels, connection chip, undo popover hook
- `daw/co_view.blood` — split into Ask / Generate / Connections popover; proposal card summary + source
- `daw/assistant.blood`, `daw/mcp_server.blood` — pass `clientInfo.name` into `ProposalInfo`/`SessionInfo`; optional plain `summary`
- `daw/mixer_view.blood` — units/state labels
- `daw/ui.blood` — transport, undo history button, take banner
- `daw/focus_view.blood` — title/hint copy
- `daw/brief.blood`, `daw/co_producer.blood` — status strings in user language (`MCP measurements sent to MCP` → `Mix analysis ready for your co-producer`)
- docs: `MCP.md`, `STUDIO.md`, `LOCAL_MODEL.md` — vocabulary sync
