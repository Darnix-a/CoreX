"""Action execution, confirmations and shell dispatch."""

from typing import List
from typing import Optional
import os
import shlex
import shutil
import subprocess
import sys

from . import settings
from .background import detach_background
from .catalog import CATEGORY_TAGS, COMMAND_ALIASES
from .config import CoreXConfig
from .dispatch import dispatch_builtin
from .kiro import run_kiro_script
from .platform_utils import get_install_hint, self_command
from .settings import ACTION_SHELL
from .state import record_action_usage
from .style import Style, get_tag_color, log_error, log_info, log_warn

# ---------------------------------------------------------------------------
# COMMAND DISPATCHER & SUBSHELL EXECUTION
# ---------------------------------------------------------------------------
def execute_command(
    cmd_id: str,
    cfg: CoreXConfig,
    dry_run: bool = False,
    bg_run: bool = False,
    extra_args: Optional[List[str]] = None,
):
    actual_id = COMMAND_ALIASES.get(cmd_id, cmd_id)
    if actual_id in cfg.disabled_actions:
        log_error(f"Action '{actual_id}' is disabled in your configuration.")
        sys.exit(1)
    spec = cfg.commands.get(actual_id)

    if not spec:
        import difflib
        candidates = list(cfg.commands.keys()) + list(COMMAND_ALIASES.keys())
        matches = difflib.get_close_matches(cmd_id, candidates, n=4, cutoff=0.45)
        sub_matches = [c for c in candidates if cmd_id in c and c not in matches]
        all_matches = (matches + sub_matches)[:4]

        log_error(f"Unknown action '{cmd_id}'.")
        if all_matches:
            print(f"\n {Style.BOLD}{Style.YELLOW}💡 Did you mean one of these?{Style.RESET}")
            for m in all_matches:
                resolved = COMMAND_ALIASES.get(m, m)
                mspec = cfg.commands.get(resolved)
                desc = mspec.description if mspec else ""
                tag = CATEGORY_TAGS.get(mspec.category, "@misc") if mspec else "@custom"
                t_col = get_tag_color(tag)
                alias_note = f" {Style.DIM}(alias for {resolved}){Style.RESET}" if m != resolved else ""
                print(f"    • {Style.BOLD}{Style.CYAN}cx {m}{Style.RESET}{alias_note}  {t_col}{tag:<8}{Style.RESET}  {Style.GRAY}{desc}{Style.RESET}")
            print()
        else:
            print(f"   {Style.DIM}Run 'cx --list' or 'cx find <query>' to browse available actions.{Style.RESET}\n")
        sys.exit(1)

    if spec.unavailable:
        log_warn(f"Action '{actual_id}' is unavailable on macOS. {spec.unavailable}")
        if not dry_run:
            sys.exit(1)
        return

    if not dry_run:
        record_action_usage(actual_id)

    # Dependency check
    missing_deps = [dep for dep in spec.deps if not shutil.which(dep)]
    for dep in missing_deps:
        log_warn(f"Required binary '{dep}' is missing. ({get_install_hint(dep)})")
    if settings.IS_MACOS and missing_deps and not dry_run:
        sys.exit(1)

    # Confirmation check
    if spec.confirm and not dry_run:
        print(f"{Style.YELLOW}{Style.BOLD}⚠️  Action '{actual_id}' requires confirmation. Proceed? [y/N]:{Style.RESET} ", end="", flush=True)
        try:
            ans = input().strip().lower()
            if ans not in ["y", "yes"]:
                log_info("Operation canceled.")
                return
        except (KeyboardInterrupt, EOFError):
            print()
            return

    # Configured Kiro actions reuse confirmation, aliases and background management.
    if spec.command.split(None, 2)[:2] == ["cx", "kiro"]:
        try:
            args = shlex.split(spec.command)[2:] + (extra_args or [])
        except ValueError as error:
            print(f"cx {actual_id}: {error}", file=sys.stderr)
            sys.exit(2)
        if spec.requires_sudo and os.geteuid() != 0:
            print(f"cx {actual_id}: launch CoreX with the intended user for a Kiro action",
                  file=sys.stderr)
            sys.exit(1)
        sys.exit(run_kiro_script(args, cfg, command=actual_id,
                                 background=bg_run, dry_run=dry_run))

    # Check built-in dispatch
    if spec.command.startswith("cx __builtin "):
        builtin_name, *default_args = shlex.split(spec.command.removeprefix("cx __builtin "))
        args = default_args + (extra_args or [])
        if actual_id == "builder" and cmd_id in ("new", "add", "create", "edit", "modify", "delete", "remove", "rm", "test", "validate", "check"):
            args = [cmd_id] + args
        if bg_run:
            # Wrap built-in in detached subshell
            forwarding = shlex.join(["__builtin", builtin_name, *args])
            detach_background(actual_id, f"{self_command(cfg.source_path)} {forwarding}", dry_run=dry_run)
            return
        result = dispatch_builtin(builtin_name, cfg, dry_run=dry_run, extra_args=args)
        if result:
            sys.exit(result)
        return

    # Shell execution
    final_cmd = spec.command
    if extra_args:
        final_cmd = f"{final_cmd} {shlex.join(extra_args)}"

    if spec.requires_sudo and os.geteuid() != 0 and not final_cmd.strip().startswith("sudo"):
        final_cmd = f"sudo {final_cmd}"

    if bg_run:
        detach_background(actual_id, final_cmd, dry_run=dry_run)
        return

    if dry_run:
        print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} {Style.BOLD}{final_cmd}{Style.RESET}")
        return

    try:
        ret = subprocess.run(final_cmd, shell=True, executable=ACTION_SHELL)
        sys.exit(ret.returncode)
    except KeyboardInterrupt:
        sys.exit(130)
