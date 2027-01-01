#!/usr/bin/env python3
"""Opt-in two-turn Piano Roll check against a running local Ollama model."""

import os
import time

from check_live_studio import Client, process, request_close, run_isolated, studio_id, until
from check_local_model import key


def exercise(binary, work):
    model = os.environ.get("TYMPANIC_TEST_MODEL", "qwen2.5:3b")
    port = os.environ.get("TYMPANIC_TEST_PORT", "11434")
    endpoint = work / "ask.sock"
    with process(binary, "studio", "--model", model, "--port", port, "--mcp", endpoint) as gui:
        wid = until(lambda: endpoint.exists() and studio_id())
        with process(binary, "mcp", "--connect", endpoint) as link:
            client = Client(link)

            def notes():
                return client.call("list_notes", track_idx=3)["notes"]

            # Select the lead note at tick 960 in the starter project.
            key("windowfocus", "--sync", str(wid), "mousemove", "--window", str(wid), "490", "284", "click", "1")
            until(lambda: any(n["selected"] for n in notes()))
            source = notes()
            selected, = [n for n in source if n["selected"]]
            assert selected["start_tick"] == 960
            ids = {n["id"] for n in source}
            key("key", "ctrl+k")
            time.sleep(0.25)

            def audition(request, operation):
                key("key", "ctrl+a", "type", "--delay", "5", request)
                key("key", "ctrl+Return")
                started = time.monotonic()
                while True:
                    info = client.call("session_info")
                    plan = info.get("proposal")
                    elapsed = time.monotonic() - started
                    if plan:
                        break
                    if elapsed > 82 or (elapsed > 2 and "Waiting" not in info["status"]
                                        and "Preparing" not in info["status"] and "Receiving" not in info["status"]):
                        raise AssertionError((model, request, info["status"]))
                    time.sleep(0.2)
                assert plan["steps"] == [f"{operation} on track 4"], plan
                assert not plan["previewing"] and not info["modified"] and notes() == source
                client.call("review_edits", id=plan["id"], action="preview")
                preview = notes()
                client.call("review_edits", id=plan["id"], action="reject")
                assert notes() == source and not client.call("session_info")["modified"]
                print(f"{model} staged {operation} in {elapsed:.1f}s and rejection restored the source.")
                return [n for n in preview if n["id"] not in ids]

            hits = audition("Add a Euclidean rhythm on MIDI pitch 60, 3 pulses every 8 steps, 120 ticks per step.",
                            "Euclidean")
            assert {n["pitch"] for n in hits} == {60}
            assert [n["start_tick"] for n in hits] == [cycle * 960 + t for cycle in range(8) for t in (0, 360, 720)]
            grace, = audition("Add a short ornament to the selected note.", "Ornament")
            assert grace["start_tick"] == selected["start_tick"] and 0 < grace["dur_tick"] <= 60
            request_close(wid)
            assert gui.wait(timeout=7) == 0


if __name__ == "__main__":
    os.environ["TYMPANIC_NO_AUDIO"] = "1"
    run_isolated(__file__, __doc__, exercise)
