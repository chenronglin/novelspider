# Novel Spider

This repository contains a simple but extensible crawler for
aggregating novel ranking lists and persisting them to a local
SQLite database.  It was written as the foundation for a future
skill that needs structured market data on English and Chinese novel
trends.  See the accompanying design notes for more context on
prioritising ranking sources.

## Features

* **Modular sources** – each ranking source is implemented as a
  function that returns a list of book records.  Register new
  functions in `spider.py` to extend the crawler.
* **SQLite persistence** – book metadata (title, author, category,
  tags, rating, etc.) is written to `novelspider.db`.  Duplicate
  entries are overwritten based on the combination of `source` and
  `title`, so repeated crawls update existing rows rather than
  creating duplicates.
* **Run logging** – every time the crawler executes, a log entry is
  recorded with the run identifier, timestamp, source id, number of
  books processed and error information.  This makes it easy to
  monitor crawl history and success rates.

## Current source implementation

The repository ships with one working source:

### Douban Top 250

Douban’s Top 250 book list is publicly available as a
[JavaScript file](https://houbb.github.io/extra/books-json.js) that
contains an array of objects.  Each object has fields like `title`,
`author`, `year`, `rating`, `publisher`, a short `desc` and a
cover image URL.  The crawler fetches this file, strips the
JavaScript syntax and decodes it as JSON.  The resulting records are
inserted into the database with `source='douban_top250'`.  This
source does not provide sales or reading volumes, nor reader
comments; those fields are stored as `NULL` in the database.  A
sample of the raw fields can be seen at the beginning of the
dataset【465730763169737†L0-L12】.

## Extending to other sources

The goal of this project is to build a comprehensive “market radar”
for novels.  According to research and industry discussions, the
following sources should be prioritised (roughly grouped by
importance):

| Tier | Platforms (examples) | Purpose |
|---|---|---|
| **P0 – critical** | Amazon (Best Sellers, Hot New Releases, Charts, KU), Apple Books charts, Kobo best‑sellers, Royal Road (Trending, Rising Stars) | Validate paid sales and reading volume, detect new
trends and cross‑platform success. |
| **P1 – strongly recommended** | Scribble Hub (series ranking by activity/favourites/readers), B&N NOOK top lists, Goodreads “Most Read” | Supplementary validation from community sites and other retailers. |
| **P2 – use selectively** | Inkitt (trending stories and trope tags), Webnovel rankings, Publishers Weekly/Circana | Niche or macro‑market signals such as romance tropes, high‑energy serials and mainstream print bestsellers. |

For each of the above sources you should implement a function that:

1. Accepts no arguments and returns a list of dictionaries where each
   dictionary represents a book.  At minimum the following keys
   should be included: `title`, `author`, `category` (genre), `tags`
   (list of short descriptors), `description` (synopsis), `cover`
   (URL), and any available sales/reading metrics or reader
   comments.  Additional fields can be stored in `extra_data` as a
   JSON‑serialisable structure.
2. Handles pagination and throttling.  Many platforms update hourly or
   daily; consult their public pages for guidance.  For example,
   Amazon’s “Hot New Releases” list reflects the last 7–30 days of
   activity and should be crawled at least once a day, whereas
   Publishers Weekly’s bestseller list only needs weekly updates.
3. Returns as much information as the platform exposes.  Not every
   site has all fields; if a field is missing, set it to `None` so
   the database can record the absence.

Once you have written a new source function, add it to the
`sources` mapping in `spider.py`.  The crawler will automatically run
it on the next execution and log the outcome.

## Setup & usage

1. Install dependencies (preferably into a virtual environment):

   ```sh
   pip install -r requirements.txt
   ```

2. Execute the crawler:

   ```sh
   python spider.py
   ```

   This will create or update `novelspider.db` in the working
   directory, fetch data from the configured sources and print a
   summary.  Logs are stored in the `logs` table.

3. Inspect the database using any SQLite client.  For example, to
   view the last 10 entries:

   ```sh
   sqlite3 novelspider.db "SELECT source, title, rating FROM books ORDER BY id DESC LIMIT 10;"
   ```

## Future work

* Add scrapers for the P0 sources (Amazon, Apple Books, Kobo, Royal
  Road) and schedule them according to the recommended frequency.  The
  [discussion referenced in the planning notes](粘贴的%20markdown%20(1)。md)
  emphasises that different platforms capture different signals:
  transaction, consumption, serial traction and social buzz.  A good
  radar combines multiple sources.
* Integrate proxies or headless browsers for sites that rely heavily
  on JavaScript or block simple HTTP requests.
* Implement incremental crawling to avoid reprocessing unchanged
  entries, and add support for archiving removed or down‑ranked
  titles.

## License

This project is provided as‑is, without any warranty.  It is intended
for educational and research purposes.