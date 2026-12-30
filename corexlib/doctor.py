"""Dependency and catalog validation."""

from typing import Dict
from typing import List
from typing import Tuple
import shlex
import shutil
import subprocess

from . import macos_native as corex_macos
from . import settings
from .config import CoreXConfig
from .mac_actions import mac_platform_builtins
from .platform_utils import detect_package_manager, get_install_hint, get_package_map
from .style import Style, box_footer, box_header, log_error, log_info, log_success, log_warn

def builtin_doctor(cfg: CoreXConfig, dry_run: bool = False, auto_install: bool = False):
    print(box_header("COREX SYSTEM DOCTOR & DEPENDENCY AUDITOR"))
    log_info("Auditing command syntax and checking declared dependencies...")

    total_commands = len(cfg.commands)
    ready_count = 0
    missing_deps_map: Dict[str, List[str]] = {}
    syntax_errs: List[Tuple[str, str]] = []

    pm, inst_prefix, update_cmd, distro = detect_package_manager()
    PKG_MAP = get_package_map(distro)

    known_builtins = {
        "comfy-boot", "ollama-ps", "ollama-drop", "model-symlink", "stream-yt",
        "stream-video", "stream-radio", "rip-audio", "trim-video", "make-gif",
        "pw-devices", "pw-volume", "fkill", "snap-fzf", "my-ip", "port-audit",
        "serve-dir", "docker-fzf", "calc", "timer", "stopwatch", "notes", "todo",
        "sys-info", "bg", "custom", "irq-top", "oom-score", "ram-breakdown", "hugepages-toggle",
        "socket-summary", "kmod-fzf", "vk-layers", "regex-test", "semver-bump",
        "mtu-bench", "pw-link-fzf", "port-forward", "doctor", "sens-watch",
        "gpu-clock", "cpu-turboboost", "mon-res", "mon-preset", "game-mode", "builder",
        "url-short", "ask", "models", "now-playing", "song", "np", "speedtest", "speed-check",
        "sys-update", "update", "fetch", "type-test", "typing", "snake", "quote", "zen", "clock", "matrix", "cmatrix",
        "bonsai", "tree", "share", "upload", "paste", "disks", "disk", "df", "audio-test", "sound-test", "sensors", "thermals", "colors", "palette", "colortest",
        "stats", "top", "telemetry", "find", "search", "lookup", "export", "import", "integrations", "wm", "install-desktop", "desktop", "upgrade", "update-self", "self-update",
        "wifi", "wlan", "wifi-manager", "wifi-scan", "proc", "process", "procs", "ps-inspect", "media-info", "mediainfo", "media", "ffprobe-info"
    }

    if settings.IS_MACOS:
        known_builtins.update(mac_platform_builtins())
    unavailable = []
    checked_deps = {}
    for cid, spec in cfg.commands.items():
        if spec.unavailable:
            unavailable.append(cid)
            continue
        if cid == "doctor":
            ready_count += 1
            continue

        cmd_str = spec.command.strip()
        cmd_missing_deps = []

        # 1. Check declared dependencies
        for dep in spec.deps:
            if dep not in checked_deps:
                checked_deps[dep] = bool(
                    corex_macos.output("xcrun", "--find", "swiftc") if settings.IS_MACOS and dep == "xcrun"
                    else shutil.which(dep)
                )
            if not checked_deps[dep]:
                cmd_missing_deps.append(dep)
                missing_deps_map.setdefault(dep, []).append(cid)

        # 2. Check bash syntax for shell commands or built-in registry
        if not cmd_str.startswith("cx __builtin"):
            res = subprocess.run(["bash", "-n", "-c", cmd_str], capture_output=True, text=True)
            if res.returncode != 0:
                syntax_errs.append((cid, res.stderr.strip()))
        else:
            b_name = cmd_str.replace("cx __builtin ", "").strip().split()[0]
            if b_name not in known_builtins:
                syntax_errs.append((cid, f"Built-in '{b_name}' not implemented in dispatcher"))

        if not cmd_missing_deps and not any(error[0] == cid for error in syntax_errs):
            ready_count += 1

    supported_count = total_commands - len(unavailable)
    pct = (ready_count / supported_count * 100) if supported_count else 0
    print(f" {Style.BOLD}Total Actions In Matrix:{Style.RESET}   {total_commands}")
    print(f" {Style.BOLD}Pass syntax and dependency checks:{Style.RESET} {Style.GREEN}{ready_count}{Style.RESET} / {supported_count} ({pct:.1f}%)")
    if unavailable:
        print(f" {Style.BOLD}Unavailable on macOS ({len(unavailable)}):{Style.RESET} {', '.join(sorted(unavailable))}")

    if syntax_errs:
        print(f" {Style.BOLD}Shell Syntax Errors:{Style.RESET}      {Style.RED}{len(syntax_errs)} detected{Style.RESET}")
        for cid, err in syntax_errs:
            print(f"   • {Style.RED}{cid}{Style.RESET}: {err}")
    else:
        print(f" {Style.BOLD}Shell Command Syntax:{Style.RESET}     {Style.GREEN}✔ 100% Clean & Valid{Style.RESET}")

    print(box_footer())

    if not missing_deps_map:
        log_success("All supported actions have their declared dependencies.")
        return int(bool(syntax_errs))

    SPECIAL_INSTALL = {
        "demucs": "pipx install demucs (or uv tool install demucs)",
    }

    missing_system_pkgs = set()
    standalone_tools = []

    if settings.IS_MACOS:
        SPECIAL_INSTALL["docker"] = "Install Docker Desktop, or install the Docker CLI and configure a container engine"
    for dep, affected_cmds in sorted(missing_deps_map.items()):
        if dep in SPECIAL_INSTALL or PKG_MAP.get(dep, dep) is None:
            standalone_tools.append((dep, SPECIAL_INSTALL.get(dep) or get_install_hint(dep), affected_cmds))
        else:
            pkg = PKG_MAP.get(dep, dep)
            missing_system_pkgs.add(pkg)
            sample_cmds = ", ".join(affected_cmds[:3])
            if len(affected_cmds) > 3:
                sample_cmds += f" (+{len(affected_cmds) - 3} more)"
            print(f"  • {Style.RED}{dep:<14}{Style.RESET} -> package: {Style.CYAN}{pkg:<16}{Style.RESET} (needed by: {Style.GRAY}{sample_cmds}{Style.RESET})")

    if standalone_tools:
        print(f"\n{Style.YELLOW}{Style.BOLD}Dependencies with separate setup:{Style.RESET}")
        for dep, hint, affected_cmds in standalone_tools:
            sample_cmds = ", ".join(affected_cmds[:3])
            if len(affected_cmds) > 3:
                sample_cmds += f" (+{len(affected_cmds) - 3} more)"
            print(f"  • {Style.RED}{dep:<14}{Style.RESET} -> {Style.CYAN}{hint}{Style.RESET} (needed by: {Style.GRAY}{sample_cmds}{Style.RESET})")

    sorted_pkgs = sorted(missing_system_pkgs)

    if not sorted_pkgs:
        if standalone_tools:
            log_info("All missing dependencies are standalone / pipx tools. See the setup instructions above.")
        return

    if not pm or not inst_prefix:
        log_warn("No supported package manager (brew, apt, dnf, zypper, pacman, paru, yay, apk, xbps) found. Please install packages manually:")
        print(f"  Packages: {' '.join(sorted_pkgs)}")
        return

    install_cmd = f"{inst_prefix} {shlex.join(sorted_pkgs)}"
    distro_title = distro.title() if distro != "unknown" else "System"
    print(f"\n{Style.BOLD}Proposed Install Command ({distro_title} / {pm}):{Style.RESET}")
    print(f"  {Style.CYAN}{install_cmd}{Style.RESET}")

    if dry_run:
        print(f"\n{Style.YELLOW}[DRY-RUN]{Style.RESET} Skipped package installation.")
        return int(bool(syntax_errs))

    do_install = auto_install
    if not do_install:
        try:
            print(f"\n{Style.BOLD}Would you like to install {len(sorted_pkgs)} missing packages now? [Y/n]: {Style.RESET}", end="", flush=True)
            ans = input().strip().lower()
            if ans in ("", "y", "yes"):
                do_install = True
        except (KeyboardInterrupt, EOFError):
            print()
            return

    if do_install:
        log_info(f"Executing: {install_cmd}")
        ret = subprocess.run(install_cmd, shell=True)
        if ret.returncode == 0:
            log_success("Package installation completed successfully! Re-verifying...")
            resolved = [d for d in missing_deps_map if shutil.which(d)]
            still_missing = [d for d in missing_deps_map if not shutil.which(d)]
            if resolved:
                print(f"  {Style.GREEN}✔ Installed tools now active: {', '.join(resolved)}{Style.RESET}")
            if still_missing:
                print(f"  {Style.YELLOW}▲ Still missing (may need manual setup or reboot): {', '.join(still_missing)}{Style.RESET}")
            else:
                log_success("All workstation dependencies are now 100% installed and operational!")
        else:
            log_error(f"Package installation returned exit code {ret.returncode}.")
            if update_cmd:
                log_warn("If errors occurred, your package repositories may need a refresh:")
                print(f"  {Style.BOLD}{update_cmd}{Style.RESET}")
