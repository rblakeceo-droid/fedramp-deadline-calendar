# FedRAMP Deadline Calendar

A small script that reads FedRAMP's official, machine-readable rules file and lists every deadline in it, so nobody has to copy FedRAMP dates by hand.

Built for the GRC Engineering Club's FedRAMP month (October 2026).

## What it does

FedRAMP publishes its Consolidated Rules as a JSON file on GitHub ([FedRAMP/rules](https://github.com/FedRAMP/rules)). This script:

1. Reads `fedramp-consolidated-rules.json`.
2. Finds every effective date (when each ruleset applies, for 20x and Rev5), plus dates written inside rule text (for example, the FedRAMP Ready conversion date in rule FRC-CSF-RDY).
3. Writes three files to `output/`:
   - `fedramp_dates.csv`: opens in Excel
   - `fedramp_dates.md`: a readable table
   - `fedramp_dates.ics`: import into Outlook or Google Calendar

**It never invents a date.** Every row says exactly where in FedRAMP's file the date came from (the `source_path` column), and a test fails if any date in the output isn't in the file.

## Results (rules version 33, last updated 2026-12-03)

112 dates found. A few that matter most:

| Date | What | Where it comes from |
|---|---|---|
| 2026-11-17 | FedRAMP Ready providers must convert by the later of this date or their annual assessment's expiry | FRC-CSF-RDY |
| 2026-12-07 | Vulnerability Detection and Response (VDR) and Vulnerability Evaluation and Reporting (VER) apply to all certified services | `FRR.VDR.info.effective`, `FRR.VER.info.effective` |
| 2027-03-07 | VDR and VER grace period ends | same |
| 2027-12-31 | Legacy FedRAMP Ready status removed | FRC-CSF-RDY |
| 2028-02-01 | Latest date in the file: Rev5 grace date for Certification Data Sharing | `FRR.CDS.info.rev5.effective` |

The full list is in [`output/fedramp_dates.md`](output/fedramp_dates.md).

## Set it up

You need Python 3.10 or newer and Git. Nothing else to install: the script only uses Python's standard library.

```
git --version
python --version        (on a Mac: python3 --version)
```

Both should print a version number.

## Run it

From this folder:

```
python fedramp_calendar.py --download
```

`--download` fetches the latest rules file from FedRAMP's GitHub first. After that, `python fedramp_calendar.py` reuses the downloaded copy.

Other options:

- `--rules path/to/file.json`: use a specific copy of the rules file
- `--out folder`: where to write the outputs (default `output`)
- `--today 2026-11-02`: mark dates as "upcoming" relative to a chosen date

## Test it

```
python -m unittest -v
```

The tests check the script against dates already confirmed from FedRAMP's own sources (Dec 7, 2026 and Mar 7, 2027 from FedRAMP Notice NTC-0014; Nov 17, 2026 and Dec 31, 2027 from rule FRC-CSF-RDY). They also check that:

- no date appears in the output unless it's in FedRAMP's file
- every row says where it came from
- running the script twice gives exactly the same output

A GitHub Actions workflow (`.github/workflows/test.yml`) runs the tests every week against the latest rules file. A failure means FedRAMP changed something worth reading.

## The ISSM view: why this matters

| Question | Answer for this tool |
|---|---|
| **Requirement** | Know and meet FedRAMP's effective dates and deadlines (FedRAMP Consolidated Rules for 2026) |
| **Engineering implementation** | A script reads FedRAMP's machine-readable rules file and builds the calendar automatically |
| **Evidence** | The generated CSV and calendar, the rules version they came from, and passing test results |
| **Assessor expectation** | Dates traceable to an official source, not copied by hand from slides or blog posts |
| **Owner** | The ISSM or GRC lead owns the calendar; whoever maintains the script keeps it running |
| **Frequency** | Weekly automated run, plus a manual run whenever FedRAMP announces a new rules release |
| **If missed** | A deadline like Dec 7, 2026 passes unnoticed, and a certification ends up on a corrective action plan or is revoked |

## Limits (read before relying on it)

- **What the four date fields mean isn't confirmed.** FedRAMP's schema requires `obtain`, `maintain`, `optional_adoption` and `grace` for each ruleset but doesn't define them. The plain-language labels in the output are this project's reading.
- **Proposals aren't included.** Open requests for comment (for example RFC-0035 and RFC-0036 in November 2026) aren't in the rules file.
- **Dates from other FedRAMP sources aren't included.** Examples are notices, or the June 11, 2027 cutoff for new Rev5 applications reported in FedRAMP's weekly briefings.
- **Rule-text search only finds dates written like "November 17, 2026".** Other formats inside rule text would be missed.
- **Change-log dates are skipped on purpose.** The file holds about 470 "updated" dates that record when a rule last changed; they aren't deadlines.

## How it was built

I drafted this with an AI coding assistant and reviewed it myself. Both the requirement and the safety rule ("never invent a date") are mine. I checked the output against dates I'd already confirmed, and approved every change before committing it.

Reviewed and approved by: RobinB | Date: 2026-12-27
