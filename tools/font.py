#!/usr/bin/env python3
# Copyright (C) 2026 Liew Rui Yan
# SPDX-License-Identifier: GPL-2.0-only
"""List or change the first font family used by the blog.

GitHub Pages serves static files, so a permanent font change still means
editing blog.toml, rebuilding docs/, and pushing the result.  This script makes
the edit and the rebuild one step.

    ./tools/font.py list
    ./tools/font.py show
    ./tools/font.py set "Noto Sans Mono CJK SC"
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "blog.toml"
DEFAULT_FONT = "Noto Sans Mono CJK SC"
FORBIDDEN = set('"\\,;{}<>\n\r')


class FontError(Exception):
    """A problem with the font name or the configuration file."""


def validate_family(family: str) -> str:
    family = family.strip()
    if not family:
        raise FontError("font family must not be empty")
    if len(family) > 100:
        raise FontError("font family is too long")
    if any(character in FORBIDDEN for character in family):
        raise FontError(
            "use one plain family name, without quotes, commas, braces, "
            "semicolons, or angle brackets"
        )
    return family


def current_family() -> str:
    try:
        with CONFIG.open("rb") as handle:
            data = tomllib.load(handle)
    except FileNotFoundError as exc:
        raise FontError(f"missing configuration file: {CONFIG}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise FontError(f"{CONFIG}: {exc}") from exc

    site = data.get("site")
    if not isinstance(site, dict):
        raise FontError(f"{CONFIG}: missing [site] table")
    family = site.get("font_family", DEFAULT_FONT)
    if not isinstance(family, str):
        raise FontError(f"{CONFIG}: [site].font_family must be a string")
    return family


def installed_families() -> list[str]:
    commands = (
        ["fc-list", ":spacing=mono", "family"],
        ["fc-list", ":lang=zh", "family"],
    )
    families: set[str] = set()
    for command in commands:
        try:
            result = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
            )
        except FileNotFoundError:
            continue
        if result.returncode != 0:
            continue
        for line in result.stdout.splitlines():
            # fc-list separates a family name from style aliases with commas.
            # The first field is the family to pass to this script.
            name = line.split(",", 1)[0].strip()
            if name:
                families.add(name)
    return sorted(families, key=str.casefold)


def write_family(family: str) -> None:
    text = CONFIG.read_text(encoding="utf-8")
    replacement = f'font_family = "{family}"'
    pattern = re.compile(r"(?m)^font_family\s*=.*$")
    if pattern.search(text):
        text = pattern.sub(replacement, text, count=1)
    else:
        text, count = re.subn(
            r"(?m)^\[site\]\s*$",
            f"[site]\n{replacement}",
            text,
            count=1,
        )
        if count != 1:
            raise FontError(f"{CONFIG}: missing [site] table")

    temporary = CONFIG.with_name(CONFIG.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(CONFIG)


def set_family(family: str, rebuild: bool) -> int:
    family = validate_family(family)
    original = CONFIG.read_text(encoding="utf-8")
    write_family(family)

    if rebuild:
        result = subprocess.run(
            [sys.executable, str(ROOT / "build.py")],
            cwd=ROOT,
            check=False,
        )
        if result.returncode != 0:
            CONFIG.write_text(original, encoding="utf-8")
            print("build failed; blog.toml was restored", file=sys.stderr)
            return result.returncode

    print(f'font_family = "{family}"')
    if rebuild:
        print("rebuilt docs/")
    print("commit and push the change when it looks right")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="List or change the blog's first font family."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list", help="list installed font families")

    subparsers.add_parser("show", help="show the configured family")

    set_parser = subparsers.add_parser("set", help="set a family and rebuild")
    set_parser.add_argument("family", help="installed font family name")
    set_parser.add_argument(
        "--no-build",
        action="store_true",
        help="edit blog.toml without rebuilding docs/",
    )

    args = parser.parse_args(argv)

    try:
        if args.command == "list":
            families = installed_families()
            if not families:
                print("no font families found; is fontconfig installed?")
                return 1
            for family in families:
                print(family)
            return 0

        if args.command == "show":
            print(current_family())
            return 0

        if args.command == "set":
            return set_family(args.family, rebuild=not args.no_build)
    except FontError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    parser.error("unknown command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
