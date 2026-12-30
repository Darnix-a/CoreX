"""Media actions, playback, audio and codec inspection."""

from pathlib import Path
from typing import Any
from typing import Dict
from typing import List
from typing import Optional
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time

from . import macos_native as corex_macos
from . import settings
from .fzf import run_fzf
from .platform_utils import copy_to_clipboard, get_install_hint, self_command, send_notification
from .style import Style, box_footer, box_header, log_error, log_info, log_step, log_success, log_warn

def builtin_stream_yt(video: bool = False, query: Optional[str] = None, dry_run: bool = False):
    if not shutil.which("yt-dlp") or not shutil.which("mpv"):
        log_error("yt-dlp and mpv are required for stream-yt.")
        return

    q = query
    if not q:
        if not sys.stdin.isatty():
            return
        print(f"{Style.CYAN}{Style.BOLD}Search YouTube:{Style.RESET} ", end="", flush=True)
        try:
            q = input().strip()
        except (KeyboardInterrupt, EOFError):
            return
    if not q:
        return

    if q.startswith("http://") or q.startswith("https://"):
        cmd = ["mpv"] + (["--hwdec=auto"] if video else ["--no-video", "--ytdl-format=bestaudio/best"]) + [q]
        if dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} {' '.join(cmd)}")
        else:
            subprocess.run(cmd)
        return

    log_info(f"Searching YouTube for '{q}'...")
    res = subprocess.run(
        ["yt-dlp", "--flat-playlist", "--default-search", "ytsearch25", "--print", "%(id)s\t%(duration_string)s\t%(uploader)s\t%(title)s", q],
        capture_output=True,
        text=True,
    )
    lines = [l.strip() for l in res.stdout.strip().splitlines() if l.strip()]
    if not lines:
        log_warn("No results found.")
        return

    fzf_items = []
    for l in lines:
        parts = l.split("\t")
        vid_id = parts[0]
        dur = parts[1] if len(parts) > 1 and parts[1] != "NA" else "--:--"
        up = parts[2] if len(parts) > 2 else "Unknown"
        title = parts[3] if len(parts) > 3 else "Untitled"
        fzf_items.append(f"https://www.youtube.com/watch?v={vid_id}\t{dur:<8}\t{up:<22}\t{title}")

    extra = [
        "--delimiter=\t",
        "--with-nth=2,3,4",
        "--header=ENTER: Play Stream | CTRL-Y: Copy URL",
        f"--bind=ctrl-y:execute-silent({self_command()} __copy {{1}})",
    ]

    selected = run_fzf(fzf_items, prompt="stream > ", extra_args=extra)
    if not selected:
        return

    url = selected[0].split("\t")[0]
    title = selected[0].split("\t")[-1]
    log_success(f"Streaming: {title}")
    cmd = ["mpv"] + (["--hwdec=auto"] if video else ["--no-video", "--ytdl-format=bestaudio/best"]) + [url]
    if dry_run:
        print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} {' '.join(cmd)}")
    else:
        subprocess.run(cmd)


def get_now_playing() -> Optional[Dict[str, Any]]:
    """Detects currently playing track from CoreX Radio IPC, MPRIS (playerctl), or MPV sockets."""
    # 1. Check CoreX Radio mpv socket
    sock_path = "/tmp/corex-radio.sock"
    if os.path.exists(sock_path):
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(1.5)
            s.connect(sock_path)
            sf = s.makefile("r", encoding="utf-8")

            s.sendall(json.dumps({"command": ["get_property", "metadata"], "request_id": 1}).encode("utf-8") + b"\n")
            meta = {}
            while True:
                line = sf.readline()
                if not line:
                    break
                obj = json.loads(line)
                if obj.get("request_id") == 1:
                    meta = obj.get("data", {}) or {}
                    break

            s.sendall(json.dumps({"command": ["get_property", "media-title"], "request_id": 2}).encode("utf-8") + b"\n")
            media_title = ""
            while True:
                line = sf.readline()
                if not line:
                    break
                obj = json.loads(line)
                if obj.get("request_id") == 2:
                    media_title = str(obj.get("data", "") or "")
                    break

            s.sendall(json.dumps({"command": ["get_property", "pause"], "request_id": 3}).encode("utf-8") + b"\n")
            paused = False
            while True:
                line = sf.readline()
                if not line:
                    break
                obj = json.loads(line)
                if obj.get("request_id") == 3:
                    paused = bool(obj.get("data", False))
                    break
            s.close()

            icy_title = meta.get("icy-title") or meta.get("title") or media_title
            station_name = meta.get("icy-name", "CoreX Radio")
            if not icy_title or icy_title.lower() in ("mp3", "aac", "ogg", "stream", "live", "groovesalad-128-mp3", "dronezone-128-mp3", "defcon-128-mp3"):
                icy_title = station_name

            artist, title = "", icy_title
            if " - " in icy_title:
                parts = icy_title.split(" - ", 1)
                artist = parts[0].strip()
                title = parts[1].strip()

            return {
                "source": "CoreX Radio Stream",
                "player": "mpv",
                "artist": artist,
                "title": title,
                "album": station_name,
                "genre": meta.get("icy-genre", ""),
                "bitrate": f"{meta.get('icy-br')} kbps" if meta.get("icy-br") else "",
                "status": "Paused" if paused else "Playing",
                "raw": icy_title,
            }
        except Exception:
            pass

    if settings.IS_MACOS:
        for app in ("Music", "Spotify"):
            if not corex_macos.output("pgrep", "-x", app):
                continue
            script = f"""
tell application "{app}"
    if player state is stopped then return ""
    set trackName to name of current track
    set trackArtist to artist of current track
    set trackAlbum to album of current track
    return (player state as text) & linefeed & trackName & linefeed & trackArtist & linefeed & trackAlbum
end tell
"""
            lines = corex_macos.output("osascript", "-e", script, timeout=4).split("\n", 3)
            if len(lines) >= 3:
                status, title, artist = lines[:3]
                return {
                    "source": f"macOS ({app})", "player": app, "artist": artist, "title": title,
                    "album": lines[3] if len(lines) == 4 else "", "genre": "", "bitrate": "",
                    "status": status.title(), "raw": f"{artist} - {title}" if artist else title,
                }

    # Check Linux MPRIS players via playerctl.
    if not settings.IS_MACOS and shutil.which("playerctl"):
        try:
            res = subprocess.run(
                ["playerctl", "-a", "metadata", "--format", "{{status}}|{{playerName}}|{{artist}}|{{title}}|{{album}}"],
                capture_output=True,
                text=True,
                timeout=1.2,
            )
            lines = [l.strip() for l in res.stdout.strip().splitlines() if l.strip()]
            if lines:
                playing = [l for l in lines if l.startswith("Playing")]
                chosen = playing[0] if playing else lines[0]
                parts = chosen.split("|")
                status = parts[0] if len(parts) > 0 else "Playing"
                player = parts[1] if len(parts) > 1 else "Player"
                artist = parts[2] if len(parts) > 2 else ""
                title = parts[3] if len(parts) > 3 else ""
                album = parts[4] if len(parts) > 4 else ""
                raw = f"{artist} - {title}" if (artist and title) else (title or artist)
                if raw:
                    return {
                        "source": f"MPRIS ({player.capitalize()})",
                        "player": player,
                        "artist": artist,
                        "title": title,
                        "album": album,
                        "genre": "",
                        "bitrate": "",
                        "status": status,
                        "raw": raw,
                    }
        except Exception:
            pass

    return None


def builtin_now_playing(extra_args: Optional[List[str]] = None):
    """Inspects currently playing song from CoreX Radio stream, Spotify, browser or playerctl."""
    args = extra_args or []
    short_mode = "--short" in args or "-s" in args
    notify_mode = "--notify" in args or "-n" in args
    follow_mode = "--follow" in args or "-f" in args
    no_copy = "--no-copy" in args

    if follow_mode:
        print(f"{Style.CYAN}📡 Monitoring track changes live (Press Ctrl+C to quit)...{Style.RESET}\n")
        last_track = None
        try:
            while True:
                info = get_now_playing()
                if info:
                    cur = info["raw"]
                    if cur != last_track:
                        last_track = cur
                        status_sym = f"{Style.GREEN}▶{Style.RESET}" if info["status"] == "Playing" else f"{Style.YELLOW}⏸{Style.RESET}"
                        print(f" {status_sym} {Style.BOLD}{cur}{Style.RESET} {Style.DARK_GRAY}[{info['source']}]{Style.RESET}")
                        if notify_mode:
                            send_notification("Now Playing", cur)
                time.sleep(2.0)
        except KeyboardInterrupt:
            print("\nExited track monitor.")
            return

    info = get_now_playing()
    if not info:
        if short_mode:
            print("No media playing")
        else:
            log_warn("No supported active media streams detected.")
            print(f"  {Style.GRAY}Tip: Run {Style.BOLD}cx stream-radio{Style.RESET}{Style.GRAY} to tune into 48+ commercial-free streams!{Style.RESET}\n")
        return

    track_str = info["raw"]

    if short_mode:
        print(f"🎵 {track_str}")
        return

    status_color = Style.GREEN if info["status"] == "Playing" else Style.YELLOW
    status_sym = "● Playing" if info["status"] == "Playing" else "⏸ Paused"

    print(f"\n{box_header('CURRENTLY PLAYING SONG', color=Style.CYAN)}")
    if info["title"]:
        print(f"  • {Style.BOLD}Track Title:{Style.RESET}    {Style.BOLD}{info['title']}{Style.RESET}")
    if info["artist"]:
        print(f"  • {Style.BOLD}Artist:{Style.RESET}         {info['artist']}")
    if info["album"]:
        label = "Station:" if "Radio" in info["source"] else "Album:"
        print(f"  • {Style.BOLD}{label:<14}{Style.RESET} {info['album']}")
    if info["genre"]:
        print(f"  • {Style.BOLD}Genre:{Style.RESET}          {info['genre']}")
    if info["bitrate"]:
        print(f"  • {Style.BOLD}Bitrate:{Style.RESET}        {info['bitrate']}")
    print(f"  • {Style.BOLD}Playback:{Style.RESET}       {status_color}{status_sym}{Style.RESET} via {info['source']}")
    print(box_footer(color=Style.CYAN))

    if not no_copy:
        copied = copy_to_clipboard(track_str)
        if copied:
            log_success(f"Track copied to clipboard: '{track_str}'")

    if notify_mode:
        send_notification("Now Playing", track_str)


def builtin_rip_audio(fmt: str = "flac", dry_run: bool = False):
    vids = list(Path.cwd().glob("*.mp4")) + list(Path.cwd().glob("*.mkv")) + list(Path.cwd().glob("*.webm"))
    if not vids:
        log_warn("No video files (.mp4, .mkv, .webm) found in current directory.")
        return

    selected = run_fzf([v.name for v in vids], prompt=f"Select video(s) for {fmt.upper()} rip [TAB multi] > ", multi=True)
    if not selected:
        return

    for fname in selected:
        src = Path(fname)
        out = src.with_suffix(f".{fmt}")
        if fmt == "flac":
            cmd = ["ffmpeg", "-y", "-i", str(src), "-vn", "-c:a", "flac", "-sample_fmt", "s32", "-threads", "0", str(out)]
        else:
            cmd = ["ffmpeg", "-y", "-i", str(src), "-vn", "-c:a", "libopus", "-b:a", "160k", "-threads", "0", str(out)]

        log_step("Extracting", f"{src.name} -> {out.name}")
        if dry_run:
            print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} {' '.join(cmd)}")
        else:
            subprocess.run(cmd, check=False)
            log_success(f"Exported: {out.name}")


def builtin_trim_video():
    vids = [f.name for f in Path.cwd().iterdir() if f.suffix.lower() in [".mp4", ".mkv", ".webm", ".mov"]]
    if not vids:
        log_warn("No video files in current directory.")
        return

    sel = run_fzf(vids, prompt="Select video to trim > ")
    if not sel:
        return
    vid = sel[0]

    print(f"{Style.CYAN}Start timestamp (e.g. 00:01:30):{Style.RESET} ", end="", flush=True)
    start = input().strip()
    print(f"{Style.CYAN}End timestamp (e.g. 00:02:45):{Style.RESET} ", end="", flush=True)
    end = input().strip()

    if not start or not end:
        return
    out = f"trimmed_{vid}"
    cmd = ["ffmpeg", "-y", "-ss", start, "-to", end, "-i", vid, "-c", "copy", out]
    log_info(f"Trimming lossless stream: {vid} -> {out}...")
    subprocess.run(cmd)
    log_success(f"Saved: {out}")


def builtin_make_gif():
    vids = [f.name for f in Path.cwd().iterdir() if f.suffix.lower() in [".mp4", ".mkv", ".webm", ".mov"]]
    if not vids:
        log_warn("No video files in current directory.")
        return

    sel = run_fzf(vids, prompt="Select video for GIF > ")
    if not sel:
        return
    vid = sel[0]
    out = f"{Path(vid).stem}.gif"

    cmd = [
        "ffmpeg", "-y", "-i", vid,
        "-vf", "fps=15,scale=640:-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse",
        "-loop", "0", out,
    ]
    log_info(f"Generating palette-optimized GIF: {out}...")
    subprocess.run(cmd)
    log_success(f"Generated: {out}")


def builtin_pw_devices():
    res = subprocess.run(["wpctl", "status"], capture_output=True, text=True)
    if res.returncode != 0:
        log_error("WirePlumber not running.")
        return

    lines = res.stdout.splitlines()
    sinks = []
    in_sinks = False
    for line in lines:
        if "Sinks:" in line:
            in_sinks = True
            continue
        if in_sinks:
            if "Sources:" in line or "Filters:" in line or not line.strip():
                break
            match = re.search(r"(\*?)\s*(\d+)\.\s+(.*)", line)
            if match:
                is_curr, node_id, desc = match.groups()
                cur_tag = f"{Style.GREEN}[ACTIVE]{Style.RESET} " if is_curr else "         "
                sinks.append(f"{node_id}\t{cur_tag}{desc.strip()}")

    if not sinks:
        log_warn("No audio sinks detected.")
        return

    sel = run_fzf(sinks, prompt="Switch Default Audio Output > ", extra_args=["--delimiter=\t", "--with-nth=2"])
    if not sel:
        return
    chosen_id = sel[0].split("\t")[0]
    subprocess.run(["wpctl", "set-default", chosen_id], check=False)
    log_success(f"Default audio sink set to node {chosen_id}")


def builtin_pw_volume():
    print(f"{Style.CYAN}Enter target volume percentage (e.g. 75% or 100%):{Style.RESET} ", end="", flush=True)
    vol = input().strip().rstrip("%")
    if not vol:
        return
    try:
        val = float(vol) / 100.0
        subprocess.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{val:.2f}"], check=False)
        log_success(f"Volume set to {vol}%")
    except ValueError:
        log_error("Invalid volume percentage.")


def builtin_audio_test(extra_args: Optional[List[str]] = None):
    import wave, struct, math
    print(box_header("COREX SPATIAL STEREO AUDIO VERIFICATION"))

    player = None
    players = ("afplay",) if settings.IS_MACOS else ("pw-play", "paplay", "aplay")
    for p in players:
        if shutil.which(p):
            player = p
            break

    if not player:
        print(f" {Style.RED}✖ Error: No audio player found ({' / '.join(players)}).{Style.RESET}")
        print(box_footer())
        return

    server = "Core Audio" if settings.IS_MACOS else "PipeWire" if shutil.which("pw-cli") else ("PulseAudio" if shutil.which("pactl") else "ALSA")
    print(f" {Style.BOLD}Audio Subsystem:{Style.RESET} {Style.GREEN}{server}{Style.RESET}  (Engine: {player})")

    sink_info = "Default Stereo Sink"
    try:
        res = subprocess.run(["pactl", "get-default-sink"], capture_output=True, text=True, timeout=1.5)
        if res.returncode == 0 and res.stdout.strip():
            sink_info = res.stdout.strip()
    except Exception:
        pass
    print(f" {Style.BOLD}Output Device:{Style.RESET}   {Style.CYAN}{sink_info}{Style.RESET}")
    print(f" {Style.DARK_GRAY}{'─' * 66}{Style.RESET}\n")

    tmp_dir = Path("/tmp/corex_audiotest")
    tmp_dir.mkdir(parents=True, exist_ok=True)
    f_left = tmp_dir / "left.wav"
    f_right = tmp_dir / "right.wav"
    f_center = tmp_dir / "center.wav"

    def _create_wav(path, freq, dur=0.55, ch="both"):
        sr = 44100
        n_samples = int(sr * dur)
        with wave.open(str(path), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(sr)
            buf = bytearray()
            for i in range(n_samples):
                t = float(i) / sr
                env = 0.5 * (1.0 - math.cos(2.0 * math.pi * i / n_samples))
                val = int(env * 16000.0 * math.sin(2.0 * math.pi * freq * t))
                l = val if ch in ("left", "both") else 0
                r = val if ch in ("right", "both") else 0
                buf.extend(struct.pack("<hh", l, r))
            w.writeframes(buf)

    _create_wav(f_left, 440.0, 0.55, "left")
    _create_wav(f_right, 880.0, 0.55, "right")
    _create_wav(f_center, 587.33, 0.70, "both")

    try:
        print(f"  {Style.CYAN}{Style.BOLD}◄◄ [ LEFT CHANNEL: 440 Hz (A4) ]{Style.RESET}                  ", end="", flush=True)
        subprocess.run([player, str(f_left)], capture_output=True, check=True)
        print(f"{Style.GREEN}✔ OK{Style.RESET}")
        time.sleep(0.3)

        print(f"                     {Style.MAGENTA}{Style.BOLD}[ RIGHT CHANNEL: 880 Hz (A5) ] ►►{Style.RESET}  ", end="", flush=True)
        subprocess.run([player, str(f_right)], capture_output=True, check=True)
        print(f"{Style.GREEN}✔ OK{Style.RESET}")
        time.sleep(0.3)

        print(f"        {Style.YELLOW}{Style.BOLD}◄◄◄ [ STEREO CENTER HARMONIC ] ►►►{Style.RESET}        ", end="", flush=True)
        subprocess.run([player, str(f_center)], capture_output=True, check=True)
        print(f"{Style.GREEN}✔ OK{Style.RESET}")

        print(f"\n {Style.GREEN}✔ Spatial stereo channel test completed successfully.{Style.RESET}")
    except Exception as e:
        print(f"\n {Style.RED}✖ Audio test interrupted: {e}{Style.RESET}")
    finally:
        for f in (f_left, f_right, f_center):
            if f.exists():
                try: f.unlink()
                except Exception: pass

    print(box_footer())


def builtin_pw_link_fzf():
    res = subprocess.run(["pw-link", "-io"], capture_output=True, text=True)
    if res.returncode != 0:
        log_error("pw-link unavailable or PipeWire not running.")
        return
    ports = [p.strip() for p in res.stdout.strip().splitlines() if p.strip()]
    out_ports = [p for p in ports if ":output" in p or ":capture" in p]
    in_ports = [p for p in ports if ":input" in p or ":playback" in p]
    sel_out = run_fzf(out_ports, prompt="Select Output Source Port > ")
    if not sel_out:
        return
    sel_in = run_fzf(in_ports, prompt=f"Connect '{sel_out[0]}' to Input Sink > ")
    if not sel_in:
        return
    subprocess.run(["pw-link", sel_out[0], sel_in[0]])
    log_success(f"Linked: {sel_out[0]} -> {sel_in[0]}")


# ---------------------------------------------------------------------------
# MEDIA FORENSICS & METADATA INSPECTOR
# ---------------------------------------------------------------------------
def _format_media_size(bytes_val) -> str:
    try:
        b = float(bytes_val)
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if b < 1024:
                return f"{b:.2f} {unit}"
            b /= 1024
        return f"{b:.2f} PB"
    except Exception:
        return str(bytes_val)


def _format_media_duration(sec_val) -> str:
    try:
        s = float(sec_val)
        m, sec = divmod(s, 60)
        h, m = divmod(m, 60)
        if h > 0:
            return f"{int(h):02d}:{int(m):02d}:{sec:05.2f} ({s:.1f}s)"
        return f"{int(m):02d}:{sec:05.2f} ({s:.1f}s)"
    except Exception:
        return str(sec_val)


def builtin_media_info(target_file: Optional[str] = None, extra_args: Optional[List[str]] = None):
    args = extra_args or []
    if not shutil.which("ffprobe"):
        log_error("ffprobe is required for media forensics. Install: " + get_install_hint("ffmpeg"))
        return

    path_str = target_file
    if not path_str and args and not args[0].startswith("-"):
        path_str = args[0]

    if not path_str:
        if not shutil.which("fzf"):
            log_error("Usage: cx media-info <file>")
            return

        media_exts = ("*.mp4", "*.mkv", "*.mov", "*.avi", "*.webm", "*.flv", "*.wmv",
                      "*.mp3", "*.flac", "*.wav", "*.m4a", "*.opus", "*.ogg", "*.aac",
                      "*.png", "*.jpg", "*.jpeg", "*.webp", "*.gif", "*.bmp", "*.avif")
        find_cmd = ["find", "-L", ".", "-maxdepth", "3", "-type", "f", "("]
        for i, ext in enumerate(media_exts):
            if i > 0:
                find_cmd.append("-o")
            find_cmd.extend(["-iname", ext])
        find_cmd.append(")")

        files_res = subprocess.run(find_cmd, capture_output=True, text=True).stdout.splitlines()
        if not files_res:
            for udir in ["~/Videos", "~/Music", "~/Pictures", "~/Downloads"]:
                epath = os.path.expanduser(udir)
                if os.path.isdir(epath):
                    u_cmd = ["find", "-L", epath, "-maxdepth", "2", "-type", "f", "("]
                    for i, ext in enumerate(media_exts):
                        if i > 0:
                            u_cmd.append("-o")
                        u_cmd.extend(["-iname", ext])
                    u_cmd.append(")")
                    u_res = subprocess.run(u_cmd, capture_output=True, text=True).stdout.splitlines()
                    files_res.extend(u_res)
                    if len(files_res) > 50:
                        break

        if not files_res:
            log_warn("No video, audio, or image files found in current directory or user media folders.")
            return

        fzf_cmd = [
            "fzf",
            "--prompt=  ◈ Select Media File ❯ ",
            "--border=rounded",
            "--border-label= CoreX Media Forensics ",
            "--border-label-pos=3",
            "--height=70%",
        ]
        try:
            fproc = subprocess.Popen(fzf_cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            f_out, _ = fproc.communicate(input="\n".join(files_res))
            if fproc.returncode != 0 or not f_out.strip():
                return
            path_str = f_out.strip()
        except KeyboardInterrupt:
            return

    target_path = Path(path_str).resolve()
    if not target_path.exists():
        log_error(f"File not found: '{target_path}'")
        return

    probe_cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        "-show_chapters",
        str(target_path)
    ]
    try:
        res = subprocess.run(probe_cmd, capture_output=True, text=True)
        if res.returncode != 0:
            log_error(f"ffprobe failed to inspect '{target_path.name}': {res.stderr}")
            return
        probe = json.loads(res.stdout)
    except Exception as e:
        log_error(f"Failed to parse media metadata: {e}")
        return

    if "--json" in args:
        print(json.dumps(probe, indent=2))
        return

    fmt = probe.get("format", {})
    streams = probe.get("streams", [])
    chapters = probe.get("chapters", [])

    print(box_header(f"MEDIA FORENSICS: {target_path.name}"))
    fmt_name = fmt.get("format_long_name", fmt.get("format_name", "Unknown Format"))
    file_size = _format_media_size(fmt.get("size", target_path.stat().st_size))
    total_dur = _format_media_duration(fmt.get("duration", 0)) if fmt.get("duration") else "N/A (Image / Stream)"
    bitrate_raw = fmt.get("bit_rate")
    bitrate_str = f"{float(bitrate_raw) / 1000000.0:.2f} Mbps" if bitrate_raw and float(bitrate_raw) >= 1000000 else (f"{float(bitrate_raw) / 1000.0:.0f} kbps" if bitrate_raw else "Variable / Unspecified")

    print(f"  • {Style.BOLD}File Path:{Style.RESET}         {Style.CYAN}{target_path}{Style.RESET}")
    print(f"  • {Style.BOLD}Container Format:{Style.RESET}  {Style.WHITE}{Style.BOLD}{fmt_name}{Style.RESET}")
    print(f"  • {Style.BOLD}Total File Size:{Style.RESET}   {Style.YELLOW}{file_size}{Style.RESET}")
    if fmt.get("duration"):
        print(f"  • {Style.BOLD}Play Duration:{Style.RESET}     {Style.GREEN}{total_dur}{Style.RESET}")
        print(f"  • {Style.BOLD}Overall Bitrate:{Style.RESET}   {bitrate_str}")

    video_streams = [s for s in streams if s.get("codec_type") == "video"]
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
    subtitle_streams = [s for s in streams if s.get("codec_type") == "subtitle"]

    for idx, vs in enumerate(video_streams):
        c_long = vs.get("codec_long_name", vs.get("codec_name", "Unknown Video"))
        width = vs.get("width", 0)
        height = vs.get("height", 0)
        aspect = vs.get("display_aspect_ratio", "")
        if not aspect and width and height:
            aspect = f"{width}:{height}"

        fps = vs.get("r_frame_rate", "")
        fps_disp = ""
        if fps and "/" in fps:
            num, den = fps.split("/")
            if float(den) > 0:
                fps_disp = f"{float(num) / float(den):.2f} fps"

        pix_fmt = vs.get("pix_fmt", "")
        color_space = vs.get("color_space") or vs.get("color_primaries") or ""
        profile = vs.get("profile", "")
        v_bitrate = vs.get("bit_rate")
        v_bitrate_str = f"{float(v_bitrate) / 1000000.0:.2f} Mbps" if v_bitrate else ""

        stream_lbl = f"VIDEO STREAM #{vs.get('index', idx)}" if len(video_streams) > 1 else "VIDEO STREAM"
        print(f"\n  {Style.BOLD}{Style.PURPLE}{stream_lbl}:{Style.RESET}")
        print(f"   {Style.DARK_GRAY}•{Style.RESET} Codec:           {Style.WHITE}{c_long}{Style.RESET}" + (f" ({profile})" if profile and profile != "unknown" else ""))
        print(f"   {Style.DARK_GRAY}•{Style.RESET} Dimensions:      {Style.CYAN}{width}x{height}{Style.RESET} " + (f"({aspect})" if aspect else ""))
        if fps_disp:
            print(f"   {Style.DARK_GRAY}•{Style.RESET} Frame Rate:      {Style.GREEN}{fps_disp}{Style.RESET}")
        if pix_fmt:
            print(f"   {Style.DARK_GRAY}•{Style.RESET} Pixel Format:    {pix_fmt}")
        if color_space:
            print(f"   {Style.DARK_GRAY}•{Style.RESET} Color Space:     {Style.YELLOW}{color_space.upper()}{Style.RESET}")
        if v_bitrate_str:
            print(f"   {Style.DARK_GRAY}•{Style.RESET} Video Bitrate:   {v_bitrate_str}")

    for idx, as_ in enumerate(audio_streams):
        a_long = as_.get("codec_long_name", as_.get("codec_name", "Unknown Audio"))
        channels = as_.get("channels", 0)
        ch_layout = as_.get("channel_layout", "")
        ch_disp = "Stereo (2.0)" if channels == 2 else ("Mono (1.0)" if channels == 1 else (f"{channels} Channels" + (f" ({ch_layout})" if ch_layout else "")))
        sample_rate = as_.get("sample_rate", "")
        sr_disp = f"{int(sample_rate):,} Hz" if str(sample_rate).isdigit() else str(sample_rate)
        if str(sample_rate).isdigit() and int(sample_rate) >= 88200:
            sr_disp += f" {Style.GREEN}(Hi-Res Audio){Style.RESET}"
        bit_depth = as_.get("bits_per_raw_sample") or as_.get("bits_per_sample")
        depth_disp = f"{bit_depth}-bit" if bit_depth else ""
        a_bitrate = as_.get("bit_rate")
        a_bitrate_str = f"{float(a_bitrate) / 1000.0:.0f} kbps" if a_bitrate else ""
        a_lang = as_.get("tags", {}).get("language", "")

        stream_lbl = f"AUDIO STREAM #{as_.get('index', idx)}" if len(audio_streams) > 1 else "AUDIO STREAM"
        print(f"\n  {Style.BOLD}{Style.CYAN}{stream_lbl}:{Style.RESET}")
        print(f"   {Style.DARK_GRAY}•{Style.RESET} Codec:           {Style.WHITE}{a_long}{Style.RESET}")
        print(f"   {Style.DARK_GRAY}•{Style.RESET} Channel Layout:  {ch_disp}")
        print(f"   {Style.DARK_GRAY}•{Style.RESET} Sampling Rate:   {sr_disp}" + (f" ({depth_disp})" if depth_disp else ""))
        if a_bitrate_str:
            print(f"   {Style.DARK_GRAY}•{Style.RESET} Audio Bitrate:   {a_bitrate_str}")
        if a_lang:
            print(f"   {Style.DARK_GRAY}•{Style.RESET} Audio Language:  {a_lang.upper()}")

    if subtitle_streams:
        print(f"\n  {Style.BOLD}SUBTITLE STREAMS ({len(subtitle_streams)} found):{Style.RESET}")
        for ss in subtitle_streams:
            s_name = ss.get("codec_name", "subtitle")
            s_lang = ss.get("tags", {}).get("language", "und")
            s_title = ss.get("tags", {}).get("title", "")
            title_str = f" - '{s_title}'" if s_title else ""
            print(f"   {Style.DARK_GRAY}•{Style.RESET} #{ss.get('index')}: [{s_lang.upper()}] {s_name}{title_str}")

    tags = fmt.get("tags", {})
    notable_tags = []
    for k, v in tags.items():
        if k.lower() in ("title", "artist", "album", "date", "year", "genre", "encoder", "comment", "track"):
            notable_tags.append((k.capitalize(), v))

    if notable_tags:
        print(f"\n  {Style.BOLD}METADATA & TAGS:{Style.RESET}")
        for k, v in notable_tags[:6]:
            print(f"   {Style.DARK_GRAY}•{Style.RESET} {k:<16} {Style.WHITE}{v}{Style.RESET}")

    if chapters:
        print(f"\n  {Style.BOLD}CHAPTERS:{Style.RESET} {len(chapters)} chapter markers embedded")

    print(box_footer())
