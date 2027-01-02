#!/usr/bin/env python3
"""Drag a MIDI file to Studio under a private nested Wayland compositor."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from check_live_studio import Client, process, until


def qt_source(file):
    from PyQt6.QtCore import Qt, QMimeData, QUrl
    from PyQt6.QtGui import QDrag
    from PyQt6.QtWidgets import QApplication, QLabel

    class Source(QLabel):
        def mouseMoveEvent(self, event):
            if event.buttons() & Qt.MouseButton.LeftButton:
                data = QMimeData()
                data.setUrls([QUrl.fromLocalFile(str(file))])
                drag = QDrag(self)
                drag.setMimeData(data)
                drag.exec(Qt.DropAction.CopyAction)

    app = QApplication([])
    source = Source("Drag a file")
    source.resize(160, 100)
    source.show()
    app.exec()


def exercise(binary, qt):
    work = Path(os.environ["XDG_RUNTIME_DIR"])
    endpoint = work / "studio.sock"
    midi = work / "Keys + bass #1.mid"
    source = Path(__file__) if qt else Path(__file__).with_name("check_project_files.py")
    outer = os.environ.copy()

    def send(*args):
        subprocess.run(["xdotool", *map(str, args)], env=outer, check=True, timeout=5)
        time.sleep(.18)

    with process("kwin_wayland", "--x11-display", outer["DISPLAY"], "--no-lockscreen", "--no-global-shortcuts",
                 "--width", "1680", "--height", "990", "--socket", "wayland-ui") as compositor:
        until(lambda: (work / "wayland-ui").exists(), 8)
        time.sleep(1.2)
        # Only the compositor and xdotool use the outer virtual X display.
        # The two clients must not be able to fall back to X11.
        os.environ.pop("DISPLAY")
        os.environ.update(WAYLAND_DISPLAY="wayland-ui", XDG_SESSION_TYPE="wayland",
                          GDK_BACKEND="wayland", QT_QPA_PLATFORM="wayland")
        with process(binary, "studio", "--mcp", endpoint) as app:
            until(endpoint.exists, 8)
            time.sleep(1.6)
            with process(binary, "mcp", "--connect", endpoint) as link:
                call = Client(link).call
                call("export_midi", out_path=str(midi))
                with process(sys.executable, "-B", source, "--drag", midi) as window:
                    time.sleep(.8)
                    # KWin centers the small drag source over the Studio window.
                    send("mousemove", 835, 511, "mousedown", 1)
                    try:
                        for i in range(1, 11):
                            send("mousemove", 835 + 355 * i // 10, 511 - 193 * i // 10)
                    finally:
                        send("mouseup", 1)
                    until(lambda: call("session_info")["status"].startswith("Imported MIDI"), 6)
                    assert call("session_info")["modified"] and midi.is_file()
                    window.terminate()
            app.terminate()
        compositor.terminate()
    print("Verified native Wayland drop from", "Qt" if qt else "GTK")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--qt", action="store_true", help="Use a PyQt6 drag source instead of GTK 3")
    parser.add_argument("--nested", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.nested:
        exercise(args.binary.resolve(), args.qt)
        return
    with tempfile.TemporaryDirectory(prefix="tympanic-wayland-") as tmp:
        env = dict(os.environ, HOME=tmp, XDG_RUNTIME_DIR=tmp, XDG_DATA_HOME=tmp + "/data",
                   XDG_CONFIG_HOME=tmp + "/config", XDG_STATE_HOME=tmp + "/state", XDG_CACHE_HOME=tmp + "/cache",
                   KWIN_COMPOSE="Q", TYMPANIC_NO_AUDIO="1", QT_QPA_PLATFORM="xcb", XDG_SESSION_TYPE="x11",
                   XDG_CURRENT_DESKTOP="KDE", PULSE_SERVER="unix:/nonexistent/tympanic-test")
        for key in ("WAYLAND_DISPLAY", "WAYLAND_SOCKET", "DBUS_SESSION_BUS_ADDRESS", "SESSION_MANAGER"):
            env.pop(key, None)
        software = Path("/usr/share/vulkan/icd.d/lvp_icd.json")
        if software.exists():
            env["VK_DRIVER_FILES"] = str(software)
        # KWin needs a session bus, but desktop portals and wallet services
        # must not auto-start and keep writing to the temporary home on exit.
        bus = Path(tmp) / "bus.conf"
        bus.write_text(f"""<busconfig><type>session</type><listen>unix:dir={tmp}</listen>
            <policy context="default"><allow send_destination="*"/><allow receive_sender="*"/>
            <allow own="*"/></policy></busconfig>""")
        subprocess.run(["xvfb-run", "-a", "-s", "-screen 0 1800x1060x24 -noreset",
                        "dbus-run-session", f"--config-file={bus}", "--",
                        sys.executable, "-B", __file__, *sys.argv[1:], "--nested"], env=env, check=True, timeout=45)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--drag":
        qt_source(Path(sys.argv[2]))
    else:
        main()
