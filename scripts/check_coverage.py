#!/usr/bin/env python3
"""Print coverage stats for a merged CSV or for the packaged company file."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ccs_lib import (  # noqa: E402
    COMPANIES_ALL,
    MERGED_CSV,
    VARIABLE_COLUMNS,
    filled_variable_count,
    load_packaged_scrapes,
    nonempty,
    normalize_domain,
    read_csv_rows,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Show how many rows have the 7 variables, lead_info, and website scrapes."
    )
    parser.add_argument(
        "path",
        nargs="?",
        help="CSV or CSV.GZ to inspect. Defaults to output/merged.csv if it exists, else data/companies-all.csv.gz.",
    )
    return parser.parse_args()


def resolve_path(explicit: str | None) -> Path:
    if explicit:
        path = Path(explicit)
        if not path.is_absolute():
            path = (Path.cwd() / path).resolve()
        return path
    if MERGED_CSV.exists():
        return MERGED_CSV
    return COMPANIES_ALL


def row_domain(row: dict[str, str]) -> str:
    for key in ("ccs_domain", "domain", "ccs_company_domain", "Company Domain"):
        domain = normalize_domain(row.get(key, ""))
        if domain:
            return domain
    return ""


def row_value(row: dict[str, str], column: str) -> str:
    if nonempty(row.get(column)):
        return row.get(column, "")
    return row.get(f"ccs_{column}", "")


def main() -> int:
    args = parse_args()
    path = resolve_path(args.path)
    if not path.exists():
        print(f"File not found: {path}", file=sys.stderr)
        return 1

    _, rows = read_csv_rows(path)
    packaged_scrapes = None
    if "website_scrape" not in (rows[0] if rows else {}) and path.resolve() == COMPANIES_ALL.resolve():
        packaged_scrapes = load_packaged_scrapes()

    unique_domains: set[str] = set()
    full_7 = 0
    partial = 0
    none = 0
    lead_info = 0
    scrapes = 0
    missing_scrape = 0
    missing_lead = 0
    missing_any_var = 0
    needs_backfill_domains: set[str] = set()

    for row in rows:
        domain = row_domain(row)
        if domain:
            unique_domains.add(domain)
        view = {column: row_value(row, column) for column in VARIABLE_COLUMNS}
        filled = filled_variable_count(view)
        if filled == 7:
            full_7 += 1
        elif filled == 0:
            none += 1
        else:
            partial += 1

        has_lead = nonempty(row_value(row, "lead_info"))
        if has_lead:
            lead_info += 1
        else:
            missing_lead += 1

        scrape_text = row.get("website_scrape", "")
        if not nonempty(scrape_text) and packaged_scrapes is not None and domain:
            scrape_text = packaged_scrapes.get(domain, "")
        has_scrape = nonempty(scrape_text)
        if has_scrape:
            scrapes += 1
        else:
            missing_scrape += 1

        if filled < 7:
            missing_any_var += 1
        if domain and (filled < 7 or not has_lead or not has_scrape):
            needs_backfill_domains.add(domain)

    print(f"Coverage for {path}")
    print(f"Rows: {len(rows)}")
    print(f"Unique domains: {len(unique_domains)}")
    print(f"Rows with all 7 variables: {full_7}")
    print(f"Rows with partial variables: {partial}")
    print(f"Rows with 0 variables: {none}")
    print(f"Rows with lead_info: {lead_info}")
    print(f"Rows missing lead_info: {missing_lead}")
    print(f"Rows with website scrapes: {scrapes}")
    print(f"Rows missing website scrapes: {missing_scrape}")
    print(f"Rows missing any of the 7 variables: {missing_any_var}")
    print(f"Unique domains that still need backfill: {len(needs_backfill_domains)}")
    print("Per-variable fill counts:")
    for column in VARIABLE_COLUMNS:
        filled = sum(1 for row in rows if nonempty(row_value(row, column)))
        print(f"  {column}: {filled}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
