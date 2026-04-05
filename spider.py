"""
Novel ranking crawler.

This script fetches ranking lists of novels from configured sources and
stores them in a SQLite database.  Each run records a log entry so you
can trace when data was collected and how many items were processed.

Currently implemented sources:

* Douban Top 250 – A publicly available list of books with metadata
  (title, author, year, rating, publisher, short description and cover).
  The dataset is hosted as a JavaScript file (`books-json.js`) and is
  parsed directly as JSON.  Each record is inserted into the
  ``books`` table with the source id set to ``douban_top250``.  See
  the dataset for sample fields【465730763169737†L0-L12】.

The crawler is designed to be extensible.  To add a new source you
can implement a function that returns a list of book dictionaries and
register it in the ``sources`` mapping near the bottom of this file.

Database schema
===============

Two tables are created on startup if they do not already exist:

``books``
  Holds information about individual titles.  Each record includes
  a ``source`` identifier, ``title``, ``author``, ``category``,
  ``tags`` (comma‑separated), ``year``, ``rating``, ``publisher``,
  ``description``, ``cover_url``, ``sales_data``, ``reading_data``,
  ``comments``, ``extra_data`` and ``fetched_at`` (ISO timestamp).
  The combination of ``source`` and ``title`` is unique; repeated
  crawling will overwrite previous entries.

``logs``
  Records each crawler run.  It stores a ``run_id`` (timestamp based),
  ``timestamp``, ``source`` id, total items processed, success and
  failure counts, an optional ``message`` if an error occurred and
  additional ``details`` as free text.

Usage
-----

Run the crawler from a terminal with:

```
python spider.py
```

It will create a ``novelspider.db`` database in the current directory,
fetch data from all configured sources and insert or update the
records accordingly.  See the ``requirements.txt`` file for
dependencies.

"""

import datetime
import json
import os
import re
import sqlite3
from typing import Any, Dict, Iterable, List, Optional

import requests


DB_PATH = os.environ.get("NOVELSPIDER_DB", "novelspider.db")


class Database:
    """Simple SQLite wrapper for books and logs.

    The database is created on first use.  All writes are committed
    immediately.  If you need batch performance you can wrap calls in
    transactions manually by using the underlying connection.
    """

    BOOKS_TABLE = """
    CREATE TABLE IF NOT EXISTS books (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        source       TEXT    NOT NULL,
        title        TEXT    NOT NULL,
        author       TEXT,
        category     TEXT,
        tags         TEXT,
        year         INTEGER,
        rating       REAL,
        publisher    TEXT,
        description  TEXT,
        cover_url    TEXT,
        sales_data   TEXT,
        reading_data TEXT,
        comments     TEXT,
        extra_data   TEXT,
        fetched_at   TEXT    NOT NULL,
        UNIQUE(source, title)
    );
    """

    LOGS_TABLE = """
    CREATE TABLE IF NOT EXISTS logs (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id      TEXT    NOT NULL,
        timestamp   TEXT    NOT NULL,
        source      TEXT    NOT NULL,
        total_books INTEGER NOT NULL,
        success     INTEGER NOT NULL,
        failure     INTEGER NOT NULL,
        message     TEXT,
        details     TEXT
    );
    """

    def __init__(self, path: str = DB_PATH) -> None:
        self.conn = sqlite3.connect(path)
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.create_tables()

    def create_tables(self) -> None:
        """Ensure that the tables exist."""
        self.conn.execute(self.BOOKS_TABLE)
        self.conn.execute(self.LOGS_TABLE)
        self.conn.commit()

    def upsert_book(self, book: Dict[str, Any]) -> None:
        """Insert or update a book record.

        Uses SQLite's ON CONFLICT clause on (source, title) to
        overwrite existing entries.  The ``book`` dict must contain
        all columns defined in the ``books`` table.
        """
        keys = (
            "source",
            "title",
            "author",
            "category",
            "tags",
            "year",
            "rating",
            "publisher",
            "description",
            "cover_url",
            "sales_data",
            "reading_data",
            "comments",
            "extra_data",
            "fetched_at",
        )
        values = [book.get(k) for k in keys]
        placeholders = ",".join(["?"] * len(keys))
        columns = ",".join(keys)
        update = ",".join([f"{k}=excluded.{k}" for k in keys])
        sql = (
            f"INSERT INTO books ({columns}) VALUES ({placeholders})"
            f" ON CONFLICT(source, title) DO UPDATE SET {update};"
        )
        self.conn.execute(sql, values)
        self.conn.commit()

    def insert_log(self, log: Dict[str, Any]) -> None:
        """Insert a run log entry."""
        keys = (
            "run_id",
            "timestamp",
            "source",
            "total_books",
            "success",
            "failure",
            "message",
            "details",
        )
        values = [log.get(k) for k in keys]
        placeholders = ",".join(["?"] * len(keys))
        columns = ",".join(keys)
        sql = f"INSERT INTO logs ({columns}) VALUES ({placeholders});"
        self.conn.execute(sql, values)
        self.conn.commit()


def fetch_douban_top250() -> List[Dict[str, Any]]:
    """Fetch and parse Douban Top 250 book data.

    The dataset is provided as a JavaScript file (`books-json.js`) that
    defines a constant named ``SAMPLE`` containing an array of book
    objects.  Each object includes keys such as ``title``, ``author``,
    ``year`` and ``rating``【465730763169737†L0-L12】.  This function downloads
    the file, strips the JavaScript syntax and deserialises the
    resulting JSON.

    Returns a list of dictionaries suitable for insertion into the
    database.
    """
    url = "https://houbb.github.io/extra/books-json.js"
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    text = resp.text
    # Remove the variable assignment prefix (e.g. 'const SAMPLE =')
    prefix_match = re.search(r"^\s*const\s+SAMPLE\s*=\s*", text)
    if prefix_match:
        text = text[prefix_match.end() :]
    # Remove trailing semicolon if present
    text = text.strip()
    if text.endswith(";"):
        text = text[:-1]
    # Try to load as JSON.  If parsing fails due to trailing commas,
    # remove any trailing comma before the closing bracket.
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        cleaned = re.sub(r",\s*}([\s\n]*])", r"}\1", text)
        data = json.loads(cleaned)
    books: List[Dict[str, Any]] = []
    now = datetime.datetime.utcnow().isoformat()
    for item in data:
        # Prepare tags as comma‑separated string; ensure lists are
        # converted to strings for SQLite.
        tags_list = item.get("tags") or []
        tags = ",".join(tags_list) if isinstance(tags_list, list) else str(tags_list)
        books.append(
            {
                "source": "douban_top250",
                "title": item.get("title"),
                "author": item.get("author"),
                "category": item.get("category") or None,
                "tags": tags or None,
                "year": item.get("year"),
                "rating": item.get("rating"),
                "publisher": item.get("publisher"),
                "description": item.get("desc"),
                "cover_url": item.get("cover"),
                # Sales and reading data are unavailable in this dataset
                "sales_data": None,
                "reading_data": None,
                "comments": None,
                "extra_data": None,
                "fetched_at": now,
            }
        )
    return books


def run() -> None:
    """Run the crawler for all configured sources."""
    db = Database(DB_PATH)
    # Register sources here.  Each value is a callable that returns
    # an iterable of book dictionaries.
    sources: Dict[str, Any] = {
        "douban_top250": fetch_douban_top250,
        # Add additional sources as needed.  See the README for
        # guidelines on prioritising sources.
    }
    run_id = datetime.datetime.utcnow().strftime("%Y%m%d%H%M%S")
    for source_name, fetch_func in sources.items():
        try:
            items = fetch_func()
            total = len(items)
            success = 0
            failure = 0
            for book in items:
                try:
                    db.upsert_book(book)
                    success += 1
                except Exception:
                    failure += 1
            log = {
                "run_id": run_id,
                "timestamp": datetime.datetime.utcnow().isoformat(),
                "source": source_name,
                "total_books": total,
                "success": success,
                "failure": failure,
                "message": None,
                "details": None,
            }
            db.insert_log(log)
            print(f"[{source_name}] processed {success}/{total} books; failures: {failure}.")
        except Exception as e:
            log = {
                "run_id": run_id,
                "timestamp": datetime.datetime.utcnow().isoformat(),
                "source": source_name,
                "total_books": 0,
                "success": 0,
                "failure": 0,
                "message": str(e),
                "details": None,
            }
            db.insert_log(log)
            print(f"Error processing source '{source_name}': {e}")


if __name__ == "__main__":
    run()