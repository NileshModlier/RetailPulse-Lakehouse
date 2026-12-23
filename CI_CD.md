# CI/CD

**One GitHub Actions workflow that tests every change and deploys the production bundle from `main`, and what it would take to make that release path safe**

> **Evidence boundary.** `.github/workflows/ci.yml` and `databricks.yml` are **defined**. The test job's command was **run** here under Python 3.12 (54 pass). The deploy job has never run as far as the repository shows: it needs a `DATABRICKS_HOST` variable and a `DATABRICKS_TOKEN` secret, and it skips itself when either is missing. No bundle has been validated against a workspace in this review.

---

## 1. Workflow

```mermaid
flowchart LR
  PR[pull_request] --> T[test<br/>pip install pytest pyyaml<br/>pytest tests/unit]
  M[push to main] --> T
  WD[workflow_dispatch] --> T
  T -->|main only| D{DATABRICKS_HOST and<br/>DATABRICKS_TOKEN set?}
  D -->|no| S[skip with a message,<br/>job succeeds]
  D -->|yes| V[databricks bundle validate --target prod]
  V --> DEP[databricks bundle deploy --target prod]
```

| Job | Runs on | Steps |
| --- | --- | --- |
| `test` | Every trigger | `actions/checkout@v4`, `actions/setup-python@v5` (3.12), `pip install pytest pyyaml`, `python -m pytest tests/unit -q` |
| `deploy` | `main`, after `test` | `actions/checkout@v4`, `databricks/setup-cli@main`, validate and deploy `prod`, passing `workspace_host` from the variable |

Good choices: `permissions: contents: read` at workflow level; a `concurrency` group (`retailpulse-prod`, no cancellation) so two merges can't deploy at once; validation before deploy; a deploy that skips cleanly when not configured, so forks and fresh clones still go green.

## 2. Bundle targets

| Target | Mode | Schema variable | Schedule | Name prefix |
| --- | --- | --- | --- | --- |
| `dev` (default) | `development` | `{short_name}_retailpulse` | Paused | Job and pipeline prefixed. Schema prefix skipped on purpose |
| `prod` | `production` | `retailpulse` | Daily, active | None. `root_path` under the deploying user's `.bundle` folder |

Both targets point at the same Free Edition workspace and `DEFAULT` profile, and the bundle uses the **direct** deployment engine, which the repository's comment says Genie spaces require.

What a deploy creates or updates: four schemas, seven volumes, the pipeline, the job, the Genie agent, and four dashboards. What it doesn't do: apply `governance.functions.sql` or `governance.access.sql`, run the job, or check anything after deploying. A first production deploy therefore produces a pipeline that fails its first update until someone runs the functions script ([RUNBOOK](RUNBOOK.md) §2).

## 3. Gaps

| Gap | Risk | Change |
| --- | --- | --- |
| Personal access token deploys `prod` on every push to `main` | A leaked token acts as a person with workspace rights. No human gate on production | GitHub environment `production` with required reviewers. Token with a short expiry, rotated. Use OAuth federation with a service principal on a paid workspace |
| `databricks/setup-cli@main` | A moving branch runs with the token in the environment | Pin to a release commit SHA. Pin the other actions by SHA too |
| No `bundle validate` on pull requests | YAML and variable errors are found on `main` | Validate against `dev` on PRs. It needs a token, so run it only for same-repository PRs |
| No lint in CI | `ruff check .` currently reports 12 findings, although the README lists it as a local check | Add `ruff check` and fix the 11 auto-fixable findings |
| Dependencies unpinned | `pip install pytest pyyaml` takes whatever is latest | Use `uv sync --frozen` with a lock file, as the README already does locally |
| No SQL execution test | The gold SQL and the Python specification drift unnoticed (F1 was found this way) | Run a parity test with local PySpark in CI |
| No integration run | Nothing proves the pipeline, AUTO CDC, filters, or Genie work after a deploy | Deploy `dev`, run the job on a small fixture, assert `check_results`, then promote |
| Governance SQL outside the pipeline | Manual steps between deploy and first refresh | A one-off job task (SQL file task) that applies both scripts idempotently |
| Shared schemas across targets | A `dev` deploy or destroy affects production tables (F3) | Target-specific schema names before any CI deploys `dev` |

## 4. Target pipeline

```mermaid
flowchart TD
  PR[Pull request] --> A[pytest · ruff · parity test in local Spark]
  PR --> B[bundle validate --target dev]
  M[Merge to main] --> C[deploy dev schemas]
  C --> D[run retailpulse_refresh on a fixture<br/>assert check_results all passed]
  D --> E[Genie benchmark run<br/>Good rate above threshold]
  E --> F{GitHub environment<br/>approval}
  F --> G[deploy prod]
  G --> H[apply governance SQL task<br/>idempotent]
  H --> I[access smoke test per role]
```

Rollback is a redeploy of the previous commit. Data rollback for silver and gold isn't needed, because every run is a full refresh from the volumes. `principal_scope` is the one table to back up before any deploy, because the shared-schema design lets `destroy` drop it.

## 5. Findings

| ID | Severity | Finding |
| --- | --- | --- |
| F11 | Medium | Personal token deploys `prod` from every `main` push without approval. Unpinned `setup-cli@main`. No validate or lint on PRs. No post-deploy run |
| F13 | Low | No CI step executes the SQL |
| F14 | Low | `ruff check .` fails with 12 findings, and CI doesn't run it |
