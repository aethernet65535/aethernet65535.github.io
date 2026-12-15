BLOG
====

A small static blog built from plain-text sources.  The generator uses only
the Python standard library; the published pages have no third-party
JavaScript or CSS.  The bundled font is under the SIL Open Font License.


REQUIREMENTS
------------

  Python 3.11 or newer (the generator uses tomllib from the standard library).

Rebuilding the bundled font subset also needs pyftsubset from fontTools and
woff2_compress.  Normal site builds do not need either tool.


BUILD
-----

  python3 build.py

The site is written to docs/.  That directory is committed because GitHub
Pages serves it directly.


PREVIEW
-------

  python3 -m http.server --directory docs 8000

Then open http://localhost:8000/


PUBLISH
-------

  ./push.py

Builds docs/, stages all changes, writes a Conventional Commit message with
tools/commit.py, signs it off, and pushes the current branch.  If the build
fails, nothing is staged or pushed.  Inspect what would happen without
committing:

  ./push.py --dry-run

If a new article needs characters outside the bundled font, save the full
Maple Mono NF CN font once:

  ./tools/font.py set "Blog Mono" --source /path/to/MapleMono-NF-CN-Regular.ttf

The path is stored in .font-source at the repository root, which Git ignores.
After that, ./push.py rebuilds the subset automatically whenever the coverage
check fails, and only stops if the saved path no longer exists.

Override the generated header when needed:

  ./push.py --type feat --scope site --subject "add footer"

The script stages everything in the worktree, including untracked files.
Review --dry-run first if there may be unrelated changes.


FEEDS
-----

The build writes two RSS feeds into docs/:

  feed.xml       full-text feed for all articles
  lwn-free.xml   LWN free articles, titles and links only

Feed links use [site].url in blog.toml as their public base URL.  Set it to
the site's absolute URL, without a trailing slash.

The LWN feed source is feeds/lwn_free.xml.  The build copies it to
docs/lwn-free.xml and fails if the source file is missing.  The file is
updated by .github/workflows/lwn-feed.yml every day at 02:16 UTC+8.  That
workflow runs the current lwn-rss repository in --once mode, rebuilds the
site, and commits only when the feed content changes.  It can also be started
manually from the Actions tab.

After changing the LWN feed source by hand, run python3 build.py to copy it
into docs/.


ADD AN ARTICLE
--------------

1. Put the article text in src/<name>.txt.  The file is plain text.  The
   generator joins hard-wrapped prose lines, adds spacing between Chinese and
   Latin text, and keeps the line structure of fenced and indented code.  It
   does not parse Markdown, create links, or modify the source file.

2. Add an entry to blog.toml:

     [[articles]]
     name = "example"
     title = "Example"
     date = "2026-12-11"
     updated = "2026-12-12"   # optional; defaults to date
     tags = ["example", "notes"]
     pinned = true             # optional; defaults to false

   name must match [a-z0-9][a-z0-9-]* and must have a matching file in src/.
   Dates use ISO 8601.  Articles are sorted by updated, newest first; equal
   dates keep their order in blog.toml.

3. Run python3 build.py and commit the regenerated docs/ directory, or run
   ./push.py to build, commit, and push in one step.


FORMATTING
----------

Formatting happens at build time.  src/*.txt is never modified.

  - Blank lines separate paragraphs.
  - Consecutive prose lines are joined; the browser wraps the paragraph.
  - A line followed by a line of === or --- is a heading.  Both lines keep
    their current style.
  - Lines inside a ''' block keep their line breaks exactly; the ''' lines
    are displayed as part of the text.
  - List items, blockquotes, and four-space-indented code keep their lines.
  - Chinese and Latin letters or digits get a space between them.  Punctuation
    is left alone, so "中文, English" stays as written.
  - A line that starts with [1], [2], and so on is kept on its own line.


PINNED ARTICLES
---------------

Add

  pinned = true

to an article entry to keep it at the top of the index.  Pinned articles are
ordered by updated date among themselves.  The rest of the index follows by
updated date.  Tag and search pages keep their normal date ordering.

Remove the line, or set it to false, to unpin the article.


FONTS
-----

The site ships a subset of Maple Mono NF CN under the SIL Open Font License
1.1.  The subset and its license are in static/fonts/.  build.py copies them
to docs/assets/fonts/ and writes an @font-face rule into font.css.

Maple Mono NF CN has the OFL Reserved Font Name "Maple Mono".  Because a
subset is a modified version, the font metadata and CSS family are renamed
Blog Mono.  The glyph outlines are unchanged.

The family is configured in blog.toml:

  font_family = "Blog Mono"

The subset covers the characters currently used by src/*.txt,
templates/*.html, and blog.toml.  It also writes static/fonts/coverage.txt.
build.py checks new article text against that file and stops with an error
instead of silently falling back to another font.  Maple Mono NF CN itself has
no glyphs for the characters ≦, ≧, and ､; those three are deliberately left
to the next fallback.  After changing article text, just run ./push.py: it
rebuilds the subset from the path saved in .font-source whenever coverage
fails.  To do the same manually:

  ./tools/font_subset.py --source /path/to/MapleMono-NF-CN-Regular.ttf

Then run python3 build.py and commit the changed
static/fonts/blog-mono.woff2 and static/fonts/coverage.txt.  Check coverage
without rebuilding:

  ./tools/font_subset.py --check

The font is OFL-1.1, not GPL or CC0; static/fonts/OFL.txt has the full text.
The @font-face rule is generated only when font_family is exactly
"Blog Mono".  Changing the family with tools/font.py still works, but another
family will not use the bundled file.

List installed candidates:

  ./tools/font.py list

Change the family and rebuild in one step.  Setting Blog Mono requires the
source path once; it is saved for future automatic rebuilds:

  ./tools/font.py set "Blog Mono" --source /path/to/MapleMono-NF-CN-Regular.ttf
  ./tools/font.py set "Sarasa Gothic Mono"

Another family clears the saved source path.  The path lives in .font-source,
which Git ignores, so a clone can build the bundled font without needing the
20 MB original.

GitHub Pages only serves static files, so a permanent font change still has
to be rebuilt and pushed.  The script edits blog.toml and runs build.py for
you.  The generated docs/assets/font.css contains the configured family,
a fallback stack, and the generic monospace family.  Edit the fallback list
in build.py if you need a different set of fallbacks.

Only one family name goes in blog.toml.  Quotes, commas, braces, semicolons,
and angle brackets are rejected so the value cannot break the generated CSS.


COMMIT MESSAGES
---------------

The repository uses Conventional Commits.  Stage the changes first, then run:

  git add -A
  ./tools/commit.py

The helper compares blog.toml in HEAD with the staged copy, lists added,
removed, pinned, unpinned, and updated article titles, and includes other
changed files.  It prints a Conventional Commit message.  To commit the
staged changes with a sign-off:

  ./tools/commit.py --commit

Override the generated header when the default is not specific enough:

  ./tools/commit.py --type feat --scope site --subject "add font picker"

The generated body is kept when an override is used.


LAYOUT
------

  build.py             generator
  push.py              build, commit, and push in one step
  blog.toml            site settings and article metadata
  src/                 article sources, one .txt file per article
  templates/           HTML templates
  static/              stylesheet, search code, and bundled fonts
  static/fonts/        Blog Mono subset, coverage list, and OFL license
  tools/font.py        list or change the configured font
  tools/font_subset.py rebuild or check the bundled font subset
  tools/commit.py      generate a Conventional Commit message
  feeds/               committed LWN feed source
  .github/workflows/   scheduled feed update
  docs/                generated site (committed)

The generated site contains index.html, one page per article, tags.html,
search.html, feed.xml, lwn-free.xml, and assets/ with the stylesheet, font
settings, search code, and generated search index.  The search runs entirely
in the browser.


LICENSE
-------

The generator and front-end code (build.py, templates/, static/, and tools/)
are licensed under the GNU General Public License, version 2 only
(GPL-2.0-only).  The full text is in LICENSE.

Article text (src/*.txt), the article text rendered into the generated pages,
and this README are dedicated to the public domain under CC0 1.0.  The full
text is in LICENSE-content.

The bundled Blog Mono font is a modified subset of Maple Mono NF CN and is a
separate work under the SIL Open Font License 1.1; static/fonts/OFL.txt has
the full text.  It is not covered by the GPL or CC0 dedications above.
Copyright (c) 2022, subframe7536 (https://github.com/subframe7536).

Third-party quotations, links, names, and trademarks remain with their
respective owners.  The CC0 dedication covers only text written by the
author.
