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
    apply_theme(theme_name, not style.PLAIN)
    print(style.heading(t_info["name"]))
    print(f"  {Style.GRAY}{t_info['desc']}{Style.RESET}\n")
    for role, tone in [("Command", Style.WHITE), ("Details", Style.GRAY), ("Selection", Style.CYAN),
                       ("Success", Style.GREEN), ("Warning", Style.YELLOW), ("Error", Style.RED)]:
        print(f"  {tone}Aa   {role}{Style.RESET}")
    print(f"\n  {Style.CYAN}★{Style.RESET} {Style.BOLD}vram-watch{Style.RESET}    @gpu")
    print("    models        @ai")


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
            apply_theme(sub, cfg.color)
            log_success(f"Active theme set to '{sub}'. Saved to {CONFIG_FILE}.")
            return
        log_error(f"Unknown theme '{sub}'. Available themes: {', '.join(THEMES.keys())}")
        return

    # Interactive FZF chooser
    self_exe = self_command(cfg.source_path)
    items = []
    for tid, tinfo in THEMES.items():
        is_cur = "  (active)" if tid == style.CURRENT_THEME else ""
        items.append(f"{tid}\t{tinfo['name']}{is_cur}\t{tinfo['desc']}")

    preview_call = f"{self_exe} __preview_theme {{1}}"
    extra = [
        "--delimiter=\t",
        "--with-nth=2,1,3",
        "--footer=Enter Apply    Esc Cancel",
    ]
    sel = run_fzf(items, prompt="Theme", preview_cmd=preview_call, extra_args=extra)
    if not sel:
        return

    chosen_theme = sel[0].split("\t")[0].strip()
    if chosen_theme in THEMES:
        set_config_theme(chosen_theme, cfg.source_path)
        apply_theme(chosen_theme, cfg.color)
        log_success(f"Theme '{chosen_theme}' applied and saved to {CONFIG_FILE}.")
