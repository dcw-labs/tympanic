#!/usr/bin/env python3
"""Check numeric entry and User Bank replacement in an isolated native window."""
from __future__ import annotations

import subprocess
import time

from check_live_studio import Client, process, request_close, run_isolated, studio_id, until


def exercise(binary, work):
    endpoint = work / "device.sock"
    with process(binary, "studio", "--mcp", endpoint) as gui:
        wid = until(lambda: endpoint.exists() and studio_id())
        with process(binary, "mcp", "--connect", endpoint) as link:
            client = Client(link)

            def send(*args):
                subprocess.run(["xdotool", *map(str, args)], check=True, timeout=5)
                time.sleep(0.15)

            def click(x, y):
                send("mousemove", "--window", wid, x, y, "click", 1)

            def position():
                targets = client.call("get_automation", track_idx=3)["targets"]
                return next(t["base"] for t in targets if t["target"]["control"] == "synth"
                            and t["target"].get("slot", 0) == 0)

            def unchanged():
                return position() == initial and not client.call("session_info")["modified"]

            send("windowfocus", "--sync", wid, "windowsize", wid, 1024, 720)
            time.sleep(0.3)
            initial = position()
            click(365, 542)  # Synth beside the Piano Roll patch selector
            click(302, 92)  # Focus
            click(526, 92)  # Type value
            click(115, 405)
            assert unchanged()
            send("type", "--delay", 15, "103")
            send("key", "Return")
            assert unchanged()
            send("key", "Escape")
            send("mousemove", "--window", wid, 115, 405, "keydown", "ctrl", "click", 1, "keyup", "ctrl")
            assert unchanged()
            send("type", "--delay", 15, "61.25")
            send("key", "Return")
            until(lambda: abs(position() - 0.6125) < 1e-5, 3)
            send("key", "ctrl+z")
            until(unchanged, 3)

            # The isolated XDG data folder starts empty. Store the current
            # preset by name, then replace it with an audibly different patch.
            bank = work / "data/tympanic/sounds.json"
            click(588, 128)  # Device Save
            click(492, 128)  # Save as new sound
            until(bank.is_file, 3)
            old = bank.read_bytes()
            assert len(client.call("list_user_sounds")["sounds"]) == 1
            client.call("set_knob", track_idx=3, target={"control": "synth", "slot": 0}, value=0.6125)
            until(lambda: abs(position() - 0.6125) < 1e-5, 3)
            click(588, 128)
            click(492, 128)  # Replace in User Bank…
            send("key", "Escape")
            assert bank.read_bytes() == old
            click(492, 128)
            click(646, 424)  # Replace sound
            until(lambda: bank.read_bytes() != old, 3)
            assert len(client.call("list_user_sounds")["sounds"]) == 1
            saved = bank.read_bytes()
            send("key", "ctrl+z")
            until(unchanged, 3)
            assert bank.read_bytes() == saved
            request_close(wid)
            assert gui.wait(timeout=8) == 0
            print("Verified Device selection, invalid entry, Escape, Ctrl-click, exact value and undo.")
            print("Verified new sound, cancel, confirmed replacement and separate project Undo.")


if __name__ == "__main__":
    run_isolated(__file__, __doc__, exercise)
