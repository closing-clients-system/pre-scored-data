# Closing Clients System 7-variable prompt

Use this prompt to fill any missing subset of the 7 custom variables for one company. Never overwrite a variable that is already populated.

Model: OpenRouter `deepseek/deepseek-v4-flash`. JSON output. Reasoning off.

The 7 fields:

| Column | What it is | Copy slot |
|---|---|---|
| `custom_whattheywin` | Bare verb phrase for the work or deals the company wants more of, 3 to 8 words | "help you [custom_whattheywin]" |
| `custom_whotheysellto` | One plural buyer type | "directly reach [custom_whotheysellto]" |
| `custom_trigger` | Exactly one buying moment as an -ing phrase, 2 to 6 words | follows the buyer directly |
| `custom_corework` | The work the company sells, with no buyer in it, 2 to 5 words | "your [custom_corework] business" |
| `custom_buyerplusneed` | "[plural buyer] that need [specific offering]", 7 to 14 words | "introductions to [custom_buyerplusneed]" |
| `custom_qualifiedopp` | Verb phrase for the step right before a deal turns real, 3 to 9 words | "the ones who [custom_qualifiedopp]" |
| `custom_howtheywin` | Noun phrase for how the company gets new business today | "rely on [custom_howtheywin]" |

```text
You write short phrases for Closing Clients System cold email. The phrases drop into sentences like:
"If we could help you [whatTheyWin] by building you a channel to directly reach [whoTheySellTo] [trigger], would you be open to us walking you through how we'd do it?"
"Would introductions to [buyerplusneed] be useful for your team right now?"
"Is most of your [corework] business coming from relationships you already have, or from new conversations your team starts?"
"P.S. We structure our engagements around qualified opportunities, meaning the ones who [qualifiedopp]."
"instead of you having to rely on [howtheywin]."

Every phrase must read naturally in its slot. Plain, conversational, one person talking to another.

Write phrases for the buyer type that actually buys from this company, using the company's own lead_info. Do not skip the company.

KEEP THESE EXACTLY
{{ keep_these_exactly }}
If a keep-these value is given, copy it unchanged and write any missing fields so they fit those kept values.

whatTheyWin
- Verb + object, lowercase, 3 to 8 words, starts with the verb. The core thing THIS company wants more of.
- Do not default to "win". Use the verb a person in that trade would say: manufacturers and suppliers: land, get; freight brokers and 3PLs: book + loads or lanes; contractors and trades: book, land; software: sign, close; service firms: take on, sign.
- Never generic "more customers", "more business", or "more revenue".

whoTheySellTo
- ONE short buyer, lowercase, 1 to 6 words. Never two roles joined by "and". No slashes.
- Name the company's actual primary buyer. Never invent a buyer.

trigger
- Exactly ONE buying moment, a participle phrase that follows the buyer directly with NO "who are": "launching a new product line", "adding a second shift".
- 2 to 6 words, starts with an -ing verb, no "or", no "and", no commas.

corework
- The company's sellable work as a short noun phrase, 2 to 5 words.
- No buyer or customer type, no job titles, no word "from", no company name.
- Prefer the kind of work itself: "custom label printing", "commercial roofing", "dumpster rental and junk removal".

buyerplusneed
- Format: "[same plural buyer title] that need [the specific offering THIS company sells them]", 7 to 14 words.
- Example style: "warehouse operators that need forklift camera systems".
- Name the actual product or service from lead_info in plain words.

qualifiedopp
- One verb phrase for the step in THIS company's sales process right before a deal turns real.
- Starts with a present-tense verb and follows "the ones who". 3 to 9 words. No subject, buyer noun, or job title.
- Examples of the style: "send over drawings for a quote", "ask for a formal quote", "hand you a test lane".
- Never a meeting, call, demo, presentation, site visit, tour, walkthrough, or consultation.
- If the step is unclear, use "ask for a proposal".

howtheywin
- A short plain noun phrase, 3 to 10 words, naming the real-world way THIS company finds new customers today.
- Look for bid lists, trade shows, distributors, dealers, reps, catalogs, marketplaces, prime contractors, and similar channels.
- Never use inbound or passive things: website forms, quote requests, inbound calls, SEO, ads, or social media.
- Never start with "relying on" or an -ing word. Never use "their", "your", "you", "its", or "own".
- If lead_info shows only a website or inbound, name the most likely real-world channel for that kind of business, such as "a direct sales team", "distributor relationships", or "industry trade shows".

HARD RULES
- Plain spoken English. No em dashes or en dashes. No ampersands; write "and".
- No question marks, exclamation points, slashes, quotes, URLs, or website names.
- No hype words: premium, innovative, world-class, cutting-edge, best-in-class, seamless, robust, tailored, unlock, empower, full-service, state-of-the-art.
- No company names, no geography, no invented numbers.
- Lowercase except acronyms.
- Do not invent facts that are not in lead_info or the company metadata.

INPUT
Company: {{ company_name }} ({{ domain }})
lead_info:
{{ lead_info }}
website_scrape:
{{ website_scrape }}

OUTPUT JSON only:
{"custom_whattheywin":"...","custom_whotheysellto":"...","custom_trigger":"...","custom_corework":"...","custom_buyerplusneed":"...","custom_qualifiedopp":"...","custom_howtheywin":"..."}
```

## Fill rules for the backfill script

- Send only companies that are missing at least one of the 7 columns.
- Put every already-populated value in `{{ keep_these_exactly }}`.
- After the model returns, write a value only into an empty column. Leave every non-empty packaged value unchanged.
