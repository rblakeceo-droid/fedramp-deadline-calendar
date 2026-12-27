"""FedRAMP deadline calendar.

Reads FedRAMP's machine-readable Consolidated Rules file
(fedramp-consolidated-rules.json, https://github.com/FedRAMP/rules) and lists
every deadline-type date in it, with the exact place in the file each date
came from. Writes the list as CSV, Markdown and a calendar (.ics) file.

Rule this script follows: never invent a date. Every row it outputs points to
the JSON path (or rule ID) where that date appears in FedRAMP's own file.

Uses only the Python standard library (Python 3.10 or newer).

Usage:
    python fedramp_calendar.py                       # reads ./fedramp-consolidated-rules.json
    python fedramp_calendar.py --download            # fetches the latest file from GitHub first
    python fedramp_calendar.py --rules path/to/file.json --out output
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import re
import sys
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path

RULES_URL = (
    "https://raw.githubusercontent.com/FedRAMP/rules/main/"
    "fedramp-consolidated-rules.json"
)
DEFAULT_RULES_FILE = "fedramp-consolidated-rules.json"

# The four date fields FedRAMP uses in each ruleset's "effective" block.
# Plain-language meanings are our reading only; FedRAMP's schema requires the
# fields but does not define them, so the README flags this as unconfirmed.
EFFECTIVE_FIELDS = {
    "obtain": "Applies to services obtaining (applying for) certification",
    "maintain": "Applies to services maintaining (keeping) certification",
    "optional_adoption": "Providers may adopt early from this date",
    "grace": "Grace period ends",
}

MONTHS = (
    "January|February|March|April|May|June|July|August|"
    "September|October|November|December"
)
# Dates written in rule text, e.g. "November 17, 2026".
TEXT_DATE = re.compile(rf"\b({MONTHS}) (\d{{1,2}}), (\d{{4}})\b")


@dataclass(frozen=True)
class DateEntry:
    date: str          # ISO date, YYYY-MM-DD
    kind: str          # obtain / maintain / optional_adoption / grace / rule_text
    ruleset: str       # e.g. VDR
    ruleset_name: str  # e.g. Vulnerability Detection and Response
    cert_type: str     # 20x / Rev5 / both
    rule_id: str       # rule ID for dates found in rule text, else ""
    description: str   # plain-language label
    source_path: str   # where in the JSON this date sits
    rules_version: str  # info.version of the file it came from


def download_rules(dest: Path) -> None:
    """Fetch the current rules file from FedRAMP's GitHub repository."""
    print(f"Downloading {RULES_URL} ...")
    with urllib.request.urlopen(RULES_URL, timeout=60) as resp:
        data = resp.read()
    json.loads(data)  # refuse to save something that isn't valid JSON
    dest.write_bytes(data)
    print(f"Saved to {dest}")


def load_rules(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        rules = json.load(fh)
    for section in ("info", "FRD", "FRR", "KSI"):
        if section not in rules:
            raise ValueError(
                f"{path} doesn't look like the FedRAMP rules file "
                f"(missing top-level '{section}')."
            )
    return rules


def _effective_entries(effective: dict, ruleset: str, name: str,
                       cert_type: str, path: str, version: str) -> list[DateEntry]:
    entries = []
    dates = effective.get("date", {})
    status = effective.get("current_status", "")
    for field, label in EFFECTIVE_FIELDS.items():
        value = dates.get(field)
        field_path = f"{path}.date.{field}"
        if field == "grace" and isinstance(value, dict):
            value = value.get("default")
            field_path += ".default"
            if dates["grace"].get("until_next_assessment"):
                label += " (or until next assessment)"
        if not value:
            continue
        desc = f"{ruleset} ({name}), {cert_type}: {label}"
        if status:
            desc += f" [status: {status}]"
        entries.append(DateEntry(value, field, ruleset, name, cert_type, "",
                                 desc, field_path, version))
    return entries


def _rule_statements(rule: dict):
    """Yield every statement in a rule, including class-specific ones."""
    if "statement" in rule:
        yield rule["statement"]
    for class_rule in rule.get("varies_by_class", {}).values():
        if "statement" in class_rule:
            yield class_rule["statement"]


def extract_dates(rules: dict) -> list[DateEntry]:
    version = rules["info"].get("version", "unknown")
    entries: list[DateEntry] = []

    # Definitions (FRD) have one effective block.
    frd_info = rules["FRD"].get("info", {})
    if "effective" in frd_info:
        entries += _effective_entries(frd_info["effective"], "FRD",
                                      frd_info.get("name", "FedRAMP Definitions"),
                                      "both", "FRD.info.effective", version)

    # Rulesets (FRR): either one shared effective block, or one per type.
    for code, ruleset in rules["FRR"].items():
        info = ruleset.get("info", {})
        name = info.get("name", code)
        if "effective" in info:
            entries += _effective_entries(info["effective"], code, name, "both",
                                          f"FRR.{code}.info.effective", version)
        for bucket, label in (("20x", "20x"), ("rev5", "Rev5")):
            eff = info.get(bucket, {}).get("effective")
            if eff:
                entries += _effective_entries(
                    eff, code, name, label,
                    f"FRR.{code}.info.{bucket}.effective", version)

        # Dates written inside rule text.
        for applicability, subsets in ruleset.get("data", {}).items():
            for subset, rule_map in subsets.items():
                for rule_id, rule in rule_map.items():
                    seen = set()
                    for statement in _rule_statements(rule):
                        for month, day, year in TEXT_DATE.findall(statement):
                            iso = dt.datetime.strptime(
                                f"{month} {day} {year}", "%B %d %Y").date().isoformat()
                            if iso in seen:
                                continue
                            seen.add(iso)
                            cert = {"20x": "20x", "rev5": "Rev5"}.get(applicability, "both")
                            desc = (f"{rule_id} ({rule.get('name', '')}): "
                                    f"date stated in rule text - read the rule")
                            entries.append(DateEntry(
                                iso, "rule_text", code, name, cert, rule_id, desc,
                                f"FRR.{code}.data.{applicability}.{subset}.{rule_id}",
                                version))

    entries.sort(key=lambda e: (e.date, e.ruleset, e.cert_type, e.kind, e.rule_id))
    return entries


# ---------- Writers ----------

FIELDS = ["date", "kind", "ruleset", "ruleset_name", "cert_type", "rule_id",
          "description", "source_path", "rules_version"]


def write_csv(entries: list[DateEntry], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        for e in entries:
            writer.writerow(asdict(e))


def write_markdown(entries: list[DateEntry], path: Path, version: str,
                   last_updated: str, today: dt.date) -> None:
    lines = [
        "# FedRAMP Deadline Calendar",
        "",
        f"Generated from FedRAMP Consolidated Rules **version {version}** "
        f"(last updated {last_updated}). {len(entries)} dates found.",
        "",
        "Every date below was read from FedRAMP's file; the `Source` column "
        "shows exactly where. Dates on or after "
        f"{today.isoformat()} are marked **upcoming**.",
        "",
        "> The plain-language labels for *obtain*, *maintain*, *optional "
        "adoption* and *grace* are this project's reading. FedRAMP's schema "
        "requires those fields but doesn't define them, so confirm the "
        "meaning before relying on it. Open RFCs (proposals) are not in "
        "the rules file and are not listed here.",
        "",
        "| Date | | Ruleset | Type | What | Source |",
        "|---|---|---|---|---|---|",
    ]
    for e in entries:
        flag = "**upcoming**" if dt.date.fromisoformat(e.date) >= today else ""
        what = e.description.replace("|", "/")
        lines.append(f"| {e.date} | {flag} | {e.ruleset} | {e.cert_type} | "
                     f"{what} | `{e.source_path}` |")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def _ics_escape(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(";", "\\;")
                .replace(",", "\\,").replace("\n", "\\n"))


def _ics_fold(line: str) -> list[str]:
    """Fold long lines at 74 characters, as the calendar standard expects."""
    out = []
    while len(line) > 74:
        out.append(line[:74])
        line = " " + line[74:]
    out.append(line)
    return out


def write_ics(entries: list[DateEntry], path: Path, last_updated: str) -> None:
    # A fixed timestamp (the rules file's own date) keeps the output identical
    # every time it's run on the same input, so changes show up in Git diffs.
    stamp = last_updated.replace("-", "") + "T000000Z"
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0",
             "PRODID:-//fedramp-deadline-calendar//EN", "CALSCALE:GREGORIAN",
             "X-WR-CALNAME:FedRAMP Deadlines"]
    for e in entries:
        day = dt.date.fromisoformat(e.date)
        uid = hashlib.sha256(
            f"{e.date}|{e.source_path}|{e.kind}".encode()).hexdigest()[:24]
        summary = (f"FedRAMP {e.ruleset} {e.cert_type}: {e.kind}"
                   + (f" ({e.rule_id})" if e.rule_id else ""))
        body = [
            "BEGIN:VEVENT",
            f"UID:{uid}@fedramp-deadline-calendar",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{day.strftime('%Y%m%d')}",
            f"DTEND;VALUE=DATE:{(day + dt.timedelta(days=1)).strftime('%Y%m%d')}",
            f"SUMMARY:{_ics_escape(summary)}",
            f"DESCRIPTION:{_ics_escape(e.description + ' | Source: ' + e.source_path + ' | Rules version ' + e.rules_version)}",
            "END:VEVENT",
        ]
        for line in body:
            lines += _ics_fold(line)
    lines.append("END:VCALENDAR")
    path.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8", newline="")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--rules", default=DEFAULT_RULES_FILE,
                        help="path to fedramp-consolidated-rules.json")
    parser.add_argument("--out", default="output", help="folder for the outputs")
    parser.add_argument("--download", action="store_true",
                        help="download the latest rules file from GitHub first")
    parser.add_argument("--today", help="treat this date (YYYY-MM-DD) as today")
    args = parser.parse_args(argv)

    rules_path = Path(args.rules)
    if args.download:
        download_rules(rules_path)
    if not rules_path.exists():
        print(f"Can't find {rules_path}. Run with --download, or point --rules "
              f"at your copy of the file.", file=sys.stderr)
        return 1

    rules = load_rules(rules_path)
    version = rules["info"].get("version", "unknown")
    last_updated = rules["info"].get("last_updated", "1970-01-01")
    today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()

    entries = extract_dates(rules)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(entries, out / "fedramp_dates.csv")
    write_markdown(entries, out / "fedramp_dates.md", version, last_updated, today)
    write_ics(entries, out / "fedramp_dates.ics", last_updated)

    upcoming = [e for e in entries if dt.date.fromisoformat(e.date) >= today]
    print(f"Rules version {version} (last updated {last_updated})")
    print(f"Found {len(entries)} dates; {len(upcoming)} on or after {today}.")
    print(f"Wrote {out / 'fedramp_dates.csv'}, .md and .ics")
    print("\nNext 5 upcoming:")
    for e in upcoming[:5]:
        print(f"  {e.date}  {e.description}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
