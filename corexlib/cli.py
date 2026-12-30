"""Command-line argument parsing and routing."""

from pathlib import Path
from typing import List
from typing import Optional
from typing import Tuple
import os
import signal
import subprocess
import sys

from .catalog import CATEGORY_TAGS, COMMAND_ALIASES
from .config import get_default_editor, load_config
from .settings import ACTION_SHELL, SOURCE_DIR, VERSION
from .state import load_user_state, set_pin_action, toggle_pin_action
from .style import Style, get_tag_color, log_error, log_info, log_success, log_warn, print_banner

class ParsedArgs:
    __slots__ = ("command", "args", "help", "version", "dry_run", "bg", "yes", "list", "no_color", "no_cache", "config", "select", "select_raw")

    def __init__(self):
        self.command: Optional[str] = None
        self.args: List[str] = []
        self.help: bool = False
        self.version: bool = False
        self.dry_run: bool = False
        self.bg: bool = False
        self.yes: bool = False
        self.list: bool = False
        self.no_color: bool = False
        self.no_cache: bool = False
        self.config: Optional[Path] = None


def parse_cli_args(argv: List[str]) -> Tuple[ParsedArgs, List[str]]:
    parsed = ParsedArgs()
    unknown: List[str] = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if parsed.command in ("kiro", "__kiro_run") or (
            parsed.command == "bg" and parsed.args and parsed.args[0] == "run"
        ):
            parsed.args.extend(argv[i:])
            break
        if arg == "--" and parsed.command is not None:
            parsed.args.extend(argv[i + 1:])
            break
        if arg in ("-h", "--help"):
            if parsed.command is not None:
                parsed.args.append(arg)
            else:
                parsed.help = True
        elif arg in ("-v", "--version"):
            parsed.version = True
        elif arg == "--dry-run":
            parsed.dry_run = True
        elif arg == "--bg":
            parsed.bg = True
        elif arg in ("-y", "--yes"):
            parsed.yes = True
        elif arg in ("--no-cache", "--reload"):
            parsed.no_cache = True
        elif arg == "--list":
            if parsed.command is not None:
                parsed.args.append("--list")
            else:
                parsed.list = True
        elif arg == "--no-color":
            parsed.no_color = True
        elif arg in ("--pinned", "--favorites", "--fav"):
            parsed.command = "pinned"
        elif arg == "--config":
            if i + 1 < len(argv):
                parsed.config = Path(argv[i + 1])
                i += 1
        elif not arg.startswith("-"):
            if parsed.command is None:
                parsed.command = arg
            else:
                parsed.args.append(arg)
        elif parsed.command:
            parsed.args.append(arg)
        else:
            unknown.append(arg)
        i += 1
    return parsed, unknown


# ---------------------------------------------------------------------------
# CLI ENTRYPOINT
# ---------------------------------------------------------------------------
def main():
    signal.signal(signal.SIGINT, lambda sig, frame: sys.exit(130))
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)

    parsed, unknown = parse_cli_args(sys.argv[1:])

    if parsed.help and parsed.command:
        parsed.args.append("--help")
        parsed.help = False

    if parsed.version:
        print(f"CoreX (cx) v{VERSION} - 150+ Action Workstation Engine")
        sys.exit(0)

    if os.access(SOURCE_DIR / "cx", os.X_OK):
        os.environ["PATH"] = f"{SOURCE_DIR}{os.pathsep}{os.environ.get('PATH', '')}"
    cfg = load_config(parsed.config, ignore_cache=parsed.no_cache)

    if parsed.list:
        for cid, spec in sorted(cfg.commands.items()):
            tag = CATEGORY_TAGS.get(spec.category, "@misc")
            note = f" [unavailable on macOS: {spec.unavailable}]" if spec.unavailable else ""
            print(f"{cid}\t{tag}\t{spec.category}\t{spec.description}{note}")
        sys.exit(0)

    if parsed.command == "kiro":
        from .kiro import run_kiro_script
        sys.exit(run_kiro_script(parsed.args, cfg, background=parsed.bg, dry_run=parsed.dry_run))
    if parsed.command == "__kiro_run" and parsed.args:
        from .kiro import run_kiro_script
        sys.exit(run_kiro_script(parsed.args[1:], cfg, command=parsed.args[0]))
    if parsed.command == "bg" and parsed.args[:1] == ["run"]:
        from .kiro import run_kiro_script
        sys.exit(run_kiro_script(parsed.args[1:], cfg, background=True, dry_run=parsed.dry_run))

    # Internal helper: return formatted lines for FZF reload
    if parsed.command == "__fzf_items":
        from .launcher import format_cockpit_items
        print("\n".join(format_cockpit_items(cfg)))
        sys.exit(0)

    # Internal helper: direct dispatch for cx __builtin <name>
    if parsed.command == "__builtin":
        from .dispatch import dispatch_builtin
        if parsed.args:
            b_name = parsed.args[0]
            b_args = parsed.args[1:] + unknown
        elif unknown:
            b_name = unknown[0]
            b_args = unknown[1:]
        else:
            b_name = ""
            b_args = []
        sys.exit(dispatch_builtin(b_name, cfg, dry_run=parsed.dry_run, extra_args=b_args) or 0)

    action_id = COMMAND_ALIASES.get(parsed.command, parsed.command)
    disabled_id = parsed.command if parsed.command in cfg.disabled_actions else action_id
    if disabled_id in cfg.disabled_actions:
        log_error(f"Action '{disabled_id}' is disabled in your configuration.")
        sys.exit(1)
    if parsed.bg and action_id in cfg.commands:
        from .runner import execute_command
        execute_command(parsed.command, cfg, dry_run=parsed.dry_run, bg_run=True,
                        extra_args=parsed.args + unknown + (["-y"] if parsed.yes else []))
        return

    # Direct built-in shortcuts for now-playing / song / np
    if parsed.command in ("now-playing", "song", "np"):
        from .media import builtin_now_playing
        if parsed.dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx now-playing")
        else:
            builtin_now_playing(extra_args=parsed.args + unknown)
        sys.exit(0)

    # Direct built-in shortcuts for speedtest / speed-check
    if parsed.command in ("speedtest", "speed-check"):
        from .network import builtin_speedtest
        if parsed.dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx speedtest")
        else:
            builtin_speedtest(extra_args=parsed.args + unknown)
        sys.exit(0)

    # Direct built-in shortcuts for sys-update / update
    if parsed.command in ("sys-update", "update"):
        from .system import builtin_sys_update
        b_args = (parsed.args or []) + unknown
        if parsed.dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx sys-update {' '.join(b_args)}".strip())
        else:
            if parsed.yes:
                b_args.append("-y")
            sys.exit(builtin_sys_update(cfg, extra_args=b_args) or 0)
        sys.exit(0)

    # Direct built-in shortcuts for fun workstation utilities
    if parsed.command in ("fetch", "corex-fetch"):
        from .system import builtin_fetch
        if parsed.dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx fetch")
        else:
            builtin_fetch(extra_args=parsed.args + unknown)
        sys.exit(0)

    if parsed.command in ("type-test", "typing", "type"):
        from .toys import builtin_type_test
        if parsed.dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx type-test")
        else:
            builtin_type_test()
        sys.exit(0)

    if parsed.command == "snake":
        from .toys import builtin_snake
        if parsed.dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx snake")
        else:
            builtin_snake()
        sys.exit(0)

    if parsed.command in ("quote", "zen"):
        from .daily import builtin_quote
        if parsed.dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx quote")
        else:
            builtin_quote(extra_args=(parsed.args or []) + unknown)
        sys.exit(0)

    if parsed.command == "clock":
        from .toys import builtin_clock
        if parsed.dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx clock")
        else:
            builtin_clock()
        sys.exit(0)

    if parsed.command in ("matrix", "cmatrix"):
        from .toys import builtin_matrix
        if parsed.dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx matrix")
        else:
            builtin_matrix(extra_args=(parsed.args or []) + unknown)
        sys.exit(0)

    if parsed.command in ("bonsai", "tree"):
        from .toys import builtin_bonsai
        if parsed.dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx bonsai")
        else:
            builtin_bonsai(extra_args=(parsed.args or []) + unknown)
        sys.exit(0)

    if parsed.command in ("share", "upload", "paste"):
        from .network import builtin_share
        if parsed.dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx share")
        else:
            combined_args = (parsed.args or []) + unknown
            target = combined_args[0] if combined_args else None
            extra = combined_args[1:] if len(combined_args) > 1 else []
            builtin_share(target=target, extra_args=extra)
        sys.exit(0)

    if parsed.command in ("disks", "disk", "df"):
        from .system import builtin_disks
        if parsed.dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx disks")
        else:
            builtin_disks(extra_args=(parsed.args or []) + unknown)
        sys.exit(0)

    if parsed.command in ("audio-test", "sound-test"):
        from .media import builtin_audio_test
        if parsed.dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx audio-test")
        else:
            builtin_audio_test(extra_args=(parsed.args or []) + unknown)
        sys.exit(0)

    if parsed.command in ("sensors", "thermals"):
        from .system import builtin_sensors
        if parsed.dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx sensors")
        else:
            builtin_sensors(extra_args=(parsed.args or []) + unknown)
        sys.exit(0)

    if parsed.command in ("colors", "palette", "colortest"):
        from .daily import builtin_colors
        if parsed.dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx colors")
        else:
            builtin_colors(extra_args=(parsed.args or []) + unknown)
        sys.exit(0)

    if parsed.command in ("wifi", "wlan", "wifi-manager", "wifi-scan"):
        from .network import builtin_wifi
        if parsed.dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx wifi")
        else:
            sys.exit(builtin_wifi(extra_args=(parsed.args or []) + unknown) or 0)
        sys.exit(0)

    if parsed.command in ("proc", "process", "procs", "ps-inspect"):
        from .processes import builtin_proc
        if parsed.dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx proc")
        else:
            builtin_proc(extra_args=(parsed.args or []) + unknown)
        sys.exit(0)

    if parsed.command in ("media-info", "mediainfo", "media", "ffprobe-info"):
        from .media import builtin_media_info
        if parsed.dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx media-info")
        else:
            combined = (parsed.args or []) + unknown
            tgt = combined[0] if combined and not combined[0].startswith("-") else None
            ext = combined[1:] if tgt and len(combined) > 1 else combined
            builtin_media_info(target_file=tgt, extra_args=ext)
        sys.exit(0)

    if parsed.command == "__preview_bg":
        from .background import render_bg_preview
        sys.exit(render_bg_preview(parsed.args[0]) if parsed.args else 2)

    # Internal preview callback for Wi-Fi manager
    if parsed.command == "__preview_wifi":
        from .network import render_wifi_preview
        ssid = (parsed.args[0] if len(parsed.args) > 0 else "")
        bssid = (parsed.args[1] if len(parsed.args) > 1 else "")
        render_wifi_preview(ssid, bssid)
        sys.exit(0)

    # Internal preview callback for Process inspector
    if parsed.command == "__preview_proc":
        from .processes import render_proc_preview
        pid_target = (parsed.args[0] if parsed.args else "") or (unknown[0] if unknown else "")
        render_proc_preview(pid_target)
        sys.exit(0)

    # Internal helper for Process signal handling
    if parsed.command == "__proc_signal":
        from .processes import handle_proc_signal
        sig = parsed.args[0] if len(parsed.args) > 0 else ""
        p = parsed.args[1] if len(parsed.args) > 1 else ""
        handle_proc_signal(p, sig)
        sys.exit(0)

    # Internal preview callback for fzf
    if parsed.command == "__preview":
        from .launcher import render_preview
        target = (parsed.args[0] if parsed.args else "") or (unknown[0] if unknown else "")
        render_preview(target, cfg)
        sys.exit(0)

    # Internal preview callback for model chooser
    if parsed.command == "__preview_model":
        from .ai import render_model_preview
        target = (parsed.args[0] if parsed.args else "") or (unknown[0] if unknown else "")
        render_model_preview(target, cfg)
        sys.exit(0)

    # Internal preview callback for radio station chooser
    if parsed.command == "__preview_radio":
        from .radio import render_radio_preview
        target = (parsed.args[0] if parsed.args else "") or (unknown[0] if unknown else "")
        render_radio_preview(target, cfg)
        sys.exit(0)

    # Internal preview callback for theme studio
    if parsed.command == "__preview_theme":
        from .appearance import render_theme_preview
        target = (parsed.args[0] if parsed.args else "") or (unknown[0] if unknown else "")
        render_theme_preview(target)
        sys.exit(0)

    # Internal helper: toggle pin for Tab key
    if parsed.command == "__toggle_pin":
        target = (parsed.args[0] if parsed.args else "") or (unknown[0] if unknown else "")
        if target:
            toggle_pin_action(target)
        sys.exit(0)

    # Theme switcher command
    if parsed.command == "theme":
        from .appearance import builtin_theme
        t_args = (parsed.args or []) + unknown
        builtin_theme(cfg, extra_args=t_args)
        sys.exit(0)

    # Favorites management commands
    if parsed.command == "pin":
        target = (parsed.args[0] if parsed.args else "") or (unknown[0] if unknown else "")
        if not target:
            log_error("Usage: cx pin <action>")
            sys.exit(1)
        if target not in cfg.commands:
            log_warn(f"Action '{target}' is not registered in catalog, but added to pinned list.")
        set_pin_action(target, True)
        log_success(f"Pinned '{target}' to favorites.")
        sys.exit(0)

    if parsed.command == "unpin":
        target = (parsed.args[0] if parsed.args else "") or (unknown[0] if unknown else "")
        if not target:
            log_error("Usage: cx unpin <action>")
            sys.exit(1)
        set_pin_action(target, False)
        log_success(f"Unpinned '{target}' from favorites.")
        sys.exit(0)

    if parsed.command in ("pinned", "favorites", "favs"):
        state = load_user_state()
        pinned_list = state.get("pinned", [])
        if not pinned_list:
            print(f"{Style.GRAY}No actions currently pinned to favorites. Use 'cx pin <action>' or press [Tab] in menu.{Style.RESET}")
        else:
            print(f"{Style.BOLD}{Style.YELLOW}★ PINNED FAVORITES ({len(pinned_list)}){Style.RESET}")
            for pid in pinned_list:
                spec = cfg.commands.get(pid)
                desc = spec.description if spec else "Custom action"
                tag = CATEGORY_TAGS.get(spec.category, "@misc") if spec else "@custom"
                t_color = get_tag_color(tag)
                print(f"  {Style.YELLOW}★{Style.RESET} {Style.BOLD}{pid:<18}{Style.RESET} {t_color}{tag:<8}{Style.RESET} {Style.GRAY}{desc}{Style.RESET}")
        sys.exit(0)

    # Workstation Telemetry & Stats
    if parsed.command in ("stats", "top", "telemetry"):
        from .discovery import builtin_stats
        builtin_stats(cfg, extra_args=(parsed.args or []) + unknown)
        sys.exit(0)

    # Action Finder / Fast Cheatsheet
    if parsed.command in ("find", "search", "lookup"):
        from .discovery import builtin_find
        q = (parsed.args[0] if parsed.args else "") or (unknown[0] if unknown else "")
        builtin_find(cfg, query=q, extra_args=(parsed.args[1:] if len(parsed.args) > 1 else []))
        sys.exit(0)

    # Profile Export & Import
    if parsed.command == "export":
        from .dispatch import dispatch_builtin
        sys.exit(dispatch_builtin("export", cfg, dry_run=parsed.dry_run, extra_args=parsed.args + unknown) or 0)

    if parsed.command == "import":
        from .dispatch import dispatch_builtin
        src = (parsed.args[0] if parsed.args else "") or (unknown[0] if unknown else "")
        sys.exit(dispatch_builtin("import", cfg, dry_run=parsed.dry_run, extra_args=[src] if src else []) or 0)

    # Desktop Entry & Window Manager Integrations
    if parsed.command in ("install-desktop", "desktop-install"):
        from .integrations import builtin_install_desktop
        builtin_install_desktop()
        sys.exit(0)

    if parsed.command in ("integrations", "wm", "hyprland", "sway", "i3"):
        from .integrations import builtin_integrations
        builtin_integrations()
        sys.exit(0)

    # Automated Repository Updater
    if parsed.command in ("upgrade", "update-self", "self-update"):
        from .integrations import builtin_upgrade
        builtin_upgrade(dry_run=parsed.dry_run)
        sys.exit(0)

    if parsed.command == "__copy":
        from .platform_utils import copy_to_clipboard
        sys.exit(0 if parsed.args and copy_to_clipboard(parsed.args[0]) else 1)

    # Internal helper: get or copy the command selected in the launcher
    if parsed.command in ("__get_cmd", "__copy_cmd"):
        from .platform_utils import copy_to_clipboard
        target = (parsed.args[0] if parsed.args else "") or (unknown[0] if unknown else "")
        spec = cfg.commands.get(target)
        if not spec or spec.unavailable:
            sys.exit(1)
        if parsed.command == "__copy_cmd":
            sys.exit(0 if copy_to_clipboard(spec.command) else 1)
        print(spec.command, end="")
        sys.exit(0)

    # Internal helper: edit and run for Ctrl+E hotkey
    if parsed.command == "__edit_run":
        import tempfile
        target = (parsed.args[0] if parsed.args else "") or (unknown[0] if unknown else "")
        spec = cfg.commands.get(target)
        if spec and not spec.unavailable:
            ed = get_default_editor(cfg)
            with tempfile.NamedTemporaryFile("w+", suffix=".sh", delete=False) as tf:
                tf.write(f"#!/usr/bin/env bash\n# Editing action: {spec.id}\n{spec.command}\n")
                tmp_path = tf.name
            subprocess.run([ed, tmp_path])
            try:
                mod_cmd = Path(tmp_path).read_text().splitlines()
                exec_lines = [l for l in mod_cmd if l.strip() and not l.startswith("#")]
                if exec_lines:
                    log_info(f"Executing edited script for {spec.id}...")
                    subprocess.run("\n".join(exec_lines), shell=True, executable=ACTION_SHELL)
            finally:
                Path(tmp_path).unlink(missing_ok=True)
        sys.exit(0)

    # Completions generation
    if parsed.command == "completions":
        from .completions import generate_bash_completions, generate_fish_completions, generate_zsh_completions
        target_shell = (parsed.args[0] if parsed.args else "fish").lower()
        if target_shell == "fish":
            print(generate_fish_completions(cfg))
        elif target_shell == "zsh":
            print(generate_zsh_completions(cfg))
        else:
            print(generate_bash_completions(cfg))
        sys.exit(0)

    if parsed.help:
        print_banner(parsed.dry_run, parsed.bg)
        print(f"""
USAGE:
  cx                              Launch interactive CoreX menu
  cx <command> [args...]          Execute command directly with zero latency
  cx kiro <file.kr> [args...]      Run a script using the embedded Kiro interpreter
  cx find <query>                 Fast CLI cheatsheet search across all actions
  cx stats                        View execution telemetry & usage analytics dashboard
  cx theme [name]                 Switch color theme or open interactive Theme Studio
  cx pin <command>                Pin an action to favorites (starred at top of TUI)
  cx unpin <command>              Remove an action from favorites
  cx pinned                       List all currently pinned favorite actions
  cx export [file.json] [--full]  Export personal overrides or a full catalog
  cx custom [--list]              Inspect custom actions, overrides and disabled actions
  cx bg [list|logs|status|restart|stop]  Manage background jobs
  cx import <file.json>           Import and restore configuration from profile JSON
  cx install-desktop              Install a desktop launcher for the current system
  cx integrations                 Show desktop and window manager integration
  cx upgrade                      Synchronize CoreX from git repository and verify doctor
  cx new [name]                   Launch In-App Command Builder wizard
  cx builder                      Open Command Builder & Action Studio menu
  cx edit <command>               Edit an existing action
  cx delete <command>             Delete an action from configuration
  cx --dry-run <command> [args]   Preview command safely
  cx --bg <command> [args...]     Run a command in the background
  cx --no-cache                   Bypass binary configuration cache and reload from disk
  cx --list                       Print all {len(cfg.commands)} registered commands and category tags

TUI HOTKEYS:
  • ENTER:   Execute action immediately
  • TAB:     Toggle Favorite / Pin on highlighted action live
  • CTRL-N:  Open In-App Command Builder (Create & register new action)
  • CTRL-R:  Reload command catalog in-place
  • CTRL-D:  Preview with --dry-run without leaving TUI
  • CTRL-Y:  Copy underlying shell command to clipboard
  • CTRL-E:  Open command in $EDITOR before running
  • ?:       Close / Toggle Action Details preview pane

THEMES:
  • catppuccin-mocha (default), tokyonight, nord, gruvbox, dracula, rose-pine

CATEGORIES & FILTER TAGS:
  • @pinned   Pinned favorite actions                      (Tab to toggle)
  • @kernel   Kernel Tracing, Interrupts & eBPF            (11 actions)
  • @vulkan   Vulkan, 3D & Graphics Telemetry              (11 actions)
  • @mem      Memory, HugePages & Storage Forensics        (11 actions)
  • @netflow  Network Traffic Analysis & Socket Forensics  (11 actions)
  • @dsp      Audio Synthesis, Signal Routing & Metrology  (10 actions)
  • @docker   Container, Pod & Service Micro-Orchestration (10 actions)
  • @code     Local Development & Code Diagnostics         (14 actions)
  • @ai       AI, CUDA & Deep Learning                     (12 actions)
  • @audio    Media, Audio & PipeWire Power-Tools          (13 actions)
  • @gpu      Gaming, Hardware & Display Orchestration     (8 actions)
  • @sys      System Architecture & BTRFS Snapshotting     (9 actions)
  • @net      Network, VPN & Remote Infrastructure         (9 actions)
  • @dev      Git, Dev & Code Utilities                    (10 actions)
  • @daily    Daily Driver Quality-of-Life & Crypto/Files  (15 actions)

FLAGS:
  --pinned                        List all pinned favorite actions
  --dry-run                       Preview command execution without running
  --bg                            Detach command in background
  -y, --yes                       Bypass confirmation prompts
  --list                          List all commands for scripting / completion
  --config <path>                 Custom TOML config file
  -h, --help                      Show help
  -v, --version                   Show version
""")
        sys.exit(0)

    # Interactive menu or naked execution
    if not parsed.command:
        from .launcher import run_interactive_cockpit
        run_interactive_cockpit(cfg, dry_run=parsed.dry_run)
        sys.exit(0)

    # Direct subshell execution
    extra = (parsed.args or []) + unknown
    if parsed.yes and "-y" not in extra:
        extra.append("-y")
    from .runner import execute_command
    execute_command(parsed.command, cfg, dry_run=parsed.dry_run, bg_run=parsed.bg, extra_args=extra)
