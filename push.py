#!/usr/bin/env python3
# Copyright (C) 2026 Liew Rui Yan
# SPDX-License-Identifier: GPL-2.0-only
"""Build, commit, and push the blog in one step.

    ./push.py
    ./push.py --dry-run
    ./push.py --font-source ~/MapleMono-NF-CN-Regular.ttf

The script builds docs/, stages everything, lets tools/commit.py create the
Conventional Commit message, and pushes the current branch.  It refuses to
commit if the build fails, so a broken site is not published.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run(args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(args, cwd=ROOT, check=False)
    if check and result.returncode != 0:
        raise SystemExit(result.returncode)
    return result


def output(args: list[str]) -> str:
    return subprocess.run(
        args, cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build, commit, and push the blog with one command."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="build and show pending changes without staging or committing",
    )
    parser.add_argument(
        "--font-source",
        type=Path,
        help="full MapleMono-NF-CN .ttf/.otf used to rebuild the font subset first",
    )
    parser.add_argument("--type", dest="commit_type", help="override the commit type")
    parser.add_argument("--scope", help="override the commit scope")
    parser.add_argument("--subject", help="override the commit subject")
    args = parser.parse_args(argv)

    if args.font_source is not None:
        source = args.font_source.expanduser()
        if not source.is_file():
            print(f"error: source font not found: {source}", file=sys.stderr)
            return 1
        run(
            [
                sys.executable,
                str(ROOT / "tools" / "font_subset.py"),
                "--source",
                str(source),
            ]
        )

    run([sys.executable, str(ROOT / "build.py")])

    changes = output(["git", "status", "--porcelain"])
    if not changes.strip():
        print("Nothing to publish; the working tree matches the last commit.")
        return 0

    if args.dry_run:
        print(changes, end="")
        print("Dry run; nothing was staged, committed, or pushed.")
        return 0

    run(["git", "add", "-A"])
    command = [sys.executable, str(ROOT / "tools" / "commit.py"), "--commit"]
    if args.commit_type:
        command.extend(["--type", args.commit_type])
    if args.scope is not None:
        command.extend(["--scope", args.scope])
    if args.subject:
        command.extend(["--subject", args.subject])
    result = run(command, check=False)
    if result.returncode != 0:
        return result.returncode

    branch = output(["git", "branch", "--show-current"]).strip()
    if not branch:
        print("error: cannot push from a detached HEAD", file=sys.stderr)
        return 1
    run(["git", "push"])
    print(f"Pushed {branch}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
