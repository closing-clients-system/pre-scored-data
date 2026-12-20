# Closing Clients System agent manual

This file is the operating manual for the student's AI agent. `CLAUDE.md` is the same manual.

You are preparing a cold-email contact file for Closing Clients System (CCS). The companies in `data/` are already qualified. Do not rescore them, do not drop companies for fit, and do not compare this list with past campaigns.

## What to inspect first

1. List `input/*.csv`. Use the AI Ark export the student just saved.
2. Read the header row. The merge script looks for an email column such as `Email`, `Email Business`, or `Business Email`, plus a company domain or website column.
3. Confirm `data/companies-all.csv.gz`, `data/website-scrapes/`, and `prompts/` are present.
4. If any backfill step will call the model, confirm `OPENROUTER_API_KEY` is set in the environment or in `.env`. Never print the key.

## Setup

```bash
python3 -m pip install -r requirements.txt
cp .env.example .env
```

Put the student's OpenRouter key in `.env` as `OPENROUTER_API_KEY`. Leave `OPENROUTER_MODEL=deepseek/deepseek-v4-flash` unless the student asks to change it.

All model calls go to `https://openrouter.ai/api/v1/chat/completions` with reasoning off. Variable calls request JSON output.

## Exact command order

Run these from the repository root.

1. Merge and clean the uploaded contacts:

```bash
python3 scripts/merge_contacts.py --input input/YOUR_FILE.csv
```

Use `--skip-mx` only when the machine cannot do DNS lookups.

This step:
- drops blank emails
- drops duplicate emails inside this CSV only
- drops true secure email gateway rows (Mimecast, Proofpoint, Barracuda, Cisco IronPort, Sophos, and similar)
- keeps Google, Microsoft, and normal non-gateway business providers
- merges matched domains against `data/companies-all.csv.gz`
- attaches `website_scrape` when a packaged or backfilled scrape exists
- writes `output/merged.csv`, `output/missing-worklist.csv`, and `output/merge-summary.txt`

2. Check coverage:

```bash
python3 scripts/check_coverage.py output/merged.csv
```

3. If the worklist shows missing scrapes, backfill scrapes:

```bash
python3 scripts/backfill_scrapes.py --dry-run
python3 scripts/backfill_scrapes.py --limit 5
python3 scripts/backfill_scrapes.py
```

4. If the worklist shows missing `lead_info`, backfill profiles. Always sample first:

```bash
python3 scripts/backfill_lead_info.py --dry-run
python3 scripts/backfill_lead_info.py --limit 5
```

Inspect those 5 `lead_info` profiles in `output/backfilled-lead-info.jsonl`. They must be grounded in the company data, use the labeled sections from `prompts/lead_info.md`, and contain no invented names or numbers. Only after that sample looks right, run the rest:

```bash
python3 scripts/backfill_lead_info.py
```

5. If any of the 7 variables are missing, backfill only the empty fields. Always sample first:

```bash
python3 scripts/backfill_variables.py --dry-run
python3 scripts/backfill_variables.py --limit 5
```

Inspect those 5 results in `output/backfilled-variables.jsonl`. Read each new phrase back in its copy slot. Only after that sample looks right, run the rest:

```bash
python3 scripts/backfill_variables.py
```

6. Re-merge so the new scrapes, profiles, and variables land on the contact rows:

```bash
python3 scripts/merge_contacts.py --input input/YOUR_FILE.csv
python3 scripts/check_coverage.py output/merged.csv
```

7. Hand `output/merged.csv` to `closing-clients-system/agency-top-of-funnel` for copy generation and draft sequencer upload.

## Rules you must follow

- Never overwrite a variable or `lead_info` value that is already populated.
- Never dedupe against past campaigns or older lists. Only drop duplicate emails inside the current uploaded CSV.
- Never drop Google or Microsoft mailboxes just because they are not a secure email gateway.
- Never hardcode an API key.
- Never run a bulk OpenRouter job before the 5-row sample has been inspected.
- Resume is automatic: rerunning a backfill script skips domains already written to its checkpoint file in `output/`.
- If `output/missing-worklist.csv` is empty, skip the backfill scripts and go straight to the handoff.
- Unmatched domains stay in `output/merged.csv` with `ccs_matched=no`. Report them. Do not invent company variables for them.

## Cost check

Before a bulk run, estimate cost from the worklist size. `deepseek/deepseek-v4-flash` is a low-cost OpenRouter model. The backfill scripts print token counts and an estimated dollar amount after each run, and they write `output/lead-info-cost.json` or `output/variables-cost.json`. If the sample cost looks higher than expected, stop and tell the student before continuing.
