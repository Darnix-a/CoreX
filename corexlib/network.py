"""Network actions and Wi-Fi workflows."""

from pathlib import Path
from typing import Any
from typing import Dict
from typing import List
from typing import Optional
import os
import re
import shutil
import subprocess
import sys
import time

from . import macos_native as corex_macos
from . import settings
from .formatting import _fmt_bytes
from .fzf import run_fzf
from .mac_actions import builtin_mac_port_audit, builtin_mac_wifi
from .platform_utils import copy_to_clipboard, self_command
from .style import Style, box_footer, box_header, log_error, log_info, log_success, log_warn

def builtin_my_ip():
    import json
    import urllib.request
    print(box_header("NETWORK INTERFACES & PUBLIC IP"))
    try:
        res = subprocess.run(["ip", "-br", "addr", "show", "up"], capture_output=True, text=True)
        print(f" {Style.BOLD}Local Interfaces:{Style.RESET}")
        for l in res.stdout.strip().splitlines():
            parts = l.split()
            if len(parts) >= 3 and parts[0] != "lo":
                print(f"   • {Style.CYAN}{parts[0]:<10}{Style.RESET} {parts[2]}")
    except Exception:
        pass

    data = {}
    # Provider 1: ipinfo.io
    try:
        req = urllib.request.Request("https://ipinfo.io/json", headers={"User-Agent": settings.USER_AGENT})
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            parsed = json.loads(resp.read().decode("utf-8"))
            if parsed.get("ip") and not parsed.get("error"):
                data = {
                    "ip": parsed.get("ip", "Unknown"),
                    "city": parsed.get("city", ""),
                    "region": parsed.get("region", ""),
                    "country": parsed.get("country", ""),
                    "org": parsed.get("org", "Unknown"),
                }
    except Exception:
        pass

    # Provider 2: am.i.mullvad.net
    if not data:
        try:
            req = urllib.request.Request("https://am.i.mullvad.net/json", headers={"User-Agent": settings.USER_AGENT})
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                parsed = json.loads(resp.read().decode("utf-8"))
                if parsed.get("ip"):
                    data = {
                        "ip": parsed.get("ip", "Unknown"),
                        "city": parsed.get("city", ""),
                        "region": "",
                        "country": parsed.get("country", ""),
                        "org": parsed.get("organization", "Unknown"),
                    }
        except Exception:
            pass

    # Provider 3: ipapi.co
    if not data:
        try:
            req = urllib.request.Request("https://ipapi.co/json/", headers={"User-Agent": settings.USER_AGENT})
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                parsed = json.loads(resp.read().decode("utf-8"))
                if parsed.get("ip") and not parsed.get("error"):
                    data = {
                        "ip": parsed.get("ip", "Unknown"),
                        "city": parsed.get("city", ""),
                        "region": parsed.get("region", ""),
                        "country": parsed.get("country_name", ""),
                        "org": parsed.get("org", "Unknown"),
                    }
        except Exception:
            pass

    # Provider 4: ipify.org
    if not data:
        try:
            req = urllib.request.Request("https://api.ipify.org?format=json", headers={"User-Agent": settings.USER_AGENT})
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                parsed = json.loads(resp.read().decode("utf-8"))
                if parsed.get("ip"):
                    data = {"ip": parsed.get("ip"), "city": "", "region": "", "country": "", "org": "Unknown"}
        except Exception:
            pass

    if data and data.get("ip"):
        print(f" {Style.BOLD}Public IP:{Style.RESET}        {Style.GREEN}{data['ip']}{Style.RESET}")
        loc_parts = [p for p in [data.get("city"), data.get("region"), data.get("country")] if p]
        if loc_parts:
            print(f" {Style.BOLD}Location:{Style.RESET}         {', '.join(loc_parts)}")
        if data.get("org") and data.get("org") != "Unknown":
            print(f" {Style.BOLD}ISP / ASN:{Style.RESET}        {data['org']}")
    else:
        print(f" {Style.BOLD}Public IP:{Style.RESET}        {Style.RED}Offline / Unreachable{Style.RESET}")

    print(box_footer())


def builtin_speedtest(extra_args: Optional[List[str]] = None):
    """
    Blazing-fast zero-dependency network speed and latency benchmark.
    Tests ping, jitter, and multithreaded download & upload bandwidth
    against low-latency edge CDN nodes.
    """
    import urllib.request
    import urllib.error
    import time
    import sys

    args = extra_args or []
    if "--ookla" in args or "--cli" in args:
        if shutil.which("speedtest"):
            subprocess.run(["speedtest"])
            return
        elif shutil.which("speedtest-cli"):
            subprocess.run(["speedtest-cli"])
            return

    AIRPORT_CITIES = {
        "VIE": "Vienna, Austria", "FRA": "Frankfurt, Germany", "MUC": "Munich, Germany",
        "BER": "Berlin, Germany", "AMS": "Amsterdam, Netherlands", "LHR": "London, UK",
        "CDG": "Paris, France", "ZRH": "Zurich, Switzerland", "MXP": "Milan, Italy",
        "MAD": "Madrid, Spain", "WAW": "Warsaw, Poland", "PRG": "Prague, Czech Republic",
        "BUD": "Budapest, Hungary", "BRU": "Brussels, Belgium", "ARN": "Stockholm, Sweden",
        "CPH": "Copenhagen, Denmark", "HEL": "Helsinki, Finland", "OSL": "Oslo, Norway",
        "EWR": "New York / Newark, US", "JFK": "New York, US", "ORD": "Chicago, US",
        "SFO": "San Francisco, US", "LAX": "Los Angeles, US", "IAD": "Washington DC, US",
        "DFW": "Dallas, US", "SEA": "Seattle, US", "YYZ": "Toronto, Canada",
        "NRT": "Tokyo, Japan", "HND": "Tokyo, Japan", "SIN": "Singapore",
        "SYD": "Sydney, Australia", "ICN": "Seoul, South Korea", "HKG": "Hong Kong",
    }

    print(box_header("NETWORK SPEEDTEST & BANDWIDTH BENCHMARK"))

    try:
        ua = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        headers = {"User-Agent": ua}

        sys.stdout.write(f"\r\033[K  {Style.CYAN}◈{Style.RESET} Connecting to nearest edge CDN node...")
        sys.stdout.flush()

        colo = "Edge"
        colo_city = "Global Anycast Node"
        try:
            req = urllib.request.Request("https://speed.cloudflare.com/__down?bytes=0", headers=headers)
            with urllib.request.urlopen(req, timeout=4.0) as resp:
                ray = resp.headers.get("cf-ray", "")
                if "-" in ray:
                    colo = ray.split("-")[-1].strip().upper()
                    colo_city = AIRPORT_CITIES.get(colo, f"Datacenter {colo}")
        except Exception as e:
            print(f"\r\033[K  {Style.RED}✖ Error contacting benchmark endpoint:{Style.RESET} {e}")
            print(f"    Check your internet connection.")
            print(box_footer())
            return

        print(f"\r\033[K  {Style.CYAN}◈{Style.RESET} {Style.BOLD}Target Server:{Style.RESET}      Cloudflare Edge ({Style.BOLD}{Style.GREEN}{colo}{Style.RESET} • {colo_city})")

        # Step 1: Latency & Jitter
        sys.stdout.write(f"  {Style.CYAN}◈{Style.RESET} Measuring latency & jitter (8 probes)...")
        sys.stdout.flush()
        probes = []
        for _ in range(8):
            t0 = time.perf_counter()
            try:
                req = urllib.request.Request("https://speed.cloudflare.com/__down?bytes=0", headers=headers)
                with urllib.request.urlopen(req, timeout=3.0):
                    pass
                probes.append((time.perf_counter() - t0) * 1000.0)
            except Exception:
                pass

        if not probes:
            print(f"\r\033[K  {Style.RED}✖ Failed to measure latency.{Style.RESET}")
            print(box_footer())
            return

        min_ping = min(probes)
        avg_ping = sum(probes) / len(probes)
        max_ping = max(probes)
        jitter = sum(abs(probes[i] - probes[i-1]) for i in range(1, len(probes))) / max(1, len(probes) - 1)

        ping_color = Style.GREEN if avg_ping < 35 else (Style.YELLOW if avg_ping < 80 else Style.RED)
        print(f"\r\033[K  {Style.CYAN}◈{Style.RESET} {Style.BOLD}Ping / Latency:{Style.RESET}     {ping_color}{avg_ping:.1f} ms{Style.RESET} (min: {min_ping:.1f} ms, max: {max_ping:.1f} ms, jitter: ±{jitter:.1f} ms)")

        # Step 2: Download Bandwidth Test
        dl_bytes = 10_000_000
        try:
            t0 = time.perf_counter()
            req = urllib.request.Request(f"https://speed.cloudflare.com/__down?bytes={dl_bytes}", headers=headers)
            with urllib.request.urlopen(req, timeout=6.0) as resp:
                resp.read()
            dur = time.perf_counter() - t0
            if dur < 0.45:
                dl_bytes = 25_000_000
        except Exception:
            pass

        download_mbps = 0.0
        download_mbs = 0.0
        try:
            req = urllib.request.Request(f"https://speed.cloudflare.com/__down?bytes={dl_bytes}", headers=headers)
            t_start = time.perf_counter()
            total_read = 0
            with urllib.request.urlopen(req, timeout=12.0) as resp:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    total_read += len(chunk)
                    t_cur = time.perf_counter() - t_start
                    if t_cur > 0.05:
                        cur_mbps = (total_read * 8) / (t_cur * 1_000_000)
                        pct = min(100, int((total_read / dl_bytes) * 100))
                        bar_len = 24
                        filled = int(bar_len * pct / 100)
                        bar = f"{Style.GREEN}{'█' * filled}{Style.RESET}{Style.DARK_GRAY}{'░' * (bar_len - filled)}{Style.RESET}"
                        sys.stdout.write(f"\r\033[K  {Style.CYAN}◈{Style.RESET} {Style.BOLD}Download:{Style.RESET}           [{bar}] {pct:3d}% {Style.CYAN}{cur_mbps:6.1f} Mbps{Style.RESET} ({total_read/(1024*1024):.1f}/{dl_bytes/(1024*1024):.1f} MB)")
                        sys.stdout.flush()

            dl_duration = time.perf_counter() - t_start
            if dl_duration > 0 and total_read > 0:
                download_mbps = (total_read * 8) / (dl_duration * 1_000_000)
                download_mbs = (total_read / (1024 * 1024)) / dl_duration

            bar = f"{Style.GREEN}{'█' * 24}{Style.RESET}"
            sys.stdout.write(f"\r\033[K  {Style.CYAN}◈{Style.RESET} {Style.BOLD}Download:{Style.RESET}           [{bar}] 100% {Style.BOLD}{Style.GREEN}{download_mbps:6.1f} Mbps{Style.RESET} ({download_mbs:.1f} MB/s)\n")
            sys.stdout.flush()
        except Exception as e:
            print(f"\n  {Style.RED}✖ Download test interrupted:{Style.RESET} {e}")

        # Step 3: Upload Bandwidth Test
        upload_mbps = 0.0
        upload_mbs = 0.0
        ul_bytes = 5_000_000 if download_mbps < 50 else 10_000_000
        try:
            payload = b"0" * ul_bytes
            req = urllib.request.Request("https://speed.cloudflare.com/__up", data=payload, method="POST", headers=headers)
            sys.stdout.write(f"\r\033[K  {Style.CYAN}◈{Style.RESET} {Style.BOLD}Upload:{Style.RESET}             [{Style.DARK_GRAY}{'░' * 24}{Style.RESET}]   0% (Streaming {ul_bytes/(1024*1024):.0f}MB payload...)")
            sys.stdout.flush()

            t_start = time.perf_counter()
            with urllib.request.urlopen(req, timeout=12.0):
                pass
            ul_duration = time.perf_counter() - t_start
            if ul_duration > 0:
                upload_mbps = (ul_bytes * 8) / (ul_duration * 1_000_000)
                upload_mbs = (ul_bytes / (1024 * 1024)) / ul_duration

            bar = f"{Style.GREEN}{'█' * 24}{Style.RESET}"
            sys.stdout.write(f"\r\033[K  {Style.CYAN}◈{Style.RESET} {Style.BOLD}Upload:{Style.RESET}             [{bar}] 100% {Style.BOLD}{Style.GREEN}{upload_mbps:6.1f} Mbps{Style.RESET} ({upload_mbs:.1f} MB/s)\n")
            sys.stdout.flush()
        except Exception as e:
            print(f"\n  {Style.RED}✖ Upload test interrupted:{Style.RESET} {e}")

        # Quality classification
        if download_mbps >= 300 and avg_ping < 35:
            quality = f"{Style.GREEN}⚡ Ultra-Fast Broadband{Style.RESET} (Ready for 8K Streaming, Fast AI Model Pulls & Pro Gaming)"
        elif download_mbps >= 100 and avg_ping < 60:
            quality = f"{Style.CYAN}✔ Fast Broadband{Style.RESET} (Ready for 4K Streaming & Cloud Gaming)"
        elif download_mbps >= 25:
            quality = f"{Style.YELLOW}▲ Moderate Broadband{Style.RESET} (Good for HD Streaming & Multi-Device Browsing)"
        else:
            quality = f"{Style.RED}● Limited Bandwidth{Style.RESET} (Basic browsing & audio streaming)"

        print(f"\n  {Style.BOLD}Connection Quality:{Style.RESET} {quality}")
        print(box_footer())
    except KeyboardInterrupt:
        print(f"\r\033[K\n  {Style.GRAY}[Cancelled] Benchmark stopped.{Style.RESET}")
        print(box_footer())


def builtin_url_short(target_url: Optional[str] = None):
    """Shortens URL via multiple resilient APIs with automatic clipboard integration."""
    import urllib.parse
    import urllib.request

    url = (target_url or "").strip()
    if not url:
        clip = ""
        if shutil.which("wl-paste"):
            try:
                res = subprocess.run(["wl-paste"], capture_output=True, text=True, timeout=1.0)
                clip = res.stdout.strip()
            except Exception:
                pass
        if not clip and shutil.which("xclip"):
            try:
                res = subprocess.run(["xclip", "-o", "-selection", "clipboard"], capture_output=True, text=True, timeout=1.0)
                clip = res.stdout.strip()
            except Exception:
                pass

        if clip.startswith("http://") or clip.startswith("https://"):
            print(f" {Style.GRAY}Clipboard URL detected:{Style.RESET} {clip}")
            try:
                ans = input(f" {Style.BOLD}Use clipboard URL? [Y/n]: {Style.RESET}").strip().lower()
                if ans in ("", "y", "yes"):
                    url = clip
            except (KeyboardInterrupt, EOFError):
                print()
                return

    if not url:
        try:
            url = input(f" {Style.BOLD}Enter URL to shorten: {Style.RESET}").strip()
        except (KeyboardInterrupt, EOFError):
            print()
            return

    if not url:
        log_warn("No URL provided.")
        return

    if not url.startswith("http://") and not url.startswith("https://"):
        url = "https://" + url

    log_info(f"Shortening URL: {url} ...")
    short_url = None

    # Endpoint 1: TinyURL
    try:
        enc = urllib.parse.quote(url, safe="")
        req = urllib.request.Request(f"https://tinyurl.com/api-create.php?url={enc}", headers={"User-Agent": settings.USER_AGENT})
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            out = resp.read().decode("utf-8").strip()
            if out.startswith("http://") or out.startswith("https://"):
                short_url = out
    except Exception:
        pass

    # Endpoint 2: clck.ru (Fallback)
    if not short_url:
        try:
            enc = urllib.parse.quote(url, safe="")
            req = urllib.request.Request(f"https://clck.ru/--?url={enc}", headers={"User-Agent": settings.USER_AGENT})
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                out = resp.read().decode("utf-8").strip()
                if out.startswith("http://") or out.startswith("https://"):
                    short_url = out
        except Exception:
            pass

    # Endpoint 3: is.gd (Fallback)
    if not short_url:
        try:
            enc = urllib.parse.quote(url, safe="")
            req = urllib.request.Request(f"https://is.gd/create.php?format=simple&url={enc}", headers={"User-Agent": settings.USER_AGENT})
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                out = resp.read().decode("utf-8").strip()
                if out.startswith("http://") or out.startswith("https://"):
                    short_url = out
        except Exception:
            pass

    if not short_url:
        log_error("Failed to shorten URL. All shortening endpoints (TinyURL, Clck.ru, is.gd) were unreachable.")
        return

    copied = copy_to_clipboard(short_url)

    print(f"\n{box_header('URL SHORTENER RESULT', color=Style.GREEN)}")
    print(f" {Style.BOLD}Original:{Style.RESET}   {Style.GRAY}{url}{Style.RESET}")
    print(f" {Style.BOLD}Shortened:{Style.RESET}  {Style.BOLD}{Style.CYAN}{short_url}{Style.RESET}")
    if copied:
        print(f" {Style.GREEN}✔ Copied to system clipboard!{Style.RESET}")
    print(box_footer(color=Style.GREEN))


def builtin_port_audit():
    if settings.IS_MACOS:
        builtin_mac_port_audit()
        return
    res = subprocess.run(["ss", "-tulpn"], capture_output=True, text=True)
    if res.returncode != 0:
        log_error("ss command failed.")
        return
    lines = res.stdout.strip().splitlines()
    if len(lines) <= 1:
        log_info("No open listening ports.")
        return
    header = lines[0]
    data = lines[1:]
    extra = [
        "--header=ENTER: Force Kill PID | ESC: Exit",
        "--bind=enter:execute(echo {} | grep -oP 'pid=\\K[0-9]+' | xargs -r kill -9)+reload(ss -tulpn | tail -n +2)",
    ]
    run_fzf(data, prompt="audit-ports > ", header=header, extra_args=extra)


def builtin_serve_dir():
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
    except Exception:
        local_ip = "127.0.0.1"
    finally:
        s.close()

    port = 8000
    url = f"http://{local_ip}:{port}"
    print(box_header("AD-HOC LOCAL HTTP FILE SERVER"))
    print(f" Serving Directory: {Style.BOLD}{os.getcwd()}{Style.RESET}")
    print(f" Access URL:       {Style.GREEN}{Style.BOLD}{url}{Style.RESET}")
    print(box_footer())

    if shutil.which("qrencode"):
        subprocess.run(["qrencode", "-t", "ANSIUTF8", url])

    log_info("Starting HTTP server (Ctrl+C to stop)...")
    subprocess.run([sys.executable, "-m", "http.server", str(port)])


def builtin_share(target: Optional[str] = None, extra_args: Optional[List[str]] = None):
    args = extra_args or []
    all_args = ([target] if target else []) + args

    file_to_upload = None
    text_content = None

    if not sys.stdin.isatty():
        try:
            text_content = sys.stdin.read()
        except Exception:
            pass

    if not text_content and all_args:
        cand = all_args[0]
        p = Path(cand)
        if p.is_file():
            file_to_upload = p
        else:
            text_content = " ".join(all_args)

    if not file_to_upload and not text_content:
        print(f"{Style.RED}✖ Error: No file or text provided to share.{Style.RESET}")
        print(f"  Usage: cx share <file> | cx share \"text snippet\" | cat file | cx share")
        return

    print(box_header("COREX EPHEMERAL SECURE SHARE"))

    url = None
    service_name = None
    tmp_file = None

    try:
        if file_to_upload:
            upload_path = file_to_upload
            size_str = _fmt_bytes(upload_path.stat().st_size) if hasattr(upload_path.stat(), "st_size") else "N/A"
            filename = upload_path.name
        else:
            tmp_dir = Path("/tmp/corex_share")
            tmp_dir.mkdir(parents=True, exist_ok=True)
            tmp_file = tmp_dir / f"snippet_{int(time.time())}.txt"
            tmp_file.write_text(text_content, encoding="utf-8")
            upload_path = tmp_file
            size_str = _fmt_bytes(len(text_content.encode("utf-8")))
            filename = tmp_file.name

        print(f" {Style.BOLD}Target:{Style.RESET}   {filename} ({size_str})")
        print(f" {Style.BOLD}Status:{Style.RESET}   Uploading...", end="", flush=True)

        try:
            res = subprocess.run(
                ["curl", "-s", "-F", f"file=@{upload_path}", "https://temp.sh/upload"],
                capture_output=True, text=True, timeout=20
            )
            if res.returncode == 0 and res.stdout.strip().startswith("http"):
                url = res.stdout.strip()
                service_name = "temp.sh"
        except Exception:
            pass

        if not url:
            try:
                res = subprocess.run(
                    ["curl", "-s", "-F", "reqtype=fileupload", "-F", f"fileToUpload=@{upload_path}", "https://catbox.moe/user/api.php"],
                    capture_output=True, text=True, timeout=20
                )
                if res.returncode == 0 and res.stdout.strip().startswith("http"):
                    url = res.stdout.strip()
                    service_name = "catbox.moe"
            except Exception:
                pass

        if not url:
            print(f"\r {Style.BOLD}Status:{Style.RESET}   {Style.RED}✖ Failed to upload to sharing services.{Style.RESET}")
            print(box_footer())
            return

        print(f"\r {Style.BOLD}Status:{Style.RESET}   {Style.GREEN}✔ Upload Successful!{Style.RESET}  (Host: {service_name})")
        print(f" {Style.BOLD}Link:{Style.RESET}     {Style.CYAN}{Style.BOLD}{url}{Style.RESET}")

        copied = copy_to_clipboard(url)
        if copied:
            print(f" {Style.BOLD}Buffer:{Style.RESET}   {Style.GREEN}✔ Copied link to system clipboard!{Style.RESET}")
        else:
            print(f" {Style.BOLD}Buffer:{Style.RESET}   {Style.DIM}(Could not copy to clipboard){Style.RESET}")

    finally:
        if tmp_file and tmp_file.exists():
            try:
                tmp_file.unlink()
            except Exception:
                pass

    print(box_footer())


def builtin_socket_summary():
    print(box_header("SOCKET CONNECTION SUMMARY"))
    subprocess.run(["ss", "-s"])
    print(box_footer())


def builtin_mtu_bench():
    print(box_header("MTU / MSS PACKET SWEEP TEST"))
    # Find default gateway
    gw = "1.1.1.1"
    if settings.IS_MACOS:
        route = corex_macos.output("route", "-n", "get", "default")
        gateway = re.search(r"gateway:\s+(\S+)", route)
        if gateway:
            gw = gateway[1]
    else:
        try:
            res = subprocess.run(["ip", "route", "show", "default"], capture_output=True, text=True)
            gw = res.stdout.split()[2]
        except (OSError, IndexError):
            pass
    log_info(f"Probing target {gw} for maximum non-fragmented packet size...")
    optimal = None
    for size in [1500, 1492, 1472, 1464, 1448, 1400, 1360]:
        # -M do means don't fragment
        no_fragment = ["-D", "-W", "1000"] if settings.IS_MACOS else ["-M", "do", "-W", "1"]
        cmd = ["ping", "-c", "1", *no_fragment, "-s", str(size), gw]
        ret = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if ret.returncode == 0:
            optimal = size + 28 # Add IP+ICMP header
            print(f" {Style.GREEN}✔ Packet size {size} bytes passed (MTU = {optimal}){Style.RESET}")
            break
        else:
            print(f" {Style.RED}✖ Packet size {size} bytes received no reply{Style.RESET}")
    if optimal is None:
        log_warn("The target did not answer the probe.")
    else:
        print(f"\n Largest responding MTU: {Style.BOLD}{optimal}{Style.RESET}")
    print(box_footer())


def builtin_port_forward():
    print(f"{Style.CYAN}Port Forward Type [1] Local (-L) [2] Remote (-R):{Style.RESET} ", end="", flush=True)
    t = input().strip()
    flag = "-L" if t != "2" else "-R"
    print(f"{Style.CYAN}Local Port (e.g. 8080):{Style.RESET} ", end="", flush=True)
    lport = input().strip()
    print(f"{Style.CYAN}Remote Host (e.g. localhost):{Style.RESET} ", end="", flush=True)
    rhost = input().strip() or "localhost"
    print(f"{Style.CYAN}Remote Port (e.g. 80):{Style.RESET} ", end="", flush=True)
    rport = input().strip()
    print(f"{Style.CYAN}SSH Server (e.g. user@myserver.com):{Style.RESET} ", end="", flush=True)
    server = input().strip()
    if not lport or not rport or not server:
        return
    cmd = ["ssh", "-N", flag, f"{lport}:{rhost}:{rport}", server]
    log_info(f"Executing: {' '.join(cmd)}")
    subprocess.run(cmd)


# ---------------------------------------------------------------------------
# WI-FI WORKSTATION NETWORK MANAGER & SCANNER
# ---------------------------------------------------------------------------
def _parse_wifi_scan() -> List[Dict[str, Any]]:
    """Scan and parse nearby Wi-Fi access points using nmcli."""
    res = subprocess.run(
        ["nmcli", "-t", "-f", "IN-USE,SSID,BSSID,CHAN,FREQ,RATE,SIGNAL,BARS,SECURITY", "dev", "wifi", "list", "--rescan", "auto"],
        capture_output=True, text=True
    )
    networks = []
    seen = set()
    for line in res.stdout.splitlines():
        if not line.strip():
            continue
        parts = re.split(r'(?<!\\):', line)
        parts = [p.replace('\\:', ':').strip() for p in parts]
        if len(parts) >= 9:
            in_use = (parts[0] == "*")
            ssid = parts[1] or "<Hidden Network>"
            bssid = parts[2]
            chan = parts[3]
            freq = parts[4]
            rate = parts[5]
            signal_pct = parts[6]
            bars = parts[7]
            sec = parts[8] if parts[8] else "Open (No Security)"
            key = (ssid, bssid)
            if key not in seen:
                seen.add(key)
                networks.append({
                    "in_use": in_use,
                    "ssid": ssid,
                    "bssid": bssid,
                    "chan": chan,
                    "freq": freq,
                    "rate": rate,
                    "signal": signal_pct,
                    "bars": bars,
                    "security": sec,
                })
    return networks


def render_wifi_preview(target_ssid: str, target_bssid: str):
    """Render detailed Wi-Fi access point diagnostics in fzf preview window."""
    networks = _parse_wifi_scan()
    match = None
    for n in networks:
        if (target_bssid and n["bssid"].lower() == target_bssid.lower()) or (n["ssid"] == target_ssid):
            match = n
            break

    if not match:
        print(box_header("WI-FI ACCESS POINT DETAILS"))
        print(f"  {Style.YELLOW}No live telemetry for SSID: {target_ssid}{Style.RESET}")
        print(box_footer())
        return

    sig_int = int(match["signal"]) if str(match["signal"]).isdigit() else 0
    bar_width = 15
    filled = int(bar_width * (sig_int / 100.0))
    bar_col = Style.GREEN if sig_int >= 70 else (Style.YELLOW if sig_int >= 40 else Style.RED)
    bar_str = f"{bar_col}{'█' * filled}{Style.DARK_GRAY}{'░' * (bar_width - filled)}{Style.RESET}"

    saved_cons = subprocess.run(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show"], capture_output=True, text=True).stdout
    is_saved = any(f"{match['ssid']}:802-11-wireless" in l for l in saved_cons.splitlines())

    print(box_header("WI-FI ACCESS POINT DETAILS"))
    status_tag = f"{Style.GREEN}{Style.BOLD}● CONNECTED (Active Gateway){Style.RESET}" if match["in_use"] else f"{Style.GRAY}Available for connection{Style.RESET}"
    saved_tag = f"{Style.CYAN}Yes (Auto-reconnect profile configured){Style.RESET}" if is_saved else f"{Style.DARK_GRAY}No saved credentials{Style.RESET}"

    freq_raw = str(match["freq"])
    band = "2.4 GHz" if "24" in freq_raw else ("5 GHz" if "5" in freq_raw else ("6 GHz" if "6" in freq_raw else freq_raw))

    print(f"  • {Style.BOLD}SSID Name:{Style.RESET}        {Style.WHITE}{Style.BOLD}{match['ssid']}{Style.RESET}")
    print(f"  • {Style.BOLD}BSSID (MAC):{Style.RESET}      {Style.CYAN}{match['bssid']}{Style.RESET}")
    print(f"  • {Style.BOLD}Network State:{Style.RESET}    {status_tag}")
    print(f"  • {Style.BOLD}Signal Quality:{Style.RESET}   [{bar_str}] {bar_col}{sig_int}%{Style.RESET}  {Style.GRAY}({match['bars']}){Style.RESET}")
    print(f"  • {Style.BOLD}Frequency Band:{Style.RESET}   {Style.YELLOW}{band}{Style.RESET} {Style.DARK_GRAY}(Channel {match['chan']}, {match['freq']}){Style.RESET}")
    print(f"  • {Style.BOLD}Max Link Rate:{Style.RESET}    {match['rate']}")
    print(f"  • {Style.BOLD}Security Type:{Style.RESET}    {Style.PURPLE}{match['security']}{Style.RESET}")
    print(f"  • {Style.BOLD}Saved Profile:{Style.RESET}    {saved_tag}")

    if match["in_use"]:
        dev_res = subprocess.run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE", "dev"], capture_output=True, text=True).stdout
        wifi_dev = "wlan0"
        for l in dev_res.splitlines():
            if ":wifi:connected" in l:
                wifi_dev = l.split(":")[0]
                break
        ip_out = subprocess.run(["ip", "-4", "addr", "show", wifi_dev], capture_output=True, text=True).stdout
        ip_addr = ""
        for il in ip_out.splitlines():
            if "inet " in il:
                ip_addr = il.strip().split()[1]
                break
        rt_out = subprocess.run(["ip", "route", "show", "dev", wifi_dev], capture_output=True, text=True).stdout
        gw = ""
        for rl in rt_out.splitlines():
            if "default via" in rl:
                gw = rl.strip().split()[2]
                break
        print(f"\n  {Style.BOLD}ACTIVE INTERFACE TELEMETRY ({wifi_dev}):{Style.RESET}")
        if ip_addr:
            print(f"   {Style.DARK_GRAY}•{Style.RESET} IPv4 Address:   {Style.GREEN}{ip_addr}{Style.RESET}")
        if gw:
            print(f"   {Style.DARK_GRAY}•{Style.RESET} IPv4 Gateway:   {Style.CYAN}{gw}{Style.RESET}")

    print(box_footer())


def builtin_wifi(extra_args: Optional[List[str]] = None):
    args = extra_args or []
    if settings.IS_MACOS:
        return builtin_mac_wifi(extra_args or [])
    if not shutil.which("nmcli"):
        log_error("NetworkManager CLI (nmcli) is required for Wi-Fi management. Install: sudo pacman -S networkmanager")
        return

    if args and args[0] in ("-h", "--help", "help"):
        print(box_header("COREX WI-FI WORKSTATION MANAGER"))
        print(f"""
 {Style.BOLD}USAGE:{Style.RESET}
   cx wifi                         Launch interactive fzf Wi-Fi network selector
   cx wifi -s, --scan              Scan and print clean table of nearby wireless networks
   cx wifi -i, --status            Display active wireless connection & interface status
   cx wifi on / off                Toggle wireless radio power
   cx wifi connect <SSID> [pwd]    Directly connect to SSID (prompts if password missing)
   cx wifi disconnect              Disconnect active wireless connection
""")
        print(box_footer())
        return

    if args and args[0] in ("on", "enable"):
        subprocess.run(["nmcli", "radio", "wifi", "on"])
        log_success("Wireless radio enabled.")
        return

    if args and args[0] in ("off", "disable"):
        subprocess.run(["nmcli", "radio", "wifi", "off"])
        log_warn("Wireless radio disabled.")
        return

    if args and args[0] in ("disconnect", "down"):
        dev_res = subprocess.run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE", "dev"], capture_output=True, text=True).stdout
        for l in dev_res.splitlines():
            if ":wifi:connected" in l:
                dev = l.split(":")[0]
                subprocess.run(["nmcli", "dev", "disconnect", dev])
                log_success(f"Disconnected Wi-Fi interface {dev}.")
                return
        log_warn("No active Wi-Fi connection found to disconnect.")
        return

    if args and args[0] in ("connect", "join"):
        if len(args) < 2:
            log_error("Usage: cx wifi connect <SSID> [password]")
            return
        target_ssid = args[1]
        pwd = args[2] if len(args) > 2 else None
        if not pwd:
            saved_cons = subprocess.run(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show"], capture_output=True, text=True).stdout
            is_saved = any(f"{target_ssid}:802-11-wireless" in l for l in saved_cons.splitlines())
            if not is_saved:
                import getpass
                try:
                    pwd = getpass.getpass(f"Enter WPA/WPA2 password for '{target_ssid}' (leave blank if open): ")
                except KeyboardInterrupt:
                    print()
                    return
        cmd = ["nmcli", "dev", "wifi", "connect", target_ssid]
        if pwd:
            cmd.extend(["password", pwd])
        print(f" Connecting to {Style.BOLD}{target_ssid}{Style.RESET}...")
        res = subprocess.run(cmd)
        if res.returncode == 0:
            log_success(f"Successfully connected to '{target_ssid}'!")
        else:
            log_error(f"Failed to connect to '{target_ssid}'.")
        return

    if args and args[0] in ("-i", "--status", "status", "info"):
        print(box_header("ACTIVE WI-FI INTERFACE STATUS"))
        dev_res = subprocess.run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "dev"], capture_output=True, text=True).stdout
        wifi_dev = None
        active_con = None
        for l in dev_res.splitlines():
            parts = l.split(":")
            if len(parts) >= 4 and parts[1] == "wifi":
                wifi_dev = parts[0]
                if parts[2] == "connected":
                    active_con = parts[3]
                break

        radio_state = subprocess.run(["nmcli", "radio", "wifi"], capture_output=True, text=True).stdout.strip()
        print(f"  • {Style.BOLD}Radio State:{Style.RESET}      {Style.GREEN if radio_state == 'enabled' else Style.RED}{radio_state.upper()}{Style.RESET}")
        print(f"  • {Style.BOLD}Wi-Fi Device:{Style.RESET}     {Style.CYAN}{wifi_dev or 'None'}{Style.RESET}")

        if active_con and wifi_dev:
            print(f"  • {Style.BOLD}Connected SSID:{Style.RESET}   {Style.WHITE}{Style.BOLD}{active_con}{Style.RESET}")
            active_ap = subprocess.run(["nmcli", "-t", "-f", "ACTIVE,SSID,BSSID,CHAN,FREQ,RATE,SIGNAL,BARS,SECURITY", "dev", "wifi"], capture_output=True, text=True).stdout
            for al in active_ap.splitlines():
                if al.startswith("yes:"):
                    ap_parts = re.split(r'(?<!\\):', al)
                    ap_parts = [p.replace('\\:', ':').strip() for p in ap_parts]
                    if len(ap_parts) >= 9:
                        sig = int(ap_parts[6]) if ap_parts[6].isdigit() else 0
                        col = Style.GREEN if sig >= 70 else (Style.YELLOW if sig >= 40 else Style.RED)
                        print(f"  • {Style.BOLD}BSSID (MAC):{Style.RESET}      {Style.CYAN}{ap_parts[2]}{Style.RESET}")
                        print(f"  • {Style.BOLD}Signal Quality:{Style.RESET}   {col}{sig}%{Style.RESET}  {Style.GRAY}({ap_parts[7]}){Style.RESET}")
                        print(f"  • {Style.BOLD}Frequency Band:{Style.RESET}   {Style.YELLOW}{ap_parts[4]}{Style.RESET} (Channel {ap_parts[3]})")
                        print(f"  • {Style.BOLD}Link Bitrate:{Style.RESET}     {ap_parts[5]}")
                        print(f"  • {Style.BOLD}Security Type:{Style.RESET}    {Style.PURPLE}{ap_parts[8]}{Style.RESET}")
                    break

            ip_out = subprocess.run(["ip", "-4", "addr", "show", wifi_dev], capture_output=True, text=True).stdout
            for il in ip_out.splitlines():
                if "inet " in il:
                    print(f"  • {Style.BOLD}IPv4 Address:{Style.RESET}     {Style.GREEN}{il.strip().split()[1]}{Style.RESET}")
                    break
            rt_out = subprocess.run(["ip", "route", "show", "dev", wifi_dev], capture_output=True, text=True).stdout
            for rl in rt_out.splitlines():
                if "default via" in rl:
                    print(f"  • {Style.BOLD}IPv4 Gateway:{Style.RESET}     {Style.CYAN}{rl.strip().split()[2]}{Style.RESET}")
                    break
        else:
            print(f"  • {Style.BOLD}Connection State:{Style.RESET} {Style.YELLOW}Disconnected{Style.RESET}")
        print(box_footer())
        return

    if args and args[0] in ("-s", "--scan", "scan", "list"):
        print(box_header("NEARBY WI-FI ACCESS POINTS"))
        print(f" Scanning surrounding wireless spectrum...\n")
        networks = _parse_wifi_scan()
        if not networks:
            print(f"  {Style.YELLOW}No wireless networks detected.{Style.RESET}")
            print(box_footer())
            return
        print(f" {'':<2} {'SSID':<24} {'SIGNAL':<8} {'BARS':<8} {'FREQ':<10} {'CHAN':<6} {'RATE':<12} {'SECURITY'}")
        print(f" {Style.DARK_GRAY}{'─' * 88}{Style.RESET}")
        for n in networks:
            sig = int(n["signal"]) if str(n["signal"]).isdigit() else 0
            sig_col = Style.GREEN if sig >= 70 else (Style.YELLOW if sig >= 40 else Style.RED)
            in_use_mark = f"{Style.GREEN}★{Style.RESET}" if n["in_use"] else " "
            ssid_disp = f"{Style.BOLD}{n['ssid'][:23]:<24}{Style.RESET}" if n["in_use"] else f"{n['ssid'][:23]:<24}"
            freq_band = "2.4G" if "24" in str(n["freq"]) else ("5G" if "5" in str(n["freq"]) else "6G")
            print(f" {in_use_mark} {ssid_disp} {sig_col}{sig:>3}%{Style.RESET}    {n['bars']:<8} {Style.YELLOW}{freq_band:<10}{Style.RESET} {n['chan']:<6} {n['rate']:<12} {Style.PURPLE}{n['security'][:20]}{Style.RESET}")
        print(box_footer())
        return

    # Interactive fzf mode
    if not shutil.which("fzf"):
        builtin_wifi(["--scan"])
        return

    networks = _parse_wifi_scan()
    if not networks:
        log_warn("No wireless networks found nearby.")
        return

    self_exe = self_command()
    fzf_lines = []
    for n in networks:
        in_use_sym = "★" if n["in_use"] else "•"
        sig = int(n["signal"]) if str(n["signal"]).isdigit() else 0
        freq_band = "2.4G" if "24" in str(n["freq"]) else ("5G" if "5" in str(n["freq"]) else "6G")
        fzf_lines.append(f"{in_use_sym}\t{n['ssid']}\t{sig}%\t{n['bars']}\t{freq_band} Ch{n['chan']}\t{n['security']}\t{n['bssid']}")

    fzf_input = "\n".join(fzf_lines)
    preview_cmd = f"{self_exe} __preview_wifi {{2}} {{7}}"
    fzf_cmd = [
        "fzf",
        "--delimiter=\t",
        "--with-nth=1,2,3,4,5,6",
        "--prompt=  ◈ Select Wi-Fi Network ❯ ",
        "--header= [Enter] Connect / Options  │  [ESC] Quit ",
        "--header-label= WI-FI NETWORKS ",
        "--header-label-pos=3",
        "--border=rounded",
        "--border-label= CoreX Wi-Fi Studio ",
        "--border-label-pos=3",
        "--preview", preview_cmd,
        "--preview-window=right:45%:border-rounded:wrap",
        "--height=85%",
    ]
    try:
        proc = subprocess.Popen(fzf_cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        out, _ = proc.communicate(input=fzf_input)
        if proc.returncode != 0 or not out.strip():
            return
        selected_parts = out.strip().split("\t")
        selected_ssid = selected_parts[1]
        is_connected = (selected_parts[0] == "★")

        if is_connected:
            print(f"\n {Style.BOLD}Active Network:{Style.RESET} {Style.CYAN}{selected_ssid}{Style.RESET}")
            print(f"  [1] Reconnect")
            print(f"  [2] Disconnect")
            print(f"  [3] Forget Saved Profile")
            print(f"  [4] Show Diagnostics")
            print(f"  [Q] Exit")
            ans = input(f" Select action [1-4, Q]: ").strip().lower()
            if ans == "1":
                subprocess.run(["nmcli", "dev", "wifi", "connect", selected_ssid])
            elif ans == "2":
                builtin_wifi(["disconnect"])
            elif ans == "3":
                subprocess.run(["nmcli", "connection", "delete", selected_ssid])
                log_success(f"Profile '{selected_ssid}' removed.")
            elif ans == "4":
                builtin_wifi(["--status"])
        else:
            builtin_wifi(["connect", selected_ssid])
    except KeyboardInterrupt:
        pass
