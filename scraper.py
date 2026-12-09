"""Fetch Hacker News headlines or demo quotes and save them as JSON or CSV."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

try:
    from bs4 import BeautifulSoup  # type: ignore[import-not-found]
except ModuleNotFoundError as exc:
    raise SystemExit("Missing dependency 'beautifulsoup4'. Install it with: pip install beautifulsoup4") from exc

SOURCES = {
    "tech": "https://news.ycombinator.com/",
    "quotes": "https://quotes.toscrape.com/",
}
USER_AGENT = "headline-quote-scraper/1.0 (personal, respectful use)"


def fetch_records(source: str, limit: int, timeout: float = 15) -> list[dict[str, Any]]:
    """Fetch up to *limit* records from a supported source."""
    request = Request(SOURCES[source], headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:
        html = response.read().decode(response.headers.get_content_charset() or "utf-8")
    soup = BeautifulSoup(html, "html.parser")
    records: list[dict[str, Any]] = []

    if source == "tech":
        for item in soup.select(".athing"):
            title_link = item.select_one(".titleline > a")
            if not title_link:
                continue
            next_row = item.find_next_sibling("tr")
            subtext = next_row.select_one(".subtext") if next_row else None
            score = subtext.select_one(".score") if subtext else None
            records.append({
                "type": "headline",
                "title": title_link.get_text(" ", strip=True),
                "url": urljoin(SOURCES[source], title_link.get("href", "")),
                "by": (subtext.select_one(".hnuser").get_text(strip=True)
                       if subtext and subtext.select_one(".hnuser") else ""),
                "score": score.get_text(" ", strip=True) if score else "",
            })
            if len(records) >= limit:
                break
    else:
        for quote in soup.select(".quote"):
            body = quote.select_one(".text")
            author = quote.select_one(".author")
            tags = [tag.get_text(strip=True) for tag in quote.select(".tags .tag")]
            if body:
                records.append({
                    "type": "quote",
                    "text": body.get_text(" ", strip=True).strip("“”\""),
                    "author": author.get_text(strip=True) if author else "",
                    "tags": ", ".join(tags),
                })
            if len(records) >= limit:
                break

    return records


def save_records(records: list[dict[str, Any]], output: Path, fmt: str) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "json":
        output.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return
    columns = list(records[0]) if records else []
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        if columns:
            writer.writeheader()
            writer.writerows(records)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Scrape Hacker News headlines or sample quotes into a file."
    )
    parser.add_argument("--source", choices=SOURCES, default="tech", help="tech (Hacker News) or quotes (Quotes to Scrape demo)")
    parser.add_argument("--limit", type=int, default=20, help="maximum records to fetch (default: 20)")
    parser.add_argument("--format", choices=("json", "csv"), default="json", help="output format (default: json)")
    parser.add_argument("--output", type=Path, help="output path; defaults to data/<source>.<format>")
    parser.add_argument("--timeout", type=float, default=15, help="request timeout in seconds")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be at least 1")
    if args.timeout <= 0:
        parser.error("--timeout must be greater than 0")

    output = args.output or Path("data") / f"{args.source}.{args.format}"
    try:
        records = fetch_records(args.source, args.limit, args.timeout)
        if not records:
            print("No records were found; the page structure may have changed.", file=sys.stderr)
            return 1
        fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for record in records:
            record["fetched_at"] = fetched_at
        save_records(records, output, args.format)
    except (HTTPError, URLError) as exc:
        print(f"Could not fetch {SOURCES[args.source]}: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Could not write {output}: {exc}", file=sys.stderr)
        return 1

    print(f"Saved {len(records)} {args.source} records to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
