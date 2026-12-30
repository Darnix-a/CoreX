"""System, storage, hardware and maintenance actions."""

from pathlib import Path
from typing import List
from typing import Optional
import os
import re
import shlex
import shutil
import subprocess
import sys
import time

from . import macos_native as corex_macos
from . import settings
from .ai import get_nvidia_vram
from .config import CoreXConfig
from .formatting import _fmt_bytes
from .fzf import run_fzf
from .platform_utils import detect_package_manager, os_name, self_command, uptime_seconds
from .style import Style, box_footer, box_header, log_error, log_info, log_success, log_warn

def builtin_fkill(filter_term: Optional[str] = None):
    if not sys.stdin.isatty():
        log_error("Interactive process selection requires a terminal.")
        return
    ps_args = (["ps", "-Arc", "-o", "pid,user,%cpu,%mem,stat,comm"] if settings.IS_MACOS else
               ["ps", "-eo", "pid,user,%cpu,%mem,stat,comm", "--sort=-%cpu"])
    res = subprocess.run(ps_args, capture_output=True, text=True)
    if res.returncode != 0:
        return
    lines = res.stdout.strip().splitlines()[1:]
    items = []
    for l in lines:
        parts = l.split(None, 5)
        if len(parts) >= 6:
            pid, user, cpu, mem, stat, comm = parts
            if filter_term and filter_term.lower() not in comm.lower():
                continue
            items.append(f"{pid:<8}\t{user:<10}\t{cpu:<6}%\t{mem:<6}%\t{stat:<5}\t{comm}")

    preview = "cat /proc/{1}/status 2>/dev/null | grep -E 'Name|State|VmSize|VmRSS|Threads' || echo 'Process terminated'"
    if settings.IS_MACOS:
        preview = f"{self_command()} __preview_proc {{1}}"
    extra = [
        "--delimiter=\t",
        "--header=ENTER: SIGTERM (-15) | CTRL-X: SIGKILL (-9) | TAB: Multi-select",
        "--bind=ctrl-x:execute(kill -9 {+1} 2>/dev/null)+reload(" + shlex.join(ps_args) + " | tail -n +2 | awk '{printf \"%-8s\\t%-10s\\t%-6s%%\\t%-6s%%\\t%-5s\\t%s\\n\", $1,$2,$3,$4,$5,$6}')",
    ]
    selected = run_fzf(items, prompt="fkill > ", preview_cmd=preview, multi=True, extra_args=extra)
    if not selected:
        return
    pids = [s.split("\t")[0].strip() for s in selected]
    log_warn(f"Sending SIGTERM to {', '.join(pids)}...")
    for p in pids:
        subprocess.run(["kill", "-15", p], check=False)
    log_success("SIGTERM signals sent.")


def builtin_snap_fzf():
    res = subprocess.run(["snapper", "-c", "root", "list"], capture_output=True, text=True)
    if res.returncode != 0:
        log_error("Cannot query Snapper snapshots.")
        return
    lines = res.stdout.strip().splitlines()
    if len(lines) <= 2:
        log_info("No snapshots found.")
        return

    header_line = lines[0]
    data_lines = lines[2:]
    preview = "echo 'Selected snapshot info:' && snapper -c root status {1}..0 2>/dev/null | head -n 30 || echo 'Status diff unavailable'"
    sel = run_fzf(data_lines, prompt="Snapshots > ", header=header_line, preview_cmd=preview)
    if not sel:
        return
    snap_num = sel[0].split()[0].replace("#", "")
    print(f"\n{Style.CYAN}{Style.BOLD}Rollback / Diff Options for Snapshot #{snap_num}:{Style.RESET}")
    print(f"  • View diff against current root: {Style.BOLD}sudo snapper -c root diff {snap_num}..0{Style.RESET}")
    print(f"  • Rollback to snapshot #{snap_num}:     {Style.BOLD}sudo snapper -c root undochange {snap_num}..0{Style.RESET}")


def builtin_sys_info():
    uname = os.uname()
    uptime = uptime_seconds()
    days, remainder = divmod(int(uptime or 0), 86400)
    hours, remainder = divmod(remainder, 3600)
    up_str = f"{days}d {hours}h {remainder // 60}m" if uptime is not None else "Unavailable"
    distro_name = os_name()

    print(box_header("SYSTEM HARDWARE & KERNEL"))
    print(f" {Style.BOLD}OS / Distro:{Style.RESET}    {distro_name}")
    print(f" {Style.BOLD}Kernel:{Style.RESET}         {uname.release} ({uname.machine})")
    print(f" {Style.BOLD}Hostname:{Style.RESET}       {uname.nodename}")
    print(f" {Style.BOLD}Uptime:{Style.RESET}         {up_str}")

    if settings.IS_MACOS:
        chip = corex_macos.output("sysctl", "-n", "machdep.cpu.brand_string")
        total, available = corex_macos.memory_mib()
        if chip:
            print(f" {Style.BOLD}Processor:{Style.RESET}      {chip}")
        if total:
            print(f" {Style.BOLD}Physical RAM:{Style.RESET}   {total} MiB")
        if available is not None:
            print(f" {Style.BOLD}RAM available:{Style.RESET}  ~{available} MiB")
        print(box_footer())
        return

    tot_v, free_v = get_nvidia_vram()
    if tot_v:
        print(f" {Style.BOLD}GPU VRAM:{Style.RESET}       {tot_v - free_v} MiB / {tot_v} MiB used ({free_v} MiB free)")

    try:
        with open("/proc/meminfo") as f:
            mem = f.read()
            m_tot = int(re.search(r"MemTotal:\s+(\d+)", mem).group(1)) // 1024
            m_avail = int(re.search(r"MemAvailable:\s+(\d+)", mem).group(1)) // 1024
            print(f" {Style.BOLD}RAM Usage:{Style.RESET}      {m_tot - m_avail} MiB / {m_tot} MiB used ({m_avail} MiB available)")
    except Exception:
        pass
    print(box_footer())


def builtin_sys_update(cfg: CoreXConfig, extra_args: Optional[List[str]] = None):
    from .mac_actions import builtin_mac_update

    from concurrent.futures import ThreadPoolExecutor

    args = extra_args or []
    if settings.IS_MACOS:
        return builtin_mac_update(args)
    is_preview = "--preview" in args

    pm, inst_prefix, update_cmd, distro = detect_package_manager()

    if is_preview:
        print(box_header("SYSTEM UPDATE & REPOSITORY TELEMETRY"))
        print(f" {Style.BOLD}Detected Distro:{Style.RESET}  {distro} ({pm})")
        running_kernel = os.uname().release
        print(f" {Style.BOLD}Running Kernel:{Style.RESET}   {running_kernel}")

        official_updates: List[str] = []
        aur_updates: List[str] = []
        flatpak_updates: List[str] = []

        def check_pm_updates():
            nonlocal official_updates
            if shutil.which("checkupdates"):
                try:
                    res = subprocess.run(["checkupdates"], capture_output=True, text=True, timeout=3)
                    official_updates = [l for l in res.stdout.splitlines() if l.strip()]
                except Exception:
                    pass
            elif distro == "arch":
                try:
                    res = subprocess.run(["pacman", "-Qu"], capture_output=True, text=True, timeout=2)
                    official_updates = [l for l in res.stdout.splitlines() if l.strip()]
                except Exception:
                    pass
            elif distro == "debian":
                try:
                    res = subprocess.run("apt list --upgradable 2>/dev/null | grep -v 'Listing...'", shell=True, capture_output=True, text=True, timeout=3)
                    official_updates = [l for l in res.stdout.splitlines() if l.strip()]
                except Exception:
                    pass
            elif distro == "fedora":
                try:
                    res = subprocess.run(["dnf", "check-update", "-q"], capture_output=True, text=True, timeout=3)
                    official_updates = [l for l in res.stdout.splitlines() if l.strip() and not l.startswith("Last metadata")]
                except Exception:
                    pass
            elif distro == "suse":
                try:
                    res = subprocess.run(["zypper", "list-updates"], capture_output=True, text=True, timeout=3)
                    official_updates = [l for l in res.stdout.splitlines() if l.strip() and not l.startswith("Loading")]
                except Exception:
                    pass

        def check_aur_updates():
            nonlocal aur_updates
            aur_tool = shutil.which("paru") or shutil.which("yay")
            if aur_tool:
                try:
                    res = subprocess.run([aur_tool, "-Qua"], capture_output=True, text=True, timeout=3)
                    aur_updates = [l for l in res.stdout.splitlines() if l.strip()]
                except Exception:
                    pass

        def check_flatpak_updates():
            nonlocal flatpak_updates
            if shutil.which("flatpak"):
                try:
                    res = subprocess.run(["flatpak", "remote-ls", "--updates"], capture_output=True, text=True, timeout=3)
                    lines = [l for l in res.stdout.splitlines() if l.strip()]
                    if len(lines) > 1:
                        flatpak_updates = lines[1:]
                except Exception:
                    pass

        with ThreadPoolExecutor(max_workers=3) as ex:
            f1 = ex.submit(check_pm_updates)
            f2 = ex.submit(check_aur_updates)
            f3 = ex.submit(check_flatpak_updates)
            f1.result()
            f2.result()
            f3.result()

        total_pending = len(official_updates) + len(aur_updates) + len(flatpak_updates)
        if total_pending == 0:
            print(f"\n {Style.GREEN}{Style.BOLD}✔ System is completely up to date!{Style.RESET}")
        else:
            print(f"\n {Style.BOLD}Pending Updates:{Style.RESET}   {Style.YELLOW}{Style.BOLD}{total_pending}{Style.RESET} package(s) available")
            if official_updates:
                print(f"   • {Style.CYAN}Native Repos ({pm}):{Style.RESET} {len(official_updates)}")
            if aur_updates:
                print(f"   • {Style.MAGENTA}AUR Packages:{Style.RESET}       {len(aur_updates)}")
            if flatpak_updates:
                print(f"   • {Style.BLUE}Flatpak Apps/Runtimes:{Style.RESET} {len(flatpak_updates)}")

            print(f"\n {Style.BOLD}Pending Items Preview:{Style.RESET}")
            for it in official_updates[:8]:
                print(f"   {Style.GRAY}• {it}{Style.RESET}")
            if len(official_updates) > 8:
                print(f"   {Style.DARK_GRAY}... and {len(official_updates) - 8} more repo package(s){Style.RESET}")

            if aur_updates:
                print(f"   {Style.MAGENTA}AUR:{Style.RESET}")
                for it in aur_updates[:5]:
                    print(f"   {Style.GRAY}• {it}{Style.RESET}")
                if len(aur_updates) > 5:
                    print(f"   {Style.DARK_GRAY}... and {len(aur_updates) - 5} more AUR package(s){Style.RESET}")

            if flatpak_updates:
                print(f"   {Style.BLUE}Flatpaks:{Style.RESET}")
                for it in flatpak_updates[:4]:
                    app = it.split()[0] if it.split() else it
                    print(f"   {Style.GRAY}• {app}{Style.RESET}")
                if len(flatpak_updates) > 4:
                    print(f"   {Style.DARK_GRAY}... and {len(flatpak_updates) - 4} more Flatpak(s){Style.RESET}")

        print(f"\n {Style.BOLD}System Maintenance Telemetry:{Style.RESET}")
        installed_kernels = []
        if Path("/usr/lib/modules").exists():
            installed_kernels = [p.name for p in Path("/usr/lib/modules").iterdir() if p.is_dir()]
        if running_kernel not in installed_kernels and installed_kernels:
            print(f"   {Style.YELLOW}⚠️  Kernel mismatch: Running {running_kernel}, installed: {', '.join(installed_kernels)}{Style.RESET}")
        else:
            print(f"   {Style.GREEN}✔ Kernel modules match running kernel ({running_kernel}){Style.RESET}")

        if pm in ("pacman", "paru", "yay") or distro == "arch":
            try:
                res = subprocess.run("find /etc -maxdepth 3 -name '*.pacnew' 2>/dev/null", shell=True, capture_output=True, text=True, timeout=1)
                pacnews = [l for l in res.stdout.splitlines() if l.strip()]
                if pacnews:
                    print(f"   {Style.YELLOW}⚠️  {len(pacnews)} .pacnew file(s) pending merge (run 'sudo pacdiff'){Style.RESET}")
                else:
                    print(f"   {Style.GREEN}✔ No pending .pacnew files{Style.RESET}")
            except Exception:
                pass

            try:
                res = subprocess.run("pacman -Qtdq 2>/dev/null", shell=True, capture_output=True, text=True, timeout=1)
                orphans = [l for l in res.stdout.splitlines() if l.strip()]
                if orphans:
                    print(f"   {Style.CYAN}ℹ  {len(orphans)} orphan package(s) detected (run 'cx pkg-orphans'){Style.RESET}")
            except Exception:
                pass

        print(box_footer())
        return

    # Normal execution mode
    print(box_header("COREX WORKSTATION SYSTEM UPDATER"))
    print(f" {Style.BOLD}Target Distro:{Style.RESET}    {distro}")
    print(f" {Style.BOLD}Package Manager:{Style.RESET}  {pm}")
    print(box_footer())
    print()

    cachy_update_bin = shutil.which("cachy-update")
    if cachy_update_bin:
        log_info("Launching CachyOS update engine (cachy-update)...")
        forward_args = [a for a in args if a not in ("-y", "--yes", "--preview")]
        res = subprocess.run([cachy_update_bin] + forward_args)
        if res.returncode != 0:
            log_warn(f"cachy-update exited with code {res.returncode}")
        else:
            log_success("System upgrade completed successfully via cachy-update!")
        return

    aur_bin = shutil.which("paru") or shutil.which("yay")
    if distro == "arch":
        if aur_bin:
            log_info(f"Running full system & AUR update via {os.path.basename(aur_bin)}...")
            cmd = [aur_bin, "-Syu"]
        else:
            log_info("Running pacman system update...")
            cmd = [*shlex.split(pm), "-Syu"]
    elif distro == "debian":
        log_info("Running apt update & upgrade...")
        cmd = ["sudo", "apt", "update", "&&", "sudo", "apt", "upgrade"]
    elif distro == "fedora":
        log_info("Running dnf upgrade...")
        cmd = [*shlex.split(pm), "upgrade"]
    elif distro == "suse":
        log_info("Running zypper update...")
        cmd = ["sudo", "zypper", "update"]
    elif distro == "alpine":
        log_info("Running apk update & upgrade...")
        cmd = ["sudo", "apk", "update", "&&", "sudo", "apk", "upgrade"]
    elif distro == "void":
        log_info("Running xbps-install -Su...")
        cmd = ["sudo", "xbps-install", "-Su"]
    else:
        log_error(f"Unsupported package manager: {pm}")
        return

    if isinstance(cmd, list) and "&&" in cmd:
        res = subprocess.run(" ".join(cmd), shell=True)
    else:
        res = subprocess.run(cmd)

    if res.returncode != 0:
        log_warn(f"System update returned exit code {res.returncode}")
    else:
        log_success("Core system packages upgraded successfully.")

    flatpak_bin = shutil.which("flatpak")
    if flatpak_bin:
        print()
        log_info("Checking for Flatpak runtime & application updates...")
        fp_cmd = [flatpak_bin, "update"]
        if "-y" in args or "--yes" in args:
            fp_cmd.append("-y")
        subprocess.run(fp_cmd)

    print()
    print(box_header("POST-UPDATE SYSTEM HEALTH CHECK"))
    running_k = os.uname().release
    installed_ks = []
    if Path("/usr/lib/modules").exists():
        installed_ks = [p.name for p in Path("/usr/lib/modules").iterdir() if p.is_dir()]

    reboot_needed = False
    reboot_reasons = []

    if Path("/var/run/reboot-required").exists():
        reboot_needed = True
        reboot_reasons.append("/var/run/reboot-required flag set by apt")

    if running_k not in installed_ks and installed_ks:
        reboot_needed = True
        reboot_reasons.append(f"Running kernel ({running_k}) was updated (installed: {', '.join(installed_ks)})")

    if reboot_needed:
        print(f" {Style.RED}{Style.BOLD}⚠️  REBOOT RECOMMENDED{Style.RESET}")
        for r in reboot_reasons:
            print(f"   • {r}")
        print(f"   Run {Style.BOLD}'systemctl reboot'{Style.RESET} or select restart in your desktop environment.")
    else:
        print(f" {Style.GREEN}✔ Kernel running ({running_k}) is active and loaded.{Style.RESET}")

    if pm in ("pacman", "paru", "yay") or distro == "arch":
        try:
            res = subprocess.run("find /etc -maxdepth 3 -name '*.pacnew' 2>/dev/null", shell=True, capture_output=True, text=True)
            pacnews = [l for l in res.stdout.splitlines() if l.strip()]
            if pacnews:
                print(f"\n {Style.YELLOW}{Style.BOLD}⚠️  {len(pacnews)} .pacnew configuration file(s) found!{Style.RESET}")
                for p in pacnews[:5]:
                    print(f"   • {p}")
                if len(pacnews) > 5:
                    print(f"   ... and {len(pacnews) - 5} more")
                print(f"   {Style.CYAN}Tip: Run 'sudo pacdiff' to merge upstream config changes.{Style.RESET}")
        except Exception:
            pass

    print(box_footer())


def builtin_fetch(extra_args: Optional[List[str]] = None):
    args = extra_args or []
    if ("-f" in args or "--fast" in args or "--fastfetch" in args) and shutil.which("fastfetch"):
        subprocess.run(["fastfetch"])
        return

    distro_name = os_name()

    uname = os.uname()
    u = os.environ.get("USER", "user")
    host_str = f"{u}@{uname.nodename}"

    uptime_sec = uptime_seconds()
    hrs, rem = divmod(int(uptime_sec or 0), 3600)
    mins, _ = divmod(rem, 60)
    days, hrs = divmod(hrs, 24)
    up_str = f"{days}d {hrs}h {mins}m" if days > 0 else f"{hrs}h {mins}m"

    if uptime_sec is None:
        up_str = "Unavailable"

    cpu_name = "Unknown CPU"
    try:
        if Path("/proc/cpuinfo").exists():
            for line in Path("/proc/cpuinfo").read_text().splitlines():
                if "model name" in line:
                    cpu_name = line.split(":", 1)[1].strip()
                    break
    except Exception:
        pass

    gpu_name = "Integrated / Unknown"
    vram_str = ""
    try:
        res = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=1.5
        )
        if res.returncode == 0 and res.stdout.strip():
            parts = [p.strip() for p in res.stdout.strip().split(",")]
            if len(parts) >= 3:
                gpu_name = parts[0]
                tot_v = int(parts[1].replace("MiB", "").strip())
                free_v = int(parts[2].replace("MiB", "").strip())
                vram_str = f" ({tot_v - free_v} / {tot_v} MiB)"
    except Exception:
        pass

    ram_str = "Unknown"
    try:
        with open("/proc/meminfo") as f:
            mem = f.read()
            m_tot = int(re.search(r"MemTotal:\s+(\d+)", mem).group(1)) // 1024
            m_avail = int(re.search(r"MemAvailable:\s+(\d+)", mem).group(1)) // 1024
            m_used = m_tot - m_avail
            pct = int((m_used / m_tot) * 100) if m_tot else 0
            ram_str = f"{m_used} MiB / {m_tot} MiB ({pct}%)"
    except Exception:
        pass

    pm_count = 0
    pm_name = "pacman"
    if settings.IS_MACOS and shutil.which("brew"):
        pm_name = "homebrew"
        installed = corex_macos.output("brew", "list")
        pm_count = len(installed.splitlines())
    elif shutil.which("pacman"):
        res = subprocess.run("pacman -Qq 2>/dev/null | wc -l", shell=True, capture_output=True, text=True, timeout=1.5)
        if res.stdout.strip().isdigit():
            pm_count = int(res.stdout.strip())
    elif shutil.which("dpkg"):
        pm_name = "dpkg"
        res = subprocess.run("dpkg-query -f '.\n' -W 2>/dev/null | wc -l", shell=True, capture_output=True, text=True, timeout=1.5)
        if res.stdout.strip().isdigit():
            pm_count = int(res.stdout.strip())
    elif shutil.which("rpm"):
        pm_name = "rpm"
        res = subprocess.run("rpm -qa 2>/dev/null | wc -l", shell=True, capture_output=True, text=True, timeout=1.5)
        if res.stdout.strip().isdigit():
            pm_count = int(res.stdout.strip())

    flatpak_count = 0
    if shutil.which("flatpak"):
        res = subprocess.run("flatpak list --app 2>/dev/null | wc -l", shell=True, capture_output=True, text=True, timeout=1.5)
        if res.stdout.strip().isdigit():
            flatpak_count = int(res.stdout.strip())

    pkg_parts = []
    if pm_count:
        pkg_parts.append(f"{pm_count} ({pm_name})")
    if flatpak_count:
        pkg_parts.append(f"{flatpak_count} (flatpak)")
    pkg_str = ", ".join(pkg_parts) if pkg_parts else "N/A"

    shell_str = os.environ.get("SHELL", "bash").split("/")[-1]
    desktop_str = os.environ.get("XDG_CURRENT_DESKTOP", os.environ.get("DESKTOP_SESSION", "Wayland/TTY"))

    pw_status = "Inactive"
    try:
        res = subprocess.run(["systemctl", "--user", "is-active", "pipewire"], capture_output=True, text=True, timeout=1)
        if res.stdout.strip() == "active":
            pw_status = "PipeWire (Active)"
    except Exception:
        pass

    if settings.IS_MACOS:
        cpu_name = corex_macos.output("sysctl", "-n", "machdep.cpu.brand_string") or uname.machine
        gpu_name = "Apple Silicon (Metal)" if corex_macos.output("sysctl", "-n", "hw.optional.arm64") == "1" else "See cx dri-info"
        total, available = corex_macos.memory_mib()
        if total:
            ram_str = f"{total} MiB" if available is None else f"~{total - available} / {total} MiB used"
        desktop_str = "Aqua"
        pw_status = "Core Audio"

    c1 = "\033[38;2;137;180;250m"
    c2 = "\033[38;2;180;190;254m"
    c3 = "\033[38;2;203;166;247m"
    c4 = "\033[38;2;148;226;213m"
    rst = "\033[0m"
    bld = "\033[1m"
    dim = "\033[2m"

    logo = [
        f"{c1}   ______                     _  __{rst}",
        f"{c1}  / ____/____   _____ ___     | |/ /{rst}",
        f"{c2} / /    / __ \\ / ___// _ \\    |   / {rst}",
        f"{c2}/ /___ / /_/ // /   /  __/   /   |  {rst}",
        f"{c3}\\____/ \\____//_/    \\___/   /_/|_|  {c4}v{settings.VERSION}{rst}",
        f"{dim}──────────────────────────────────────────{rst}",
    ]

    info = [
        f"{bld}{c1}{host_str}{rst}",
        f"{dim}──────────────────────────────{rst}",
        f"{bld}{c1}OS:{rst}        {distro_name} {uname.machine}",
        f"{bld}{c1}Kernel:{rst}    {uname.release}",
        f"{bld}{c1}Uptime:{rst}    {up_str}",
        f"{bld}{c1}Packages:{rst}  {pkg_str}",
        f"{bld}{c1}Shell:{rst}     {shell_str}",
        f"{bld}{c1}DE/WM:{rst}     {desktop_str}",
        f"{bld}{c1}CPU:{rst}       {cpu_name}",
        f"{bld}{c1}GPU:{rst}       {gpu_name}{vram_str}",
        f"{bld}{c1}Memory:{rst}    {ram_str}",
        f"{bld}{c1}Audio:{rst}     {pw_status}",
    ]

    dots1 = "".join([f"\033[38;5;{c}m●   " for c in [1, 2, 3, 4, 5, 6, 7]])
    dots2 = "".join([f"\033[38;5;{c}m●   " for c in [9, 10, 11, 12, 13, 14, 15]])

    term_cols = shutil.get_terminal_size((80, 24)).columns
    if term_cols < 90:
        print()
        for line in logo:
            print(f"  {line}")
        print()
        for line in info:
            print(f"  {line}")
        print(f"\n  {dots1}{rst}")
        print(f"  {dots2}{rst}\n")
    else:
        left_col = logo + [
            "",
            f"      {dots1}{rst}",
            f"      {dots2}{rst}",
            "",
            "",
            "",
        ]
        logo_w = 46
        print()
        for i in range(len(info)):
            l = left_col[i] if i < len(left_col) else ""
            vis_l = re.sub(r"\033\[[0-9;]*m", "", l)
            pad = " " * max(0, logo_w - len(vis_l))
            r = info[i]
            print(f"  {l}{pad}{r}")
        print()


def builtin_disks(extra_args: Optional[List[str]] = None):
    print(box_header("STORAGE & PARTITION TELEMETRY"))

    mounts = []
    seen_dev_mnts = set()

    try:
        args = ["df", "-h"] if settings.IS_MACOS else ["df", "-h", "-T", "-P"]
        res = subprocess.run(args, capture_output=True, text=True, timeout=3, check=True)
        lines = res.stdout.strip().splitlines()
        if len(lines) > 1:
            for line in lines[1:]:
                if settings.IS_MACOS:
                    parts = line.split(None, 8)
                    if len(parts) < 9:
                        continue
                    dev, size, used, avail, use_pct, _, _, _, mnt = parts
                    fstype = "—"
                else:
                    parts = line.split(None, 6)
                    if len(parts) < 7:
                        continue
                    dev, fstype, size, used, avail, use_pct, mnt = parts
                if use_pct.rstrip("%").isdigit():
                    if fstype in ("tmpfs", "devtmpfs", "squashfs", "overlay", "efivarfs", "cgroup"):
                        continue
                    if not settings.IS_MACOS and not dev.startswith("/dev/"):
                        continue
                    # Keep /, /home, /boot, and avoid duplicate subvolumes like /srv, /var/log for the same dev
                    if dev in seen_dev_mnts and mnt not in ("/", "/home", "/boot") and not mnt.startswith(("/mnt", "/media", "/run/media")):
                        continue
                    seen_dev_mnts.add(dev)
                    mounts.append({
                        "dev": dev,
                        "fs": fstype,
                        "size": size,
                        "used": used,
                        "avail": avail,
                        "pct": int(use_pct.rstrip("%")),
                        "mnt": mnt
                    })
    except Exception as e:
        log_error(f"Failed to query filesystem stats: {e}")
        return

    def _mnt_key(m):
        if m["mnt"] == "/": return 0
        if m["mnt"] == "/home": return 1
        if m["mnt"].startswith("/boot"): return 2
        return 10
    mounts.sort(key=_mnt_key)

    bar_len = 18
    print(f" {Style.BOLD}{'MOUNT':<14} {'DEVICE':<16} {'FS':<7} {'SIZE':<8} {'USED':<8} {'AVAIL':<8} {'CAPACITY'}{Style.RESET}")
    print(f" {Style.DARK_GRAY}{'─' * 76}{Style.RESET}")

    for m in mounts:
        pct = m["pct"]
        filled = min(bar_len, int((pct / 100.0) * bar_len))
        empty = bar_len - filled

        if pct >= 85:
            bar_col = Style.RED
        elif pct >= 70:
            bar_col = Style.YELLOW
        else:
            bar_col = Style.GREEN

        bar_str = f"{bar_col}{'█' * filled}{Style.DARK_GRAY}{'░' * empty}{Style.RESET}"
        print(f" {Style.CYAN}{m['mnt']:<14}{Style.RESET} {m['dev']:<16} {m['fs']:<7} {m['size']:<8} {m['used']:<8} {m['avail']:<8} [{bar_str}] {bar_col}{pct:>3}%{Style.RESET}")

    cwd = Path.cwd()
    print(f"\n {Style.BOLD}Working Directory:{Style.RESET} {Style.CYAN}{cwd}{Style.RESET}")
    try:
        cwd_usage = shutil.disk_usage(cwd)
        cwd_pct = int((cwd_usage.used / cwd_usage.total) * 100)
        print(f"  {Style.DIM}Partition Capacity: {_fmt_bytes(cwd_usage.used)} used / {_fmt_bytes(cwd_usage.total)} total ({cwd_pct}%){Style.RESET}")
    except Exception:
        pass

    try:
        top_items = []
        for item in cwd.iterdir():
            try:
                if item.is_file() and not item.name.startswith("."):
                    top_items.append((item.stat().st_size, item.name))
            except Exception:
                pass
        top_items.sort(reverse=True)
        if top_items:
            print(f"\n {Style.BOLD}Largest Files In Current Directory:{Style.RESET}")
            for sz, name in top_items[:5]:
                print(f"  • {_fmt_bytes(sz):<10} {name}")
    except Exception:
        pass

    print(box_footer())


def builtin_sensors(extra_args: Optional[List[str]] = None):
    args = extra_args or []
    watch = any(a in args for a in ("-w", "--watch", "watch"))
    if settings.IS_MACOS:
        print(box_header("POWER & THERMAL TELEMETRY"), flush=True)
        if watch:
            subprocess.run(["sudo", "powermetrics", "--samplers", "thermal,cpu_power,gpu_power", "-i", "1000"])
        else:
            subprocess.run(["pmset", "-g", "batt"])
            subprocess.run(["pmset", "-g", "therm"])
        return

    def _render_frame():
        lines = []
        lines.append(box_header("HARDWARE THERMAL & FAN SENSOR TELEMETRY"))

        cpu_items = []
        for p in sorted(Path("/sys/class/hwmon").glob("hwmon*")):
            name = (p / "name").read_text().strip() if (p / "name").exists() else ""
            if name in ("coretemp", "k10temp", "zenpower", "acpitz"):
                for f in sorted(p.glob("temp*_input")):
                    idx = f.name.replace("temp", "").replace("_input", "")
                    lbl_file = p / f"temp{idx}_label"
                    lbl = lbl_file.read_text().strip() if lbl_file.exists() else f"Sensor {idx}"
                    try:
                        val = int(f.read_text().strip()) / 1000.0
                        cpu_items.append((lbl, val))
                    except Exception:
                        pass

        if cpu_items:
            lines.append(f" {Style.BOLD}CPU Thermal Zones:{Style.RESET}")
            for lbl, temp in cpu_items[:10]:
                col = Style.RED if temp >= 80 else (Style.YELLOW if temp >= 60 else Style.GREEN)
                bar = "█" * int(temp / 5)
                lines.append(f"  • {lbl:<16} {col}{temp:>5.1f}°C{Style.RESET}  {col}{bar:<20}{Style.RESET}")

        if shutil.which("nvidia-smi"):
            try:
                res = subprocess.run(
                    ["nvidia-smi", "--query-gpu=name,temperature.gpu,fan.speed,power.draw,utilization.gpu", "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, timeout=1.5
                )
                if res.returncode == 0 and res.stdout.strip():
                    parts = [p.strip() for p in res.stdout.strip().split(",")]
                    if len(parts) >= 5:
                        g_name, g_temp, g_fan, g_pow, g_util = parts[0], float(parts[1]), parts[2], parts[3], parts[4]
                        lines.append(f"\n {Style.BOLD}GPU Telemetry ({g_name}):{Style.RESET}")
                        col = Style.RED if g_temp >= 80 else (Style.YELLOW if g_temp >= 60 else Style.GREEN)
                        fan_str = f"{g_fan}%" if g_fan != "[Not Supported]" and g_fan != "N/A" else "Passive/Auto"
                        lines.append(f"  • Temperature:    {col}{g_temp:.1f}°C{Style.RESET}")
                        lines.append(f"  • Fan Speed:      {Style.CYAN}{fan_str}{Style.RESET}")
                        lines.append(f"  • Power Draw:     {Style.YELLOW}{g_pow} W{Style.RESET}")
                        lines.append(f"  • Core Load:      {Style.CYAN}{g_util}%{Style.RESET}")
            except Exception:
                pass

        nvme_items = []
        for p in sorted(Path("/sys/class/hwmon").glob("hwmon*")):
            name = (p / "name").read_text().strip() if (p / "name").exists() else ""
            if "nvme" in name:
                for f in sorted(p.glob("temp*_input")):
                    idx = f.name.replace("temp", "").replace("_input", "")
                    lbl_file = p / f"temp{idx}_label"
                    lbl = lbl_file.read_text().strip() if lbl_file.exists() else f"Sensor {idx}"
                    try:
                        val = int(f.read_text().strip()) / 1000.0
                        nvme_items.append((lbl, val))
                    except Exception:
                        pass

        if nvme_items:
            lines.append(f"\n {Style.BOLD}NVMe Solid-State Storage:{Style.RESET}")
            for lbl, temp in nvme_items[:4]:
                col = Style.RED if temp >= 70 else (Style.YELLOW if temp >= 50 else Style.GREEN)
                lines.append(f"  • {lbl:<16} {col}{temp:>5.1f}°C{Style.RESET}")

        if watch:
            lines.append(f"\n {Style.DIM}Live polling every 1.5s. Press Ctrl+C to exit.{Style.RESET}")
        lines.append(box_footer())
        return "\n".join(lines)

    if not watch:
        print(_render_frame())
    else:
        try:
            while True:
                print("\033[H\033[J" + _render_frame(), end="", flush=True)
                time.sleep(1.5)
        except KeyboardInterrupt:
            print(f"\n{Style.RESET}")


# Hardware and system diagnostic actions
def builtin_irq_top():
    print(box_header("HARDWARE & SOFTWARE INTERRUPTS (TOP IRQs)"))
    try:
        lines = Path("/proc/interrupts").read_text().splitlines()
        cpus = lines[0].split()
        num_cpus = len(cpus)
        print(f" {Style.BOLD}Online CPU Cores:{Style.RESET} {num_cpus}")
        print(f"\n {Style.BOLD}{'IRQ':<6} {'TOTAL':<14} {'TYPE':<16} {'DEVICE / SUBSYSTEM'}{Style.RESET}")
        print(f" {Style.DARK_GRAY}{'─' * 66}{Style.RESET}")
        irq_data = []
        for l in lines[1:]:
            parts = l.split(None, num_cpus + 2)
            if len(parts) >= num_cpus + 2:
                irq_id = parts[0].replace(":", "")
                counts = [int(x) for x in parts[1:num_cpus + 1] if x.isdigit()]
                total = sum(counts)
                irq_type = parts[num_cpus + 1] if len(parts) > num_cpus + 1 else ""
                device = parts[num_cpus + 2] if len(parts) > num_cpus + 2 else ""
                irq_data.append((total, irq_id, irq_type, device))
        irq_data.sort(reverse=True, key=lambda x: x[0])
        for tot, i_id, i_type, dev in irq_data[:20]:
            print(f" {i_id:<6} {tot:<14} {i_type:<16} {Style.CYAN}{dev}{Style.RESET}")
    except Exception as e:
        log_error(f"Cannot read /proc/interrupts: {e}")
    print(box_footer())


def builtin_oom_score():
    print(box_header("OUT-OF-MEMORY (OOM) KILLER BADNESS RANKING"))
    procs = []
    for pid_dir in Path("/proc").glob("[0-9]*"):
        try:
            pid = pid_dir.name
            score_f = pid_dir / "oom_score"
            cmd_f = pid_dir / "cmdline"
            if score_f.exists() and cmd_f.exists():
                score = int(score_f.read_text().strip())
                cmd = cmd_f.read_text().replace("\0", " ").strip()
                if not cmd:
                    cmd = (pid_dir / "comm").read_text().strip()
                procs.append((score, pid, cmd[:40]))
        except Exception:
            continue
    procs.sort(reverse=True, key=lambda x: x[0])
    print(f" {Style.BOLD}{'OOM SCORE':<12} {'PID':<8} {'COMMAND'}{Style.RESET}")
    print(f" {Style.DARK_GRAY}{'─' * 66}{Style.RESET}")
    for score, pid, cmd in procs[:25]:
        color = Style.RED if score > 500 else (Style.YELLOW if score > 100 else Style.GREEN)
        print(f" {color}{score:<12}{Style.RESET} {pid:<8} {cmd}")
    print(box_footer())


def builtin_ram_breakdown():
    print(box_header("PHYSICAL RAM FORENSIC BREAKDOWN"), flush=True)
    if settings.IS_MACOS:
        total, available = corex_macos.memory_mib()
        if available is not None:
            print(f"Estimated available: {available} MiB / {total} MiB", flush=True)
        subprocess.run(["vm_stat"])
        subprocess.run(["sysctl", "vm.swapusage"])
        subprocess.run(["memory_pressure"])
        print(box_footer())
        return
    try:
        mem = Path("/proc/meminfo").read_text()
        def get_kb(key: str) -> int:
            m = re.search(rf"^{key}:\s+(\d+)", mem, re.M)
            return int(m.group(1)) if m else 0

        tot = get_kb("MemTotal") // 1024
        free = get_kb("MemFree") // 1024
        avail = get_kb("MemAvailable") // 1024
        active = get_kb("Active") // 1024
        inactive = get_kb("Inactive") // 1024
        dirty = get_kb("Dirty") // 1024
        wb = get_kb("Writeback") // 1024
        anon = get_kb("AnonPages") // 1024
        slab = get_kb("Slab") // 1024
        s_rec = get_kb("SReclaimable") // 1024
        s_unrec = get_kb("SUnreclaim") // 1024
        zram_kb = get_kb("Zram")

        print(f" {Style.BOLD}Total Physical RAM:{Style.RESET}  {tot} MiB")
        print(f" {Style.BOLD}Available Memory:{Style.RESET}    {Style.GREEN}{avail} MiB{Style.RESET} ({avail/tot*100:.1f}%)")
        print(f" {Style.BOLD}Active Working Set:{Style.RESET}  {active} MiB | {Style.BOLD}Inactive:{Style.RESET} {inactive} MiB")
        print(f" {Style.BOLD}Anonymous Pages:{Style.RESET}     {anon} MiB")
        print(f" {Style.BOLD}Dirty / Writeback:{Style.RESET}   {dirty} MiB / {wb} MiB")
        print(f" {Style.BOLD}Kernel Slab Cache:{Style.RESET}   {slab} MiB (Reclaimable: {s_rec} MiB | Unreclaim: {s_unrec} MiB)")
        if zram_kb:
            print(f" {Style.BOLD}ZRAM In-Memory:{Style.RESET}      {zram_kb // 1024} MiB")
    except Exception as e:
        log_error(f"RAM breakdown failed: {e}")
    print(box_footer())


def builtin_hugepages_toggle():
    p = Path("/sys/kernel/mm/transparent_hugepage/enabled")
    if not p.exists():
        log_warn("Transparent HugePages not supported on this kernel.")
        return
    cur = p.read_text().strip()
    print(f"Current Transparent HugePages setting: {Style.BOLD}{cur}{Style.RESET}")
    choice = run_fzf(["always", "madvise", "never"], prompt="Select Transparent HugePages state > ")
    if choice:
        st = choice[0]
        subprocess.run(f"echo {st} | sudo tee {p}", shell=True)
        log_success(f"HugePages state set to '{st}'")


def builtin_kmod_fzf():
    res = subprocess.run(["lsmod"], capture_output=True, text=True)
    if res.returncode != 0:
        return
    lines = res.stdout.strip().splitlines()
    header = lines[0]
    data = lines[1:]
    extra = [
        "--header=ENTER: View Info (modinfo) | CTRL-U: Unload (modprobe -r) | ESC: Exit",
        "--bind=enter:execute(modinfo {1} | less -R)",
        "--bind=ctrl-u:execute(sudo modprobe -r {1})+reload(lsmod | tail -n +2)",
    ]
    run_fzf(data, prompt="kmod > ", header=header, extra_args=extra)


def builtin_vk_layers():
    import json
    print(box_header("VULKAN VALIDATION & CAPTURE LAYERS"))
    layer_dirs = [
        Path("/usr/share/vulkan/explicit_layer.d"),
        Path("/usr/share/vulkan/implicit_layer.d"),
        Path.home() / ".local/share/vulkan/implicit_layer.d",
    ]
    found = False
    for d in layer_dirs:
        if d.exists():
            files = list(d.glob("*.json"))
            if files:
                found = True
                print(f" {Style.BOLD}{d}:{Style.RESET}")
                for f in files:
                    try:
                        c = json.loads(f.read_text())
                        l_info = c.get("layer", {})
                        name = l_info.get("name", f.name)
                        desc = l_info.get("description", "")
                        print(f"   • {Style.CYAN}{name}{Style.RESET} - {desc}")
                    except Exception:
                        print(f"   • {f.name}")
    if not found:
        print(" No Vulkan layer manifests found in system search paths.")
    print(box_footer())
