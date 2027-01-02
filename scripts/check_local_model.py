#!/usr/bin/env python3
"""Test opt-in local chat through the native window, with an isolated stub service."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from queue import Queue
import subprocess
from threading import Event, Thread
import time

from check_live_studio import Client, process, request_close, run_isolated, studio_id, until


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_POST(self):
        size = int(self.headers["Content-Length"])
        assert self.path == "/v1/chat/completions" and 0 < size < 32768
        assert self.headers["Content-Type"] == "application/json"
        assert not self.headers.get("Authorization")
        body = json.loads(self.rfile.read(size))
        release = Event()
        self.server.requests.put((body, release))
        if not release.wait(12):
            return
        response = {"id": "test", "choices": [{"index": 0, "finish_reason": "stop",
                    "message": {"role": "assistant", "content": json.dumps({
                        "title": "Make space", "reply": "Try a slightly wider voice.",
                        "mix": [{"track_idx": 3, "pan": 0.42}],
                        "knobs": [
                            {"track_idx": 3, "target": {"control": "synth", "slot": 0}, "value": 0.6125},
                            {"track_idx": 3, "target": {"control": "macro", "slot": 2}, "value": 0.36},
                            {"track_idx": 3, "target": {"control": "fx", "slot": 0}, "value": 0.12},
                        ],
                        "racks": [
                            {"tool": "add_rack_chain", "arguments": {"track_idx": 3, "chain": {"name": "Dry"}}},
                            {"tool": "map_macro", "arguments": {"track_idx": 3,
                                "mapping": {"macro_idx": 0, "chain": 0, "target": "pan"}}},
                            {"tool": "randomize_macros", "arguments": {
                                "track_idx": 3, "seed": 42, "amount": 0.25, "save_as": "Space"}},
                        ],
                        "inserts": [{"track_idx": 3, "slot": 2, "kind": "Doubler"}],
                        "tempos": [{"tick": 480, "bpm": 127.5}],
                        "automation": [{"track_idx": 3, "target": {"control": "insert", "slot": 11},
                                        "points": [{"tick": 0, "value": 0.2}, {"tick": 480, "value": 0.35}]}],
                    })}}]}
        context = json.loads(body["messages"][-2]["content"])
        if context.get("read") == "get_rack":
            pass  # The edit proposal above follows this completed rack read.
        elif "Euclidean" in context["request"]:
            response["choices"][0]["message"]["content"] = json.dumps({
                "reply": "Try three pulses.", "note_tool": {"kind": "euclidean", "pitch": 60,
                                                             "step_ticks": 120, "steps": 8, "pulses": 3}})
        elif "Dungeon" in context["request"]:
            response["choices"][0]["message"]["content"] = json.dumps({
                "reply": "Review the Dungeon arrangement.", "game_music": "dungeon"})
        elif context.get("mix_analysis"):
            response["choices"][0]["message"]["content"] = json.dumps({
                "reply": "Try the measured expression lanes.", "use_measured_mix": True})
        elif "randomize" in context["request"]:
            response["choices"][0]["message"]["content"] = json.dumps({"read": "get_rack", "track_idx": 3})
        data = json.dumps(response).encode()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            cut = len(data) // 2
            self.wfile.write(data[:cut])
            self.wfile.flush()
            time.sleep(0.1)
            self.wfile.write(data[cut:])
        except (ConnectionResetError, BrokenPipeError):
            pass  # A withdrawn or stale request is expected to disconnect.


def key(*argv):
    subprocess.run(["xdotool", *argv], check=True)


def exercise(binary, work):
    endpoint = work / "private.sock"
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.requests = Queue()
        service = Thread(target=server.serve_forever, daemon=True)
        service.start()
        try:
            with process(binary, "studio", "--model", "test:local", "--port", str(server.server_port),
                         "--mcp", endpoint) as gui:
                wid = until(lambda: endpoint.exists() and studio_id())
                with process(binary, "mcp", "--connect", endpoint) as link:
                    client = Client(link)
                    before = client.call("session_info")
                    key("windowfocus", "--sync", str(wid), "key", "ctrl+k")
                    time.sleep(0.25)
                    original_rack = client.call("get_rack", track_idx=3)
                    request = "Make room and randomize the mapped macros"
                    key("type", "--delay", "10", request)
                    assert server.requests.empty() and not client.resource("brief").get("brief")
                    key("key", "ctrl+Return")
                    body, release = server.requests.get(timeout=5)
                    assert body["model"] == "test:local" and body["stream"]
                    assert body["response_format"]["type"] == "json_object"
                    assert str(work) not in json.dumps(body)
                    data = json.loads(body["messages"][-2]["content"])
                    assert data["request"] == request and data["source"] == 3, data["request"]
                    assert 0 < len(data["source_notes"]) <= 6
                    assert len(data["channels"]) == len(before["tracks"])
                    assert "insert_catalog" not in data
                    assert len(data["channels"][3]["synth_knobs"]) == 5
                    controls = client.call("get_automation", track_idx=3)["targets"]
                    assert data["channels"][3]["synth_values"] == [
                        t["base"] for t in controls if t["target"]["control"] == "synth"]
                    assert data["channels"][3]["color"] == before["tracks"][3]["color"]
                    local = client.resource("brief")["brief"]
                    assert local["request"] == request and local["local_model"]
                    client.call("reply_to_artist", id=local["id"], expected_revision=0,
                                message="Colliding reply", expect_error=True)
                    assert client.call("session_info")["revision"] == 0  # no blocking while held
                    release.set()
                    followup, release = server.requests.get(timeout=5)
                    turns = followup["messages"]
                    assert json.loads(turns[-2]["content"])["read"] == "get_rack"
                    read = turns[-1]["content"]
                    assert read.startswith("Completed get_rack. Result: ")
                    assert json.loads(read.split("Result: ", 1)[1].splitlines()[0]) == original_rack
                    assert request in read and "randomize_macros" in read
                    assert not client.call("session_info").get("proposal")
                    release.set()
                    pending = until(lambda: client.call("session_info").get("proposal"), 5)
                    assert pending["title"] == "Make space" and not pending["previewing"]
                    assert pending["source"] == "local_model" and pending["source_client"] == body["model"]
                    assert pending["requested"] == request and pending["summary"] and not pending["replaces_song"]
                    changes = {row["item"]: row["after"] for row in pending["changes"]}
                    assert changes["4  WT POS"] == "61.25%", changes
                    assert changes["4  Macro 3"] == "36.00%", changes
                    assert changes["4  OTT"] == "12.00%", changes
                    assert client.call("session_info")["tracks"][3]["pan"] == before["tracks"][3]["pan"]
                    assert client.resource("brief")["brief"]["reply"].startswith("Try")
                    assert client.call("get_rack", track_idx=3) == original_rack
                    client.call("review_edits", id=pending["id"], action="preview")
                    assert abs(client.call("session_info")["tracks"][3]["pan"] - 0.42) < 0.001
                    assert client.call("get_inserts", track_idx=3)["inserts"][2]["config"]["kind"] == "Doubler"
                    assert client.call("get_conductor")["tempos"] == [{"tick": 480, "bpm": 127.5}]
                    rolled = client.call("get_rack", track_idx=3)
                    assert 0 < rolled["macros"][0] <= 0.25
                    assert rolled["variations"] == [{"name": "Space", "values": rolled["macros"]}]
                    client.call("review_edits", id=pending["id"], action="reject")
                    assert client.call("get_inserts", track_idx=3)["inserts"][2]["config"]["kind"] == "Off"
                    assert not client.call("get_conductor")["tempos"]
                    assert client.call("get_rack", track_idx=3) == original_rack
                    assert not client.call("session_info")["modified"]
                    key("key", "ctrl+shift+m")
                    time.sleep(0.25)
                    key("mousemove", "--window", str(wid), "1260", "135", "click", "1")
                    until(lambda: "expression curves" in client.call("session_info")["status"], 10)
                    key("key", "ctrl+k")
                    time.sleep(0.25)
                    key("key", "ctrl+Return")
                    body, release = server.requests.get(timeout=5)
                    assert len(body["messages"]) == 5 and body["messages"][1]["content"] == request
                    context = json.loads(body["messages"][-2]["content"])
                    assert context["last_review"] == dict(id=pending["id"], action="reject", revision=0, title="Make space")
                    summary = context["mix_analysis"]
                    assert summary["track_idx"] == 3 and any(row["included"] for row in summary["rows"])
                    assert all("cuts_by_bar" not in row for row in summary["rows"])
                    release.set()
                    measured = until(lambda: client.call("session_info").get("proposal"), 5)
                    assert measured["title"].startswith("Make space for")
                    assert all(change["item"].endswith("Automation") for change in measured["changes"])
                    client.call("review_edits", id=measured["id"], action="reject")
                    assert not client.call("session_info")["modified"]
                    key("key", "ctrl+Return")
                    _, release = server.requests.get(timeout=5)
                    client.call("set_session", bpm=129)
                    release.set()
                    time.sleep(0.3)
                    after = client.call("session_info")
                    assert after["bpm"] == 129 and not after.get("proposal")
                    assert not client.resource("brief").get("brief")
                    client.call("history", action="undo")
                    key("key", "ctrl+k")
                    time.sleep(0.25)
                    key("key", "ctrl+a", "type", "--delay", "10", "Arrange as Dungeon music")
                    key("key", "ctrl+Return")
                    body, release = server.requests.get(timeout=5)
                    assert "game_music" in body["messages"][0]["content"]
                    refreshed = json.loads(body["messages"][-2]["content"])
                    assert "Dungeon" in refreshed["request"]
                    assert refreshed["revision"] == 2 and refreshed["last_review"]["revision"] == 0
                    release.set()
                    song = until(lambda: client.call("session_info").get("proposal"), 5)
                    assert "dungeon" in song["title"] and not song["previewing"]
                    client.call("review_edits", id=song["id"], action="preview")
                    assert len(client.call("session_info")["tracks"]) == 16
                    client.call("review_edits", id=song["id"], action="reject")
                    assert len(client.call("session_info")["tracks"]) == len(before["tracks"])
                    source = client.call("list_notes", track_idx=3)
                    key("key", "ctrl+a", "type", "--delay", "10", "Add a Euclidean rhythm")
                    key("key", "ctrl+Return")
                    body, release = server.requests.get(timeout=5)
                    context = json.loads(body["messages"][-2]["content"])
                    assert (context["source"], context["note_start_tick"], context["note_end_tick"]) == (3, 0, 7680)
                    assert "euclidean" in body["messages"][-1]["content"]
                    release.set()
                    rhythm = until(lambda: client.call("session_info").get("proposal"), 5)
                    assert not rhythm["previewing"] and client.call("list_notes", track_idx=3) == source
                    client.call("review_edits", id=rhythm["id"], action="preview")
                    assert len(client.call("list_notes", track_idx=3)["notes"]) == len(source["notes"]) + 24
                    client.call("review_edits", id=rhythm["id"], action="reject")
                    assert client.call("list_notes", track_idx=3) == source
                    key("key", "ctrl+Return")
                    _, release = server.requests.get(timeout=5)
                    request_close(wid)
                    assert gui.wait(timeout=5) == 0
                    release.set()
                    assert not endpoint.exists()
                    print("Verified local chat opt-in, note tools, seeded variation, game music, measured mix, live context, fragmented reply, preview, "
                          "reject, edit cancellation and shutdown with an in-flight request.")
        finally:
            server.shutdown()
            service.join(timeout=3)


if __name__ == "__main__":
    run_isolated(__file__, __doc__, exercise)
