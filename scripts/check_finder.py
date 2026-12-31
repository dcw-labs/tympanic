#!/usr/bin/env python3
"""Exercise Quick Find by keyboard in an isolated Studio window."""
import os
import subprocess
import time

from check_live_studio import Client, process, request_close, run_isolated, studio_id, until


def exercise(binary, work):
    endpoint = work / "find.sock"
    with process(binary, "studio", "--mcp", endpoint) as gui:
        wid = until(lambda: endpoint.exists() and studio_id())
        with process(binary, "mcp", "--connect", endpoint) as link:
            client = Client(link)

            def command(*args):
                subprocess.run(["xdotool", *map(str, args)], check=True, timeout=5)

            def search(text, key="Return"):
                command("key", "ctrl+p")
                time.sleep(0.2)
                command("type", "--delay", 24, text)
                time.sleep(0.12)
                command("key", key)
                time.sleep(0.25)

            command("windowfocus", "--sync", wid)
            info = client.call("session_info")
            assert info["selected_track"] == 3
            search("bar", "Down")
            command("key", "Return")
            time.sleep(0.25)
            assert client.call("session_info")["playhead_tick"] == 1920
            search("bar 3")
            status = client.call("session_info")
            assert status["playhead_tick"] == 3840 and not status["modified"], status
            search("neuro growl bass")
            status = client.call("session_info")
            assert status["selected_track"] == 0 and not status["modified"], status
            search("bar 2", "Escape")
            assert client.call("session_info")["playhead_tick"] == 3840
            search("expression")
            command("key", "p")
            time.sleep(0.2)
            lane, = client.call("get_automation", track_idx=0)["lanes"]
            assert lane["target"]["control"] == "expression"
            assert any(p["tick"] == 3840 for p in lane["points"])
            assert not client.call("history", action="undo")["modified"]
            search("follow the hats", "ctrl+k")
            assert not client.call("get_brief").get("brief")
            assert not client.call("session_info")["modified"]
            request_close(wid)
            assert gui.wait(timeout=8) == 0
            print("Verified Quick Find focus, bar seek, track, Escape, automation handoff and private draft.")


if __name__ == "__main__":
    os.environ["TYMPANIC_NO_AUDIO"] = "1"
    run_isolated(__file__, __doc__, exercise)
