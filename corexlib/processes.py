"""Process inspection and signals."""

from pathlib import Path
from typing import List
from typing import Optional
import os
import shutil
import signal
import subprocess
import sys

from . import macos_native as corex_macos
from . import settings
from .platform_utils import get_install_hint, self_command
from .settings import ACTION_SHELL
from .style import Style, box_footer, box_header, log_error, log_success, log_warn

# ---------------------------------------------------------------------------
# DEEP PROCESS FORENSICS & RESOURCE INSPECTOR
# ---------------------------------------------------------------------------
def _format_kb(kb_val: int) -> str:
    if kb_val < 1024:
        return f"{kb_val} KB"
    mb = kb_val / 1024.0
    if mb < 1024:
        return f"{mb:.1f} MB"
    gb = mb / 1024.0
    return f"{gb:.2f} GB"


def render_proc_preview(pid_str: str):
    """Render deep process forensics in fzf preview window."""
    pid_str = pid_str.strip()
    if not pid_str.isdigit():
        return
    pid = int(pid_str)
    if settings.IS_MACOS:
        details = corex_macos.output("ps", "-ww", "-p", str(pid), "-o",
                                     "pid,ppid,user,stat,nice,%cpu,%mem,rss,vsz,etime,command")
        if not details:
            log_warn(f"Process {pid} is no longer available.")
            return
        print(box_header(f"PROCESS FORENSICS [PID: {pid}]"))
        print(details)
        print("\nRSS and VSZ are in KiB.")
        files = corex_macos.output("lsof", "-a", "-nP", "-p", str(pid), timeout=2)
        sockets = corex_macos.output("lsof", "-a", "-nP", "-p", str(pid), "-i", timeout=2)
        if files:
            print("\nOPEN FILES")
            print("\n".join(files.splitlines()[:12]))
        if sockets:
            print("\nACTIVE SOCKETS")
            print("\n".join(sockets.splitlines()[:10]))
        print(box_footer())
        return

    proc_dir = Path(f"/proc/{pid}")
    if not proc_dir.exists():
        print(box_header(f"PROCESS FORENSICS [PID: {pid}]"))
        print(f"  {Style.RED}Process {pid} has terminated or is not accessible.{Style.RESET}")
        print(box_footer())
        return

    status_info = {}
    try:
        for line in (proc_dir / "status").read_text().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                status_info[k.strip()] = v.strip()
    except Exception:
        pass

    try:
        raw_cmd = (proc_dir / "cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", errors="replace").strip()
    except Exception:
        raw_cmd = status_info.get("Name", "unknown")

    try:
        exe_path = os.readlink(proc_dir / "exe")
    except Exception:
        exe_path = status_info.get("Name", "unknown")

    ppid = status_info.get("PPid", "0")
    parent_name = "systemd"
    try:
        if ppid != "0":
            parent_name = (Path(f"/proc/{ppid}/comm")).read_text().strip()
    except Exception:
        pass

    open_fds = []
    open_sockets = []
    fd_dir = proc_dir / "fd"
    fd_count = 0
    if fd_dir.exists():
        try:
            for fd_entry in fd_dir.iterdir():
                fd_count += 1
                try:
                    target = os.readlink(fd_entry)
                    if target.startswith("socket:["):
                        open_sockets.append(target)
                    elif not target.startswith("/dev/null") and not target.startswith("pipe:["):
                        open_fds.append(target)
                except Exception:
                    pass
        except Exception:
            pass

    uid = status_info.get("Uid", "").split()[0] if status_info.get("Uid") else ""
    user_name = "unknown"
    if uid:
        try:
            import pwd
            user_name = pwd.getpwuid(int(uid)).pw_name
        except Exception:
            user_name = uid

    state_str = status_info.get("State", "Unknown")
    threads_str = status_info.get("Threads", "1")

    def _get_mem_kb(key):
        val = status_info.get(key, "0 kB")
        nums = [c for c in val if c.isdigit()]
        return int("".join(nums)) if nums else 0

    rss_kb = _get_mem_kb("VmRSS")
    vsize_kb = _get_mem_kb("VmSize")
    peak_kb = _get_mem_kb("VmPeak")
    swap_kb = _get_mem_kb("VmSwap")
    shared_kb = _get_mem_kb("RssFile")

    cgroup_unit = ""
    try:
        cg_text = (proc_dir / "cgroup").read_text()
        for cgl in cg_text.splitlines():
            if "0::" in cgl:
                cgroup_unit = cgl.split("0::", 1)[1]
    except Exception:
        pass

    print(box_header(f"PROCESS FORENSICS [PID: {pid}]"))
    print(f"  • {Style.BOLD}Process Name:{Style.RESET}    {Style.WHITE}{Style.BOLD}{status_info.get('Name', 'unknown')}{Style.RESET}")
    print(f"  • {Style.BOLD}Executable:{Style.RESET}      {Style.CYAN}{exe_path}{Style.RESET}")
    print(f"  • {Style.BOLD}User / Owner:{Style.RESET}    {Style.YELLOW}{user_name}{Style.RESET} (UID {uid})")
    print(f"  • {Style.BOLD}Execution State:{Style.RESET} {state_str}")
    print(f"  • {Style.BOLD}Thread Count:{Style.RESET}    {Style.GREEN}{threads_str} active threads{Style.RESET}")
    print(f"  • {Style.BOLD}Parent Process:{Style.RESET}  {Style.PURPLE}{parent_name}{Style.RESET} (PPID {ppid})")

    print(f"\n  {Style.BOLD}MEMORY FOOTPRINT:{Style.RESET}")
    print(f"   {Style.DARK_GRAY}•{Style.RESET} Physical RAM (RSS):   {Style.GREEN}{Style.BOLD}{_format_kb(rss_kb)}{Style.RESET}")
    print(f"   {Style.DARK_GRAY}•{Style.RESET} Virtual Memory (Size): {_format_kb(vsize_kb)}")
    print(f"   {Style.DARK_GRAY}•{Style.RESET} Peak Virtual Memory:   {_format_kb(peak_kb)}")
    print(f"   {Style.DARK_GRAY}•{Style.RESET} Shared / Code Pages:   {_format_kb(shared_kb)}")
    print(f"   {Style.DARK_GRAY}•{Style.RESET} Swap Allocation:       {_format_kb(swap_kb)}")

    print(f"\n  {Style.BOLD}FULL COMMAND LINE ARGUMENTS:{Style.RESET}")
    cmd_disp = raw_cmd if len(raw_cmd) < 180 else raw_cmd[:180] + "..."
    print(f"   {Style.DARK_GRAY}❯{Style.RESET} {Style.WHITE}{cmd_disp}{Style.RESET}")

    if open_fds:
        print(f"\n  {Style.BOLD}OPEN FILE DESCRIPTORS ({fd_count} open):{Style.RESET}")
        for f in list(dict.fromkeys(open_fds))[:5]:
            print(f"   {Style.DARK_GRAY}•{Style.RESET} {f}")

    if open_sockets:
        print(f"\n  {Style.BOLD}ACTIVE SOCKETS / PORTS ({len(open_sockets)} sockets):{Style.RESET}")
        try:
            ss_out = subprocess.run(["ss", "-tulpn", "-H"], capture_output=True, text=True).stdout
            proc_ports = []
            for sl in ss_out.splitlines():
                if f"pid={pid}," in sl:
                    parts = sl.split()
                    if len(parts) >= 5:
                        proc_ports.append(f"{parts[0].upper()} {parts[4]} ({parts[1]})")
            if proc_ports:
                for pp in proc_ports[:4]:
                    print(f"   {Style.CYAN}•{Style.RESET} {pp}")
            else:
                for s in open_sockets[:3]:
                    print(f"   {Style.DARK_GRAY}•{Style.RESET} {s}")
        except Exception:
            for s in open_sockets[:3]:
                print(f"   {Style.DARK_GRAY}•{Style.RESET} {s}")

    if cgroup_unit:
        print(f"\n  {Style.BOLD}SYSTEMD SCOPE / CGROUP:{Style.RESET}")
        print(f"   {Style.DARK_GRAY}•{Style.RESET} {cgroup_unit}")

    print(box_footer())


def handle_proc_signal(pid_str: str, sig_name: str):
    """Internal helper to dispatch signal to PID from fzf keybindings."""
    if not pid_str.isdigit():
        return
    pid = int(pid_str)
    if pid < 2:
        return
    sig_map = {
        "kill": signal.SIGKILL,
        "term": signal.SIGTERM,
        "freeze": signal.SIGSTOP,
        "resume": signal.SIGCONT,
    }
    sig = sig_map.get(sig_name.lower())
    if not sig:
        return
    try:
        os.kill(pid, sig)
    except Exception:
        pass


def builtin_proc(extra_args: Optional[List[str]] = None):
    args = extra_args or []

    if len(args) >= 2 and args[0] in ("kill", "term", "freeze", "resume") and args[1].isdigit():
        handle_proc_signal(args[1], args[0])
        return

    if args and args[0] in ("-h", "--help", "help"):
        print(box_header("COREX DEEP PROCESS FORENSICS & MANAGER"))
        print(f"""
 {Style.BOLD}USAGE:{Style.RESET}
   cx proc                         Launch interactive fzf process explorer
   cx proc <PID|name>              Show detailed deep forensic card for process
   cx proc <PID> --kill            Send SIGKILL (9) to target process
   cx proc <PID> --term            Send SIGTERM (15) graceful termination
   cx proc <PID> --freeze          Send SIGSTOP (19) to pause/freeze process
   cx proc <PID> --resume          Send SIGCONT (18) to unfreeze process
   cx proc <PID> --nice <value>    Set process niceness priority (-20 to 19)

 {Style.BOLD}FZF INTERACTIVE HOTKEYS:{Style.RESET}
   • Enter:    Open Process Actions Menu (Forensics, Kill, Freeze, Renice)
   • Ctrl+K:   Instantly send SIGKILL
   • Ctrl+T:   Instantly send SIGTERM
   • Ctrl+P:   Pause / Freeze process (SIGSTOP)
   • Ctrl+R:   Resume frozen process (SIGCONT)
""")
        print(box_footer())
        return

    if args and not args[0].startswith("-"):
        target = args[0]
        sub_flags = args[1:]

        if target.isdigit():
            target_pid = int(target)
        else:
            matches = []
            if settings.IS_MACOS:
                rows = corex_macos.output("ps", "-Ac", "-o", "pid=,comm=").splitlines()
                for row in rows:
                    fields = row.strip().split(None, 1)
                    if len(fields) == 2 and fields[0].isdigit() and target.lower() in fields[1].lower():
                        matches.append((int(fields[0]), fields[1]))
            else:
                for proc_dir in Path("/proc").glob("[0-9]*"):
                    try:
                        name = (proc_dir / "comm").read_text().strip()
                    except OSError:
                        continue
                    if target.lower() in name.lower():
                        matches.append((int(proc_dir.name), name))
            if not matches:
                log_error(f"No active process found matching '{target}'.")
                return
            if len(matches) == 1:
                target_pid = matches[0][0]
            else:
                print(f"\n {Style.BOLD}Multiple processes match '{target}':{Style.RESET}")
                for m_pid, m_name in matches[:10]:
                    print(f"  • PID {Style.CYAN}{m_pid:<7}{Style.RESET} -> {m_name}")
                print(f" Specify the exact PID: cx proc <PID>\n")
                return

        if target_pid < 2:
            log_error("Select a process ID greater than 1.")
            return
        if "--kill" in sub_flags:
            os.kill(target_pid, signal.SIGKILL)
            log_success(f"Sent SIGKILL (9) to PID {target_pid}.")
            return
        if "--term" in sub_flags:
            os.kill(target_pid, signal.SIGTERM)
            log_success(f"Sent SIGTERM (15) to PID {target_pid}.")
            return
        if "--freeze" in sub_flags or "--pause" in sub_flags:
            os.kill(target_pid, signal.SIGSTOP)
            log_success(f"Process {target_pid} paused/frozen (SIGSTOP).")
            return
        if "--resume" in sub_flags or "--unfreeze" in sub_flags:
            os.kill(target_pid, signal.SIGCONT)
            log_success(f"Process {target_pid} resumed (SIGCONT).")
            return
        if "--nice" in sub_flags:
            idx = sub_flags.index("--nice")
            if len(sub_flags) > idx + 1 and sub_flags[idx + 1].lstrip("-").isdigit():
                val = int(sub_flags[idx + 1])
                os.setpriority(os.PRIO_PROCESS, target_pid, val)
                log_success(f"Set PID {target_pid} priority to nice {val}.")
            return

        render_proc_preview(str(target_pid))
        return

    if not shutil.which("fzf"):
        log_error("fzf is required for interactive process explorer. Install: " + get_install_hint("fzf"))
        return

    self_exe = self_command()
    ps_cmd = (
        "ps -Arc -o pid,user,%cpu,%mem,stat,comm" if settings.IS_MACOS
        else "ps -eo pid:7,user:10,%cpu:6,%mem:6,nlwp:5,stat:5,comm --sort=-%cpu"
    )
    if not sys.stdin.isatty():
        subprocess.run(ps_cmd.split())
        return
    preview_cmd = f"{self_exe} __preview_proc {{1}}"
    fzf_cmd = [
        "fzf",
        "--header-lines=1",
        f"--with-shell={ACTION_SHELL} -c",
        "--prompt=  ◈ Process Forensics ❯ ",
        "--header= [Enter] Actions Menu  │  [^K] Kill  │  [^T] Term  │  [^P] Freeze  │  [^R] Resume ",
        "--header-label= PROCESS INSPECTOR ",
        "--header-label-pos=3",
        "--border=rounded",
        "--border-label= CoreX Process Cockpit ",
        "--border-label-pos=3",
        "--preview", preview_cmd,
        "--preview-window=right:48%:border-rounded:wrap",
        f"--bind=ctrl-k:execute-silent({self_exe} __proc_signal kill {{1}})+reload({ps_cmd})",
        f"--bind=ctrl-t:execute-silent({self_exe} __proc_signal term {{1}})+reload({ps_cmd})",
        f"--bind=ctrl-p:execute-silent({self_exe} __proc_signal freeze {{1}})+reload({ps_cmd})",
        f"--bind=ctrl-r:execute-silent({self_exe} __proc_signal resume {{1}})+reload({ps_cmd})",
        "--height=90%",
    ]
    try:
        ps_proc = subprocess.Popen(ps_cmd.split(), stdout=subprocess.PIPE, text=True)
        fzf_proc = subprocess.Popen(fzf_cmd, stdin=ps_proc.stdout, stdout=subprocess.PIPE, text=True)
        out, _ = fzf_proc.communicate()
        if fzf_proc.returncode != 0 or not out.strip():
            return
        selected_pid = out.strip().split()[0]
        if not selected_pid.isdigit() or int(selected_pid) < 2:
            return

        print(f"\n {Style.BOLD}Process Selected: PID {Style.CYAN}{selected_pid}{Style.RESET}")
        print(f"  [1] View Full Deep Forensic Card")
        print(f"  [2] Terminate Gracefully (SIGTERM - 15)")
        print(f"  [3] Force Kill (SIGKILL - 9)")
        print(f"  [4] Pause / Freeze Execution (SIGSTOP)")
        print(f"  [5] Resume Frozen Execution (SIGCONT)")
        print(f"  [6] Change Priority (Renice)")
        print(f"  [Q] Exit")
        ans = input(" Select action [1-6, Q]: ").strip().lower()
        if ans == "1":
            render_proc_preview(selected_pid)
        elif ans == "2":
            os.kill(int(selected_pid), signal.SIGTERM)
            log_success(f"Sent SIGTERM to PID {selected_pid}.")
        elif ans == "3":
            os.kill(int(selected_pid), signal.SIGKILL)
            log_success(f"Sent SIGKILL to PID {selected_pid}.")
        elif ans == "4":
            os.kill(int(selected_pid), signal.SIGSTOP)
            log_success(f"Paused PID {selected_pid} (SIGSTOP).")
        elif ans == "5":
            os.kill(int(selected_pid), signal.SIGCONT)
            log_success(f"Resumed PID {selected_pid} (SIGCONT).")
        elif ans == "6":
            n_val = input(" Enter new nice value (-20 highest to 19 lowest): ").strip()
            if n_val.lstrip("-").isdigit():
                os.setpriority(os.PRIO_PROCESS, int(selected_pid), int(n_val))
                log_success(f"Set PID {selected_pid} to nice {n_val}.")
    except KeyboardInterrupt:
        pass
