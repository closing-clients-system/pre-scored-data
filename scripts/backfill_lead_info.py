#!/usr/bin/env python3
"""Backfill missing lead_info with OpenRouter and deepseek/deepseek-v4-flash."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ccs_lib import (  # noqa: E402
    BACKFILL_LEAD_INFO,
    BACKFILL_SCRAPES,
    MISSING_WORKLIST,
    OUTPUT_DIR,
    append_jsonl,
    ensure_output_dir,
    load_backfill_map,
    load_companies,
    load_jsonl,
    load_packaged_scrapes,
    nonempty,
    normalize_domain,
    read_csv_rows,
    read_prompt,
)
from openrouter_client import CostTracker, chat_completion, get_model  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Backfill missing lead_info profiles.")
    parser.add_argument("--worklist", default=str(MISSING_WORKLIST))
    parser.add_argument("--limit", type=int, default=0, help="Max domains to process. Use 5 for the sample QA pass.")
    parser.add_argument("--dry-run", action="store_true", help="Show the domains that would be sent. No API calls.")
    return parser.parse_args()


def already_done() -> set[str]:
    done = set()
    for row in load_jsonl(BACKFILL_LEAD_INFO):
        domain = normalize_domain(str(row.get("domain", "")))
        if domain and nonempty(row.get("lead_info")):
            done.add(domain)
    return done


def company_payload(domain: str, company: dict[str, str], work_row: dict[str, str]) -> dict[str, str]:
    return {
        "domain": domain,
        "company_name": company.get("company_name") or work_row.get("company_name") or "",
        "website": company.get("website") or work_row.get("website") or "",
        "industry": company.get("industry", ""),
        "business_type": company.get("business_type", ""),
        "company_size": company.get("company_size", ""),
        "company_city": company.get("company_city", ""),
        "company_state": company.get("company_state", ""),
    }


def build_user_prompt(template: str, company: dict[str, str], scrape: str) -> str:
    filled = template.replace("{{ company_json }}", json.dumps(company, ensure_ascii=False, indent=2))
    filled = filled.replace("{{ website_scrape }}", scrape.strip() or "Not stated")
    return filled


def main() -> int:
    args = parse_args()
    ensure_output_dir()
    worklist_path = Path(args.worklist)
    if not worklist_path.exists():
        print(f"Worklist not found: {worklist_path}. Run scripts/merge_contacts.py first.", file=sys.stderr)
        return 1

    companies = load_companies()
    scrapes = load_packaged_scrapes()
    scrapes.update(load_backfill_map(BACKFILL_SCRAPES, "website_scrape"))
    done = already_done()
    _, rows = read_csv_rows(worklist_path)

    targets = []
    for row in rows:
        domain = normalize_domain(row.get("domain", ""))
        if not domain or domain in done:
            continue
        company = companies.get(domain, {})
        if nonempty(company.get("lead_info")):
            continue
        if row.get("missing_lead_info", "").lower() != "yes" and nonempty(company.get("lead_info")):
            continue
        if row.get("missing_lead_info", "").lower() == "yes" or not nonempty(company.get("lead_info")):
            targets.append(row)
    if args.limit and args.limit > 0:
        targets = targets[: args.limit]

    print(f"Model: {get_model()}")
    print(f"Domains needing lead_info: {len(targets)}")
    if args.dry_run:
        for row in targets:
            domain = normalize_domain(row.get("domain", ""))
            scrape_state = "scrape ready" if nonempty(scrapes.get(domain, "")) else "no scrape"
            print(f"DRY RUN lead_info {domain} ({scrape_state})")
        print("Dry run only. No OpenRouter calls were made.")
        return 0

    prompt = read_prompt("lead_info.md")
    tracker = CostTracker()
    written = 0
    failed = 0
    for row in targets:
        domain = normalize_domain(row.get("domain", ""))
        company = companies.get(domain, {})
        if nonempty(company.get("lead_info")):
            print(f"skip {domain}: lead_info already populated")
            continue
        payload = company_payload(domain, company, row)
        user_prompt = build_user_prompt(prompt, payload, scrapes.get(domain, ""))
        try:
            content, usage = chat_completion(
                [
                    {
                        "role": "system",
                        "content": "You write Closing Clients System lead_info profiles. Follow the user prompt exactly. Return labeled lines only.",
                    },
                    {"role": "user", "content": user_prompt},
                ],
                json_mode=False,
                max_tokens=1200,
            )
            tracker.add(usage)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"failed {domain}: {exc}")
            continue
        text = content.strip()
        if not text:
            failed += 1
            print(f"failed {domain}: empty model response")
            continue
        append_jsonl(
            BACKFILL_LEAD_INFO,
            {"domain": domain, "lead_info": text, "model": get_model()},
        )
        written += 1
        print(f"wrote lead_info for {domain} ({len(text)} chars)")

    cost_path = OUTPUT_DIR / "lead-info-cost.json"
    cost_path.write_text(json.dumps(tracker.summary(), indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {BACKFILL_LEAD_INFO}")
    print(f"Profiles written: {written}")
    print(f"Failed: {failed}")
    print(f"Cost: {json.dumps(tracker.summary())}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
