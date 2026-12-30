"""Layered TOML configuration, action models and caching."""

from pathlib import Path
from typing import Any
from typing import Dict
from typing import List
from typing import Optional
import os
import re
import shutil
import sys

from . import settings
from .settings import CACHE_SCHEMA, CONFIG_CACHE_FILE, CONFIG_FILE, DEFAULT_CONFIG_TEMPLATE, MACOS_CONFIG_TEMPLATE, NOTES_DIR, TODO_FILE, VERSION
from .style import apply_theme, log_warn

def invalidate_config_cache():
    try:
        if CONFIG_CACHE_FILE.exists():
            CONFIG_CACHE_FILE.unlink(missing_ok=True)
    except Exception:
        pass


def set_config_theme(theme_name: str, config_path: Optional[Path] = None) -> bool:
    path = config_path or CONFIG_FILE
    if not path.exists():
        initialize_user_config(path)

    text = path.read_text(encoding="utf-8")
    if re.search(r'^\s*theme\s*=\s*["\'].*?["\']', text, flags=re.MULTILINE):
        new_text = re.sub(r'^\s*theme\s*=\s*["\'].*?["\']', f'theme = "{theme_name}"', text, flags=re.MULTILINE)
    elif re.search(r'^\s*\[general\]', text, flags=re.MULTILINE):
        new_text = re.sub(r'(^\s*\[general\].*?\n)', rf'\1theme = "{theme_name}"\n', text, count=1, flags=re.MULTILINE)
    else:
        new_text = f'[general]\ntheme = "{theme_name}"\n\n' + text

    path.write_text(new_text, encoding="utf-8")
    invalidate_config_cache()
    return True


# ---------------------------------------------------------------------------
# Declarative Command Model & TOML Config Loader
# ---------------------------------------------------------------------------
class CommandSpec:
    __slots__ = (
        "id",
        "category",
        "description",
        "command",
        "preview_cmd",
        "requires_sudo",
        "confirm",
        "deps",
        "unavailable",
    )

    def __init__(
        self,
        id: str,
        category: str,
        description: str,
        command: str,
        preview_cmd: str = "",
        requires_sudo: bool = False,
        confirm: bool = False,
        deps: Optional[List[str]] = None,
        unavailable: str = "",
    ):
        self.id = id
        self.category = category
        self.description = description
        self.command = command
        self.preview_cmd = preview_cmd
        self.requires_sudo = requires_sudo
        self.confirm = confirm
        self.deps = deps if deps is not None else []
        self.unavailable = unavailable


class CoreXConfig:
    def __init__(self):
        self.editor: str = ""
        self.notes_dir: Path = NOTES_DIR
        self.todo_file: Path = TODO_FILE
        self.color: bool = True
        self.theme: str = "catppuccin-mocha"
        self.comfyui_path: Path = Path.home() / "ComfyUI"
        self.comfyui_venv: str = "venv"
        self.comfyui_port: int = 8188
        self.comfyui_host: str = "127.0.0.1"
        self.vram_high_threshold_mb: int = 8192
        self.vram_low_threshold_mb: int = 4096
        self.comfyui_extra_flags: List[str] = ["--preview-method", "auto"]
        self.comfyui_auto_browser: bool = True
        self.comfyui_notify: bool = True
        self.ollama_url: str = "http://127.0.0.1:11434"
        self.ollama_model: str = "qwen2.5-coder:1.5b"
        self.ollama_auto_boot: bool = True
        self.commands: Dict[str, CommandSpec] = {}
        self.source_path: Optional[Path] = None
        self.action_overrides: Dict[str, Any] = {}
        self.disabled_actions = set()
        self.default_actions = set()
        self.setting_overrides: Dict[str, Any] = {}


def initialize_user_config(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as handle:
            handle.write("# CoreX user overrides. Built-in actions are loaded automatically.\n"
                         "# Set disabled = true in an action table to hide it.\n\n"
                         "[general]\n\n[commands]\n")
    except FileExistsError:
        pass


def read_config_toml(path: Path) -> Dict[str, Any]:
    import tomllib

    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        log_warn(f"Could not read {path}: {exc}")
        return {}


def changed_fields(defaults, overrides):
    return {key: value for key, value in overrides.items() if value != defaults.get(key)}


def action_disabled(definition):
    return str(definition.get("disabled", False)).lower() in ("true", "1", "yes")


def load_config(custom_path: Optional[Path] = None, ignore_cache: bool = False) -> CoreXConfig:
    path = custom_path or CONFIG_FILE
    if not path.exists():
        try:
            initialize_user_config(path)
        except OSError as exc:
            log_warn(f"Could not initialize {path}: {exc}")

    def stamp(file):
        try:
            stats = file.stat()
            return str(file), stats.st_mtime_ns, stats.st_size
        except FileNotFoundError:
            return None

    cache_key = (VERSION, CACHE_SCHEMA, sys.platform, stamp(path), stamp(DEFAULT_CONFIG_TEMPLATE),
                 stamp(MACOS_CONFIG_TEMPLATE) if settings.IS_MACOS else None)
    if not ignore_cache and custom_path is None and CONFIG_CACHE_FILE.exists():
        try:
            import pickle
            with CONFIG_CACHE_FILE.open("rb") as handle:
                key, cached_cfg = pickle.load(handle)
            if key == cache_key:
                if cached_cfg.color:
                    apply_theme(cached_cfg.theme)
                return cached_cfg
        except Exception:
            pass

    cfg = CoreXConfig()
    cfg.source_path = custom_path.resolve() if custom_path else None
    defaults = read_config_toml(DEFAULT_CONFIG_TEMPLATE)
    user_data = read_config_toml(path) if path.resolve() != DEFAULT_CONFIG_TEMPLATE.resolve() else {}
    data = {}
    for section in ("general", "ai"):
        stock = defaults.get(section, {})
        user = user_data.get(section, {})
        data[section] = {**stock, **user}
        diff = changed_fields(stock, user)
        if diff:
            cfg.setting_overrides[section] = diff
    try:
        gen = data.get("general", {})
        cfg.editor = gen.get("editor", "")
        cfg.notes_dir = Path(os.path.expanduser(gen.get("notes_dir", str(NOTES_DIR))))
        cfg.todo_file = Path(os.path.expanduser(gen.get("todo_file", str(TODO_FILE))))
        cfg.color = gen.get("color", True)
        cfg.theme = str(gen.get("theme", "catppuccin-mocha")).strip()
        if cfg.color:
            apply_theme(cfg.theme)

        ai = data.get("ai", {})
        cfg.comfyui_path = Path(os.path.expanduser(ai.get("comfyui_path", "~/ComfyUI")))
        cfg.comfyui_venv = ai.get("comfyui_venv", "venv")
        cfg.comfyui_port = int(ai.get("comfyui_port", 8188))
        cfg.comfyui_host = str(ai.get("comfyui_host", "127.0.0.1"))
        cfg.vram_high_threshold_mb = int(ai.get("vram_high_threshold_mb", 8192))
        cfg.vram_low_threshold_mb = int(ai.get("vram_low_threshold_mb", 4096))
        cfg.comfyui_extra_flags = ai.get("comfyui_extra_flags", ["--preview-method", "auto"])
        cfg.comfyui_auto_browser = ai.get("comfyui_auto_browser", True)
        cfg.comfyui_notify = ai.get("comfyui_notify", True)
        cfg.ollama_url = ai.get("ollama_url", "http://127.0.0.1:11434")
        cfg.ollama_model = str(ai.get("model", "qwen2.5-coder:1.5b"))
        cfg.ollama_auto_boot = bool(ai.get("auto_boot", True))

        raw_cmds = user_data.get("commands", {})
        default_cmds = defaults.get("commands", {})
        cfg.default_actions = set(default_cmds)
        macos_commands = read_config_toml(MACOS_CONFIG_TEMPLATE).get("commands", {}) if settings.IS_MACOS else {}

        for cid, definition in {**default_cmds, **raw_cmds}.items():
            stock = default_cmds.get(cid, {})
            overrides = changed_fields(stock, raw_cmds.get(cid, {}))
            if overrides:
                cfg.action_overrides[cid] = overrides
            platform = macos_commands.get(cid, {}) if settings.IS_MACOS and "command" not in overrides else {}
            cdef = {**stock, **platform, **overrides}
            if settings.IS_MACOS:
                local_platform = definition.get("macos", {})
                if "command" in local_platform:
                    cdef.pop("unavailable", None)
                cdef.update(local_platform)
            if action_disabled(cdef):
                cfg.disabled_actions.add(cid)
                continue
            cfg.commands[cid] = CommandSpec(
                id=cid,
                category=cdef.get("category", "General"),
                description=cdef.get("description", ""),
                command=cdef.get("command", ""),
                preview_cmd=cdef.get("preview_cmd", ""),
                requires_sudo=bool(cdef.get("requires_sudo", False)),
                confirm=bool(cdef.get("confirm", False)),
                deps=list(cdef.get("deps", [])),
                unavailable=cdef.get("unavailable", ""),
            )

        # Save to fast cache
        if custom_path is None:
            try:
                import pickle
                CONFIG_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
                with CONFIG_CACHE_FILE.open("wb") as handle:
                    pickle.dump((cache_key, cfg), handle, protocol=pickle.HIGHEST_PROTOCOL)
            except Exception:
                pass

    except Exception as e:
        log_warn(f"Config parse warning ({path}): {e}")

    return cfg


def get_default_editor(cfg: CoreXConfig) -> str:
    if cfg.editor and shutil.which(cfg.editor):
        return cfg.editor
    env_ed = os.environ.get("EDITOR") or os.environ.get("VISUAL")
    if env_ed and shutil.which(env_ed):
        return env_ed
    for c in ["nvim", "micro", "helix", "nano", "vi"]:
        if shutil.which(c):
            return c
    return "nano"
