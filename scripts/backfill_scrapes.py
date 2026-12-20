#!/usr/bin/env python3
"""Scrape homepage plus about/services pages for domains missing a website scrape."""

from __future__ import annotations

import argparse
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ccs_lib import (  # noqa: E402
    BACKFILL_SCRAPES,
    MISSING_WORKLIST,
    append_jsonl,
    ensure_output_dir,
    load_jsonl,
    nonempty,
    normalize_domain,
    read_csv_rows,
)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
PAGE_KEYWORDS = (
    "about",
    "company",
    "who-we-are",
    "product",
    "service",
    "solution",
    "capabilit",
    "industr",
    "market",
)
SKIP_HINTS = (
    "blog",
    "news",
    "career",
    "job",
    "privacy",
    "login",
    "cart",
    "checkout",
    "terms",
    "cookie",
    ".pdf",
)
MAX_CHARS = 8000


class TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip = 0
        self.parts: list[str] = []
        self.links: list[tuple[str, str]] = []
        self._current_href = ""
        self._current_text: list[str] = []
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript", "svg"}:
            self._skip += 1
        if tag == "title":
            self._in_title = True
        if tag == "a":
            href = ""
            for key, value in attrs:
                if key == "href" and value:
                    href = value
            self._current_href = href
            self._current_text = []

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg"} and self._skip:
            self._skip -= 1
        if tag == "title":
            self._in_title = False
        if tag == "a" and self._current_href:
            text = " ".join(self._current_text).strip()
            self.links.append((self._current_href, text))
            self._current_href = ""
            self._current_text = []

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        text = re.sub(r"\s+", " ", data).strip()
        if not text:
            return
        if self._in_title and not self.title:
            self.title = text
        if self._current_href:
            self._current_text.append(text)
        self.parts.append(text)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Backfill missing website scrapes from the worklist.")
    parser.add_argument("--worklist", default=str(MISSING_WORKLIST))
    parser.add_argument("--limit", type=int, default=0, help="Max domains to scrape. 0 means no limit.")
    parser.add_argument("--dry-run", action="store_true", help="List domains that would be scraped.")
    parser.add_argument("--timeout", type=float, default=15.0)
    return parser.parse_args()


def already_done() -> set[str]:
    done = set()
    for row in load_jsonl(BACKFILL_SCRAPES):
        domain = normalize_domain(str(row.get("domain", "")))
        if domain and nonempty(row.get("website_scrape")):
            done.add(domain)
    return done


def fetch(url: str, timeout: float) -> tuple[str, str]:
    response = requests.get(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
        timeout=timeout,
        allow_redirects=True,
    )
    response.raise_for_status()
    content_type = response.headers.get("Content-Type", "")
    if "html" not in content_type.lower() and not response.text.lstrip().startswith("<"):
        return response.url, ""
    return response.url, response.text


def extract(html: str) -> TextExtractor:
    parser = TextExtractor()
    try:
        parser.feed(html)
    except Exception:
        pass
    return parser


def candidate_urls(domain: str) -> list[str]:
    return [
        f"https://{domain}",
        f"https://www.{domain}",
        f"http://{domain}",
        f"http://www.{domain}",
    ]


def same_host(url: str, host: str) -> bool:
    parsed = urlparse(url)
    other = (parsed.netloc or "").lower()
    if other.startswith("www."):
        other = other[4:]
    return other == host or other.endswith("." + host)


def pick_inner_links(base_url: str, host: str, links: list[tuple[str, str]]) -> list[str]:
    scored: list[tuple[int, str]] = []
    seen: set[str] = set()
    for href, text in links:
        absolute = urljoin(base_url, href)
        parsed = urlparse(absolute)
        if parsed.scheme not in {"http", "https"}:
            continue
        if not same_host(absolute, host):
            continue
        path = (parsed.path or "/").lower()
        label = f"{path} {text.lower()}"
        if any(hint in label for hint in SKIP_HINTS):
            continue
        hits = sum(1 for keyword in PAGE_KEYWORDS if keyword in label)
        if hits <= 0:
            continue
        clean = absolute.split("#")[0]
        if clean in seen or clean.rstrip("/") == base_url.rstrip("/"):
            continue
        seen.add(clean)
        scored.append((hits, clean))
    scored.sort(key=lambda item: (-item[0], len(item[1])))
    preferred = []
    for _, url in scored:
        if any(token in url.lower() for token in ("about", "service")):
            preferred.append(url)
    for _, url in scored:
        if url not in preferred:
            preferred.append(url)
    return preferred[:3]


def scrape_domain(domain: str, timeout: float) -> dict[str, str]:
    last_error = "no homepage response"
    homepage_html = ""
    final_url = ""
    for url in candidate_urls(domain):
        try:
            final_url, homepage_html = fetch(url, timeout)
            if homepage_html:
                break
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
    if not homepage_html:
        return {"domain": domain, "website_scrape": "", "status": "failed", "error": last_error}

    home = extract(homepage_html)
    host = normalize_domain(final_url) or domain
    pages = [f"## {home.title or domain} ({final_url})\n{' '.join(home.parts)}"]
    for inner in pick_inner_links(final_url, host, home.links):
        try:
            inner_url, inner_html = fetch(inner, timeout)
        except Exception:
            continue
        if not inner_html:
            continue
        parsed = extract(inner_html)
        pages.append(f"## {parsed.title or inner} ({inner_url})\n{' '.join(parsed.parts)}")

    text = "\n\n".join(pages)
    text = re.sub(r"[ \t]+", " ", text)
    text = text[:MAX_CHARS].strip()
    status = "ok" if len(text) >= 300 else ("thin" if text else "failed")
    return {"domain": domain, "website_scrape": text, "status": status, "source_url": final_url}


def main() -> int:
    args = parse_args()
    ensure_output_dir()
    worklist_path = Path(args.worklist)
    if not worklist_path.exists():
        print(f"Worklist not found: {worklist_path}. Run scripts/merge_contacts.py first.", file=sys.stderr)
        return 1
    _, rows = read_csv_rows(worklist_path)
    done = already_done()
    targets = []
    for row in rows:
        domain = normalize_domain(row.get("domain", ""))
        if not domain or domain in done:
            continue
        if row.get("missing_scrape", "").lower() != "yes":
            continue
        targets.append(domain)
    if args.limit and args.limit > 0:
        targets = targets[: args.limit]

    print(f"Domains needing a scrape: {len(targets)}")
    if args.dry_run:
        for domain in targets:
            print(f"DRY RUN scrape {domain}")
        print("Dry run only. No pages were fetched.")
        return 0

    ok = 0
    failed = 0
    for domain in targets:
        result = scrape_domain(domain, args.timeout)
        append_jsonl(BACKFILL_SCRAPES, result)
        if nonempty(result.get("website_scrape")):
            ok += 1
            print(f"scraped {domain} ({result.get('status')}, {len(result.get('website_scrape', ''))} chars)")
        else:
            failed += 1
            print(f"failed {domain}: {result.get('error', 'empty scrape')}")
    print(f"Wrote {BACKFILL_SCRAPES}")
    print(f"Scraped: {ok}")
    print(f"Failed: {failed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
