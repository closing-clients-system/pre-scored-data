"""Shared helpers for the Closing Clients System pre-scored data workflow."""

from __future__ import annotations

import csv
import gzip
import json
import os
import re
from pathlib import Path
from typing import Iterable
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
INPUT_DIR = ROOT / "input"
OUTPUT_DIR = ROOT / "output"
PROMPTS_DIR = ROOT / "prompts"

COMPANIES_ALL = DATA_DIR / "companies-all.csv.gz"
COMPANIES_7 = DATA_DIR / "companies-7-variables.csv.gz"
SCRAPE_FILES = [
    DATA_DIR / "website-scrapes" / "website-scrapes-part-01.jsonl.gz",
    DATA_DIR / "website-scrapes" / "website-scrapes-part-02.jsonl.gz",
]

COMPANY_COLUMNS = [
    "domain",
    "company_name",
    "website",
    "industry",
    "business_type",
    "company_size",
    "company_city",
    "company_state",
    "lead_info",
    "custom_whattheywin",
    "custom_whotheysellto",
    "custom_trigger",
    "custom_corework",
    "custom_buyerplusneed",
    "custom_qualifiedopp",
    "custom_howtheywin",
]

VARIABLE_COLUMNS = [
    "custom_whattheywin",
    "custom_whotheysellto",
    "custom_trigger",
    "custom_corework",
    "custom_buyerplusneed",
    "custom_qualifiedopp",
    "custom_howtheywin",
]

VARIABLE_JSON_KEYS = {
    "custom_whattheywin": ("custom_whattheywin", "whatTheyWin", "whattheywin"),
    "custom_whotheysellto": ("custom_whotheysellto", "whoTheySellTo", "whotheysellto"),
    "custom_trigger": ("custom_trigger", "trigger"),
    "custom_corework": ("custom_corework", "corework", "coreWork"),
    "custom_buyerplusneed": ("custom_buyerplusneed", "buyerplusneed", "buyerPlusNeed"),
    "custom_qualifiedopp": ("custom_qualifiedopp", "qualifiedopp", "qo", "qualifiedOpp"),
    "custom_howtheywin": ("custom_howtheywin", "howtheywin", "howTheyWin"),
}

BACKFILL_SCRAPES = OUTPUT_DIR / "backfilled-scrapes.jsonl"
BACKFILL_LEAD_INFO = OUTPUT_DIR / "backfilled-lead-info.jsonl"
BACKFILL_VARIABLES = OUTPUT_DIR / "backfilled-variables.jsonl"
MISSING_WORKLIST = OUTPUT_DIR / "missing-worklist.csv"
MERGED_CSV = OUTPUT_DIR / "merged.csv"

FREE_EMAIL_DOMAINS = {
    "gmail.com",
    "googlemail.com",
    "yahoo.com",
    "yahoo.co.uk",
    "hotmail.com",
    "outlook.com",
    "live.com",
    "msn.com",
    "aol.com",
    "icloud.com",
    "me.com",
    "mac.com",
    "proton.me",
    "protonmail.com",
    "gmx.com",
    "mail.com",
    "yandex.com",
    "zoho.com",
}

EMAIL_COLUMN_ALIASES = [
    "email",
    "email business",
    "business email",
    "email_business",
    "work email",
    "email address",
    "email_address",
    "contact email",
]

DOMAIN_COLUMN_ALIASES = [
    "company domain",
    "company_domain",
    "domain",
    "organization domain",
    "org domain",
]

WEBSITE_COLUMN_ALIASES = [
    "company website",
    "company_website",
    "website",
    "company url",
    "url",
]

PROVIDER_COLUMN_ALIASES = [
    "email provider",
    "email_provider",
    "provider",
    "mx provider",
    "mailbox provider",
]

SEG_PROVIDER_TOKENS = [
    "mimecast",
    "proofpoint",
    "barracuda",
    "ironport",
    "cisco ironport",
    "sophos",
    "messagelabs",
    "symantec",
    "forcepoint",
    "fireeye",
    "trellix",
    "spamexperts",
    "hornetsecurity",
    "hornet security",
    "trend micro",
    "trendmicro",
    "appriver",
    "zix",
    "area 1",
    "area1",
    "abnormal security",
    "darktrace",
    "fortimail",
    "fortinet",
    "ppe-hosted",
    "pphosted",
    "securence",
    "spamtitan",
    "mailguard",
    "libraesva",
    "trustwave",
    "broadcom email",
]

SEG_MX_TOKENS = [
    "mimecast",
    "pphosted",
    "ppe-hosted",
    "proofpoint",
    "barracuda",
    "barracudanetworks",
    "iphmx",
    "ironport",
    "sophos",
    "messagelabs",
    "symanteccloud",
    "forcepoint",
    "fireeyecloud",
    "fireeye",
    "trellix",
    "spamexperts",
    "hornetsecurity",
    "trendmicro",
    "tmes",
    "appriver",
    "zixmail",
    "area1",
    "abnormalsecurity",
    "darktrace",
    "fortimail",
    "mailcontrol",
    "securence",
    "spamtitan",
    "libraesva",
    "emailservice.io",
]

KEEP_PROVIDER_TOKENS = [
    "google",
    "gmail",
    "g suite",
    "gsuite",
    "google workspace",
    "microsoft",
    "office 365",
    "office365",
    "outlook",
    "microsoft 365",
    "exchange online",
]


def ensure_output_dir() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def load_dotenv(path: Path | None = None) -> None:
    env_path = path or (ROOT / ".env")
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key and key not in os.environ:
            os.environ[key] = value


def nonempty(value: object) -> bool:
    return bool(str(value or "").strip())


def normalize_header(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (name or "").strip().lower()).strip()


def find_column(fieldnames: Iterable[str], aliases: Iterable[str]) -> str | None:
    normalized = {normalize_header(name): name for name in fieldnames}
    for alias in aliases:
        key = normalize_header(alias)
        if key in normalized:
            return normalized[key]
    return None


def normalize_email(value: str) -> str:
    return (value or "").strip().lower()


def email_domain(email: str) -> str:
    email = normalize_email(email)
    if "@" not in email:
        return ""
    return normalize_domain(email.rsplit("@", 1)[-1])


def normalize_domain(value: str) -> str:
    text = (value or "").strip().lower()
    if not text:
        return ""
    text = text.replace("\\", "/")
    if "://" not in text and "/" in text and not text.startswith("/"):
        text = "http://" + text
    if "://" in text:
        parsed = urlparse(text)
        host = parsed.netloc or parsed.path
    else:
        host = text.split("/")[0]
    host = host.split("@")[-1]
    host = host.split(":")[0]
    host = host.strip().strip(".")
    if host.startswith("www."):
        host = host[4:]
    if not host or "." not in host:
        return ""
    if not re.fullmatch(r"[a-z0-9.-]+", host):
        return ""
    return host


def open_text(path: Path):
    if str(path).endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8", newline="")
    return path.open("r", encoding="utf-8", newline="")


def read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with open_text(path) as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        rows = [{key: (row.get(key) or "") for key in fieldnames} for row in reader]
    return fieldnames, rows


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def load_companies(path: Path = COMPANIES_ALL) -> dict[str, dict[str, str]]:
    _, rows = read_csv_rows(path)
    companies: dict[str, dict[str, str]] = {}
    for row in rows:
        domain = normalize_domain(row.get("domain", ""))
        if domain:
            companies[domain] = row
    return companies


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def append_jsonl(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def load_packaged_scrapes() -> dict[str, str]:
    scrapes: dict[str, str] = {}
    for path in SCRAPE_FILES:
        if not path.exists():
            continue
        for row in load_jsonl(path):
            domain = normalize_domain(str(row.get("domain", "")))
            text = str(row.get("website_scrape", "") or "")
            if domain and text.strip():
                scrapes[domain] = text
    return scrapes


def load_backfill_map(path: Path, value_key: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for row in load_jsonl(path):
        domain = normalize_domain(str(row.get("domain", "")))
        value = row.get(value_key, "")
        if domain and nonempty(value):
            values[domain] = str(value)
    return values


def load_variable_backfill() -> dict[str, dict[str, str]]:
    values: dict[str, dict[str, str]] = {}
    for row in load_jsonl(BACKFILL_VARIABLES):
        domain = normalize_domain(str(row.get("domain", "")))
        if not domain:
            continue
        current = values.setdefault(domain, {})
        for column in VARIABLE_COLUMNS:
            if nonempty(row.get(column)):
                current[column] = str(row.get(column)).strip()
    return values


def missing_variables(row: dict[str, str]) -> list[str]:
    return [column for column in VARIABLE_COLUMNS if not nonempty(row.get(column))]


def filled_variable_count(row: dict[str, str]) -> int:
    return sum(1 for column in VARIABLE_COLUMNS if nonempty(row.get(column)))


def provider_is_seg(provider: str) -> bool:
    text = normalize_header(provider)
    if not text:
        return False
    if any(token in text for token in KEEP_PROVIDER_TOKENS) and not any(
        token in text for token in SEG_PROVIDER_TOKENS
    ):
        return False
    return any(token in text for token in SEG_PROVIDER_TOKENS)


def mx_hosts_are_seg(hosts: Iterable[str]) -> bool:
    joined = " ".join(host.lower() for host in hosts)
    return any(token in joined for token in SEG_MX_TOKENS)


def lookup_mx_hosts(domain: str, timeout: float = 8.0) -> list[str]:
    """Resolve MX hosts through DNS-over-HTTPS. Returns [] on lookup failure."""
    import requests

    if not domain:
        return []
    try:
        response = requests.get(
            "https://cloudflare-dns.com/dns-query",
            params={"name": domain, "type": "MX"},
            headers={"Accept": "application/dns-json"},
            timeout=timeout,
        )
        response.raise_for_status()
        payload = response.json()
    except Exception:
        return []
    hosts = []
    for answer in payload.get("Answer") or []:
        data = str(answer.get("data") or "")
        parts = data.split()
        host = parts[-1].rstrip(".").lower() if parts else ""
        if host:
            hosts.append(host)
    return hosts


def discover_input_csv(explicit: str | None = None) -> Path:
    if explicit:
        path = Path(explicit)
        if not path.is_absolute():
            path = (Path.cwd() / path).resolve()
        if not path.exists():
            raise FileNotFoundError(f"Input CSV not found: {path}")
        return path
    candidates = sorted(INPUT_DIR.glob("*.csv"))
    if not candidates:
        raise FileNotFoundError("No CSV found in input/. Pass --input path/to/file.csv")
    if len(candidates) > 1:
        names = ", ".join(path.name for path in candidates)
        raise FileNotFoundError(
            f"Multiple CSV files in input/ ({names}). Pass --input to choose one."
        )
    return candidates[0]


def read_prompt(name: str) -> str:
    path = PROMPTS_DIR / name
    return path.read_text(encoding="utf-8")


def extract_json_object(text: str) -> dict:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    start = raw.find("{")
    end = raw.rfind("}")
    if start >= 0 and end > start:
        parsed = json.loads(raw[start : end + 1])
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("Model response was not a JSON object")


def first_present(payload: dict, keys: Iterable[str]) -> str:
    for key in keys:
        if key in payload and nonempty(payload.get(key)):
            value = payload.get(key)
            if isinstance(value, list):
                parts = [str(item).strip() for item in value if nonempty(item)]
                return " | ".join(parts)
            return str(value).strip()
    return ""
