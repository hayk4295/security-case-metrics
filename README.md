# Security Case Metrics

Turn a local security case export into a small response-time report for a shift handover. This tool reads files only; it does not connect to case systems or send anything.

## Run the sample

Requires Python 3.10+ with no packages to install.

```sh
python case_metrics.py cases.example.jsonl --as-of 2026-01-07T10:00:00Z
python -m unittest -v
```

The fictional high-severity queue has three cases: two open, one open without an acknowledgment. The two acknowledgment times are 300 and 900 seconds, giving p50 = 300 and p95 = 900 by nearest rank. The only resolved high case took 1,800 seconds. Severity groups without observations show a count of zero and null quantiles.

## Input and counting rules

Each nonblank JSONL line is one case with a unique, case-sensitive string `case_id`, `severity` (critical, high, medium, or low), and `opened_at`. `acknowledged_at` and `resolved_at` can be missing or null. All timestamps require a UTC offset or Z. Use an export made as of the supplied snapshot time; this tool rejects future events rather than silently inserting them into historical metrics. It does not reconstruct prior snapshots from a newer export.

Both durations measure elapsed seconds from opening. Each uses only cases with the relevant recorded timestamp. A case can be resolved without a recorded acknowledgment; it then contributes only to the resolution metric. The open count includes rows with no resolution, and the open-unacknowledged count is a subset. A quantile sorts the observed durations and takes position ceil(percent × sample size / 100), counting positions from 1, without interpolation. Small sample sizes are noisy; these metrics alone do not show SLA compliance or the age of cases still in progress.

Exit 0 means a report was emitted; exit 2 means an invalid input, snapshot timestamp, or file error. The command refuses the whole input rather than producing a partial report after a bad row. Avoid sharing raw operational exports; the example contains invented case IDs and times.

## Exercise

Copy the sample and resolve CASE-002 at 13:45 +04:00 on the same day. Predict the new high-severity open count and resolution p95 before running the report. The expected values are one open case and p95 of 2,700 seconds.
