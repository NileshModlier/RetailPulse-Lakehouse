# Tests

Unit tests cover `src/retailpulse`: the Olist replay engine, silver quality rules, SCD apply, gold KPIs, the governance policy, and the refresh checks. They run locally with `pytest` and do not need a warehouse. Lakeflow flows, the job graph, GitHub Actions, Genie, dashboards, and Unity Catalog grants are checked from their definitions; executing them requires a workspace.

Integration tests are added when a dataset exists. They deploy the `dev` target and query Unity Catalog. They are not part of workspace setup.

```bash
uv run pytest
```
