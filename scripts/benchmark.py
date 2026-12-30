#!/usr/bin/env python3
"""Compare warm CLI startup for two CoreX checkouts without touching user data."""

import argparse
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time


def measure(executable, args, home):
    start = time.perf_counter_ns()
    result = subprocess.run(
        [str(executable), *args],
        env={**os.environ, "HOME": str(home), "TERM": "xterm-256color"},
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=30,
    )
    return (time.perf_counter_ns() - start) / 1e6, result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="path to old CoreX executable")
    parser.add_argument("candidate", type=Path, help="path to new CoreX executable")
    parser.add_argument("--rounds", type=int, default=15)
    p = parser.parse_args()
    paths = [p.baseline.resolve(), p.candidate.resolve()]
    commands = [("--version",), ("--list",), ("calc", "2+2")]
    with tempfile.TemporaryDirectory(prefix="corex-benchmark-") as work:
        homes = [Path(work) / label for label in ("old", "new")]
        for home in homes:
            home.mkdir()
        for args in commands:
            samples = [[], []]
            for i, path in enumerate(paths):
                measure(path, args, homes[i])
                measure(path, args, homes[i])
            for round_number in range(p.rounds):
                order = (0, 1) if round_number % 2 == 0 else (1, 0)
                for i in order:
                    t, output = measure(paths[i], args, homes[i])
                    if args == ("calc", "2+2") and b"4" not in output:
                        raise RuntimeError(f"Unexpected calculator result from {paths[i]}")
                    samples[i].append(t)
            old, new = (statistics.median(s) for s in samples)
            print(f"{' '.join(args):18} old={old:7.1f} ms  new={new:7.1f} ms  speedup={old/new:.2f}x")


if __name__ == "__main__":
    main()
