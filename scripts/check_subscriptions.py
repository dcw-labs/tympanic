#!/usr/bin/env python3
"""Exercise linked MCP push delivery with native Studio and independent stdio clients."""
import json
import os
import select
import socket
import subprocess
import time
from contextlib import ExitStack

from check_live_studio import Client, process, run_isolated, studio_id, until

BASE = "tympanic://studio/"
META = {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {}}


class Subscriber:
    """Read one frame at a time, retaining any additional frames in a single read."""
    def __init__(self, proc, modern=False):
        self.proc = proc
        self.buf = bytearray()
        if modern:
            self.send("server/discover", {"_meta": META})
        else:
            self.send("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                     "clientInfo": {"name": "listener", "version": "1"}})
        assert self.read()["result"]["capabilities"]["resources"]["subscribe"]
        if not modern:
            self.send("notifications/initialized", {}, None)

    def write(self, data):
        self.proc.stdin.write(data)
        self.proc.stdin.flush()

    def send(self, method, params, serial=1):
        obj = {"jsonrpc": "2.0", "method": method, "params": params}
        if serial is not None:
            obj["id"] = serial
        self.write(json.dumps(obj).encode() + b"\n")

    def read(self):
        while b"\n" not in self.buf:
            assert select.select([self.proc.stdout], [], [], 5)[0], "no push or response"
            data = os.read(self.proc.stdout.fileno(), 65536)
            assert data, "unexpected EOF"
            self.buf.extend(data)
        line, _, self.buf = self.buf.partition(b"\n")
        return json.loads(line)

    def quiet(self):
        assert not self.buf and not select.select([self.proc.stdout], [], [], .18)[0], "unexpected message"

    def watch(self, name, enable=True):
        self.send("resources/subscribe" if enable else "resources/unsubscribe", {"uri": BASE + name})
        assert self.read()["result"] == {}

    def update(self, name, stream=None):
        expected = {"uri": BASE + name}
        if stream is not None:
            expected["_meta"] = {"io.modelcontextprotocol/subscriptionId": stream}
        msg = self.read()
        assert msg == {"jsonrpc": "2.0", "method": "notifications/resources/updated", "params": expected}, msg


def exercise(binary, work):
    def connect():
        return stack.enter_context(process(binary, "mcp", "--connect", path))

    path = work / "studio.sock"
    with ExitStack() as stack:
        stack.enter_context(process(binary, "studio", "--mcp", path))
        until(lambda: path.exists() and studio_id())
        writer = Client(connect())
        reader = Subscriber(connect())
        modern = Subscriber(connect(), modern=True)
        # Newer hosts identify themselves on the request. The caller who
        # reads or dismisses the proposal need not be its author.
        meta = {**META, "io.modelcontextprotocol/clientInfo": {"name": "Session helper", "version": "1"}}
        modern.send("tools/call", {"_meta": meta, "name": "suggest_part",
                                   "arguments": {"kind": "bass", "expected_revision": 0}})
        part = modern.read()["result"]["structuredContent"]
        assert part["source"] == "mcp" and part["source_client"] == "Session helper"
        assert part["summary"].startswith("Adds") and part.get("requested") is None
        assert writer.resource("session")["proposal"] == part
        writer.call("review_edits", id=part["id"], action="reject")
        reader.send("resources/subscribe", {"uri": BASE + "unknown"})
        assert reader.read()["error"]["code"] == -32002
        reader.send("resources/subscribe", {})
        assert reader.read()["error"]["code"] == -32602
        reader.watch("session")
        reader.watch("session")
        modern.send("subscriptions/listen", {"_meta": META, "notifications": {
            "resourceSubscriptions": [BASE + "arrangement", BASE + "unknown"]}}, "music")
        ack = modern.read()
        assert ack["method"] == "notifications/subscriptions/acknowledged", ack
        assert ack["params"]["notifications"] == {"resourceSubscriptions": [BASE + "arrangement"]}
        assert ack["params"]["_meta"]["io.modelcontextprotocol/subscriptionId"] == "music"
        # Partial stdin must not block unsolicited messages, or swallow the next call.
        reader.write(b'{"jsonrpc":"2.0","id":7,')
        writer.call("set_session", bpm=139)
        reader.update("session")
        modern.update("arrangement", "music")
        reader.write(b'"method":"ping"}\n')
        assert reader.read()["id"] == 7
        reader.quiet()
        writer.call("transport", playing=True)
        reader.update("session")
        reader.quiet()
        modern.quiet()
        writer.call("transport", playing=False)
        reader.update("session")
        modern.send("notifications/cancelled", {"requestId": "music"}, None)
        reader.watch("session", False)
        writer.call("history", action="undo")
        modern.quiet()
        reader.quiet()
        # Fill the dedicated stream slots and verify an ordinary call still completes.
        with ExitStack() as holders:
            for _ in range(4):
                sock = holders.enter_context(socket.socket(socket.AF_UNIX))
                sock.settimeout(3)
                sock.connect(str(path))
                sock.sendall(b"\x01")
                assert sock.recv(1) == b"\0"
            reader.send("resources/subscribe", {"uri": BASE + "session"})
            assert reader.read()["error"]["code"] == -32000
            assert writer.call("session_info")["bpm"] == 126
        time.sleep(.35)
        reader.watch("master")
        reader.send("tools/call", {"name": "set_session", "arguments": {"bpm": 140}}, 8)
        assert reader.read()["result"]["structuredContent"]["bpm"] == 140
        reader.update("master")
        reader.watch("session")
        pending = writer.call("propose_edits", title="Contrast", reason="Try a slower chorus",
                              expected_revision=3, edits=[{"tool": "set_session", "arguments": {"bpm": 131}}])
        reader.update("session")
        writer.call("review_edits", id=pending["id"], action="reject")
        reader.update("session")
        assert writer.resource("session")["last_review"] == dict(
            id=pending["id"], action="reject", revision=3, title="Contrast")
        reader.quiet()
        reader.watch("master", False)
        pending = writer.call("propose_edits", title="Balance", reason="Move the pad", expected_revision=3,
                              edits=[{"tool": "set_track_mix", "arguments": {"track_idx": 0, "pan": .32}}])
        reader.update("session")
        writer.call("set_track_mix", track_idx=0, soloed=True)
        reader.update("session")
        kept = writer.resource("session")["proposal"]
        assert kept["id"] == pending["id"] and kept["base_revision"] == 4
        writer.call("set_session", root="D")
        reader.update("session")
        withdrawn = writer.resource("session")
        assert not withdrawn.get("proposal") and "withdrawn" in withdrawn["status"]
        assert withdrawn["last_review"] == dict(id=pending["id"], action="superseded", revision=5, title="Balance")
        print("Verified subscription filters, partial input, cancellation, playback silence and slot recovery.")

    with ExitStack() as stack:
        path = work / "review.sock"
        stack.enter_context(process(binary, "studio", "--mcp-review", path, "--model", "test:local"))
        wid = until(lambda: path.exists() and studio_id())
        artist = Client(connect())
        reader = Subscriber(connect())
        reader.watch("brief")
        reader.watch("session")

        def key(*args):
            subprocess.run(["xdotool", *args], check=True, timeout=5)

        key("windowfocus", "--sync", str(wid), "key", "ctrl+k")
        time.sleep(.3)
        key("type", "--delay", "10", "Lift the chorus")
        key("mousemove", "--window", str(wid), "252", "255", "click", "1")
        reader.update("brief")
        brief = artist.resource("brief")["brief"]
        assert brief["request"] == "Lift the chorus" and not brief["local_model"]
        artist.call("reply_to_artist", id=brief["id"], expected_revision=0, message="Try a faster tempo")
        reader.update("brief")
        assert artist.resource("brief")["brief"]["reply_client"] == "live-test"
        proposal = artist.call("propose_edits", title="Lift", reason="More energy", brief_id=brief["id"],
                               expected_revision=0, edits=[{"tool": "set_session", "arguments": {"bpm": 132}}])
        reader.update("session")
        assert artist.resource("session")["proposal"] == proposal
        assert proposal["source"] == "mcp" and proposal["source_client"] == "live-test"
        assert proposal["requested"] == brief["request"] and proposal["brief_id"] == brief["id"]
        assert "132" in proposal["summary"] and not proposal["replaces_song"]
        reader.send("tools/call", {"name": "review_edits", "arguments": {"id": proposal["id"], "action": "apply"}})
        assert reader.read()["error"]["code"] == -32602
        reader.quiet()
        key("mousemove", "--window", str(wid), "798", "758", "click", "1")
        reader.update("session")
        assert artist.resource("session")["proposal"]["previewing"]
        key("mousemove", "--window", str(wid), "1128", "25", "click", "1")  # Grid in B
        reader.quiet()  # Opening the menu is not a project edit.
        assert artist.resource("session")["grid_ticks"] == 120
        key("mousemove", "--window", str(wid), "1009", "288", "click", "1")  # Straight 1/32
        reader.update("session")
        reader.update("brief")
        changed = artist.resource("session")
        assert changed["grid_ticks"] == 60 and changed["proposal"]["previewing"]
        kept = artist.resource("brief")["brief"]
        assert kept["revision"] == 1 and kept["id"] == brief["id"] and kept["reply"] == "Try a faster tempo"
        assert changed["proposal"]["base_revision"] == 1
        artist.call("reply_to_artist", id=brief["id"], expected_revision=0, message="Stale", expect_error=True)
        key("mousemove", "--window", str(wid), "960", "758", "click", "1")
        reader.update("session")
        reader.update("brief")
        info = artist.resource("session")
        assert info["last_review"] == dict(id=proposal["id"], action="apply", revision=2, title="Lift")
        assert not artist.resource("brief").get("brief")
        for revision in (3, 4):
            key("mousemove", "--window", str(wid), "1174", "25", "click", "1")
            reader.update("session")
            undone = artist.resource("session")
            assert undone["revision"] == revision and undone["bpm"] == 126
            assert (undone["grid_ticks"] == info["grid_ticks"]) == (revision == 3)
        # Compare and solo an instrument without leaving the mixer. Read back
        # the artist's actual clicks through the independent Review connection.
        def click(x, y):
            key("mousemove", "--window", str(wid), str(x), str(y), "click", "1")

        click(164, 64)
        for width, height, solo in [(1320, 820, 91), (1024, 720, 66)]:
            key("windowsize", str(wid), str(width), str(height))
            time.sleep(.3)
            start = artist.resource("session")
            assert not start["tracks"][0]["soloed"] and start["tracks"][0]["pan"] == 0
            pan = artist.call("propose_edits", title="Balance", reason="Move the pad",
                              expected_revision=start["revision"],
                              edits=[{"tool": "set_track_mix", "arguments": {"track_idx": 0, "pan": .32}}])
            reader.update("session")
            time.sleep(.15)
            for x, y, preview, soloed in [(width - 190, 92, True, False), (solo, 217, True, True),
                                         (width - 262, 92, False, True), (width - 190, 92, True, True)]:
                click(x, y)
                reader.update("session")
                current = artist.resource("session")
                assert current["proposal"]["id"] == pan["id"] and current["proposal"]["previewing"] == preview
                assert abs(current["tracks"][0]["pan"] - (.32 if preview else 0)) < .0001
                assert current["tracks"][0]["soloed"] == soloed
                assert current["proposal"]["base_revision"] == current["revision"]
            assert current["revision"] == start["revision"] + 1
            click(width - 131, 92)
            reader.update("session")
            applied = artist.resource("session")
            assert applied["last_review"]["action"] == "apply" and applied["tracks"][0]["soloed"]
            for soloed in (True, False):
                key("key", "ctrl+z")
                reader.update("session")
                restored = artist.resource("session")
                assert restored["tracks"][0]["pan"] == 0 and restored["tracks"][0]["soloed"] == soloed
            assert not restored["modified"]
        print("Verified Review mixer preview, solo, A/B, Apply and independent Undo at both sizes.")
        key("windowsize", str(wid), "1320", "820", "key", "ctrl+k")
        time.sleep(.3)
        key("mousemove", "--window", str(wid), "1080", "64", "click", "1")  # Connections
        time.sleep(.25)
        key("mousemove", "--window", str(wid), "821", "296", "click", "1")  # Off
        assert reader.proc.wait(timeout=5) == 0 and not path.exists()
        print("Verified native brief, reply, Review permissions, preview, apply, undo and disconnect.")


if __name__ == "__main__":
    run_isolated(__file__, __doc__, exercise)
