"""Theme selection and preview."""

from typing import List
from typing import Optional

from . import style
from .config import CoreXConfig, set_config_theme
from .fzf import run_fzf
from .platform_utils import self_command
from .settings import CONFIG_FILE
from .style import Style, THEMES, apply_theme, log_error, log_success

# ---------------------------------------------------------------------------
# THEME STUDIO & PREVIEW CARDS
# ---------------------------------------------------------------------------
def render_theme_preview(theme_name: str):
    t_info = THEMES.get(theme_name)
    if not t_info:
        return
    st = t_info["styles"]
    cc = t_info["category_colors"]
    div = f"  {st['DARK_GRAY']}" + "─" * 52 + "\033[0m"

    print(f"\n  {st['PURPLE']}◈ {st['WHITE']}{Style.BOLD}{t_info['name']}{Style.RESET}")
    print(f"  {st['GRAY']}{t_info['desc']}{Style.RESET}\n")
    print(div)

    # Color Swatches
    print(f"  {Style.BOLD}PALETTE SWATCHES{Style.RESET}")
    swatches = [
        f"{st['RED']}██{Style.RESET}",
        f"{st['ORANGE']}██{Style.RESET}",
        f"{st['YELLOW']}██{Style.RESET}",
        f"{st['GREEN']}██{Style.RESET}",
        f"{st['TEAL']}██{Style.RESET}",
        f"{st['CYAN']}██{Style.RESET}",
        f"{st['BLUE']}██{Style.RESET}",
        f"{st['PURPLE']}██{Style.RESET}",
        f"{st['MAGENTA']}██{Style.RESET}",
        f"{st['WHITE']}██{Style.RESET}",
        f"{st['GRAY']}██{Style.RESET}",
        f"{st['DARK_GRAY']}██{Style.RESET}",
    ]
    print(f"  {' '.join(swatches)}")
    print(div)

    # Category Badges Preview
    print(f"  {Style.BOLD}CATEGORY BADGES{Style.RESET}")
    cats_preview = [
        f"{cc.get('@ai', '')}@ai{Style.RESET}",
        f"{cc.get('@audio', '')}@audio{Style.RESET}",
        f"{cc.get('@gpu', '')}@gpu{Style.RESET}",
        f"{cc.get('@sys', '')}@sys{Style.RESET}",
        f"{cc.get('@dev', '')}@dev{Style.RESET}",
        f"{cc.get('@pinned', '')}@pinned{Style.RESET}",
    ]
    print(f"  {'  '.join(cats_preview)}")
    print(div)

    # Action Row Sample
    print(f"  {Style.BOLD}SAMPLE ACTION ROW{Style.RESET}")
    print(f"  {cc.get('@pinned', '')}@pinned {Style.RESET} {st['YELLOW']}★{Style.RESET} {Style.BOLD}{st['WHITE']}vram-watch        {Style.RESET}{st['DARK_GRAY']}│{Style.RESET} {st['GRAY']}Continuous GPU VRAM & temp telemetry{Style.RESET}")
    print(f"  {cc.get('@ai', '')}@ai     {Style.RESET} {st['DARK_GRAY']}•{Style.RESET} {Style.BOLD}{st['WHITE']}models            {Style.RESET}{st['DARK_GRAY']}│{Style.RESET} {st['GRAY']}Interactive AI model downloader{Style.RESET}")
    print(div)
    print(f"  {st['GRAY']}Press [ENTER] to activate and persist to config.toml{Style.RESET}")


def builtin_theme(cfg: CoreXConfig, extra_args: Optional[List[str]] = None):
    args = extra_args or []
    if args:
        sub = args[0].lower().strip()
        if sub in ("--list", "-l", "list"):
            print(f"{Style.BOLD}Available CoreX Themes:{Style.RESET}")
            for tid, tinfo in THEMES.items():
                active = f" {Style.GREEN}★ (active){Style.RESET}" if tid == style.CURRENT_THEME else ""
                print(f"  • {Style.CYAN}{tid:<18}{Style.RESET} {Style.WHITE}{tinfo['name']:<18}{Style.RESET} {Style.GRAY}{tinfo['desc']}{Style.RESET}{active}")
            return
        if sub in THEMES:
            set_config_theme(sub, cfg.source_path)
            apply_theme(sub)
            log_success(f"Active theme set to '{sub}'. Saved to {CONFIG_FILE}.")
            return
        log_error(f"Unknown theme '{sub}'. Available themes: {', '.join(THEMES.keys())}")
        return

    # Interactive FZF chooser
    self_exe = self_command()
    items = []
    for tid, tinfo in THEMES.items():
        is_cur = " ★ (active)" if tid == style.CURRENT_THEME else ""
        items.append(f"{tid}\t{tinfo['name']}{is_cur}\t{tinfo['desc']}")

    preview_call = f"{self_exe} __preview_theme {{1}}"
    extra = [
        "--delimiter=\t",
        "--with-nth=1,2,3",
        "--border=rounded",
        "--border-label= 🎨 COREX THEME STUDIO ",
        "--border-label-pos=3",
        "--preview-window=right:50%:border-rounded:wrap",
        "--preview-label= THEME PREVIEW ",
        "--preview-label-pos=3",
        "--header= Select a theme to preview live. Press [Enter] to apply. ",
        "--header-label= PALETTES ",
        "--header-label-pos=3",
        "--footer= [Enter] Apply Theme  │  [ESC] Cancel ",
        "--footer-label= CONTROLS ",
        "--footer-label-pos=3",
        "--prompt=  ◈ theme ❯ ",
        "--pointer=▶ ",
        "--marker=◈ ",
    ]
    sel = run_fzf(items, prompt="  ◈ theme ❯ ", preview_cmd=preview_call, preview_window="right:50%:border-rounded:wrap", extra_args=extra)
    if not sel:
        return

    chosen_theme = sel[0].split("\t")[0].strip()
    if chosen_theme in THEMES:
        set_config_theme(chosen_theme, cfg.source_path)
        apply_theme(chosen_theme)
        log_success(f"Theme '{chosen_theme}' applied and saved to {CONFIG_FILE}.")
