import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("sync.py")
ROLES = ("coordinator", "reviewer")


class SyncTest(unittest.TestCase):
    def run_sync(self, home, *args):
        return subprocess.run([sys.executable, str(SCRIPT), "--home", str(home), *args],
                              capture_output=True, text=True)

    def test_drift_apply_and_idempotence(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / "bots"
            (home / "coordinator").mkdir(parents=True)
            soul = home / "coordinator" / "SOUL.md"
            soul.write_text("local change\n")
            dynamic = home / "coordinator" / "MEMORY.md"
            dynamic.write_text("keep me\n")
            for legacy in ("planner", "coder"):
                (home / legacy).mkdir()
                (home / legacy / "SOUL.md").write_text("legacy definition\n")
                (home / legacy / "MEMORY.md").write_text("legacy state\n")
            check = self.run_sync(home)
            self.assertEqual(check.returncode, 1)
            self.assertIn("local change", check.stdout)
            self.assertEqual(soul.read_text(), "local change\n")
            self.assertFalse((home / "reviewer").exists())
            self.assertEqual(self.run_sync(home, "--apply").returncode, 0)
            self.assertEqual(dynamic.read_text(), "keep me\n")
            for legacy in ("planner", "coder"):
                self.assertEqual((home / legacy / "SOUL.md").read_text(), "legacy definition\n")
                self.assertEqual((home / legacy / "MEMORY.md").read_text(), "legacy state\n")
            for role in ROLES:
                self.assertEqual((home / role / "SOUL.md").read_text(),
                                 (SCRIPT.parent / role / "SOUL.md").read_text())
            self.assertEqual(self.run_sync(home).returncode, 0)
            self.assertEqual(self.run_sync(home, "--apply").returncode, 0)

    def test_refuses_symlink_before_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / "bots"
            home.mkdir()
            outside = Path(directory) / "outside"
            outside.mkdir()
            (home / "reviewer").symlink_to(outside, target_is_directory=True)
            result = self.run_sync(home, "--apply")
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((home / "coordinator").exists())
            self.assertFalse((outside / "SOUL.md").exists())


if __name__ == "__main__":
    unittest.main()
