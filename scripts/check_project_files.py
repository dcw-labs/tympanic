#!/usr/bin/env python3
"""Drive Linux file pickers and a real GTK file drag in a private X display."""
import base64
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import time
import wave

from check_live_studio import Client, process, request_close, run_isolated, studio_id, until


def drag_source(file, oversized=False):
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, Gdk

    source = Gtk.Window(title="Studio drag source")
    source.set_default_size(150, 100)
    source.add(Gtk.Label(label="Drag a file"))
    source.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, [], Gdk.DragAction.COPY)
    source.drag_source_add_uri_targets()
    uris = [file.as_uri()] * (512 if oversized else 1)
    source.connect("drag-data-get", lambda _w, _ctx, data, _info, _t: data.set_uris(uris))
    source.show_all()
    Gtk.main()


def exercise(binary, work):
    # Don't consult the user's KDE settings, recent documents or portal.
    os.environ.update(HOME=str(work), XDG_CONFIG_HOME=str(work / "config"), XDG_CACHE_HOME=str(work / "cache"),
                      XDG_RUNTIME_DIR=str(work), QT_QPA_PLATFORM="xcb", QT_QPA_PLATFORMTHEME="generic",
                      GDK_BACKEND="x11", GTK_USE_PORTAL="0", DBUS_SESSION_BUS_ADDRESS="unix:path=" + str(work / "none"))
    default = "kdialog" if Path("/usr/bin/kdialog").exists() else "zenity"
    chooser = os.environ.get("TYMPANIC_TEST_CHOOSER", default)
    assert chooser in ("kdialog", "zenity") and Path("/usr/bin", chooser).exists(), f"Install {chooser} for this test"
    kde = chooser == "kdialog"
    os.environ["XDG_CURRENT_DESKTOP"] = "KDE" if kde else "GNOME"
    endpoint = work / "studio.sock"
    recent = work / "data/tympanic/recent-projects.json"
    original = work / "Original project.tympanic.json"
    copy = work / "New version.tympanic.json"
    midi = work / "Keys + bass #1.mid"

    def send(*args):
        subprocess.run(["xdotool", *map(str, args)], check=True, timeout=5)
        time.sleep(.16)

    def find(name):
        p = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", name], capture_output=True, text=True)
        return int(p.stdout.splitlines()[0]) if p.stdout else None

    def dialog(save=False, path=None):
        title = "Save Studio project" if save else "Open Studio project or MIDI"
        chooser = until(lambda: find(title), 8)
        time.sleep(0.8)  # GTK maps the native window before its file model has loaded.
        send("windowfocus", "--sync", chooser)
        if path:
            if not save:
                send("key", "ctrl+l")
            send("key", "ctrl+a")
            # Paste the entire path so GTK cannot complete a directory
            # halfway through a simulated keystroke sequence.
            if not save and not kde:
                subprocess.run(["xclip", "-selection", "clipboard"], input=os.fsencode(path), check=True)
                send("key", "ctrl+v")
            else:
                send("type", "--delay", 12, path)
            time.sleep(.35)
            send("key", "Return")
        else:
            send("key", "Escape")
        until(lambda: not find(title), 5)
        send("windowfocus", "--sync", wid)

    def drag(path, oversized=False):
        with process(sys.executable, "-B", __file__, "--oversized" if oversized else "--drag", path) as source:
            src = until(lambda: find("Studio drag source"), 5)
            send("windowmove", src, 1390, 170, "mousemove", 1450, 220, "mousedown", 1)
            try:
                for x in (1410, 1320, 940, 820, 720):
                    send("mousemove", x, 220)
            finally:
                send("mouseup", 1)
            source.terminate()

    with process(binary, "studio", "--mcp", endpoint) as app:
        wid = until(lambda: endpoint.exists() and studio_id())
        with process(binary, "mcp", "--connect", endpoint) as link:
            call = Client(link).call
            def info():
                return call("session_info")

            send("windowfocus", "--sync", wid, "windowsize", wid, 1024, 720)
            call("set_session", title="Original project")
            send("key", "ctrl+s")
            dialog(True, original)
            until(lambda: original.exists() and not info()["modified"], 5)
            baseline = original.read_bytes()

            # Exercise real local drops into oscillator A through GTK.
            ti = json.loads(baseline)["selected_track"]
            prior = call("get_patch_json", track_idx=ti)
            assert prior["schema"] == "tympanic.wt.v1"
            cycle = [math.sin(math.tau * i / 2048) for i in range(2048)]
            wav = work / "Table + tone.wav"
            with wave.open(str(wav), "wb") as table:
                table.setparams((1, 2, 44100, 0, "NONE", ""))
                table.writeframes(struct.pack("<2048h", *(int(x * 30000) for x in cycle)))
            wt = work / "Table #2.wt"
            wt.write_bytes(struct.pack("<4sIHH4096f", b"vawt", 2048, 2, 0, *cycle, *cycle))
            for frames, path in enumerate((wav, wt), 1):
                drag(path)
                until(lambda: info()["modified"] and f"loaded {frames} frames" in info()["status"], 5)
                data = base64.b64decode(call("get_patch_json", track_idx=ti)["table_a"], validate=True)
                assert struct.unpack_from("<4sIHH", data) == (b"vawt", 2048, frames, 0)
                assert len(data) == 12 + 8192 * frames
                path.unlink()
                send("windowfocus", "--sync", wid, "key", "ctrl+z")
                until(lambda: not info()["modified"], 5)
                assert call("get_patch_json", track_idx=ti) == prior
            print("Verified WAV and WT drops, embedded cycles and one-step undo.", flush=True)

            call("set_session", title="New version")
            send("key", "ctrl+shift+s")
            dialog(True, work / "New version")
            until(lambda: copy.exists() and not info()["modified"], 5)
            assert json.loads(copy.read_bytes())["title"] == "New version" and original.read_bytes() == baseline
            assert json.loads(recent.read_text()) == [str(copy), str(original)]
            assert recent.stat().st_mode & 0o777 == 0o600
            send("key", "ctrl+o")
            dialog()
            assert info()["title"] == "New version"
            title = "Open Studio project or MIDI"
            send("key", "ctrl+o")
            until(lambda: find(title), 8)
            send("windowfocus", "--sync", wid, "key", "Escape")
            until(lambda: not find(title) and "cancelled" in info()["status"], 5)
            call("transport", playing=True, seek_tick=0)
            send("key", "ctrl+o")
            until(lambda: find(title), 8)
            old = info()["playhead_tick"]
            until(lambda: info()["playing"] and info()["playhead_tick"] != old, 3)
            call("set_session", bpm=131.25)
            dialog(False, original)
            until(lambda: "changed" in info()["status"], 5)
            current = info()
            assert current["title"] == "New version" and current["modified"] and current["bpm"] == 131.25
            call("transport", playing=False)
            send("key", "ctrl+z")
            until(lambda: not info()["modified"], 4)
            print(f"Verified {chooser} cancellation from Studio, playback and stale selection rejection.", flush=True)
            send("mousemove", "--window", wid, 945, 63, "click", 1)
            dialog(False, original)
            until(lambda: info()["title"] == "Original project", 5)
            assert json.loads(recent.read_text()) == [str(original), str(copy)]
            print("Verified first Save, Save As, cancel, Open and private recents.", flush=True)
            call("export_midi", out_path=str(midi))
            drag(copy, oversized=True)
            until(lambda: "Could not read the drop" in info()["status"], 5)
            assert info()["title"] == "Original project" and not info()["modified"]
            call("set_session", title="Keep these edits")
            drag(copy)
            assert info()["title"] == "Keep these edits" and info()["modified"]
            send("windowfocus", "--sync", wid, "key", "Escape")
            send("key", "ctrl+z")
            until(lambda: not info()["modified"], 4)
            drag(copy)
            until(lambda: info()["title"] == "New version", 5)
            assert original.read_bytes() == baseline
            print("Verified cancelled replacement and drag to open a Studio project.", flush=True)
            request_close(wid)
            assert app.wait(timeout=8) == 0

    with process(binary, "studio", "--mcp", endpoint) as app:
        wid = until(lambda: endpoint.exists() and studio_id())
        with process(binary, "mcp", "--connect", endpoint) as link:
            call = Client(link).call
            send("windowfocus", "--sync", wid, "key", "ctrl+shift+o")
            send("mousemove", "--window", wid, 139, 156, "click", 1)
            send("mousemove", "--window", wid, 118, 224, "click", 1)
            until(lambda: info()["title"] == "New version", 5)
            drag(midi)
            until(lambda: info()["modified"] and info()["status"].startswith("Imported MIDI"), 5)
            assert json.loads(recent.read_text()) == [str(copy), str(original)]
            print("Verified recent project after relaunch and drag to import MIDI with escaped punctuation.", flush=True)
            request_close(wid)
            time.sleep(.35)
            send("mousemove", "--window", wid, 1250, 121, "click", 1)
            assert app.wait(timeout=8) == 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] in ("--drag", "--oversized"):
        drag_source(Path(sys.argv[2]), sys.argv[1] == "--oversized")
    else:
        run_isolated(__file__, __doc__, exercise)
