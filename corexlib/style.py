"""Shared ANSI terminal styling and themes."""

from typing import Any
from typing import Dict
import os
import re
import sys

from .settings import VERSION

CATEGORY_COLORS = {
    "@ai": "\033[38;5;177m",       # Soft Orchid / Magenta
    "@audio": "\033[38;5;147m",    # Soft Lavender
    "@gpu": "\033[38;5;114m",      # Sage / Mint Green
    "@sys": "\033[38;5;75m",       # Sky Blue
    "@net": "\033[38;5;81m",       # Ice Blue
    "@netflow": "\033[38;5;44m",   # Bright Teal
    "@dev": "\033[38;5;215m",      # Peach / Amber
    "@daily": "\033[38;5;211m",    # Coral Pink
    "@kernel": "\033[38;5;203m",   # Soft Crimson
    "@vulkan": "\033[38;5;183m",   # Lilac
    "@mem": "\033[38;5;221m",      # Amber Yellow
    "@dsp": "\033[38;5;141m",      # Violet
    "@docker": "\033[38;5;39m",    # Deep Sky Blue
    "@code": "\033[38;5;120m",     # Fresh Light Green
    "@custom": "\033[38;5;208m",   # Vivid Orange
    "@pinned": "\033[38;5;220m",   # Star Gold / Yellow
}


def get_tag_color(tag: str) -> str:
    return CATEGORY_COLORS.get(tag, Style.CYAN)


# ---------------------------------------------------------------------------
# ANSI Terminal Styling
# ---------------------------------------------------------------------------
class Style:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    ITALIC = "\033[3m"
    UNDERLINE = "\033[4m"

    RED = "\033[38;5;196m"
    GREEN = "\033[38;5;46m"
    YELLOW = "\033[38;5;220m"
    BLUE = "\033[38;5;39m"
    MAGENTA = "\033[38;5;201m"
    CYAN = "\033[38;5;51m"
    WHITE = "\033[38;5;231m"
    GRAY = "\033[38;5;244m"
    DARK_GRAY = "\033[38;5;238m"
    ORANGE = "\033[38;5;208m"
    PURPLE = "\033[38;5;141m"
    TEAL = "\033[38;5;44m"

    @classmethod
    def strip(cls, text: str) -> str:
        return re.sub(r"\033\[[0-9;]*m", "", text)


# ---------------------------------------------------------------------------
# COLOR THEMING ENGINE
# ---------------------------------------------------------------------------
THEMES: Dict[str, Dict[str, Any]] = {
    "catppuccin-mocha": {
        "name": "Catppuccin Mocha",
        "desc": "Soothing pastel palette with high-contrast text and warm accents",
        "styles": {
            "RED": "\033[38;5;211m",        # Flamingo / Soft Red
            "GREEN": "\033[38;5;150m",      # Soft Green
            "YELLOW": "\033[38;5;222m",     # Peach / Soft Yellow
            "BLUE": "\033[38;5;111m",       # Sapphire / Blue
            "MAGENTA": "\033[38;5;218m",    # Pink
            "CYAN": "\033[38;5;116m",       # Sky / Teal
            "WHITE": "\033[38;5;253m",      # Text
            "GRAY": "\033[38;5;246m",       # Subtext
            "DARK_GRAY": "\033[38;5;239m",  # Surface
            "ORANGE": "\033[38;5;215m",     # Peach
            "PURPLE": "\033[38;5;183m",     # Mauve
            "TEAL": "\033[38;5;116m",       # Teal
        },
        "category_colors": {
            "@ai": "\033[38;5;183m",       # Mauve
            "@audio": "\033[38;5;147m",    # Lavender
            "@gpu": "\033[38;5;150m",      # Green
            "@sys": "\033[38;5;111m",      # Sapphire
            "@net": "\033[38;5;116m",      # Sky
            "@netflow": "\033[38;5;116m",  # Teal
            "@dev": "\033[38;5;215m",      # Peach
            "@daily": "\033[38;5;218m",    # Pink
            "@kernel": "\033[38;5;211m",   # Maroon
            "@vulkan": "\033[38;5;183m",   # Mauve
            "@mem": "\033[38;5;222m",      # Yellow
            "@dsp": "\033[38;5;147m",      # Lavender
            "@docker": "\033[38;5;75m",    # Blue
            "@code": "\033[38;5;150m",     # Green
            "@custom": "\033[38;5;215m",   # Peach
            "@pinned": "\033[38;5;220m",   # Gold / Yellow
        },
        "fzf": "bg+:#313244,bg:#1e1e2e,spinner:#f5e0dc,hl:#f38ba8,fg:#cdd6f4,header:#89dceb,info:#cba6f7,pointer:#f5e0dc,marker:#b4befe,fg+:#cdd6f4,prompt:#cba6f7,hl+:#f38ba8,selected-bg:#45475a,border:#585b70",
    },
    "tokyonight": {
        "name": "Tokyo Night",
        "desc": "Vibrant cyberpunk aesthetic with neon blues, magentas, and deep indigos",
        "styles": {
            "RED": "\033[38;5;204m",
            "GREEN": "\033[38;5;113m",
            "YELLOW": "\033[38;5;221m",
            "BLUE": "\033[38;5;111m",
            "MAGENTA": "\033[38;5;141m",
            "CYAN": "\033[38;5;117m",
            "WHITE": "\033[38;5;251m",
            "GRAY": "\033[38;5;241m",
            "DARK_GRAY": "\033[38;5;236m",
            "ORANGE": "\033[38;5;215m",
            "PURPLE": "\033[38;5;141m",
            "TEAL": "\033[38;5;79m",
        },
        "category_colors": {
            "@ai": "\033[38;5;141m",
            "@audio": "\033[38;5;117m",
            "@gpu": "\033[38;5;113m",
            "@sys": "\033[38;5;111m",
            "@net": "\033[38;5;79m",
            "@netflow": "\033[38;5;79m",
            "@dev": "\033[38;5;215m",
            "@daily": "\033[38;5;204m",
            "@kernel": "\033[38;5;203m",
            "@vulkan": "\033[38;5;141m",
            "@mem": "\033[38;5;221m",
            "@dsp": "\033[38;5;117m",
            "@docker": "\033[38;5;111m",
            "@code": "\033[38;5;113m",
            "@custom": "\033[38;5;215m",
            "@pinned": "\033[38;5;221m",
        },
        "fzf": "bg+:#283457,bg:#1a1b26,spinner:#7dcfff,hl:#bb9af7,fg:#c0caf5,header:#7aa2f7,info:#e0af68,pointer:#7dcfff,marker:#9ece6a,fg+:#c0caf5,prompt:#7aa2f7,hl+:#bb9af7,selected-bg:#3b4261,border:#565f89",
    },
    "nord": {
        "name": "Nord",
        "desc": "Arctic, north-bluish palette with cool slates and clean frosty highlights",
        "styles": {
            "RED": "\033[38;5;167m",
            "GREEN": "\033[38;5;108m",
            "YELLOW": "\033[38;5;222m",
            "BLUE": "\033[38;5;110m",
            "MAGENTA": "\033[38;5;139m",
            "CYAN": "\033[38;5;109m",
            "WHITE": "\033[38;5;253m",
            "GRAY": "\033[38;5;244m",
            "DARK_GRAY": "\033[38;5;238m",
            "ORANGE": "\033[38;5;173m",
            "PURPLE": "\033[38;5;139m",
            "TEAL": "\033[38;5;109m",
        },
        "category_colors": {
            "@ai": "\033[38;5;139m",
            "@audio": "\033[38;5;110m",
            "@gpu": "\033[38;5;108m",
            "@sys": "\033[38;5;67m",
            "@net": "\033[38;5;109m",
            "@netflow": "\033[38;5;109m",
            "@dev": "\033[38;5;173m",
            "@daily": "\033[38;5;222m",
            "@kernel": "\033[38;5;167m",
            "@vulkan": "\033[38;5;139m",
            "@mem": "\033[38;5;222m",
            "@dsp": "\033[38;5;110m",
            "@docker": "\033[38;5;67m",
            "@code": "\033[38;5;108m",
            "@custom": "\033[38;5;173m",
            "@pinned": "\033[38;5;222m",
        },
        "fzf": "bg+:#3b4252,bg:#2e3440,spinner:#88c0d0,hl:#81a1c1,fg:#d8dee9,header:#88c0d0,info:#ebcb8b,pointer:#eceff4,marker:#a3be8c,fg+:#eceff4,prompt:#81a1c1,hl+:#88c0d0,selected-bg:#434c5e,border:#4c566a",
    },
    "gruvbox": {
        "name": "Gruvbox Dark",
        "desc": "Retro groove warmth with rich earthy tones, amber gold, and forest greens",
        "styles": {
            "RED": "\033[38;5;167m",
            "GREEN": "\033[38;5;142m",
            "YELLOW": "\033[38;5;214m",
            "BLUE": "\033[38;5;109m",
            "MAGENTA": "\033[38;5;175m",
            "CYAN": "\033[38;5;108m",
            "WHITE": "\033[38;5;223m",
            "GRAY": "\033[38;5;245m",
            "DARK_GRAY": "\033[38;5;239m",
            "ORANGE": "\033[38;5;208m",
            "PURPLE": "\033[38;5;175m",
            "TEAL": "\033[38;5;108m",
        },
        "category_colors": {
            "@ai": "\033[38;5;175m",
            "@audio": "\033[38;5;108m",
            "@gpu": "\033[38;5;142m",
            "@sys": "\033[38;5;109m",
            "@net": "\033[38;5;108m",
            "@netflow": "\033[38;5;108m",
            "@dev": "\033[38;5;208m",
            "@daily": "\033[38;5;214m",
            "@kernel": "\033[38;5;167m",
            "@vulkan": "\033[38;5;175m",
            "@mem": "\033[38;5;214m",
            "@dsp": "\033[38;5;108m",
            "@docker": "\033[38;5;109m",
            "@code": "\033[38;5;142m",
            "@custom": "\033[38;5;208m",
            "@pinned": "\033[38;5;214m",
        },
        "fzf": "bg+:#3c3836,bg:#282828,spinner:#d79921,hl:#fb4934,fg:#ebdbb2,header:#fe8019,info:#b8bb26,pointer:#fabd2f,marker:#8ec07c,fg+:#fbf1c7,prompt:#fe8019,hl+:#fb4934,selected-bg:#504945,border:#665c54",
    },
    "dracula": {
        "name": "Dracula",
        "desc": "High-contrast dark gothic theme with punchy purples, vibrant pinks, and cyans",
        "styles": {
            "RED": "\033[38;5;203m",
            "GREEN": "\033[38;5;84m",
            "YELLOW": "\033[38;5;228m",
            "BLUE": "\033[38;5;117m",
            "MAGENTA": "\033[38;5;212m",
            "CYAN": "\033[38;5;117m",
            "WHITE": "\033[38;5;255m",
            "GRAY": "\033[38;5;61m",
            "DARK_GRAY": "\033[38;5;238m",
            "ORANGE": "\033[38;5;215m",
            "PURPLE": "\033[38;5;141m",
            "TEAL": "\033[38;5;84m",
        },
        "category_colors": {
            "@ai": "\033[38;5;141m",
            "@audio": "\033[38;5;212m",
            "@gpu": "\033[38;5;84m",
            "@sys": "\033[38;5;117m",
            "@net": "\033[38;5;117m",
            "@netflow": "\033[38;5;84m",
            "@dev": "\033[38;5;215m",
            "@daily": "\033[38;5;212m",
            "@kernel": "\033[38;5;203m",
            "@vulkan": "\033[38;5;141m",
            "@mem": "\033[38;5;228m",
            "@dsp": "\033[38;5;212m",
            "@docker": "\033[38;5;117m",
            "@code": "\033[38;5;84m",
            "@custom": "\033[38;5;215m",
            "@pinned": "\033[38;5;228m",
        },
        "fzf": "bg+:#44475a,bg:#282a36,spinner:#ffb86c,hl:#bd93f9,fg:#f8f8f2,header:#ff79c6,info:#8be9fd,pointer:#f1fa8c,marker:#50fa7b,fg+:#ffffff,prompt:#bd93f9,hl+:#ff79c6,selected-bg:#6272a4,border:#6272a4",
    },
    "rose-pine": {
        "name": "Rosé Pine",
        "desc": "Natural pine, muted gold, and elegant rose water aesthetic",
        "styles": {
            "RED": "\033[38;5;204m",
            "GREEN": "\033[38;5;30m",
            "YELLOW": "\033[38;5;215m",
            "BLUE": "\033[38;5;116m",
            "MAGENTA": "\033[38;5;181m",
            "CYAN": "\033[38;5;116m",
            "WHITE": "\033[38;5;253m",
            "GRAY": "\033[38;5;245m",
            "DARK_GRAY": "\033[38;5;236m",
            "ORANGE": "\033[38;5;215m",
            "PURPLE": "\033[38;5;182m",
            "TEAL": "\033[38;5;30m",
        },
        "category_colors": {
            "@ai": "\033[38;5;182m",
            "@audio": "\033[38;5;181m",
            "@gpu": "\033[38;5;30m",
            "@sys": "\033[38;5;116m",
            "@net": "\033[38;5;116m",
            "@netflow": "\033[38;5;30m",
            "@dev": "\033[38;5;215m",
            "@daily": "\033[38;5;181m",
            "@kernel": "\033[38;5;204m",
            "@vulkan": "\033[38;5;182m",
            "@mem": "\033[38;5;215m",
            "@dsp": "\033[38;5;181m",
            "@docker": "\033[38;5;116m",
            "@code": "\033[38;5;30m",
            "@custom": "\033[38;5;215m",
            "@pinned": "\033[38;5;215m",
        },
        "fzf": "bg+:#26233a,bg:#191724,spinner:#ebbcba,hl:#eb6f92,fg:#e0def4,header:#c4a7e7,info:#f6c177,pointer:#9ccfd8,marker:#31748f,fg+:#e0def4,prompt:#c4a7e7,hl+:#eb6f92,selected-bg:#393552,border:#524f67",
    },
}


# Inherit the terminal canvas outside fzf. Use indexed colors when RGB is absent.
def editorial():
    rgb = os.getenv("COLORTERM", "").lower() in ("truecolor", "24bit")
    palette = {
        "ink": ("#f4eee4", 230), "secondary": ("#bab1a6", 250),
        "accent": ("#f39b62", 215), "success": ("#a9c19a", 150),
        "danger": ("#ff9585", 210), "paper": ("#191714", 234),
        "selection": ("#39322b", 237), "rule": ("#655c53", 242),
    }

    def ansi(role):
        value, index = palette[role]
        if rgb:
            r, g, b = bytes.fromhex(value[1:])
            return f"\033[38;2;{r};{g};{b}m"
        return f"\033[38;5;{index}m"

    roles = dict(RED="danger", GREEN="success", YELLOW="accent", BLUE="secondary",
                 MAGENTA="accent", CYAN="accent", WHITE="ink", GRAY="secondary",
                 DARK_GRAY="secondary", ORANGE="accent", PURPLE="accent", TEAL="secondary")
    fields = {"bg": "paper", "bg+": "selection", "fg": "ink", "fg+": "ink",
              "hl": "accent", "hl+": "accent", "pointer": "accent", "marker": "accent",
              "prompt": "accent", "header": "secondary", "info": "secondary",
              "border": "rule", "spinner": "accent", "footer": "secondary"}
    return {
        "name": "Ember", "desc": "Ivory on charcoal with burnt orange highlights",
        "styles": {key: ansi(role) for key, role in roles.items()},
        "category_colors": {tag: ansi("secondary") for tag in CATEGORY_COLORS},
        "fzf": ",".join(f"{key}:{palette[role][0 if rgb else 1]}" for key, role in fields.items()),
    }


THEMES = {"ember": editorial(), **THEMES}
CURRENT_THEME = "ember"
_ATTRIBUTES = {k: v for k, v in vars(Style).items() if k.isupper()}
PLAIN = False


def apply_theme(name: str, color=True):
    global CURRENT_THEME, PLAIN
    key = name.lower().strip()
    CURRENT_THEME = key if key in THEMES else "catppuccin-mocha"
    PLAIN = not color or "NO_COLOR" in os.environ or os.getenv("TERM") == "dumb"
    theme = THEMES[CURRENT_THEME]
    for k, v in {**_ATTRIBUTES, **theme["styles"]}.items():
        setattr(Style, k, "" if PLAIN else v)
    CATEGORY_COLORS.update({k: "" if PLAIN else v for k, v in theme["category_colors"].items()})


apply_theme(CURRENT_THEME)


def get_fzf_theme_colors() -> str:
    return "bw" if PLAIN else THEMES[CURRENT_THEME]["fzf"]


def heading(title, detail=""):
    suffix = f"   {Style.GRAY}{detail}{Style.RESET}" if detail else ""
    return f"  {Style.BOLD}{title}{Style.RESET}{suffix}"


def choices(labels):
    for number, label in enumerate(labels, 1):
        print(f"  {Style.CYAN}{number}{Style.RESET}   {label}")


def print_banner(dry_run: bool = False, bg_run: bool = False):
    modes = ("  DRY-RUN" if dry_run else "") + ("  BG-DAEMON" if bg_run else "")
    print(heading("CoreX", f"v{VERSION}") + Style.YELLOW + modes + Style.RESET)


def log_info(msg: str):
    print(f"{Style.BLUE}{Style.BOLD}Info {Style.RESET} {msg}")


def log_success(msg: str):
    print(f"{Style.GREEN}{Style.BOLD}Done {Style.RESET} {msg}")


def log_warn(msg: str):
    print(f"{Style.YELLOW}{Style.BOLD}Warning {Style.RESET} {msg}")


def log_error(msg: str):
    print(f"{Style.RED}{Style.BOLD}Error {Style.RESET} {msg}", file=sys.stderr)


def log_step(step: str, detail: str):
    print(f"{Style.CYAN}{Style.BOLD}  {Style.RESET} {Style.BOLD}{step}:{Style.RESET} {Style.GRAY}{detail}{Style.RESET}")


def box_header(title: str, width: int = 70, color: str = Style.CYAN) -> str:
    return heading(title)


def box_footer(width: int = 70, color: str = Style.CYAN) -> str:
    return ""


def print_reference(reference):
    import shutil
    import textwrap

    width = max(24, shutil.get_terminal_size().columns - 3)
    for line in reference.splitlines():
        if not line:
            print()
        elif not line.startswith(" "):
            print(heading(line))
        else:
            fields = re.split(r" {2,}", line.strip(), maxsplit=1)
            if len(fields) == 1 or line.strip().count("@") > 1:
                print(textwrap.fill(line.strip(), width, initial_indent="  ", subsequent_indent="  "))
                continue
            key, desc = fields
            if len(key) <= 36 and width >= 70:
                wrapped = textwrap.wrap(desc, width - 40)
                print(f"  {Style.CYAN}{key:<37}{Style.RESET} {wrapped[0]}")
                for part in wrapped[1:]:
                    print(" " * 40 + part)
            else:
                print(f"  {Style.CYAN}{key}{Style.RESET}")
                print(textwrap.indent(textwrap.fill(desc, width-4), "    "))


def workspace_colors():
    if PLAIN:
        return "", "", ""
    fields = dict(pair.split(":", 1) for pair in get_fzf_theme_colors().split(","))

    def color(value, channel=48):
        if value.startswith("#"):
            r, g, b = bytes.fromhex(value[1:])
            return f"\033[{channel};2;{r};{g};{b}m"
        return f"\033[{channel};5;{value}m"

    return color(fields["bg"]), color(fields["bg+"]), color(fields["border"], 38)
