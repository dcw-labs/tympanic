#!/usr/bin/env python3
"""Build and archive the native Linux Studio candidate, with a relocatable MCP CLI."""

import argparse
import ctypes
import gzip
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
NAME = "Tympanic-Studio-0.1.0-rc1-linux-x86_64"
LINUX = ROOT / "packaging/linux"


def normalize(info):
    info.uid = info.gid = info.mtime = 0
    info.uname = info.gname = ""
    info.mode = 0o755 if info.isdir() or info.mode & 0o111 else 0o644
    return info


def build(app, args):
    for folder in ["bin", "lib", "licenses", "docs"]:
        (app / folder).mkdir(parents=True)
    binary = app / "bin/tympanic"
    library = app / "lib/libwgpu_native.so"
    if ctypes.CDLL(str(args.wgpu.resolve())).wgpuGetVersion() != 0x1D000101:
        raise SystemExit("Expected wgpu-native v29.0.1.1")
    shutil.copyfile(args.wgpu, library)
    if args.binary:
        shutil.copy(args.binary, binary)
    else:
        subprocess.run(["blood", "build", "--release", "-o", binary], cwd=ROOT, check=True)
    # Studio gives MCP the absolute executable path. The binary must find the
    # library directly even when spawned outside the desktop launcher.
    subprocess.run(["patchelf", "--set-rpath", "$ORIGIN/../lib", binary], check=True)
    env = os.environ.copy()
    env.pop("LD_LIBRARY_PATH", None)
    links = subprocess.check_output(["ldd", binary], env=env, text=True)
    if "not found" in links or not any(
        "libwgpu_native.so => " in line and
        Path(line.split(" => ", 1)[1].rsplit(" (", 1)[0]).resolve() == library.resolve()
        for line in links.splitlines()
    ):
        raise SystemExit(links)
    for name in ["Tympanic-Studio", "tympanic.svg", "install-menu.py"]:
        shutil.copy(LINUX / name, app)
    for name in ["LICENSE", "LICENSE_SOURCES.md", "README.md"]:
        shutil.copy(ROOT / name, app)
    for name in ["LICENSE", "THIRD-PARTY-NOTICES.md", "UNICODE-LICENSE.txt"]:
        shutil.copy(args.blood_home / name, app / "licenses" / ("Blood-" + name))
    shutil.copy(LINUX / "wgpu-native.LICENSE", app / "licenses")
    for doc in (ROOT / "docs").glob("*.md"):
        if not doc.stem.endswith(("_HANDOFF", "_PLAN")):
            shutil.copy(doc, app / "docs")
    shutil.copy(LINUX / "START-HERE.md", app)
    files = sorted(p for p in app.rglob("*") if p.is_file())
    (app / "SHA256SUMS").write_text("".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(app)}\n" for p in files
    ))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, help="Package an existing release build")
    parser.add_argument("--wgpu", type=Path, default=Path("/usr/local/lib/libwgpu_native.so"))
    parser.add_argument("--blood-home", type=Path, default=Path.home() / ".blood/toolchains/v0.0.28")
    parser.add_argument("--out", type=Path, default=ROOT / "out/rc1")
    args = parser.parse_args()
    if platform.system() != "Linux" or platform.machine() != "x86_64" or not shutil.which("patchelf"):
        parser.error("Run on Linux x86_64 with patchelf installed")
    args.out.mkdir(parents=True, exist_ok=True)
    archive = args.out / f"{NAME}.tar.gz"
    with tempfile.TemporaryDirectory(dir=args.out) as temp:
        app = Path(temp).resolve() / NAME
        build(app, args)
        stage = app.parent / archive.name
        with gzip.GzipFile(stage, "wb", mtime=0) as out, tarfile.open(mode="w", fileobj=out) as tar:
            tar.add(app, arcname=NAME, filter=normalize)
        stage.replace(archive)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".gz.sha256").write_text(f"{digest}  {archive.name}\n")
    print(archive)


if __name__ == "__main__":
    main()
