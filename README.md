# Closing Clients System pre-scored data

This repository is the plug-and-play contact prep kit for Closing Clients System (CCS). Pull decision-makers from AI Ark, merge them with the pre-scored company file, backfill only the missing fields, and hand a campaign-ready CSV to the copy workflow.

Every company in `data/` already passed the CCS company filter. Cut companies, lenders, and hard excludes are already removed.

## What's inside

| File | What it holds |
|---|---|
| `data/companies-7-variables.csv.gz` | **24,627** instant-ready companies with all 7 custom variables and `lead_info` where available |
| `data/companies-all.csv.gz` | **75,002** unique pre-scored companies |
| `data/STATS.json` | Exact coverage counts for the packaged files |
| `data/domains/domains-with-7-variables-part-01.txt` .. `part-05.txt` | 5,000-domain chunks (last chunk is shorter) for the instant-ready set |
| `data/domains/domains-all-part-01.txt` .. `part-16.txt` | 5,000-domain chunks (last chunk is shorter) for the full pool |
| `data/website-scrapes/website-scrapes-part-01.jsonl.gz` and `part-02.jsonl.gz` | **56,791** cleaned website scrapes |

Coverage from `data/STATS.json`:

- 75,002 unique companies
- 24,627 companies with all 7 custom variables
- 64,515 companies with 2 or more custom variables
- 56,791 companies with a website scrape
- 24,206 companies with `lead_info`
- 24,068 companies with all 7 variables and `lead_info`
- 23,790 companies with all 7 variables and a website scrape

The 7 custom variables are `custom_whattheywin`, `custom_whotheysellto`, `custom_trigger`, `custom_corework`, `custom_buyerplusneed`, `custom_qualifiedopp`, and `custom_howtheywin`.

Packaged `lead_info` uses the core profile sections: BUSINESS TYPE, WHAT THEY SELL, WHO BUYS IT, B2B VS CONSUMER, PRODUCTS/SERVICES LIST, and INDUSTRIES/MARKETS SERVED. Packaged scrapes are cleaned homepage text capped at 450 characters.

Use `data/companies-7-variables.csv.gz` when you want the instant-ready set. Use `data/companies-all.csv.gz` when you want the full pool. The merge script always joins against the full pool.

## Student workflow

1. Open one 5,000-domain chunk from `data/domains/`.
   - Instant-ready campaigns: start with `domains-with-7-variables-part-01.txt`.
   - Full-pool campaigns: start with `domains-all-part-01.txt`.
2. In AI Ark, paste that chunk into the Company Domain filter.
3. Filter to decision-maker titles such as owner, founder, CEO, president, and managing partner.
4. Export the contacts CSV into `input/`.
5. Paste this one-line prompt into your AI agent (Cursor, Claude Code, or Grok Bot):

```text
Read AGENTS.md and run the CCS workflow on the CSV in input/: merge, check coverage, backfill only missing scrapes / lead_info / variables, re-merge, and show me output/merged.csv.
```

6. The agent writes `output/merged.csv`. That file is ready for copy generation.

## How missing data is handled

After the merge, the agent checks coverage. If a matched domain is missing a scrape, `lead_info`, or any of the 7 variables, the agent backfills only those gaps:

1. `scripts/backfill_scrapes.py` fetches the homepage plus about/services pages.
2. `scripts/backfill_lead_info.py` builds a company profile with OpenRouter and `deepseek/deepseek-v4-flash`.
3. `scripts/backfill_variables.py` fills only empty `custom_*` fields and leaves populated values unchanged.
4. The agent re-runs the merge so the new values land on every contact at that domain.

Already-complete companies skip the model entirely.

## OpenRouter setup

All AI backfill steps use OpenRouter with DeepSeek.

1. Create an account at [https://openrouter.ai](https://openrouter.ai).
2. Open [https://openrouter.ai/settings/keys](https://openrouter.ai/settings/keys) and create a key. Set a credit limit on the key.
3. Copy `.env.example` to `.env` and set:

```bash
OPENROUTER_API_KEY=
OPENROUTER_MODEL=deepseek/deepseek-v4-flash
```

Paste the key after `OPENROUTER_API_KEY=`. Leave the model line unchanged.

4. Install the one Python dependency:

```bash
python3 -m pip install -r requirements.txt
```

5. Verify on a 5-row sample before any bulk run:

```bash
python3 scripts/backfill_lead_info.py --limit 5
python3 scripts/backfill_variables.py --limit 5
```

Read those 5 results before continuing.

Cost: the OpenRouter model record for `deepseek/deepseek-v4-flash` lists about $0.09 per million input tokens and $0.18 per million output tokens. A 5-row sample is a few cents or less. A few thousand missing profiles is usually a small dollar amount, but check the live price on the [model page](https://openrouter.ai/deepseek/deepseek-v4-flash) and read the cost summary the scripts print after each run. Never commit `.env` or paste the key into chat.

Endpoint used by the scripts: `https://openrouter.ai/api/v1/chat/completions`. Reasoning stays off. Variable calls request JSON.

## Manual commands

If you want to run the steps yourself:

```bash
python3 scripts/merge_contacts.py --input input/your-ai-ark-export.csv
python3 scripts/check_coverage.py output/merged.csv
python3 scripts/backfill_scrapes.py --limit 5
python3 scripts/backfill_lead_info.py --limit 5
python3 scripts/backfill_variables.py --limit 5
python3 scripts/merge_contacts.py --input input/your-ai-ark-export.csv
```

Use `--skip-mx` on the merge step only when live DNS lookups are unavailable. Use `--dry-run` on any backfill script to preview the work without fetching pages or calling the model.

Cleaning rules:

- Blank emails are dropped.
- Duplicate emails are dropped only inside the current CSV.
- True secure email gateways are dropped: Mimecast, Proofpoint, Barracuda, Cisco IronPort, Sophos, and similar.
- Google, Microsoft, and normal non-gateway business providers stay.
- Past campaigns are never used as a suppression list.

## Handoff

Copy `output/merged.csv` into `closing-clients-system/agency-top-of-funnel` for copy generation and draft sequencer upload. Keep the `custom_*` column names so the campaign copy can use `{{custom_whattheywin}}`, `{{custom_whotheysellto}}`, `{{custom_trigger}}`, `{{custom_corework}}`, `{{custom_buyerplusneed}}`, `{{custom_qualifiedopp}}`, and `{{custom_howtheywin}}`.

## Repository layout

```text
data/                 packaged companies, domain chunks, scrapes, and STATS.json
input/                drop the AI Ark CSV here
output/               merged contacts, worklist, and backfill checkpoints
prompts/              lead_info and 7-variable prompts
scripts/              merge, coverage, and backfill scripts
AGENTS.md             agent operating manual
CLAUDE.md             same manual for Claude Code
```
