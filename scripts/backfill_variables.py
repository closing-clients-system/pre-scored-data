#!/usr/bin/env python3
"""Fill only missing custom_* variables. Never overwrite a populated value."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ccs_lib import (  # noqa: E402
    BACKFILL_LEAD_INFO,
    BACKFILL_SCRAPES,
    BACKFILL_VARIABLES,
    MISSING_WORKLIST,
    OUTPUT_DIR,
    VARIABLE_COLUMNS,
    VARIABLE_JSON_KEYS,
    append_jsonl,
    ensure_output_dir,
    extract_json_object,
    first_present,
    load_backfill_map,
    load_companies,
    load_jsonl,
    load_packaged_scrapes,
    load_variable_backfill,
    missing_variables,
    nonempty,
    normalize_domain,
    read_csv_rows,
    read_prompt,
)
from openrouter_client import CostTracker, chat_completion, get_model  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Backfill only empty custom_* variables for domains on the worklist."
    )
    parser.add_argument("--worklist", default=str(MISSING_WORKLIST))
    parser.add_argument("--limit", type=int, default=0, help="Max domains to process. Use 5 for the sample QA pass.")
    parser.add_argument("--dry-run", action="store_true", help="Show the domains and missing fields. No API calls.")
    return parser.parse_args()


def current_company_view(
    domain: str,
    companies: dict[str, dict[str, str]],
    lead_backfill: dict[str, str],
    variable_backfill: dict[str, dict[str, str]],
    scrapes: dict[str, str],
) -> dict[str, str]:
    company = dict(companies.get(domain, {}))
    company["domain"] = domain
    if not nonempty(company.get("lead_info")) and domain in lead_backfill:
        company["lead_info"] = lead_backfill[domain]
    extras = variable_backfill.get(domain, {})
    for column in VARIABLE_COLUMNS:
        if not nonempty(company.get(column)) and nonempty(extras.get(column)):
            company[column] = extras[column]
    company["website_scrape"] = scrapes.get(domain, "")
    return company


def keep_block(company: dict[str, str]) -> str:
    lines = []
    for column in VARIABLE_COLUMNS:
        if nonempty(company.get(column)):
            lines.append(f"{column}: {company[column].strip()}")
    return "\n".join(lines) if lines else "None. All 7 variables are empty."


def build_user_prompt(template: str, company: dict[str, str]) -> str:
    filled = template.replace("{{ keep_these_exactly }}", keep_block(company))
    filled = filled.replace("{{ company_name }}", company.get("company_name", ""))
    filled = filled.replace("{{ domain }}", company.get("domain", ""))
    filled = filled.replace("{{ lead_info }}", company.get("lead_info", "") or "Not stated")
    filled = filled.replace("{{ website_scrape }}", company.get("website_scrape", "") or "Not stated")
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
    lead_backfill = load_backfill_map(BACKFILL_LEAD_INFO, "lead_info")
    variable_backfill = load_variable_backfill()
    _, rows = read_csv_rows(worklist_path)

    targets = []
    for row in rows:
        domain = normalize_domain(row.get("domain", ""))
        if not domain:
            continue
        view = current_company_view(domain, companies, lead_backfill, variable_backfill, scrapes)
        missing = missing_variables(view)
        if missing:
            targets.append((domain, missing, view))
    if args.limit and args.limit > 0:
        targets = targets[: args.limit]

    print(f"Model: {get_model()}")
    print(f"Domains missing one or more variables: {len(targets)}")
    if args.dry_run:
        for domain, missing, _view in targets:
            print(f"DRY RUN variables {domain}: fill {', '.join(missing)}")
        print("Dry run only. No OpenRouter calls were made.")
        return 0

    prompt = read_prompt("variables.md")
    tracker = CostTracker()
    written = 0
    failed = 0
    for domain, missing, view in targets:
        user_prompt = build_user_prompt(prompt, view)
        try:
            content, usage = chat_completion(
                [
                    {
                        "role": "system",
                        "content": "You write Closing Clients System custom variables. Return JSON only. Never change a keep-these value.",
                    },
                    {"role": "user", "content": user_prompt},
                ],
                json_mode=True,
                max_tokens=700,
            )
            tracker.add(usage)
            payload = extract_json_object(content)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"failed {domain}: {exc}")
            continue

        record = {"domain": domain, "model": get_model()}
        filled_now = []
        for column in missing:
            value = first_present(payload, VARIABLE_JSON_KEYS[column])
            if nonempty(value) and not nonempty(view.get(column)):
                record[column] = value
                filled_now.append(column)
        if not filled_now:
            failed += 1
            print(f"failed {domain}: model returned no usable values for {', '.join(missing)}")
            continue
        append_jsonl(BACKFILL_VARIABLES, record)
        written += 1
        print(f"filled {domain}: {', '.join(filled_now)}")

    cost_path = OUTPUT_DIR / "variables-cost.json"
    cost_path.write_text(json.dumps(tracker.summary(), indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {BACKFILL_VARIABLES}")
    print(f"Domains updated: {written}")
    print(f"Failed: {failed}")
    print("Already-populated variables were left unchanged.")
    print(f"Cost: {json.dumps(tracker.summary())}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
