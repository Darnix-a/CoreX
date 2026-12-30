# CoreX

An fzf-powered command launcher and terminal toolkit for Linux and macOS.

[Website](https://cx.drnx.dev) · [Command index](https://cx.drnx.dev/#commands) · [Documentation](docs/usage.md)

## Install

Requires Python 3.11+, Git, Bash and a recent version of fzf.

```sh
curl -fsSL https://raw.githubusercontent.com/Darnix-a/CoreX/main/bootstrap.sh | sh
```

The same installer is available at `https://cx.drnx.dev/install.sh`.

On macOS, install the dependencies first with `brew install git python fzf`. To install from a checkout instead, clone the repo and run `./install.sh`.

## Usage

```sh
cx                     # launcher
cx find audio          # search commands
cx proc                # process inspector
cx --dry-run snap-now  # preview an action
cx --bg serve-dir      # run in the background
cx bg                  # manage jobs
```

184 built-in actions, with live previews, custom commands, pinned favorites and themes. Linux and macOS share a catalog, with native implementations where they differ.

## Custom actions

Add actions to `~/.config/corex/config.toml`, or run `cx new`.

```toml
[commands.git-status]
description = "Git status in my project"
command = "git -C ~/projects/my-app status --short"
deps = ["git"]
```

CoreX also embeds [Kiro](https://github.com/Darnix-a/kiro) for scripts and automation.

## More

- [Configuration, keybindings and Kiro](docs/usage.md)
- [Architecture and development](docs/architecture.md)
- `cx doctor --dry-run` to check dependencies
- `cx upgrade` to update

MIT · CoreX 4.0
