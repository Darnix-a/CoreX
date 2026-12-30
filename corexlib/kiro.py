"""Embedded Kiro scripting and script execution."""

from pathlib import Path
from typing import List
from typing import Optional
import json
import os
import sys

from .background import detach_background
from .config import CoreXConfig
from .settings import CONFIG_FILE, COREX_EXECUTABLE, VERSION

def _kiro_library() -> Path:
    override = os.environ.get("CX_KIRO_LIBRARY")
    if override:
        path = Path(override).expanduser().resolve()
    else:
        filename = "libkiro.dylib" if sys.platform == "darwin" else "libkiro.so"
        path = Path.home() / ".local" / "lib" / "kiro" / filename
    if not path.is_file():
        raise OSError(f"Kiro shared library missing at {path}; run Kiro's install.sh --embed")
    return path


def _background_job_id(command: str) -> str:
    """Map filenames with spaces or punctuation to safe, stable job IDs."""
    import hashlib
    import re

    if re.fullmatch(r"[A-Za-z0-9_-]{1,180}", command):
        return command
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", command).strip("-")[:160] or "kiro"
    digest = hashlib.sha256(command.encode("utf-8")).hexdigest()[:10]
    return f"{slug}-{digest}"


def run_kiro_script(arguments: List[str], cfg: CoreXConfig, *,
                    command: Optional[str] = None, background: bool = False,
                    dry_run: bool = False) -> int:
    """Run a Kiro script through the shared interpreter, with optional background dispatch."""
    import shlex

    if not arguments or arguments[0] in ("-h", "--help"):
        print("Usage: cx kiro <file.kr> [args...]")
        print("       cx bg run <file.kr> [args...]")
        return 0 if arguments else 2

    script = Path(arguments[0]).expanduser().resolve()
    args = arguments[1:]
    command = command or script.stem
    if dry_run:
        mode = "[DRY-RUN BG]" if background else "[DRY-RUN]"
        print(f"{mode} {shlex.join(['cx', 'kiro', str(script), *args])}")
        return 0

    try:
        if not script.is_file():
            raise OSError(f"script does not exist: {script}")
        library_path = _kiro_library()
        if background:
            argv = ["env", f"CX_KIRO_LIBRARY={library_path}", sys.executable,
                    str(COREX_EXECUTABLE), "--config", str(cfg.source_path or CONFIG_FILE),
                    "__kiro_run", command, str(script), *args]
            shell = f"cd {shlex.quote(os.getcwd())} && exec {shlex.join(argv)}"
            detach_background(_background_job_id(command), shell)
            return 0

        # Load only when a Kiro action runs, so ordinary CoreX startup stays unchanged.
        import ctypes
        library = ctypes.CDLL(str(library_path))
        library.kiro_embed_api_version.argtypes = []
        library.kiro_embed_api_version.restype = ctypes.c_uint32
        if library.kiro_embed_api_version() != 1:
            raise OSError(f"unsupported Kiro embedding API in {library_path}")
        library.kiro_run_corex_file.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        library.kiro_run_corex_file.restype = ctypes.c_void_p
        library.kiro_free_string.argtypes = [ctypes.c_void_p]
        library.kiro_free_string.restype = None
        context = json.dumps({"args": args, "command": command, "commands": sorted(cfg.commands),
                              "version": VERSION}).encode("utf-8")
        response = library.kiro_run_corex_file(str(script).encode("utf-8"), context)
        if not response:
            raise OSError("Kiro returned an empty embedding response")
        try:
            result = json.loads(ctypes.string_at(response))
        finally:
            library.kiro_free_string(response)
        if "error" in result:
            print(result["error"], file=sys.stderr)
        elif result.get("value") is not None:
            print(json.dumps(result["value"], ensure_ascii=False))
        return result["code"]
    except (OSError, AttributeError, ValueError) as error:
        print(f"cx kiro: {error}", file=sys.stderr)
        return 1
