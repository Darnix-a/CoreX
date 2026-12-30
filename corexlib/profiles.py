"""Portable profile imports, exports and custom actions."""

from pathlib import Path
from typing import List
from typing import Optional
import json
import re
import shutil
import socket
import sys
import time

from .config import CoreXConfig, action_disabled, initialize_user_config, invalidate_config_cache, load_config, read_config_toml
from .fzf import run_fzf
from .platform_utils import self_command
from .settings import CONFIG_FILE, DEFAULT_CONFIG_TEMPLATE, STATE_FILE, VERSION
from .state import load_user_state, save_user_state
from .style import THEMES, box_footer, box_header, log_error, log_info, log_success, log_warn

# ---------------------------------------------------------------------------
# PROFILE & DOTFILES SYNCHRONIZATION
# ---------------------------------------------------------------------------
def personal_actions(cfg):
    custom = {}
    overrides = {}
    disabled = []
    for cid, definition in sorted(cfg.action_overrides.items()):
        if action_disabled(definition):
            disabled.append(cid)
            definition = {key: value for key, value in definition.items() if key != "disabled"}
        if definition:
            target = overrides if cid in cfg.default_actions else custom
            target[cid] = definition
    return custom, overrides, disabled


def builtin_custom(cfg: CoreXConfig, args: List[str]):
    from .runner import execute_command

    if args and args[0] in ("--help", "-h", "help"):
        print("Usage: cx custom [--list|-l]")
        return 0
    raw = bool(args and args[0] in ("--list", "-l", "--raw"))
    if args and not raw:
        log_error("Usage: cx custom [--list|-l]")
        return 2

    custom, overrides, disabled = personal_actions(cfg)
    if not raw:
        print(box_header("CUSTOM ACTIONS & CONFIGURATION OVERRIDES"))
        if not cfg.action_overrides:
            print(f"No overrides in {cfg.source_path or CONFIG_FILE}.")
    for cid, fields in sorted(cfg.action_overrides.items()):
        spec = cfg.commands.get(cid)
        category = spec.category if spec else fields.get("category", "Custom Actions")
        description = spec.description if spec else fields.get("description", "")
        if raw:
            print("\t".join(str(field).replace("\t", " ").replace("\n", " ")
                            for field in (cid, category, description)))
        else:
            kind = "disabled" if cid in cfg.disabled_actions else "override" if cid in overrides else "custom"
            extra = f" ({', '.join(fields)})" if cid in overrides else ""
            print(f" {cid} [{kind}]{extra} {description}")
    if raw:
        return 0
    print(box_footer())
    if not sys.stdin.isatty() or not cfg.action_overrides:
        return 0
    active = [cid for cid in sorted(custom.keys() | overrides.keys())
              if cid in cfg.commands and not cfg.commands[cid].unavailable]
    selected = run_fzf(
        [f"{cid}\t{cfg.commands[cid].description}" for cid in active],
        prompt="Custom actions > ", preview_cmd=f"{self_command(cfg.source_path)} __preview {{1}}",
        extra_args=["--delimiter=\t"],
    ) if active else []
    if selected:
        execute_command(selected[0].split("\t", 1)[0], cfg)
    return 0


def builtin_export(cfg: CoreXConfig, target_path: Optional[str] = None, full: bool = False):
    from .builder import ACTION_FIELDS

    out_path = Path(target_path).expanduser() if target_path else STATE_FILE.parent / f"corex-profile-{int(time.time())}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    custom, overrides, disabled = personal_actions(cfg)
    export_data = {
        "format": "corex-profile",
        "version": VERSION,
        "type": "full-catalog" if full else "user-overrides",
        "exported_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hostname": socket.gethostname(),
        "theme": cfg.theme,
        "editor": cfg.editor,
        "pinned": load_user_state().get("pinned", []),
        "settings": cfg.setting_overrides,
        "custom_commands": custom,
        "overrides": overrides,
        "disabled_commands": disabled,
        "total_catalog_count": len(cfg.commands),
    }
    if full:
        export_data["commands"] = {
            cid: {field: getattr(spec, field) for field in ACTION_FIELDS if hasattr(spec, field)}
            for cid, spec in cfg.commands.items()
        }
    out_path.write_text(json.dumps(export_data, indent=2) + "\n", encoding="utf-8")
    log_success(f"Exported {'full catalog' if full else 'personal configuration'} to {out_path}")


def builtin_import(cfg: CoreXConfig, source_path: Optional[str] = None):
    from .builder import save_action_definition, save_config_section, sync_completions

    if not source_path:
        log_error("Usage: cx import <path-to-profile.json>")
        return 2
    in_path = Path(source_path).expanduser()
    data = json.loads(in_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("format") != "corex-profile":
        log_error("Invalid CoreX profile format.")
        return 1

    path = cfg.source_path or CONFIG_FILE
    if path.exists():
        backup = path.with_name(f"{path.name}.bak.{time.time_ns()}")
        shutil.copyfile(path, backup)
        log_info(f"Backup: {backup}")
    else:
        initialize_user_config(path)

    settings = data.get("settings", {})
    if not isinstance(settings, dict):
        settings = {}
    defaults = read_config_toml(DEFAULT_CONFIG_TEMPLATE)
    for section in ("general", "ai"):
        values = settings.get(section, {})
        values = {key: value for key, value in values.items() if key in defaults.get(section, {})} if isinstance(values, dict) else {}
        if section == "general":
            if data.get("theme") in THEMES:
                values.setdefault("theme", data["theme"])
            if isinstance(data.get("editor"), str):
                values.setdefault("editor", data["editor"])
        if values:
            save_config_section(path, section, {**read_config_toml(path).get(section, {}), **values})

    definitions = {}
    for field in ("custom_commands", "overrides"):
        entries = data.get(field)
        if isinstance(entries, dict):
            definitions.update(entries)
    if not any(key in data for key in ("custom_commands", "overrides", "disabled_commands")):
        entries = data.get("commands", {})
        if isinstance(entries, dict):
            definitions.update({cid: value for cid, value in entries.items() if cid not in cfg.default_actions})
    disabled = data.get("disabled_commands", [])
    if isinstance(disabled, list):
        for cid in disabled:
            if isinstance(cid, str) and isinstance(definitions.get(cid, {}), dict):
                definitions[cid] = {**definitions.get(cid, {}), "disabled": True}

    restored = 0
    for cid, definition in definitions.items():
        if not re.fullmatch(r"[A-Za-z0-9_-]+", cid) or not isinstance(definition, dict):
            log_warn(f"Skipping invalid action definition for {cid!r}.")
            continue
        save_action_definition(cid, definition, path, merge=True)
        restored += 1

    pinned = data.get("pinned")
    if isinstance(pinned, list):
        state = load_user_state()
        state["pinned"] = pinned
        save_user_state(state)
    invalidate_config_cache()
    sync_completions(load_config(cfg.source_path))
    log_success(f"Imported {restored} action settings from {in_path}")
    return 0
