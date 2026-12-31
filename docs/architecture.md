# CoreX internals

The repository has one entry point and one shared action catalog. OS-specific action definitions override fields in the default catalog; user overrides are merged last.

## Layout

| Module | Responsibility |
| --- | --- |
| `settings`, `catalog` | Runtime paths, version, action aliases and categories |
| `config`, `state` | TOML loading, cache, personal state and favorite actions |
| `cli`, `runner`, `dispatch` | Parse arguments, validate and dispatch actions |
| `launcher`, `workspace`, `fzf`, `style`, `appearance` | Interactive picker, preview and theme |
| `builder`, `profiles`, `discovery` | Edit actions, sync profiles, search and statistics |
| `platform_utils`, `mac_actions`, `macos_native` | Shared host helpers and macOS-specific implementations |
| `background`, `job_backend` | Job interface, systemd and detached workers |
| `kiro` | Optional shared-library embedding |
| `ai`, `media`, `radio`, `network`, `system`, `processes` | Feature implementations |
| `daily`, `devtools`, `toys` | Everyday commands, development utilities and terminal games |
| `doctor`, `integrations`, `completions`, `formatting` | Maintenance, setup and shared helpers |

The `corex` script delegates to `corexlib.cli.main`; the `cx` symlink behaves identically. Feature modules are imported on demand by the CLI so ordinary version and catalog queries do not initialize unrelated features. Keep the catalog and user-facing action IDs stable and use the smallest applicable module for a new implementation.

## Compatibility

- `config.default.toml` is the Linux/shared catalog. `config.macos.toml` supplies macOS variants and unavailable reasons.
- User config is stored under `~/.config/corex`, notes and jobs under `~/.local/share/corex`, cache under `~/.cache/corex`. Old configuration files and exported profiles are retained. The cache schema changed so outdated monolithic pickles are ignored and rebuilt.
- Use `settings.IS_MACOS` for platform decisions; native helpers live in `macos_native.py` and the Swift source is in `packaging/macos/`.
- Use `settings.COREX_EXECUTABLE` or `platform_utils.self_command()` when invoking the CLI from a worker or fzf preview, rather than a feature module's file path.
- Keep optional tools optional. A missing dependency should report an understandable error or audit warning.
- Always run the test suite on Linux and on native macOS before merging changes.

## Adding an action

Add its definition to the stock catalog. If the shell implementation doesn't work on macOS, provide a variant (or a clear unavailable reason). For a Python builtin, place the implementation in the relevant feature module and register it in `dispatch.py`. Add an isolated regression test rather than running destructive or system-changing actions during CI.
