"""Developer and container actions."""

from pathlib import Path
import re
import shutil
import subprocess

from .fzf import run_fzf
from .style import Style, log_error, log_info, log_success, log_warn

def builtin_docker_fzf():
    engine = "docker" if shutil.which("docker") else ("podman" if shutil.which("podman") else None)
    if not engine:
        log_error("Neither Docker nor Podman installed.")
        return
    res = subprocess.run([engine, "ps", "-a", "--format", "{{.ID}}\t{{.Names}}\t{{.Status}}\t{{.Image}}"], capture_output=True, text=True)
    if res.returncode != 0 or not res.stdout.strip():
        log_info("No containers found.")
        return

    items = []
    for l in res.stdout.strip().splitlines():
        p = l.split("\t")
        cid, name, stat = p[0], p[1], p[2]
        icon = f"{Style.GREEN}●{Style.RESET}" if "Up" in stat else f"{Style.RED}○{Style.RESET}"
        items.append(f"{cid}\t{icon} {name:<20}\t{stat}")

    extra = [
        "--delimiter=\t",
        "--with-nth=2,3",
        "--header=ENTER: Tail Logs | CTRL-R: Restart | CTRL-K: Stop | CTRL-E: Shell",
        f"--bind=ctrl-r:execute({engine} restart {{1}})+reload({engine} ps -a --format '{{{{.ID}}}}\t{{{{.Names}}}}\t{{{{.Status}}}}')",
        f"--bind=ctrl-k:execute({engine} stop {{1}})+reload({engine} ps -a --format '{{{{.ID}}}}\t{{{{.Names}}}}\t{{{{.Status}}}}')",
        f"--bind=ctrl-e:execute({engine} exec -it {{1}} sh -c 'bash || sh')",
    ]
    sel = run_fzf(items, prompt="docker > ", preview_cmd=f"{engine} logs --tail 40 {{1}}", extra_args=extra)
    if not sel:
        return
    cid = sel[0].split("\t")[0]
    subprocess.run([engine, "logs", "-f", "--tail", "100", cid])


def builtin_regex_test():
    print(f"{Style.CYAN}Enter Python Regex Pattern:{Style.RESET} ", end="", flush=True)
    try:
        pat = input().strip()
        print(f"{Style.CYAN}Enter Sample Text:{Style.RESET} ", end="", flush=True)
        text = input().strip()
        if not pat or not text:
            return
        matches = list(re.finditer(pat, text))
        print(f"\n{Style.BOLD}Found {len(matches)} match(es):{Style.RESET}")
        highlighted = ""
        last_idx = 0
        for m in matches:
            highlighted += text[last_idx:m.start()]
            highlighted += f"{Style.YELLOW}{Style.BOLD}[{m.group()}]{Style.RESET}"
            last_idx = m.end()
        highlighted += text[last_idx:]
        print(f" {highlighted}\n")
    except Exception as e:
        log_error(f"Regex error: {e}")


def builtin_semver_bump():
    files = ["pyproject.toml", "package.json", "Cargo.toml"]
    target = None
    for f in files:
        if Path(f).exists():
            target = Path(f)
            break
    if not target:
        log_warn("No pyproject.toml, package.json, or Cargo.toml found in cwd.")
        return

    content = target.read_text()
    m = re.search(r'(version\s*=\s*["\'])([\d\.]+)(["\'])', content)
    if not m:
        m = re.search(r'("version":\s*["\'])([\d\.]+)(["\'])', content)
    if not m:
        log_error("Could not find version string.")
        return

    cur_v = m.group(2)
    parts = cur_v.split(".")
    while len(parts) < 3:
        parts.append("0")
    major, minor, patch = int(parts[0]), int(parts[1]), int(parts[2])

    v_patch = f"{major}.{minor}.{patch + 1}"
    v_minor = f"{major}.{minor + 1}.0"
    v_major = f"{major + 1}.0.0"

    print(f"Current version in {target.name}: {Style.BOLD}{cur_v}{Style.RESET}")
    choice = run_fzf([f"patch: {v_patch}", f"minor: {v_minor}", f"major: {v_major}"], prompt="Select version bump > ")
    if not choice:
        return
    new_v = choice[0].split(":")[1].strip()
    new_content = content.replace(m.group(0), f"{m.group(1)}{new_v}{m.group(3)}")
    target.write_text(new_content)
    log_success(f"Bumped version: {cur_v} -> {new_v} in {target.name}")
