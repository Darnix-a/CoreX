"""Notes, tasks, timers, calculator and color utilities."""

from typing import Any
from typing import Dict
from typing import List
from typing import Optional
import re
import shutil
import subprocess
import time

from .config import CoreXConfig, get_default_editor
from .fzf import run_fzf
from .style import Style, box_footer, box_header, log_error, log_info, log_success

def builtin_calc(expr: Optional[str] = None):
    import math
    exp = expr
    if not exp:
        print(f"{Style.CYAN}Expression (supports sqrt, sin, cos, pi, log, etc.):{Style.RESET} ", end="", flush=True)
        try:
            exp = input().strip()
        except (KeyboardInterrupt, EOFError):
            return
    if not exp:
        return

    safe_dict = {k: getattr(math, k) for k in dir(math) if not k.startswith("_")}
    safe_dict.update({"abs": abs, "round": round, "max": max, "min": min, "pow": pow})
    try:
        res = eval(exp, {"__builtins__": None}, safe_dict)
        print(f"{Style.CYAN}{Style.BOLD}Result:{Style.RESET} {Style.GREEN}{Style.BOLD}{res}{Style.RESET}")
    except Exception as e:
        log_error(f"Evaluation error: {e}")


def builtin_timer(duration_str: Optional[str] = None):
    dur_str = duration_str
    if not dur_str:
        print(f"{Style.CYAN}Timer duration (e.g. 5m, 30s, 1h):{Style.RESET} ", end="", flush=True)
        dur_str = input().strip()
    if not dur_str:
        return

    sec = 0
    m = re.match(r"^(\d+)([smh]?)$", dur_str)
    if m:
        val, unit = int(m.group(1)), m.group(2)
        if unit == "h":
            sec = val * 3600
        elif unit == "m":
            sec = val * 60
        else:
            sec = val
    else:
        log_error("Invalid duration format. Use 30s, 5m, 1h, etc.")
        return

    total = sec
    log_info(f"Countdown timer started for {dur_str}...")
    try:
        while sec > 0:
            pct = ((total - sec) / total) * 100
            bar = "█" * int((pct / 100) * 30)
            bar_pad = "░" * (30 - len(bar))
            mins, s = divmod(sec, 60)
            hrs, mins = divmod(mins, 60)
            t_disp = f"{hrs:02d}:{mins:02d}:{s:02d}" if hrs > 0 else f"{mins:02d}:{s:02d}"
            print(f"\r {Style.CYAN}⏳ [{Style.GREEN}{bar}{Style.DARK_GRAY}{bar_pad}{Style.CYAN}] {t_disp} remaining ({pct:.0f}%){Style.RESET}", end="", flush=True)
            time.sleep(1)
            sec -= 1
        print(f"\n\a{Style.GREEN}{Style.BOLD}✔ Timer completed! Time is up.{Style.RESET}")
        if shutil.which("notify-send"):
            subprocess.run(["notify-send", "CoreX Timer", f"Timer for {dur_str} completed!"])
    except KeyboardInterrupt:
        print(f"\n{Style.YELLOW}Timer canceled.{Style.RESET}")


def builtin_stopwatch():
    print(box_header("PRECISION STOPWATCH"))
    print(" [CTRL+C]: Stop")
    print(box_footer())
    start = time.time()
    try:
        while True:
            elapsed = time.time() - start
            m, s = divmod(elapsed, 60)
            ms = int((elapsed - int(elapsed)) * 1000)
            print(f"\r {Style.CYAN}{Style.BOLD}⏱  {int(m):02d}:{int(s):02d}.{ms:03d}{Style.RESET}", end="", flush=True)
            time.sleep(0.04)
    except KeyboardInterrupt:
        elapsed = time.time() - start
        m, s = divmod(elapsed, 60)
        ms = int((elapsed - int(elapsed)) * 1000)
        print(f"\n{Style.GREEN}✔ Final Time: {int(m):02d}:{int(s):02d}.{ms:03d}{Style.RESET}")


def builtin_notes(cfg: CoreXConfig, title: Optional[str] = None):
    import datetime
    cfg.notes_dir.mkdir(parents=True, exist_ok=True)
    ed = get_default_editor(cfg)
    ts = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    if title:
        sanitized = re.sub(r"[^\w\-]", "_", title.strip())
        note = cfg.notes_dir / f"{ts}_{sanitized}.md"
        note.write_text(f"# {title}\nDate: {datetime.datetime.now()}\n\n")
        subprocess.run([ed, str(note)])
        return

    notes = sorted(list(cfg.notes_dir.glob("*.md")), key=lambda p: p.stat().st_mtime, reverse=True)
    if not notes:
        note = cfg.notes_dir / f"{ts}_scratch.md"
        note.write_text(f"# Scratchpad\nDate: {datetime.datetime.now()}\n\n")
        subprocess.run([ed, str(note)])
        return

    items = [f"{p.name}\t{datetime.datetime.fromtimestamp(p.stat().st_mtime).strftime('%Y-%m-%d %H:%M')}" for p in notes]
    extra = [
        "--delimiter=\t",
        "--header=ENTER: Open | CTRL-D: Delete",
        f"--bind=ctrl-d:execute(rm -f '{cfg.notes_dir}/'{{1}})+reload(ls -1t '{cfg.notes_dir}' | awk '{{print $1}}')",
    ]
    sel = run_fzf(items, prompt="notes > ", preview_cmd=f"cat '{cfg.notes_dir}/'{{1}}", extra_args=extra)
    if sel:
        chosen = cfg.notes_dir / sel[0].split("\t")[0]
        subprocess.run([ed, str(chosen)])


def builtin_todo(cfg: CoreXConfig):
    import datetime
    import json
    cfg.todo_file.parent.mkdir(parents=True, exist_ok=True)
    tasks: List[Dict[str, Any]] = []
    if cfg.todo_file.exists():
        try:
            tasks = json.loads(cfg.todo_file.read_text())
        except Exception:
            tasks = []

    items = []
    for idx, t in enumerate(tasks):
        done = t.get("done", False)
        box = f"{Style.GREEN}[✔]{Style.RESET}" if done else f"{Style.YELLOW}[ ]{Style.RESET}"
        items.append(f"{idx}\t{box} {t.get('task')}")

    items.append("+ [Add new task...]")
    extra = [
        "--delimiter=\t",
        "--with-nth=2",
        "--header=ENTER: Toggle Done / Add | CTRL-D: Delete Task",
    ]
    sel = run_fzf(items, prompt="todo > ", extra_args=extra)
    if not sel:
        return

    choice = sel[0]
    if "+ [Add new task" in choice:
        print(f"{Style.CYAN}Enter new task description:{Style.RESET} ", end="", flush=True)
        txt = input().strip()
        if txt:
            tasks.append({"task": txt, "done": False, "created": datetime.datetime.now().isoformat()})
            cfg.todo_file.write_text(json.dumps(tasks, indent=2))
            log_success(f"Added task: {txt}")
    else:
        idx = int(choice.split("\t")[0])
        tasks[idx]["done"] = not tasks[idx]["done"]
        cfg.todo_file.write_text(json.dumps(tasks, indent=2))
        st = "completed" if tasks[idx]["done"] else "uncompleted"
        log_success(f"Task marked as {st}.")


DEV_QUOTES = [
    ("Talk is cheap. Show me the code.", "Linus Torvalds"),
    ("Simplicity is prerequisite for reliability.", "Edsger W. Dijkstra"),
    ("Programs must be written for people to read, and only incidentally for machines to execute.", "Harold Abelson"),
    ("There are only two hard things in Computer Science: cache invalidation and naming things.", "Phil Karlton"),
    ("First, solve the problem. Then, write the code.", "John Johnson"),
    ("Unix is simple. It just takes a genius to understand its simplicity.", "Dennis Ritchie"),
    ("Make each program do one thing well. To do a new job, build afresh rather than complicate old programs.", "Doug McIlroy"),
    ("Write programs that do one thing and do it well. Write programs to work together.", "Ken Thompson"),
    ("Premature optimization is the root of all evil.", "Donald Knuth"),
    ("Any fool can write code that a computer can understand. Good programmers write code that humans can understand.", "Martin Fowler"),
    ("The most dangerous phrase in the language is, 'We've always done it this way.'", "Grace Hopper"),
    ("Deleted code is debugged code.", "Jeff Sickel"),
    ("Controlling complexity is the essence of computer programming.", "Brian Kernighan"),
    ("It's not a bug – it's an undocumented feature.", "Anonymous"),
    ("Before software can be reusable it first has to be usable.", "Ralph Johnson"),
    ("The function of good software is to make the complex appear to be simple.", "Grady Booch"),
    ("Complexity is the enemy of security and reliability.", "Bruce Schneier"),
    ("Code is like humor. When you have to explain it, it’s bad.", "Cory House"),
    ("Don't comment bad code — rewrite it.", "Brian W. Kernighan"),
    ("Perfection is achieved, not when there is nothing more to add, but when there is nothing left to take away.", "Antoine de Saint-Exupéry"),
    ("The quieter you become, the more you are able to hear.", "Kali Linux / Rumi"),
    ("Hackers break things to see how they work. Builders create things so they never break.", "Anonymous"),
    ("Automation is good, so long as you know exactly where to put the machine.", "Eliyahu Goldratt"),
]


def builtin_quote(extra_args: Optional[List[str]] = None):
    import random
    text, author = random.choice(DEV_QUOTES)
    print()
    print(box_header("DEVELOPER WISDOM & UNIX ZEN"))
    print(f"\n  {Style.ITALIC}{Style.WHITE}\"{text}\"{Style.RESET}\n")
    print(f"  {Style.CYAN}{'— ' + author:>58}{Style.RESET}\n")
    print(box_footer())


def builtin_colors(extra_args: Optional[List[str]] = None):
    print(box_header("TERMINAL COLOR PALETTE & GLYPH CAPABILITY"))

    print(f" {Style.BOLD}Standard & High-Intensity ANSI Colors (0-15):{Style.RESET}")
    for row in [range(0, 8), range(8, 16)]:
        row_blocks = []
        for c in row:
            fg = "\033[30m" if c in (7, 10, 11, 14, 15) else "\033[37m"
            row_blocks.append(f"\033[48;5;{c}m{fg} {c:>2} \033[0m")
        print("  " + " ".join(row_blocks))

    print(f"\n {Style.BOLD}256-Color Palette Grid (6x6x6 Cube):{Style.RESET}")
    for r in range(6):
        line = ""
        for g in range(6):
            for b in range(6):
                idx = 16 + (r * 36) + (g * 6) + b
                line += f"\033[48;5;{idx}m  \033[0m"
            line += " "
        print("  " + line)

    print(f"\n {Style.BOLD}Grayscale Gradient Ramp (232-255):{Style.RESET}")
    gray_line = "".join([f"\033[48;5;{c}m \033[0m" for c in range(232, 256)])
    print("  " + gray_line * 2)

    print(f"\n {Style.BOLD}24-bit TrueColor RGB Spectrum (Direct 24-bit Canvas):{Style.RESET}")
    rainbow = ""
    for i in range(54):
        h = (i / 54.0) * 6
        x = int(255 * (1 - abs(h % 2 - 1)))
        if h < 1: r, g, b = 255, x, 0
        elif h < 2: r, g, b = x, 255, 0
        elif h < 3: r, g, b = 0, 255, x
        elif h < 4: r, g, b = 0, x, 255
        elif h < 5: r, g, b = x, 0, 255
        else: r, g, b = 255, 0, x
        rainbow += f"\033[48;2;{r};{g};{b}m \033[0m"
    print("  " + rainbow)

    print(f"\n {Style.BOLD}Font Glyph & Box-Drawing Render Test:{Style.RESET}")
    print(f"  • Box curves:    ╭───┬───╮  ┌───┬───┐  ╔═══╦═══╗")
    print(f"  • Box joints:    ├───┼───┤  ├───┼───┤  ╠═══╬═══╣")
    print(f"  • Box corners:   ╰───┴───╯  └───┴───┘  ╚═══╩═══╝")
    print(f"  • Block shaders: █ ▓ ▒ ░  and circles: ● ◕ ◐ ◔ ○")
    print(f"  • Symbols:       ⚡ ✔ ✖ ★ ◈ ▲ ▼ ➜ λ ❄ ✿")

    print(box_footer())
