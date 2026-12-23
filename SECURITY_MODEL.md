# Security Model

**Three roles, one row filter, one column mask, deny by default, and the identities and assumptions the policy depends on**

> **Evidence boundary.** The policy is **specified** in `src/retailpulse/governance.py` and covered by 10 unit tests (Run). The SQL that applies it is **defined** in `resources/governance.*.sql` and has never been applied as far as the repository shows. No access test has been run against Unity Catalog. Platform behaviour is cited from Databricks documentation checked on 29 November 2026. The data is the public, anonymised Olist dataset, treated as personal data by design.

---

## 1. Identities

| Identity | What it does | How it authenticates |
| --- | --- | --- |
| Workspace users | Query gold, use Genie and dashboards | Free Edition sign-in (email OTP, Google, Microsoft). No SSO or SCIM |
| Groups `retail_admin`, `analyst`, `regional_manager` | Receive every grant | Created by hand in the workspace |
| `governance.principal_scope` rows | Carry the same roles per user, plus states for managers | Matched on `current_user()` |
| Pipeline owner | Publishes silver and gold | The deploying user |
| Job identity | Runs replay, pipeline, checks; writes `check_results` | The deploying user, by default for a bundle job |
| GitHub Actions | Deploys the `prod` target | A workspace **personal access token** in a repository secret. The repository says Free Edition has no service principal |

## 2. Access matrix

| Role | Rows in `customer_geo` | ZIP prefix | `customer_rfm` | National gold |
| --- | --- | --- | --- | --- |
| Retail Admin | All states | Clear (`01310`) | ✓ | ✓ |
| Analyst | All states | Partial (`01***`) | ✓ | ✓ |
| Regional Manager | Assigned states only | Clear inside them | ✗ | ✓ |
| Anyone else | None | `*****` if ever evaluated | ✗ | ✗ |

```mermaid
flowchart TD
  Q[Query on gold.customer_geo] --> F{allow_customer_state}
  F -->|admin or analyst,<br/>or a manager assigned<br/>to this state| ALL[row kept]
  F -->|otherwise| DROP[row removed]
  ALL --> M{mask_zip_prefix}
  M -->|admin, or a manager<br/>in an assigned state| CLEAR[01310]
  M -->|analyst or other manager| PART[01***]
  M -->|anyone else| RED[*****]
```

Tested behaviours (Run): admin sees all with a clear ZIP; analyst sees all with a masked ZIP; a manager sees only the assigned state; a manager without a state is denied; an unknown principal sees nothing and a redacted ZIP; a null state stays visible to analysts and hidden from managers; a two-character prefix is fully masked; the views follow the role; the SQL grants only the three roles.

## 3. Layers of control

| Layer | Control |
| --- | --- |
| Grants | Only the three groups. No `account users`. Silver and volumes are owner-only |
| Row filter | `allow_customer_state` on `customer_geo` |
| Column mask | `mask_zip_prefix`, using `customer_state` as a second input so a manager sees clear prefixes only in assigned states |
| Restricted views | `customers_admin`, `customers_analyst`, `customers_regional`. They read `customer_geo`, so the filter and mask still apply to the invoker |
| Tags | `pii` on four identifier and ZIP columns |
| Genie | `customer_geo` isn't a data source. Genie sees only aggregate gold plus `customer_rfm` |

## 4. Assumptions the policy rests on

| Assumption | Status | Risk if wrong |
| --- | --- | --- |
| `is_account_group_member('analyst')` sees groups created in a Free Edition workspace | **Unverified.** Free Edition has no account console or SCIM | Group membership is ignored, so only `principal_scope` rows grant access. That's safe (deny), but users locked out |
| During a pipeline refresh the filter runs as the pipeline owner, so the owner needs a `retail_admin` row to keep every row | Stated in the repository's SQL comments, **not verified** | Without the row, `customer_geo` could publish only the owner's visible rows, or none |
| `ALTER ... SET TAGS` on a pipeline-owned view survives a full refresh | **Unverified** | PII tags disappear daily |
| Grants on pipeline-owned views survive a full refresh | Expected, **unverified** | Users lose access each morning |
| Only the owner can write `principal_scope` | True as written: no `MODIFY` grant | Anyone with `MODIFY` could make themselves an admin |

The functions SQL inserts the deploying user as a permanent `retail_admin`. That keeps refreshes whole, but it also means the deployer always sees every customer clearly. In a real deployment, make the pipeline owner a dedicated identity and keep human admins in the group only.

## 5. Threats

| Threat | Example | Today | Mitigation |
| --- | --- | --- | --- |
| Elevation through the mapping table | Insert yourself as `retail_admin` | Only the owner can write | Keep it that way. Audit changes. Add the table to a monitored list |
| Raw data bypass | Read `gold.customers` volume files | Owner-only | Move raw inputs out of the `gold` schema. Never grant `READ VOLUME` |
| Stolen CI token | A personal token in GitHub secrets can do anything its user can | Long-lived token, deploy on every push to `main` | Short expiry. GitHub environment with required reviewers. Rotate. Move to a service principal with OAuth federation outside Free Edition |
| Compromised action | `databricks/setup-cli@main` runs with the token in the environment | Unpinned | Pin to a commit SHA (F11) |
| Destroying the wrong target | `bundle destroy --target dev` drops shared schemas | Documented risk | Separate schemas per target (F3) |
| Genie disclosure | Ask Genie for a list of customer ids | Analysts and admins can see `customer_unique_id` in `customer_rfm` by design. Managers have no grant | Keep person-level tables out of Genie, or expose segment counts only |
| Prompt misuse | Ask Genie to join tables it shouldn't | Instruction "Query each gold table on its own" | Instructions aren't access control. Grants are |

## 6. Data protection

| Data | Where | Protection |
| --- | --- | --- |
| Customer state and ZIP prefix | `gold.customer_geo`, raw in `gold.customers` volume | Filter, mask, tags, owner-only volume |
| Person id (`customer_unique_id`) | `customer_geo`, `customer_rfm` | Tag. No mask. Granted to admin and analyst |
| Order and customer ids in events | Silver | Owner-only schema |
| Check results | `governance.check_results` | Counts and text, no personal data |

## 7. Recommendations, in order

1. Separate dev and prod schemas (F3).
2. Pin the CLI action, add a protected GitHub environment, and give the token an expiry (F11).
3. After the first deploy, run an access test as each role (four users, one query each) and record the results. That turns the specification into evidence.
4. Make the pipeline owner a non-human identity where the platform allows it, and remove the bootstrap admin row from human users.
5. Move raw gold inputs to a `landing` schema with no grants.

## 8. Findings

| ID | Severity | Finding |
| --- | --- | --- |
| F3 | High | Shared schemas across targets. Destroying `dev` drops production's access table and data |
| F11 | Medium | Personal access token deploys `prod` on every push to `main`. Unpinned `setup-cli@main` |
| F12 | Medium | Group visibility, refresh identity, and tag and grant persistence are unverified assumptions. The deployer is a permanent admin |
