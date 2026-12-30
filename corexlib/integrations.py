"""Desktop integrations and self-update."""

from pathlib import Path
import os
import shutil
import subprocess
import sys

from . import macos_native as corex_macos
from . import settings
from .config import invalidate_config_cache
from .settings import COREX_EXECUTABLE, SOURCE_DIR, VERSION
from .style import Style, log_error, log_info, log_success, log_warn

# ---------------------------------------------------------------------------
# DESKTOP & WINDOW MANAGER INTEGRATION
# ---------------------------------------------------------------------------
def builtin_install_desktop():
    if settings.IS_MACOS:
        launcher = corex_macos.install_launcher(COREX_EXECUTABLE, sys.executable, os.environ["PATH"])
        log_success(f"Installed {launcher}. Open it in Finder or Spotlight to launch CoreX in Terminal.")
        return
    desktop_dir = Path.home() / ".local" / "share" / "applications"
    desktop_dir.mkdir(parents=True, exist_ok=True)
    target = desktop_dir / "corex.desktop"

    content = """[Desktop Entry]
Version=1.0
Type=Application
Name=CoreX
GenericName=Terminal Launcher & Workstation Engine
Comment=Fast modular CLI multitool, terminal launcher and workstation engine
Exec=cx
Icon=utilities-terminal
Terminal=true
Categories=Utility;
Keywords=launcher;terminal;system;gpu;ai;tools;orchestration;
StartupNotify=false
"""
    target.write_text(content)

    if shutil.which("update-desktop-database"):
        try:
            subprocess.run(["update-desktop-database", str(desktop_dir)], capture_output=True, timeout=2)
        except Exception:
            pass

    c_green = "\033[38;2;166;227;161m"
    print(f"\n {c_green}{Style.BOLD}✔ CoreX Desktop Entry Installed!{Style.RESET}")
    print(f"   • Location: {Style.CYAN}{target}{Style.RESET}")
    print(f"   • CoreX is now discoverable in Rofi, Wofi, Walker, Fuzzel, KDE, and GNOME application menus.")
    print(f"   • Run {Style.CYAN}cx integrations{Style.RESET} for Hyprland and Sway floating window rules.\n")


def builtin_integrations():
    if settings.IS_MACOS:
        print("Run cx install-desktop to install CoreX.app in ~/Applications.")
        print("Open the app in Finder, Spotlight, or the Dock. It opens CoreX in Terminal.")
        print("For a keyboard shortcut, create a Shortcuts action that opens CoreX.app.")
        return
    c_blue = "\033[38;2;137;180;250m"
    rst = Style.RESET
    bld = Style.BOLD
    dim = Style.DIM

    print(f"\n {c_blue}{bld}╭─ COREX DESKTOP & WINDOW MANAGER INTEGRATIONS ──────────────────────╮{rst}")
    print(f" {c_blue}│{rst} {dim}Ready-to-paste configurations for Hyprland, Sway, and i3{rst}       {c_blue}│{rst}")
    print(f" {c_blue}╰─────────────────────────────────────────────────────────────────────╯{rst}\n")

    print(f"  {bld}1. Hyprland Configuration (~/.config/hypr/hyprland.conf):{rst}")
    print(f"""{Style.CYAN}# Floating launcher window rules for CoreX
windowrulev2 = float, class:^(corex-launcher)$
windowrulev2 = size 1020 650, class:^(corex-launcher)$
windowrulev2 = center, class:^(corex-launcher)$
windowrulev2 = dimaround, class:^(corex-launcher)$

# Global Hotkey (Mod + Space or Mod + C)
bind = $mainMod, Space, exec, kitty --class corex-launcher -e cx{rst}
""")

    print(f"  {bld}2. Sway / i3 Configuration (~/.config/sway/config):{rst}")
    print(f"""{Style.CYAN}# Floating launcher window rule
for_window [app_id="corex-launcher"] floating enable, resize set 1020 650, move position center
bindsym $mod+space exec kitty --class corex-launcher -e cx{rst}
""")

    print(f"  {bld}3. Rofi / Wofi Custom Action Mode:{rst}")
    print(f"""{Style.CYAN}# Launch CoreX directly from Rofi:
rofi -show drun -modi drun,run -display-drun "CoreX"{rst}
""")

    print(f"  {dim}Tip: Run 'cx install-desktop' to add CoreX to your app launcher menus.{rst}\n")


# ---------------------------------------------------------------------------
# AUTOMATED REPOSITORY UPDATER
# ---------------------------------------------------------------------------
def builtin_upgrade(dry_run: bool = False):
    c_blue = "\033[38;2;137;180;250m"
    c_green = "\033[38;2;166;227;161m"
    c_yellow = "\033[38;2;249;226;175m"
    rst = Style.RESET
    bld = Style.BOLD
    dim = Style.DIM

    print(f"\n {c_blue}{bld}╭─ COREX AUTOMATED UPDATER & RELEASE SYNC ───────────────────────────╮{rst}")
    print(f" {c_blue}│{rst} {dim}Synchronizing source repository, shell completions, and catalog{rst}      {c_blue}│{rst}")
    print(f" {c_blue}╰─────────────────────────────────────────────────────────────────────╯{rst}\n")

    repo_dir = SOURCE_DIR
    is_git = (repo_dir / ".git").exists()

    if not is_git and settings.IS_MACOS:
        log_info("Run ./install.sh from a CoreX Git checkout to enable the repository updater.")
        return
    if not is_git:
        print(f"  {c_yellow}{bld}▲ Notice:{rst} CoreX is installed from package distribution.")
        print(f"  To update, run your package manager:")
        print(f"    • Arch / CachyOS: {Style.CYAN}paru -S corex-git{rst} or {Style.CYAN}yay -S corex-git{rst}\n")
        return

    try:
        cur_commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=repo_dir, capture_output=True, text=True, check=True).stdout.strip()
        branch = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo_dir, capture_output=True, text=True, check=True).stdout.strip()
    except Exception as e:
        log_error(f"Git status check failed: {e}")
        return 1

    # The legacy macOS branch receives 4.0 once, then follows the unified main.
    target_branch = "main" if branch == "macos-support" else branch
    if branch == "HEAD":
        log_error("Check out a branch before upgrading CoreX.")
        return 1
    if target_branch != branch:
        log_info("The macOS branch is now part of main. Future updates come from origin/main.")

    print(f"  • Current Version:  {c_blue}{bld}v{VERSION}{rst} ({cur_commit} on {branch})")
    print(f"  • Checking remote:  {dim}git fetch origin {target_branch}...{rst}")

    if dry_run:
        print(f"\n  {c_yellow}{bld}[DRY-RUN]{rst} Would fetch and fast-forward pull from origin/{target_branch},")
        print(f"            rebuild configuration cache, update shell completions, and verify system doctor.\n")
        return

    try:
        subprocess.run(["git", "fetch", "origin", f"refs/heads/{target_branch}:refs/remotes/origin/{target_branch}"], cwd=repo_dir, check=True, capture_output=True, timeout=15)
        behind_count = int(subprocess.run(["git", "rev-list", f"HEAD..origin/{target_branch}", "--count"], cwd=repo_dir, capture_output=True, text=True, check=True).stdout.strip())

        if behind_count == 0:
            print(f"\n  {c_green}{bld}✔ CoreX is already on the latest commit!{rst} ({cur_commit})\n")
            invalidate_config_cache()
            return

        print(f"  • Updates found:    {c_yellow}{bld}{behind_count} new commit(s) available.{rst}")
        print(f"  • Pulling changes:  {dim}git pull --ff-only origin {target_branch}...{rst}")
        subprocess.run(["git", "pull", "--ff-only", "origin", target_branch], cwd=repo_dir, capture_output=True, text=True, check=True)
        new_commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=repo_dir, capture_output=True, text=True, check=True).stdout.strip()

        invalidate_config_cache()

        if (repo_dir / "install.sh").exists():
            print(f"  • Re-indexing:      {dim}Refreshing shell completions & symlinks...{rst}")
            try:
                subprocess.run([str(repo_dir / "install.sh")], capture_output=True, timeout=30, check=True)
            except (OSError, subprocess.SubprocessError):
                log_warn("Installation refresh failed. Run ./install.sh from the CoreX checkout.")

        print(f"\n  {c_green}{bld}✔ CoreX successfully updated to commit {new_commit}!{rst}")
        print(f"  • Doctor check:     {dim}Running verification...{rst}")
        doc_res = subprocess.run([str(repo_dir / "corex"), "doctor", "--dry-run"], capture_output=True, text=True)
        if doc_res.returncode == 0 and "100% Clean & Valid" in doc_res.stdout:
            print(f"  • Catalog Status:   {c_green}✔ Catalog syntax valid{rst}\n")
        else:
            print(f"  • Catalog Status:   {c_yellow}Review 'cx doctor' for details{rst}\n")

    except subprocess.CalledProcessError as e:
        log_error(f"Update failed during git command: {e.stderr or e}")
        return 1
    except Exception as e:
        log_error(f"Unexpected error during upgrade: {e}")
        return 1
