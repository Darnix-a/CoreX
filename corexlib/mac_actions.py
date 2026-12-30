"""macOS-specific action implementations and native dispatch."""

from pathlib import Path
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

from . import macos_native as corex_macos
from .fzf import run_fzf
from .platform_utils import copy_to_clipboard, open_url, save_mac_clipboard
from .settings import CONFIG_CACHE_FILE, MAC_CLIPBOARD_FILE, SOURCE_DIR, STATE_FILE
from .style import log_error, log_info, log_success, log_warn

# ---------------------------------------------------------------------------
# macOS Workstation Actions
# ---------------------------------------------------------------------------
def run_mac_native(args, **kwargs):
    try:
        binary = corex_macos.native_helper(CONFIG_CACHE_FILE.parent, SOURCE_DIR)
        return subprocess.run([str(binary), *args], **kwargs)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        log_error(f"CoreX native helper failed: {exc}")
        return None


def mac_wifi_networks():
    result = run_mac_native(["wifi-scan"], stdout=subprocess.PIPE, text=True, timeout=45)
    if result is None or result.returncode:
        return None
    return json.loads(result.stdout)


def mac_wifi_label(point):
    ssid = re.sub(r"[\x00-\x1f\x7f-\x9f]", "�", point["ssid"])
    channel = point.get("channel") or "?"
    security = "secured" if point["secure"] else "open"
    bssid = point.get("bssid") or "hidden"
    return f"{ssid}  |  {point['signal']} dBm  |  ch {channel}  |  {security}  |  {bssid}"


def builtin_mac_wifi(args):
    aliases = {
        "-s": "list", "--scan": "list", "--list": "list", "scan": "list",
        "-i": "status", "--status": "status", "info": "status",
        "enable": "on", "disable": "off", "down": "disconnect", "join": "connect",
    }
    mode = aliases.get(args[0], args[0]) if args else ""
    if mode in ("-h", "--help", "help"):
        print("Usage: cx wifi [list|status|on|off|disconnect|connect SSID|forget SSID|settings]")
        return 0
    if mode == "settings":
        return subprocess.call(["open", "x-apple.systempreferences:com.apple.wifi-settings-extension"])
    if not mode and not sys.stdin.isatty():
        mode = "list"
    if mode == "list":
        points = mac_wifi_networks()
        if points is None:
            return 1
        for point in points:
            print(mac_wifi_label(point))
        return 0
    if mode == "disconnect":
        result = run_mac_native(["wifi-disconnect"])
        return result.returncode if result else 1

    device = corex_macos.wifi_device()
    if not device:
        log_error("No macOS Wi-Fi hardware port was detected.")
        return 1
    if mode in ("on", "off"):
        return subprocess.call(["networksetup", "-setairportpower", device, mode])
    if mode == "status":
        subprocess.run(["networksetup", "-getairportpower", device])
        if corex_macos.output("xcrun", "--find", "swiftc"):
            run_mac_native(["wifi-status"], timeout=20)
        else:
            subprocess.run(["networksetup", "-getairportnetwork", device])
        return subprocess.call(["ifconfig", device])
    if mode in ("connect", "forget") and len(args) != 2:
        log_error(f"Usage: cx wifi {mode} SSID")
        return 2
    if mode == "forget":
        return subprocess.call(["networksetup", "-removepreferredwirelessnetwork", device, args[1]])
    if mode in ("", "connect"):
        points = mac_wifi_networks()
        if points is None:
            return 1
        if mode == "connect":
            point = next((point for point in points if point["ssid"] == args[1]), None)
            if point is None:
                log_error("SSID is unavailable. Use cx wifi settings for hidden or enterprise networks.")
                return 1
        else:
            items = [f"{idx}\t{mac_wifi_label(point)}" for idx, point in enumerate(points)]
            if not items:
                log_warn("No visible networks. Check Wi-Fi power and Location Services.")
                return 1
            chosen = run_fzf(
                items, prompt="Wi-Fi networks > ",
                extra_args=["--delimiter=\t", "--with-nth=2.."], header="Enter: join network",
            )
            if not chosen:
                return 0
            point = points[int(chosen[0].split("\t", 1)[0])]
        if point["secure"] and not sys.stdin.isatty():
            log_error("A terminal is required to enter the Wi-Fi passphrase.")
            return 1
        from getpass import getpass
        password = getpass("Wi-Fi passphrase: ") if point["secure"] else ""
        result = run_mac_native(
            ["wifi-join", point["ssid"], point.get("bssid") or ""],
            input=password + "\n", text=True, timeout=60,
        )
        if result and result.returncode == 0:
            log_success(f"Joined {point['ssid']!r}.")
            return 0
        log_warn("Use cx wifi settings for enterprise, hidden, or managed networks.")
        return 1

    log_error("Unknown Wi-Fi action. See cx wifi --help.")
    return 2


def builtin_mac_port_audit():
    from .builder import prompt_user
    from .processes import handle_proc_signal

    lines = []
    for args in (["-iTCP", "-sTCP:LISTEN"], ["-iUDP"]):
        result = corex_macos.output("lsof", "-nP", *args)
        lines.extend(result.splitlines()[1:])
    if not lines:
        log_info("No listening TCP or bound UDP sockets visible to this user.")
        return
    if not sys.stdin.isatty():
        print("\n".join(lines))
        return
    selection = run_fzf(lines, prompt="Listening sockets > ", header="Enter: select process to stop")
    if selection:
        pid = selection[0].split()[1]
        if pid.isdecimal() and int(pid) > 1 and prompt_user(f"Send SIGTERM to PID {pid}? [y/N] ", "n").lower() in ("y", "yes"):
            handle_proc_signal(pid, "term")


def builtin_mac_update(args):
    brew = shutil.which("brew")
    if "--preview" in args:
        if brew:
            print("Homebrew updates", flush=True)
            subprocess.run([brew, "outdated"], timeout=10)
        print("Run cx sys-update --os --preview to check Apple Software Update.")
        if "--os" in args:
            subprocess.run(["softwareupdate", "--list"])
        return
    if brew and "--os" not in args:
        options = ["--no-ask"] if "-y" in args or "--yes" in args else []
        if subprocess.run([brew, "update"]).returncode == 0:
            return subprocess.call([brew, "upgrade", *options])
        return 1
    elif "--os" not in args:
        log_info("Homebrew is unavailable. Opening Apple Software Update.")
    if "--os" in args or not brew:
        open_url("x-apple.systempreferences:com.apple.Software-Update-Settings.extension")


def builtin_mac_power(args):
    if not args:
        subprocess.run(["pmset", "-g", "custom"])
        if not sys.stdin.isatty():
            return 0
        args = run_fzf(["automatic", "low"], prompt="Power mode > ")
    if not args:
        return 0
    levels = {"automatic": "0", "low": "1"}
    if args[0] not in levels:
        log_error("Usage: cx cpu-gov [automatic|low]")
        return 2
    return subprocess.call(["sudo", "pmset", "-a", "lowpowermode", levels[args[0]]])


def builtin_mac_clipboard(args):
    if "--capture" in args:
        text = corex_macos.output("pbpaste")
        if text:
            save_mac_clipboard(text)
        return
    if "--clear" in args:
        MAC_CLIPBOARD_FILE.unlink(missing_ok=True)
        return
    try:
        entries = json.loads(MAC_CLIPBOARD_FILE.read_text())
    except (OSError, ValueError):
        entries = []
    if not entries:
        log_info("No CoreX clipboard history. Run cx clip-hist --capture to save the current pasteboard.")
        return
    if not sys.stdin.isatty():
        log_error("Clipboard history selection requires a terminal.")
        return
    rows = [f"{i}\t{entry.encode('unicode_escape').decode()[:120]}" for i, entry in enumerate(entries)]
    selected = run_fzf(rows, prompt="Clipboard history > ", extra_args=["--delimiter=\t", "--with-nth=2.."])
    if selected:
        copy_to_clipboard(entries[int(selected[0].split("\t", 1)[0])])


def builtin_mac_snapshots():
    snapshots = [
        snapshot for snapshot in corex_macos.output("tmutil", "listlocalsnapshots", "/").splitlines()
        if snapshot.startswith("com.apple.")
    ]
    if not snapshots:
        log_info("No local Time Machine or macOS update snapshots were found.")
        return
    if not sys.stdin.isatty():
        print("\n".join(snapshots))
        return
    selected = run_fzf(snapshots, prompt="APFS snapshot > ")
    if selected:
        print(selected[0])
        print("To restore files from Time Machine snapshots, use the Time Machine browser.")


def builtin_mac_vulkan():
    homes = (
        Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")),
        Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")),
        Path("/etc"), Path("/usr/local/etc"), Path("/usr/local/share"),
        Path("/opt/homebrew/etc"), Path("/opt/homebrew/share"), Path("/usr/share"),
    )
    manifests = sorted({p for home in homes for p in (home / "vulkan").glob("*/*.json")})
    for manifest in manifests:
        print(manifest)
    if not manifests:
        log_info("No Vulkan layer or driver manifests found in the standard macOS loader paths.")
    if shutil.which("vulkaninfo"):
        subprocess.run(["vulkaninfo", "--summary"])


def mac_platform_builtins():
    return {
        "mac-volume", "mac-native", "mac-snapshots", "mac-power", "mac-wifi-scan",
        "mac-clipboard", "mac-trash", "mac-vulkan", "mac-edid", "mac-metal-hud",
        "mac-resample", "mac-perf", "ollama-start", "comfy-stop", "mac-display", "mac-noise-gate",
    }


def dispatch_mac_builtin(name, args, cfg):
    if name == "mac-native":
        if not args or args[0] not in ("extend", "mirror", "audio-latency", "metal-benchmark"):
            return 2
        result = run_mac_native(args)
        return result.returncode if result else 1
    if name == "mac-display":
        if not args:
            return subprocess.call(["system_profiler", "SPDisplaysDataType"])
        result = run_mac_native(["refresh-rate", *args])
        return result.returncode if result else 1
    if name == "mac-noise-gate":
        if len(args) != 2:
            print("Usage: cx noise-gate input.wav output.wav")
            return 0 if not args else 2
        source, target = (str(Path(arg).resolve()) for arg in args)
        return subprocess.call(["ffmpeg", "-n", "-i", source, "-af", "agate=threshold=0.025:ratio=4", target])
    if name == "mac-wifi-scan":
        return builtin_mac_wifi(["list"])
    if name == "mac-volume":
        if not args:
            return subprocess.call(["osascript", "-e", "get volume settings"])
        if len(args) != 1 or not re.fullmatch(r"[0-9]{1,3}", args[0]) or int(args[0]) > 100:
            log_error("Usage: cx pw-volume [0–100]")
            return 2
        return subprocess.call(["osascript", "-e", f"set volume output volume {int(args[0])}"])
    if name == "mac-power":
        return builtin_mac_power(args)
    if name == "mac-snapshots":
        builtin_mac_snapshots()
    elif name == "mac-clipboard":
        builtin_mac_clipboard(args)
    elif name == "mac-trash":
        trash = Path.home() / ".Trash"
        if not trash.exists():
            log_info("No startup disk Trash folder found.")
            return 0
        for item in trash.iterdir():
            if item.is_dir() and not item.is_symlink():
                shutil.rmtree(item)
            else:
                item.unlink()
        log_success("Startup disk Trash emptied.")
    elif name == "mac-vulkan":
        builtin_mac_vulkan()
    elif name == "mac-edid":
        registry = corex_macos.output("ioreg", "-l", "-w", "0")
        edids = sorted(set(re.findall(r'"IODisplayEDID"\s*=\s*<([0-9a-fA-F]+)>', registry)))
        if not edids:
            log_info("The display driver did not publish raw EDID. Showing system display information.")
            return subprocess.call(["system_profiler", "SPDisplaysDataType"])
        for edid in edids:
            print(edid)
    elif name == "mac-metal-hud":
        if not args:
            print("Usage: cx mangohud-config /path/to/metal-executable [args...]")
            return 0
        return subprocess.call(args, env={**os.environ, "MTL_HUD_ENABLED": "1"})
    elif name == "mac-resample":
        if not args:
            print("Usage: cx audio-resample-bench input.wav [output-sample-rate]")
            return 0
        rate = args[1] if len(args) > 1 else "48000"
        if not re.fullmatch(r"[1-9][0-9]{0,5}", rate):
            log_error("Expected a positive sample rate in Hz.")
            return 2
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            start = time.monotonic()
            code = subprocess.call(["afconvert", "-f", "WAVE", "-d", f"LEI16@{rate}",
                                    str(Path(args[0]).resolve()), f"{directory}/output.wav"])
            if code == 0:
                print(f"Converted to {rate} Hz in {time.monotonic() - start:.3f} seconds.")
            return code
    elif name == "mac-perf":
        if not args:
            print("Usage: cx perf-stat command [args...]")
            return 0
        return subprocess.call(["/usr/bin/time", "-l", "--", *args])
    elif name == "ollama-start":
        if corex_macos.output("ollama", "list"):
            log_info("Ollama is already running.")
        else:
            log_path = STATE_FILE.with_name("ollama.log")
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a") as handle:
                subprocess.Popen(["ollama", "serve"], stdin=subprocess.DEVNULL, stdout=handle,
                                 stderr=subprocess.STDOUT, start_new_session=True)
            log_info(f"Started Ollama in the background. Log: {log_path}")
    elif name == "comfy-stop":
        listeners = corex_macos.output("lsof", "-t", f"-iTCP:{cfg.comfyui_port}", "-sTCP:LISTEN")
        stopped = False
        for pid in listeners.splitlines():
            if not pid.isdecimal() or int(pid) < 2:
                continue
            command = corex_macos.output("ps", "-ww", "-p", pid, "-o", "command=")
            cwd = corex_macos.output("lsof", "-a", "-p", pid, "-d", "cwd", "-Fn")
            if "main.py" in command and f"n{cfg.comfyui_path.resolve()}" in cwd.splitlines():
                os.kill(int(pid), signal.SIGTERM)
                stopped = True
        if not stopped:
            log_error("No ComfyUI listener matched the configured directory and port.")
            return 1
    return 0
