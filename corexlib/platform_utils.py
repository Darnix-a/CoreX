"""Platform-neutral command, package and clipboard helpers."""

from pathlib import Path
from typing import Dict
from typing import Optional
from typing import Tuple
import json
import shlex
import shutil
import subprocess
import sys

from . import macos_native as corex_macos
from . import settings
from .settings import COREX_EXECUTABLE, MAC_CLIPBOARD_FILE

# ---------------------------------------------------------------------------
# Cross-Distribution Package Management & System Detection
# ---------------------------------------------------------------------------
def detect_package_manager() -> Tuple[Optional[str], Optional[str], Optional[str], str]:
    """
    Detects the active package manager and returns:
    (pm_name, install_cmd_prefix, update_cmd, distro_family)
    Supports Arch, Debian/Ubuntu, Fedora/RHEL, openSUSE, Alpine, Void.
    """
    if settings.IS_MACOS:
        brew = shutil.which("brew")
        if brew:
            brew = shlex.quote(brew)
            return "brew", f"{brew} install", f"{brew} update && {brew} upgrade", "macos"
        return None, None, None, "macos"
    if shutil.which("paru"):
        return "paru", "paru -Sy --needed", "paru -Syu", "arch"
    if shutil.which("yay"):
        return "yay", "yay -Sy --needed", "yay -Syu", "arch"
    if shutil.which("pacman"):
        return "sudo pacman", "sudo pacman -Sy --needed", "sudo pacman -Syu", "arch"
    if shutil.which("dnf5"):
        return "sudo dnf5", "sudo dnf5 install -y", "sudo dnf5 upgrade", "fedora"
    if shutil.which("dnf"):
        return "sudo dnf", "sudo dnf install -y", "sudo dnf upgrade", "fedora"
    if shutil.which("apt-get"):
        return "sudo apt-get", "sudo apt-get install -y", "sudo apt-get update && sudo apt-get upgrade -y", "debian"
    if shutil.which("apt"):
        return "sudo apt", "sudo apt install -y", "sudo apt update && sudo apt upgrade -y", "debian"
    if shutil.which("zypper"):
        return "sudo zypper", "sudo zypper install -y", "sudo zypper update", "suse"
    if shutil.which("apk"):
        return "sudo apk", "sudo apk add", "sudo apk upgrade", "alpine"
    if shutil.which("xbps-install"):
        return "sudo xbps-install", "sudo xbps-install -S", "sudo xbps-install -Su", "void"
    return None, None, None, "unknown"


def get_package_map(distro: str = "") -> Dict[str, Optional[str]]:
    """Returns mapping from binary name to package name tailored to the target distribution."""
    if not distro:
        _, _, _, distro = detect_package_manager()

    if distro == "macos":
        return {
            "aria2c": "aria2", "brew": None, "docker": "docker", "ffprobe": "ffmpeg",
            "python3": "python", "qrencode": "qrencode", "smartctl": "smartmontools",
            "sqlite3": "sqlite", "vulkaninfo": "vulkan-tools", "wg": "wireguard-tools",
            "wg-quick": "wireguard-tools", "zbarimg": "zbar",
            "afconvert": None, "afplay": None, "arp": None, "crontab": None, "diskutil": None,
            "dscacheutil": None, "ifconfig": None, "ioreg": None, "launchctl": None,
            "log": None, "lsof": None, "md5": None, "memory_pressure": None,
            "ndp": None, "netstat": None, "nettop": None, "networksetup": None,
            "open": None, "osascript": None, "pbcopy": None, "pbpaste": None,
            "pfctl": None, "pmset": None, "powermetrics": None, "route": None,
            "screencapture": None, "sysctl": None, "system_profiler": None, "tmutil": None,
            "vm_stat": None, "xcrun": None, "zprint": None,
        }

    return {
        "aria2c": "aria2",
        "arp-scan": "arp-scan",
        "btrfs": "btrfs-progs",
        "curl": "curl",
        "demucs": "demucs",
        "dive": "dive",
        "cava": "cava",
        "conntrack": "conntrack-tools" if distro != "debian" else "conntrack",
        "docker": "docker.io" if distro == "debian" else "docker",
        "docker-compose": "docker-compose-v2" if distro == "debian" else "docker-compose",
        "duperemove": "duperemove",
        "dust": "dust",
        "easyeffects": "easyeffects",
        "ffmpeg": "ffmpeg",
        "fzf": "fzf",
        "gamescope": "gamescope",
        "git": "git",
        "glmark2": "glmark2",
        "htop": "htop",
        "iotop": "iotop",
        "ip": "iproute2",
        "jq": "jq",
        "kubectl": "kubectl",
        "mpv": "mpv",
        "mtr": "mtr",
        "ncdu": "ncdu",
        "nethogs": "nethogs",
        "nmap": "nmap",
        "nvidia-smi": "nvidia-utils" if distro == "arch" else "nvidia-utils",
        "ollama": "ollama",
        "paplay": "libpulse" if distro == "arch" else "pulseaudio-utils",
        "perf": "perf" if distro == "arch" else "linux-tools-common",
        "pipewire": "pipewire",
        "podman": "podman",
        "pw-link": "pipewire" if distro == "arch" else "pipewire-bin",
        "python3": "python" if distro == "arch" else "python3",
        "qrencode": "qrencode",
        "sensors": "lm-sensors" if distro == "debian" else "lm_sensors",
        "skopeo": "skopeo",
        "smartctl": "smartmontools",
        "snapper": "snapper",
        "speedtest-cli": "speedtest-cli",
        "sqlite3": "sqlite3" if distro == "debian" else "sqlite",
        "ss": "iproute2",
        "sysctl": "procps" if distro == "debian" else "procps-ng",
        "tcpdump": "tcpdump",
        "tokei": "tokei",
        "vulkaninfo": "vulkan-tools",
        "wireguard-tools": "wireguard-tools",
        "wireplumber": "wireplumber",
        "wl-copy": "wl-clipboard",
        "wpctl": "wireplumber",
        "xclip": "xclip",
        "xxd": "xxd",
        "yt-dlp": "yt-dlp",
        "zbarimg": "zbar",
    }


def get_install_hint(pkg: str) -> str:
    """Returns a tailored install command for the current distribution."""
    _, inst, _, distro = detect_package_manager()
    pkg_map = get_package_map(distro)
    actual_pkg = pkg_map.get(pkg, pkg)
    if actual_pkg is None:
        return {
            "brew": "Install Homebrew from https://brew.sh",
            "xcrun": "Install the Xcode Command Line Tools with xcode-select --install",
        }.get(pkg, f"{pkg} ships with macOS")
    if inst:
        return f"{inst} {actual_pkg}"
    return f"Install {actual_pkg} via your package manager"


def clipboard_commands():
    if settings.IS_MACOS:
        return [["pbcopy"]]
    return [["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "-b"]]


def save_mac_clipboard(text: str):
    import tempfile

    if not text or len(text) > 65536:
        return
    try:
        entries = json.loads(MAC_CLIPBOARD_FILE.read_text())
    except (OSError, ValueError):
        entries = []
    try:
        MAC_CLIPBOARD_FILE.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", dir=MAC_CLIPBOARD_FILE.parent, delete=False) as handle:
            pending = Path(handle.name)
            try:
                json.dump([text] + [entry for entry in entries[:50] if entry != text][:49], handle)
                handle.flush()
                pending.replace(MAC_CLIPBOARD_FILE)
            finally:
                pending.unlink(missing_ok=True)
    except OSError:
        pass


def copy_to_clipboard(text: str) -> bool:
    for cmd in clipboard_commands():
        if shutil.which(cmd[0]):
            try:
                subprocess.run(cmd, input=text.encode("utf-8"), check=True, timeout=2.0)
            except (OSError, subprocess.SubprocessError):
                continue
            if settings.IS_MACOS:
                save_mac_clipboard(text)
            return True
    return False


def send_notification(title: str, message: str):
    if settings.IS_MACOS:
        subprocess.run(
            ["osascript", "-e", "on run argv", "-e",
             "display notification (item 2 of argv) with title (item 1 of argv)",
             "-e", "end run", title, message], check=False,
        )
    elif shutil.which("notify-send"):
        subprocess.run(["notify-send", "-a", "CoreX", title, message], check=False)


def uptime_seconds() -> Optional[float]:
    if settings.IS_MACOS:
        return corex_macos.uptime_seconds()
    try:
        return float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return None


def os_name() -> str:
    if settings.IS_MACOS:
        return f"macOS {corex_macos.output('sw_vers', '-productVersion')}".strip()
    try:
        for line in Path("/etc/os-release").read_text().splitlines():
            if line.startswith("PRETTY_NAME="):
                return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return "Linux"


def self_command(config_path: Optional[Path] = None) -> str:
    args = [sys.executable, str(COREX_EXECUTABLE)]
    if config_path:
        args += ["--config", str(config_path)]
    return shlex.join(args)


def open_url(url: str):
    opener = shutil.which("open" if settings.IS_MACOS else "xdg-open")
    if opener:
        subprocess.Popen([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
