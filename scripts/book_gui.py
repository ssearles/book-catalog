#!/usr/bin/env python3
"""PySide6 desktop viewer for the book catalog.

Reads books.sqlite produced by build_catalog.py. Search, sortable columns, a details
pane with cover art, and buttons to open the book or its folder.

    build_catalog.py --out ~/book-catalog
    book_gui.py --db ~/book-catalog/books.sqlite --library ~/"Calibre Library"

Run with --selftest to check it loads without opening a window.
"""

import argparse
import sqlite3
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QFont
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLineEdit,
    QTableWidget, QTableWidgetItem, QTextEdit, QPushButton, QLabel, QComboBox,
    QSplitter, QHeaderView, QAbstractItemView, QMessageBox,
)

BOOK_EXT = {".epub", ".pdf", ".mobi", ".azw3", ".azw", ".fb2", ".djvu",
            ".cbz", ".cbr", ".txt", ".htmlz", ".lit", ".pdb", ".rtf", ".kepub"}

# (heading, sqlite column, numeric?)
COLUMNS = [
    ("Title", "title", False),
    ("Author", "authors", False),
    ("Series", "series", False),
    ("Year", "published", False),
    ("Publisher", "publisher", False),
    ("Tags", "tags", False),
    ("Format", "formats", False),
    ("MB", "size_mb", True),
]


class BookApp(QMainWindow):
    def __init__(self, db_path, library):
        super().__init__()
        self.library = Path(library).expanduser()
        self.rows = []
        self.setWindowTitle("Book Catalog")
        self.resize(1320, 780)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        # ---- search bar ----
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(
            "Search title, author, series, tag, publisher, ISBN…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.apply_filter)
        bar.addWidget(self.search, 1)

        self.field = QComboBox()
        self.field.addItems(["All fields", "Title", "Author", "Series", "Tag",
                             "Publisher", "ISBN"])
        self.field.currentIndexChanged.connect(self.apply_filter)
        bar.addWidget(self.field)

        self.status = QLabel("")
        bar.addWidget(self.status)
        root.addLayout(bar)

        split = QSplitter(Qt.Horizontal)

        # ---- table ----
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels([c[0] for c in COLUMNS])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSortingEnabled(True)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.itemSelectionChanged.connect(self.show_details)
        self.table.doubleClicked.connect(self.open_book)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        for i in range(1, len(COLUMNS)):
            hdr.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        # Qt defaults to descending on column 0; sort by Author ascending instead.
        hdr.setSortIndicator(1, Qt.AscendingOrder)
        split.addWidget(self.table)

        # ---- details ----
        side = QWidget()
        side_l = QVBoxLayout(side)
        self.cover = QLabel("no cover")
        self.cover.setAlignment(Qt.AlignCenter)
        self.cover.setMinimumHeight(280)
        self.cover.setStyleSheet("QLabel{border:1px solid palette(mid); border-radius:6px;}")
        side_l.addWidget(self.cover)

        self.details = QTextEdit()
        self.details.setReadOnly(True)
        side_l.addWidget(self.details, 1)

        btns = QHBoxLayout()
        self.btn_open = QPushButton("Open book")
        self.btn_open.clicked.connect(self.open_book)
        self.btn_open.setEnabled(False)
        self.btn_folder = QPushButton("Open folder")
        self.btn_folder.clicked.connect(self.open_folder)
        self.btn_folder.setEnabled(False)
        btns.addWidget(self.btn_open)
        btns.addWidget(self.btn_folder)
        side_l.addLayout(btns)

        split.addWidget(side)
        split.setSizes([900, 400])
        root.addWidget(split, 1)

        self.load(db_path)

    # ------------------------------------------------------------------
    def load(self, db_path):
        db_path = Path(db_path).expanduser()
        if not db_path.is_file():
            QMessageBox.critical(
                self, "No database",
                f"{db_path} not found.\n\nRun:\n  build_catalog.py --out {db_path.parent}")
            sys.exit(1)

        con = sqlite3.connect(db_path)
        con.row_factory = sqlite3.Row
        cols = [c[1] for c in COLUMNS if c[1] != "published"]
        rows = con.execute(
            "SELECT id, title, authors, series, published, publisher, tags, isbn, "
            "language, formats, size_mb, folder FROM books").fetchall()
        con.close()

        self.rows = [dict(r) for r in rows]
        self.rows.sort(key=lambda r: ((r["authors"] or r["title"] or "").lower(),
                                      (r["title"] or "").lower()))
        self.apply_filter()

    def apply_filter(self):
        q = self.search.text().strip().lower()
        idx = self.field.currentIndex()

        def match(r):
            if not q:
                return True
            if idx == 0:
                return any((r.get(k) or "").lower().find(q) >= 0 for k in
                           ("title", "authors", "series", "tags", "publisher", "isbn"))
            key = {1: "title", 2: "authors", 3: "series", 4: "tags",
                   5: "publisher", 6: "isbn"}[idx]
            return (r.get(key) or "").lower().find(q) >= 0

        shown = [r for r in self.rows if match(r)]

        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(shown))
        for i, r in enumerate(shown):
            for j, (label, key, numeric) in enumerate(COLUMNS):
                if key == "published":
                    val = (r["published"] or "")[:4]
                elif numeric:
                    val = float(r["size_mb"] or 0)
                else:
                    val = r.get(key) or ""
                item = QTableWidgetItem()
                item.setData(Qt.DisplayRole, val)
                item.setData(Qt.UserRole, i)
                self.table.setItem(i, j, item)
        self.table.setSortingEnabled(True)

        total = len(self.rows)
        self.status.setText(f"{len(shown)} of {total}" if len(shown) != total
                            else f"{total} books")
        self.shown = shown

    # ------------------------------------------------------------------
    def current_row(self):
        sel = self.table.selectionModel().selectedRows()
        if not sel:
            return None
        item = self.table.item(sel[0].row(), 0)
        if item is None:
            return None
        i = item.data(Qt.UserRole)
        if i is None or i >= len(self.shown):
            return None
        return self.shown[i]

    def book_dir(self, r):
        return self.library / r["folder"] if self.library else None

    def book_file(self, r):
        d = self.book_dir(r)
        if not d or not d.is_dir():
            return None
        files = [f for f in d.iterdir() if f.suffix.lower() in BOOK_EXT]
        files.sort()
        return files[0] if files else None

    def show_details(self, *_):
        r = self.current_row()
        if not r:
            return
        self.btn_open.setEnabled(self.book_file(r) is not None)
        self.btn_folder.setEnabled(self.book_dir(r) is not None and self.book_dir(r).is_dir())

        title = r["title"] or "(untitled)"
        parts = [f"<h2 style='margin:0 0 4px'>{_esc(title)}</h2>"]
        if r["authors"]:
            parts.append(f"<p style='margin:0 0 10px'><i>{_esc(r['authors'])}</i></p>")

        def line(k, v):
            if v:
                parts.append(f"<tr><td style='color:gray;padding-right:10px'>{k}</td>"
                             f"<td>{_esc(str(v))}</td></tr>")

        parts.append("<table cellspacing='0' cellpadding='2'>")
        line("Series", f"{r['series']} #{r['series_index']}".strip() if r["series"] else "")
        line("Year", (r["published"] or "")[:4])
        line("Publisher", r["publisher"])
        line("Tags", (r["tags"] or "").replace(";", " · "))
        line("ISBN", r["isbn"])
        line("Language", r["language"])
        line("Format", r["formats"])
        line("Size", f"{r['size_mb']} MB")
        parts.append("</table>")

        path = self.book_dir(r)
        if path:
            parts.append(f"<p style='color:gray;font-size:11px;margin-top:10px'>"
                         f"{_esc(str(path))}</p>")
        self.details.setHtml("".join(parts))
        self._show_cover(path)

    def _show_cover(self, folder):
        if not folder:
            self.cover.setPixmap(QPixmap())
            self.cover.setText("no cover")
            return
        for name in ("cover.jpg", "cover.jpeg", "cover.png"):
            p = folder / name
            if p.is_file():
                pm = QPixmap(str(p))
                if not pm.isNull():
                    self.cover.setPixmap(pm.scaled(
                        self.cover.width(), 320, Qt.KeepAspectRatio,
                        Qt.SmoothTransformation))
                    return
        self.cover.setPixmap(QPixmap())
        self.cover.setText("no cover")

    def open_book(self, *_):
        r = self.current_row()
        if r:
            f = self.book_file(r)
            if f:
                subprocess.Popen(["xdg-open", str(f)])

    def open_folder(self, *_):
        r = self.current_row()
        if r:
            d = self.book_dir(r)
            if d and d.is_dir():
                subprocess.Popen(["xdg-open", str(d)])


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def main():
    ap = argparse.ArgumentParser(description="Desktop viewer for the book catalog.")
    ap.add_argument("--db", default=str(Path.home() / "book-catalog" / "books.sqlite"))
    ap.add_argument("--library", default=str(Path.home() / "Calibre Library"))
    ap.add_argument("--selftest", action="store_true",
                    help="load data and exit without showing a window")
    args = ap.parse_args()

    app = QApplication(sys.argv)
    win = BookApp(args.db, args.library)

    if args.selftest:
        print(f"loaded {len(win.rows)} books; table rows: {win.table.rowCount()}")
        if win.rows:
            win.table.selectRow(0)
            r = win.current_row()
            print(f"first: {r['title']} — {r['authors']}")
        return 0

    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
