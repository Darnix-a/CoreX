"""ComfyUI, Ollama and local model selection."""

from pathlib import Path
from typing import Any
from typing import Dict
from typing import List
from typing import Optional
from typing import Tuple
import os
import shutil
import subprocess
import sys

from . import macos_native as corex_macos
from . import settings
from .config import CoreXConfig, get_default_editor
from .fzf import run_fzf
from .platform_utils import copy_to_clipboard, detect_package_manager, get_install_hint, open_url, os_name, self_command, send_notification
from .settings import CONFIG_FILE
from .style import Style, box_footer, box_header, log_error, log_info, log_step, log_success, log_warn

# ---------------------------------------------------------------------------
# BUILT-IN POWER UTILITIES
# ---------------------------------------------------------------------------
def get_nvidia_vram() -> Tuple[Optional[int], Optional[int]]:
    if not shutil.which("nvidia-smi"):
        return None, None
    try:
        res = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total,memory.free", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            check=True,
        )
        line = res.stdout.strip().splitlines()[0]
        tot, free = [int(x.strip()) for x in line.split(",")]
        return tot, free
    except Exception:
        return None, None


def builtin_comfy_boot(cfg: CoreXConfig, dry_run: bool = False, extra_args: Optional[List[str]] = None):
    import socket
    log_info("Inspecting ComfyUI workspace environment...")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.2)
        try:
            s.connect((cfg.comfyui_host, cfg.comfyui_port))
            url = f"http://{cfg.comfyui_host}:{cfg.comfyui_port}"
            log_success(f"ComfyUI is ALREADY ACTIVE on {url}!")
            if not dry_run and cfg.comfyui_auto_browser:
                open_url(url)
            return
        except (ConnectionRefusedError, TimeoutError, OSError):
            pass

    comfy_dir = cfg.comfyui_path
    if not (comfy_dir / "main.py").exists():
        for c in [Path.home() / "ComfyUI", Path.home() / "comfyui", Path.cwd()]:
            if (c / "main.py").exists():
                comfy_dir = c
                break

    if not (comfy_dir / "main.py").exists():
        log_error(f"Could not locate ComfyUI at '{comfy_dir}'. Check ~/.config/corex/config.toml")
        return

    python_bin = sys.executable
    for v in [cfg.comfyui_venv, "venv", ".venv", "env"]:
        p = comfy_dir / v / "bin" / "python"
        if p.exists() and os.access(p, os.X_OK):
            python_bin = str(p)
            break

    total_vram, free_vram = get_nvidia_vram()
    vram_flag = "--normalvram"
    if free_vram is not None and total_vram is not None:
        log_step("GPU VRAM Free", f"{free_vram} MiB / {total_vram} MiB")
        if free_vram >= cfg.vram_high_threshold_mb:
            vram_flag = "--highvram"
        elif free_vram < cfg.vram_low_threshold_mb:
            vram_flag = "--lowvram"
        log_step("Memory Profile", f"{Style.GREEN}{vram_flag}{Style.RESET}")

    env = os.environ.copy()
    cmd = [python_bin, "main.py", "--listen", cfg.comfyui_host, "--port", str(cfg.comfyui_port)]
    if settings.IS_MACOS:
        env.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    else:
        env["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
        cmd.append(vram_flag)
    cmd.extend(cfg.comfyui_extra_flags)
    if extra_args:
        cmd.extend(extra_args)

    log_step("Boot Command", " ".join(cmd))
    if dry_run:
        print(f"{Style.YELLOW}[DRY-RUN]{Style.RESET} {' '.join(cmd)} (cwd: {comfy_dir})")
        return

    url = f"http://{cfg.comfyui_host}:{cfg.comfyui_port}"
    if cfg.comfyui_notify:
        send_notification("CoreX AI Launcher", f"Booting ComfyUI on {url}")

    if cfg.comfyui_auto_browser:
        open_url(url)

    log_success(f"Launching ComfyUI server at {url} (Ctrl+C to stop)...")
    subprocess.run(cmd, cwd=comfy_dir, env=env)


def builtin_ollama_ps(cfg: CoreXConfig):
    import json
    import urllib.request
    api_url = cfg.ollama_url.rstrip("/")
    try:
        req = urllib.request.Request(f"{api_url}/api/ps", headers={"User-Agent": "CoreX"})
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = data.get("models", [])
            print(box_header("OLLAMA LOADED MODELS IN VRAM"))
            if not models:
                print(f" {Style.GREEN}✔ Zero models currently occupying GPU memory.{Style.RESET}")
            else:
                print(f" {Style.BOLD}{'MODEL':<28} {'SIZE IN VRAM':<16} {'EXPIRES':<15}{Style.RESET}")
                print(f" {Style.DARK_GRAY}{'─' * 62}{Style.RESET}")
                for m in models:
                    name = m.get("name", "unknown")
                    vram_mb = m.get("size_vram", 0) / (1024 * 1024)
                    exp = m.get("expires_at", "")[:19].replace("T", " ")
                    print(f" {Style.CYAN}{name:<28}{Style.RESET} {vram_mb:>8.1f} MiB      {Style.GRAY}{exp}{Style.RESET}")
            print(box_footer())
    except Exception as e:
        log_error(f"Cannot reach Ollama daemon at {api_url}: {e}")


def builtin_ollama_drop(cfg: CoreXConfig):
    import json
    import urllib.request
    api_url = cfg.ollama_url.rstrip("/")
    try:
        req = urllib.request.Request(f"{api_url}/api/ps", headers={"User-Agent": "CoreX"})
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = data.get("models", [])
            if not models:
                log_success("No models currently in VRAM.")
                return

            for m in models:
                name = m.get("name")
                payload = json.dumps({"model": name, "keep_alive": 0}).encode("utf-8")
                post_req = urllib.request.Request(f"{api_url}/api/generate", data=payload, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(post_req, timeout=3.0) as _:
                    log_success(f"Evicted '{name}' from GPU VRAM.")
    except Exception as e:
        log_error(f"Failed evicting models: {e}")


def ensure_ollama_ready(cfg: CoreXConfig) -> Tuple[bool, str]:
    """Ensures Ollama binary is installed, daemon is running, and an AI model is pulled.
    Returns (success, active_model_name)."""
    import json
    import time
    import urllib.request
    import urllib.error

    api_url = cfg.ollama_url.rstrip("/")

    # 1. Check binary existence
    if not shutil.which("ollama"):
        print(f"\n{box_header('OLLAMA AI SUBSYSTEM SETUP REQUIRED', color=Style.YELLOW)}")
        print(f" {Style.BOLD}Ollama was not found in your system PATH.{Style.RESET}")
        print(f" CoreX requires Ollama to run offline AI models locally.")

        pm, install_prefix, _, _ = detect_package_manager()
        if not pm or not install_prefix:
            print(f" {Style.RED}{get_install_hint('ollama')}.{Style.RESET}")
            print(box_footer(color=Style.YELLOW))
            return False, ""

        install_cmd = f"{install_prefix} ollama"
        print(f" Automated install command: {Style.CYAN}{install_cmd}{Style.RESET}")
        print(box_footer(color=Style.YELLOW))

        try:
            ans = input(f" {Style.BOLD}Install Ollama now? [Y/n]: {Style.RESET}").strip().lower()
            if ans not in ("", "y", "yes"):
                log_warn("Ollama installation aborted.")
                return False, ""
        except (KeyboardInterrupt, EOFError):
            print()
            return False, ""

        log_info(f"Installing Ollama via: {install_cmd} ...")
        res = subprocess.run(install_cmd, shell=True)
        if res.returncode != 0 or not shutil.which("ollama"):
            log_error("Ollama installation failed or binary still not in PATH.")
            return False, ""
        log_success("Ollama binary installed successfully!")

    # 2. Check daemon health & auto-boot
    def probe_daemon() -> bool:
        try:
            req = urllib.request.Request(f"{api_url}/api/tags", headers={"User-Agent": "CoreX"})
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                return resp.status == 200
        except Exception:
            return False

    if not probe_daemon():
        if not cfg.ollama_auto_boot:
            log_error(f"Ollama daemon is not reachable at {api_url} and auto_boot is disabled.")
            return False, ""

        log_info("Ollama daemon is inactive. Booting background service...")

        started = False
        if shutil.which("systemd-run"):
            res = subprocess.run(
                ["systemd-run", "--user", "--unit=corex-ollama", "ollama", "serve"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            if res.returncode == 0:
                started = True

        if not started:
            log_dir = Path.home() / ".local" / "share" / "corex"
            log_dir.mkdir(parents=True, exist_ok=True)
            log_file = log_dir / "ollama.log"
            with open(log_file, "a") as lf:
                subprocess.Popen(
                    ["ollama", "serve"],
                    stdout=lf,
                    stderr=lf,
                    preexec_fn=os.setpgrp
                )
            started = True

        # Wait for daemon to become ready (up to 12s with spinner)
        sys.stdout.write(" Connecting to Ollama daemon ")
        sys.stdout.flush()
        spinner = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        spin_idx = 0
        live = False
        t_start = time.time()
        while time.time() - t_start < 12.0:
            if probe_daemon():
                live = True
                break
            sys.stdout.write(f"\b{spinner[spin_idx % len(spinner)]}")
            sys.stdout.flush()
            spin_idx += 1
            time.sleep(0.3)

        sys.stdout.write("\b ")
        if live:
            sys.stdout.write(f"{Style.GREEN}✔ Connected!{Style.RESET}\n")
        else:
            sys.stdout.write(f"{Style.RED}✖ Timed out waiting for Ollama on port 11434.{Style.RESET}\n")
            log_error(f"Failed to start or connect to Ollama server at {api_url}.")
            return False, ""

    # 3. Model availability & auto-pull
    models = []
    try:
        req = urllib.request.Request(f"{api_url}/api/tags", headers={"User-Agent": "CoreX"})
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = [m.get("name") for m in data.get("models", []) if m.get("name")]
    except Exception as e:
        log_error(f"Failed to query Ollama models: {e}")
        return False, ""

    target_model = cfg.ollama_model or "qwen2.5-coder:1.5b"
    found_model = None
    for m in models:
        if m == target_model or (":" not in target_model and m == f"{target_model}:latest") or (target_model.endswith(":latest") and m == target_model[:-7]):
            found_model = m
            break

    if found_model:
        return True, found_model

    if models:
        # User already has another model installed, use it!
        log_info(f"Target model '{target_model}' not found, using installed model '{models[0]}'.")
        return True, models[0]

    # No models installed at all
    print(f"\n{box_header('INITIAL AI MODEL SETUP', color=Style.CYAN)}")
    print(f" {Style.BOLD}No local AI models are currently downloaded.{Style.RESET}")
    print(f" Recommended: {Style.GREEN}{Style.BOLD}{target_model}{Style.RESET} (~980MB, fast, state-of-the-art for Linux CLI & code)")
    print(f" Storage directory: ~/.ollama/models")
    print(box_footer(color=Style.CYAN))

    try:
        ans = input(f" {Style.BOLD}Pull '{target_model}' now? [Y/n]: {Style.RESET}").strip().lower()
        if ans not in ("", "y", "yes"):
            log_warn("Model download skipped. CoreX AI cannot run without a model.")
            return False, ""
    except (KeyboardInterrupt, EOFError):
        print()
        return False, ""

    log_info(f"Downloading model '{target_model}' via Ollama...")
    res = subprocess.run(["ollama", "pull", target_model])
    if res.returncode != 0:
        log_error(f"Failed to pull model '{target_model}'.")
        return False, ""

    log_success(f"Model '{target_model}' downloaded and ready!")
    return True, target_model


def builtin_ai_ask(query: Optional[str], cfg: CoreXConfig):
    """Interactive AI Terminal Copilot: queries local Ollama, streams response,
    and provides one-key command execution, clipboard copy, or editor modification."""
    import json
    import re
    import urllib.request
    import urllib.error

    ready, model = ensure_ollama_ready(cfg)
    if not ready or not model:
        return

    prompt_text = (query or "").strip()
    if not prompt_text:
        try:
            print(f"\n{Style.BOLD}╭─ COREX AI TERMINAL COPILOT ────────────────────────────────────────╮{Style.RESET}")
            print(f" {Style.GRAY}Active Model:{Style.RESET} {Style.CYAN}{model}{Style.RESET} | {Style.GRAY}Host:{Style.RESET} {cfg.ollama_url}")
            print(f"{Style.BOLD}╰────────────────────────────────────────────────────────────────────╯{Style.RESET}")
            prompt_text = input(f" {Style.BOLD}Ask CoreX AI > {Style.RESET}").strip()
        except (KeyboardInterrupt, EOFError):
            print()
            return

    if not prompt_text:
        log_warn("No prompt provided.")
        return

    # Detect local system context
    distro = os_name()
    import getpass
    shell_name = Path(os.environ.get("SHELL", "/bin/sh")).name
    user = getpass.getuser()
    cwd = os.getcwd()

    system_prompt = (
        f"You are CoreX AI, a terminal copilot for the user’s operating system. "
        f"The user is running {distro}, shell: {shell_name}, user: {user}, cwd: {cwd}. "
        "Your task is to provide the exact, optimal terminal command to solve their request.\n"
        "Rules:\n"
        "1. Put the primary runnable command inside a single ```bash code block.\n"
        "2. Keep explanations ultra-concise (1-3 sentences maximum).\n"
        "3. No pleasantries, greetings, or conversational fluff.\n"
        "4. If flags or arguments are dangerous, add a brief warning."
    )

    api_url = cfg.ollama_url.rstrip("/")
    payload = json.dumps({
        "model": model,
        "prompt": prompt_text,
        "system": system_prompt,
        "stream": True,
    }).encode("utf-8")

    print(f"\n{Style.BOLD}◈ Generating solution using {Style.CYAN}{model}{Style.RESET}...\n")

    full_response = []
    try:
        req = urllib.request.Request(
            f"{api_url}/api/generate",
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": settings.USER_AGENT}
        )
        with urllib.request.urlopen(req, timeout=120.0) as resp:
            for raw_line in resp:
                if not raw_line:
                    continue
                try:
                    chunk = json.loads(raw_line.decode("utf-8"))
                    token = chunk.get("response", "")
                    sys.stdout.write(token)
                    sys.stdout.flush()
                    full_response.append(token)
                    if chunk.get("done"):
                        break
                except Exception:
                    continue
    except urllib.error.URLError as e:
        log_error(f"Inference stream failed: {e}")
        return
    except KeyboardInterrupt:
        print(f"\n{Style.YELLOW}[Interrupted]{Style.RESET}")
        return

    print()
    response_text = "".join(full_response)

    # Extract command from code block if present
    match = re.search(r"```(?:bash|sh)?\s*\n(.*?)\n```", response_text, re.DOTALL)
    detected_cmd = ""
    if match:
        detected_cmd = match.group(1).strip()
    else:
        inline_match = re.search(r"`([^`]+)`", response_text)
        if inline_match and "\n" not in inline_match.group(1):
            detected_cmd = inline_match.group(1).strip()

    if not detected_cmd:
        return

    # Render interactive execution panel
    print(f"\n{box_header('ACTION EXECUTION', color=Style.GREEN)}")
    print(f" {Style.BOLD}Detected Shell Command:{Style.RESET}")
    for line in detected_cmd.splitlines():
        print(f"   {Style.CYAN}{Style.BOLD}{line}{Style.RESET}")
    print(f"{Style.DARK_GRAY}{'─' * 70}{Style.RESET}")
    print(f" {Style.BOLD}[ENTER]{Style.RESET} Execute now   {Style.BOLD}[Y]{Style.RESET} Copy to clipboard   {Style.BOLD}[E]{Style.RESET} Edit in $EDITOR   {Style.BOLD}[Esc/Q]{Style.RESET} Dismiss")
    print(box_footer(color=Style.GREEN))

    # Read keystroke
    action = None
    if sys.stdin.isatty():
        try:
            import termios
            import tty
            fd = sys.stdin.fileno()
            old_settings = termios.tcgetattr(fd)
            try:
                tty.setraw(fd)
                ch = sys.stdin.read(1)
                if ch in ("\r", "\n"):
                    action = "execute"
                elif ch.lower() in ("y", "c"):
                    action = "copy"
                elif ch.lower() == "e":
                    action = "edit"
                elif ch.lower() in ("q", "\x03", "\x1b"):
                    action = "quit"
            finally:
                termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
        except Exception:
            pass

    if not action:
        try:
            val = input(f" Action [Enter:run / y:copy / e:edit / q:cancel]: ").strip().lower()
            if val in ("", "run", "r"):
                action = "execute"
            elif val in ("y", "c", "copy"):
                action = "copy"
            elif val in ("e", "edit"):
                action = "edit"
            else:
                action = "quit"
        except (KeyboardInterrupt, EOFError):
            action = "quit"

    if action == "execute":
        print(f"\n{Style.BOLD}Executing:{Style.RESET} {detected_cmd}\n")
        subprocess.run(detected_cmd, shell=True)
    elif action == "copy":
        copied = copy_to_clipboard(detected_cmd)
        if copied:
            log_success("Command copied to system clipboard!")
        else:
            log_warn("Could not copy to the system clipboard.")
    elif action == "edit":
        import tempfile
        ed = get_default_editor(cfg)
        with tempfile.NamedTemporaryFile("w+", suffix=".sh", delete=False) as tf:
            tf.write(f"#!/usr/bin/env bash\n# Edit CoreX AI Command:\n{detected_cmd}\n")
            tmp_path = tf.name
        try:
            subprocess.run([ed, tmp_path])
            mod_lines = [l for l in Path(tmp_path).read_text().splitlines() if l.strip() and not l.startswith("#")]
            if mod_lines:
                edited_cmd = "\n".join(mod_lines)
                print(f"\n{Style.BOLD}Executing edited command:{Style.RESET}\n{edited_cmd}\n")
                subprocess.run(edited_cmd, shell=True)
        finally:
            Path(tmp_path).unlink(missing_ok=True)
    else:
        print()


def get_hardware_profile() -> Dict[str, Any]:
    """Detects GPU VRAM and System RAM to calculate model performance compatibility."""
    profile = {
        "gpu_name": "CPU Only",
        "vram_total_mb": 0,
        "vram_free_mb": 0,
        "ram_total_mb": 0,
        "ram_avail_mb": 0,
        "has_gpu": False,
    }

    if settings.IS_MACOS:
        total, available = corex_macos.memory_mib()
        apple_silicon = corex_macos.output("sysctl", "-n", "hw.optional.arm64") == "1"
        profile.update(
            gpu_name="Apple Silicon (Metal)" if apple_silicon else "Mac (CPU compatibility estimate)",
            ram_total_mb=total, ram_avail_mb=available or 0,
            has_gpu=apple_silicon, unified_memory=apple_silicon,
        )
        return profile

    # 1. Probe Nvidia GPU
    if shutil.which("nvidia-smi"):
        try:
            res = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                timeout=1.5,
            )
            if res.returncode == 0 and res.stdout.strip():
                parts = [p.strip() for p in res.stdout.strip().splitlines()[0].split(",")]
                if len(parts) >= 3:
                    profile["gpu_name"] = parts[0]
                    profile["vram_total_mb"] = int(float(parts[1]))
                    profile["vram_free_mb"] = int(float(parts[2]))
                    profile["has_gpu"] = True
        except Exception:
            pass

    # 2. Probe AMD / Intel DRM sysfs
    if not profile["has_gpu"]:
        try:
            vram_files = list(Path("/sys/class/drm").glob("card*/device/mem_info_vram_total"))
            if vram_files:
                bytes_val = int(vram_files[0].read_text().strip())
                mb_val = bytes_val // (1024 * 1024)
                if mb_val > 512:
                    profile["gpu_name"] = "AMD/Intel DRM GPU"
                    profile["vram_total_mb"] = mb_val
                    profile["vram_free_mb"] = mb_val
                    profile["has_gpu"] = True
        except Exception:
            pass

    # 3. Probe System RAM (/proc/meminfo)
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    profile["ram_total_mb"] = int(line.split()[1]) // 1024
                elif line.startswith("MemAvailable:"):
                    profile["ram_avail_mb"] = int(line.split()[1]) // 1024
    except Exception:
        profile["ram_total_mb"] = 16384
        profile["ram_avail_mb"] = 8192

    return profile


MODEL_CATALOG = [
    {
        "name": "qwen2.5-coder:1.5b",
        "params": "1.5B",
        "disk_gb": 0.98,
        "vram_mb": 1500,
        "category": "Code / CLI",
        "desc": "Ultra-fast Linux CLI & Python scripting assistant. Minimal footprint.",
    },
    {
        "name": "qwen2.5-coder:7b",
        "params": "7B",
        "disk_gb": 4.7,
        "vram_mb": 5500,
        "category": "Code / CLI",
        "desc": "State-of-the-art coding powerhouse. Full terminal scripting & deep debugging.",
    },
    {
        "name": "qwen2.5-coder:14b",
        "params": "14B",
        "disk_gb": 9.0,
        "vram_mb": 10500,
        "category": "Code / CLI",
        "desc": "Heavyweight systems programming model. Complex refactoring & architecture.",
    },
    {
        "name": "deepseek-r1:1.5b",
        "params": "1.5B",
        "disk_gb": 1.1,
        "vram_mb": 1800,
        "category": "Reasoning",
        "desc": "Lightweight Chain-of-Thought reasoning. Fast logic & math solving.",
    },
    {
        "name": "deepseek-r1:7b",
        "params": "7B",
        "disk_gb": 4.7,
        "vram_mb": 5500,
        "category": "Reasoning",
        "desc": "DeepSeek reasoning engine distilled into Qwen 7B. Highly capable logic.",
    },
    {
        "name": "deepseek-r1:8b",
        "params": "8B",
        "disk_gb": 4.9,
        "vram_mb": 6000,
        "category": "Reasoning",
        "desc": "DeepSeek reasoning engine distilled into Llama 8B. Broad knowledge & analysis.",
    },
    {
        "name": "deepseek-r1:14b",
        "params": "14B",
        "disk_gb": 9.0,
        "vram_mb": 10500,
        "category": "Reasoning",
        "desc": "Advanced reasoning & mathematics. High accuracy on difficult tasks.",
    },
    {
        "name": "deepseek-r1:32b",
        "params": "32B",
        "disk_gb": 19.0,
        "vram_mb": 21000,
        "category": "Heavyweight",
        "desc": "Near-frontier reasoning power. Requires large VRAM or RAM offload.",
    },
    {
        "name": "llama3.2:1b",
        "params": "1B",
        "disk_gb": 1.3,
        "vram_mb": 1700,
        "category": "General",
        "desc": "Ultra-compact Meta model. Blazing inference speed on any machine.",
    },
    {
        "name": "llama3.2:3b",
        "params": "3B",
        "disk_gb": 2.0,
        "vram_mb": 3000,
        "category": "General",
        "desc": "Balanced speed and general knowledge. Great all-rounder daily driver.",
    },
    {
        "name": "llama3.1:8b",
        "params": "8B",
        "disk_gb": 4.7,
        "vram_mb": 5800,
        "category": "General",
        "desc": "Gold-standard open weights model. Excellent creative and analytical skills.",
    },
    {
        "name": "mistral:7b",
        "params": "7B",
        "disk_gb": 4.1,
        "vram_mb": 5200,
        "category": "General",
        "desc": "Original fast instruction follower. High performance per parameter.",
    },
    {
        "name": "phi4:14b",
        "params": "14B",
        "disk_gb": 9.1,
        "vram_mb": 10800,
        "category": "Reasoning",
        "desc": "Microsoft Phi-4 reasoning model. High synthetic training density.",
    },
    {
        "name": "qwen2.5:32b",
        "params": "32B",
        "disk_gb": 19.0,
        "vram_mb": 21000,
        "category": "Heavyweight",
        "desc": "Elite 32B model. Highly intelligent, requires significant system resources.",
    },
]


def rate_model_compatibility(vram_req_mb: int, hw: Dict[str, Any]) -> Dict[str, Any]:
    """Calculates hardware compatibility tier, color badge, and tok/s estimation."""
    vram = hw.get("vram_total_mb", 0)
    ram = hw.get("ram_total_mb", 0)

    if hw.get("unified_memory") and ram:
        ratio = vram_req_mb / ram
        fits = ratio <= 0.70
        return {
            "tier": "UNIFIED MEMORY" if fits else "MEMORY LIMITED",
            "badge": "🟢 METAL" if fits else "🟠 TIGHT",
            "color": Style.GREEN if fits else Style.YELLOW,
            "fit": f"{ratio:.0%} of unified memory (estimate)",
            "est_speed": "Varies by chip and model",
            "note": "CPU and GPU share physical memory. Leave room for macOS, other apps and model context.",
            "playable": fits,
        }
    if vram > 0:
        ratio = vram_req_mb / vram
        if ratio <= 0.35:
            return {
                "tier": "BLAZING",
                "badge": "🟢 BLAZING",
                "color": Style.GREEN,
                "fit": "100% GPU VRAM",
                "est_speed": "~85-130 tok/s",
                "note": f"Fits effortlessly in VRAM ({ratio*100:.0f}% used). Blazing instant generation.",
                "playable": True,
            }
        elif ratio <= 0.80:
            return {
                "tier": "OPTIMAL",
                "badge": "🟢 OPTIMAL",
                "color": Style.GREEN,
                "fit": "100% GPU VRAM",
                "est_speed": "~45-75 tok/s",
                "note": f"Runs fully accelerated inside GPU VRAM ({ratio*100:.0f}% used). Smooth & fast.",
                "playable": True,
            }
        elif ratio <= 0.98:
            return {
                "tier": "TIGHT FIT",
                "badge": "🟡 TIGHT",
                "color": Style.YELLOW,
                "fit": "100% GPU VRAM",
                "est_speed": "~25-35 tok/s",
                "note": f"Fits inside VRAM ({ratio*100:.0f}% used), but long context may cause offload.",
                "playable": True,
            }
        elif vram_req_mb <= (vram + ram * 0.70):
            spill_gb = (vram_req_mb - vram) / 1024
            return {
                "tier": "RAM OFFLOAD",
                "badge": "🟠 RAM-SPLIT",
                "color": Style.YELLOW,
                "fit": f"VRAM + {spill_gb:.1f}GB RAM",
                "est_speed": "~8-18 tok/s",
                "note": f"Exceeds VRAM by {spill_gb:.1f}GB. Offloaded layers run on CPU/RAM at reduced speed.",
                "playable": True,
            }
        else:
            return {
                "tier": "TOO HEAVY",
                "badge": "🔴 TOO HEAVY",
                "color": Style.RED,
                "fit": "Exceeds Capacity",
                "est_speed": "<3 tok/s",
                "note": f"Model requires ~{vram_req_mb/1024:.1f}GB VRAM/RAM. Will cause thrashing or crash.",
                "playable": False,
            }
    else:
        # CPU-only machine
        if vram_req_mb <= (ram * 0.45):
            return {
                "tier": "CPU OPTIMAL",
                "badge": "🟡 CPU OK",
                "color": Style.YELLOW,
                "fit": "100% System RAM",
                "est_speed": "~15-25 tok/s",
                "note": "Runs in system RAM on CPU. Solid performance for lightweight model.",
                "playable": True,
            }
        elif vram_req_mb <= (ram * 0.75):
            return {
                "tier": "CPU HEAVY",
                "badge": "🟠 CPU HEAVY",
                "color": Style.YELLOW,
                "fit": "Heavy System RAM",
                "est_speed": "~5-12 tok/s",
                "note": "High RAM utilization on CPU. Usable but slower token generation.",
                "playable": True,
            }
        else:
            return {
                "tier": "TOO HEAVY",
                "badge": "🔴 TOO HEAVY",
                "color": Style.RED,
                "fit": "Exceeds RAM",
                "est_speed": "<2 tok/s",
                "note": "Model size exceeds available physical RAM.",
                "playable": False,
            }


def is_model_installed(target_name: str, installed_models: Dict[str, Any]) -> bool:
    """Checks if a target model is present in installed Ollama models, respecting tags."""
    if not target_name or not installed_models:
        return False
    if target_name in installed_models:
        return True
    if ":" not in target_name and f"{target_name}:latest" in installed_models:
        return True
    if target_name.endswith(":latest") and target_name[:-7] in installed_models:
        return True
    return False


def set_config_ai_model(model_name: str):
    """Persists chosen model to ~/.config/corex/config.toml under [ai]."""
    cfg_file = CONFIG_FILE
    if not cfg_file.exists():
        return
    text = cfg_file.read_text(encoding="utf-8")
    import re
    if re.search(r'^\s*model\s*=\s*".*?"', text, re.MULTILINE):
        new_text = re.sub(r'^\s*model\s*=\s*".*?"', f'model = "{model_name}"', text, flags=re.MULTILINE)
    elif "[ai]" in text:
        new_text = text.replace("[ai]", f'[ai]\nmodel = "{model_name}"')
    else:
        new_text = text + f'\n[ai]\nmodel = "{model_name}"\n'
    cfg_file.write_text(new_text, encoding="utf-8")


def render_model_preview(model_name: str, cfg: CoreXConfig):
    """Renders real-time ANSI preview card for FZF model chooser."""
    import json
    import urllib.request

    hw = get_hardware_profile()
    raw_name = model_name.split()[0].strip() if model_name else ""

    spec = next((m for m in MODEL_CATALOG if m["name"] == raw_name), None)
    if not spec:
        spec = {
            "name": raw_name,
            "params": "Local",
            "disk_gb": 4.0,
            "vram_mb": 5000,
            "category": "Custom Model",
            "desc": "Locally installed or external model.",
        }

    rating = rate_model_compatibility(spec["vram_mb"], hw)

    installed = False
    size_str = f"{spec['disk_gb']:.1f} GB"
    api_url = cfg.ollama_url.rstrip("/")
    try:
        req = urllib.request.Request(f"{api_url}/api/tags", headers={"User-Agent": "CoreX"})
        with urllib.request.urlopen(req, timeout=1.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            for m in data.get("models", []):
                m_name = m.get("name", "")
                if m_name == raw_name or (":" not in raw_name and m_name == f"{raw_name}:latest") or (raw_name.endswith(":latest") and m_name == raw_name[:-7]):
                    installed = True
                    sz_bytes = m.get("size", 0)
                    if sz_bytes:
                        size_str = f"{sz_bytes / (1024**3):.2f} GB (On Disk)"
                    break
    except Exception:
        pass

    in_vram = False
    try:
        req = urllib.request.Request(f"{api_url}/api/ps", headers={"User-Agent": "CoreX"})
        with urllib.request.urlopen(req, timeout=1.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            for m in data.get("models", []):
                m_name = m.get("name", "")
                if m_name == raw_name or (":" not in raw_name and m_name == f"{raw_name}:latest") or (raw_name.endswith(":latest") and m_name == raw_name[:-7]):
                    in_vram = True
                    break
    except Exception:
        pass

    active_model = cfg.ollama_model
    div = f"  {Style.DARK_GRAY}" + "─" * 52 + f"{Style.RESET}"

    print(f"\n  {rating['color']}🧠 {Style.BOLD}{Style.WHITE}{spec['name']}{Style.RESET}")
    print(f"  {Style.GRAY}{spec['desc']}{Style.RESET}\n")
    print(div)

    print(f"  {Style.BOLD}Category:{Style.RESET}        {spec['category']}")
    print(f"  {Style.BOLD}Parameters:{Style.RESET}      {spec['params']}")
    print(f"  {Style.BOLD}Download Size:{Style.RESET}   {size_str}")
    print(f"  {Style.BOLD}Required VRAM:{Style.RESET}   ~{spec['vram_mb'] / 1024:.1f} GB (Weights + KV Cache)")

    print(f"\n{div}")
    print(f"  {Style.BOLD}HARDWARE PERFORMANCE ANALYSIS{Style.RESET}")
    print(f"  • {Style.BOLD}Detected Host:{Style.RESET}   {hw['gpu_name']} ({hw['vram_total_mb']/1024:.1f} GB VRAM) | RAM: {hw['ram_total_mb']/1024:.1f} GB")
    print(f"  • {Style.BOLD}Rating Tier:{Style.RESET}     {rating['badge']}")
    print(f"  • {Style.BOLD}Execution Fit:{Style.RESET}   {rating['fit']}")
    print(f"  • {Style.BOLD}Estimated Speed:{Style.RESET} {rating['est_speed']}")
    print(f"  • {Style.BOLD}Feasibility:{Style.RESET}     {rating['note']}")

    print(f"\n{div}")
    print(f"  {Style.BOLD}DEPLOYMENT STATUS{Style.RESET}")
    status_str = f"{Style.GREEN}✔ Installed & Ready{Style.RESET}" if installed else f"{Style.YELLOW}▲ Not Downloaded (Press ENTER to pull){Style.RESET}"
    if in_vram:
        status_str += f" | {Style.CYAN}⚡ Currently Live in VRAM{Style.RESET}"
    print(f"  • {Style.BOLD}Local Status:{Style.RESET}    {status_str}")
    default_str = f"{Style.GREEN}★ Active Default for cx ask{Style.RESET}" if raw_name == active_model else f"{Style.GRAY}Inactive (Press ENTER to activate){Style.RESET}"
    print(f"  • {Style.BOLD}Configuration:{Style.RESET}   {default_str}")


def builtin_model_chooser(cfg: CoreXConfig, extra_args: Optional[List[str]] = None):
    """Interactive AI Model Chooser, Hardware Telemetry Profiler, and Downloader."""
    import json
    import urllib.request

    args = extra_args or []

    if "--summary" not in args and "--list" not in args:
        ensure_ollama_ready(cfg)

    hw = get_hardware_profile()
    api_url = cfg.ollama_url.rstrip("/")

    installed_models = {}
    try:
        req = urllib.request.Request(f"{api_url}/api/tags", headers={"User-Agent": "CoreX"})
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            for m in data.get("models", []):
                name = m.get("name", "")
                if name:
                    installed_models[name] = m
    except Exception:
        pass

    if "--summary" in args or "--list" in args:
        print(f"\n{box_header('AI HARDWARE TELEMETRY & MODEL COMPATIBILITY', color=Style.CYAN)}")
        gpu_details = hw["gpu_name"]
        if hw.get("unified_memory"):
            gpu_details += " (unified memory)"
        elif hw["vram_total_mb"]:
            gpu_details += f" ({hw['vram_total_mb']/1024:.1f} GB VRAM, {hw['vram_free_mb']/1024:.1f} GB free)"
        print(f" {Style.BOLD}GPU Hardware:{Style.RESET}     {gpu_details}")
        print(f" {Style.BOLD}System Memory:{Style.RESET}    {hw['ram_total_mb']/1024:.1f} GB Total ({hw['ram_avail_mb']/1024:.1f} GB Available)")
        print(f" {Style.BOLD}Active Copilot:{Style.RESET}   {Style.GREEN}{cfg.ollama_model}{Style.RESET}")
        print(f"{Style.DARK_GRAY}{'─' * 70}{Style.RESET}")
        print(f" {Style.BOLD}{'MODEL':<24} {'SIZE':<9} {'TIER':<14} {'STATUS':<12} {'EXECUTION FIT'}{Style.RESET}")
        print(f" {Style.DARK_GRAY}{'─' * 70}{Style.RESET}")
        for cat in MODEL_CATALOG:
            name = cat["name"]
            rating = rate_model_compatibility(cat["vram_mb"], hw)
            is_inst = is_model_installed(name, installed_models)
            status = "Installed" if is_inst else "Available"
            is_act = (name == cfg.ollama_model)
            act_mark = " ★" if is_act else ""
            print(f" {name:<24} {cat['disk_gb']:>4.1f} GB   {rating['badge']:<14} {status + act_mark:<12} {rating['fit']}")
        print(box_footer(color=Style.CYAN))
        return

    catalog_names = set(m["name"] for m in MODEL_CATALOG)
    all_models = list(MODEL_CATALOG)

    for name, m in installed_models.items():
        if name not in catalog_names:
            sz_gb = m.get("size", 0) / (1024**3)
            all_models.insert(0, {
                "name": name,
                "params": "Local",
                "disk_gb": round(sz_gb, 1),
                "vram_mb": int(sz_gb * 1200),
                "category": "Custom Installed",
                "desc": "Custom user-downloaded Ollama model.",
            })

    def sort_key(item):
        name = item["name"]
        is_inst = is_model_installed(name, installed_models)
        is_act = (name == cfg.ollama_model)
        if is_act:
            return (0, name)
        elif is_inst:
            return (1, name)
        else:
            return (2, name)

    all_models.sort(key=sort_key)

    items = []
    for m in all_models:
        name = m["name"]
        rating = rate_model_compatibility(m["vram_mb"], hw)
        is_inst = is_model_installed(name, installed_models)
        tag = "[INSTALLED]" if is_inst else "[AVAILABLE]"
        act_star = "★ ACTIVE" if name == cfg.ollama_model else "        "
        line = f"{name:<24} {rating['badge']:<15} {tag:<12} {act_star} {m['disk_gb']:>4.1f} GB  {m['category']:<16} {m['desc']}"
        items.append(line)

    self_exe = self_command()
    preview_cmd = f"{self_exe} __preview_model {{1}}"

    header = (
        f"GPU: {hw['gpu_name']} ({hw['vram_total_mb']/1024:.1f} GB VRAM) | RAM: {hw['ram_total_mb']/1024:.1f} GB | Active: {cfg.ollama_model}\n"
        "ENTER: Activate / Download   |   CTRL-D: Delete Model   |   CTRL-T: Test Prompt"
    )

    selected = run_fzf(
        items,
        prompt="Select AI Model > ",
        preview_cmd=preview_cmd,
        header=header,
        extra_args=["--expect=ctrl-d,ctrl-t", "--delimiter= "]
    )

    if not selected:
        return

    if len(selected) >= 2:
        key = selected[0].strip()
        chosen_line = selected[1].strip()
    else:
        key = ""
        chosen_line = selected[0].strip()

    chosen_name = chosen_line.split()[0].strip()
    is_installed = is_model_installed(chosen_name, installed_models)

    if key == "ctrl-d":
        if not is_installed:
            log_warn(f"Model '{chosen_name}' is not downloaded, cannot delete.")
            return
        try:
            print(f"\n{Style.YELLOW}{Style.BOLD}⚠️  Delete local model '{chosen_name}' to free disk space? [y/N]: {Style.RESET}", end="", flush=True)
            ans = input().strip().lower()
            if ans in ("y", "yes"):
                log_info(f"Removing model '{chosen_name}' via Ollama...")
                subprocess.run(["ollama", "rm", chosen_name])
                log_success(f"Model '{chosen_name}' removed from local storage.")
        except (KeyboardInterrupt, EOFError):
            print()
        return

    if key == "ctrl-t":
        if not is_installed:
            log_warn(f"Model '{chosen_name}' must be downloaded before running a test.")
            return
        log_info(f"Testing model '{chosen_name}' with test prompt...")
        temp_cfg = CoreXConfig()
        temp_cfg.ollama_url = cfg.ollama_url
        temp_cfg.ollama_model = chosen_name
        builtin_ai_ask("Explain what your architecture excels at in 1 sentence.", temp_cfg)
        return

    if is_installed:
        set_config_ai_model(chosen_name)
        cfg.ollama_model = chosen_name
        print(f"\n{box_header('ACTIVE AI MODEL UPDATED', color=Style.GREEN)}")
        print(f" Model:          {Style.BOLD}{chosen_name}{Style.RESET}")
        print(f" Status:         {Style.GREEN}Ready to use{Style.RESET}")
        print(f" Configuration:  Updated ~/.config/corex/config.toml")
        print(box_footer(color=Style.GREEN))
        log_success(f"Active AI model set to '{chosen_name}' for cx ask / cx ai.")
        print(f" {Style.GRAY}Tip: Run {Style.BOLD}cx ask \"your prompt\"{Style.RESET}{Style.GRAY} or {Style.BOLD}cx ai{Style.RESET}{Style.GRAY} to chat with this model.{Style.RESET}\n")
    else:
        cat_spec = next((m for m in MODEL_CATALOG if m["name"] == chosen_name), None)
        sz_str = f"~{cat_spec['disk_gb']} GB" if cat_spec else ""
        print(f"\n{box_header('DOWNLOAD MODEL', color=Style.CYAN)}")
        print(f" Model:          {Style.BOLD}{chosen_name}{Style.RESET}")
        if sz_str:
            print(f" Download Size:  {sz_str}")
        print(f" Storage Path:   ~/.ollama/models")
        print(box_footer(color=Style.CYAN))

        try:
            print(f" {Style.BOLD}Download '{chosen_name}' and set as active default? [Y/n]: {Style.RESET}", end="", flush=True)
            ans = input().strip().lower()
            if ans in ("", "y", "yes"):
                log_info(f"Downloading '{chosen_name}' via Ollama...")
                res = subprocess.run(["ollama", "pull", chosen_name])
                if res.returncode == 0:
                    set_config_ai_model(chosen_name)
                    cfg.ollama_model = chosen_name
                    print(f"\n{box_header('ACTIVE AI MODEL UPDATED', color=Style.GREEN)}")
                    print(f" Model:          {Style.BOLD}{chosen_name}{Style.RESET}")
                    print(f" Status:         {Style.GREEN}Downloaded & Active{Style.RESET}")
                    print(f" Configuration:  Updated ~/.config/corex/config.toml")
                    print(box_footer(color=Style.GREEN))
                    log_success(f"Model '{chosen_name}' installed and activated as default!")
                    print(f" {Style.GRAY}Tip: Run {Style.BOLD}cx ask \"your prompt\"{Style.RESET}{Style.GRAY} or {Style.BOLD}cx ai{Style.RESET}{Style.GRAY} to chat with this model.{Style.RESET}\n")
                else:
                    log_error(f"Failed pulling '{chosen_name}'. Check network connection.")
        except (KeyboardInterrupt, EOFError):
            print()


def builtin_model_symlink(cfg: CoreXConfig):
    models_dir = cfg.comfyui_path / "models"
    if not models_dir.exists():
        log_error(f"ComfyUI models folder not found at {models_dir}")
        return

    safetensors = list(Path.cwd().glob("*.safetensors")) + list((Path.home() / "Downloads").glob("*.safetensors"))
    if not safetensors:
        log_warn("No .safetensors files found in cwd or ~/Downloads.")
        return

    chosen_file = run_fzf([str(f) for f in safetensors], prompt="Select .safetensors model > ")
    if not chosen_file:
        return
    src = Path(chosen_file[0])

    subfolders = [p for p in models_dir.iterdir() if p.is_dir()]
    chosen_dest = run_fzf([str(d.relative_to(models_dir)) for d in subfolders], prompt="Select ComfyUI model category > ")
    if not chosen_dest:
        return

    dest_dir = models_dir / chosen_dest[0]
    link_target = dest_dir / src.name
    try:
        link_target.symlink_to(src.resolve())
        log_success(f"Symlinked: {src.name} -> {chosen_dest[0]}/{src.name}")
    except FileExistsError:
        log_warn(f"Symlink already exists in {chosen_dest[0]}")
    except Exception as e:
        log_error(f"Symlink failed: {e}")
