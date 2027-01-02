#!/usr/bin/env python3
"""Verify native typing, mouse, silent-clock and optional ALSA loopback recording.

Set TYMPANIC_TEST_MIDI=1 to include a private pair of ALSA sequencer ports.
"""
from __future__ import annotations

import os
import subprocess
import time

from check_live_studio import Client, process, request_close, run_isolated, studio_id, until


SOURCE = r"""
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <fcntl.h>
#include <sound/asequencer.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>
int main(int argc, char **argv) {
    assert(argc == 2);
    int dest = atoi(argv[1]);
    int fd = open("/dev/snd/seq", O_WRONLY | O_NONBLOCK | O_CLOEXEC);
    assert(fd >= 0 && dest > 0 && dest < SNDRV_SEQ_ADDRESS_UNKNOWN);
    int src;
    assert(ioctl(fd, SNDRV_SEQ_IOCTL_CLIENT_ID, &src) == 0 && src != dest);
    struct snd_seq_port_info input = { .addr.client = dest, .addr.port = 0 };
    assert(ioctl(fd, SNDRV_SEQ_IOCTL_GET_PORT_INFO, &input) == 0);
    assert(!strcmp(input.name, "MIDI In"));
    struct snd_seq_client_info target = { .client = dest };
    assert(ioctl(fd, SNDRV_SEQ_IOCTL_GET_CLIENT_INFO, &target) == 0);
    assert(!strcmp(target.name, "Tympanic Studio"));
    struct snd_seq_port_info output = {
        .addr.client = src, .name = "Tympanic private recorder check",
        .capability = SNDRV_SEQ_PORT_CAP_READ | SNDRV_SEQ_PORT_CAP_SUBS_READ | SNDRV_SEQ_PORT_CAP_NO_EXPORT,
        .type = SNDRV_SEQ_PORT_TYPE_APPLICATION,
    };
    assert(ioctl(fd, SNDRV_SEQ_IOCTL_CREATE_PORT, &output) == 0);
    struct snd_seq_port_subscribe sub = { .sender = output.addr, .dest = input.addr };
    assert(ioctl(fd, SNDRV_SEQ_IOCTL_SUBSCRIBE_PORT, &sub) == 0);
    struct snd_seq_event events[] = {
        { .type = SNDRV_SEQ_EVENT_NOTEON, .data.note = { .channel = 2, .note = 68, .velocity = 107 } },
        { .type = SNDRV_SEQ_EVENT_PITCHBEND, .data.control = { .channel = 2, .value = 4096 } },
        { .type = SNDRV_SEQ_EVENT_CONTROLLER, .data.control = { .channel = 2, .param = 1, .value = 101 } },
        { .type = SNDRV_SEQ_EVENT_CONTROLLER, .data.control = { .channel = 2, .param = 64, .value = 127 } },
        { .type = SNDRV_SEQ_EVENT_CONTROLLER, .data.control = { .channel = 2, .param = 74, .value = 118 } },
        { .type = SNDRV_SEQ_EVENT_CHANPRESS, .data.control = { .channel = 2, .value = 60 } },
    };
    for (unsigned i = 0; i < sizeof(events) / sizeof(*events); ++i) {
        events[i].source = output.addr;
        events[i].dest = input.addr;
        events[i].queue = SNDRV_SEQ_QUEUE_DIRECT;
        assert(write(fd, &events[i], sizeof(events[i])) == sizeof(events[i]));
    }
    /* Leave the key and pedal held. Closing the source must release both. */
    struct timespec wait = { .tv_nsec = 240000000L };
    nanosleep(&wait, NULL);
    assert(close(fd) == 0);
    return 0;
}
"""


def send(*args):
    subprocess.run(["xdotool", *map(str, args)], check=True)


def exercise(binary, work):
    endpoint = work / "recording.sock"
    loopback = os.environ.get("TYMPANIC_TEST_MIDI") == "1"
    source = work / "source"
    if loopback:
        subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-x", "c", "-", "-o", source], input=SOURCE, text=True, check=True)
    with process(binary, "studio", "--mcp", endpoint, *(["--midi"] if loopback else [])) as gui:
        wid = until(lambda: endpoint.exists() and studio_id())
        with process(binary, "mcp", "--connect", endpoint) as link:
            client = Client(link)
            call = client.call

            def status():
                return call("record_midi", action="status")

            def record():
                info = call("record_midi", action="start", settings={"count_in": False})
                assert info["active"] and info["track_idx"] == 3
                assert until(lambda: call("session_info")["playhead_tick"] > 0)

            def selected():
                return [n for n in call("list_notes", track_idx=3)["notes"] if n["selected"]]

            def undo():
                assert not call("history", action="undo")["modified"]

            info = status()
            send("windowfocus", "--sync", wid, "key", "ctrl+m")
            time.sleep(0.18)
            assert info["desktop"] and not info["active"] and bool(info.get("port_id")) == loopback
            send("keydown", "a", "keydown", "d")
            until(lambda: status()["held"] == [60, 64], 3)
            time.sleep(0.13)
            send("keyup", "d", "keyup", "a")
            until(lambda: not status()["held"], 3)
            assert call("get_capture_midi", track_idx=3)["available_notes"] == 2
            assert not call("session_info")["modified"]
            send("key", "ctrl+shift+c")
            until(lambda: len(selected()) == 2, 4)
            assert {n["pitch"] for n in selected()} == {60, 64}
            undo()
            plan = call("propose_edits", expected_revision=call("session_info")["revision"],
                        title="Capture", reason="Keep the unarmed chord", edits=[
                            {"tool": "capture_midi", "arguments": {"track_idx": 3}},
                            {"tool": "set_midi_fx", "arguments": {"track_idx": 3, "devices": [
                                {"kind": "chord", "amount": 7}, {"kind": "arp"},
                                {"kind": "note_length", "amount": 90, "gate": 80},
                                {"kind": "cc_control", "controller": "pressure", "amount": 55}]}},
                            {"tool": "set_drum_pad", "arguments": {"track_idx": 5,
                                "pad": {"pitch": 46, "choke": 1, "send_room": 0.25}}}])
            call("review_edits", id=plan["id"], action="preview")
            devices = call("get_midi_fx", track_idx=3)["devices"]
            assert len(selected()) == 2 and len(devices) == 4
            assert devices[2]["kind"] == "note_length" and devices[2]["gate"] == 80
            assert devices[3]["controller"] == "pressure" and devices[3]["amount"] == 55
            targets = call("get_automation", track_idx=3)["targets"]
            pressure = next(t for t in targets if t["target"]["control"] == "pressure")
            assert abs(pressure["base"] - 55 / 127) < 1e-5
            assert call("get_drum_rack", track_idx=5)["pads"][0]["choke"] == 1
            call("review_edits", id=plan["id"], action="reject")
            assert not selected() and not call("get_drum_rack", track_idx=5)["pads"]
            assert not call("get_midi_fx", track_idx=3)["devices"]
            print("Verified Capture MIDI, keyboard shortcut, MIDI FX and drum pad proposal preview and rejection.")
            fx = call("set_arpeggiator", track_idx=3, config={"enabled": True, "step_ticks": 80, "order": "up_down"})
            assert fx["arpeggiator"]["enabled"]
            record()
            send("keydown", "a", "keydown", "d")
            until(lambda: status()["held"] == [60, 64], 3)
            time.sleep(0.1)
            send("keyup", "d", "keyup", "a")
            until(lambda: not status()["held"], 3)
            send("key", "space")
            until(lambda: not status()["active"], 3)
            chord = selected()
            assert len(chord) == 2 and all(n["dur_tick"] > 20 for n in chord), chord
            assert call("history", action="undo")["modified"]
            assert call("session_info")["tracks"][3]["arpeggiator"]["step_ticks"] == 80
            undo()
            assert not call("session_info")["tracks"][3]["arpeggiator"]["enabled"]
            record()
            send("mousemove", "--window", wid, 38, 755, "mousedown", 1)
            until(lambda: status()["held"] == [60], 3)
            send("mousemove", "--window", wid, 102, 650)
            until(lambda: status()["held"] == [61], 3)
            send("mouseup", 1)
            until(lambda: not status()["held"], 3)
            assert call("record_midi", action="keep")["revision"] > 1
            assert {n["pitch"] for n in selected()} == {60, 61}
            undo()
            send("key", "r")
            until(lambda: status()["active"], 3)
            call("set_session", bpm=145, expect_error=True)
            send("key", "Escape")
            until(lambda: not status()["active"], 3)
            assert not call("session_info")["modified"]
            print("Verified source chords through an arpeggiator, white and black key glissando, cancellation and undo.")

            def click(x, y):
                send("mousemove", "--window", wid, x, y, "click", 1)

            for width, height, rec in [(1024, 720, 32), (1320, 820, 262)]:
                send("windowsize", wid, width, height)
                time.sleep(0.25)
                for action in ("discard", "keep", "stop"):
                    revision = status()["revision"]
                    click(rec, 24)
                    until(lambda: status()["active"], 3)
                    send("key", "a")
                    until(lambda: status()["recorded_notes"] == 1, 3)
                    if action == "stop":
                        click(rec + 88, 24)
                    else:
                        click(width - (164 if action == "discard" else 60), 64)
                    until(lambda: not status()["active"], 3)
                    assert not call("session_info")["playing"] and not status()["held"]
                    if action == "discard":
                        assert status()["revision"] == revision and not selected()
                    else:
                        assert [n["pitch"] for n in selected()] == [60]
                        undo()
            print("Verified fixed Rec and Stop, banner Keep and Discard and one-step undo at both window sizes.")
            # A second press is a deliberate punch-out, even on a short note.
            send("key", "r")
            until(lambda: status()["active"], 3)
            send("key", "a")
            until(lambda: status()["held"] == [60], 3)
            send("key", "r")
            until(lambda: not status()["active"], 3)
            assert [n["pitch"] for n in selected()] == [60]
            undo()
            send("key", "ctrl+shift+o")
            time.sleep(0.2)
            send("keydown", "space")
            try:
                until(lambda: call("session_info")["playing"], 3)
                time.sleep(0.95)
                assert call("session_info")["playing"]
            finally:
                send("keyup", "space")
            send("key", "space")
            until(lambda: not call("session_info")["playing"], 3)
            send("key", "ctrl+k")
            time.sleep(0.25)
            send("type", "--delay", 5, "Private draft")
            assert not status()["active"] and not call("session_info")["playing"]
            record()
            send("key", "space")
            until(lambda: not status()["active"], 3)
            assert not call("session_info")["modified"]
            send("key", "ctrl+m")
            time.sleep(0.25)
            send("keydown", "r")
            try:
                until(lambda: status()["active"], 3)
                time.sleep(0.9)
                assert status()["active"]
                send("key", "a")
                until(lambda: status()["recorded_notes"] == 1, 3)
                current = status()
                assert current["active"] and current["recorded_notes"] == 1, current
            finally:
                send("keyup", "r")
            assert not call("record_midi", action="discard")["active"]
            # Use the very next input after an MCP reply. The desktop must
            # already route keys and clicks to the newly presented controls.
            send("key", "ctrl+p")
            time.sleep(0.25)
            send("type", "--delay", 5, "bar 3")
            send("key", "Return")
            until(lambda: call("session_info")["playhead_tick"] == 3840, 3)
            assert call("record_midi", action="start", settings={"count_in": False})["active"]
            click(1320 - 164, 64)
            until(lambda: not status()["active"], 3)
            assert not call("session_info")["modified"]
            send("key", "ctrl+m")
            time.sleep(0.25)
            print("Verified quick R punch, held R and Space, Project, focused Ask and controls after remote discard and start.")
            call("transport", playing=False, rewind=True)
            call("set_session", loop_enabled=True, loop_start_tick=240, loop_end_tick=1200)
            call("record_midi", action="start", settings={"count_in": False, "passes": 2})
            for number, letter in enumerate(("a", "d"), 1):
                until(lambda: status()["pass_number"] == number, 4)
                send("key", letter)
                until(lambda: status()["recorded_notes"] == 1, 3)
            until(lambda: not status()["active"], 4)
            takes = call("list_takes", track_idx=3)["takes"]
            assert [t["notes"][0]["pitch"] for t in takes] == [60, 64], takes
            assert all(t["start_tick"] == 240 and t["end_tick"] == 1200 for t in takes)
            plan = call("propose_edits", title="Use first take", reason="Compare", expected_revision=status()["revision"],
                        edits=[{"tool": "comp_takes", "arguments": {"track_idx": 3, "take_idx": 0}}])
            call("review_edits", id=plan["id"], action="preview")
            assert any(n["pitch"] == 60 for n in selected())
            call("review_edits", id=plan["id"], action="reject")
            assert any(n["pitch"] == 64 for n in selected())
            call("history", action="undo")
            assert not call("list_takes", track_idx=3)["takes"]
            undo()
            print("Verified two loop passes, tick bounds, take selection, A/B rejection and undo.")
            if loopback:
                call("transport", playing=False, rewind=True)
                subprocess.run([source, str(info["port_id"])], check=True, timeout=3)
                until(lambda: not status()["held"], 3)
                call("capture_midi", track_idx=3, seconds=2)
                captured = [n for n in selected() if n["pitch"] == 68]
                assert len(captured) == 1 and captured[0]["velocity"] == 107 and captured[0]["dur_tick"] > 60, captured
                undo()
                print("Verified unarmed ALSA Capture MIDI and release on source disconnect.")
                mapping = {"control": "macro", "slot": 7}
                linked = call("set_midi_mapping", track_idx=3, cc=74, target=mapping)
                assert linked["mappings"][0]["target"] == mapping
                record()
                subprocess.run([source, str(info["port_id"])], check=True, timeout=3)
                until(lambda: status()["recorded_notes"] == 1 and not status()["held"], 4)
                assert not call("record_midi", action="keep")["active"]
                note, = selected()
                assert note["pitch"] == 68 and note["velocity"] == 107 and note["dur_tick"] > 60, note
                lanes = {lane["target"]["control"]: lane["points"]
                         for lane in call("get_automation", track_idx=3)["lanes"]}
                assert lanes["pitch_bend"][-1]["value"] == 0.5
                assert any(p["value"] == 0.75 for p in lanes["pitch_bend"])
                assert lanes["sustain"][-1]["value"] == 0
                assert any(p["value"] == 1 for p in lanes["sustain"])
                assert all(k in lanes for k in ("mod_wheel", "pressure"))
                assert any(abs(p["value"] - 118 / 127) < 1e-6 for p in lanes["macro"])
                assert call("history", action="undo")["modified"]
                remaining = call("get_automation", track_idx=3)
                assert not remaining["lanes"] and remaining["mappings"][0]["cc"] == 74
                undo()
                assert not call("get_automation", track_idx=3)["mappings"]
                print("Verified private ALSA, mapped macro, pedal, wheel, pressure, bend and disconnect.")
            # Native 1320x820 window. Record a move on an unselected strip,
            # then check the project from an independent MCP connection.
            call("transport", playing=False, rewind=True)
            send("mousemove", "--window", wid, 162, 65, "click", 1)
            time.sleep(0.16)
            send("key", "t", "key", "space")
            until(lambda: call("session_info")["playing"])
            first = call("session_info")["tracks"][0]["volume"]
            send("mousemove", "--window", wid, 77, 474, "mousedown", 1)
            time.sleep(0.1)
            send("mousemove", "--window", wid, 77, 384)
            time.sleep(0.16)
            send("mouseup", 1)
            time.sleep(0.25)
            send("key", "space")
            until(lambda: not call("session_info")["playing"])
            lane, = call("get_automation", track_idx=0)["lanes"]
            assert lane["target"]["control"] == "volume"
            points = lane["points"]
            assert len(points) >= 3 and max(p["value"] for p in points) > 0.65, points
            assert call("session_info")["tracks"][0]["volume"] == first
            assert abs(points[-1]["value"] * 1.25 - first) < 1e-5
            undo()
            assert not call("get_automation", track_idx=0)["lanes"]
            print("Verified native mixer Touch, fader release and single-step undo.")
            request_close(wid)
            assert gui.wait(timeout=8) == 0


if __name__ == "__main__":
    run_isolated(__file__, __doc__, exercise)
