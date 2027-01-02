"""Test the opt-in microphone capture bridge with mocks and a concurrent consumer."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class TestAudioInRing(unittest.TestCase):
    def test_capture_ring_backends_and_lifecycle(self):
        source = Path(__file__).with_name("check_audio_in_ring.c")
        with tempfile.TemporaryDirectory() as work:
            runner = Path(work) / "capture_ring"
            subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-O2",
                            "-Wall", "-Wextra", "-Werror", source, "-pthread",
                            "-ldl", "-lm", "-o", runner], check=True, timeout=30)
            subprocess.run([runner], check=True, timeout=15)


if __name__ == "__main__":
    unittest.main()
