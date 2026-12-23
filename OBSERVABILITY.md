# Observability

**What an operator could see about a RetailPulse run today, what nobody would notice, and the small set of signals and alerts to add**

> **Evidence boundary.** Observability here is **defined** by what the code writes and what Databricks provides for pipelines and jobs. There's no run, so there are no event-log extracts, run durations, or check results to show. Queries below are **proposed** sketches. Check field paths against the workspace's runtime before relying on them.

---

## 1. Signals that exist

| Signal | Source | What it tells you |
| --- | --- | --- |
| Job run status per task | Lakeflow Jobs run history | Replay, pipeline, or checks failed |
| Pipeline update status and event log | Lakeflow pipeline | Which flow failed, rows written, expectation metrics |
| `governance.check_results` | Checks task, one row per check per run | Reconciliation, revenue, and quirk results with observed and expected text |
| `silver.order_events_quarantine` | Pipeline | Every rejected event and the rules it failed |
| Checks task stdout | `format_results` | A readable pass or fail summary in the run output |
| Replay task stdout | `replay_task.py` | Batch files removed and written |

The checks table is the strongest piece: a durable, queryable history of whether each day's published numbers matched an independent calculation.

## 2. What nobody would notice today

| Situation | Why it's silent | Finding |
| --- | --- | --- |
| A job run fails | No `email_notifications` or webhooks on the job, no `notifications` on the pipeline | F10 |
| A bad batch lands | Clean filters before its expectations, so dropped-record metrics stay at zero. Quarantine has no threshold | F5 |
| On-time rate drops to 0% | With ANSI off and a different estimate date format, the SQL returns 0 on-time orders and no check covers delivery | F2 |
| Data stops arriving | Replay reads whatever CSV is in the volume. No freshness check | F10 |
| The daily quota is exceeded | Free Edition shuts compute down for the rest of the day. The run fails with no notification | F10 |
| Genie quality drifts | No benchmark runs are scheduled | F9 |

## 3. Signals to add

| Signal | How | Threshold |
| --- | --- | --- |
| Job failure | `email_notifications.on_failure` on `retailpulse_refresh`, `notifications` on the pipeline for update and flow failures | Any |
| Freshness | Latest `checked_at` in `check_results` with `passed = true` for all three checks | Older than 26 hours |
| Quarantine share | Quarantined events ÷ all events in the latest update | Above 1% |
| Per-rule drops | Pipeline event log expectation metrics, once F5 is fixed | Any change of more than 10× day over day |
| Volume | Row counts of clean events, current orders, and each gold view per run | Below 90% of the previous run |
| Delivery sanity | `on_time_orders + late_orders = delivered_orders` per seller | Any mismatch |
| Duration | Task durations from the jobs run history | Twice the 7-day median |
| Genie accuracy | Scheduled benchmark run | Good rate below the last release |

## 4. Query sketches

Latest check outcome:

```sql
SELECT check_name, passed, observed, expected, checked_at
FROM governance.check_results
WHERE checked_at = (SELECT MAX(checked_at) FROM governance.check_results);
```

Quarantine by rule:

```sql
SELECT rule, COUNT(*) AS events
FROM silver.order_events_quarantine
LATERAL VIEW explode(failed_rules) r AS rule
GROUP BY rule
ORDER BY events DESC;
```

Quarantine share:

```sql
SELECT
  (SELECT COUNT(*) FROM silver.order_events_quarantine) /
  ((SELECT COUNT(*) FROM silver.order_events_quarantine) +
   (SELECT COUNT(*) FROM silver.order_events_clean)) AS quarantine_share;
```

Expectation metrics from the pipeline event log (field paths vary by runtime):

```sql
SELECT timestamp, details:flow_progress.data_quality.expectations AS expectations
FROM event_log(TABLE(silver.order_events_clean))
WHERE event_type = 'flow_progress'
ORDER BY timestamp DESC
LIMIT 20;
```

Because the full refresh rebuilds the quarantine table daily, these counts describe the current snapshot, not a history. Append a daily summary row to a small `governance.quality_daily` table in the checks task, so trends survive the refresh.

## 5. Proposed service levels

| SLO | Target | Measured by |
| --- | --- | --- |
| Daily refresh complete with all checks passing | 95% of days by 08:00 local time | `check_results` |
| Quarantine share | Under 1% of events | Quarantine and clean counts |
| Gold matches specification | 100% of runs | `revenue_validation` |
| Genie benchmark Good rate | At least 90% on the expanded set | Benchmark runs |

These are proposals. Nothing has run, so there's no baseline yet.

## 6. Changes to the job definition

```yaml
resources:
  jobs:
    retailpulse_refresh:
      email_notifications:
        on_failure: [data-eng@example.com]
      timeout_seconds: 7200
      tasks:
        - task_key: checks
          # unchanged; also append a quality_daily summary row
```

Add a pipeline `notifications` block for update and flow failures, and an ops dashboard with four tiles: latest checks, quarantine share by day, task durations, and freshness.

## 7. Findings

| ID | Severity | Finding |
| --- | --- | --- |
| F5 | Medium | Expectations are pre-filtered, so pipeline quality metrics can't show failures. Quarantine has no threshold |
| F10 | Medium | No notifications on the job or pipeline. No freshness, volume, or delivery-sanity checks. No trend history, because tables are rebuilt daily |
