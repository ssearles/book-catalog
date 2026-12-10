# Book Catalog

A browsable inventory of my ebook library: **459 books**, searchable and sortable.

**Live:** https://ssearles.github.io/book-catalog/

## What this is (and isn't)

This repository contains **catalog data only** — no ebook files. The books themselves
live on a local drive with the laptop.

Each book in the library already carries its own metadata in a sidecar `metadata.opf`
file, plus the same metadata embedded inside the EPUB itself. `metadata.db` is just an
index over those files. So this catalog is **derived**: it can be rebuilt from the book
folders at any time, and nothing here is the sole record of anything.

## Files

| File | Purpose |
|---|---|
| `index.html` | Self-contained viewer. No dependencies, no CDN. |
| `books.js` | The catalog data as `window.BOOKS`. Works from `file://` and Pages. |
| `books.csv` | Same data as CSV — opens in any spreadsheet. |
| `calibre-catalog` | Generator. Reads `metadata.opf` files, not `metadata.db`. |

`books.sqlite` is generated locally and deliberately **not** committed — it is a binary
file that would bloat history and is reproducible in a second.

## Regenerating

```sh
~/.local/bin/calibre-catalog     # writes books.csv, books.js, books.sqlite
cd ~/book-catalog && git add -A && git commit -m "catalog update" && git push
```

The generator:
- reads every `Author/Title (id)/metadata.opf` under `~/Calibre Library`
- pulls title, author, series, tags, ISBN, language, publisher, date
- derives formats and file sizes from the files actually present
- writes the local folder layout to SQLite only — it is **not** published

## Fields

`id, title, authors, series, series_index, published, publisher, tags, isbn, language,
formats, size_mb`

Coverage: 459/459 titles and authors, 403 ISBNs, 457 tagged, 12 in series.
