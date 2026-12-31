"""Test the native queue with a deterministic sink and a concurrent consumer."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class TestAudioRing(unittest.TestCase):
    def test_seeks_and_backpressure(self):
        source = Path(__file__).with_name("check_audio_ring.c")
        with tempfile.TemporaryDirectory() as work:
            runner = Path(work) / "ring"
            subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-O2",
                            "-Wall", "-Wextra", "-Werror", source, "-pthread",
                            "-ldl", "-o", runner], check=True, timeout=30)
            subprocess.run([runner], check=True, timeout=15)


if __name__ == "__main__":
    unittest.main()
