"""Interactive action selection and preview."""

from typing import List
import os
import shutil
import subprocess
import sys

from .ai import get_nvidia_vram
from .catalog import CATEGORY_TAGS, REVERSE_COMMAND_ALIASES
from .config import CommandSpec, CoreXConfig
from .fzf import run_fzf
from .platform_utils import self_command
from .settings import ACTION_SHELL
from .state import load_user_state
from .style import Style, get_tag_color, log_error

# ---------------------------------------------------------------------------
# DYNAMIC PREVIEW ENGINE (Internal Callback for FZF)
# ---------------------------------------------------------------------------
def render_preview(cmd_id: str, cfg: CoreXConfig):
    spec = cfg.commands.get(cmd_id)
    if not spec:
        return

    from .workspace import Workspace, echo_note
    view = Workspace(cfg, False)
    width = max(12, int(os.environ.get("FZF_PREVIEW_COLUMNS", 40)) - 4)
    for line, tone in view.inspector(cmd_id, width):
        print(f"  {tone}{line}{Style.RESET}")
    if spec.unavailable:
        return

    if spec.id == "comfy-boot":
        print(f"  {Style.BOLD}Target Root:{Style.RESET}  {cfg.comfyui_path} (venv: {cfg.comfyui_venv})")
        tot, free = get_nvidia_vram()
        if free is not None:
            flag = "--highvram" if free >= cfg.vram_high_threshold_mb else ("--lowvram" if free < cfg.vram_low_threshold_mb else "--normalvram")
            print(f"  {Style.BOLD}Calculated:{Style.RESET}   {Style.GREEN}{flag}{Style.RESET} ({free} MiB free VRAM / {tot} MiB total)")

    pcmd = spec.preview_cmd.strip() if spec.preview_cmd else ""
    if pcmd:
        if not pcmd.startswith("cx __preview") and not echo_note(pcmd):
            print(f"\n  {Style.BOLD}Live output{Style.RESET}")
            try:
                res = subprocess.run(
                    pcmd, shell=True, executable=ACTION_SHELL, timeout=2.5,
                    capture_output=True, text=True,
                )
                out_lines = [l for l in res.stdout.splitlines() if l.strip()]
                if out_lines:
                    for l in out_lines[:10]:
                        print(f"  {l}")
                    if len(out_lines) > 10:
                        print(f"   {Style.GRAY}... ({len(out_lines) - 10} more lines){Style.RESET}")
                elif res.stderr:
                    print(f"   {Style.GRAY}{res.stderr.strip()}{Style.RESET}")
            except subprocess.TimeoutExpired:
                print(f"   {Style.GRAY}[Telemetry probe timed out]{Style.RESET}")
            except Exception as e:
                print(f"   {Style.GRAY}[Telemetry error: {e}]{Style.RESET}")


# ---------------------------------------------------------------------------
# UNIFIED COCKPIT NAVIGATION & ITEM FORMATTING
# ---------------------------------------------------------------------------
def format_cockpit_items(cfg: CoreXConfig) -> List[str]:
    """Formats 150+ catalog items with clean columns, colors, and minimal badges."""
    state = load_user_state()
    pinned_set = set(state.get("pinned", []))
    freq_map = state.get("frequency", {})

    def sort_key(c: CommandSpec):
        is_pin = c.id in pinned_set
        usage = freq_map.get(c.id, 0)
        return (not is_pin, -usage, c.category, c.id)

    sorted_cmds = sorted(cfg.commands.values(), key=sort_key)
    items = []
    for c in sorted_cmds:
        description = f"{c.description} [unavailable on macOS]" if c.unavailable else c.description
        tag = CATEGORY_TAGS.get(c.category, "@misc")
        t_color = get_tag_color(tag)
        has_missing = any(not shutil.which(d) for d in c.deps)
        is_pinned = c.id in pinned_set

        if c.unavailable:
            badge = f"{Style.GRAY}—{Style.RESET} "
        elif has_missing:
            badge = f"{Style.RED}▲{Style.RESET} "
        elif is_pinned:
            badge = f"{Style.YELLOW}★{Style.RESET} "
        elif c.requires_sudo:
            badge = f"{Style.YELLOW}⚡{Style.RESET} "
        else:
            badge = f"{Style.DARK_GRAY}•{Style.RESET} "

        # Real option display: command name + alias
        aliases = REVERSE_COMMAND_ALIASES.get(c.id, [])
        primary_alias = aliases[0] if aliases else ""
        alias_disp = f" {Style.GRAY}({primary_alias}){Style.RESET}" if primary_alias else ""
        raw_name = f"{c.id} ({primary_alias})" if primary_alias else c.id
        pad_len = max(1, 23 - len(raw_name))
        cmd_col = f"{Style.BOLD}{Style.WHITE}{c.id}{Style.RESET}{alias_disp}{' ' * pad_len}"

        pin_tag = f" {Style.YELLOW}@pinned @favorites{Style.RESET}" if is_pinned else ""

        # Delimiter: tab
        # 1: id (hidden from display via --with-nth, used by {1} actions & preview)
        # 2: status badge (★, ▲, ⚡, •)
        # 3: command id with alias (real option primary match target)
        # 4: category tag (e.g. @audio, @sys)
        # 5: subtle vertical separator
        # 6: description (+ @pinned @favorites virtual tag if pinned)
        items.append(
            f"{c.id}\t{badge}\t{cmd_col}\t{t_color}{tag:<8}{Style.RESET}\t{Style.DARK_GRAY}│{Style.RESET}\t{Style.GRAY}{description}{Style.RESET}{pin_tag}"
        )
    return items


def run_interactive_cockpit(cfg: CoreXConfig, dry_run: bool = False):
    """
    Unified, lightning-fast cockpit with @category fuzzy filtering,
    in-app command builder (Ctrl+N), and favorites/pinning (Tab).
    """
    from .runner import execute_command

    if not sys.stdin.isatty():
        log_error("A terminal is required for the interactive launcher. Use cx --list to browse actions.")
        sys.exit(1)
    if sys.stdout.isatty() and os.getenv("TERM") not in (None, "dumb") and os.getenv("COREX_UI") != "fzf":
        from .workspace import Workspace
        workspace = Workspace(cfg, dry_run)
        chosen = workspace.run()
        if chosen:
            execute_command(chosen, workspace.cfg, dry_run=dry_run)
        return

    self_exe = self_command(cfg.source_path)
    items = format_cockpit_items(cfg)

    preview_call = f"{self_exe} __preview {{1}}"

    extra = [
        "--delimiter=\t",
        "--with-nth=2,3,4,5,6",
        "--exact",
        "--no-hscroll",
        "--scheme=history",
        "--tiebreak=begin",
        "--border=rounded",
        "--border-label= CoreX ",
        "--border-label-pos=3",
        "--preview-window=right:30%:border-rounded:wrap",
        "--preview-label= ACTION DETAILS [? to close] ",
        "--preview-label-pos=3",
        "--header= Filter: @pinned  @ai  @audio  @gpu  @sys  @net  @dev  @daily  @docker  @code ",
        "--header-label= CATEGORIES ",
        "--header-label-pos=3",
        "--footer= [Enter] Run  │  [Tab] Pin  │  [?] Details  │  [^N] Builder  │  [^Y] Copy  │  [^D] Dry-Run  │  [^E] Edit  │  [ESC] Quit ",
        "--footer-label= KEYBINDINGS ",
        "--footer-label-pos=3",
        "--prompt=  ◈ cx ❯ ",
        "--pointer=▶ ",
        "--marker=◈ ",
        "--scrollbar=│",
        "--info=inline-right",
        f"--bind=tab:execute({self_exe} __toggle_pin {{1}})+reload({self_exe} __fzf_items)",
        f"--bind=ctrl-n:execute({self_exe} builder)+reload({self_exe} __fzf_items)",
        f"--bind=ctrl-r:reload({self_exe} __fzf_items)",
        f"--bind=ctrl-y:execute-silent({self_exe} __copy_cmd {{1}})",
        f"--bind=ctrl-d:execute({self_exe} --dry-run {{1}}; echo; read -n 1 -s -r -p 'Press any key to return...'; echo)",
        f"--bind=ctrl-e:execute({self_exe} __edit_run {{1}})",
        "--bind=?:toggle-preview",
    ]

    sel = run_fzf(items, prompt="  ◈ cx ❯ ", preview_cmd=preview_call, preview_window="right:30%:border-rounded:wrap", extra_args=extra, classic=True)
    if not sel:
        return

    chosen_cmd_id = sel[0].split("\t")[0].strip()
    execute_command(chosen_cmd_id, cfg, dry_run=dry_run)
