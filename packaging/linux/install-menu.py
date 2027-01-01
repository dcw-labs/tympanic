#!/usr/bin/env python3
"""Optional per-user menu entry. The folder must stay in its current location."""

import os
from pathlib import Path

root = Path(__file__).resolve().parent
data = Path(os.environ.get("XDG_DATA_HOME", ""))
if not data.is_absolute():
    data = Path.home() / ".local/share"
entry = data / "applications/tympanic-studio.desktop"
if any(ch in str(root) for ch in "\r\n\t"):
    raise SystemExit("Move the application to a folder without control characters.")
# Desktop Entry string escaping follows Exec argument quoting.
exe = str(root / "Tympanic-Studio").replace("%", "%%")
for ch in '\\"$`':
    exe = exe.replace(ch, "\\" + ch)
exe = exe.replace("\\", "\\\\")
icon = str(root / "tympanic.svg").replace("\\", "\\\\")
entry.parent.mkdir(parents=True, exist_ok=True)
entry.write_text(f"""[Desktop Entry]
Type=Application
Name=Tympanic Studio
Comment=Compose, edit and mix MIDI arrangements
Exec="{exe}" %f
Icon={icon}
Terminal=false
Categories=AudioVideo;Audio;Midi;Sequencer;
""", encoding="utf-8")
print(f"Installed {entry}. Remove this file to uninstall the menu entry.")
