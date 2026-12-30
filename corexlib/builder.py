"""Create, edit, validate and persist user-defined actions."""

from pathlib import Path
from typing import Any
from typing import Dict
from typing import List
from typing import Optional
import json
import re
import shutil
import subprocess
import sys

from . import settings
from .catalog import CATEGORY_TAGS
from .completions import generate_bash_completions, generate_fish_completions, generate_zsh_completions
from .config import CoreXConfig, changed_fields, get_default_editor, initialize_user_config, invalidate_config_cache, load_config, read_config_toml
from .fzf import run_fzf
from .settings import ACTION_SHELL, CONFIG_FILE
from .style import Style, box_footer, box_header, get_tag_color, log_error, log_info, log_success, log_warn

# ---------------------------------------------------------------------------
# IN-APP COMMAND BUILDER & ACTION STUDIO
# ---------------------------------------------------------------------------
ACTION_FIELDS = ("category", "description", "command", "preview_cmd", "requires_sudo",
                 "confirm", "deps", "unavailable", "disabled")


def replace_config_section(text, name, values):
    assignments = [f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in values.items()]
    if not assignments:
        return text
    block = "\n".join([f"[{name}]", *assignments]) + "\n\n"
    pattern = rf"(?ms)^\s*\[{re.escape(name)}\][^\n]*\n.*?(?=(?:^[ \t]*\[|\Z))"
    updated, found = re.subn(pattern, lambda _: "\n" + block, text)
    return updated if found else text.rstrip() + "\n\n" + block


def save_config_section(path, name, values):
    text = path.read_text(encoding="utf-8")
    path.write_text(replace_config_section(text, name, values), encoding="utf-8")
    invalidate_config_cache()


def save_action_definition(
    cid: str, definition: Dict[str, Any], config_path: Optional[Path] = None,
    macos_only: bool = False, merge: bool = False,
):
    """Write editable action fields while preserving other tables."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", cid):
        raise ValueError(f"Invalid action ID {cid!r}")
    path = config_path or CONFIG_FILE
    if not path.exists():
        initialize_user_config(path)
    text = path.read_text(encoding="utf-8")
    existing = read_config_toml(path).get("commands", {}).get(cid, {}) if merge else {}
    base = f"commands.{cid}"
    tables = {}
    if not macos_only:
        tables[base] = {**existing, **definition}
    variant = definition if macos_only else definition.get("macos")
    if isinstance(variant, dict):
        tables[f"{base}.macos"] = {**existing.get("macos", {}), **variant}
    for name, values in tables.items():
        text = replace_config_section(text, name, {key: values[key] for key in ACTION_FIELDS if key in values})
    path.write_text(text, encoding="utf-8")
    invalidate_config_cache()


def save_command_to_config(
    cid: str,
    category: str,
    description: str,
    command: str,
    preview_cmd: str = "",
    requires_sudo: bool = False,
    confirm: bool = False,
    deps: Optional[List[str]] = None,
    config_path: Optional[Path] = None,
    macos_only: bool = False,
):
    save_action_definition(cid, {
        "category": category,
        "description": description,
        "command": command,
        "preview_cmd": preview_cmd,
        "requires_sudo": requires_sudo,
        "confirm": confirm,
        "deps": deps or [],
    }, config_path, macos_only)


def remove_command_from_config(cid: str, config_path: Optional[Path] = None) -> bool:
    """Removes a command from config.toml."""
    path = config_path or CONFIG_FILE
    if not path.exists():
        return False
    text = path.read_text(encoding="utf-8")
    pattern = rf"(?ms)^\[commands\.{re.escape(cid)}(?:\.macos)?\].*?(?=(?:^\[|\Z))"
    if not re.search(pattern, text):
        return False
    new_text = re.sub(pattern, "", text)
    new_text = re.sub(r"\n{3,}", "\n\n", new_text)
    path.write_text(new_text, encoding="utf-8")
    invalidate_config_cache()
    return True


def sync_completions(cfg: CoreXConfig):
    """Regenerates and updates completions across fish, bash, and zsh."""
    fish_path = Path.home() / ".config" / "fish" / "completions" / "cx.fish"
    if fish_path.parent.exists():
        try:
            fish_path.write_text(generate_fish_completions(cfg), encoding="utf-8")
        except Exception:
            pass

    bash_path = Path.home() / ".local" / "share" / "bash-completion" / "completions" / "cx"
    if bash_path.parent.exists():
        try:
            bash_path.write_text(generate_bash_completions(cfg), encoding="utf-8")
        except Exception:
            pass

    zsh_path = Path.home() / ".zsh" / "completions" / "_cx"
    if zsh_path.parent.exists():
        try:
            zsh_path.write_text(generate_zsh_completions(cfg), encoding="utf-8")
        except Exception:
            pass


def refresh_action_config(cfg: CoreXConfig):
    updated = load_config(cfg.source_path)
    cfg.commands = updated.commands
    cfg.action_overrides = updated.action_overrides
    cfg.disabled_actions = updated.disabled_actions
    sync_completions(cfg)


def detect_command_dependencies(cmd_str: str) -> List[str]:
    """Scans shell command string to detect common CLI binaries."""
    ignore = {
        "if", "then", "else", "elif", "fi", "for", "while", "do", "done",
        "case", "esac", "echo", "cd", "pwd", "read", "true", "false",
        "test", "exit", "return", "set", "unset", "export", "alias",
        "source", "exec", "eval", "sh", "bash", "zsh", "sudo", "cx", "corex"
    }
    tokens = re.findall(r"(?:^|[|;&]\s*)([a-zA-Z0-9_\-\.]+)", cmd_str)
    deps = []
    for tok in tokens:
        tok = tok.strip()
        if tok and tok not in ignore and shutil.which(tok) and tok not in deps:
            deps.append(tok)
    return deps


def prompt_user(msg: str, default: str = "") -> str:
    """Helper for reading user input with fallback default."""
    try:
        val = input(msg).strip()
        return val if val else default
    except (KeyboardInterrupt, EOFError):
        print()
        raise KeyboardInterrupt()


def wizard_create_action(cfg: CoreXConfig, initial_id: Optional[str] = None):
    """Interactive step-by-step wizard to create a new action."""
    print(f"\n{box_header('ACTION BUILDER: CREATE NEW ACTION', color=Style.CYAN)}")
    print(f" {Style.GRAY}Follow the guided steps below. Press Ctrl+C to cancel.{Style.RESET}\n")

    # Step 1: Command Identifier
    cid = ""
    while not cid:
        raw_id = prompt_user(f"◈ {Style.BOLD}[1/6] Command ID / Slug{Style.RESET} [e.g. fast-backup, clean-pacman]: ", default=initial_id or "")
        cid = re.sub(r"[^a-zA-Z0-9_\-]", "-", raw_id.lower()).strip("-")
        if not cid:
            log_warn("Command ID cannot be empty.")
            continue
        if cid in cfg.commands:
            print(f"  {Style.YELLOW}▲ Action '{cid}' already exists!{Style.RESET}")
            ans = prompt_user(f"  Overwrite existing action '{cid}'? [y/N]: ", default="n").lower()
            if ans not in ("y", "yes"):
                cid = ""
                continue

    # Step 2: Category
    cats = list(CATEGORY_TAGS.keys())
    print(f"\n◈ {Style.BOLD}[2/6] Select Category:{Style.RESET}")
    for idx, cat_name in enumerate(cats, 1):
        tag = CATEGORY_TAGS[cat_name]
        color = get_tag_color(tag)
        print(f"   [{idx:2d}] {color}{tag:<9}{Style.RESET} {cat_name}")
    print(f"   [{len(cats)+1:2d}] {Style.ORANGE}@custom  {Style.RESET} Enter Custom Category")

    category = "Git, Dev & Code Utilities"
    cat_tag = "@dev"
    choice = prompt_user(f"  Choice [1-{len(cats)+1}, default: 6 (@dev)]: ", default="6").strip()
    if choice.isdigit() and 1 <= int(choice) <= len(cats):
        category = cats[int(choice) - 1]
        cat_tag = CATEGORY_TAGS[category]
    elif choice.isdigit() and int(choice) == len(cats) + 1:
        category = prompt_user("  Enter Custom Category Name: ", default="Custom Actions").strip()
        cat_tag = "@custom"
    else:
        found = False
        for cname, ctag in CATEGORY_TAGS.items():
            if choice.lower() in (ctag.lower(), cname.lower()):
                category = cname
                cat_tag = ctag
                found = True
                break
        if not found:
            category = "Git, Dev & Code Utilities"
            cat_tag = "@dev"

    # Step 3: Description
    print()
    desc = prompt_user(f"◈ {Style.BOLD}[3/6] Short Description{Style.RESET}: ", default=f"User action: {cid}")

    # Step 4: Shell Command & Live Syntax Validation
    print()
    cmd_str = ""
    while not cmd_str:
        cmd_str = prompt_user(f"◈ {Style.BOLD}[4/6] Shell Command to Execute{Style.RESET}: ")
        if not cmd_str:
            log_warn("Command string cannot be empty.")
            continue
        res = subprocess.run(["bash", "-n", "-c", cmd_str], capture_output=True, text=True)
        if res.returncode == 0:
            print(f"   {Style.GREEN}✔ Bash syntax check passed.{Style.RESET}")
        else:
            print(f"   {Style.RED}▲ Bash syntax warning/error:{Style.RESET} {res.stderr.strip()}")
            keep = prompt_user("   Keep this command anyway? [y/N]: ", default="n").lower()
            if keep not in ("y", "yes"):
                cmd_str = ""
                continue

    detected_deps = detect_command_dependencies(cmd_str)
    if detected_deps:
        print(f"   {Style.GRAY}Auto-detected dependencies: {', '.join(detected_deps)}{Style.RESET}")

    # Step 5: Live Preview Command
    print()
    prev_default = f"echo 'Action: {cid} | Runs: {cmd_str[:40]}...'"
    preview_cmd = prompt_user(f"◈ {Style.BOLD}[5/6] Live Preview Command{Style.RESET} (press Enter for default): ", default=prev_default)

    # Step 6: Privileges, Confirmation & Dependencies
    print()
    default_sudo = "y" if "sudo" in cmd_str else "n"
    sudo_ans = prompt_user(f"◈ {Style.BOLD}[6/6] Execution Options:{Style.RESET}\n  Requires Sudo / Root privileges? [{'Y/n' if default_sudo == 'y' else 'y/N'}]: ", default=default_sudo).lower()
    req_sudo = sudo_ans in ("y", "yes")

    conf_ans = prompt_user("  Prompt for confirmation before executing? [y/N]: ", default="n").lower()
    confirm = conf_ans in ("y", "yes")

    deps_default = ", ".join(detected_deps)
    deps_raw = prompt_user(f"  Binary dependencies (comma-separated, press Enter for '{deps_default or 'none'}'): ", default=deps_default)
    deps = [d.strip() for d in deps_raw.replace(" ", ",").split(",") if d.strip()]

    # Review & Test
    t_color = get_tag_color(cat_tag)
    print(f"\n{box_header('ACTION SPECIFICATION SUMMARY', color=t_color)}")
    print(f" {Style.BOLD}ID:{Style.RESET}           {Style.CYAN}{cid}{Style.RESET}")
    print(f" {Style.BOLD}Category:{Style.RESET}     {t_color}{cat_tag}{Style.RESET} {Style.GRAY}({category}){Style.RESET}")
    print(f" {Style.BOLD}Description:{Style.RESET}  {desc}")
    priv_tag = f"{Style.RED}ROOT (Sudo){Style.RESET}" if req_sudo else f"{Style.GREEN}USER (Safe){Style.RESET}"
    conf_tag = f"{Style.YELLOW}YES{Style.RESET}" if confirm else f"{Style.GRAY}NO{Style.RESET}"
    print(f" {Style.BOLD}Security:{Style.RESET}     {priv_tag}  •  Confirm: {conf_tag}")
    deps_str = ", ".join(deps) if deps else "native / none"
    print(f" {Style.BOLD}Dependencies:{Style.RESET} {deps_str}")
    print(f" {Style.BOLD}Command:{Style.RESET}      {Style.WHITE}{cmd_str}{Style.RESET}")
    print(box_footer(color=t_color))

    test_ans = prompt_user(f"\nWould you like to test-run this command now? [y/N]: ", default="n").lower()
    if test_ans in ("y", "yes"):
        print(f"\n{Style.CYAN}--- Executing Test Run ---{Style.RESET}")
        test_cmd = f"sudo {cmd_str}" if req_sudo and not cmd_str.strip().startswith("sudo") else cmd_str
        ret = subprocess.run(test_cmd, shell=True, executable=ACTION_SHELL)
        print(f"{Style.CYAN}--- Test Exited with Code {ret.returncode} ---{Style.RESET}\n")

    config_path = cfg.source_path or CONFIG_FILE
    save_ans = prompt_user(f"Save and register action '{cid}' to {config_path}? [Y/n]: ", default="y").lower()
    if save_ans in ("", "y", "yes"):
        save_command_to_config(
            cid=cid,
            category=category,
            description=desc,
            command=cmd_str,
            preview_cmd=preview_cmd,
            requires_sudo=req_sudo,
            confirm=confirm,
            deps=deps,
            config_path=config_path,
        )
        refresh_action_config(cfg)
        print(f"\n{box_header('ACTION SUCCESSFULLY REGISTERED', color=Style.GREEN)}")
        print(f"  {Style.GREEN}✔ Action '{cid}' saved to {config_path}{Style.RESET}")
        print(f"  {Style.GREEN}✔ Shell completions updated for Fish, Bash, and Zsh{Style.RESET}")
        print(f"  ⚡ Run it immediately with: {Style.BOLD}{Style.CYAN}cx {cid}{Style.RESET}")
        print(box_footer(color=Style.GREEN) + "\n")


def wizard_edit_action(cfg: CoreXConfig, target_id: Optional[str] = None):
    """Interactive wizard to edit an existing action."""
    cid = target_id
    if not cid:
        items = [f"{c.id}\t{c.description}" for c in cfg.commands.values()]
        if shutil.which("fzf") and sys.stdin.isatty():
            sel = run_fzf(items, prompt="Select action to edit > ")
            if sel:
                cid = sel[0].split("\t")[0].strip()
        if not cid:
            cid = prompt_user("Enter action ID to edit: ").strip()

    if not cid or cid not in cfg.commands:
        log_error(f"Action '{cid}' not found in configuration.")
        return

    spec = cfg.commands[cid]
    config_path = cfg.source_path or CONFIG_FILE
    print(f"\n{box_header(f'EDIT ACTION: {cid}', color=Style.YELLOW)}")
    print(f"  [1] Interactive Field-by-Field Wizard")
    print(f"  [2] Open in Text Editor ($EDITOR)")
    print(f"  [3] Cancel")
    mode = prompt_user("Choice [1-3, default: 1]: ", default="1").strip()

    if mode == "2":
        ed = get_default_editor(cfg)
        line_num = 1
        if config_path.exists():
            for idx, line in enumerate(config_path.read_text(encoding="utf-8").splitlines(), 1):
                if line.strip() == f"[commands.{cid}]":
                    line_num = idx
                    break
        subprocess.run([ed, f"+{line_num}", str(config_path)])
        log_success(f"Configuration file edited. Shell completions updating...")
        refresh_action_config(cfg)
        return

    if mode != "1":
        log_info("Edit canceled.")
        return

    print(f"\n {Style.GRAY}Press Enter to keep the existing value.{Style.RESET}\n")
    new_desc = prompt_user(f"Description [{spec.description}]: ", default=spec.description)
    new_cmd = prompt_user(f"Command [{spec.command}]: ", default=spec.command)
    new_prev = prompt_user(f"Preview Command [{spec.preview_cmd}]: ", default=spec.preview_cmd)
    new_sudo = prompt_user(f"Requires Sudo? [{'Y/n' if spec.requires_sudo else 'y/N'}]: ", default="y" if spec.requires_sudo else "n").lower() in ("y", "yes")
    new_conf = prompt_user(f"Confirm prompt? [{'Y/n' if spec.confirm else 'y/N'}]: ", default="y" if spec.confirm else "n").lower() in ("y", "yes")
    deps_str = ", ".join(spec.deps)
    new_deps_raw = prompt_user(f"Dependencies [{deps_str}]: ", default=deps_str)
    new_deps = [d.strip() for d in new_deps_raw.replace(" ", ",").split(",") if d.strip()]

    updates = {
        "description": new_desc, "command": new_cmd, "preview_cmd": new_prev,
        "requires_sudo": new_sudo, "confirm": new_conf, "deps": new_deps,
    }
    diff = changed_fields({key: getattr(spec, key) for key in updates}, updates)
    if not diff:
        log_info(f"No changes to '{cid}'.")
        return
    save_action_definition(cid, diff, config_path, macos_only=settings.IS_MACOS, merge=True)
    refresh_action_config(cfg)
    log_success(f"Action '{cid}' updated successfully!")


def wizard_delete_action(cfg: CoreXConfig, target_id: Optional[str] = None):
    """Safely removes an action from config.toml."""
    cid = target_id
    if not cid:
        items = [f"{c.id}\t{c.description}" for c in cfg.commands.values()]
        if shutil.which("fzf") and sys.stdin.isatty():
            sel = run_fzf(items, prompt="Select action to delete > ")
            if sel:
                cid = sel[0].split("\t")[0].strip()
        if not cid:
            cid = prompt_user("Enter action ID to delete: ").strip()

    if not cid or cid not in cfg.commands:
        log_error(f"Action '{cid}' not found.")
        return

    ans = prompt_user(f"Remove or disable action '{cid}'? [y/N]: ", default="n").lower()
    if ans in ("y", "yes"):
        if cid in cfg.default_actions:
            save_action_definition(cid, {"disabled": True}, cfg.source_path, merge=True)
            log_success(f"Disabled built-in action '{cid}'.")
        elif remove_command_from_config(cid, cfg.source_path):
            log_success(f"Removed custom action '{cid}'.")
        else:
            log_error(f"Could not remove '{cid}' from config file.")
            return
        refresh_action_config(cfg)
    else:
        log_info("Deletion canceled.")


def wizard_test_action(cfg: CoreXConfig, target_id: Optional[str] = None):
    """Validates action syntax, dependencies, and offers safe test-run."""
    from .runner import execute_command

    cid = target_id
    if not cid:
        items = [f"{c.id}\t{c.description}" for c in cfg.commands.values()]
        if shutil.which("fzf") and sys.stdin.isatty():
            sel = run_fzf(items, prompt="Select action to test > ")
            if sel:
                cid = sel[0].split("\t")[0].strip()
        if not cid:
            cid = prompt_user("Enter action ID to test: ").strip()

    if not cid or cid not in cfg.commands:
        log_error(f"Action '{cid}' not found.")
        return

    spec = cfg.commands[cid]
    print(f"\n{box_header(f'AUDIT & TEST: {cid}', color=Style.PURPLE)}")
    if not spec.command.startswith("cx __builtin"):
        res = subprocess.run(["bash", "-n", "-c", spec.command], capture_output=True, text=True)
        if res.returncode == 0:
            print(f" {Style.GREEN}✔ Shell Syntax:{Style.RESET} Valid")
        else:
            print(f" {Style.RED}✖ Shell Syntax Error:{Style.RESET} {res.stderr.strip()}")
    else:
        print(f" {Style.CYAN}◈ Dispatch:{Style.RESET} Native CoreX built-in action")

    for d in spec.deps:
        if shutil.which(d):
            print(f" {Style.GREEN}✔ Dependency '{d}':{Style.RESET} Installed ({shutil.which(d)})")
        else:
            print(f" {Style.RED}✖ Dependency '{d}':{Style.RESET} Missing from PATH")

    print(box_footer(color=Style.PURPLE))

    ans = prompt_user(f"\nExecute '{cid}' in dry-run mode? [Y/n]: ", default="y").lower()
    if ans in ("", "y", "yes"):
        execute_command(cid, cfg, dry_run=True)


def builtin_builder(cfg: CoreXConfig, extra_args: Optional[List[str]] = None):
    """Entrypoint for the In-App Command Builder & Cockpit Studio."""
    args = extra_args or []
    subaction = args[0].lower() if args else None
    target_id = args[1] if len(args) > 1 else None

    try:
        if subaction in ("new", "add", "create"):
            wizard_create_action(cfg, initial_id=target_id)
            return
        elif subaction in ("edit", "modify"):
            wizard_edit_action(cfg, target_id=target_id)
            return
        elif subaction in ("delete", "remove", "rm"):
            wizard_delete_action(cfg, target_id=target_id)
            return
        elif subaction in ("test", "validate", "check"):
            wizard_test_action(cfg, target_id=target_id)
            return

        while True:
            print(f"\n{box_header('COREX COMMAND BUILDER & ACTION STUDIO', color=Style.CYAN)}")
            print(f"  {Style.BOLD}[1]{Style.RESET} ⚡ Create New Action (Step-by-Step Wizard)")
            print(f"  {Style.BOLD}[2]{Style.RESET} ✎  Edit Existing Action")
            print(f"  {Style.BOLD}[3]{Style.RESET} ✖  Delete Action")
            print(f"  {Style.BOLD}[4]{Style.RESET} ◈  Test & Validate Action Syntax")
            print(f"  {Style.BOLD}[5]{Style.RESET} ⏻  Exit Studio")
            print(box_footer(color=Style.CYAN))

            choice = prompt_user("Select an option [1-5, default: 1]: ", default="1").strip()
            if choice == "1":
                wizard_create_action(cfg)
            elif choice == "2":
                wizard_edit_action(cfg)
            elif choice == "3":
                wizard_delete_action(cfg)
            elif choice == "4":
                wizard_test_action(cfg)
            elif choice in ("5", "q", "quit", "exit"):
                break
            else:
                log_warn("Invalid option.")
    except KeyboardInterrupt:
        print(f"\n{Style.GRAY}Action builder session ended.{Style.RESET}")
