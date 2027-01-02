#!/usr/bin/env python3
"""Exercise an actual Studio window and two independent MCP clients on Xvfb.

Usage: python3 scripts/check_live_studio.py out/tympanic-studio
Requires Xvfb, xdotool and a Vulkan driver (Mesa lavapipe works). No desktop
events or sound reach the host session.
"""
from __future__ import annotations

import argparse
import ctypes as ct
import json
import os
from pathlib import Path
import select
import socket
import stat
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor


def until(predicate, timeout=15):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        result = predicate()
        if result:
            return result
        time.sleep(0.03)
    raise TimeoutError(f"timed out waiting for {predicate}")


@contextmanager
def process(*argv):
    child = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        yield child
    finally:
        child.stdin.close()
        try:
            child.wait(timeout=2)
        except subprocess.TimeoutExpired:
            child.terminate()
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        child.stdout.close()


class Client:
    def __init__(self, proc):
        self.proc, self.serial = proc, 0
        self.send("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                 "clientInfo": {"name": "live-test", "version": "1"}})
        self.send("notifications/initialized", {}, notify=True)

    def send(self, method, params, notify=False):
        self.serial += 1
        request = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notify:
            request["id"] = self.serial
        self.proc.stdin.write(json.dumps(request).encode() + b"\n")
        self.proc.stdin.flush()
        if notify:
            return None
        if not select.select([self.proc.stdout], [], [], 30)[0]:
            raise TimeoutError(f"MCP call stalled: {method} {params.get('name')}")
        line = self.proc.stdout.readline()
        assert line, f"server exited early: {self.proc.poll()}"
        reply = json.loads(line)
        assert reply["id"] == self.serial and "result" in reply, reply
        return reply["result"]

    def call(self, name, /, expect_error=False, **args):
        result = self.send("tools/call", {"name": name, "arguments": args})
        if expect_error:
            assert result.get("isError"), result
            return result["content"][0]["text"]
        assert not result.get("isError"), result
        assert result["structuredContent"] == json.loads(result["content"][0]["text"])
        return result["structuredContent"]

    def resource(self, name):
        uri = f"tympanic://studio/{name}"
        body, = self.send("resources/read", {"uri": uri})["contents"]
        assert body["uri"] == uri and body["mimeType"] == "application/json"
        return json.loads(body["text"])


def studio_id():
    result = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", "Tympanic Studio"],
                            capture_output=True, text=True, check=False)
    return int(result.stdout.splitlines()[0]) if result.stdout else None


def request_close(window):
    """Send WM_DELETE_WINDOW, since a bare Xvfb has no window manager."""
    class ClientMessage(ct.Structure):
        _fields_ = [("type", ct.c_int), ("serial", ct.c_ulong), ("send_event", ct.c_int),
                    ("display", ct.c_void_p), ("window", ct.c_ulong), ("message_type", ct.c_ulong),
                    ("format", ct.c_int), ("data", ct.c_long * 5), ("pad", ct.c_long * 24)]
    x = ct.CDLL("libX11.so.6")
    x.XOpenDisplay.restype = ct.c_void_p
    x.XInternAtom.restype = ct.c_ulong
    display = ct.c_void_p(x.XOpenDisplay(None))
    assert display.value
    msg = ClientMessage(type=33, window=window, display=display, format=32)
    msg.message_type = x.XInternAtom(display, b"WM_PROTOCOLS", 0)
    msg.data[0] = x.XInternAtom(display, b"WM_DELETE_WINDOW", 0)
    x.XSendEvent(display, ct.c_ulong(window), 0, ct.c_long(0), ct.byref(msg))
    x.XCloseDisplay(display)


def exercise(binary, work):
    endpoint = work / "studio.sock"
    project = work / "draft.json"
    with process(binary, "studio", "--mcp", endpoint) as gui:
        def ready():
            assert gui.poll() is None, f"Studio exited {gui.returncode}"
            return endpoint.exists() and studio_id()
        wid = until(ready)
        assert stat.S_IMODE(endpoint.stat().st_mode) == 0o600
        with process(binary, "mcp", "--connect", endpoint) as a, process(binary, "mcp", "--connect", endpoint) as b:
            producer, observer = Client(a), Client(b)
            tools = producer.send("tools/list", {})["tools"]
            assert "propose_edits" in {t["name"] for t in tools}
            info = observer.call("session_info")
            assert info["revision"] == 0
            catalog = observer.call("get_clips")
            assert len(catalog["columns"]) == info["loop_bars"] and not catalog["active"]["sources"]
            launch = {"clip_bars": 1, "sources": [{"track_idx": 2, "start_bar": 3}, {"track_idx": 0}]}
            before = observer.call("list_notes", track_idx=2)
            clips = producer.call("launch_clips", mix=launch, quantize="now")
            assert clips["playing"] and len(clips["active"]["sources"]) == 2
            assert {"track_idx": 2, "start_bar": 3} in observer.call("get_clips")["active"]["sources"]
            producer.call("launch_clips", mix={"sources": []}, quantize="now")
            producer.call("transport", rewind=True, playing=False)
            assert not observer.call("session_info")["modified"] and observer.call("list_notes", track_idx=2) == before
            measured = producer.call("analyze_mix", track_idx=3)
            assert measured["rows"][3]["skip"] == "Focus" and len(measured["rows"]) == len(info["tracks"])
            assert not measured.get("proposal") and not observer.resource("session").get("proposal")
            producer.call("analyze_mix", track_idx=3, propose=True, expect_error=True)
            assert "analyze_mix" in producer.send("prompts/get", {"name": "mix-check"})["messages"][0]["content"]["text"]
            assert not producer.call("list_user_sounds")["sounds"]
            saved = producer.call("save_user_sound", name="Studio copper", track_idx=1)
            assert saved["sounds"][0]["name"] == "Studio copper"
            assert (work / "data/tympanic/sounds.json").is_file()
            with process(binary, "mcp") as standalone:
                other = Client(standalone)
                other.call("save_user_sound", name="Studio copper", track_idx=2, expect_error=True)
                other.call("load_user_sound", name="Studio copper", track_idx=2)
                assert other.call("get_patch_json", track_idx=2) == producer.call("get_patch_json", track_idx=1)
            assert not observer.call("session_info")["modified"]
            assert len(producer.send("resources/list", {})["resources"]) == 4
            assert observer.resource("session")["title"] == info["title"]
            assert observer.resource("brief").get("brief") is None
            assert len(observer.resource("arrangement")["timeline"]) == info["loop_bars"]
            assert "get_brief" in producer.send("prompts/get", {"name": "co-produce"})["messages"][0]["content"]["text"]
            chart = producer.call("propose_edits", expected_revision=0, title="Chord guidance",
                                  reason="Check a borrowed chord and a protected rest.", edits=[
                                      {"tool": "edit_chords", "arguments": {"changes": [
                                          {"bar": 0, "half": 0, "symbol": "Ebmaj7/G"},
                                          {"bar": 0, "half": 1, "symbol": "rest"}]}}])
            assert chart["changes"][0]["after"] == "Ebmaj7/G · rest"
            producer.call("review_edits", id=chart["id"], action="preview")
            first = observer.call("inspect_arrangement", bars=1)["timeline"][0]
            assert first["first_pinned"] and first["first_chord"] == "Ebmaj7/G"
            assert first["second_pinned"] and first["second_chord"] == "rest"
            producer.call("review_edits", id=chart["id"], action="reject")
            assert not observer.resource("arrangement")["timeline"][0]["first_pinned"]
            feel = producer.call("propose_edits", expected_revision=0, title="Groove test",
                                 reason="Transfer bass accents to the lead.", edits=[
                                     {"tool": "apply_groove", "arguments": {"track_idx": 3, "guide": {"track_idx": 0}}}])
            lead = observer.call("list_notes", track_idx=3)
            producer.call("review_edits", id=feel["id"], action="preview")
            assert lead != observer.call("list_notes", track_idx=3)
            producer.call("review_edits", id=feel["id"], action="reject")
            assert lead == observer.call("list_notes", track_idx=3)
            part = producer.call("suggest_part", kind="answer", expected_revision=0)
            assert part["changes"][0]["item"].endswith("New track")
            producer.call("review_edits", id=part["id"], action="preview")
            assert len(observer.resource("session")["tracks"]) == len(info["tracks"]) + 1
            observer.call("review_edits", id=part["id"], action="reject")
            assert producer.resource("session")["revision"] == 0
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as slow:
                slow.connect(str(endpoint))
                slow.sendall(b'{"tool":"unfinished')
                proposal = producer.call("propose_edits", title="Session check", reason="Test live editing.",
                                         expected_revision=0, edits=[
                    {"tool": "set_session", "arguments": {"bpm": 137, "title": "Live — Δ"}},
                    {"tool": "draw_automation", "arguments": {"track_idx": 0, "target": {"control": "pan"},
                     "start_tick": 0, "end_tick": 1920, "form": "triangle", "cycles": 2, "from_value": 0.4, "to_value": 0.6}},
                    {"tool": "set_automation", "arguments": {"track_idx": 0, "target": {"control": "expression"},
                     "points": [{"tick": i, "value": (i % 100) / 100} for i in range(4096)]}}
                ])
                assert {c["item"] for c in proposal["changes"]} == {"Project", "Tempo", "1  Automation"}
                assert observer.call("session_info")["bpm"] == info["bpm"]
            producer.call("review_edits", id=proposal["id"], action="preview")
            assert observer.call("session_info")["bpm"] == 137
            observer.call("set_session", expect_error=True, bpm=159)
            producer.call("review_edits", id=proposal["id"], action="apply")
            lanes = observer.call("get_automation", track_idx=0)["lanes"]
            assert len(lanes[1]["points"]) == 4096 and lanes[0]["points"][1]["tick"] == 480
            observer.call("history", action="undo")
            assert producer.call("session_info")["bpm"] == info["bpm"]
            observer.call("history", action="redo")
            assert producer.call("session_info")["title"] == "Live — Δ"
            with ThreadPoolExecutor(max_workers=1) as pool:
                pending = pool.submit(producer.call, "analyze_master", style="Warm", bars=2)
                assert observer.call("get_master")["config"]["enabled"] is False
                analysis = pending.result(timeout=25)
            assert analysis["report"]["config"]["enabled"]
            sections = analysis["timeline"]["bars"]
            assert [bar["bar"] for bar in sections] == [0, 1]
            assert sections[0]["start_frame"] == 0 and sections[0]["frames"] == sections[1]["start_frame"]
            assert analysis["timeline"]["highest_peak"] in (0, 1)
            assert any(bar["mix"] != bar["suggested"] for bar in sections)
            observer.call("monitor_master", suggestion=True, gain_match=True, listen="delta")
            assert producer.call("get_master")["monitor"]["listen"] == "delta"
            producer.call("set_master", config=analysis["report"]["config"])
            assert observer.resource("master")["config"] == analysis["report"]["config"]
            wav = work / "mix.wav"
            mix = observer.call("render_preview_wav", out_path=str(wav), mode="project", bars=2)
            assert wav.stat().st_size > 44 and mix["lufs_i"] == analysis["report"]["after"]["lufs_i"]
            assert mix["true_peak_dbtp"] <= -1.2
            flac = work / "mix.flac"
            encoded = producer.call("export_flac", out_path=str(flac), mode="project", bars=2)
            original = flac.read_bytes()
            assert original[:4] == b"fLaC" and encoded["frames"] == mix["frames"]
            assert abs(encoded["lufs_i"] - mix["lufs_i"]) < 0.001
            observer.call("export_flac", out_path=str(flac), bars=1, expect_error=True)
            assert flac.read_bytes() == original
            folder = work / "Stem delivery"
            stems = observer.call("export_stems", out_dir=str(folder), start_bar=1, bars=1, format="wav")
            assert {item["role"] for item in stems["files"]} >= {"track", "room", "echo"}
            assert all(Path(item["path"]).is_file() for item in stems["files"])
            producer.call("export_stems", out_dir=str(folder), bars=1, expect_error=True)
            assert len(list(folder.iterdir())) == len(stems["files"])
            producer.call("render_preview_wav", out_path=str(work / "missing" / "file.wav"),
                          bars=1, expect_error=True)
            assert observer.call("get_master")["config"]["enabled"]
            observer.call("save_session_json", out_path=str(project))
            assert json.loads(project.read_text())["bpm"] == 137
            producer.call("set_track_mix", track_idx=2, pan=0.73)
            observer.call("load_session_json", expect_error=True, in_path=str(project))
            request_close(wid)
            time.sleep(0.12)
            assert gui.poll() is None and producer.call("session_info")["modified"]
            subprocess.run(["xdotool", "windowfocus", "--sync", str(wid), "key", "Escape"], check=True)
            observer.call("history", action="undo")
            assert not producer.call("session_info")["modified"]
            producer.call("set_session", title="Saved from keyboard")
            subprocess.run(["xdotool", "key", "ctrl+s"], check=True)
            until(lambda: json.loads(project.read_text())["title"] == "Saved from keyboard", 3)
            assert not observer.call("session_info")["modified"]
            midi = work / "export.mid"
            observer.call("export_midi", out_path=str(midi))
            assert midi.read_bytes().startswith(b"MThd")
            imported = observer.call("import_midi", in_path=str(midi))
            assert imported["modified"] and imported["status"].startswith("Imported MIDI")
            assert not imported["drums_on"] and any(t["note_count"] for t in imported["tracks"])
            producer.call("import_midi", in_path=str(midi), expect_error=True)
            producer.call("save_session_json", out_path=str(work / "recalled.json"))
            request_close(wid)
            assert gui.wait(timeout=12) == 0
            assert not endpoint.exists()
            producer.call("session_info", expect_error=True)
            print(f"Verified {len(tools)} tools, two clients, partial frames, A/B, undo, "
                  f"worker, FLAC, {len(stems['files'])} stems, master ({mix['lufs_i']:.2f} LUFS, {mix['true_peak_dbtp']:.2f} dBTP), "
                  "save, MIDI import/export, cleanup and disconnect.")
    with process(binary, "studio", "--open", midi, "--mcp", endpoint) as gui:
        wid = until(lambda: endpoint.exists() and studio_id())
        with process(binary, "mcp", "--connect", endpoint) as link:
            client = Client(link)
            info = client.call("session_info")
            assert info["modified"] and info["title"] == imported["title"]
            assert client.call("list_user_sounds")["sounds"] == saved["sounds"]
            # Idle DSP can already have advanced the live meters at startup.
            assert len(info["tracks"]) == len(imported["tracks"])
            for actual, expected in zip(info["tracks"], imported["tracks"], strict=True):
                assert 0 <= actual["peak"] < 1 and 0 <= expected["peak"] < 1
                assert {**actual, "peak": 0} == {**expected, "peak": 0}
            client.call("save_session_json", out_path=str(work / "launch.json"))
            request_close(wid)
            assert gui.wait(timeout=12) == 0
            assert not endpoint.exists()
            print("Verified opening a MIDI file at startup.")

    with process(binary, "studio", "--mcp-review", endpoint) as gui:
        wid = until(lambda: endpoint.exists() and studio_id())
        with process(binary, "mcp", "--connect", endpoint) as link:
            reviewer = Client(link)
            catalog = {t["name"]: t for t in reviewer.send("tools/list", {})["tools"]}
            assert len(catalog) == 25 and {"suggest_game_music", "list_takes", "get_capture_midi", "get_midi_fx", "get_drum_rack", "get_rack", "analyze_track_spectrum", "inspect_groove", "analyze_mix", "analyze_master", "get_clips", "describe_edit", "propose_edits"} <= catalog.keys()
            assert not {"review_edits", "set_session", "load_user_sound", "save_session_json"} & catalog.keys()
            edits = catalog["propose_edits"]["inputSchema"]["properties"]["edits"]["items"]["properties"]
            assert "load_user_sound" not in edits["tool"]["enum"]
            assert {"bpm", "loop_enabled", "loop_start_tick", "loop_end_tick"} <= reviewer.call("describe_edit", tool="set_session")["properties"].keys()
            for tool, field in (("apply_note_tool", "config"), ("capture_midi", "seconds"), ("set_midi_fx", "devices"),
                                ("print_midi_fx", "track_idx"), ("set_drum_pad", "pad"),
                                ("create_group_track", "members"), ("set_track_group", "group_idx"),
                                ("set_group_fold", "folded"), ("set_macro_randomization", "mode"),
                                ("randomize_macros", "seed"), ("randomize_macros", "save_as"),
                                ("set_clip_follow_action", "rule"), ("comp_takes", "take_idx"), ("delete_take", "take_idx")):
                assert tool in edits["tool"]["enum"] and tool not in catalog
                assert field in reviewer.call("describe_edit", tool=tool)["properties"]
            colors = reviewer.call("describe_edit", tool="set_track_mix")["properties"]["color"]["enum"]
            assert set(colors) == {"rose", "cyan", "violet", "gold", "mint", "orange", "blue", "pink"}
            assert "target" in reviewer.call("describe_edit", tool="set_knob")["properties"]
            note_schema = reviewer.call("describe_edit", tool="apply_note_tool")["properties"]["config"]
            assert set(note_schema["properties"]["kind"]["enum"]) == {
                "strum_up", "strum_down", "ornament", "span", "time_warp", "euclidean", "seed", "stacks"}
            stage = reviewer.call("describe_edit", tool="set_midi_fx")["properties"]["devices"]["items"]["properties"]
            assert {"cc_control", "note_length"} <= set(stage["kind"]["enum"])
            assert {"gate", "controller"} <= stage.keys()
            assert "rack" in reviewer.call("describe_edit", tool="set_rack")["properties"]
            spectrum = reviewer.call("analyze_track_spectrum", track_idx=3, bars=1)
            assert spectrum["tracks"][0]["track_idx"] == 3 and spectrum["tracks"][0]["centroid_hz"] > 0
            assert reviewer.call("inspect_arrangement", bars=1)["spectrum"] == spectrum
            assert "changes" in reviewer.call("describe_edit", tool="edit_chords")["properties"]
            assert "guide" in reviewer.call("describe_edit", tool="apply_groove")["properties"]
            assert len(reviewer.call("inspect_groove", track_idx=0)["points"]) == 3
            reviewer.call("describe_edit", tool="load_user_sound", expect_error=True)
            info = reviewer.resource("session")
            assert info["status"] == "Review access"
            scan = reviewer.call("analyze_mix", track_idx=0, bars=1)
            assert scan["revision"] == info["revision"] and not scan.get("proposal")
            target = work / "blocked.json"

            def refuse(tool, **args):
                # Exercise Studio's own boundary independently of MCP discovery.
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as raw:
                    raw.settimeout(5)
                    raw.connect(str(endpoint))
                    raw.sendall(json.dumps({"tool": tool, "arguments": json.dumps(args)}).encode())
                    raw.shutdown(socket.SHUT_WR)
                    with raw.makefile("rb") as stream:
                        reply = json.load(stream)
                    assert not reply["ok"] and "Review access" in reply["text"]

            refuse("set_session", bpm=205)
            refuse("set_track_mix", track_idx=3, color="mint")
            refuse("set_knob", track_idx=3, target={"control": "synth", "slot": 0}, value=0.61)
            refuse("apply_note_tool", track_idx=0, start_tick=0, end_tick=960, config={"kind": "seed"})
            assert reviewer.call("list_takes", track_idx=3)["takes"] == []
            refuse("create_group_track", name="Keys", members=[1])
            refuse("set_clip_follow_action", track_idx=3, rule={"start_bar": 0, "action": "next"})
            refuse("comp_takes", track_idx=3, take_idx=0)
            refuse("capture_midi", track_idx=3)
            refuse("set_midi_fx", track_idx=3, devices=[])
            refuse("set_drum_pad", track_idx=5, pad={"pitch": 46})
            refuse("set_rack", track_idx=0, rack={})
            refuse("set_macro_randomization", track_idx=3, macro_idx=0, mode="include")
            refuse("randomize_macros", track_idx=3, seed=13)
            refuse("edit_chords", changes=[{"bar": 0, "symbol": "A7"}])
            refuse("record_midi", action="start")
            refuse("launch_clips", mix=launch)
            refuse("transport", action="play")
            refuse("save_session_json", out_path=str(target))
            refuse("render_preview_wav", out_path=str(work / "blocked.wav"))
            assert not target.exists() and not (work / "blocked.wav").exists()
            plan = dict(expected_revision=info["revision"], title="Space", reason="Room for the response")
            reviewer.call("propose_edits", **plan, expect_error=True, edits=[
                {"tool": "load_user_sound", "arguments": {"name": "Studio copper", "track_idx": 2}}])
            batch = [{"tool": "set_session", "arguments": {"bpm": 137}},
                     {"tool": "draw_automation", "arguments": {
                         "track_idx": 3, "target": {"control": "expression"}, "start_tick": 0,
                         "end_tick": 960, "form": "smooth", "from_value": 0.55, "to_value": 1.0}}]
            bus = len(info["tracks"])
            original_rack = reviewer.call("get_rack", track_idx=3)
            source = reviewer.call("list_notes", track_idx=3)
            def position():
                return next(t["base"] for t in reviewer.call("get_automation", track_idx=3)["targets"]
                            if t["target"]["control"] == "synth" and t["target"].get("slot", 0) == 0)

            before_position = position()
            assert abs(before_position - 0.61) > 0.001 and info["tracks"][3]["color"] != "mint"
            batch.extend([
                {"tool": "set_track_mix", "arguments": {"track_idx": 3, "color": "mint"}},
                {"tool": "set_knob", "arguments": {"track_idx": 3, "target": {"control": "synth", "slot": 0}, "value": 0.61}},
                {"tool": "apply_note_tool", "arguments": {
                    "track_idx": 3, "start_tick": 75, "end_tick": 1035,
                    "config": {"kind": "euclidean", "pitch": 60, "steps": 8, "pulses": 3}}},
                {"tool": "set_rack", "arguments": {"track_idx": 3, "rack": {
                    "chains": [{"name": "Dry"}], "mappings": [{"macro_idx": 0, "chain": 0, "target": "pan"}]}}},
                {"tool": "set_macro_randomization", "arguments": {"track_idx": 3, "macro_idx": 0, "mode": "include"}},
                {"tool": "randomize_macros", "arguments": {"track_idx": 3, "seed": 13, "amount": 0.25, "save_as": "Orbit"}},
                {"tool": "create_group_track", "arguments": {"name": "Keys", "members": [1]}},
                {"tool": "set_track_group", "arguments": {"track_idx": 3, "group_idx": bus}},
                {"tool": "set_clip_follow_action",
                 "arguments": {"track_idx": 3, "rule": {"start_bar": 0, "action": "next"}}},
            ])
            pending = reviewer.call("propose_edits", **plan, edits=batch)
            assert any(c["item"] == "4  WT POS" and c["after"] == "61.00%" for c in pending["changes"]), pending
            for action in ("apply", "preview", "reject"):
                refuse("review_edits", action=action, id=pending["id"])
            untouched = reviewer.resource("session")
            assert untouched["bpm"] == info["bpm"] and not untouched["modified"]
            assert untouched["proposal"]["id"] == pending["id"]
            assert reviewer.call("get_rack", track_idx=3) == original_rack

            def click(x, y):
                subprocess.run(["xdotool", "windowfocus", "--sync", str(wid), "mousemove",
                                "--window", str(wid), str(x), str(y), "click", "1"],
                               check=True, timeout=5)

            # The client is restricted to suggestions. Only the native controls
            # can audition and commit the proposed arrangement and mix.
            def session():
                return reviewer.resource("session")

            def envelope():
                return reviewer.call("get_automation", track_idx=3)["lanes"]

            assert not envelope()
            click(226, 65)  # Review workspace
            time.sleep(0.2)
            click(798, 758)  # B
            until(lambda: session()["bpm"] == 137, 5)
            assert session()["proposal"]["previewing"] and envelope()
            assert session()["tracks"][3]["color"] == "mint" and abs(position() - 0.61) < 0.0001
            audition = reviewer.call("list_notes", track_idx=3)
            assert len(audition["notes"]) == len(source["notes"]) + 3
            rolled = reviewer.call("get_rack", track_idx=3)
            assert rolled["randomization"][0] == "include" and 0 < rolled["macros"][0] <= 0.25
            assert rolled["variations"] == [{"name": "Orbit", "values": rolled["macros"]}]
            assert session()["tracks"][3]["group"] == bus and session()["tracks"][bus]["bus"]
            assert reviewer.call("get_clips")["rules"][0]["rule"]["action"] == "next"
            group = reviewer.call("analyze_track_spectrum", track_idx=bus, bars=1)["tracks"][0]
            assert group["bus"] and group["centroid_hz"] > 0
            click(715, 758)  # A
            until(lambda: session()["bpm"] == info["bpm"], 5)
            assert not envelope() and not session()["modified"] and len(session()["tracks"]) == bus
            assert reviewer.call("get_rack", track_idx=3) == original_rack
            assert reviewer.call("list_notes", track_idx=3) == source
            assert session()["tracks"][3]["color"] == info["tracks"][3]["color"] and position() == before_position
            click(960, 758)  # Apply from the original
            until(lambda: session()["modified"], 5)
            assert session()["bpm"] == 137 and not session().get("proposal") and envelope()
            assert reviewer.call("get_rack", track_idx=3) == rolled
            assert reviewer.call("list_notes", track_idx=3) == audition
            subprocess.run(["xdotool", "key", "ctrl+z"], check=True, timeout=5)
            until(lambda: not session()["modified"], 5)
            assert session()["bpm"] == info["bpm"] and not envelope()
            assert reviewer.call("get_rack", track_idx=3) == original_rack
            assert reviewer.call("list_notes", track_idx=3) == source
            assert session()["tracks"][3]["color"] == info["tracks"][3]["color"] and position() == before_position
            print("Verified review-only A/B, approval of Euclidean notes, a seeded variation, bus, routing, follow, tempo and curve, and one-step undo.")
            schema = catalog["suggest_game_music"]["inputSchema"]
            assert {"field", "town", "battle", "boss", "dungeon"} <= set(schema["properties"]["style"]["enum"])
            song = reviewer.call("suggest_game_music", style="boss", track_idx=3, bars=4,
                                 expected_revision=session()["revision"])
            assert len(session()["tracks"]) == bus and not session()["modified"]
            assert song["source"] == "mcp" and song["source_client"] == "live-test"
            assert song["replaces_song"] and "16 tracks" in song["summary"]
            refuse("review_edits", action="apply", id=song["id"])
            click(798, 758)
            until(lambda: len(session()["tracks"]) == 16, 5)
            assert session()["loop_bars"] == 16 and session()["proposal"]["previewing"]
            click(960, 758)
            until(lambda: session()["modified"], 5)
            subprocess.run(["xdotool", "key", "ctrl+z"], check=True, timeout=5)
            until(lambda: not session()["modified"], 5)
            assert len(session()["tracks"]) == bus
            print("Verified review-only game arrangement, native preview, apply and undo.")
            # Retain the pending-proposal close-confirmation check.
            plan["expected_revision"] = session()["revision"]
            reviewer.call("propose_edits", **plan, edits=batch)
            request_close(wid)
            time.sleep(0.25)
            subprocess.run(["xdotool", "windowfocus", "--sync", str(wid), "mousemove", "--window",
                            str(wid), "1250", "121", "click", "1"], check=True)
            assert gui.wait(timeout=12) == 0 and not endpoint.exists()
            print("Verified review-only discovery, edit schema lookup, staged proposals and direct socket restrictions.")


def run_isolated(script, description, check):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--isolated", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    # The ALSA PipeWire PCM bypasses PULSE_SERVER. Keep every GUI check on
    # Studio's silent clock, even when invoked directly with --isolated.
    os.environ["TYMPANIC_NO_AUDIO"] = "1"
    if not args.isolated:
        env = dict(os.environ, XDG_SESSION_TYPE="x11", PULSE_SERVER="unix:/nonexistent/tympanic-test")
        env.pop("WAYLAND_DISPLAY", None)
        software = Path("/usr/share/vulkan/icd.d/lvp_icd.json")
        if software.exists():
            env["VK_DRIVER_FILES"] = str(software)
        # Keep the virtual display available between successive Studio launches.
        subprocess.run(["xvfb-run", "-a", "-s", "-screen 0 1600x1000x24 -noreset", sys.executable,
                        "-B", script, args.binary.resolve(), "--isolated"], env=env, check=True, timeout=100)
    else:
        with tempfile.TemporaryDirectory(prefix="tympanic-link-") as work:
            os.environ["XDG_DATA_HOME"] = str(Path(work) / "data")
            os.environ["XDG_STATE_HOME"] = str(Path(work) / "state")
            check(args.binary.resolve(), Path(work))


if __name__ == "__main__":
    run_isolated(__file__, __doc__, exercise)
