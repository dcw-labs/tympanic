#!/usr/bin/env python3
"""Exercise private autosaves, simultaneous windows and crash recovery on Xvfb."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import stat
import subprocess
import time

from check_live_studio import Client, process, request_close, run_isolated, until


def windows():
    result = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", "Tympanic Studio"],
                            capture_output=True, text=True, check=False)
    return {int(row) for row in result.stdout.splitlines()}


def click(wid, x, y):
    subprocess.run(["xdotool", "windowfocus", "--sync", str(wid),
                    "mousemove", "--window", str(wid), str(x), str(y),
                    "click", "1"], check=True)


@contextmanager
def window(binary, work, name, *args):
    endpoint = work / f"{name}.sock"
    seen = windows()
    with process(binary, "studio", "--mcp", endpoint, *args) as gui:
        wid = until(lambda: endpoint.exists() and next(iter(windows() - seen), None))
        with process(binary, "mcp", "--connect", endpoint) as link:
            client = Client(link)
            client.call("session_info")
            yield gui, wid, client


def exercise(binary, work):
    store = Path(os.environ["XDG_STATE_HOME"]) / "tympanic" / "recovery"
    original = work / "saved.json"
    recovered = work / "recovered.json"

    def copies():
        return sorted(store.glob("window-*.tympanic.json"))

    with window(binary, work, "first") as (gui, _, client):
        client.call("save_session_json", out_path=str(original))
        baseline = original.read_bytes()
        client.call("set_session", bpm=141, title="Recovery test")
        client.call("set_arpeggiator", track_idx=3, config={"enabled": True, "octaves": 3})
        client.call("draw_automation", track_idx=3, target={"control": "expression"},
                    start_tick=0, end_tick=1920, form="sine", from_value=0.3, to_value=0.8, cycles=2)
        primary, = until(copies, 9)
        saved = primary.read_bytes()
        assert stat.S_IMODE(primary.stat().st_mode) == 0o600
        snapshot = json.loads(saved)
        assert snapshot["title"] == "Recovery test" and snapshot["bpm"] == 141
        assert snapshot["tracks"][3]["arp"]["octaves"] == 3
        assert len(snapshot["tracks"][3]["automation"][0]["points"]) > 60
        assert str(work).encode() not in saved
        status = client.call("session_info")
        plan = client.call("propose_edits", expected_revision=status["revision"], title="Preview",
                           reason="Must stay out of backups",
                           edits=[{"tool": "set_session", "arguments": {"bpm": 199}}])
        client.call("review_edits", id=plan["id"], action="preview")
        with window(binary, work, "second") as (other, wid, remote):
            remote.call("set_session", title="Another window")
            until(lambda: len(copies()) == 2, 9)
            assert primary.read_bytes() == saved
            assert sorted(json.loads(p.read_bytes())["bpm"] for p in copies()) == [126, 141]
            remote.call("save_session_json", out_path=str(work / "two.json"))
            until(lambda: copies() == [primary], 8)
            request_close(wid)
            assert other.wait(timeout=8) == 0
        # Simulate a crash only on this disposable child in a private display.
        gui.kill()
        gui.wait(timeout=5)
        assert primary.read_bytes() == saved and original.read_bytes() == baseline

    with window(binary, work, "restore") as (gui, wid, client):
        assert not client.call("session_info")["modified"]
        # Native 1320x820 window. Open a copy without touching Save or Delete.
        click(wid, 82, 314)
        info = until(lambda: (p if (p := client.call("session_info"))["modified"] else None), 5)
        assert info["bpm"] == 141 and info["title"] == "Recovery test" and not info.get("proposal")
        assert info["tracks"][3]["arpeggiator"]["octaves"] == 3
        client.call("save_session_json", out_path=str(recovered))
        assert json.loads(recovered.read_bytes()) == snapshot
        assert original.read_bytes() == baseline and primary.read_bytes() == saved
        # Closing with a dirty project must ask. Only a confirmed discard
        # should release this window's own checkpoint.
        client.call("set_session", bpm=137)
        until(lambda: len(copies()) == 2, 9)
        request_close(wid)
        time.sleep(0.3)
        assert gui.poll() is None and len(copies()) == 2
        click(wid, 1250, 121)
        assert gui.wait(timeout=8) == 0 and copies() == [primary]

    with window(binary, work, "disabled", "--no-recovery", "--open", original) as (gui, wid, client):
        client.call("set_session", title="Transient")
        time.sleep(2.6)
        assert copies() == [primary] and primary.read_bytes() == saved
        client.call("history", action="undo")
        request_close(wid)
        assert gui.wait(timeout=8) == 0
    with window(binary, work, "editor", "--no-recovery", "--open", original) as (first, wid, editor), \
            window(binary, work, "collaborator", "--no-recovery", "--open", original) as (second, other, remote):
        editor.call("set_session", title="First edit")
        editor.call("save_session_json", out_path=str(original))
        remote.call("set_session", title="Second edit")
        blocked = remote.call("save_session_json", out_path=str(original), expect_error=True)
        assert "changed on disk" in blocked and remote.call("session_info")["modified"]
        assert json.loads(original.read_bytes())["title"] == "First edit"
        remote.call("save_session_json", out_path=str(original), overwrite=True)
        remote.call("set_session", title="Follow-up")
        remote.call("save_session_json", out_path=str(original))
        assert json.loads(original.read_bytes())["title"] == "Follow-up"
        assert stat.S_IMODE(original.stat().st_mode) == 0o600
        request_close(other)
        assert second.wait(timeout=8) == 0
        request_close(wid)
        assert first.wait(timeout=8) == 0
    print("Verified private checkpoints, isolated previews, crash restore, Save As, opt-out and concurrent save conflicts.")


if __name__ == "__main__":
    run_isolated(__file__, __doc__, exercise)
