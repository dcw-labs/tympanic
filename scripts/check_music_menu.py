#!/usr/bin/env python3
"""Exercise control-bar menus and tempo entry through a real Studio window."""
import subprocess
import time

from check_live_studio import Client, process, request_close, run_isolated, studio_id, until


def exercise(binary, work):
    endpoint = work / "menus.sock"
    with process(binary, "studio", "--mcp", endpoint) as gui:
        wid = until(lambda: endpoint.exists() and studio_id())
        with process(binary, "mcp", "--connect", endpoint) as link:
            call = Client(link).call

            def send(*args):
                subprocess.run(["xdotool", *map(str, args)], check=True, timeout=5)
                time.sleep(0.15)

            def click(x, y=24):
                send("mousemove", "--window", wid, x, y, "click", 1)

            def info():
                return call("session_info")

            def undo_one(before):
                assert info()["revision"] == before["revision"] + 1
                send("key", "ctrl+z")
                restored = info()
                assert restored["revision"] == before["revision"] + 2
                for name in ("bpm", "mode", "root_pc", "grid_ticks", "modified"):
                    assert restored[name] == before[name], name

            for width, height, key_x, mode_x, grid_x, bpm_x in (
                (1024, 720, 673, 717, 857, 365),
                (1320, 820, 921, 966, 1132, 568),
            ):
                send("windowfocus", "--sync", wid, "windowsize", wid, width, height)
                for x, column, row, field, expected in (
                    (key_x, width - 512, 96, "root_pc", 0),
                    (mode_x, width - 358, 96, "mode", "Ionian"),
                    (grid_x, width - 311, 222, "grid_ticks", 240),
                ):
                    before = info()
                    click(x)
                    click(column, row)
                    assert info()[field] == expected, (width, field, info()[field])
                    undo_one(before)

                # Xvfb maps several symbols to each function key. xdotool may add
                # Alt for the named symbols, so use its bare F6–F9 X keycodes.
                for key, field, expected in ((72, "root_pc", 10), (73, "mode", "Phrygian"), (74, "grid_ticks", 60)):
                    before = info()
                    send("key", key, "Down", "Return")
                    assert info()[field] == expected, (width, key, info()[field])
                    undo_one(before)

                before = info()
                click(bpm_x)
                send("type", "--delay", 20, "220.5")
                send("key", "Return")
                assert info()["revision"] == before["revision"]
                send("key", "ctrl+a")
                send("type", "--delay", 20, "137.25")
                send("key", "Return")
                assert info()["bpm"] == 137.25
                undo_one(before)
                send("key", 75)
                send("type", "--delay", 20, "50")
                send("key", "Escape")
                assert not info()["modified"] and info()["bpm"] == before["bpm"]
                print(f"Verified mouse and keyboard choices, tempo correction, Escape and one-step undo at {width}.")

            # Chords assigns Enter to Pin and advances to the next bar. A
            # held confirmation must not pin chords after the menu closes.
            send("key", "ctrl+h")
            before = info()
            send("key", 72, "Right")
            send("keydown", "Return")
            try:
                time.sleep(0.95)
                assert info()["root_pc"] == 7
            finally:
                send("keyup", "Return")
            undo_one(before)
            print("Verified that holding Enter commits one key change without pinning chords.")

            points = [dict(tick=480, bpm=115), dict(tick=960, bpm=130)]
            call("set_conductor", tempos=points)
            call("transport", seek_tick=480)
            before = info()
            send("key", 75)
            send("type", "--delay", 20, "142.5")
            call("transport", seek_tick=1200)
            send("key", "Return")
            assert call("get_conductor")["tempos"] == [dict(tick=480, bpm=142.5), points[1]]
            undo_one(before)
            assert call("get_conductor")["tempos"] == points
            send("key", "ctrl+z")
            assert not info()["modified"]
            request_close(wid)
            assert gui.wait(timeout=8) == 0
            print("Verified that a linked seek cannot redirect a typed tempo to another point.")


if __name__ == "__main__":
    run_isolated(__file__, __doc__, exercise)
