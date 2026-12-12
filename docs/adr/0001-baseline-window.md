# ADR-0001: Baseline window

Status: Accepted (2026-12-12)

## Context

The nightly runs only see requests that NYC rewrites inside the capture window. A request opened in 2021
that is still open, and that NYC never touches again, would never show up. The backlog would be too low,
and I couldn't say how long that request has been waiting.

So I need a baseline: a one-time snapshot of every request that is not Closed. The nightly runs record
what changes from that point on.

Closed requests answer a different question: how long it takes to close a request. Without closed
history I can only measure requests that close after I start watching, and that takes months to build up.

## Options considered

Counts come from the live API on 2026-12-12. Run times are estimated from the first capture
(547,982 rows in about 16 minutes).

- A. Open only: 509,152 rows, about 15 min. Fastest, but no time-to-close numbers for months.
- B. Open + closed requests created since 2026-01-01: about 4.1M rows, about 2 h. Covers this year,
  with nothing to compare it against.
- C. Open + closed requests created since 2025-01-01: about 7.7M rows, about 3.7 h. Two years, so this
  year can be compared with last year.
- D. Everything: 23.5M rows, about 11 h. The full history back to 2020.

## Decision

I chose option C. It gives me a year-to-year comparison, and it has open and closed tickets together,
which I need for later analysis such as time to close.

## Consequences

- At about 3.7 h, the run is too long for the 90-minute GitHub Actions limit, so I run it once from my laptop.
- I split it into chunks. Each chunk writes a receipt when it finishes, and a re-run skips the chunks that
  already have one. If the run fails after 3 hours, it picks up where it stopped.
- I can compare time to close in 2025 with 2026.
- Closed requests created before 2025 are left out. Pulling them means an 11-hour run, which is too much
  for this project. They could be the dataset for project5, where Spark fits that size. Old requests that
  are still open are in the baseline, whatever their age.
