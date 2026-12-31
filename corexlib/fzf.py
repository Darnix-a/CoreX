"""Reusable fzf interaction."""

from typing import List
from typing import Optional
import shutil
import subprocess
import sys

from .platform_utils import get_install_hint
from .settings import ACTION_SHELL
from .style import get_fzf_theme_colors, log_error

# ---------------------------------------------------------------------------
# FZF Helper
# ---------------------------------------------------------------------------
def menu_args(prompt: str):
    cols, rows = shutil.get_terminal_size()
    title = prompt.strip(" >❯◈")
    margin = "1,2" if cols >= 88 and rows >= 20 else "0,1"
    return [
        "fzf", "--ansi", "--layout=reverse", "--border=none", "--no-separator",
        "--info=inline-right", "--pointer=›", "--marker=+", "--header-first",
        f"--margin={margin}", f"--prompt={title}  ›  ",
        f"--color={get_fzf_theme_colors()}",
    ]


def preview_layout(percent=40):
    return f"right:{percent}%:border-none:wrap:<96(down:42%:border-top:wrap)"


def run_fzf(
    items: List[str],
    prompt: str = "cx > ",
    preview_cmd: Optional[str] = None,
    multi: bool = False,
    header: Optional[str] = None,
    preview_window: Optional[str] = None,
    extra_args: Optional[List[str]] = None,
    classic: bool = False,
) -> List[str]:
    if not shutil.which("fzf"):
        log_error(f"'fzf' is required for interactive navigation. Run: {get_install_hint('fzf')}")
        return []

    if not sys.stdin.isatty():
        if extra_args and any(arg.startswith("--expect") for arg in extra_args):
            return ["", items[0]] if items else []
        return [items[0]] if items else []

    fzf_args = menu_args(prompt) + [f"--with-shell={ACTION_SHELL} -c"]
    if classic:
        fzf_args = ["fzf", "--ansi", f"--with-shell={ACTION_SHELL} -c", f"--prompt={prompt}",
                    "--height=85%", "--layout=reverse", "--border=rounded", "--scrollbar=│",
                    "--info=inline-right", f"--color={get_fzf_theme_colors()}"]
    if preview_window is None:
        preview_window = preview_layout()

    if multi:
        fzf_args.append("--multi")
    if header and not any(isinstance(a, str) and a.startswith("--header") for a in (extra_args or [])):
        fzf_args.extend(["--header", header])
    if preview_cmd:
        fzf_args.extend(["--preview", preview_cmd])
        if not any(isinstance(a, str) and a.startswith("--preview-window") for a in (extra_args or [])):
            fzf_args.append(f"--preview-window={preview_window}")
    if extra_args:
        fzf_args.extend(extra_args)

    try:
        proc = subprocess.Popen(
            fzf_args,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=None,
            text=True,
        )
        stdout, _ = proc.communicate(input="\n".join(items))
        if proc.returncode != 0:
            return []

        has_expect = extra_args and any(isinstance(a, str) and "--expect" in a for a in extra_args)
        if has_expect:
            lines = stdout.splitlines()
            if not lines:
                return []
            # In --expect mode: line 0 is key (empty string for Enter), lines 1+ are selected items
            key = lines[0].strip()
            items_selected = [l.strip() for l in lines[1:] if l.strip()]
            if not items_selected:
                return []
            return [key] + items_selected

        return [line.strip() for line in stdout.strip().split("\n") if line.strip()]
    except KeyboardInterrupt:
        return []
