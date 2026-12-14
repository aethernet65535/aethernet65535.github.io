#!/usr/bin/env python3
# Copyright (C) 2026 Liew Rui Yan
# SPDX-License-Identifier: GPL-2.0-only
"""Build, commit, and push the blog in one step.

    ./push.py
    ./push.py --dry-run

The script builds docs/, stages everything, lets tools/commit.py create the
Conventional Commit message, and pushes the current branch.  It refuses to
commit if the build fails, so a broken site is not published.

If a new article introduces characters outside the bundled font, the build
fails.  push.py then reads the source path saved by tools/font.py and rebuilds
the subset automatically.  It only stops when that path is missing.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FONT_SOURCE = ROOT / ".font-source"
BUNDLED_FONT = "blog mono"


def run(args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(args, cwd=ROOT, check=False)
    if check and result.returncode != 0:
        raise SystemExit(result.returncode)
    return result


def output(args: list[str]) -> str:
    return subprocess.run(
        args, cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout


def configured_font() -> str:
    try:
        data = tomllib.loads((ROOT / "blog.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return ""
    site = data.get("site")
    if not isinstance(site, dict):
        return ""
    family = site.get("font_family")
    return family if isinstance(family, str) else ""


def saved_font_source() -> Path | None:
    try:
        value = FONT_SOURCE.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    if not value:
        return None
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path


def build() -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        [sys.executable, str(ROOT / "build.py")],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    return result


def font_problem(result: subprocess.CompletedProcess[str]) -> bool:
    return (
        "bundled font does not cover" in result.stderr
        or "missing bundled font" in result.stderr
        or "font coverage file" in result.stderr
    )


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
        help="override the saved full Maple Mono NF CN font for this run",
    )
    parser.add_argument("--type", dest="commit_type", help="override the commit type")
    parser.add_argument("--scope", help="override the commit scope")
    parser.add_argument("--subject", help="override the commit subject")
    args = parser.parse_args(argv)

    override = None
    if args.font_source is not None:
        override = args.font_source.expanduser()
        if not override.is_file():
            print(f"error: source font not found: {override}", file=sys.stderr)
            return 1

    family = configured_font()
    result = build()
    if (
        result.returncode != 0
        and family.casefold() == BUNDLED_FONT
        and font_problem(result)
    ):
        source = override or saved_font_source()
        if source is None:
            print(
                "error: the bundled font is missing characters, but no source "
                "font is saved.",
                file=sys.stderr,
            )
            print(
                'run once: ./tools/font.py set "Blog Mono" --source '
                "/path/to/MapleMono-NF-CN-Regular.ttf",
                file=sys.stderr,
            )
            return 1
        if not source.is_file():
            print(
                f"error: saved font source does not exist: {source}",
                file=sys.stderr,
            )
            print(
                'run: ./tools/font.py set "Blog Mono" --source '
                "/path/to/MapleMono-NF-CN-Regular.ttf",
                file=sys.stderr,
            )
            return 1

        print(f"Font subset is missing glyphs; rebuilding from {source}.")
        result = run(
            [
                sys.executable,
                str(ROOT / "tools" / "font_subset.py"),
                "--source",
                str(source),
            ],
            check=False,
        )
        if result.returncode != 0:
            return result.returncode
        result = build()

    if result.returncode != 0:
        return result.returncode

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
