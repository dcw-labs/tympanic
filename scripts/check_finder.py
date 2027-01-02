#!/usr/bin/env python3
"""Exercise Quick Find by keyboard in an isolated Studio window."""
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

            def key(chord):
                command("key", chord)
                time.sleep(0.18)
                return client.call("session_info")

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

            search("instruments")
            assert client.call("session_info")["status"] == "Select a sound to audition it"
            assert key("ctrl+6")["selected_track"] == 5
            assert key("ctrl+7")["selected_track"] == 5
            assert key("ctrl+Page_Down")["selected_track"] == 0
            assert key("ctrl+Page_Up")["selected_track"] == 5
            search("mute")
            assert client.call("session_info")["tracks"][5]["muted"]
            assert not key("ctrl+z")["modified"]
            assert key("ctrl+y")["tracks"][5]["muted"]
            key("ctrl+shift+o")
            assert not key("ctrl+z")["modified"]
            assert key("ctrl+shift+z")["tracks"][5]["muted"]

            revision = key("ctrl+k")["revision"]
            command("type", "--delay", 24, "Private draft")
            for chord in ("ctrl+z", "ctrl+y", "ctrl+1", "ctrl+Page_Down"):
                current = key(chord)
                assert current["revision"] == revision and current["selected_track"] == 5
            # Reopen the current Ask tab with focus outside the draft.
            search("co-producer")
            assert not key("ctrl+z")["modified"]
            assert key("ctrl+shift+z")["tracks"][5]["muted"]
            search("undo")
            assert not client.call("session_info")["modified"]
            search("redo")
            assert client.call("session_info")["tracks"][5]["muted"]
            search("undo")

            # The first row is Redo, the next is Play. A remote start leaves
            # the revision alone. Held Enter refreshes once, then a fresh
            # press should choose Stop without falling back to Redo.
            before = client.call("session_info")
            assert before["can_redo"] and not before["can_undo"] and not before["playing"]
            search("actions", "Down")
            client.call("transport", playing=True)
            command("keydown", "Return")
            try:
                time.sleep(0.95)
                current = client.call("session_info")
                assert current["playing"] and current["revision"] == before["revision"]
            finally:
                command("keyup", "Return")
            assert not key("Return")["playing"]
            assert client.call("session_info")["revision"] == before["revision"]

            search("play")
            assert client.call("session_info")["playing"]
            search("stop")
            assert not client.call("session_info")["playing"]
            search("solo")
            assert client.call("session_info")["tracks"][5]["soloed"]
            search("toggle loop")
            assert client.call("session_info")["loop_enabled"] != info["loop_enabled"]
            search("undo")
            search("undo")
            assert not client.call("session_info")["modified"]
            print("Verified track cycling, field focus, history on Instruments, Project and Ask, and Quick Find actions.")

            search("follow the hats", "ctrl+k")
            assert not client.call("get_brief").get("brief")
            assert not client.call("session_info")["modified"]
            request_close(wid)
            assert gui.wait(timeout=8) == 0
            print("Verified Quick Find focus, bar seek, track, Escape, automation handoff and private draft.")


if __name__ == "__main__":
    run_isolated(__file__, __doc__, exercise)
