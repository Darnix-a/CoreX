"""Radio station catalog, previews and playback."""

from typing import Any
from typing import Dict
from typing import List
from typing import Optional
from typing import Tuple
import json
import os
import re
import socket
import subprocess
import sys
import time

from . import settings
from .config import CoreXConfig
from .fzf import run_fzf
from .media import get_now_playing
from .platform_utils import copy_to_clipboard, self_command
from .settings import CONFIG_FILE
from .style import Style, box_footer, box_header, log_step, log_success

# ---------------------------------------------------------------------------
# 24/7 COMMERCIAL-FREE LIVE RADIO STATIONS (48 CURATED CHANNELS)
# ---------------------------------------------------------------------------
RADIO_STATIONS: List[Dict[str, str]] = [
    # Lo-Fi, Study & Chill Beats
    {
        "name": "Lofi Girl - Relaxing Beats",
        "category": "Lo-Fi / Chill",
        "genre": "Lofi Hip-Hop",
        "url": "https://play.streamafrica.net/lofigirl",
        "desc": "24/7 relaxing lofi hip hop beats to study, code and chill",
    },
    {
        "name": "SomaFM - Groove Salad",
        "category": "Lo-Fi / Chill",
        "genre": "Downtempo / Ambient",
        "url": "https://ice1.somafm.com/groovesalad-128-mp3",
        "desc": "A nicely chilled plate of ambient/downtempo beats & grooves",
    },
    {
        "name": "SomaFM - Lush",
        "category": "Lo-Fi / Chill",
        "genre": "Sensuous Chill",
        "url": "https://ice1.somafm.com/lush-128-mp3",
        "desc": "Sensuous and mellow vocals with acoustic & electronic chill",
    },
    {
        "name": "SomaFM - Fluid",
        "category": "Lo-Fi / Chill",
        "genre": "Instrumental Soul",
        "url": "https://ice1.somafm.com/fluid-128-mp3",
        "desc": "Downtempo instrumental hip-hop, future soul & nu-jazz",
    },
    {
        "name": "SomaFM - Beat Blender",
        "category": "Lo-Fi / Chill",
        "genre": "Deep House",
        "url": "https://ice1.somafm.com/beatblender-128-mp3",
        "desc": "A late night blend of deep house, tech-house & chilled electronic grooves",
    },

    # Synthwave, Vaporwave & Cyberpunk
    {
        "name": "Nightwave Plaza",
        "category": "Vaporwave",
        "genre": "Vaporwave / Future Funk",
        "url": "https://radio.plaza.one/mp3",
        "desc": "The premier 24/7 aesthetic vaporwave & future funk broadcast from Tokyo",
    },
    {
        "name": "RetroSynth Radio",
        "category": "Synthwave",
        "genre": "Synthwave / Outrun",
        "url": "https://stream.zeno.fm/f3wvbbqmdg8uv",
        "desc": "Nonstop 80s inspired retro synth, darksynth, synthpop and outrun",
    },
    {
        "name": "SomaFM - DEF CON Radio",
        "category": "Cyberpunk",
        "genre": "Cyber / Hacker Beats",
        "url": "https://ice1.somafm.com/defcon-128-mp3",
        "desc": "Music for hacking, security auditing, phreaking & cyber culture",
    },
    {
        "name": "SomaFM - Vaporwaves",
        "category": "Vaporwave",
        "genre": "Dreampunk / Ambient",
        "url": "https://ice1.somafm.com/vaporwaves-128-mp3",
        "desc": "All vaporwave, dream catalogue, and nostalgic digital aesthetics",
    },
    {
        "name": "SomaFM - Underground 80s",
        "category": "Synthwave",
        "genre": "New Wave / Synthpop",
        "url": "https://ice1.somafm.com/u80s-128-mp3",
        "desc": "Early 80s UK/US synthpop, post-punk & alternative underground new wave",
    },

    # Ambient, Space & Deep Focus
    {
        "name": "SomaFM - Drone Zone",
        "category": "Ambient / Focus",
        "genre": "Atmospheric Drone",
        "url": "https://ice1.somafm.com/dronezone-128-mp3",
        "desc": "Atmospheric ambient drone for deep concentration and mental flow",
    },
    {
        "name": "SomaFM - Deep Space One",
        "category": "Ambient / Focus",
        "genre": "Deep Space Ambient",
        "url": "https://ice1.somafm.com/deepspaceone-128-mp3",
        "desc": "Deep ambient electronic and space music for exploration and meditation",
    },
    {
        "name": "SomaFM - Mission Control",
        "category": "Ambient / Focus",
        "genre": "Space / NASA Comms",
        "url": "https://ice1.somafm.com/missioncontrol-128-mp3",
        "desc": "Ambient electronica celebrating space exploration mixed with live NASA comms",
    },
    {
        "name": "SomaFM - Synphaera",
        "category": "Ambient / Focus",
        "genre": "Space Electronic",
        "url": "https://ice1.somafm.com/synphaera-128-mp3",
        "desc": "Space ambient and modern electronic soundscapes from Synphaera Records",
    },
    {
        "name": "SomaFM - Space Station Soma",
        "category": "Ambient / Focus",
        "genre": "Electronica",
        "url": "https://ice1.somafm.com/spacestation-128-mp3",
        "desc": "Tune in, turn on, space out. Spacewalk-worthy mid-tempo electronica",
    },
    {
        "name": "SomaFM - SF 10-33",
        "category": "Ambient / Focus",
        "genre": "Ambient / Scanner",
        "url": "https://ice1.somafm.com/sf1033-128-mp3",
        "desc": "Ambient electronic beats layered with live San Francisco emergency radio",
    },

    # Electronic, Club & Drum & Bass
    {
        "name": "Bassdrive",
        "category": "Electronic",
        "genre": "Drum & Bass",
        "url": "https://bassdrive.radioca.st/stream",
        "desc": "Worldwide 24/7 Drum & Bass live community radio station",
    },
    {
        "name": "SomaFM - cliqhop idm",
        "category": "Electronic",
        "genre": "IDM / Glitch",
        "url": "https://ice1.somafm.com/cliqhop-128-mp3",
        "desc": "Blips, bleeps & intelligent dance music. Algorithmic brainfood",
    },
    {
        "name": "SomaFM - Dub Step Beyond",
        "category": "Electronic",
        "genre": "Dubstep / Deep Bass",
        "url": "https://ice1.somafm.com/dubstep-128-mp3",
        "desc": "Dubstep, dub and deep sub-bass roots music to rumble your headphones",
    },
    {
        "name": "SomaFM - PopTron",
        "category": "Electronic",
        "genre": "Electropop / Dance",
        "url": "https://ice1.somafm.com/poptron-128-mp3",
        "desc": "Electropop and dance-oriented indie pop with modern polish",
    },
    {
        "name": "Sunshine Live",
        "category": "Electronic",
        "genre": "Techno / Club",
        "url": "https://stream.sunshine-live.de/live/mp3-128",
        "desc": "Germany's legendary electronic music, techno, trance & club broadcast",
    },
    {
        "name": "FIP Electro",
        "category": "Electronic",
        "genre": "Downtempo / Electro",
        "url": "https://icecast.radiofrance.fr/fipelectro-midfi.mp3",
        "desc": "Eclectic electronic, nu-disco, ambient house & French touch",
    },

    # Rock, Metal & Alternative
    {
        "name": "Radio Paradise - Rock Mix",
        "category": "Rock / Metal",
        "genre": "Modern / Classic Rock",
        "url": "https://stream.radioparadise.com/rock-320",
        "desc": "High-fidelity 320k commercial-free modern and classic rock blend",
    },
    {
        "name": "SomaFM - Metal Detector",
        "category": "Rock / Metal",
        "genre": "Hard Rock / Metal",
        "url": "https://ice1.somafm.com/metal-128-mp3",
        "desc": "From black to doom, progressive to thrash. Hard rock and heavy metal",
    },
    {
        "name": "SomaFM - Indie Pop Rocks!",
        "category": "Rock / Metal",
        "genre": "Indie Rock",
        "url": "https://ice1.somafm.com/indiepop-128-mp3",
        "desc": "New and classic indie pop and rock from underground artists",
    },
    {
        "name": "FIP Rock",
        "category": "Rock / Metal",
        "genre": "Alternative / Rock",
        "url": "https://icecast.radiofrance.fr/fiprock-midfi.mp3",
        "desc": "Curated Parisian rock selection: indie, punk, garage & classic",
    },
    {
        "name": "KEXP 90.3 Seattle",
        "category": "Rock / Metal",
        "genre": "Indie Alternative",
        "url": "https://kexp.streamguys1.com/kexp128.mp3",
        "desc": "World-renowned Seattle independent music station featuring live sessions",
    },
    {
        "name": "SomaFM - Secret Agent",
        "category": "Rock / Metal",
        "genre": "Spy Lounge / Surf",
        "url": "https://ice1.somafm.com/secretagent-128-mp3",
        "desc": "The soundtrack for your stylish, mysterious, and dangerous life",
    },

    # Jazz, Soul, Roots & World
    {
        "name": "Swiss Jazz",
        "category": "Jazz / Soul",
        "genre": "Jazz / Swing / Blues",
        "url": "http://stream.srg-ssr.ch/m/rsj/mp3_128",
        "desc": "Commercial-free Swiss public radio: classic jazz, soul, blues and swing",
    },
    {
        "name": "FIP Jazz",
        "category": "Jazz / Soul",
        "genre": "Jazz / Nu-Jazz",
        "url": "https://icecast.radiofrance.fr/fipjazz-midfi.mp3",
        "desc": "From Miles Davis to contemporary European nu-jazz and bebop",
    },
    {
        "name": "SomaFM - Heavyweight Reggae",
        "category": "Jazz / Soul",
        "genre": "Reggae / Dub Roots",
        "url": "https://ice1.somafm.com/reggae-128-mp3",
        "desc": "Reggae, ska, dub and rocksteady from the island of Jamaica",
    },
    {
        "name": "SomaFM - Suburbs of Goa",
        "category": "Jazz / Soul",
        "genre": "World Chill / Asian",
        "url": "https://ice1.somafm.com/suburbsofgoa-128-mp3",
        "desc": "Desi-influenced world chill, Asian underground grooves & sitar fusion",
    },
    {
        "name": "SomaFM - Boot Liquor",
        "category": "Jazz / Soul",
        "genre": "Americana / Cowpunk",
        "url": "https://ice1.somafm.com/bootliquor-128-mp3",
        "desc": "Americana, outlaw country, honky-tonk and roots cowpunk",
    },
    {
        "name": "SomaFM - Folk Forward",
        "category": "Jazz / Soul",
        "genre": "Contemporary Folk",
        "url": "https://ice1.somafm.com/folkfwd-128-mp3",
        "desc": "Indie folk, acoustic songwriter, and modern traditional folk roots",
    },

    # Audiophile & Classical
    {
        "name": "Radio Paradise - Main Mix",
        "category": "Audiophile / Chill",
        "genre": "Eclectic Audiophile (320k)",
        "url": "https://stream.radioparadise.com/mp3-320",
        "desc": "Listener-funded commercial-free audiophile mix of rock, world & electronica",
    },
    {
        "name": "Radio Paradise - Mellow Mix",
        "category": "Audiophile / Chill",
        "genre": "Acoustic / Mellow (320k)",
        "url": "https://stream.radioparadise.com/mellow-320",
        "desc": "Gentle, soothing blend of acoustic, ambient and mellow rock in 320k",
    },
    {
        "name": "Radio Paradise - Global Mix",
        "category": "Audiophile / Chill",
        "genre": "World / Fusion (320k)",
        "url": "https://stream.radioparadise.com/global-320",
        "desc": "Global sounds, tribal rhythms, Celtic and world-fusion melodies in 320k",
    },
    {
        "name": "Swiss Classic",
        "category": "Classical",
        "genre": "Concert Classical",
        "url": "http://stream.srg-ssr.ch/m/rsc_de/mp3_128",
        "desc": "Swiss public classical radio featuring concert halls, symphonies & opera",
    },
    {
        "name": "Classical King FM",
        "category": "Classical",
        "genre": "Classical Symphony",
        "url": "https://classicalking.streamguys1.com/king-fm-mp3",
        "desc": "Seattle 24/7 world-class classical symphony, concerto and baroque masterworks",
    },
    {
        "name": "WQXR 105.9 FM New York",
        "category": "Classical",
        "genre": "Classical Symphony",
        "url": "https://stream.wqxr.org/wqxr",
        "desc": "New York's premier classical music station broadcasting from Lincoln Center",
    },
    {
        "name": "SomaFM - Covers",
        "category": "Audiophile / Chill",
        "genre": "Cover Songs Only",
        "url": "https://ice1.somafm.com/covers-128-mp3",
        "desc": "Just covers. Familiar tunes cleverly re-imagined and recorded by other artists",
    },

    # Anime & Underground
    {
        "name": "Listen.moe - J-Pop",
        "category": "Anime / Asian",
        "genre": "Anime OST / J-Pop",
        "url": "https://listen.moe/stream",
        "desc": "24/7 Japanese Pop, anime theme soundtracks & Vocaloid in pristine audio",
    },
    {
        "name": "Listen.moe - K-Pop",
        "category": "Anime / Asian",
        "genre": "K-Pop / Korean Indie",
        "url": "https://listen.moe/kpop/stream",
        "desc": "24/7 Korean Pop, K-Drama OSTs, and modern Korean indie broadcasts",
    },
    {
        "name": "NTS Radio 1",
        "category": "Underground",
        "genre": "London Underground",
        "url": "https://stream-relay-geo.ntslive.net/stream",
        "desc": "Global underground music broadcasting live from London with artist resident sets",
    },
    {
        "name": "NTS Radio 2",
        "category": "Underground",
        "genre": "Global Underground",
        "url": "https://stream-relay-geo.ntslive.net/stream2",
        "desc": "Alternative underground sound experiments, field recordings and ambient live sets",
    },
    {
        "name": "FIP Radio Paris",
        "category": "Underground",
        "genre": "French Eclectic",
        "url": "https://icecast.radiofrance.fr/fip-midfi.mp3",
        "desc": "Parisian genre-fluid musical continuum without DJ interruptions or commercials",
    },

    # News & Public Radio
    {
        "name": "BBC World Service",
        "category": "News / Talk",
        "genre": "International News",
        "url": "https://stream.live.vc.bbcmedia.co.uk/bbc_world_service",
        "desc": "24/7 international news analysis, tech briefings & world documentaries",
    },
    {
        "name": "NPR 24 Hour Stream",
        "category": "News / Talk",
        "genre": "Public Radio / Talk",
        "url": "https://npr-ice.streamguys1.com/live.mp3",
        "desc": "Morning Edition, All Things Considered, Fresh Air & investigative journalism",
    },
]


def load_custom_radio_stations() -> List[Dict[str, str]]:
    """Loads optional user-defined radio stations from ~/.config/corex/config.toml under [radio.stations]."""
    if not CONFIG_FILE.exists():
        return []
    try:
        import tomllib
        with open(CONFIG_FILE, "rb") as f:
            data = tomllib.load(f)
        custom = data.get("radio", {}).get("stations", [])
        res = []
        for s in custom:
            if isinstance(s, dict) and "name" in s and "url" in s:
                res.append({
                    "name": str(s.get("name", "Custom Station")),
                    "category": str(s.get("category", "Custom")),
                    "genre": str(s.get("genre", "Custom Stream")),
                    "url": str(s["url"]),
                    "desc": str(s.get("desc", "User-configured radio stream")),
                })
        return res
    except Exception:
        return []


RADIO_SOCK = "/tmp/corex-radio.sock"


RADIO_CACHE_FILE = "/tmp/corex_radio_cache.json"


def get_station_stream_title(url: str, timeout: float = 0.9) -> str:
    """Probes the live ICY metadata stream title for an Icecast/Shoutcast radio station with caching."""
    import urllib.request

    # 1. If currently playing locally via mpv IPC socket, query it instantly (0ms)
    if os.path.exists(RADIO_SOCK):
        try:
            info = get_now_playing()
            if info and info.get("source") == "CoreX Radio Stream":
                cur_raw = info.get("raw", "")
                if cur_raw:
                    return cur_raw
        except Exception:
            pass

    # 2. Check disk cache (valid for 60 seconds)
    cache: Dict[str, Any] = {}
    if os.path.exists(RADIO_CACHE_FILE):
        try:
            with open(RADIO_CACHE_FILE, "r", encoding="utf-8") as f:
                cache = json.load(f)
        except Exception:
            cache = {}
    now = time.time()
    if url in cache and (now - cache[url].get("ts", 0)) < 60:
        return cache[url].get("title", "")

    # 3. Fast probe ICY metadata via HTTP headers
    title = None
    try:
        req = urllib.request.Request(
            url,
            headers={
                "Icy-MetaData": "1",
                "User-Agent": f"{settings.USER_AGENT} (+https://github.com/Darnix-a/CoreX)",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            metaint = int(resp.headers.get("icy-metaint", 0))
            if metaint > 0:
                resp.read(metaint)
                b = resp.read(1)
                if b:
                    meta_len = ord(b) * 16
                    if meta_len > 0:
                        raw = resp.read(meta_len).decode("utf-8", errors="replace")
                        m = re.search(r"StreamTitle='([^']*)'", raw)
                        if m and m.group(1).strip():
                            title = m.group(1).strip()
    except Exception:
        pass

    if not title:
        title = "Live Broadcast Stream"

    cache[url] = {"title": title, "ts": now}
    try:
        with open(RADIO_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f)
    except Exception:
        pass

    return title


def render_radio_preview(target: str, cfg: CoreXConfig):
    """Renders clean preview card for the FZF stream radio chooser."""
    all_stations = list(RADIO_STATIONS) + load_custom_radio_stations()
    raw = target.strip()
    st = next((s for s in all_stations if s["name"].lower() == raw.lower() or s["url"] == raw or raw.lower() in s["name"].lower()), None)
    if not st:
        print(f"\n  {Style.CYAN}📻 STATION PREVIEW{Style.RESET}")
        print(f"  {raw}")
        return

    cat_colors = {
        "Lo-Fi / Chill": Style.CYAN,
        "Vaporwave": Style.MAGENTA,
        "Synthwave": Style.MAGENTA,
        "Cyberpunk": Style.GREEN,
        "Ambient / Focus": Style.BLUE,
        "Electronic": Style.YELLOW,
        "Rock / Metal": Style.RED,
        "Jazz / Soul": Style.YELLOW,
        "Audiophile / Chill": Style.CYAN,
        "Classical": Style.BLUE,
        "Anime / Asian": Style.MAGENTA,
        "Underground": Style.CYAN,
        "News / Talk": Style.WHITE,
    }
    col = cat_colors.get(st["category"], Style.CYAN)
    cur_song = get_station_stream_title(st["url"])
    div = f"  {Style.DARK_GRAY}" + "─" * 52 + f"{Style.RESET}"

    print(f"\n  {col}📻 {Style.BOLD}{Style.WHITE}{st['name']}{Style.RESET}")
    print(f"  {Style.GRAY}{st['desc']}{Style.RESET}\n")
    print(div)

    print(f"  {Style.BOLD}Category:{Style.RESET}       {col}{st['category']}{Style.RESET}")
    print(f"  {Style.BOLD}Genre / Style:{Style.RESET}  {st['genre']}")

    print(f"\n{div}")
    print(f"  {Style.BOLD}🎵 CURRENTLY STREAMING{Style.RESET}")
    if cur_song and cur_song != "Live Broadcast Stream":
        print(f"  • {Style.BOLD}Now Playing:{Style.RESET}   {Style.GREEN}{Style.BOLD}{cur_song}{Style.RESET}")
    else:
        print(f"  • {Style.BOLD}Broadcast:{Style.RESET}     {Style.CYAN}Live 24/7 Audio Broadcast Stream{Style.RESET}")

    print(f"\n{div}")
    print(f"  {Style.BOLD}STREAM TELEMETRY & AUDIO ENGINE{Style.RESET}")
    print(f"  • Protocol:     Direct HTTPS/HTTP Icecast/Shoutcast Stream")
    print(f"  • Playback:     mpv --no-video ({'Core Audio' if settings.IS_MACOS else 'PipeWire'})")
    print(f"  • Metadata:     Real-Time ICY Demuxing & Track OSD")

    print(f"\n{div}")
    print(f"  {Style.BOLD}Direct URL:{Style.RESET}     {Style.GRAY}{st['url']}{Style.RESET}")


def _play_radio_stream(st: Dict[str, Any]):
    """Tunes into a radio station with a live now-playing terminal cockpit and interactive controls."""
    if os.path.exists(RADIO_SOCK):
        try:
            os.remove(RADIO_SOCK)
        except Exception:
            pass

    cmd = [
        "mpv",
        "--no-video",
        f"--input-ipc-server={RADIO_SOCK}",
        "--really-quiet",
        st["url"],
    ]

    # Non-interactive / headless / background fallback
    if not sys.stdin.isatty():
        cmd = [
            "mpv",
            "--no-video",
            f"--input-ipc-server={RADIO_SOCK}",
            "--term-status-msg=🎵 ${metadata/by-key/icy-title:${media-title}}",
            st["url"],
        ]
        try:
            subprocess.run(cmd)
        except KeyboardInterrupt:
            pass
        finally:
            if os.path.exists(RADIO_SOCK):
                try:
                    os.remove(RADIO_SOCK)
                except Exception:
                    pass
        return

    # Interactive TTY Mode with Live Now-Playing Cockpit
    print(f"\n{box_header('CONNECTING TO RADIO STREAM', color=Style.CYAN)}")
    print(f" Station:  {Style.BOLD}{st['name']}{Style.RESET}")
    print(f" Genre:    {st.get('genre', 'Music')}")
    print(f" URL:      {st['url']}")
    print(f" Audio:    mpv --no-video ({'Core Audio' if settings.IS_MACOS else 'PipeWire'})")
    print(box_footer(color=Style.CYAN))
    log_step("Tuning in", f"Connecting to {st['name']}...")

    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    import termios
    import tty
    import select

    old_term = None
    try:
        old_term = termios.tcgetattr(sys.stdin)
        tty.setcbreak(sys.stdin.fileno())
    except Exception:
        old_term = None

    sock = None
    track_title = "Buffering stream..."
    is_paused = False
    vol = 100.0
    is_mute = False
    recent_tracks: List[Tuple[str, str]] = []
    flash_msg = ""
    flash_time = 0.0

    try:
        # Wait up to 3 seconds for mpv IPC socket to be ready
        for _ in range(30):
            if os.path.exists(RADIO_SOCK):
                break
            if proc.poll() is not None:
                break
            time.sleep(0.1)

        if os.path.exists(RADIO_SOCK):
            try:
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.connect(RADIO_SOCK)
                sock.setblocking(False)
                # Observe metadata, pause, volume, mute
                sock.sendall(json.dumps({"command": ["observe_property", 1, "metadata"]}).encode("utf-8") + b"\n")
                sock.sendall(json.dumps({"command": ["observe_property", 2, "pause"]}).encode("utf-8") + b"\n")
                sock.sendall(json.dumps({"command": ["observe_property", 3, "volume"]}).encode("utf-8") + b"\n")
                sock.sendall(json.dumps({"command": ["observe_property", 4, "mute"]}).encode("utf-8") + b"\n")
            except Exception:
                sock = None

        def redraw_tuner(elapsed_sec: int):
            sys.stdout.write("\033[2J\033[H")  # Clear screen and move cursor to top-left
            status_str = f"{Style.YELLOW}⏸ PAUSED{Style.RESET}" if is_paused else f"{Style.GREEN}● PLAYING{Style.RESET}"
            mins, secs = divmod(elapsed_sec, 60)
            dur_str = f"{mins:02d}:{secs:02d}"
            vol_str = f"{Style.RED}MUTED{Style.RESET}" if is_mute else f"{int(vol)}%"

            print(box_header(f"LIVE RADIO TUNER: {st['name']}", color=Style.CYAN))
            print(f"  • {Style.BOLD}Category:{Style.RESET}     {st.get('category', 'Radio'):<20} {Style.BOLD}Genre:{Style.RESET} {st.get('genre', 'Music')}")
            print(f"  • {Style.BOLD}Playback:{Style.RESET}     {status_str} ({dur_str})      {Style.BOLD}Volume:{Style.RESET} {vol_str}")
            print(f"{Style.DARK_GRAY}{'─' * 64}{Style.RESET}")
            print(f"  {Style.BOLD}🎵 CURRENTLY STREAMING SONG:{Style.RESET}")
            if track_title and track_title != "Buffering stream...":
                print(f"     {Style.GREEN}{Style.BOLD}{track_title}{Style.RESET}")
            else:
                print(f"     {Style.GRAY}Demuxing stream & awaiting track metadata...{Style.RESET}")
            print(f"{Style.DARK_GRAY}{'─' * 64}{Style.RESET}")
            print(f"  {Style.BOLD}HOTKEYS:{Style.RESET}")
            print(f"  [q] Stop & Exit   [Space] Pause   [c] Copy Song   [-/+] Volume   [m] Mute")
            if flash_msg and (time.time() - flash_time < 3.5):
                print(f"{Style.DARK_GRAY}{'─' * 64}{Style.RESET}")
                print(f"  {flash_msg}")
            if recent_tracks:
                print(f"{Style.DARK_GRAY}{'─' * 64}{Style.RESET}")
                print(f"  {Style.BOLD}Track History (This Session):{Style.RESET}")
                for t_time, t_name in recent_tracks[-5:]:
                    print(f"   {Style.DARK_GRAY}• [{t_time}]{Style.RESET} {t_name}")
            print(box_footer(color=Style.CYAN))
            sys.stdout.flush()

        start_time = time.time()
        last_render = 0.0
        buf = ""

        sys.stdout.write(f"\033]0;🎵 Connecting... | {st['name']} - CoreX Radio\007")
        sys.stdout.flush()

        while proc.poll() is None:
            now = time.time()
            elapsed = int(now - start_time)

            rlist = [sys.stdin]
            if sock:
                rlist.append(sock)

            r, _, _ = select.select(rlist, [], [], 0.5)

            if sock in r:
                try:
                    chunk = sock.recv(4096).decode("utf-8", errors="replace")
                    if chunk:
                        buf += chunk
                        while "\n" in buf:
                            line, buf = buf.split("\n", 1)
                            if not line.strip():
                                continue
                            try:
                                ev = json.loads(line.strip())
                                if ev.get("event") == "property-change":
                                    pname = ev.get("name")
                                    pdata = ev.get("data")
                                    if pname == "metadata" and isinstance(pdata, dict):
                                        new_t = pdata.get("icy-title") or pdata.get("icy-name")
                                        if new_t and new_t != track_title:
                                            track_title = new_t
                                            cur_clock = time.strftime("%H:%M:%S")
                                            recent_tracks.append((cur_clock, new_t))
                                            try:
                                                cache = {}
                                                if os.path.exists(RADIO_CACHE_FILE):
                                                    with open(RADIO_CACHE_FILE, "r") as f:
                                                        cache = json.load(f)
                                                cache[st["url"]] = {"title": new_t, "ts": time.time()}
                                                with open(RADIO_CACHE_FILE, "w") as f:
                                                    json.dump(cache, f)
                                            except Exception:
                                                pass
                                            sys.stdout.write(f"\033]0;🎵 {new_t} | {st['name']} - CoreX Radio\007")
                                            sys.stdout.flush()
                                            redraw_tuner(elapsed)
                                    elif pname == "pause":
                                        is_paused = bool(pdata)
                                        redraw_tuner(elapsed)
                                    elif pname == "volume":
                                        vol = float(pdata) if pdata is not None else 100.0
                                        redraw_tuner(elapsed)
                                    elif pname == "mute":
                                        is_mute = bool(pdata)
                                        redraw_tuner(elapsed)
                            except Exception:
                                pass
                except Exception:
                    pass

            if sys.stdin in r:
                ch = sys.stdin.read(1)
                if ch in ("q", "Q", "\x03", "\x04"):
                    break
                elif ch in (" ", "p", "P"):
                    if sock:
                        sock.sendall(json.dumps({"command": ["cycle", "pause"]}).encode("utf-8") + b"\n")
                elif ch in ("c", "C", "y", "Y"):
                    if track_title and track_title != "Buffering stream...":
                        copy_to_clipboard(track_title)
                        flash_msg = f"{Style.GREEN}✔ Copied to clipboard:{Style.RESET} '{track_title}'"
                        flash_time = time.time()
                        redraw_tuner(elapsed)
                elif ch in ("-", "9", "_"):
                    if sock:
                        sock.sendall(json.dumps({"command": ["add", "volume", -5]}).encode("utf-8") + b"\n")
                elif ch in ("+", "=", "0"):
                    if sock:
                        sock.sendall(json.dumps({"command": ["add", "volume", 5]}).encode("utf-8") + b"\n")
                elif ch in ("m", "M"):
                    if sock:
                        sock.sendall(json.dumps({"command": ["cycle", "mute"]}).encode("utf-8") + b"\n")

            if now - last_render >= 1.0:
                last_render = now
                redraw_tuner(elapsed)

    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write("\033]0;\007")
        sys.stdout.flush()
        if old_term is not None:
            try:
                termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_term)
            except Exception:
                pass
        if sock:
            try:
                sock.close()
            except Exception:
                pass
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:
                proc.kill()
        if os.path.exists(RADIO_SOCK):
            try:
                os.remove(RADIO_SOCK)
            except Exception:
                pass
        print(f"\n{Style.CYAN}Radio playback stopped. Thanks for listening!{Style.RESET}\n")


def builtin_stream_radio(extra_args: Optional[List[str]] = None):
    stations = list(RADIO_STATIONS)
    custom_stations = load_custom_radio_stations()
    if custom_stations:
        stations = custom_stations + stations

    query = " ".join(extra_args).strip() if extra_args else ""

    # If direct query was given or non-interactive mode
    if query:
        # Check for exact or prefix name match first
        exact_match = next((s for s in stations if query.lower() == s["name"].lower() or query.lower() == s["name"].lower().replace("somafm - ", "")), None)
        if exact_match:
            _play_radio_stream(exact_match)
            return

        direct_matches = [
            s for s in stations
            if query.lower() in s["name"].lower() or query.lower() in s["genre"].lower() or query.lower() in s["category"].lower()
        ]
        if len(direct_matches) == 1:
            st = direct_matches[0]
            _play_radio_stream(st)
            return
        elif not sys.stdin.isatty() and direct_matches:
            _play_radio_stream(direct_matches[0])
            return

    if not sys.stdin.isatty():
        _play_radio_stream(stations[0])
        return

    items = []
    for s in stations:
        tag = f"[{s['category']}]"
        line = f"{tag:<20} {s['name']:<30} {s['genre']:<24} {s['desc']}\t{s['url']}\t{s['name']}"
        items.append(line)

    self_exe = self_command()
    preview_cmd = f"{self_exe} __preview_radio {{3}}"

    fzf_extra = ["--delimiter=\t", "--with-nth=1", "--expect=ctrl-y"]
    if query:
        fzf_extra.append(f"--query={query}")

    header = (
        f"CoreX Live Radio Hub ({len(stations)} Curated Commercial-Free Streams)\n"
        "ENTER: Tune In   |   CTRL-Y: Copy Stream URL   |   Type to filter by genre or name"
    )

    selected = run_fzf(
        items,
        prompt="Radio Station > ",
        preview_cmd=preview_cmd,
        header=header,
        extra_args=fzf_extra,
    )

    if not selected:
        return

    if len(selected) >= 2:
        key = selected[0].strip()
        chosen_line = selected[1].strip()
    else:
        key = ""
        chosen_line = selected[0].strip()

    parts = chosen_line.split("\t")
    if len(parts) < 3:
        return
    st_url = parts[1].strip()
    st_name = parts[2].strip()

    st_obj = next((s for s in stations if s["url"] == st_url), None) or {
        "name": st_name,
        "category": "Radio",
        "genre": "Live Stream",
        "url": st_url,
        "desc": "",
    }

    if key == "ctrl-y":
        copied = copy_to_clipboard(st_url)
        if copied:
            log_success(f"Stream URL copied to clipboard: {st_url}")
        else:
            print(f"\n{Style.CYAN}Stream URL:{Style.RESET} {st_url}\n")
        return

    _play_radio_stream(st_obj)
