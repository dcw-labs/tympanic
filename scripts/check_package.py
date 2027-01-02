#!/usr/bin/env python3
"""Exercise the extracted Studio launcher, project/MIDI opening and bundled MCP path."""

import os
from pathlib import Path
import subprocess

from check_live_studio import Client, process, request_close, run_isolated, studio_id, until


def exercise(binary, work):
    root = binary.parent.parent
    launcher = root / "Tympanic-Studio"
    os.environ.pop("LD_LIBRARY_PATH", None)
    subprocess.run(["sha256sum", "--quiet", "-c", "SHA256SUMS"], cwd=root, check=True)
    # Check the stripped, packaged executable. Undefined imports alone would
    # silently bypass Studio's Linux drag handlers.
    symbols = subprocess.check_output(["nm", "-D", "--defined-only", binary], text=True)
    defined = {line.split()[-1] for line in symbols.splitlines() if line.strip()}
    missing = {"wl_proxy_add_listener", "xcb_poll_for_event"} - defined
    assert not missing, f"Missing Linux drop handlers in {binary}: {missing}"
    os.chdir(work)
    project = work / "My first song.tympanic.json"
    midi = work / "My first song.mid"
    with process(binary, "mcp") as link:
        client = Client(link)
        client.call("set_session", bpm=142, title="Relocated project")
        client.call("set_track_mix", track_idx=0, color="pink")
        client.call("save_session_json", out_path=str(project))
        client.call("set_session", title="Imported MIDI")
        client.call("export_midi", out_path=str(midi))
    endpoint = work / "project.sock"
    for args in [[], [project.name], [midi.name, "--mcp", endpoint]]:
        with process(launcher, *args) as gui:
            wid = until(studio_id)
            loaded = Path(f"/proc/{gui.pid}/maps").read_text()
            assert str(root / "lib/libwgpu_native.so") in loaded
            if args:
                name = subprocess.check_output(["xdotool", "getwindowname", str(wid)], text=True)
                assert ("Relocated project" if args[0] == project.name else "Imported MIDI") in name, name
            if args and args[0] == midi.name:
                with process(binary, "mcp", "--connect", endpoint) as link:
                    client = Client(link)
                    assert client.call("session_info")["modified"]
                    client.call("save_session_json", out_path=str(work / "imported.json"))
            request_close(wid)
            assert gui.wait(timeout=8) == 0
    print("Verified the launcher with no arguments, a project, MIDI and a relocated GPU runtime.")


if __name__ == "__main__":
    run_isolated(__file__, __doc__, exercise)
