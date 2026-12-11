#!/usr/bin/env python3
# Copyright (C) 2026 Liew Rui Yan
# SPDX-License-Identifier: GPL-2.0-only
"""Generate a Conventional Commit message from the staged changes.

The script compares blog.toml in HEAD with the staged copy, lists added,
removed, pinned, unpinned, and edited article titles, and includes other
changed files.  Stage the changes first:

    git add -A
    ./tools/commit.py
    ./tools/commit.py --commit

By default it only prints the message.  With --commit it commits the staged
changes with a sign-off.  The subject can be overridden with --type, --scope,
and --subject while the generated body is kept.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TYPE_RE = re.compile(r"^[a-z][a-z0-9-]*$")
SCOPE_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class CommitError(Exception):
    """A problem with Git, the configuration, or the arguments."""


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    if check and result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        raise CommitError(detail or f"git {' '.join(args)} failed")
    return result


def config_at(revision: str) -> dict[str, object]:
    """Read blog.toml from HEAD, or from the index when revision is empty."""
    spec = f"{revision}:blog.toml" if revision else ":blog.toml"
    result = git("show", spec, check=False)
    if result.returncode != 0:
        return {}
    try:
        return tomllib.loads(result.stdout)
    except tomllib.TOMLDecodeError as exc:
        raise CommitError(f"{spec}: {exc}") from exc


def article_map(config: dict[str, object]) -> dict[str, dict[str, object]]:
    raw = config.get("articles", [])
    if not isinstance(raw, list):
        return {}
    articles: dict[str, dict[str, object]] = {}
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        if isinstance(name, str) and name:
            articles[name] = entry
    return articles


def one_line(value: object) -> str:
    text = " ".join(str(value).split())
    return text or "(untitled)"


def title_of(entry: dict[str, object], name: str) -> str:
    return one_line(entry.get("title", name))


def article_label(entry: dict[str, object], name: str) -> str:
    return f"- {title_of(entry, name)} ({name})"


def changed_paths() -> list[tuple[str, str]]:
    output = git("diff", "--cached", "--name-status", "--find-renames").stdout
    paths: list[tuple[str, str]] = []
    for line in output.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        status = parts[0]
        path = parts[-1]
        paths.append((status[0], path))
    return paths


def describe_changes(
    old: dict[str, dict[str, object]],
    new: dict[str, dict[str, object]],
    paths: list[tuple[str, str]],
) -> tuple[str, str, str, list[str]]:
    added = sorted(set(new) - set(old), key=str.casefold)
    removed = sorted(set(old) - set(new), key=str.casefold)
    common = sorted(set(old) & set(new), key=str.casefold)

    pinned = [
        name
        for name in common
        if not bool(old[name].get("pinned", False))
        and bool(new[name].get("pinned", False))
    ]
    unpinned = [
        name
        for name in common
        if bool(old[name].get("pinned", False))
        and not bool(new[name].get("pinned", False))
    ]
    updated = []
    for name in common:
        old_entry = old[name]
        new_entry = new[name]
        keys = ("title", "date", "updated", "tags")
        if any(old_entry.get(key) != new_entry.get(key) for key in keys):
            updated.append(name)

    actions: list[str] = []
    if added:
        actions.append("add")
    if removed:
        actions.append("remove")
    if pinned:
        actions.append("pin")
    if unpinned:
        actions.append("unpin")
    if updated:
        actions.append("update")

    if len(actions) == 1:
        action = actions[0]
    elif actions:
        action = "update"
    else:
        action = ""

    file_paths = [
        path
        for _, path in paths
        if not path.startswith(("blog.toml", "src/", "docs/"))
    ]

    if action:
        count = len(added) + len(removed) + len(pinned) + len(unpinned) + len(updated)
        noun = "article" if count == 1 and action != "update" else "articles"
        subject = f"{action} {noun}"
        commit_type = "chore" if action in ("remove", "unpin") else "feat"
        scope = "blog"
    elif file_paths:
        if all(path in ("README", "README.md", "README.txt") for path in file_paths):
            commit_type, scope, subject = "docs", "", "update README"
        elif all(path.startswith("tools/") for path in file_paths):
            commit_type, scope, subject = "feat", "tools", "update tooling"
        elif all(path.startswith(("templates/", "static/")) for path in file_paths):
            commit_type, scope, subject = "feat", "site", "update site"
        else:
            commit_type, scope, subject = "chore", "site", "update site"
    elif any(path.startswith("docs/") for _, path in paths):
        commit_type, scope, subject = "build", "site", "regenerate site"
    else:
        commit_type, scope, subject = "chore", "site", "update site"

    sections: list[str] = []
    if added:
        sections.append("Added:\n" + "\n".join(article_label(new[n], n) for n in added))
    if removed:
        sections.append(
            "Removed:\n" + "\n".join(article_label(old[n], n) for n in removed)
        )
    if pinned:
        sections.append("Pinned:\n" + "\n".join(article_label(new[n], n) for n in pinned))
    if unpinned:
        sections.append(
            "Unpinned:\n" + "\n".join(article_label(new[n], n) for n in unpinned)
        )
    if updated:
        sections.append(
            "Updated:\n" + "\n".join(article_label(new[n], n) for n in updated)
        )

    files = [f"- {status} {path}" for status, path in paths if path in file_paths]
    if files:
        sections.append("Files:\n" + "\n".join(files))
    elif not sections and any(path.startswith("docs/") for _, path in paths):
        sections.append("Regenerate the static site.")

    if not sections:
        sections.append("Update repository files.")

    return commit_type, scope, subject, sections


def make_message(
    commit_type: str,
    scope: str,
    subject: str,
    sections: list[str],
) -> str:
    header = commit_type
    if scope:
        header += f"({scope})"
    header += f": {subject}"
    return header + "\n\n" + "\n\n".join(sections) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate a Conventional Commit message from staged changes."
    )
    parser.add_argument(
        "--commit",
        action="store_true",
        help="commit the staged changes with the generated message",
    )
    parser.add_argument("--type", dest="commit_type", help="override the commit type")
    parser.add_argument("--scope", help="override the commit scope")
    parser.add_argument("--subject", help="override the commit subject")
    args = parser.parse_args(argv)

    try:
        paths = changed_paths()
        if not paths:
            raise CommitError("nothing is staged; run git add first")

        old = article_map(config_at("HEAD"))
        new = article_map(config_at(""))
        commit_type, scope, subject, sections = describe_changes(old, new, paths)

        if args.commit_type:
            if not TYPE_RE.fullmatch(args.commit_type):
                raise CommitError("--type must look like feat, fix, docs, or chore")
            commit_type = args.commit_type
        if args.scope is not None:
            if args.scope and not SCOPE_RE.fullmatch(args.scope):
                raise CommitError("--scope must be lowercase letters, digits, or dashes")
            scope = args.scope
        if args.subject:
            subject = one_line(args.subject)
        if not commit_type or not subject:
            raise CommitError("could not infer a commit type and subject; use overrides")

        message = make_message(commit_type, scope, subject, sections)
        print(message)

        if args.commit:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                prefix="commit-message-",
                suffix=".txt",
                delete=False,
            ) as handle:
                handle.write(message)
                message_path = Path(handle.name)
            try:
                result = subprocess.run(
                    ["git", "commit", "-s", "-F", str(message_path)],
                    cwd=ROOT,
                    check=False,
                )
            finally:
                message_path.unlink(missing_ok=True)
            if result.returncode != 0:
                return result.returncode
    except CommitError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
