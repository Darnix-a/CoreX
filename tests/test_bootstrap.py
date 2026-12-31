import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = "https://github.com/Darnix-a/CoreX.git"


class BootstrapTests(unittest.TestCase):
    def test_occupied_path_is_never_overwritten(self):
        with tempfile.TemporaryDirectory(prefix="corex-bootstrap-occupied-") as directory:
            home = Path(directory)
            occupied = home / ".local/share/corex/source"
            occupied.mkdir(parents=True)
            marker = occupied / "my-file"
            marker.write_text("keep me")
            result = subprocess.run(["sh"], input=(ROOT / "bootstrap.sh").read_bytes(),
                                    env={**os.environ, "HOME": str(home)}, capture_output=True, timeout=30)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"checkout path is occupied", result.stderr)
            self.assertEqual(marker.read_text(), "keep me")

    def test_remote_installer_preserves_checkout_and_config(self):
        with tempfile.TemporaryDirectory(prefix="corex-bootstrap-") as directory:
            root = Path(directory)
            fixture = root / "repo"
            fixture.mkdir()
            for name in ("corex", "config.default.toml", "config.macos.toml", "install.sh",
                         "uninstall.sh", "bootstrap.sh", "corexlib", "shell", "packaging",
                         "completions"):
                source = ROOT / name
                target = fixture / name
                if source.is_dir():
                    shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__"))
                else:
                    shutil.copy2(source, target)
            (fixture / "cx").symlink_to("corex")
            git_env = {**os.environ, "GIT_AUTHOR_NAME": "CoreX QA", "GIT_AUTHOR_EMAIL": "qa@localhost",
                       "GIT_COMMITTER_NAME": "CoreX QA", "GIT_COMMITTER_EMAIL": "qa@localhost"}
            subprocess.run(["git", "init", "-b", "main", str(fixture)], env=git_env, check=True, capture_output=True)
            subprocess.run(["git", "-C", str(fixture), "add", "."], env=git_env, check=True, capture_output=True)
            subprocess.run(["git", "-C", str(fixture), "commit", "-m", "fixture"], env=git_env, check=True, capture_output=True)

            home = root / "home"
            home.mkdir()
            env = {**os.environ, "HOME": str(home), "GIT_CONFIG_COUNT": "2",
                   "GIT_CONFIG_KEY_0": f"url.{fixture.as_uri()}.insteadOf",
                   "GIT_CONFIG_VALUE_0": UPSTREAM,
                   "GIT_CONFIG_KEY_1": "protocol.file.allow", "GIT_CONFIG_VALUE_1": "always"}
            # The versioned executable and complete module tree must install via the same script used by curl | sh.
            for iteration in range(2):
                result = subprocess.run(["sh"], input=(ROOT / "bootstrap.sh").read_bytes(),
                                        env=env, capture_output=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
                cx = home / ".local/bin/cx"
                self.assertTrue(cx.is_symlink())
                self.assertIn(b"v4.1.0", subprocess.check_output([str(cx), "--version"], env=env))
                config = home / ".config/corex/config.toml"
                if iteration == 0:
                    with config.open("a") as out:
                        out.write('\n[commands.boot-test]\ncommand = "echo preserved"\n')
                    original = config.read_bytes()
                else:
                    self.assertEqual(config.read_bytes(), original)
                    self.assertEqual(subprocess.check_output([str(cx), "boot-test"], env=env).strip(), b"preserved")
            self.assertTrue((home / ".local/share/corex/source/corexlib/cli.py").is_file())


if __name__ == "__main__":
    unittest.main()
