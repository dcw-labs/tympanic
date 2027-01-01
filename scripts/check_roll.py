#!/usr/bin/env python3
"""Check mouse placement, zoom, drawing and history in a native Studio window."""
from __future__ import annotations

import subprocess
import time

from check_live_studio import Client, process, request_close, run_isolated, studio_id, until


def exercise(binary, work):
    endpoint = work / "roll.sock"
    with process(binary, "studio", "--mcp", endpoint) as gui:
        wid = until(lambda: endpoint.exists() and studio_id())
        with process(binary, "mcp", "--connect", endpoint) as link:
            client = Client(link)

            def send(*args):
                subprocess.run(["xdotool", *map(str, args)], check=True, timeout=5)

            def key(name):
                send("key", name)
                time.sleep(0.12)

            def notes():
                return client.call("list_notes", track_idx=3)["notes"]

            def lanes():
                return client.call("get_automation", track_idx=3)["lanes"]

            def changed():
                return client.call("session_info")["modified"]

            def undo():
                key("ctrl+z")
                until(lambda: not changed(), 3)

            # These are window-relative points read from the presented roll.
            # A nonzero window origin distinguishes desktop and client space.
            send("windowmove", wid, 64, 50, "windowfocus", "--sync", wid)
            initial = notes()
            assert not lanes() and not changed()
            for width, height, top, bottom in [(1320, 820, 486, 583), (1024, 720, 400, 483)]:
                send("windowsize", wid, width, height)
                time.sleep(0.35)
                # The native inspector should use the same worker as MCP,
                # auto-audition only this local action and keep undo clean.
                send("mousemove", "--window", wid, 210, 132, "click", 1)
                time.sleep(0.18)
                send("mousemove", "--window", wid, 39, 445, "click", 1)
                proposal = until(lambda: client.call("session_info").get("proposal"), 5)
                assert proposal["previewing"] and proposal["title"] == "Euclidean"
                assert len(notes()) > len(initial) and not changed()
                client.call("review_edits", id=proposal["id"], action="reject")
                assert notes() == initial
                send("mousemove", "--window", wid, 50, 132, "click", 1)
                for zoom, expected_tick in [("0", 0), ("ctrl+equal", 1920)]:
                    key(zoom)
                    # Transport + two navigation rows + panel insets + tools
                    # + loop ruler put the first pitch row at y=182.
                    send("mousemove", "--window", wid, 335, 187, "click", 1)
                    until(changed, 3)
                    events = notes()
                    assert len(events) == len(initial) + 1
                    note, = (n for n in events if n["selected"])
                    assert (note["pitch"], note["start_tick"]) == (84, expected_tick), note
                    undo()
                    assert len(notes()) == len(initial)
                    key("ctrl+shift+z")
                    until(changed, 3)
                    assert notes() == events
                    undo()
                key("0")
                key("a")
                key("b")
                # Sweep 1/4, 1/2 and 3/4 of the visible time, bottom to top.
                for i, x in enumerate((1, 2, 3)):
                    px = round(332 + (width - 348) * x / 4)
                    py = round(bottom + (top - bottom) * i / 2)
                    send("mousemove", "--window", wid, px, py)
                    if i == 0:
                        send("mousedown", 1)
                    time.sleep(0.12)
                send("mouseup", 1)
                until(changed, 3)
                lane, = lanes()
                assert lane["target"]["control"] == "volume", lane
                values = {p["tick"]: p["value"] for p in lane["points"]}
                for tick, value in [(1920, 0.0), (3840, 0.5), (5760, 1.0)]:
                    assert tick in values and abs(values[tick] - value) < 0.025, values
                undo()
                assert not lanes()
                key("b")
                key("a")
                print(f"Verified {width}x{height} roll preview, hit, zoom, redo, pencil and gesture undo.")
            # Compact window, with MCP Full access. Confirm the popup blocks
            # ordinary edit keys and restores the exact sequence in one jump.
            def click(x, y):
                send("mousemove", "--window", wid, x, y, "click", 1)
                time.sleep(0.18)

            key("Escape")
            empty = notes()
            assert not any(note["selected"] for note in empty)
            rev = client.call("session_info")["revision"]
            key("ctrl+u")
            click(97, 436)  # Unavailable Quantize
            assert notes() == empty and client.call("session_info")["revision"] == rev
            key("ctrl+i")
            assert all(note["selected"] for note in notes())
            key("ctrl+i")
            assert notes() == empty and client.call("session_info")["revision"] == rev
            key("ctrl+a")
            before = notes()
            click(212, 380)  # Clear all…
            key("Delete")    # Must not reach the selected notes behind the dialog
            key("Escape")
            assert notes() == before and not changed()
            click(212, 380)
            click(655, 425)  # Clear all notes, including any outside the song
            until(lambda: not notes(), 3)
            assert changed()
            click(898, 64)   # History
            click(761, 126)  # Undo one
            until(lambda: not changed(), 3)
            assert notes() == before
            print("Verified Clear all, Escape, confirmation and Edit history against live MIDI.")
            request_close(wid)
            assert gui.wait(timeout=8) == 0


if __name__ == "__main__":
    run_isolated(__file__, __doc__, exercise)
