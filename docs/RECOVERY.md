# Keeping work safe

**Ctrl+S** saves the current project. **Ctrl+Shift+S** opens the desktop **Save As** dialog. Choose a different path to keep the original. Studio asks before replacing an existing destination. MIDI imports and recovered sessions begin with no project path.

Studio checks the last file it opened or saved before replacing it. If another window changed or removed that version, choose a new name or confirm the replacement. Another change while the prompt is open cancels that save. MCP clients must set `overwrite: true` to confirm a conflict or replace an unrelated existing file. New project files are owner-only.

On Linux the final check and atomic rename share a short directory lock between Studio writers. Other applications can ignore advisory locks. Keep separate copies when editing in another program.

## Crash recovery

Studio starts a private recovery copy after two seconds without edits. During continuous editing it checks for a checkpoint every 15 seconds. This runs between completed gestures. Recording, auditioning an unapproved edit and unfinished drags defer the next checkpoint. Use **Space** to keep a take before saving.

- On the next normal launch **Project → Recovery** lists interrupted sessions newest first. **Open a copy** restores the selected document as an unsaved project. Save it under a new name. The interrupted copy remains available until **Delete backup** is confirmed.
- The current window's own snapshot clears after saving, undoing back to the saved state, or confirming discard and quitting. Another running window's copy stays locked and hidden. Each window owns one of 24 slots.
- **Recovery off** or **Recovery failed** means you should save manually. Open the Recovery panel for details. `studio --no-recovery` disables automatic snapshots and discovery for this launch. The standalone MCP server has no autosave.
- Files live under `$XDG_STATE_HOME/tympanic/recovery/` or `~/.local/state/tympanic/recovery/`. Each `window-N.tympanic.json` is a self-contained Studio document written by a background worker with owner-only permissions. Adjacent lock files contain no project data. A partial write leaves the prior completed copy in place.
- Undo history, model requests, pending proposals, live input and active takes are transient. An interruption can lose edits since the last completed checkpoint.

Run `python3 -B scripts/check_recovery.py out/tympanic-studio` for an isolated Xvfb test with concurrent windows, a forced exit of a disposable process, recovery and a clean discard.
