"""Regression coverage for the interactive client and its terminal boundary."""
from contextlib import redirect_stdout
from io import StringIO
import fcntl
import os
from pathlib import Path
import pty
import select
import struct
import subprocess
import tempfile
import termios
import time
import unittest
from unittest.mock import patch

from corexlib.config import CoreXConfig, CommandSpec
from corexlib.workspace import Workspace, fit

ROOT = Path(__file__).resolve().parents[1]


class WorkspaceTests(unittest.TestCase):
    def test_collection_order_and_aliases(self):
        cfg = CoreXConfig()
        cfg.commands = {k: CommandSpec(k, "Custom", k, "true") for k in ("ask", "other")}
        state = dict(pinned=["other"], frequency={"ask": 12}, last_used={"ask": 2, "other": 1})
        with patch("corexlib.workspace.load_user_state", return_value=state):
            view = Workspace(cfg, True)
        self.assertEqual(view.results, ["other", "ask"])
        self.assertEqual(view.groups["Recent"], ["ask", "other"])
        for query, expected in (("copilot", ["ask"]), ("@favorites", ["other"]), ("absent", [])):
            view.query = query
            view.filter()
            self.assertEqual(view.results, expected)

    def test_search_ranking_and_quiet_results(self):
        cfg = CoreXConfig()
        cfg.commands = {
            "ask": CommandSpec("ask", "Custom", "Primary result", "hidden-script"),
            "ask-more": CommandSpec("ask-more", "Custom", "Secondary result", "true"),
            "other": CommandSpec("other", "Custom", "Ask about cobalt", "true"),
        }
        state = dict(pinned=["other"], frequency={}, last_used={})
        with patch("corexlib.workspace.load_user_state", return_value=state):
            view = Workspace(cfg, True)
        view.query = "cobalt"
        view.filter()
        self.assertEqual(view.results, ["other"])
        for query in ("", "ask"):
            view.query = query
            view.filter()
            if query:
                self.assertEqual(view.results, ["ask", "ask-more", "other"])
            view.index = view.results.index("ask")
            for width in (36, 62, 92, 128, 200):
                with patch("shutil.get_terminal_size", return_value=(width, 24)), redirect_stdout(StringIO()) as output:
                    view.draw()
                frame = output.getvalue()
                self.assertEqual(frame.count("Primary result"), 1)
                for hidden in ("Secondary result", "cobalt", "hidden-script", "copilot", "Access / aliases"):
                    self.assertNotIn(hidden, frame)
        preview = [line for line, tone in view.inspector("ask", 60)]
        self.assertIn("hidden-script", preview)

    def test_terminal_text(self):
        self.assertEqual(fit("example", 4), "exa…")
        self.assertNotIn("\033", fit("\033[2J", 20))

    def test_panel_boundaries_and_mode(self):
        cfg = CoreXConfig()
        cfg.commands = {"ask": CommandSpec("ask", "Custom", "Test", "true")}
        with patch("corexlib.workspace.load_user_state", return_value=dict(pinned=[], frequency={}, last_used={})):
            view = Workspace(cfg, True)
        for width, dividers in ((128, 2), (92, 1), (62, 0)):
            with self.subTest(width=width), patch("shutil.get_terminal_size", return_value=(width, 24)):
                output = StringIO()
                with redirect_stdout(output):
                    view.draw()
                frame = output.getvalue()
                self.assertIn("Search", frame)
                self.assertIn("Dry run", frame)
                self.assertEqual(frame.count("┬"), dividers)
                self.assertEqual(frame.count("┴"), dividers)
                self.assertEqual(frame.count("─"), (width - 4) * 3 if width == 62 else (width - (6 if width >= 96 else 4)) * 2)
        view.dry_run = False
        with redirect_stdout(StringIO()) as live, patch("shutil.get_terminal_size", return_value=(92, 24)):
            view.draw()
        self.assertNotIn("Dry run", live.getvalue())
        self.assertIn("Enter Run", live.getvalue())

    def test_command_round_trip(self):
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, HOME=home, TERM="xterm-256color", NO_COLOR="1", COREX_UI="workspace")
            master, slave = pty.openpty()
            self.addCleanup(os.close, master)
            self.addCleanup(os.close, slave)
            saved = termios.tcgetattr(slave)
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 120, 0, 0))
            with subprocess.Popen([str(ROOT / "cx"), "--dry-run"], stdin=slave, stdout=slave,
                                  stderr=slave, env=env) as proc:
                def expect(marker):
                    seen = bytearray()
                    end = time.monotonic() + 5
                    while marker not in seen:
                        if not select.select([master], [], [], max(0, end-time.monotonic()))[0]:
                            self.fail(repr(seen[-500:]))
                        seen.extend(os.read(master, 65536))
                    self.assertNotIn(b"\033[38;", seen)
                try:
                    expect(b"Favorites")
                    self.assertFalse((Path(home) / ".local/share/corex/state.json").exists())
                    os.write(master, b"\x07")
                    expect(b"Keyboard shortcuts")
                    os.write(master, b"\x1b")
                    expect(b"Favorites")
                    os.write(master, b"calc")
                    expect(b"Hcalc")
                    def resize(cols, rows):
                        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
                    resize(103, 20)
                    expect(b"C Compact")
                    resize(104, 20)
                    expect(b"cx calc")
                    resize(104, 19)
                    expect(b"C Compact")
                    os.write(master, b"c")
                    expect(b"cx calc")
                    os.write(master, b"\t")
                    expect(b"Pinned calc")
                    os.write(master, b"\x1b[C")
                    expect(b"Favorites    1")
                    os.write(master, b"\r")
                    expect(b"Built-in action: cx __builtin calc")
                    self.assertEqual(proc.wait(timeout=3), 0)
                    restored = termios.tcgetattr(slave)
                    # Darwin marks pending input on a raw-to-canonical transition.
                    restored[3] &= ~getattr(termios, "PENDIN", 0)
                    saved[3] &= ~getattr(termios, "PENDIN", 0)
                    self.assertEqual(saved, restored)
                finally:
                    if proc.poll() is None:
                        proc.kill()
            self.assertIn(b"calc", subprocess.check_output([str(ROOT / "cx"), "pinned"], env=env))
