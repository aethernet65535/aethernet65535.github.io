# aethernet65535.github.io

A small static blog built from plain-text sources. The generator uses only the
Python standard library; the published pages have no third-party runtime
dependencies.

## Requirements

- Python 3.11 or newer (`tomllib` is part of the standard library).

## Build

```sh
python3 build.py
```

The site is written to `docs/`. The directory is committed because GitHub Pages
serves it directly.

## Preview

```sh
python3 -m http.server --directory docs 8000
```

Then open <http://localhost:8000/>.

## Add an article

1. Put the article text in `src/<name>.txt`. The file is rendered verbatim:
   there is no Markdown parser, no automatic linking, and no rewriting. Only
   HTML metacharacters are escaped.
2. Add an entry to `blog.toml`:

```toml
[[articles]]
name = "example"
title = "Example"
date = "2026-12-11"
updated = "2026-12-12"   # optional; defaults to date
tags = ["example", "notes"]
```

3. Run `python3 build.py` and commit the regenerated `docs/` directory.

`name` must match `[a-z0-9][a-z0-9-]*` and must have a matching file in `src/`.
Dates use ISO 8601. Articles are sorted by `updated`, newest first; equal dates
keep their order in `blog.toml`.

## Layout

```text
build.py             generator
blog.toml            site settings and article metadata
src/                 article sources, one .txt file per article
templates/           HTML templates
static/              stylesheet and search code
docs/                generated site (committed)
```

The generated site contains `index.html`, one page per article, `tags.html`,
`search.html`, and `assets/` with the stylesheet, search code, and generated
search index. The search runs entirely in the browser.

## License

- The generator and front-end code (`build.py`, `templates/`, and `static/`)
  are licensed under the GNU General Public License, version 2 only
  (`GPL-2.0-only`). The full text is in `LICENSE`.
- Article text (`src/*.txt`) and the article text rendered into the generated
  pages are dedicated to the public domain under CC0 1.0. The full text is in
  `LICENSE-content`.
- Third-party quotations, links, names, and trademarks remain with their
  respective owners. The CC0 dedication covers only text written by the author.
