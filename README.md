# Book Catalog

A browsable inventory of my ebook library: **657 books**, searchable and sortable.

**Live:** https://ssearles.github.io/book-catalog/

## What this is (and isn't)

Catalog data only — **no ebook files**. The books themselves stay on a local drive.

Each book in the library already carries its own metadata in a sidecar
`metadata.opf` file, plus the same metadata embedded inside the EPUB itself.
`metadata.db` is just an index over those files, so this catalog is **derived**:
it can be rebuilt from the book folders at any time, and nothing here is the sole
record of anything.

## Files

| File | Purpose |
|---|---|
| `index.html` | Self-contained viewer. Data inlined, password gated. |
| `scripts/build_catalog.py` | Generator. Reads `metadata.opf`, not `metadata.db`. |
| `scripts/book_gui.py` | PySide6 desktop viewer over `books.sqlite`. |
| `assets/viewer-template.html` | HTML template with `__DATA__` / `__PASSWORD__` slots. |

Not committed (regenerated locally): `books.csv`, `books.sqlite`.

## Regenerate and publish

```sh
scripts/build_catalog.py --library ~/"Calibre Library" --out . --password 1234
git add -A && git commit -m "catalog update" && git push
```

Desktop viewer:

```sh
scripts/book_gui.py --db books.sqlite --library ~/"Calibre Library"
```

## About the password

The gate is **cosmetic**: a `sessionStorage` check in JavaScript, which anyone can
read with view-source. It keeps casual visitors out and nothing more.

It works only because the data is inlined in `index.html` and `books.csv` is *not*
published — publishing the CSV would hand over the entire catalogue in one request.
If real privacy is ever needed, this repo has to become private and Pages has to go.

## Fields

`id, title, authors, series, series_index, published, publisher, tags, isbn,
language, formats, size_mb`

Coverage: 657/657 titles and authors, 460 ISBNs, 655 tagged, 21 in series.
Formats: 645 EPUB, 12 PDF, 1 TXT.
