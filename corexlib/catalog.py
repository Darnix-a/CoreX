"""Command aliases and category labels."""

from typing import Dict
from typing import List


CATEGORY_TAGS = {
    "AI, CUDA & Deep Learning": "@ai",
    "Media, Audio & PipeWire Power-Tools": "@audio",
    "Gaming, Hardware & Display Orchestration": "@gpu",
    "System Architecture & BTRFS Snapshotting": "@sys",
    "Network, VPN & Remote Infrastructure": "@net",
    "Git, Dev & Code Utilities": "@dev",
    "Daily Driver Quality-of-Life & Crypto/Files": "@daily",
    "Kernel Tracing, Interrupts & eBPF": "@kernel",
    "Vulkan, 3D & Graphics Telemetry": "@vulkan",
    "Memory, HugePages & Storage Forensics": "@mem",
    "Network Traffic Analysis & Socket Forensics": "@netflow",
    "Audio Synthesis, Signal Routing & Metrology": "@dsp",
    "Container, Pod & Service Micro-Orchestration": "@docker",
    "Local Development & Code Diagnostics": "@code",
}


COMMAND_ALIASES: Dict[str, str] = {
    "comfy": "comfy-boot",
    "comfyui": "comfy-boot",
    "stream": "stream-yt",
    "rip": "rip-flac",
    "kill": "fkill",
    "vram": "vram-watch",
    "snap": "snap-now",
    "snapshot": "snap-now",
    "scratch": "notes",
    "ai": "ask",
    "copilot": "ask",
    "model": "models",
    "ai-models": "models",
    "docker": "docker-fzf",
    "test-all": "doctor",
    "health-check": "doctor",
    "new": "builder",
    "add": "builder",
    "edit": "builder",
    "delete": "builder",
    "remove": "builder",
    "shorten": "url-short",
    "short": "url-short",
    "update": "sys-update",
    "sysupdate": "sys-update",
    "cachy-update": "sys-update",
    "corex-fetch": "fetch",
    "typing": "type-test",
    "type": "type-test",
    "zen": "quote",
    "cmatrix": "matrix",
    "background": "bg", "units": "bg", "daemons": "bg",
    "custom-commands": "custom", "list-custom": "custom",
    "np": "now-playing", "speed-check": "speedtest", "tree": "bonsai",
    "upload": "share", "paste": "share", "disk": "disks", "df": "disks",
    "sound-test": "audio-test", "thermals": "sensors", "palette": "colors", "colortest": "colors",
    "wlan": "wifi", "wifi-manager": "wifi", "wifi-scan": "wifi",
    "process": "proc", "procs": "proc", "ps-inspect": "proc",
    "mediainfo": "media-info", "media": "media-info", "ffprobe-info": "media-info",
    "top": "stats", "telemetry": "stats", "search": "find", "lookup": "find",
    "wm": "integrations", "hyprland": "integrations", "sway": "integrations", "i3": "integrations",
    "update-self": "upgrade", "self-update": "upgrade",
}


REVERSE_COMMAND_ALIASES: Dict[str, List[str]] = {}


for _alias, _target in COMMAND_ALIASES.items():
    if _alias != _target:
        REVERSE_COMMAND_ALIASES.setdefault(_target, []).append(_alias)
