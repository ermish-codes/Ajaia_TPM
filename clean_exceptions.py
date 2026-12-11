"""Clean raw exception CSV records and generate summary and verification outputs."""

from __future__ import annotations

import csv
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable


def load(input_path: Path) -> list[dict[str, str]]:
    """Load raw exception records from a CSV file without deduplicating or dropping rows."""
    with input_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"CSV file has no header row: {input_path}")
        return [dict(row) for row in reader]


def normalize_terminal(raw_terminal: str) -> tuple[str, str, list[str]]:
    """Normalize terminal names and return (terminal, terminal_confidence, flags)."""
    cleaned = raw_terminal.strip()
    key = cleaned.lower()
    canonical_map: dict[str, tuple[str, str]] = {
        "terminal 1": ("Terminal 1", "high"),
        "t1": ("Terminal 1", "inferred"),
        "term 1": ("Terminal 1", "inferred"),
        "terminal 2": ("Terminal 2", "high"),
        "t2": ("Terminal 2", "inferred"),
        "term 2": ("Terminal 2", "inferred"),
        "terminal 3": ("Terminal 3", "high"),
        "t3": ("Terminal 3", "inferred"),
        "term 3": ("Terminal 3", "inferred"),
    }
    if key in canonical_map:
        normalized, confidence = canonical_map[key]
        flags = ["flag:terminal_inferred"] if confidence == "inferred" else []
        return normalized, confidence, flags

    return cleaned, "inferred", [f"flag:terminal_unrecognized({cleaned})"]


def normalize_carrier(raw_carrier: str) -> tuple[str, str, list[str]]:
    """Normalize and validate carrier_code against /^[A-Z]{4}$/ without inferring missing values."""
    cleaned = raw_carrier.strip().upper()
    if not cleaned:
        return "", "missing", ["flag:missing_carrier_code"]
    if re.fullmatch(r"[A-Z]{4}", cleaned):
        return cleaned, "high", []
    return cleaned, "invalid", [f"flag:invalid_carrier_code({cleaned})"]


def normalize_timestamp(raw_ts: str) -> tuple[str, str, list[str]]:
    """Parse raw event_ts into ISO 8601 UTC ('Z' suffix) and track timezone provenance."""
    cleaned = raw_ts.strip()
    if not cleaned:
        return "", "parse_error", ["flag:ts_parse_error(empty timestamp)"]

    if cleaned.endswith(("Z", "z")):
        try:
            dt = datetime.fromisoformat(cleaned[:-1] + "+00:00")
            utc_dt = dt.astimezone(timezone.utc)
            iso_val = utc_dt.isoformat().replace("+00:00", "Z")
            return iso_val, "explicit_utc", []
        except ValueError as exc:
            return "", "parse_error", [f"flag:ts_parse_error({exc})"]

    naive_formats = ("%Y-%m-%d %H:%M:%S", "%m/%d/%Y %H:%M")
    errors: list[str] = []
    for fmt in naive_formats:
        try:
            naive_dt = datetime.strptime(cleaned, fmt)
            utc_dt = naive_dt.replace(tzinfo=timezone.utc)
            iso_val = utc_dt.isoformat().replace("+00:00", "Z")
            return iso_val, "assumed_utc", ["flag:tz_assumed_utc"]
        except ValueError as exc:
            errors.append(str(exc))

    return "", "parse_error", [f"flag:ts_parse_error({'; '.join(errors)})"]


def _describe_review_item(
    row: dict[str, str],
    raw_row: dict[str, str],
) -> tuple[str, str]:
    """Build human-readable reason and confirmation action for a flagged record."""
    flags = [item for item in row["data_quality_flag"].split(";") if item]
    reasons: list[str] = []
    confirmations: list[str] = []

    for flag in flags:
        if flag == "flag:terminal_inferred":
            reasons.append(
                f"Inferred terminal ('{raw_row['terminal'].strip()}' -> '{row['terminal']}')"
            )
            confirmations.append(
                f"Confirm '{raw_row['terminal'].strip()}' refers to {row['terminal']}."
            )
        elif flag.startswith("flag:terminal_unrecognized"):
            reasons.append(f"Unrecognized terminal '{raw_row['terminal'].strip()}'")
            confirmations.append("Verify and map terminal to a valid facility terminal.")
        elif flag == "flag:missing_carrier_code":
            reasons.append("Missing carrier_code")
            confirmations.append(
                "Supply verified 4-letter carrier code from dispatch/manifest records."
            )
        elif flag.startswith("flag:invalid_carrier_code"):
            reasons.append(f"Invalid carrier_code '{raw_row['carrier_code'].strip()}'")
            confirmations.append("Verify and correct carrier_code to a valid 4-letter code.")
        elif flag == "flag:tz_assumed_utc":
            reasons.append(
                f"Timezone-less timestamp '{raw_row['event_ts'].strip()}' assumed UTC"
            )
            confirmations.append(
                f"Confirm event_ts '{raw_row['event_ts'].strip()}' was recorded in UTC (not local time)."
            )
        elif flag.startswith("flag:ts_parse_error"):
            reasons.append(f"Timestamp parse failure ({flag})")
            confirmations.append("Verify raw timestamp format and supply valid UTC timestamp.")

    return "; ".join(reasons), " ".join(confirmations)


def build_summary(
    records_in: list[dict[str, str]],
    records_out: list[dict[str, str]],
) -> str:
    """Build a human-readable markdown summary computed dynamically from input/output records."""
    in_count = len(records_in)
    out_count = len(records_out)
    event_counts = Counter(row["event_type"] for row in records_out)
    sorted_events = sorted(event_counts.items(), key=lambda item: (-item[1], item[0]))

    raw_by_index = list(zip(records_in, records_out))
    flagged_items: list[tuple[str, str, str]] = []
    for raw_row, clean_row in raw_by_index:
        if clean_row["data_quality_flag"]:
            reason, action = _describe_review_item(clean_row, raw_row)
            flagged_items.append((clean_row["exception_id"], reason, action))

    lines: list[str] = [
        "# Exceptions Cleaning Summary",
        "",
        "## Record Counts",
        f"- Total records in: {in_count}",
        f"- Total records out: {out_count}",
        "",
        "## Count by `event_type`",
        "| event_type | count |",
        "| --- | ---: |",
    ]
    for event_type, count in sorted_events:
        lines.append(f"| {event_type} | {count} |")

    lines.extend(
        [
            "",
            "## Records requiring manual review",
            "| exception_id | reason | what a human must confirm |",
            "| --- | --- | --- |",
        ]
    )
    for exception_id, reason, action in flagged_items:
        lines.append(f"| {exception_id} | {reason} | {action} |")

    note_clauses = [
        f"{exception_id} ({reason[0].lower() + reason[1:] if reason else reason})"
        for exception_id, reason, _ in flagged_items
    ]
    if note_clauses:
        data_quality_note = (
            f"All {len(flagged_items)} flagged records out of {out_count} total records "
            f"require verification before downstream SLA or carrier reporting: "
            + "; ".join(note_clauses)
            + "."
        )
    else:
        data_quality_note = (
            f"All {out_count} records passed normalization without data-quality flags."
        )

    lines.extend(
        [
            "",
            "## Data-Quality Note",
            data_quality_note,
            "",
        ]
    )
    return "\n".join(lines)


def run_self_tests(
    records_in: list[dict[str, str]],
    records_out: list[dict[str, str]],
) -> bool:
    """Execute all required validation assertions and print PASS/FAIL status for each."""
    valid_terminals = {"Terminal 1", "Terminal 2", "Terminal 3"}
    expected_event_counts = {
        "missed_pickup": 2,
        "doc_mismatch": 2,
        "carrier_substitution": 1,
    }
    expected_flagged_ids = {
        "CPX-88215",
        "CPX-88216",
        "CPX-88213",
        "CPX-88214",
        "CPX-88217",
    }

    def test_record_counts() -> str:
        assert len(records_in) == len(records_out), (
            f"records_in ({len(records_in)}) != records_out ({len(records_out)})"
        )
        return f"{len(records_in)} == {len(records_out)}"

    def test_valid_terminals() -> str:
        invalid = [
            (r["exception_id"], r["terminal"])
            for r in records_out
            if r["terminal"] not in valid_terminals
        ]
        assert not invalid, f"unexpected terminals: {invalid}"
        return f"all {len(records_out)} terminals in {sorted(valid_terminals)}"

    def test_carrier_codes() -> str:
        invalid = [
            (r["exception_id"], r["carrier_code"])
            for r in records_out
            if r["carrier_code"] and not re.fullmatch(r"[A-Z]{4}", r["carrier_code"])
        ]
        assert not invalid, f"invalid non-empty carrier_code(s): {invalid}"
        return "all non-empty carrier_code values match /^[A-Z]{4}$/"

    def test_iso_timestamps_with_tz() -> str:
        bad: list[tuple[str, str]] = []
        for row in records_out:
            ts_val = row["event_ts_iso"]
            try:
                parsed = datetime.fromisoformat(ts_val)
            except ValueError:
                bad.append((row["exception_id"], ts_val))
                continue
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                bad.append((row["exception_id"], ts_val))
        assert not bad, f"timestamps missing valid ISO 8601 timezone: {bad}"
        return f"all {len(records_out)} event_ts_iso values parse as tz-aware ISO 8601"

    def test_event_type_counts() -> str:
        actual = dict(Counter(row["event_type"] for row in records_out))
        assert actual == expected_event_counts, (
            f"expected {expected_event_counts}, got {actual}"
        )
        return str(actual)

    def test_flagged_records() -> str:
        actual = {
            row["exception_id"] for row in records_out if row["data_quality_flag"]
        }
        assert actual == expected_flagged_ids, (
            f"expected {sorted(expected_flagged_ids)}, got {sorted(actual)}"
        )
        return str(sorted(actual))

    tests: list[tuple[str, Callable[[], str]]] = [
        ("records_in == records_out", test_record_counts),
        ("every terminal in {Terminal 1, Terminal 2, Terminal 3}", test_valid_terminals),
        ("every non-empty carrier_code matches /^[A-Z]{4}$/", test_carrier_codes),
        ("every event_ts_iso parses as ISO 8601 with timezone", test_iso_timestamps_with_tz),
        ("event_type counts match expected distribution", test_event_type_counts),
        ("flagged records match expected set", test_flagged_records),
    ]

    all_passed = True
    print("== SELF-TESTS ==")
    for idx, (label, fn) in enumerate(tests, start=1):
        try:
            detail = fn()
            print(f"PASS | Test {idx}: {label} ({detail})")
        except AssertionError as exc:
            all_passed = False
            print(f"FAIL | Test {idx}: {label} -> {exc}")

    return all_passed


def main() -> int:
    """Run the CSV cleaning pipeline, write outputs, print summary, and execute self-tests."""
    base_dir = Path(__file__).resolve().parent
    input_path = base_dir / "exceptions_raw.csv"
    clean_csv_path = base_dir / "exceptions_clean.csv"
    summary_md_path = base_dir / "summary.md"

    records_in = load(input_path)
    records_out: list[dict[str, str]] = []

    for row in records_in:
        exception_id = row["exception_id"].strip()
        event_type = row["event_type"].strip().lower()
        terminal, terminal_confidence, terminal_flags = normalize_terminal(
            row["terminal"]
        )
        carrier_code, carrier_confidence, carrier_flags = normalize_carrier(
            row["carrier_code"]
        )
        event_ts_iso, ts_tz_source, ts_flags = normalize_timestamp(row["event_ts"])

        all_flags = terminal_flags + carrier_flags + ts_flags
        data_quality_flag = ";".join(all_flags)

        records_out.append(
            {
                "exception_id": exception_id,
                "terminal": terminal,
                "event_type": event_type,
                "carrier_code": carrier_code,
                "event_ts": row["event_ts"].strip(),
                "terminal_confidence": terminal_confidence,
                "carrier_confidence": carrier_confidence,
                "event_ts_iso": event_ts_iso,
                "ts_tz_source": ts_tz_source,
                "data_quality_flag": data_quality_flag,
            }
        )

    output_fieldnames = [
        "exception_id",
        "terminal",
        "event_type",
        "carrier_code",
        "event_ts",
        "terminal_confidence",
        "carrier_confidence",
        "event_ts_iso",
        "ts_tz_source",
        "data_quality_flag",
    ]
    with clean_csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=output_fieldnames)
        writer.writeheader()
        writer.writerows(records_out)

    summary_text = build_summary(records_in, records_out)
    summary_md_path.write_text(summary_text, encoding="utf-8")

    print("== SUMMARY ==")
    print(summary_text)

    if not run_self_tests(records_in, records_out):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
