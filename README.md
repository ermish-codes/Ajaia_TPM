# Ajaia Technical Project Manager Assessment

**Candidate:** Ermish Tabassum
**Role:** Technical Project Manager — Ajaia (https://ajaia.ai)
**Scope:** Triage · Build · Client Status Update · AI Workflow Note

## What this repo contains

| File | Purpose |
|---|---|
| `clean_exceptions.py` | Stdlib-only Python script. Reads a raw EDI exception export from Corrigan Peak's FreightWorks TMS, normalizes terminal / carrier / timestamp fields, writes a cleaned CSV and a human-readable summary. Ships six executable self-tests that run on every invocation. |
| `exceptions_raw.csv` | Raw input, verbatim from Material 3 of the assessment (5 exception records, messy on purpose). |
| `exceptions_clean.csv` | Cleaned output: original columns plus `terminal_confidence`, `carrier_confidence`, `event_ts_iso`, `ts_tz_source`, `data_quality_flag`. |
| `summary.md` | Generated summary: record counts, event-type counts, manual-review table, data-quality note. |

## How to run

```bash
python clean_exceptions.py
```

Uses the Python standard library only (Python 3.11+, no external dependencies). Running the script writes `exceptions_clean.csv` and `summary.md`, prints the summary to stdout, and runs all six self-tests (exiting `0` if all pass, `1` on any failure).
