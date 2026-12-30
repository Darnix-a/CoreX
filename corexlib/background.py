"""Cross-platform background job controller."""

from pathlib import Path
from typing import List
from typing import Optional
import shlex
import subprocess
import sys

from .formatting import _fmt_bytes
from .fzf import run_fzf
from .platform_utils import self_command
from .settings import ACTION_SHELL, STATE_FILE
from .style import box_footer, box_header, log_error, log_info, log_success

def start_background(cmd_id: str, shell_cmd: str, dry_run: bool = False) -> int:
    from . import job_backend as corex_bg

    unit = corex_bg.unit_name(cmd_id, action=True)
    jobs = corex_bg.LocalJobs(STATE_FILE.parent)
    use_systemd = corex_bg.systemd_available()
    full_cmd = corex_bg.systemd_command(unit, ACTION_SHELL, shell_cmd)
    if dry_run:
        command = shlex.join(full_cmd if use_systemd else [ACTION_SHELL, "-c", shell_cmd])
        print(f"[DRY-RUN BG] {unit}: {command}")
        if not use_systemd:
            print(f"Log: {jobs.log_path(unit)}")
        return 0

    active = jobs.status(unit) if use_systemd else None
    if not active and use_systemd:
        # The service manager owns the name. A concurrent start cannot create a duplicate.
        active = corex_bg.systemd_info(unit)
        if not active or active["state"] not in ("active", "activating", "reloading"):
            result = subprocess.run(full_cmd, capture_output=True, text=True, timeout=20)
            if result.returncode == 0:
                active = None
            else:
                active = corex_bg.systemd_info(unit)
                if not active or active["state"] not in ("active", "activating", "reloading"):
                    log_error(result.stderr.strip() or f"Could not start {unit}")
                    return result.returncode
    elif not active:
        active = jobs.start(unit, ACTION_SHELL, shell_cmd)

    if active:
        print(box_header(f"BACKGROUND JOB ALREADY RUNNING: {unit}"))
        print(f" Main PID: {active['pid']} | State: {active['state']} | Active since: {active['since']}")
        print(box_footer())
    else:
        log_success(f"Started {unit} in the background.")
    print(f" cx bg logs {unit}")
    print(f" cx bg status {unit}")
    print(f" cx bg restart {unit}")
    print(f" cx bg stop {unit}")
    return 0


def detach_background(cmd_id: str, shell_cmd: str, dry_run: bool = False):
    status = start_background(cmd_id, shell_cmd, dry_run)
    if status:
        sys.exit(status)


def background_info(unit, jobs, use_systemd):
    from . import job_backend as corex_bg

    info = jobs.status(unit)
    if info is not None:
        return info
    return corex_bg.systemd_info(unit) if use_systemd else None


def background_names(jobs, use_systemd):
    from . import job_backend as corex_bg

    return sorted(set(jobs.names()) | set(corex_bg.systemd_names() if use_systemd else []))


def render_bg_preview(unit: str):
    from . import job_backend as corex_bg

    unit = corex_bg.unit_name(unit)
    jobs = corex_bg.LocalJobs(STATE_FILE.parent)
    use_systemd = corex_bg.systemd_available()
    info = background_info(unit, jobs, use_systemd)
    if not info:
        log_info(f"{unit} has finished or does not exist.")
        return 1
    print(box_header(unit))
    print(f" State: {info['state']}")
    print(f" Main PID: {info['pid']}")
    print(f" Active since: {info['since']}")
    print(f" Memory: {_fmt_bytes(info['memory']) if info.get('memory') is not None else '—'}")
    print(f" CPU: {background_cpu(info)}")
    local = jobs.status(unit)
    command = (["tail", "-n", "8", str(jobs.log_path(unit))] if local else
               ["journalctl", "--user", "-u", unit, "-n", "8", "--no-pager"])
    result = subprocess.run(command, capture_output=True, text=True, timeout=4)
    if result.stdout:
        print("\nRecent logs")
        print(result.stdout.rstrip())
    print(box_footer())
    return 0


def background_cpu(info):
    if "cpu_display" in info:
        return info["cpu_display"]
    return f"{info['cpu']:.2f}s" if info.get("cpu") is not None else "—"


def builtin_bg(extra_args: Optional[List[str]] = None, config_path: Optional[Path] = None):
    from . import job_backend as corex_bg

    args = extra_args or []
    action = args[0] if args else ""
    action = {"ls": "list", "log": "logs", "-f": "logs", "info": "status",
              "reboot": "restart", "kill": "stop", "down": "stop"}.get(action, action)
    if action in ("help", "-h", "--help"):
        print("Usage: cx bg [list|logs <unit> [--no-follow]|status <unit>|restart <unit>|stop <unit>]")
        return 0

    jobs = corex_bg.LocalJobs(STATE_FILE.parent)
    use_systemd = corex_bg.systemd_available()
    if not action or action == "list":
        names = background_names(jobs, use_systemd)
        if not names:
            print("No active CoreX background jobs.")
            return 0
        if action == "list" or not sys.stdin.isatty():
            print("UNIT\tSTATE\tPID\tMEMORY\tCPU\tACTIVE SINCE")
            for unit in names:
                info = background_info(unit, jobs, use_systemd)
                if info:
                    memory = _fmt_bytes(info["memory"]) if info.get("memory") is not None else "—"
                    print(f"{unit}\t{info['state']}\t{info['pid']}\t{memory}\t{background_cpu(info)}\t{info['since']}")
            return 0

        preview = f"{self_command(config_path)} __preview_bg {{1}}"
        selection = run_fzf(
            names, prompt="Background jobs > ", preview_cmd=preview,
            header="Enter: Logs | Ctrl+S: Status | Ctrl+R: Restart | Ctrl+X: Stop",
            extra_args=["--expect=ctrl-s,ctrl-r,ctrl-x"],
        )
        if not selection:
            return 0
        key, selected = selection[:2]
        return builtin_bg([{"": "logs", "ctrl-s": "status", "ctrl-r": "restart",
                            "ctrl-x": "stop"}[key], selected], config_path)

    if action not in ("logs", "status", "restart", "stop") or len(args) < 2:
        log_error("Usage: cx bg [list|logs <unit>|status <unit>|restart <unit>|stop <unit>]")
        return 2
    try:
        unit = corex_bg.unit_name(args[1])
    except ValueError as exc:
        log_error(str(exc))
        return 2
    if action == "status":
        if jobs.status(unit):
            return render_bg_preview(unit)
        if use_systemd:
            return subprocess.call([*corex_bg.SYSTEMCTL, "status", "--no-pager", "--", unit])
    elif action == "logs":
        follow = "--no-follow" not in args[2:]
        path = jobs.log_path(unit)
        local_job = jobs.status(unit)
        if local_job or (path.is_file() and not (use_systemd and corex_bg.systemd_info(unit))):
            cmd = ["tail", "-n", "30", *(["-F"] if follow else []), str(path)]
            return subprocess.call(cmd)
        if use_systemd:
            cmd = ["journalctl", "--user", "-u", unit, "-n", "30", "--no-pager"]
            if follow:
                cmd.append("-f")
            return subprocess.call(cmd)
    elif jobs.control(unit, action):
        log_success(f"{'Restarted' if action == 'restart' else 'Stopped'} {unit}")
        return 0
    elif use_systemd:
        return subprocess.call([*corex_bg.SYSTEMCTL, action, "--", unit])
    log_error(f"{unit} is not running.")
    return 1
