#!/usr/bin/env python3
"""Clean an AI Ark contacts CSV and merge it with pre-scored CCS company data."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ccs_lib import (  # noqa: E402
    BACKFILL_LEAD_INFO,
    BACKFILL_SCRAPES,
    COMPANY_COLUMNS,
    MERGED_CSV,
    MISSING_WORKLIST,
    OUTPUT_DIR,
    VARIABLE_COLUMNS,
    discover_input_csv,
    email_domain,
    ensure_output_dir,
    filled_variable_count,
    find_column,
    load_backfill_map,
    load_companies,
    load_packaged_scrapes,
    load_variable_backfill,
    lookup_mx_hosts,
    missing_variables,
    mx_hosts_are_seg,
    nonempty,
    normalize_domain,
    normalize_email,
    provider_is_seg,
    read_csv_rows,
    write_csv,
    DOMAIN_COLUMN_ALIASES,
    EMAIL_COLUMN_ALIASES,
    FREE_EMAIL_DOMAINS,
    PROVIDER_COLUMN_ALIASES,
    WEBSITE_COLUMN_ALIASES,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Clean an AI Ark export and merge it with data/companies-all.csv.gz."
    )
    parser.add_argument("--input", help="Path to the AI Ark contacts CSV. Defaults to the only CSV in input/.")
    parser.add_argument(
        "--skip-mx",
        action="store_true",
        help="Skip live MX lookups. Provider-column SEG drops still run.",
    )
    parser.add_argument(
        "--no-scrapes",
        action="store_true",
        help="Do not attach website_scrape text to the merged file.",
    )
    parser.add_argument(
        "--output",
        default=str(MERGED_CSV),
        help="Merged CSV path. Default: output/merged.csv",
    )
    return parser.parse_args()


def contact_domain(row: dict[str, str], domain_col: str | None, website_col: str | None, email: str) -> str:
    if domain_col:
        domain = normalize_domain(row.get(domain_col, ""))
        if domain:
            return domain
    if website_col:
        domain = normalize_domain(row.get(website_col, ""))
        if domain:
            return domain
    fallback = email_domain(email)
    if fallback and fallback not in FREE_EMAIL_DOMAINS:
        return fallback
    return ""


def overlay_company(
    company: dict[str, str] | None,
    domain: str,
    scrapes: dict[str, str],
    lead_backfill: dict[str, str],
    variable_backfill: dict[str, dict[str, str]],
    attach_scrapes: bool,
) -> dict[str, str]:
    merged = {column: "" for column in COMPANY_COLUMNS}
    if company:
        for column in COMPANY_COLUMNS:
            merged[column] = company.get(column, "") or ""
    merged["domain"] = domain or merged.get("domain", "")

    if not nonempty(merged.get("lead_info")) and domain in lead_backfill:
        merged["lead_info"] = lead_backfill[domain]

    extras = variable_backfill.get(domain, {})
    for column in VARIABLE_COLUMNS:
        if not nonempty(merged.get(column)) and nonempty(extras.get(column)):
            merged[column] = extras[column]

    scrape = ""
    if attach_scrapes and domain:
        scrape = scrapes.get(domain, "")
    merged["website_scrape"] = scrape
    return merged


def main() -> int:
    args = parse_args()
    ensure_output_dir()
    input_path = discover_input_csv(args.input)
    fieldnames, rows = read_csv_rows(input_path)
    if not fieldnames:
        print(f"No columns found in {input_path}", file=sys.stderr)
        return 1

    email_col = find_column(fieldnames, EMAIL_COLUMN_ALIASES)
    if not email_col:
        print(
            "Could not find an email column. Expected a header such as Email, Email Business, or Business Email.",
            file=sys.stderr,
        )
        return 1
    domain_col = find_column(fieldnames, DOMAIN_COLUMN_ALIASES)
    website_col = find_column(fieldnames, WEBSITE_COLUMN_ALIASES)
    provider_col = find_column(fieldnames, PROVIDER_COLUMN_ALIASES)

    companies = load_companies()
    scrapes = {} if args.no_scrapes else load_packaged_scrapes()
    if not args.no_scrapes:
        scrapes.update(load_backfill_map(BACKFILL_SCRAPES, "website_scrape"))
    lead_backfill = load_backfill_map(BACKFILL_LEAD_INFO, "lead_info")
    variable_backfill = load_variable_backfill()

    stats = {
        "input_rows": len(rows),
        "blank_email_dropped": 0,
        "duplicate_email_dropped": 0,
        "seg_dropped": 0,
        "kept": 0,
        "matched": 0,
        "unmatched": 0,
        "mx_lookups": 0,
        "mx_lookup_failed": 0,
    }

    seen_emails: set[str] = set()
    mx_cache: dict[str, list[str] | None] = {}
    kept_rows: list[dict[str, str]] = []

    for row in rows:
        email = normalize_email(row.get(email_col, ""))
        if not email or "@" not in email:
            stats["blank_email_dropped"] += 1
            continue
        if email in seen_emails:
            stats["duplicate_email_dropped"] += 1
            continue
        seen_emails.add(email)

        provider = row.get(provider_col, "") if provider_col else ""
        if provider_is_seg(provider):
            stats["seg_dropped"] += 1
            continue

        mail_domain = email_domain(email)
        if not args.skip_mx and mail_domain:
            if mail_domain not in mx_cache:
                stats["mx_lookups"] += 1
                hosts = lookup_mx_hosts(mail_domain)
                mx_cache[mail_domain] = hosts
                if not hosts:
                    stats["mx_lookup_failed"] += 1
            hosts = mx_cache[mail_domain] or []
            if hosts and mx_hosts_are_seg(hosts):
                stats["seg_dropped"] += 1
                continue

        domain = contact_domain(row, domain_col, website_col, email)
        company = companies.get(domain)
        enriched = overlay_company(
            company,
            domain,
            scrapes,
            lead_backfill,
            variable_backfill,
            attach_scrapes=not args.no_scrapes,
        )
        out = dict(row)
        out[email_col] = email
        out["ccs_domain"] = domain
        out["ccs_matched"] = "yes" if company else "no"
        for column in COMPANY_COLUMNS:
            key = column if column not in out else f"ccs_{column}"
            if column == "domain":
                key = "ccs_company_domain"
            out[key] = enriched.get(column, "")
        if not args.no_scrapes:
            out["website_scrape"] = enriched.get("website_scrape", "")
        kept_rows.append(out)
        stats["kept"] += 1
        if company:
            stats["matched"] += 1
        else:
            stats["unmatched"] += 1

    output_fields = list(fieldnames)
    if email_col in output_fields:
        pass
    extra_fields = ["ccs_domain", "ccs_matched"]
    for column in COMPANY_COLUMNS:
        key = column if column not in fieldnames else f"ccs_{column}"
        if column == "domain":
            key = "ccs_company_domain"
        extra_fields.append(key)
    if not args.no_scrapes:
        extra_fields.append("website_scrape")
    for key in extra_fields:
        if key not in output_fields:
            output_fields.append(key)

    output_path = Path(args.output)
    if not output_path.is_absolute():
        output_path = (Path.cwd() / output_path).resolve()
    write_csv(output_path, output_fields, kept_rows)

    worklist = []
    seen_domains: set[str] = set()
    for row in kept_rows:
        if row.get("ccs_matched") != "yes":
            continue
        domain = row.get("ccs_domain", "")
        if not domain or domain in seen_domains:
            continue
        seen_domains.add(domain)
        company_view = {
            "lead_info": row.get("lead_info") or row.get("ccs_lead_info") or "",
            "website_scrape": row.get("website_scrape", ""),
        }
        for column in VARIABLE_COLUMNS:
            company_view[column] = row.get(column) or row.get(f"ccs_{column}") or ""
        missing_vars = missing_variables(company_view)
        missing_scrape = (not args.no_scrapes) and not nonempty(company_view["website_scrape"])
        missing_lead = not nonempty(company_view["lead_info"])
        if missing_scrape or missing_lead or missing_vars:
            worklist.append(
                {
                    "domain": domain,
                    "company_name": row.get("company_name")
                    or row.get("ccs_company_name")
                    or row.get("Company Name")
                    or "",
                    "website": row.get("website") or row.get("ccs_website") or "",
                    "missing_scrape": "yes" if missing_scrape else "no",
                    "missing_lead_info": "yes" if missing_lead else "no",
                    "missing_variables": "yes" if missing_vars else "no",
                    "missing_variable_names": "|".join(missing_vars),
                    "filled_variable_count": str(filled_variable_count(company_view)),
                }
            )

    write_csv(
        MISSING_WORKLIST,
        [
            "domain",
            "company_name",
            "website",
            "missing_scrape",
            "missing_lead_info",
            "missing_variables",
            "missing_variable_names",
            "filled_variable_count",
        ],
        worklist,
    )

    summary_lines = [
        "CCS merge summary",
        f"Input file: {input_path}",
        f"Input rows: {stats['input_rows']}",
        f"Blank emails dropped: {stats['blank_email_dropped']}",
        f"Duplicate emails dropped within this CSV: {stats['duplicate_email_dropped']}",
        f"Secure email gateway rows dropped: {stats['seg_dropped']}",
        f"Rows kept: {stats['kept']}",
        f"Matched to pre-scored companies: {stats['matched']}",
        f"Unmatched domains: {stats['unmatched']}",
        f"MX lookups: {stats['mx_lookups']}",
        f"MX lookups with no answer: {stats['mx_lookup_failed']}",
        f"Matched domains needing backfill: {len(worklist)}",
        f"Merged file: {output_path}",
        f"Worklist: {MISSING_WORKLIST}",
        "Past campaigns were not used for deduping.",
    ]
    summary_path = OUTPUT_DIR / "merge-summary.txt"
    summary_path.write_text("\n".join(summary_lines) + "\n", encoding="utf-8")
    print("\n".join(summary_lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
