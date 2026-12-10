#!/usr/bin/env python3
"""Build a searchable catalog of a Calibre library from per-book metadata.opf files.

Deliberately reads the OPF sidecars rather than metadata.db. The OPF files are the
durable record; metadata.db is only an index over them. Delete the database and this
still produces an identical catalog.

Outputs into --out:
  index.html    self-contained searchable/sortable viewer (copied from assets/)
  books.js      window.BOOKS = [...]  - works from file:// and GitHub Pages
  books.csv     one row per book, opens in any spreadsheet
  books.sqlite  same data, for querying (local only - never publish this)

The local folder layout is written to SQLite only, never to books.csv or books.js,
so the published data cannot leak the user's filesystem structure.
"""

import argparse
import csv
import json
import re
import sqlite3
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

DC = "{http://purl.org/dc/elements/1.1/}"
OPF = "{http://www.idpf.org/2007/opf}"

BOOK_EXT = {
    ".epub", ".pdf", ".mobi", ".azw3", ".azw", ".fb2", ".djvu", ".cbz",
    ".cbr", ".txt", ".htmlz", ".lit", ".pdb", ".rtf", ".kepub",
}

COLUMNS = [
    "id", "title", "authors", "series", "series_index", "published",
    "publisher", "tags", "isbn", "language", "formats", "size_mb", "folder",
]

# Everything except the local folder layout - this is what gets published.
PUBLIC_COLUMNS = [c for c in COLUMNS if c != "folder"]


def text(el):
    return (el.text or "").strip() if el is not None else ""


def meta_map(root):
    """Calibre writes OPF2 <meta name= content=>; also accept OPF3 property=."""
    out = {}
    for m in root.iter():
        if m.tag.split("}")[-1] != "meta":
            continue
        key = m.get("name") or m.get("property")
        if not key:
            continue
        out[key] = (m.get("content") or (m.text or "")).strip()
    return out


def parse_opf(opf_path, lib):
    root = ET.parse(opf_path).getroot()
    metas = meta_map(root)

    # dc:* elements live inside <metadata>, so search descendants, not direct children
    title = text(root.find(f".//{DC}title"))

    creators = [text(c) for c in root.findall(f".//{DC}creator")]
    creators = [c for c in creators if c]

    first = root.find(f".//{DC}creator")
    author_sort = (first.get(f"{OPF}file-as") if first is not None else "") or (
        creators[0] if creators else ""
    )

    isbn = ""
    for ident in root.findall(f".//{DC}identifier"):
        scheme = (ident.get(f"{OPF}scheme") or "").lower()
        raw = text(ident)
        if scheme == "isbn" or raw.lower().startswith("urn:isbn:"):
            isbn = re.sub(r"^urn:isbn:", "", raw, flags=re.I)
            break

    tags = [text(s) for s in root.findall(f".//{DC}subject")]
    tags = [t for t in tags if t]

    book_dir = opf_path.parent
    formats, size = [], 0
    for f in book_dir.iterdir():
        if f.is_file() and f.suffix.lower() in BOOK_EXT:
            formats.append(f.suffix.lower().lstrip("."))
            size += f.stat().st_size

    m = re.search(r"\((\d+)\)\s*$", book_dir.name)

    return {
        "id": m.group(1) if m else "",
        "title": title,
        "authors": "; ".join(creators),
        "series": metas.get("calibre:series", ""),
        "series_index": metas.get("calibre:series_index", ""),
        "published": text(root.find(f".//{DC}date")) or metas.get("calibre:timestamp", ""),
        "publisher": text(root.find(f".//{DC}publisher")),
        "tags": "; ".join(tags),
        "isbn": isbn,
        "language": text(root.find(f".//{DC}language")),
        "formats": ",".join(sorted(formats)),
        "size_mb": round(size / 1048576, 2),
        "folder": str(book_dir.relative_to(lib)),
        "_sort": author_sort.lower() or title.lower(),
    }


def build(lib, out, keep_sqlite=True, password=None):
    if not lib.is_dir():
        sys.exit(f"library not found: {lib}")

    rows, skipped = [], []
    for opf in sorted(lib.glob("*/*/metadata.opf")):
        try:
            rows.append(parse_opf(opf, lib))
        except Exception as exc:  # a broken OPF must not stop the run
            skipped.append((str(opf.relative_to(lib)), str(exc)))

    rows.sort(key=lambda r: (r["_sort"], r["title"].lower()))
    out.mkdir(parents=True, exist_ok=True)

    csv_path = out / "books.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=PUBLIC_COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    # Single self-contained viewer: data is inlined so there is no separately
    # fetchable data file to bypass the password gate with.
    template = Path(__file__).resolve().parent.parent / "assets" / "viewer-template.html"
    viewer_path = None
    if template.is_file():
        data = json.dumps(
            [{c: r[c] for c in PUBLIC_COLUMNS} for r in rows],
            ensure_ascii=False, separators=(",", ":"),
        ).replace("</", "<\\/")
        pw = json.dumps(password) if password else "null"
        html = template.read_text(encoding="utf-8")
        html = html.replace("__DATA__", data).replace("__PASSWORD__", pw)
        viewer_path = out / "index.html"
        viewer_path.write_text(html, encoding="utf-8")

    db_path = None
    if keep_sqlite:
        db_path = out / "books.sqlite"
        db_path.unlink(missing_ok=True)
        con = sqlite3.connect(db_path)
        con.execute(
            "CREATE TABLE books (id TEXT, title TEXT, authors TEXT, series TEXT, "
            "series_index TEXT, published TEXT, publisher TEXT, tags TEXT, isbn TEXT, "
            "language TEXT, formats TEXT, size_mb REAL, folder TEXT)"
        )
        con.executemany(
            "INSERT INTO books VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [tuple(r[c] for c in COLUMNS) for r in rows],
        )
        con.execute("CREATE INDEX idx_author ON books(authors)")
        con.execute("CREATE INDEX idx_title ON books(title)")
        con.commit()
        con.close()

    total_mb = sum(r["size_mb"] for r in rows)
    print(f"books:   {len(rows)}")
    print(f"content: {total_mb / 1024:.2f} GB of book files (not included)")
    print(f"csv:     {csv_path} ({csv_path.stat().st_size / 1024:.0f} KB)")
    if viewer_path:
        print(f"viewer:  {viewer_path} ({viewer_path.stat().st_size / 1024:.0f} KB)"
              f"{'  [password protected]' if password else ''}")
    if db_path:
        print(f"sqlite:  {db_path} ({db_path.stat().st_size / 1024:.0f} KB)")
    if skipped:
        print(f"skipped: {len(skipped)} unreadable OPF(s)")
        for path, err in skipped[:5]:
            print(f"  {path}: {err}")
    return rows


def main():
    ap = argparse.ArgumentParser(description="Build a catalog of a Calibre library.")
    ap.add_argument("--library", type=Path,
                    default=Path.home() / "Calibre Library",
                    help="Calibre library root (default: ~/Calibre Library)")
    ap.add_argument("--out", type=Path, default=Path.cwd() / "catalog",
                    help="output directory (default: ./catalog)")
    ap.add_argument("--no-sqlite", action="store_true", help="skip books.sqlite")
    ap.add_argument("--password", default=None,
                    help="password for the HTML viewer gate (omit for no gate). "
                         "NOTE: client-side and cosmetic only, not real security.")
    args = ap.parse_args()
    build(args.library.expanduser(), args.out.expanduser(),
          keep_sqlite=not args.no_sqlite, password=args.password)


if __name__ == "__main__":
    main()
