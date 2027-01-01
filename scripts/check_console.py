#!/usr/bin/env python3
"""Check Arrange control, resizable MIDI dock and automation edits against live MCP."""
import subprocess
import time

from check_live_studio import Client, process, request_close, run_isolated, studio_id, until


def exercise(binary, work):
    endpoint = work / "console.sock"
    with process(binary, "studio", "--mcp", endpoint) as gui:
        wid = until(lambda: endpoint.exists() and studio_id())
        with process(binary, "mcp", "--connect", endpoint) as link:
            client = Client(link)

            def send(*args):
                subprocess.run(["xdotool", *map(str, args)], check=True, timeout=5)
                time.sleep(0.15)

            def click(x, y, button=1):
                send("mousemove", "--window", wid, x, y, "click", button)

            def tracks():
                return client.call("session_info")["tracks"]

            def lanes():
                return client.call("get_automation", track_idx=0)["lanes"]

            send("windowmove", wid, 60, 30, "windowsize", wid, 1024, 720, "windowfocus", "--sync", wid)
            send("key", "ctrl+g")
            def arrangement():
                state = client.call("session_info")
                data = [client.call("list_notes", track_idx=i)["notes"] for i in range(len(state["tracks"]))]
                return state["loop_bars"], data

            bars, original = arrangement()
            assert bars == 4 and len(original[3]) == 10
            click(300, 537)  # Empty track 5
            revision = client.call("session_info")["revision"]
            send("key", "Delete")
            assert arrangement() == (bars, original) and client.call("session_info")["revision"] == revision
            click(300, 462)  # Back to track 4, bar 1
            send("key", "Delete")
            length, scoped = arrangement()
            assert length == bars and len(scoped[3]) == 7
            assert scoped[:3] == original[:3] and scoped[4:] == original[4:]
            send("key", "ctrl+z")
            assert arrangement() == (bars, original)
            click(242, 131)  # Clear selection matches Delete, including its track scope.
            assert arrangement() == (length, scoped)
            send("key", "ctrl+z")
            revision = client.call("session_info")["revision"]
            click(983, 131)  # Delete time…
            send("key", "Delete", "Escape")
            assert arrangement() == (bars, original) and client.call("session_info")["revision"] == revision
            click(983, 131)
            click(666, 425)
            length, shortened = arrangement()
            assert length == bars - 1 and all(len(shortened[i]) < len(original[i]) for i in (0, 1, 2, 3, 5))
            assert client.call("session_info")["revision"] == revision + 1
            send("key", "ctrl+z")
            assert arrangement() == (bars, original) and not client.call("session_info")["modified"]
            print("Verified scoped Clear, Delete time confirmation, cancellation and whole-song undo.")
            before = tracks()[0]["volume"]
            notes = client.call("list_notes", track_idx=0)
            assert not lanes()
            click(610, 131)  # Track mix
            click(82, 294)   # First track, volume
            until(lambda: abs(tracks()[0]["volume"] - (82 - 22) / 94 * 1.25) < 0.01, 3)
            send("key", "ctrl+z")
            until(lambda: tracks()[0]["volume"] == before, 3)
            click(161, 286, 3)  # Pan opens the matching lane in Arrange
            send("mousemove", "--window", wid, 512, 382, "mousedown", 1)
            for y in (350, 320):
                send("mousemove", "--window", wid, 512, y)
            send("mouseup", 1)
            assert not client.call("session_info")["modified"]
            # This location was in the ruler before the drag. It now draws a note.
            click(556, 428)
            until(lambda: len(client.call("list_notes", track_idx=0)["notes"]) == len(notes["notes"]) + 1, 3)
            send("key", "ctrl+z")
            until(lambda: client.call("list_notes", track_idx=0) == notes, 3)
            # Delete just the selected point.
            click(540, 655)
            until(lanes, 3)
            lane, = lanes()
            assert lane["target"]["control"] == "pan" and len(lane["points"]) == 1, lane
            send("key", "Delete")
            until(lambda: not lanes(), 3)
            assert client.call("list_notes", track_idx=0) == notes
            send("key", "ctrl+z")
            until(lambda: lanes() == [lane], 3)
            send("key", "ctrl+z")
            until(lambda: not client.call("session_info")["modified"], 3)
            request_close(wid)
            assert gui.wait(timeout=8) == 0
            print("Verified Arrange volume, docked pan automation, point deletion and undo over MCP.")


if __name__ == "__main__":
    run_isolated(__file__, __doc__, exercise)
