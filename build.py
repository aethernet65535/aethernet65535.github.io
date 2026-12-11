#!/usr/bin/env python3
# Copyright (C) 2026 Liew Rui Yan
# SPDX-License-Identifier: GPL-2.0-only
"""Build the static blog from plain-text sources.

Article bodies are deliberately not parsed as Markdown.  The generator only
escapes HTML metacharacters and places the text inside a <pre><code> block, so
the rendered article is the source file, byte for byte, apart from HTML
escaping and the final newline.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
import tomllib
import unicodedata
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from string import Template
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")

# The configured family is tried first; these are fallbacks for systems that do
# not have it installed.  The generic monospace family is appended separately.
FONT_FALLBACKS = (
    "Maple Mono",
    "Sarasa Mono SC",
    "Noto Sans Mono CJK SC",
    "Noto Sans Mono CJK",
    "Source Han Mono SC",
    "WenQuanYi Zen Hei Mono",
    "SFMono-Regular",
    "Cascadia Mono",
    "Liberation Mono",
    "Menlo",
    "Consolas",
)


class BuildError(Exception):
    """A problem with the source tree or configuration."""


@dataclass(frozen=True)
class Article:
    name: str
    title: str
    published: date
    updated: date
    tags: tuple[str, ...]
    text: str
    pinned: bool = False

    @property
    def url(self) -> str:
        return f"{self.name}.html"


@dataclass(frozen=True)
class Site:
    title: str
    heading: str
    tagline: str
    lang: str
    author: str
    content_license: str
    content_license_url: str
    code_license: str
    code_license_url: str
    font_family: str
    articles: tuple[Article, ...]

    def by_updated(self) -> tuple[Article, ...]:
        """Return articles newest-updated first, preserving config order on ties."""
        return tuple(
            sorted(self.articles, key=lambda article: article.updated, reverse=True)
        )

    def for_index(self) -> tuple[Article, ...]:
        """Return pinned articles first, then newest-updated first."""
        return tuple(
            sorted(
                self.articles,
                key=lambda article: (article.pinned, article.updated),
                reverse=True,
            )
        )


def _require_str(mapping: dict[str, object], key: str, where: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise BuildError(f"{where}: '{key}' must be a non-empty string")
    return value


def _parse_date(value: object, where: str) -> date:
    if not isinstance(value, str):
        raise BuildError(f"{where}: expected a quoted ISO date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise BuildError(f"{where}: expected YYYY-MM-DD, got {value!r}") from exc


def _parse_tags(entry: dict[str, object], where: str) -> tuple[str, ...]:
    raw = entry.get("tags", [])
    if not isinstance(raw, list):
        raise BuildError(f"{where}: 'tags' must be a list")

    tags: list[str] = []
    seen: set[str] = set()
    for value in raw:
        if not isinstance(value, str) or not value.strip():
            raise BuildError(f"{where}: every tag must be a non-empty string")
        tag = value.strip()
        key = tag.casefold()
        if key in seen:
            raise BuildError(f"{where}: duplicate tag {tag!r}")
        seen.add(key)
        tags.append(tag)
    return tuple(tags)


def _parse_font_family(site_data: dict[str, object]) -> str:
    value = site_data.get("font_family", "Noto Sans Mono CJK SC")
    if not isinstance(value, str):
        raise BuildError("[site]: 'font_family' must be a string")
    family = value.strip()
    if not family:
        raise BuildError("[site]: 'font_family' must not be empty")
    if len(family) > 100:
        raise BuildError("[site]: 'font_family' is too long")
    forbidden = set('"\\,;{}<>\n\r')
    if any(character in forbidden for character in family):
        raise BuildError(
            "[site]: 'font_family' must be one plain family name, without "
            "quotes, commas, braces, semicolons, or angle brackets"
        )
    return family


def font_stack(family: str) -> str:
    """Build a CSS font-family value with the configured family first."""
    names: list[str] = []
    seen: set[str] = set()
    for name in (family, *FONT_FALLBACKS):
        key = name.casefold()
        if key not in seen:
            seen.add(key)
            names.append(f'"{name}"')
    names.append("monospace")
    return ", ".join(names)


def load_site(config_path: Path) -> Site:
    try:
        with config_path.open("rb") as handle:
            data = tomllib.load(handle)
    except FileNotFoundError as exc:
        raise BuildError(f"missing configuration file: {config_path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise BuildError(f"{config_path}: {exc}") from exc

    site_data = data.get("site")
    if not isinstance(site_data, dict):
        raise BuildError(f"{config_path}: missing [site] table")

    title = _require_str(site_data, "title", "[site]")
    heading = (
        _require_str(site_data, "heading", "[site]")
        if "heading" in site_data
        else title
    )
    tagline = _require_str(site_data, "tagline", "[site]")
    lang = _require_str(site_data, "lang", "[site]")
    author = _require_str(site_data, "author", "[site]")
    content_license = _require_str(site_data, "content_license", "[site]")
    content_license_url = _require_str(site_data, "content_license_url", "[site]")
    code_license = _require_str(site_data, "code_license", "[site]")
    code_license_url = _require_str(site_data, "code_license_url", "[site]")
    font_family = _parse_font_family(site_data)

    raw_articles = data.get("articles", [])
    if not isinstance(raw_articles, list):
        raise BuildError(f"{config_path}: 'articles' must be an array of tables")

    articles: list[Article] = []
    seen_names: set[str] = set()
    for index, entry in enumerate(raw_articles, start=1):
        where = f"[[articles]] #{index}"
        if not isinstance(entry, dict):
            raise BuildError(f"{where}: expected a table")

        name = _require_str(entry, "name", where)
        if not NAME_RE.fullmatch(name):
            raise BuildError(
                f"{where}: 'name' must match {NAME_RE.pattern}, got {name!r}"
            )
        if name in seen_names:
            raise BuildError(f"{where}: duplicate article name {name!r}")
        seen_names.add(name)

        article_title = _require_str(entry, "title", where)
        published = _parse_date(entry.get("date"), f"{where}.date")
        updated = _parse_date(
            entry["updated"] if "updated" in entry else entry.get("date"),
            f"{where}.updated",
        )
        if updated < published:
            raise BuildError(f"{where}: 'updated' is older than 'date'")

        pinned = entry.get("pinned", False)
        if not isinstance(pinned, bool):
            raise BuildError(f"{where}: 'pinned' must be true or false")

        tags = _parse_tags(entry, where)
        source_path = config_path.parent / "src" / f"{name}.txt"
        try:
            text = source_path.read_text(encoding="utf-8")
        except FileNotFoundError as exc:
            raise BuildError(f"{where}: missing source file {source_path}") from exc
        except UnicodeDecodeError as exc:
            raise BuildError(f"{where}: {source_path} is not valid UTF-8") from exc
        if not text.strip():
            raise BuildError(f"{where}: source file {source_path} is empty")

        articles.append(
            Article(
                name=name,
                title=article_title,
                published=published,
                updated=updated,
                tags=tags,
                text=text,
                pinned=pinned,
            )
        )

    return Site(
        title=title,
        heading=heading,
        tagline=tagline,
        lang=lang,
        author=author,
        content_license=content_license,
        content_license_url=content_license_url,
        code_license=code_license,
        code_license_url=code_license_url,
        font_family=font_family,
        articles=tuple(articles),
    )


def render_template(name: str, **values: str) -> str:
    path = ROOT / "templates" / name
    try:
        template = Template(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise BuildError(f"missing template: {path}") from exc
    try:
        return template.substitute(**values)
    except KeyError as exc:
        raise BuildError(f"{path}: missing template value {exc.args[0]!r}") from exc


def tag_slug(tag: str) -> str:
    """Turn a tag into a stable, readable fragment identifier."""
    value = unicodedata.normalize("NFKC", tag).strip().casefold()
    value = re.sub(r"\s+", "-", value)
    value = re.sub(r"[^\w-]", "", value, flags=re.UNICODE)
    return value or "tag"


def tag_slugs(articles: tuple[Article, ...]) -> dict[str, str]:
    """Map case-folded tag names to unique fragment identifiers."""
    display: dict[str, str] = {}
    for article in articles:
        for tag in article.tags:
            display.setdefault(tag.casefold(), tag)

    slugs: dict[str, str] = {}
    used: set[str] = set()
    for key in sorted(display):
        base = tag_slug(display[key])
        slug = base
        suffix = 2
        while slug in used:
            slug = f"{base}-{suffix}"
            suffix += 1
        used.add(slug)
        slugs[key] = slug
    return slugs


def article_line(article: Article) -> str:
    suffix = (
        f"  {', '.join(html.escape(tag) for tag in article.tags)}"
        if article.tags
        else ""
    )
    marker = "[Pinned]  " if article.pinned else ""
    return (
        f"{article.updated.isoformat()}  {marker}"
        f'<a href="{html.escape(article.url, quote=True)}">'
        f"[{html.escape(article.title)}]</a>{suffix}"
    )


def render_page(site: Site, title: str, body: str) -> str:
    return render_template(
        "base.html",
        lang=html.escape(site.lang, quote=True),
        title=html.escape(title),
        body=body,
        author=html.escape(site.author),
        content_license=html.escape(site.content_license),
        content_license_url=html.escape(site.content_license_url, quote=True),
        code_license=html.escape(site.code_license),
        code_license_url=html.escape(site.code_license_url, quote=True),
    )


def render_index(site: Site) -> str:
    articles = site.for_index()
    listing = "\n".join(article_line(article) for article in articles)
    body = render_template(
        "index.html",
        heading=html.escape(site.heading),
        heading_underline="=" * max(1, len(site.heading)),
        tagline=html.escape(site.tagline),
        article_list=listing or "(No articles yet.)",
    )
    return render_page(site, site.title, body)


def render_article(site: Site, article: Article, slugs: dict[str, str]) -> str:
    content = html.escape(article.text)
    if not content.endswith("\n"):
        content += "\n"

    tag_html = (
        " ".join(
            f'<a href="tags.html#{quote(slugs[tag.casefold()], safe="")}">'
            f"{html.escape(tag)}</a>"
            for tag in article.tags
        )
        or "-"
    )

    body = render_template(
        "article.html",
        content=content,
        published=article.published.isoformat(),
        updated=article.updated.isoformat(),
        tags=tag_html,
    )
    return render_page(site, f"{article.title} - {site.title}", body)


def render_tags(site: Site, slugs: dict[str, str]) -> str:
    display: dict[str, str] = {}
    grouped: dict[str, list[Article]] = {}
    for article in site.by_updated():
        for tag in article.tags:
            key = tag.casefold()
            display.setdefault(key, tag)
            grouped.setdefault(key, []).append(article)

    blocks: list[str] = []
    for key in sorted(grouped, key=lambda item: display[item].casefold()):
        tag = display[key]
        count = len(grouped[key])
        lines = [
            (
                f'<a id="{html.escape(slugs[key], quote=True)}"></a>'
                f"{html.escape(tag)} ({count})"
            ),
            "-" * max(3, len(tag) + len(str(count)) + 4),
        ]
        for article in grouped[key]:
            lines.append(
                f"{article.updated.isoformat()}  "
                f'<a href="{html.escape(article.url, quote=True)}">'
                f"[{html.escape(article.title)}]</a>"
            )
        blocks.append("\n".join(lines))

    body = render_template(
        "tags.html",
        tag_sections="\n\n".join(blocks) or "(No tags yet.)",
    )
    return render_page(site, f"Tags - {site.title}", body)


def render_search(site: Site) -> str:
    body = render_template("search.html")
    return render_page(site, f"Search - {site.title}", body)


def render_font_css(site: Site) -> str:
    return (
        "/* SPDX-License-Identifier: GPL-2.0-only */\n"
        "/* Generated from [site].font_family in blog.toml. */\n"
        ":root {\n"
        f"  --font-family: {font_stack(site.font_family)};\n"
        "}\n"
    )


def render_search_index(site: Site) -> str:
    entries = [
        {
            "title": article.title,
            "url": article.url,
            "updated": article.updated.isoformat(),
            "tags": list(article.tags),
            "text": article.text,
        }
        for article in site.by_updated()
    ]
    payload = json.dumps(entries, ensure_ascii=False, separators=(",", ":"))
    # These two characters are legal in JSON but awkward inside a JS literal.
    payload = payload.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return (
        "// SPDX-License-Identifier: GPL-2.0-only\n"
        "// Generated search data. Article text is dedicated to CC0 1.0.\n"
        f"window.SEARCH_INDEX = {payload};\n"
    )


def build_site(output: Path) -> Site:
    site = load_site(ROOT / "blog.toml")
    slugs = tag_slugs(site.articles)

    if output == ROOT:
        raise BuildError("refusing to use the project root as the output directory")
    try:
        output.relative_to(ROOT)
    except ValueError as exc:
        raise BuildError(
            "output directory must be inside the project directory"
        ) from exc
    if output == ROOT / ".git" or ROOT / ".git" in output.parents:
        raise BuildError("refusing to write into the Git directory")
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    assets = output / "assets"
    assets.mkdir()

    for name in ("style.css", "search.js"):
        source = ROOT / "static" / name
        if not source.is_file():
            raise BuildError(f"missing static file: {source}")
        shutil.copy2(source, assets / name)

    (output / ".nojekyll").write_text("", encoding="utf-8")
    (output / "index.html").write_text(render_index(site), encoding="utf-8")
    for article in site.articles:
        (output / article.url).write_text(
            render_article(site, article, slugs), encoding="utf-8"
        )
    (output / "tags.html").write_text(render_tags(site, slugs), encoding="utf-8")
    (output / "search.html").write_text(render_search(site), encoding="utf-8")
    (assets / "font.css").write_text(render_font_css(site), encoding="utf-8")
    (assets / "search-index.js").write_text(render_search_index(site), encoding="utf-8")
    return site


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the static blog.")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="output directory (default: docs/)",
    )
    args = parser.parse_args(argv)
    output = (args.output or ROOT / "docs").resolve()

    try:
        site = build_site(output)
    except BuildError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"built {len(site.articles)} article(s) into {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
