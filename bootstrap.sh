#!/bin/sh
# Install from a complete Git checkout. Safe to pipe into sh: the function
# executes only after the shell has read the complete function definition.
install_corex() {
    set -eu
    repo=https://github.com/Darnix-a/CoreX.git
    platform=$(uname -s)

    case "$platform" in
        Linux) ;;
        Darwin)
            # Homebrew may be installed without its shellenv being active yet.
            for brew_bin in /opt/homebrew/bin/brew /usr/local/bin/brew; do
                if [ -x "$brew_bin" ]; then
                    prefix=${brew_bin%/bin/brew}
                    PATH="$prefix/bin:$prefix/sbin:$PATH"
                    export PATH
                    break
                fi
            done
            ;;
        *)
            printf 'CoreX supports Linux and macOS, not %s.\n' "$platform" >&2
            return 1
            ;;
    esac

    for dependency in git bash python3 fzf; do
        if ! command -v "$dependency" >/dev/null 2>&1; then
            printf 'CoreX needs %s. Install it and retry.\n' "$dependency" >&2
            if [ "$platform" = Darwin ]; then
                printf '%s\n' 'On macOS: brew install git python fzf' >&2
            fi
            return 1
        fi
    done
    if ! python3 -c 'import tomllib' 2>/dev/null; then
        printf '%s\n' 'CoreX needs Python 3.11 or newer.' >&2
        return 1
    fi

    source_dir="${HOME:?Set HOME before running the installer}/.local/share/corex/source"
    mkdir -p "$(dirname "$source_dir")"
    if [ ! -e "$source_dir" ]; then
        git clone --branch main -- "$repo" "$source_dir"
    elif [ ! -d "$source_dir/.git" ] ||
        [ "$(git -C "$source_dir" config --get remote.origin.url)" != "$repo" ] ||
        [ "$(git -C "$source_dir" branch --show-current)" != main ]; then
        printf 'CoreX checkout path is occupied: %s\n' "$source_dir" >&2
        return 1
    else
        printf '%s\n' 'Using the existing CoreX checkout. Run cx upgrade to fetch updates.'
    fi

    exec bash "$source_dir/install.sh" </dev/null
}

install_corex "$@"
