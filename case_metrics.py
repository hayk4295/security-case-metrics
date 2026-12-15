"""Measure timestamps in a local security case export."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

SEVERITIES = ("critical", "high", "medium", "low")
FIELDS = {"case_id", "severity", "opened_at", "acknowledged_at", "resolved_at"}


def utc(value):
    if not isinstance(value, str) or "T" not in value:
        raise ValueError("expected a timestamp with date, time and offset")
    timestamp = datetime.fromisoformat(value.removesuffix("Z") + "+00:00" if value.endswith("Z") else value)
    if timestamp.utcoffset() is None:
        raise ValueError("timezone offset required")
    return timestamp.astimezone(timezone.utc)


def unique_object(pairs):
    record = {}
    for key, value in pairs:
        if key in record:
            raise ValueError("duplicate JSON key")
        record[key] = value
    return record


def summary(samples):
    ordered = sorted(samples)
    n = len(ordered)
    if not n:
        return {"count": 0, "p50_seconds": None, "p95_seconds": None}
    # Nearest rank, ceil(percent * n / 100), converted to zero-based indexing.
    return {
        "count": n,
        "p50_seconds": ordered[(50 * n + 99) // 100 - 1],
        "p95_seconds": ordered[(95 * n + 99) // 100 - 1],
    }


def report(lines, as_of):
    totals = {
        s: {"cases": 0, "open": 0, "open_unacknowledged": 0, "ack": [], "resolve": []}
        for s in SEVERITIES
    }
    ids = set()
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line, object_pairs_hook=unique_object)
            if not isinstance(row, dict) or not row.keys() <= FIELDS:
                raise ValueError("expected a case object with known fields only")
            name = row.get("case_id")
            if not isinstance(name, str) or not name or name.strip() != name:
                raise ValueError("case_id must be a nonempty string without surrounding spaces")
            if name in ids:
                raise ValueError("duplicate case_id")
            severity = row.get("severity")
            if severity not in SEVERITIES:
                raise ValueError("unknown severity")
            opened = utc(row.get("opened_at"))
            ack, closed = (
                utc(row[field]) if row.get(field) is not None else None
                for field in ("acknowledged_at", "resolved_at")
            )
            if any(t < opened or t > as_of for t in (opened, ack, closed) if t is not None):
                raise ValueError("timestamp falls before opening or after snapshot")
            if ack is not None and closed is not None and closed < ack:
                raise ValueError("resolution precedes acknowledgment")
        except (ValueError, OverflowError) as error:
            raise ValueError(f"line {number}: {error}") from None
        ids.add(name)
        bucket = totals[severity]
        bucket["cases"] += 1
        if ack is not None:
            bucket["ack"].append((ack - opened).total_seconds())
        if closed is not None:
            bucket["resolve"].append((closed - opened).total_seconds())
        else:
            bucket["open"] += 1
            bucket["open_unacknowledged"] += ack is None
    for bucket in totals.values():
        bucket["acknowledgment"] = summary(bucket.pop("ack"))
        bucket["resolution"] = summary(bucket.pop("resolve"))
    return {"as_of_utc": as_of.isoformat(), "by_severity": totals}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cases", type=Path, help="UTF-8 JSON Lines case export")
    cli.add_argument("--as-of", required=True, help="snapshot timestamp with timezone")
    args = cli.parse_args(argv)
    try:
        cutoff = utc(args.as_of)
        with args.cases.open(encoding="utf-8") as source:
            metrics = report(source, cutoff)
    except (OSError, ValueError, OverflowError) as error:
        cli.exit(2, f"Cannot calculate metrics: {error}\n")
    print(json.dumps(metrics, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
