# CoreX usage and configuration

CoreX (`cx`) is a keyboard-driven command launcher and collection of small terminal tools for Linux and macOS.

I built it because I kept forgetting the commands I use for system maintenance, media, networking and development. Instead of keeping another list of shell aliases, I wanted to be able to search for what I needed and run it from one place.

There are 184 stock actions, plus whatever you add yourself. Most are ordinary Bash commands defined in TOML; more involved tools are implemented in Python. CoreX itself uses the standard library, so there is no Python dependency installation.

CoreX 4.1.0 adds a searchable command workspace on Linux and macOS.

## Install

Requirements: Python 3.11 or newer, Bash, and a recent version of [fzf](https://github.com/junegunn/fzf) with `--with-shell` and `--footer` support.

On macOS, install the dependencies through Homebrew:

```sh
brew install python fzf
```

On Linux, use your distro's package manager. Then, on either OS, install from the repository with:

```sh
curl -fsSL https://cx.drnx.dev/install.sh | sh
```

Or clone the repository yourself:

```sh
git clone https://github.com/Darnix-a/CoreX.git
cd CoreX
./install.sh
```

The installer links `cx` and `corex` into `~/.local/bin`, creates a config if you don't have one, installs shell completions, and adds a desktop launcher. Keep the checkout around: the links point into it.

If `cx` isn't found, add `~/.local/bin` to your shell's PATH. On Arch, you can also build from the [PKGBUILD](../packaging/PKGBUILD) using `makepkg -si` in the `packaging` directory. The package is not on the AUR yet.

Run `cx doctor --dry-run` to check the catalog and see which optional tools you are missing. You do not need to install every tool to use CoreX.

## Usage

```sh
cx                         # open the launcher
cx find audio              # search by name, description, or command
cx --list                  # action IDs, categories, and descriptions
cx proc                    # inspect running processes
cx media-info file.mp4     # inspect media codecs and metadata
cx calc '2 ** 10'
cx --dry-run snap-now      # see what an action would run
cx pin disks               # keep an action at the top
cx stats                   # see your local action history
```

The full workspace needs 104 columns and 20 rows. In a smaller terminal, resize or press C for compact mode (32 × 9 minimum). Use `COREX_UI=fzf cx` for the classic picker.

Inside the launcher, type a command name, alias, description or a tag such as `@dev`, `@net`, `@audio`, `@sys`, or `@pinned`.

| Key | Action |
| --- | --- |
| ← → | Browse favorites, recent commands and categories |
| ↑ ↓ | Select a command |
| Enter | Run the selected action |
| Tab | Pin or unpin it |
| Ctrl+N | Create a custom action |
| Ctrl+R | Reload the catalog |
| Ctrl+D | Preview execution |
| Ctrl+Y | Copy the command |
| Ctrl+E | Edit the command before running |
| ? | Toggle the inspector |
| Ctrl+V | Open full details and run any configured preview |
| Ctrl+G | Show shortcuts |
| Ctrl+U | Clear search |
| Esc | Back or quit |

## Linux and macOS

Both platforms use the same action IDs and configuration. CoreX picks the appropriate implementation when it loads the catalog.

Linux uses tools such as systemd, NetworkManager, PipeWire, and the available Linux hardware utilities. macOS uses the native equivalents where possible, including CoreWLAN, Core Audio, APFS, BSD process utilities, and Homebrew. Some macOS display, Wi-Fi and audio functions require Xcode Command Line Tools; the native helper is compiled and cached on first use.

Linux-only actions with no reasonable macOS equivalent (including NVIDIA-specific GPU controls) are marked unavailable rather than run anyway. `cx --list` and `cx doctor` show those limitations.

The platform-specific catalog overrides live in [config.macos.toml](../config.macos.toml). The shared stock catalog is [config.default.toml](../config.default.toml).

## Make it yours

The user config is `~/.config/corex/config.toml`. You only need to write your changes; stock actions are loaded automatically. Existing configs that contain the full stock catalog still work.

```toml
[general]
editor = "nvim"
theme = "ember"

[commands.project-status]
category = "Custom Actions"
description = "Show Git status in my project"
command = "git -C ~/projects/my-app status --short"
deps = ["git"]

[commands.calc]
description = "Calculator"
```

On macOS, a custom action can override its command with a `[commands.project-status.macos]` table. Set `disabled = true` to hide an action.

You can also use `cx new` or `cx edit <action>` instead of editing TOML directly. Browse your changes with `cx custom --list`, or move them between machines with `cx export profile.json` and `cx import profile.json`.

## Background jobs

```sh
cx --bg serve-dir
cx bg list
cx bg logs serve-dir
cx bg status serve-dir
cx bg stop serve-dir
```

With a working systemd user session, CoreX runs background actions as transient user services. On macOS and Linux without systemd, it uses a detached local worker instead. The command interface is the same on both platforms. Local worker logs are stored in `~/.local/share/corex/logs/`.

## Kiro scripting

CoreX can embed [Kiro](https://github.com/Darnix-a/kiro), my scripting language. It is optional and loaded only when a script runs.

From a Kiro checkout:

```sh
./install.sh --embed --no-path
```

Save this as `status.kr`:

```python
import cx

print("CoreX {cx.version} · {len(cx.commands)} actions")
```

```sh
cx kiro ./status.kr
cx bg run ./status.kr
```

You can register scripts as actions by setting their command to `cx kiro '/path/to/script.kr'` in TOML. Scripts receive the action name, arguments, version, and catalog through the `cx` module. CoreX prints return values as JSON and propagates `exit(code)`.

For a custom library location, set `CX_KIRO_LIBRARY` to the full shared library path.

## Development

The executable is intentionally small. Code is grouped by responsibility in [corexlib/](../corexlib/), not packaged as one giant script.

- `cli.py`, `runner.py`, `dispatch.py` deal with command-line arguments and execution.
- `config.py`, `catalog.py`, `state.py` manage configuration, action IDs, and user state.
- `launcher.py`, `workspace.py`, `fzf.py`, `style.py` handle the terminal interface.
- `platform_utils.py`, `mac_actions.py`, `macos_native.py`, `job_backend.py` cover platform differences.
- The other feature modules are named for their respective tools.

See [docs/architecture.md](architecture.md) for the module layout. To run the checks:

```sh
python3 -m py_compile corex corexlib/*.py
bash -n install.sh uninstall.sh
sh -n bootstrap.sh
python3 -m unittest discover -s tests -v
```

The test suite includes catalog parity, CLI behavior, config migrations, background jobs and installation. Native macOS tests require a Mac and its SDK. Set `CX_KIRO_LIBRARY` when you want to run the optional integration tests against a built Kiro library.

## Updating or removing CoreX

From a Git checkout, `cx upgrade` pulls updates, refreshes completions and checks the catalog. Preview it with `cx upgrade --dry-run`. The old `macos-support` branch is retained for existing installations; once updated to 4.0, CoreX fetches future updates from `main`.

To uninstall:

```sh
./uninstall.sh --keep-folder
```

Read the uninstall prompts before confirming: CoreX can also remove its saved state and configuration.

[MIT license](../LICENSE) · [Project site](https://cx.drnx.dev)
