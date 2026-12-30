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

    tag = CATEGORY_TAGS.get(spec.category, "@action")
    t_color = get_tag_color(tag)
    preview_cols = int(os.environ.get("FZF_PREVIEW_COLUMNS", 40))
    div_len = max(16, min(preview_cols - 4, 48))
    div = f"  {Style.DARK_GRAY}" + "─" * div_len + f"{Style.RESET}"

    print(f"\n  {t_color}⚡ {Style.BOLD}{Style.WHITE}{spec.id}{Style.RESET}")
    print(f"  {Style.GRAY}{spec.description}{Style.RESET}")
    print(f"  {Style.DARK_GRAY}• Press [?] to close details{Style.RESET}\n")
    print(div)

    # Metadata & User State
    state = load_user_state()
    is_pinned = spec.id in set(state.get("pinned", []))
    usage_count = state.get("frequency", {}).get(spec.id, 0)
    pin_badge = f"{Style.YELLOW}★ Pinned to Favorites{Style.RESET}" if is_pinned else f"{Style.DARK_GRAY}• Unpinned [Tab]{Style.RESET}"
    freq_str = f"{Style.CYAN}{usage_count} run{'s' if usage_count != 1 else ''}{Style.RESET}"
    print(f"  {Style.BOLD}Status:{Style.RESET}       {pin_badge}  {Style.DARK_GRAY}•{Style.RESET}  {freq_str}")
    print(f"  {Style.BOLD}Category:{Style.RESET}     {t_color}{tag}{Style.RESET} {Style.DARK_GRAY}•{Style.RESET} {Style.GRAY}{spec.category}{Style.RESET}")

    if spec.unavailable:
        print(f"  {Style.YELLOW}Unavailable on macOS{Style.RESET}")
        print(f"  {spec.unavailable}")
        return

    if spec.requires_sudo:
        priv_badge = f"{Style.YELLOW}⚡ ROOT (Sudo Required){Style.RESET}"
    else:
        priv_badge = f"{Style.GREEN}🛡️  USER (Safe){Style.RESET}"

    if spec.confirm:
        conf_badge = f"{Style.YELLOW}⚠️  Confirmation Prompt{Style.RESET}"
    else:
        conf_badge = f"{Style.GRAY}⚡ Instant Execution{Style.RESET}"

    print(f"  {Style.BOLD}Privilege:{Style.RESET}    {priv_badge}  {Style.DARK_GRAY}•{Style.RESET}  {conf_badge}")

    # Dependency check
    if spec.deps:
        dep_statuses = []
        for d in spec.deps:
            if shutil.which(d):
                dep_statuses.append(f"{Style.GREEN}✔ {d}{Style.RESET}")
            else:
                dep_statuses.append(f"{Style.RED}▲ {d} missing{Style.RESET}")
        print(f"  {Style.BOLD}Dependencies:{Style.RESET} {' '.join(dep_statuses)}")
    else:
        print(f"  {Style.BOLD}Dependencies:{Style.RESET} {Style.GRAY}✔ Native shell / none{Style.RESET}")

    if spec.id == "comfy-boot":
        print(f"  {Style.BOLD}Target Root:{Style.RESET}  {cfg.comfyui_path} (venv: {cfg.comfyui_venv})")
        tot, free = get_nvidia_vram()
        if free is not None:
            flag = "--highvram" if free >= cfg.vram_high_threshold_mb else ("--lowvram" if free < cfg.vram_low_threshold_mb else "--normalvram")
            print(f"  {Style.BOLD}Calculated:{Style.RESET}   {Style.GREEN}{flag}{Style.RESET} ({free} MiB free VRAM / {tot} MiB total)")

    print(f"\n{div}")
    print(f"  {Style.BOLD}{Style.CYAN}SHELL COMMAND{Style.RESET}")
    cmd_lines = spec.command.strip().splitlines()
    for line in cmd_lines[:8]:
        print(f"   {Style.DARK_GRAY}❯{Style.RESET} {Style.WHITE}{line}{Style.RESET}")
    if len(cmd_lines) > 8:
        print(f"   {Style.GRAY}... ({len(cmd_lines) - 8} more lines){Style.RESET}")

    pcmd = spec.preview_cmd.strip() if spec.preview_cmd else ""
    if pcmd:
        # If preview_cmd is just an echo string, treat it as a clean Usage / Note
        if (pcmd.startswith("echo '") and pcmd.endswith("'")) or (pcmd.startswith('echo "') and pcmd.endswith('"')):
            echo_msg = pcmd[6:-1].strip()
            if echo_msg and echo_msg.lower() != spec.description.lower():
                print(f"\n{div}")
                print(f"  {Style.BOLD}USAGE & NOTES{Style.RESET}")
                print(f"  {Style.GRAY}{echo_msg}{Style.RESET}")
        elif not pcmd.startswith("cx __preview"):
            print(f"\n{div}")
            print(f"  {Style.BOLD}{Style.PURPLE}LIVE SYSTEM TELEMETRY{Style.RESET}")
            try:
                res = subprocess.run(
                    pcmd, shell=True, executable=ACTION_SHELL, timeout=2.5,
                    capture_output=True, text=True,
                )
                out_lines = [l for l in res.stdout.splitlines() if l.strip()]
                if out_lines:
                    for l in out_lines[:10]:
                        print(f"   {Style.DARK_GRAY}│{Style.RESET} {l}")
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

    sel = run_fzf(items, prompt="  ◈ cx ❯ ", preview_cmd=preview_call, preview_window="right:30%:border-rounded:wrap", extra_args=extra)
    if not sel:
        return

    chosen_cmd_id = sel[0].split("\t")[0].strip()
    execute_command(chosen_cmd_id, cfg, dry_run=dry_run)
