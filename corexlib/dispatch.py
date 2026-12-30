"""Built-in action dispatch."""

from pathlib import Path
from typing import List
from typing import Optional
import subprocess

from . import settings
from .config import CoreXConfig, get_default_editor
from .style import Style, log_error, log_info, log_success, log_warn

def dispatch_builtin(name: str, cfg: CoreXConfig, dry_run: bool = False, extra_args: Optional[List[str]] = None):
    args = extra_args or []

    if name in ("doctor", "test-all", "health-check"):
        from .doctor import builtin_doctor
        auto_install = ("-y" in args or "--yes" in args)
        return builtin_doctor(cfg, dry_run=dry_run, auto_install=auto_install)

    if dry_run:
        print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} Built-in action: cx __builtin {name} {' '.join(args)}".strip())
        return

    from .mac_actions import mac_platform_builtins
    if settings.IS_MACOS and name in mac_platform_builtins():
        from .mac_actions import dispatch_mac_builtin
        try:
            return dispatch_mac_builtin(name, args, cfg)
        except (OSError, subprocess.SubprocessError) as exc:
            log_error(str(exc))
            return 1

    if name == "bg":
        from .background import builtin_bg
        return builtin_bg(args, cfg.source_path)
    elif name == "custom":
        from .profiles import builtin_custom
        return builtin_custom(cfg, args)
    elif name == "builder":
        from .builder import builtin_builder
        builtin_builder(cfg, extra_args=args)
    elif name in ("ask", "ai", "ai-copilot", "copilot"):
        from .ai import builtin_ai_ask
        q = " ".join(args) if args else None
        builtin_ai_ask(q, cfg)
    elif name in ("models", "model", "ai-models"):
        from .ai import builtin_model_chooser
        builtin_model_chooser(cfg, extra_args=args)
    elif name == "comfy-boot":
        from .ai import builtin_comfy_boot
        builtin_comfy_boot(cfg, dry_run=dry_run, extra_args=args)
    elif name == "ollama-ps":
        from .ai import builtin_ollama_ps
        builtin_ollama_ps(cfg)
    elif name == "ollama-drop":
        from .ai import builtin_ollama_drop
        builtin_ollama_drop(cfg)
    elif name == "model-symlink":
        from .ai import builtin_model_symlink
        builtin_model_symlink(cfg)
    elif name == "stream-yt":
        from .media import builtin_stream_yt
        q = " ".join(args) if args else None
        builtin_stream_yt(video=False, query=q, dry_run=dry_run)
    elif name == "stream-video":
        from .media import builtin_stream_yt
        q = " ".join(args) if args else None
        builtin_stream_yt(video=True, query=q, dry_run=dry_run)
    elif name == "stream-radio":
        from .radio import builtin_stream_radio
        builtin_stream_radio(extra_args=extra_args)
    elif name in ("now-playing", "song", "np"):
        from .media import builtin_now_playing
        builtin_now_playing(extra_args=extra_args)
    elif name.startswith("rip-audio"):
        from .media import builtin_rip_audio
        fmt = "opus" if "opus" in name else "flac"
        builtin_rip_audio(fmt=fmt, dry_run=dry_run)
    elif name == "trim-video":
        from .media import builtin_trim_video
        builtin_trim_video()
    elif name == "make-gif":
        from .media import builtin_make_gif
        builtin_make_gif()
    elif name == "pw-devices":
        from .media import builtin_pw_devices
        builtin_pw_devices()
    elif name == "pw-volume":
        from .media import builtin_pw_volume
        builtin_pw_volume()
    elif name == "fkill":
        from .system import builtin_fkill
        flt = args[0] if args else None
        builtin_fkill(filter_term=flt)
    elif name == "snap-fzf":
        from .system import builtin_snap_fzf
        builtin_snap_fzf()
    elif name == "my-ip":
        from .network import builtin_my_ip
        builtin_my_ip()
    elif name in ("speedtest", "speed-check"):
        from .network import builtin_speedtest
        builtin_speedtest(extra_args=args)
    elif name == "port-audit":
        from .network import builtin_port_audit
        builtin_port_audit()
    elif name == "serve-dir":
        from .network import builtin_serve_dir
        builtin_serve_dir()
    elif name == "docker-fzf":
        from .devtools import builtin_docker_fzf
        builtin_docker_fzf()
    elif name == "url-short":
        from .network import builtin_url_short
        target = args[0] if args else None
        builtin_url_short(target)
    elif name == "calc":
        from .daily import builtin_calc
        expr = " ".join(args) if args else None
        builtin_calc(expr)
    elif name == "timer":
        from .daily import builtin_timer
        dur = args[0] if args else None
        builtin_timer(dur)
    elif name == "stopwatch":
        from .daily import builtin_stopwatch
        builtin_stopwatch()
    elif name == "notes":
        from .daily import builtin_notes
        t = " ".join(args) if args else None
        builtin_notes(cfg, title=t)
    elif name == "todo":
        from .daily import builtin_todo
        builtin_todo(cfg)
    elif name == "sys-info":
        from .system import builtin_sys_info
        builtin_sys_info()
    elif name in ("sys-update", "update"):
        from .system import builtin_sys_update
        builtin_sys_update(cfg, extra_args=args)
    elif name in ("fetch", "corex-fetch"):
        from .system import builtin_fetch
        builtin_fetch()
    elif name in ("type-test", "typing", "type"):
        from .toys import builtin_type_test
        builtin_type_test()
    elif name == "snake":
        from .toys import builtin_snake
        builtin_snake()
    elif name in ("quote", "zen"):
        from .daily import builtin_quote
        builtin_quote(extra_args=args)
    elif name == "clock":
        from .toys import builtin_clock
        builtin_clock()
    elif name in ("matrix", "cmatrix"):
        from .toys import builtin_matrix
        builtin_matrix(extra_args=args)
    elif name in ("bonsai", "tree"):
        from .toys import builtin_bonsai
        builtin_bonsai(extra_args=args)
    elif name in ("share", "upload", "paste"):
        from .network import builtin_share
        builtin_share(target=args[0] if args else None, extra_args=args[1:] if len(args) > 1 else [])
    elif name in ("disks", "disk", "df"):
        from .system import builtin_disks
        builtin_disks(extra_args=args)
    elif name in ("audio-test", "sound-test"):
        from .media import builtin_audio_test
        builtin_audio_test(extra_args=args)
    elif name in ("sensors", "thermals"):
        from .system import builtin_sensors
        builtin_sensors(extra_args=args)
    elif name in ("colors", "palette", "colortest"):
        from .daily import builtin_colors
        builtin_colors(extra_args=args)
    elif name in ("stats", "top", "telemetry"):
        from .discovery import builtin_stats
        builtin_stats(cfg, extra_args=args)
    elif name in ("find", "search", "lookup"):
        from .discovery import builtin_find
        q = args[0] if args else ""
        builtin_find(cfg, query=q, extra_args=args[1:] if len(args) > 1 else [])
    elif name == "export":
        from .profiles import builtin_export
        targets = [arg for arg in args if arg != "--full"]
        builtin_export(cfg, target_path=targets[0] if targets else None, full="--full" in args)
    elif name == "import":
        from .profiles import builtin_import
        src = args[0] if args else None
        return builtin_import(cfg, source_path=src)
    elif name in ("install-desktop", "desktop"):
        from .integrations import builtin_install_desktop
        builtin_install_desktop()
    elif name in ("integrations", "wm", "hyprland", "sway", "i3"):
        from .integrations import builtin_integrations
        builtin_integrations()
    elif name in ("upgrade", "update-self", "self-update"):
        from .integrations import builtin_upgrade
        return builtin_upgrade(dry_run=dry_run)
    elif name == "irq-top":
        from .system import builtin_irq_top
        builtin_irq_top()
    elif name == "oom-score":
        from .system import builtin_oom_score
        builtin_oom_score()
    elif name == "ram-breakdown":
        from .system import builtin_ram_breakdown
        builtin_ram_breakdown()
    elif name == "hugepages-toggle":
        from .system import builtin_hugepages_toggle
        builtin_hugepages_toggle()
    elif name == "socket-summary":
        from .network import builtin_socket_summary
        builtin_socket_summary()
    elif name == "kmod-fzf":
        from .system import builtin_kmod_fzf
        builtin_kmod_fzf()
    elif name == "vk-layers":
        from .system import builtin_vk_layers
        builtin_vk_layers()
    elif name == "regex-test":
        from .devtools import builtin_regex_test
        builtin_regex_test()
    elif name == "semver-bump":
        from .devtools import builtin_semver_bump
        builtin_semver_bump()
    elif name == "mtu-bench":
        from .network import builtin_mtu_bench
        builtin_mtu_bench()
    elif name == "pw-link-fzf":
        from .media import builtin_pw_link_fzf
        builtin_pw_link_fzf()
    elif name == "port-forward":
        from .network import builtin_port_forward
        builtin_port_forward()
    elif name == "get-editor":
        print(get_default_editor(cfg))
    elif name == "sens-watch":
        subprocess.run(["watch", "-n", "1", "sensors 2>/dev/null; echo; nvidia-smi --query-gpu=temperature.gpu,power.draw --format=csv,noheader 2>/dev/null"])
    elif name == "gpu-clock":
        subprocess.run(["sudo", "nvidia-smi", "-pm", "1"])
        log_success("Nvidia Persistence Mode Enabled.")
    elif name == "cpu-turboboost":
        p_intel = Path("/sys/devices/system/cpu/intel_pstate/no_turbo")
        p_amd = Path("/sys/devices/system/cpu/cpufreq/boost")
        if p_intel.exists():
            cur = p_intel.read_text().strip()
            new_val = "0" if cur == "1" else "1"
            subprocess.run(f"echo {new_val} | sudo tee {p_intel}", shell=True)
            log_success(f"Turbo Boost set to {'Enabled' if new_val == '0' else 'Disabled'}")
        elif p_amd.exists():
            cur = p_amd.read_text().strip()
            new_val = "1" if cur == "0" else "0"
            subprocess.run(f"echo {new_val} | sudo tee {p_amd}", shell=True)
            log_success(f"AMD Core Boost set to {'Enabled' if new_val == '1' else 'Disabled'}")
        else:
            log_warn("No Turbo Boost hardware control found.")
    elif name == "mon-res":
        subprocess.run(["hyprctl", "monitors"])
    elif name.startswith("mon-preset"):
        log_info(f"Applying monitor preset: {name}")
    elif name == "game-mode":
        subprocess.run("echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor", shell=True)
        log_success("Game Mode Activated: CPU governor set to performance.")
    elif name in ("wifi", "wlan", "wifi-manager", "wifi-scan"):
        from .network import builtin_wifi
        return builtin_wifi(extra_args=args)
    elif name in ("proc", "process", "procs", "ps-inspect"):
        from .processes import builtin_proc
        builtin_proc(extra_args=args)
    elif name in ("media-info", "mediainfo", "media", "ffprobe-info"):
        from .media import builtin_media_info
        tgt = args[0] if args and not args[0].startswith("-") else None
        ext = args[1:] if tgt and len(args) > 1 else args
        builtin_media_info(target_file=tgt, extra_args=ext)
    else:
        log_warn(f"Built-in {name} not implemented.")
