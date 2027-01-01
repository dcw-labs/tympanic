#!/usr/bin/env python3
"""Opt-in real local model test of a normalized voice edit and a track color."""

import os
import time

from check_live_studio import Client, process, request_close, run_isolated, studio_id, until
from check_local_model import key


def exercise(binary, work):
    model = os.environ.get("TYMPANIC_TEST_MODEL", "qwen2.5:3b")
    port = os.environ.get("TYMPANIC_TEST_PORT", "11434")
    endpoint = work / "voice.sock"
    with process(binary, "studio", "--model", model, "--port", port, "--mcp", endpoint) as gui:
        wid = until(lambda: endpoint.exists() and studio_id())
        with process(binary, "mcp", "--connect", endpoint) as link:
            client = Client(link)

            def read():
                return client.call("session_info"), client.call("get_automation", track_idx=3)

            def patch():
                info, controls = read()
                return info["tracks"][3]["color"], [t["base"] for t in controls["targets"]
                                                    if t["target"]["control"] == "synth"]

            before = patch()
            key("windowfocus", "--sync", str(wid), "key", "ctrl+k")
            time.sleep(0.25)
            key("type", "--delay", "5", "Set synth knob slot 0 on track index 3 to 0.61 and its track color to mint. No other edits.")
            key("key", "ctrl+Return")
            started = time.monotonic()

            def pending():
                info = client.call("session_info")
                if time.monotonic() - started > 3 and not info.get("proposal"):
                    assert any(word in info["status"] for word in ("Waiting", "Preparing", "Receiving")), info["status"]
                return info.get("proposal")

            plan = until(pending, 82)
            assert patch() == before and not plan["previewing"]
            client.call("review_edits", id=plan["id"], action="preview")
            color, knobs = patch()
            assert color == "mint" and abs(knobs[0] - 0.61) < 0.0001, (plan, color, knobs)
            assert knobs[1:] == before[1][1:] and len(plan["steps"]) == 2, (plan, before, knobs)
            client.call("review_edits", id=plan["id"], action="reject")
            assert patch() == before and not client.call("session_info")["modified"]
            print(f"{model} staged both requested edits. Rejection restored all five controls and the track color.")
            request_close(wid)
            assert gui.wait(timeout=7) == 0


if __name__ == "__main__":
    os.environ["TYMPANIC_NO_AUDIO"] = "1"
    run_isolated(__file__, __doc__, exercise)
