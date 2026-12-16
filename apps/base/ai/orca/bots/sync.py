#!/usr/bin/env python3
"""Compare or explicitly install the versioned Orca bot definitions."""
import argparse
import difflib
import os
from pathlib import Path
import tempfile

ROLES = ("planner", "coder", "reviewer")
SOURCE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home() / ".orca" / "bots",
                        help="bot homes directory (default: ~/.orca/bots)")
    parser.add_argument("--apply", action="store_true", help="install definitions after showing drift")
    args = parser.parse_args()
    changes = []
    for role in ROLES:
        source = SOURCE / role / "SOUL.md"
        target = args.home / role / "SOUL.md"
        # Never follow a bot-home or definition symlink on an apply.
        if args.home.is_symlink() or target.parent.is_symlink() or target.is_symlink():
            parser.error(f"refusing symlink in target: {target}")
        desired = source.read_text(encoding="utf-8")
        actual = target.read_text(encoding="utf-8") if target.exists() else ""
        if actual != desired:
            changes.append((target, desired))
            print("".join(difflib.unified_diff(actual.splitlines(keepends=True),
                  desired.splitlines(keepends=True), fromfile=str(target),
                  tofile=str(source))), end="")
    if args.apply:
        for target, desired in changes:
            target.parent.mkdir(parents=True, exist_ok=True)
            # Replace only SOUL.md, atomically, without touching dynamic files.
            fd, name = tempfile.mkstemp(dir=target.parent, prefix=".soul-")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as output:
                    output.write(desired)
                os.replace(name, target)
            finally:
                if os.path.exists(name):
                    os.unlink(name)
        print(f"Applied {len(changes)} definition(s).")
    else:
        print(f"{len(changes)} definition(s) differ; no files changed.")
    return 1 if changes and not args.apply else 0


if __name__ == "__main__":
    raise SystemExit(main())
