"""Shell completion generation."""

from .config import CoreXConfig

# ---------------------------------------------------------------------------
# SHELL COMPLETION GENERATION
# ---------------------------------------------------------------------------
def generate_fish_completions(cfg: CoreXConfig) -> str:
    lines = [
        "# Fish completions for CoreX (cx) - Generated from the action catalog",
        "complete -c cx -f",
        "complete -c cx -s h -l help -d 'Show CoreX help message'",
        "complete -c cx -s v -l version -d 'Show CoreX version'",
        "complete -c cx -l list -d 'Output tab-delimited command list'",
        "complete -c cx -l dry-run -d 'Preview commands without executing them'",
        "complete -c cx -l bg -d 'Detach command into background daemon scope'",
        "complete -c cx -l select -d 'Run interactive launcher and output selected command'",
        "complete -c cx -l select-raw -d 'Run interactive launcher and output raw shell command'",
        "complete -c cx -l pinned -d 'List all pinned favorite actions'",
        "complete -c cx -l no-color -d 'Disable ANSI terminal styling'",
        "complete -c cx -l config -r -F -d 'Custom TOML configuration path'",
        "complete -c cx -s y -l yes -d 'Bypass confirmation prompts'",
        "complete -c cx -n '__fish_use_subcommand' -a 'theme' -d 'Interactive theme switcher and palette previewer'",
        "complete -c cx -n '__fish_use_subcommand' -a 'pin' -d 'Pin an action to favorites'",
        "complete -c cx -n '__fish_use_subcommand' -a 'unpin' -d 'Unpin an action from favorites'",
        "complete -c cx -n '__fish_use_subcommand' -a 'pinned' -d 'List all pinned favorite actions'",
    ]
    for cid, spec in cfg.commands.items():
        desc_escaped = spec.description.replace("'", "\\'")
        lines.append(f"complete -c cx -n '__fish_use_subcommand' -a '{cid}' -d '{desc_escaped}'")
    lines.append("complete -c cx -n '__fish_use_subcommand' -a install-desktop -d 'Install desktop launcher'")
    lines.append("complete -c corex -w cx")
    return "\n".join(lines)


def generate_bash_completions(cfg: CoreXConfig) -> str:
    cmds = " ".join(cfg.commands.keys())
    return f"""# Bash completions for CoreX (cx)
_cx_completions() {{
    local cur
    cur=${{COMP_WORDS[COMP_CWORD]}}

    local commands="{cmds} theme pin unpin pinned install-desktop --pinned --dry-run --bg --help --version --list --yes"

    if [[ $COMP_CWORD -eq 1 ]]; then
        COMPREPLY=( $(compgen -W "$commands" -- "$cur") )
    fi
}}
complete -F _cx_completions cx
complete -F _cx_completions corex
"""


def generate_zsh_completions(cfg: CoreXConfig) -> str:
    lines = [
        "#compdef cx corex",
        "_cx() {",
        "    local -a commands",
        "    commands=(",
    ]
    for cid, spec in cfg.commands.items():
        clean_desc = spec.description.replace("'", "").replace(":", "-")
        lines.append(f"        '{cid}:{clean_desc}'")
    lines.append("        'theme:Interactive theme switcher'")
    lines.append("        'pin:Pin an action to favorites'")
    lines.append("        'unpin:Unpin an action from favorites'")
    lines.append("        'pinned:List pinned favorites'")
    lines.append("        'install-desktop:Install desktop launcher'")
    lines.extend([
        "    )",
        "    _arguments -C \\",
        "        '(-h --help)'{-h,--help}'[Show help]' \\",
        "        '(-v --version)'{-v,--version}'[Show version]' \\",
        "        '--dry-run[Preview commands]' \\",
        "        '--bg[Detach command in background]' \\",
        "        '--pinned[List pinned favorites]' \\",
        "        '--list[List all commands]' \\",
        "        '1: :->command' \\",
        "        '*:: :->args'",
        "    case $state in",
        "        command) _describe -t commands 'cx commands' commands ;;",
        "    esac",
        "}",
        "_cx \"$@\"",
    ])
    return "\n".join(lines)
