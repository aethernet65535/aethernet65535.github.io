#!/usr/bin/env python3
# Copyright (C) 2026 Liew Rui Yan
# SPDX-License-Identifier: GPL-2.0-only
"""Build the bundled Blog Mono subset from Maple Mono NF CN.

The full CJK font is much larger than this site needs.  This script collects
every character that can appear on the generated pages, asks pyftsubset for a
small font, and compresses it to WOFF2.  It does not modify the article
sources.

Maple Mono NF CN has the Reserved Font Name "Maple Mono".  A subset is a
modified version, so the generated font is renamed Blog Mono for the name
table and the CSS.  The glyph outlines are unchanged.

    ./tools/font_subset.py --source ~/MapleMono-NF-CN-Regular.ttf
    ./tools/font_subset.py --check

The first command needs fontTools' pyftsubset and woff2_compress.  It also
writes static/fonts/coverage.txt, which build.py checks so a new article cannot
silently fall back to another font.  The second command only reads the font.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = ROOT / "static" / "fonts"
DEFAULT_OUTPUT = FONT_DIR / "blog-mono.woff2"
COVERAGE = FONT_DIR / "coverage.txt"
ASCII = "".join(chr(code) for code in range(32, 127))
EXTRA = "\n\t"
# Maple Mono NF CN itself has no glyphs for these characters.  They stay in
# the article text and use the next font in the CSS fallback stack.
KNOWN_FALLBACK = {"\t", "\n", "≦", "≧", "､"}

# Name table entries that must not contain the reserved name.  The copyright
# notice (name ID 0) and the license fields stay untouched.
NEW_NAMES = {
    1: "Blog Mono",
    2: "Regular",
    3: "Blog Mono; 1.000; BlogMono-Regular",
    4: "Blog Mono Regular",
    6: "BlogMono-Regular",
    16: "Blog Mono",
    17: "Regular",
    21: "Blog Mono",
    22: "Regular",
}


def collect_characters() -> str:
    """Return every character used by the site's text sources."""
    characters = set(ASCII)
    characters.update(EXTRA)

    paths = [ROOT / "blog.toml"]
    paths.extend(sorted((ROOT / "src").glob("*.txt")))
    paths.extend(sorted((ROOT / "templates").glob("*.html")))
    for path in paths:
        characters.update(path.read_text(encoding="utf-8"))

    return "".join(sorted(characters))


def check_coverage(output: Path) -> int:
    from fontTools.ttLib import TTFont

    if not output.is_file():
        print(f"missing font: {output}", file=sys.stderr)
        return 1
    if shutil.which("woff2_decompress") is None:
        print("missing required command: woff2_decompress", file=sys.stderr)
        return 1
    required = set(collect_characters()) - KNOWN_FALLBACK
    with tempfile.TemporaryDirectory(prefix="maple-check-") as temporary:
        work = Path(temporary)
        compressed = work / "font.woff2"
        shutil.copyfile(output, compressed)
        subprocess.run(["woff2_decompress", str(compressed)], check=True)
        decompressed = work / "font.ttf"
        if not decompressed.is_file():
            print("woff2_decompress did not create a font", file=sys.stderr)
            return 1
        font = TTFont(decompressed, lazy=True)
        available = {chr(code) for code in (font.getBestCmap() or {})}
        font.close()
    missing = sorted(required - available)
    if missing:
        print(
            f"{output}: {len(missing)} required characters are missing: "
            + "".join(missing),
            file=sys.stderr,
        )
        return 1
    print(f"{output}: covers all {len(required)} required characters")
    return 0


def rename_subset(path: Path) -> None:
    """Replace the reserved family name in the subset's name table."""
    from fontTools.ttLib import TTFont

    font = TTFont(path)
    for record in font["name"].names:
        value = NEW_NAMES.get(record.nameID)
        if value is not None:
            record.string = value.encode(record.getEncoding())
    font.save(path)
    font.close()


def write_coverage(font_path: Path, coverage_path: Path) -> int:
    """Record the characters actually present in the generated font."""
    from fontTools.ttLib import TTFont

    font = TTFont(font_path, lazy=True)
    characters = sorted(
        chr(code) for code in (font.getBestCmap() or {}) if not chr(code).isspace()
    )
    font.close()
    coverage_path.write_text("".join(characters), encoding="utf-8")
    return len(characters)


def build_subset(source: Path, output: Path) -> int:
    if not source.is_file():
        print(f"missing source font: {source}", file=sys.stderr)
        return 1
    for command in ("pyftsubset", "woff2_compress"):
        if shutil.which(command) is None:
            print(f"missing required command: {command}", file=sys.stderr)
            return 1

    suffix = source.suffix.lower()
    if suffix not in (".otf", ".ttf"):
        print("source font must be an .otf or .ttf file", file=sys.stderr)
        return 1

    with tempfile.TemporaryDirectory(prefix="maple-subset-") as temporary:
        work = Path(temporary)
        text_file = work / "characters.txt"
        text_file.write_text(collect_characters(), encoding="utf-8")
        subset = work / f"subset{suffix}"
        command = [
            "pyftsubset",
            str(source),
            f"--text-file={text_file}",
            f"--output-file={subset}",
            "--layout-features=*",
            "--glyph-names",
            "--symbol-cmap",
            "--legacy-cmap",
            "--notdef-glyph",
            "--notdef-outline",
            "--recommended-glyphs",
            "--name-IDs=*",
            "--name-legacy",
            "--name-languages=*",
            "--no-hinting",
        ]
        subprocess.run(command, check=True)
        rename_subset(subset)
        covered = write_coverage(subset, COVERAGE)
        subprocess.run(["woff2_compress", str(subset)], check=True)
        compressed = subset.with_suffix(".woff2")
        if not compressed.is_file():
            print("woff2_compress did not create a font", file=sys.stderr)
            return 1
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(compressed, output)

    print(
        f"wrote {output} ({output.stat().st_size} bytes); "
        f"coverage has {covered} characters"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build or check the bundled Maple Mono NF CN subset."
    )
    parser.add_argument(
        "--source",
        type=Path,
        help="full MapleMono-NF-CN .otf or .ttf source file",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"output WOFF2 path (default: {DEFAULT_OUTPUT.relative_to(ROOT)})",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="check that the output font covers the current site text",
    )
    args = parser.parse_args(argv)

    if args.check:
        return check_coverage(args.output)
    if args.source is None:
        parser.error("--source is required unless --check is used")
    return build_subset(args.source, args.output)


if __name__ == "__main__":
    raise SystemExit(main())
