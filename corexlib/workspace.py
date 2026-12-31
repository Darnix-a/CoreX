"""Keyboard-driven command browser. Only imported for interactive terminals."""

import os
import select
import shutil
import subprocess
import sys
import termios
import textwrap
import tty
import unicodedata
from contextlib import contextmanager

from . import style
from .catalog import CATEGORY_TAGS, REVERSE_COMMAND_ALIASES
from .config import load_config
from .settings import COREX_EXECUTABLE
from .state import load_user_state, toggle_pin_action
from .style import Style as S


LABELS = {
    "@ai": "AI & models", "@audio": "Audio & media", "@gpu": "Graphics",
    "@sys": "System", "@net": "Network", "@dev": "Development",
    "@daily": "Everyday", "@kernel": "Kernel", "@vulkan": "Vulkan",
    "@mem": "Memory", "@netflow": "Traffic", "@dsp": "Signal tools",
    "@docker": "Containers", "@code": "Code", "@custom": "Custom",
}


def echo_note(cmd):
    cmd = cmd.strip()
    if cmd.startswith(("echo '", 'echo "')) and cmd.endswith(cmd[5]):
        return cmd[6:-1]
    return ""


def clean(value):
    return "".join(ch if ch.isprintable() else " " for ch in value)


def fit(value, width):
    """Clip at terminal cells, including wide glyphs in user commands."""
    if width <= 0:
        return ""
    value = clean(value)
    if value.isascii():
        return value if len(value) <= width else value[:width-1] + "…"
    used = 0
    for i, ch in enumerate(value):
        used += 0 if unicodedata.combining(ch) else 1 + (unicodedata.east_asian_width(ch) in "WF")
        if used > width:
            return value[:max(0, i-1)] + "…"
    return value


@contextmanager
def screen():
    saved = termios.tcgetattr(0)
    try:
        tty.setraw(0, termios.TCSANOW)
        print("\033[?1049h\033[?2004h", end="", flush=True)
        yield
    finally:
        print("\033[0m\033[?25h\033[?2004l\033[?1049l", end="", flush=True)
        termios.tcsetattr(0, termios.TCSADRAIN, saved)


def keypress():
    ch = os.read(0, 1)
    if ch == b"\x1b":
        if not select.select([0], [], [], .045)[0]:
            return "esc"
        seq = os.read(0, 1)
        if seq in (b"[", b"O"):
            while len(seq) < 24 and select.select([0], [], [], .045)[0]:
                seq += os.read(0, 1)
                if 64 <= seq[-1] <= 126:
                    break
        if seq == b"[200~":
            # Never interpret pasted control characters as actions.
            data = bytearray()
            while not data.endswith(b"\x1b[201~"):
                part = os.read(0, 1)
                if not part:
                    break
                data.extend(part)
            return "paste:" + clean(data[:-6].decode(errors="replace"))
        return {b"[A": "up", b"[B": "down", b"[C": "right", b"[D": "left",
                b"OA": "up", b"OB": "down", b"OC": "right", b"OD": "left",
                b"[5~": "pgup", b"[6~": "pgdn", b"[H": "home", b"[F": "end"}.get(seq, "")
    if ch == b"\x03":
        sys.exit(130)
    if not ch:
        return "esc"
    if ch[0] >= 192:
        for _ in range(1 + (ch[0] >= 224) + (ch[0] >= 240)):
            if select.select([0], [], [], .045)[0]:
                ch += os.read(0, 1)
    return ch.decode(errors="ignore")


FULL_WIDTH, FULL_HEIGHT = 104, 20


class Workspace:
    def __init__(self, cfg, dry_run):
        self.cfg = cfg
        self.dry_run = dry_run
        self.query = self.notice = ""
        self.index = self.scope = self.scroll = 0
        self.details = True
        self.live = None
        self.resize = self.compact = False
        self.interactive = False
        self.refresh()

    def refresh(self):
        state = load_user_state()
        self.pins = set(state["pinned"])
        self.freq = state["frequency"]
        recent = state["last_used"]
        commands = self.cfg.commands
        ordered = sorted(commands, key=lambda k: (k not in self.pins, -self.freq.get(k, 0),
                                                  commands[k].category, k))
        self.groups = {"All": ordered, "Favorites": [k for k in ordered if k in self.pins],
                       "Recent": sorted((k for k in recent if k in commands), key=recent.get, reverse=True)}
        self.tags = {}
        self.search = {}
        for k in ordered:
            spec = commands[k]
            tag = CATEGORY_TAGS.get(spec.category, "@custom")
            self.tags[k] = tag
            aliases = " ".join(REVERSE_COMMAND_ALIASES.get(k, []))
            pinned = "@pinned @favorites" if k in self.pins else ""
            self.search[k] = f"{k} {aliases} {tag} {pinned} {spec.description} {spec.category}".casefold()
        for tag in sorted(set(self.tags.values()), key=lambda t: LABELS.get(t, t)):
            self.groups[tag] = [k for k in ordered if self.tags[k] == tag]
        self.scope = list(self.groups).index(self.group) if getattr(self, "group", None) in self.groups else 0
        self.filter()

    def filter(self):
        self.group = list(self.groups)[self.scope]
        query = self.query.casefold().strip()
        terms = query.split()
        self.results = [k for k in self.groups[self.group] if all(t in self.search[k] for t in terms)]
        if query:
            self.results.sort(key=lambda k: (k != query, query not in REVERSE_COMMAND_ALIASES.get(k, []),
                                             not k.startswith(query), query not in k))
        self.index = min(self.index, max(0, len(self.results)-1))

    def summary(self, k, width, height):
        """Keep the default inspector brief and give warnings priority."""
        spec = self.cfg.commands[k]
        yield "cx " + k, S.BOLD + S.WHITE
        warnings = []
        if spec.unavailable:
            warnings.append("Unavailable on macOS")
        else:
            if spec.requires_sudo:
                warnings.append("Requires sudo")
            if spec.confirm:
                warnings.append("Asks first")
        missing = [] if spec.unavailable else [d for d in spec.deps if not shutil.which(d)]
        room = height - 1 - bool(warnings) - bool(missing)
        if room > 3:
            yield "", ""
            room -= 1
        if room > 0:
            for line in textwrap.wrap(spec.description, width, max_lines=min(room, 3), placeholder="…"):
                yield line, S.GRAY
        if (warnings or missing) and room > 3:
            yield "", ""
        if warnings:
            yield " · ".join(warnings), S.YELLOW
        if missing:
            yield "Missing  " + ", ".join(missing), S.RED

    def inspector(self, k, width):
        spec = self.cfg.commands[k]
        yield "cx " + k, S.BOLD + S.WHITE
        for line in textwrap.wrap(spec.description, width):
            yield line, S.WHITE
        yield "", ""
        if spec.unavailable:
            yield "Unavailable on macOS", S.YELLOW
            for line in textwrap.wrap(spec.unavailable, width):
                yield line, S.GRAY
            return
        flags = ["sudo" if spec.requires_sudo else "User"]
        flags.append("Asks first" if spec.confirm else "No confirmation")
        yield "   ".join(flags), S.YELLOW if spec.confirm or spec.requires_sudo else S.GRAY
        missing = [d for d in spec.deps if not shutil.which(d)]
        if missing:
            yield "Missing  " + ", ".join(missing), S.RED
        elif spec.deps:
            yield "Ready  " + ", ".join(spec.deps), S.GREEN
        yield "", ""
        yield "Shell", S.GRAY
        for line in spec.command.splitlines():
            for chunk in textwrap.wrap(line, width, replace_whitespace=False):
                yield chunk, S.WHITE
        aliases = REVERSE_COMMAND_ALIASES.get(k)
        yield "", ""
        if aliases:
            yield "Also  " + ", ".join(aliases), S.GRAY
        runs = self.freq.get(k, 0)
        yield f"{runs} run{'s' if runs != 1 else ''}" + ("   Pinned" if k in self.pins else ""), S.GRAY
        for line in textwrap.wrap(self.tags[k] + "  " + spec.category, width):
            yield line, S.GRAY
        if echo_note(spec.preview_cmd):
            yield "", ""
            for line in textwrap.wrap(echo_note(spec.preview_cmd), width):
                yield line, S.GRAY

    def draw(self):
        w, h = shutil.get_terminal_size()
        self.size = w, h
        edge = 3 if w >= 96 else 2 if w >= 55 else 1
        full = w >= FULL_WIDTH and h >= FULL_HEIGHT
        if full:
            self.compact = False
        self.resize = self.interactive and not full and (not self.compact or w < 32 or h < 9)
        rail = 20 if full else 0
        side = self.details and w >= 80
        pane = min(66, (w - rail) // 2) if side else 0
        top = 5 if h >= 18 else 3
        bottom = h - 3
        stacked = self.details and not side and h >= 16 and self.results
        split = bottom - min(6, h // 3) if stacked else bottom
        self.page = max(1, split-top)
        x = edge + rail
        right = w - edge - pane
        span = right - x - (2 if side else 0)
        bg, selected, rule = style.workspace_colors()
        buf = ["\033[?25l", S.RESET, bg, "\033[2J"]

        def put(y, col, value, tone="", width=None):
            if 0 <= y < h and 0 <= col < w:
                line = fit(value, min(w-col-1, width if width is not None else w))
                buf.append(f"\033[{y+1};{col+1}H{tone}{line}{S.RESET}{bg}")

        if self.resize:
            x = max(0, (w - 42) // 2)
            y = max(0, (h - 6) // 2)
            if w < 32 or h < 9:
                put(0, 0, "Esc quit")
                put(1, 0, f"{w}×{h} → {FULL_WIDTH}×{FULL_HEIGHT}")
                put(2, 0, "Compact needs 32×9")
            else:
                put(y, x, "Resize to show the sidebar", S.BOLD + S.WHITE)
                put(y+2, x, f"{w} × {h}   →   {FULL_WIDTH} × {FULL_HEIGHT}", S.CYAN)
                put(y+4, x, "C Compact    Esc Quit", S.GRAY)
            print("".join(buf), end="", flush=True)
            return
        y = 1 if top == 5 else 0
        label = y + 2
        line = "─" * (w - edge * 2)
        put(y + 1, edge, line, rule)
        put(bottom, edge, line, rule)
        if stacked:
            put(split, edge, line, rule)
        dividers = []
        if rail:
            dividers.append(x - 3)
        if side:
            dividers.append(right)
        for col in dividers:
            put(y + 1, col, "┬", rule)
            for row in range(label, bottom):
                put(row, col, "│", rule)
            put(bottom, col, "┴", rule)

        put(y, edge, "CoreX", S.BOLD + S.WHITE)
        field = edge + (rail or 8)
        prompt = "Search  " if w >= 40 else "Find "
        put(y, field, prompt, S.CYAN + S.BOLD)
        field += len(prompt)
        mode = "Dry run" if self.dry_run else ""
        if mode:
            put(y, w-edge-len(mode), mode, S.BOLD + S.GRAY)
        limit = max(1, w-field-edge-len(mode)-2)
        query = fit(self.query[-limit:], limit)
        placeholder = "Command, alias or @tag" if w >= 55 else "Command"
        put(y, field, query or placeholder, S.WHITE if query else S.GRAY, limit)
        put(label, x, f"{LABELS.get(self.group, self.group)}    {len(self.results)}", S.BOLD, span)
        if rail:
            put(label, edge, "Browse", S.GRAY)
            start = max(0, self.scope-self.page+2) if self.page < len(self.groups) else 0
            for i, group in enumerate(list(self.groups)[start:], start):
                gap = self.page != len(self.groups)
                row = top + i-start + int(gap and start < 3 <= i)
                if row >= bottom:
                    break
                active = group == self.group
                put(row, edge, ("› " if active else "  ") + LABELS.get(group, group), S.BOLD + S.CYAN if active else S.GRAY)
        if not self.results:
            put(top, x, "No matches" if self.query else "Nothing here yet", S.BOLD)
            hint = "Ctrl-U clears search" if self.query else "Tab pins a command" if self.scope == 1 else "Run a command to see it here"
            put(top+1, x, hint, S.GRAY)
            if top + 3 < bottom:
                put(top+3, x, "← →  Switch collection", S.GRAY)
        else:
            start = max(0, min(self.index-self.page//2, len(self.results)-self.page))
            for i, k in enumerate(self.results[start:start+self.page], start):
                row = top + i-start
                spec = self.cfg.commands[k]
                active = i == self.index
                marker = "★" if k in self.pins else " "
                prefix = ("›" if active else " ") + marker + " "
                if active:
                    put(row, x, " "*span, selected)
                ink = selected + S.BOLD if active else S.GRAY if spec.unavailable else S.WHITE
                status = "n/a" if spec.unavailable else "sudo" if spec.requires_sudo else ""
                put(row, x, prefix + k, ink, span-len(status)-1)
                if status:
                    put(row, x+span-len(status), status, selected if active else S.GRAY)
            k = self.results[self.index]
            if side or stacked:
                col, row, width = (right+3, label, pane-3) if side else (edge, split+1, w-edge*2)
                for i, (line, tone) in enumerate(self.summary(k, width, bottom-row), row):
                    if i >= bottom:
                        break
                    put(i, col, line, tone, width)
        action = "Test" if self.dry_run else "Run"
        if w >= 58:
            hint = f"Enter {action}    Tab Pin    ^V Preview    ^G Keys    Esc"
        elif w >= 42:
            hint = f"↵ {action}   Tab Pin   ^V Preview   ^G Keys"
        else:
            hint = f"↵ {action}  ^V Preview  ^G Keys"
        put(h-2, edge, self.notice or hint, S.WHITE)
        if self.live is not None:
            buf.append("\033[2J")
            put(1, edge, "↑ ↓ Scroll    Esc Back", S.BOLD)
            for i, line in enumerate(self.live[self.scroll:self.scroll+h-4], 3):
                put(i, edge, line, S.WHITE)
        else:
            buf.append(f"\033[{y+1};{field+len(query)+1}H\033[?25h")
        print("".join(buf), end="", flush=True)

    def invoke(self, *args, capture=False):
        cmd = [sys.executable, str(COREX_EXECUTABLE)]
        if self.cfg.source_path:
            cmd.extend(["--config", str(self.cfg.source_path)])
        cmd.extend(args)
        env = dict(os.environ, FZF_PREVIEW_COLUMNS=str(self.size[0]-4))
        return subprocess.run(cmd, capture_output=capture, text=True, env=env)

    def run(self):
        self.interactive = True
        while True:
            with screen():
                while True:
                    self.draw()
                    while not select.select([0], [], [], .08)[0]:
                        if shutil.get_terminal_size() != self.size:
                            self.draw()
                    if shutil.get_terminal_size() != self.size:
                        self.draw()
                    key = keypress()
                    if self.resize:
                        if key in ("esc", "q"):
                            return None
                        if key in ("c", "C") and self.size[0] >= 32 and self.size[1] >= 9:
                            self.compact = True
                        continue
                    self.notice = ""
                    if self.live is not None:
                        if key in ("esc", "?", "\x16", "q"):
                            self.live = None
                        elif key in ("up", "down"):
                            self.scroll = min(max(0, len(self.live)-1), max(0, self.scroll + (1 if key=="down" else -1)))
                        continue
                    if key == "esc":
                        return None
                    k = self.results[self.index] if self.results else None
                    if key in ("up", "down", "pgup", "pgdn", "home", "end", "\x10"):
                        delta = {"up": -1, "down": 1, "pgup": -self.page, "pgdn": self.page,
                                 "home": -len(self.results), "end": len(self.results), "\x10": -1}
                        self.index = max(0, min(len(self.results)-1, self.index+delta[key]))
                    elif key in ("left", "right"):
                        self.scope = (self.scope + (1 if key == "right" else -1)) % len(self.groups)
                        self.index = 0
                        self.filter()
                    elif key == "?":
                        self.details = not self.details
                    elif key in ("\x0e", "\x12"):
                        break
                    elif key in ("\n", "\r") and k:
                        if self.cfg.commands[k].unavailable and not self.dry_run:
                            self.notice = self.cfg.commands[k].unavailable
                        else:
                            return k
                    elif key == "\t" and k:
                        toggle_pin_action(k)
                        self.refresh()
                        if k in self.results:
                            self.index = self.results.index(k)
                        self.notice = ("Pinned " if k in self.pins else "Unpinned ") + k
                    elif key == "\x19" and k:
                        ok = self.invoke("__copy_cmd", k, capture=True).returncode == 0
                        self.notice = "Copied " + k if ok else "Could not copy " + k
                    elif key == "\x07":
                        self.scroll = 0
                        self.live = [
                            "Keyboard shortcuts", "Enter  Run selection" if not self.dry_run else "Enter  Dry run", "← →    Change collection", "↑ ↓    Select command",
                            "PgUp   Previous page", "PgDn   Next page", "Ctrl-U Clear search",
                            "Tab    Pin or unpin", "?      Toggle details", "Ctrl-V Full preview",
                            "Ctrl-D Dry run", "Ctrl-Y Copy command", "Ctrl-E Edit and run",
                            "Ctrl-N Command builder", "Ctrl-R Reload catalog", "Esc    Quit",
                        ]
                    elif key == "\x16" and k:
                        self.notice = "Loading preview…"
                        self.draw()
                        result = self.invoke("__preview", k, capture=True)
                        self.notice = ""
                        self.scroll = 0
                        self.live = [part for line in S.strip(result.stdout + result.stderr).splitlines()
                                     for part in textwrap.wrap(line, self.size[0]-6) or [""]]
                    elif key in ("\x04", "\x05") and k:
                        break
                    elif key in ("\x7f", "\b", "\x15") or key.startswith("paste:") or (len(key)==1 and key.isprintable()):
                        if key == "\x15":
                            self.query = ""
                        elif key in ("\x7f", "\b"):
                            self.query = self.query[:-1]
                        else:
                            self.query += key[6:] if key.startswith("paste:") else key
                        self.index = 0
                        self.filter()
            if key == "\x0e":
                self.invoke("builder")
            elif key == "\x04":
                self.invoke("--dry-run", k)
                print("Press any key to return  ", end="", flush=True)
                saved = termios.tcgetattr(0)
                try:
                    tty.setraw(0)
                    keypress()
                finally:
                    termios.tcsetattr(0, termios.TCSADRAIN, saved)
            elif key == "\x05":
                self.invoke("__edit_run", k)
            self.cfg = load_config(self.cfg.source_path, ignore_cache=True)
            self.refresh()
