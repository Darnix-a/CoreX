"""Runtime paths, platform selection and version."""

from pathlib import Path
import sys

IS_MACOS = sys.platform == "darwin"

COREX_EXECUTABLE = Path(__file__).resolve().parents[1] / "corex"

SOURCE_DIR = COREX_EXECUTABLE.parent

ACTION_SHELL = "/bin/bash"

VERSION = "4.0.0"
USER_AGENT = f"CoreX/{VERSION}"

CACHE_SCHEMA = 5

CONFIG_FILE = Path.home() / ".config" / "corex" / "config.toml"

DEFAULT_CONFIG_TEMPLATE = next(
    (path for path in (
        SOURCE_DIR / "config.default.toml",
        SOURCE_DIR.parent / "share/corex/config.default.toml",
        SOURCE_DIR.parent.parent / "share/corex/config.default.toml",
    ) if path.is_file()),
    Path("/usr/share/corex/config.default.toml"),
)

MACOS_CONFIG_TEMPLATE = SOURCE_DIR / "config.macos.toml"

MAC_CLIPBOARD_FILE = Path.home() / ".local" / "share" / "corex" / "clipboard.json"

CONFIG_CACHE_FILE = Path.home() / ".cache" / "corex" / "config_cache.pickle"

NOTES_DIR = Path.home() / ".local" / "share" / "corex" / "notes"

TODO_FILE = Path.home() / ".local" / "share" / "corex" / "todo.json"

STATE_FILE = Path.home() / ".local" / "share" / "corex" / "state.json"
