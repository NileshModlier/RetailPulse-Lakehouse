# Genie Agent

**How the RetailPulse Genie agent is grounded in the gold layer, which semantics it's told to use, and how to evaluate it properly**

> **Evidence boundary.** The agent is **defined** in `resources/retailpulse.genie.yml` and deployed as a bundle resource. It has never been created or asked a question as far as the repository shows, so there are no answers, accuracy figures, or benchmark runs. Product behaviour is cited from Databricks documentation checked on 29 November 2026. Databricks now calls Genie spaces **Genie agents**. The bundle resource type is still `genie_spaces`.

---

## 1. What Genie does here

Genie turns a business question into SQL against Unity Catalog tables, runs it on a SQL warehouse, and returns the result. In its default Chat mode, one question becomes one query. RetailPulse grounds it in five gold tables and a small semantic layer, so "revenue" and "on-time rate" mean exactly what the KPI specification says.

```mermaid
flowchart LR
  U[Executive question] --> G[Genie agent RetailPulse]
  G -->|reads| K[Instructions · synonyms · measures<br/>· trusted example SQL]
  G -->|generates SQL| W[SQL warehouse<br/>2X-Small]
  W -->|runs as the asking user| T[gold.daily_sales · seller_delivery<br/>customer_rfm · review_trend<br/>product_price_history]
  T --> A[Answer + SQL + table]
```

## 2. Configuration

| Element | Count | Content |
| --- | ---: | --- |
| Data sources | 5 tables | All gold views except `customer_geo` |
| Table descriptions | 5 | Grain and the key business caveat, such as "Freight is separate" |
| Column configs | 15 | Descriptions on 2, synonyms on 9 (for example `aov`, `otd`, `rating`, `returning customer`) |
| Sample questions | 4 | Revenue, on-time share, review trend, largest RFM segment |
| Text instructions | 7 lines | See §3 |
| SQL measures | 5 | Revenue, on-time rate, late share, repeat customer rate, review score |
| SQL filter | 1 | `customer_rfm.is_repeat = true` as "repeat customers" |
| SQL expression | 1 | `DATE_TRUNC('MONTH', daily_sales.sale_date)` as "sale month" |
| Trusted example SQL | 5 | One per KPI |
| Benchmarks | 5 | One per KPI |
| Warehouse | Variable | `warehouse_id`, still the placeholder `0000000000000000` |

## 3. The semantic rules it's given

| Rule | Why it matters |
| --- | --- |
| Query each gold table on its own. Don't join them | Each table has a different grain. A join would double-count |
| Revenue is `SUM(revenue)`. Add freight only for freight or gross revenue | The most common revenue mistake |
| On-time rate is `SUM(on_time_orders) / SUM(delivered_orders)`, never the average of seller rates | Averages of rates overweight tiny sellers |
| Repeat customer rate is the share of `customer_rfm` rows with `is_repeat` | Counts people, not orders |
| Review score is `SUM(average_score * reviews) / SUM(reviews)` | Weights days by volume |
| Rates are 0 to 1, so 0.9 means 90% | Prevents a "0.9%" answer |
| Selling price means `product_price_history.average_price` | Not the product attribute history |

These match the dashboards, which use the same ratio-of-sums expressions. That consistency is one of the project's real strengths: one KPI, one formula, in the specification, the SQL, Genie, and the dashboards.

One measure is slightly off. `review_trend.average_score` is rounded to two decimals per day, so the weighted mean of rounded daily averages can drift by up to 0.005. The table already stores `score_1` to `score_5`, so the exact mean is available (F17):

```sql
SUM(score_1 + 2*score_2 + 3*score_3 + 4*score_4 + 5*score_5) / SUM(reviews)
```

## 4. Security

| Property | Detail |
| --- | --- |
| Data access | Genie runs SQL against Unity Catalog, so each user needs `SELECT` on the tables. A regional manager has no grant on `customer_rfm`, so RFM questions fail for that role |
| Person-level data | `customer_rfm` includes `customer_unique_id`, tagged `pii`. An analyst can ask Genie for lists of ids. That's within the analyst's grant, but consider exposing segment counts only |
| Customer geography | `customer_geo` isn't a data source, so Genie can't be asked about states or ZIP prefixes |
| Instructions | "Do not join" is guidance to the model, not a control. Grants are the control |

## 5. Evaluation: what exists and what's needed

### What exists

Five benchmark questions, and each is **word for word the same question, with the same SQL, as a trusted example** (F9). A run would mostly test whether Genie retrieves its own examples. Databricks recommends that most Genie agents include two to four phrasings of the same question, and allows up to 500 benchmark questions.

Databricks scores a Chat-mode benchmark **Good** when the SQL or result set matches the SQL answer (ignoring row order, with numbers rounding to the same four significant digits). It's **Bad** when the result is empty, errors, has extra columns, or returns a different single value. Anything else needs manual review.

### A benchmark set worth running

| Group | Example questions | Expected behaviour |
| --- | --- | --- |
| Paraphrases (2 to 4 per KPI) | "How much did we sell?", "Total merchandise sales?", "What's our OTD?" | Same SQL as the measure |
| Time windows | "Revenue in March 2018", "Monthly revenue trend" | Uses `sale_month` or a date filter |
| Traps | "Average on-time rate across sellers", "Revenue including shipping", "Average review score" | Ratio of sums. Gross revenue when freight is mentioned. Weighted mean |
| Segment questions | "How many Champions?", "Repeat rate among big spenders" | Uses `rfm_segment`, the repeat filter |
| Ambiguity | "How are we doing?" | A clarifying question, not a guess |
| Out of scope | "Which ZIP codes buy most?", "Join reviews to sellers" | Declines or explains |
| Role checks | The same RFM question as analyst and as regional manager | Answer, then a permission error |

Track the Good rate per group over time, keep the SQL answers under 5,000 rows or ordered (Databricks notes larger unordered results can be scored Bad), and re-run the benchmarks after every change to instructions or gold SQL.

### Agent mode

Databricks' Agent mode (formerly Research Agent) breaks a complex question into several queries and returns a report with citations. It's slower, and its benchmarks are graded by an LLM judge against optional evaluation notes. Nothing in RetailPulse configures or tests it. It's the natural fit for questions like "Why did revenue drop in November?", but only after Chat-mode accuracy is measured.

## 6. Making it better

1. Write the benchmark set in §5 and record the first run's results as evidence.
2. Fix the review score measure to use the score counts.
3. Add the sample question "Which RFM segment has the most customers?" as a trusted example. It's suggested to users but has no SQL.
4. Add a monthly gold view (or a metric view) so time questions don't depend on Genie's date logic.
5. Watch the 2X-Small warehouse: Genie and the four dashboards share it on Free Edition.

## 7. Findings

| ID | Severity | Finding |
| --- | --- | --- |
| F4 | High | The agent has never been deployed or asked a question |
| F9 | Medium | Benchmarks repeat the trusted examples exactly, one phrasing each. No paraphrases, traps, or out-of-scope questions |
| F17 | Low | The review score measure weights rounded daily averages. The exact mean is available from score counts |
