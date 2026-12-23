import { useState } from "react";
import { dashboards, genieQuestions, nav, quirks } from "./data";

const line = [12, 18, 14, 22, 19, 28, 24, 31, 27, 36, 33, 41];
const bars = [64, 40, 52, 28, 46, 22];
const segments = ["Champions", "Loyal", "Core", "At risk", "Recent", "Hibernating"];

export function App() {
  const [menu, setMenu] = useState(false);
  const [question, setQuestion] = useState(0);
  const [board, setBoard] = useState(0);
  const active = genieQuestions[question];
  const dash = dashboards[board];

  return (
    <>
      <a className="skip" href="#problem">
        Skip to the case study
      </a>
      <header className="nav">
        <a className="mark" href="#top">
          <span className="mark-dot" />
          RetailPulse
        </a>
        <button
          className="menu"
          type="button"
          aria-expanded={menu}
          onClick={() => setMenu((open) => !open)}
        >
          {menu ? "Close" : "Sections"}
        </button>
        <nav className={menu ? "links open" : "links"} aria-label="Sections">
          {nav.map(([id, label]) => (
            <a key={id} href={`#${id}`} onClick={() => setMenu(false)}>
              {label}
            </a>
          ))}
        </nav>
      </header>

      <main id="top">
        <section className="hero">
          <div className="hero-copy">
            <p className="kicker">Case study · Databricks Free Edition</p>
            <h1>A governed lakehouse, told for the room that hires builders.</h1>
            <p className="lede">
              RetailPulse turns one Olist order snapshot into silver history, gold
              KPIs, a Genie space, and a daily job that checks its own answers.
              Written for Databricks recruiters, data engineering managers,
              analytics engineers, platform teams, and Gleafink.
            </p>
            <div className="hero-actions">
              <a className="button" href="#architecture">
                Walk the architecture
              </a>
              <a className="button quiet" href="#interview">
                Interview notes
              </a>
            </div>
            <ul className="pills">
              <li>One serverless pipeline</li>
              <li>AUTO CDC</li>
              <li>Unity Catalog masks</li>
              <li>Genie trusted SQL</li>
            </ul>
          </div>
          <Medallion />
        </section>

        <section id="problem" className="band">
          <SectionHead
            index="01"
            title="Business problem"
            text="Executives need revenue, delivery, reviews, and customer value from a public order history that was never modeled as a stream."
          />
          <div className="grid three">
            <Card title="The source is a snapshot">
              Each Olist order row is the latest status, plus the timestamps that
              prove earlier ones. The lakehouse has to recover the stream the
              file implies.
            </Card>
            <Card title="The platform is Free Edition">
              Serverless only. One active pipeline. No account API, no custom
              storage, no Lakeflow Connect CDC. The design had to fit that box.
            </Card>
            <Card title="The answers have to be governed">
              Revenue excludes freight. On-time is a date comparison. A regional
              manager sees one state. A missing role sees nothing.
            </Card>
          </div>
        </section>

        <section id="architecture" className="band">
          <SectionHead
            index="02"
            title="Architecture overview"
            text="Files land in Unity Catalog volumes. One Lakeflow pipeline publishes silver and gold. A job replays, refreshes, and checks."
          />
          <Lineage />
        </section>

        <section id="medallion" className="band">
          <SectionHead
            index="03"
            title="Medallion architecture"
            text="Bronze, silver, and gold share retailpulse_medallion. Free Edition allows one pipeline per type, so the layers are folders, not products."
          />
          <div className="grid three medal-cards">
            <Card kicker="Bronze" title="Land the file">
              Planned subject areas stay in the contract until a layout exists.
              The live ingest path is the replay volume, read as a typed stream.
            </Card>
            <Card kicker="Silver" title="Trust the row">
              Three rules, a quarantine table, SCD Type 1 for the current order,
              and SCD Type 2 for product category and weight.
            </Card>
            <Card kicker="Gold" title="Answer the question">
              Daily revenue, seller delivery, customer RFM, review trend, and
              observed selling price. Genie and four dashboards read only these.
            </Card>
          </div>
        </section>

        <section id="ingestion" className="band">
          <SectionHead
            index="04"
            title="Streaming ingestion"
            text="One snapshot row becomes the status events the row can prove. The pipeline streams the JSON batches. Arrival order is not business order."
          />
          <div className="split">
            <ol className="steps">
              <li>
                <strong>created</strong> always, at the purchase timestamp.
              </li>
              <li>
                <strong>approved, shipped, delivered</strong> only when that
                timestamp exists.
              </li>
              <li>
                The current status is always emitted. Intermediate statuses are
                not invented.
              </li>
              <li>
                <strong>event_id</strong> is UUID5 of order and status, so a
                replay is deterministic.
              </li>
            </ol>
            <div className="glass code">
              <p>batch_000001.json</p>
              <pre>{`{
  "batch_id": "000001",
  "source": "olist_orders_dataset",
  "event_count": 1000,
  "events": [ "...status events..." ]
}`}</pre>
            </div>
          </div>
        </section>

        <section id="autoloader" className="band">
          <SectionHead
            index="05"
            title="Auto Loader"
            text="Auto Loader is the usual Databricks answer for files landing in a volume. This project left it out on purpose."
          />
          <div className="grid two">
            <Card title="What the pipeline does instead">
              The replay task writes batch JSON. Lakeflow reads that directory
              with a typed stream and an explicit schema. No cloudFiles option,
              no file-notification queue, no schema inference.
            </Card>
            <Card title="What would change on a full workspace">
              Auto Loader would replace the directory scan and track new files.
              The event contract would stay. The daily job would stop full
              refreshing just to see rewritten names.
            </Card>
          </div>
          <p className="footnote">
            M1’s stop condition was explicit: no Auto Loader, no Lakeflow on the
            replay path. The pipeline starts after the batches exist.
          </p>
        </section>

        <section id="lakeflow" className="band">
          <SectionHead
            index="06"
            title="Lakeflow pipeline"
            text="retailpulse_medallion is serverless, channel CURRENT, and triggered. The daily cadence lives on the job, not a continuous pipeline."
          />
          <div className="glass flow-row">
            <FlowStep n="1" title="Replay" text="Replace batch JSON from the orders CSV." />
            <FlowStep n="2" title="Pipeline" text="Full refresh, because stable file names do not move a checkpoint." />
            <FlowStep n="3" title="Checks" text="Reconcile orders, validate revenue, record known quirks." />
          </div>
        </section>

        <section id="quality" className="band">
          <SectionHead
            index="07"
            title="Data quality"
            text="Python predicates and Spark expectations are the same three rules. A failing row is dropped from clean and kept in quarantine with the rule names."
          />
          <div className="grid three">
            <Card kicker="valid_order_id" title="32-character hex">
              Olist order keys only. A sample id such as order-delivered is
              quarantined.
            </Card>
            <Card kicker="known_status" title="Contract statuses">
              created through unavailable. The British spelling cancelled fails
              here and is tracked as a known quirk.
            </Card>
            <Card kicker="sensible_time" title="A bounded clock">
              Purchase sits in a known window. Event time cannot precede the
              purchase or lag it by more than 180 days.
            </Card>
          </div>
        </section>

        <section id="cdc" className="band">
          <SectionHead
            index="08"
            title="AUTO CDC"
            text="Sequence is business time, then a tie-break. A late event does not roll the current order backward."
          />
          <CdcTimeline />
        </section>

        <section id="silver" className="band">
          <SectionHead
            index="09"
            title="Silver layer"
            text="Four published tables. Clean and quarantine are streams. The current order is SCD Type 1. Product history is SCD Type 2."
          />
          <div className="table-wrap glass">
            <table>
              <thead>
                <tr>
                  <th>Table</th>
                  <th>Grain</th>
                  <th>Rule</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>order_events_clean</td>
                  <td>One event that passed every rule</td>
                  <td>expect_all_or_drop</td>
                </tr>
                <tr>
                  <td>order_events_quarantine</td>
                  <td>One event that failed</td>
                  <td>failed_rules is never empty</td>
                </tr>
                <tr>
                  <td>orders_current</td>
                  <td>One row per order</td>
                  <td>Sequence event_time, status_rank</td>
                </tr>
                <tr>
                  <td>products_history</td>
                  <td>One product version</td>
                  <td>Track category_name and weight_g</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <section id="gold" className="band">
          <SectionHead
            index="10"
            title="Gold layer"
            text="Five executive grains. The Python functions are the specification. The pipeline SQL is what the warehouse runs. Tests hold both to the same numbers."
          />
          <div className="grid kpi">
            <Kpi name="Revenue" text="Sum of item price. Freight sits beside revenue, not inside it." />
            <Kpi name="On-time rate" text="Delivery date on or before the estimate, as a ratio of sums." />
            <Kpi name="Late share" text="The complement. One delivered order counts once per seller." />
            <Kpi name="Repeat rate" text="People with two or more orders, over people with an order." />
            <Kpi name="Review score" text="Mean of 1–5, weighted across days by review count." />
          </div>
        </section>

        <section id="governance" className="band">
          <SectionHead
            index="11"
            title="Unity Catalog governance"
            text="customer_geo carries a row filter and a ZIP mask. Tags mark the person id and the prefix. Grants name three roles and nobody else."
          />
          <Governance />
        </section>

        <section id="genie" className="band">
          <SectionHead
            index="12"
            title="Genie agent"
            text="The space ships table descriptions, column synonyms, five trusted measures, and a benchmark question for each KPI. It does not join gold tables together."
          />
          <div className="genie">
            <div className="q-list" role="tablist" aria-label="Benchmark questions">
              {genieQuestions.map((item, index) => (
                <button
                  key={item.question}
                  type="button"
                  role="tab"
                  aria-selected={index === question}
                  className={index === question ? "on" : ""}
                  onClick={() => setQuestion(index)}
                >
                  {item.question}
                </button>
              ))}
            </div>
            <div className="glass genie-flow" aria-live="polite">
              <ol>
                <li>
                  <span>Question</span>
                  {active.question}
                </li>
                <li>
                  <span>Synonym</span>
                  {active.synonym}
                </li>
                <li>
                  <span>Trusted SQL</span>
                  <pre>{active.sql}</pre>
                </li>
                <li>
                  <span>Guard</span>
                  {active.note}
                </li>
              </ol>
            </div>
          </div>
        </section>

        <section id="dashboards" className="band">
          <SectionHead
            index="13"
            title="AI/BI dashboards"
            text="Four bundle dashboards. Queries use the bare table name. The bundle fills catalog and the gold schema. Numbers below show the shape of each board, not a production extract."
          />
          <Dashboard
            name={dash.name}
            source={dash.source}
            kpis={dash.kpis}
            chart={dash.chart}
            caption={dash.caption}
            board={board}
            onPick={setBoard}
          />
        </section>

        <section id="access" className="band">
          <SectionHead
            index="14"
            title="Access controls"
            text="Deny by default. principal_scope can carry a role when Free Edition cannot create account groups. Grants still use the three group names."
          />
          <div className="table-wrap glass">
            <table>
              <thead>
                <tr>
                  <th>Role</th>
                  <th>States</th>
                  <th>ZIP prefix</th>
                  <th>customer_rfm</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>Retail Admin</td>
                  <td>All</td>
                  <td>01310</td>
                  <td>Select</td>
                </tr>
                <tr>
                  <td>Analyst</td>
                  <td>All</td>
                  <td>01***</td>
                  <td>Select</td>
                </tr>
                <tr>
                  <td>Regional Manager</td>
                  <td>Assigned states</td>
                  <td>Clear inside those states</td>
                  <td>No select</td>
                </tr>
                <tr>
                  <td>Anyone else</td>
                  <td>No rows</td>
                  <td>*****</td>
                  <td>No select</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <section id="delivery" className="band">
          <SectionHead
            index="15"
            title="CI/CD"
            text="GitHub Actions runs pytest on pull requests and on main. A push to main deploys the prod bundle when a workspace host and personal access token are set."
          />
          <div className="grid two">
            <Card title="Pull request">
              Python 3.12. The suite covers replay, quality, CDC, gold math,
              governance, the job graph, and the workflow file.
            </Card>
            <Card title="Production deploy">
              databricks bundle validate, then deploy --target prod. Free Edition
              has no service principal, so the token is a workspace PAT. Missing
              credentials skip the deploy. Tests still have to pass.
            </Card>
          </div>
          <ul className="quirk-list">
            {quirks.map(([id, text]) => (
              <li key={id}>
                <code>{id}</code>
                <span>{text}</span>
              </li>
            ))}
          </ul>
        </section>

        <section id="metrics" className="band">
          <SectionHead
            index="16"
            title="Metrics"
            text="These are the engineering counts in the repo. Business totals stay in the warehouse, where the definitions can be queried."
          />
          <div className="grid metrics">
            <Metric n="1" label="Lakeflow pipeline" />
            <Metric n="3" label="Job tasks, in order" />
            <Metric n="4" label="Silver tables" />
            <Metric n="6" label="Gold tables, including geography" />
            <Metric n="5" label="Genie benchmark questions" />
            <Metric n="4" label="AI/BI dashboards" />
            <Metric n="3" label="Quality rules" />
            <Metric n="3" label="Access roles" />
          </div>
        </section>

        <section id="interview" className="band">
          <SectionHead
            index="17"
            title="Interview readiness"
            text="Six questions a Databricks interviewer can ask against this repo, with the answer the code supports."
          />
          <div className="faq">
            <Faq q="Why one pipeline?">
              Free Edition allows one active pipeline per type. Bronze, silver,
              and gold are libraries on retailpulse_medallion.
            </Faq>
            <Faq q="Why not Auto Loader?">
              The replay had to stay deterministic and local. The stream starts
              at the batch files. Auto Loader is the next step when file
              notification is available.
            </Faq>
            <Faq q="How does late data behave?">
              AUTO CDC sequences by event time, then rank. An older sequence does
              not replace orders_current. SCD2 opens a version only when
              category or weight changes.
            </Faq>
            <Faq q="Why not average the seller on-time rates?">
              A seller with one order would count as much as a seller with a
              thousand. The KPI is the ratio of sums.
            </Faq>
            <Faq q="Where does deny-by-default live?">
              In the row filter, the mask’s else branch, and the grant list.
              Unknown principals are absent from all three.
            </Faq>
            <Faq q="Why is the daily pipeline a full refresh?">
              Replay replaces batch_000001.json in place. A streaming checkpoint
              would ignore the new bytes. Full refresh reads the snapshot again.
            </Faq>
          </div>
        </section>

        <section id="lessons" className="band">
          <SectionHead
            index="18"
            title="Lessons learned"
            text="The constraints did more design work than the happy path."
          />
          <div className="grid three">
            <Card title="Checkpoints remember names">
              Replacing a file is not a new file. The job clears batches and
              full-refreshes, or the silver stream keeps yesterday.
            </Card>
            <Card title="Filters run as the owner on refresh">
              The governance script records the deploying user as retail admin
              so a refresh does not materialize an empty customer table.
            </Card>
            <Card title="Shared schemas are shared fate">
              silver, gold, and governance keep stable names on one workspace.
              Destroying dev or prod drops them both.
            </Card>
          </div>
        </section>

        <section id="roadmap" className="band">
          <SectionHead
            index="19"
            title="Roadmap"
            text="The contract already names the retail subjects that are not built yet."
          />
          <ol className="roadmap">
            <li>Land stores, products, inventory snapshots, and promotions.</li>
            <li>Publish store-day sales and the latest on-hand position.</li>
            <li>Move file discovery to Auto Loader when the workspace allows it.</li>
            <li>Replace the daily full refresh with an incremental replay.</li>
            <li>Create real account groups when an account console exists.</li>
          </ol>
        </section>
      </main>

      <footer>
        <p>RetailPulse Lakehouse · case study for the hiring conversation.</p>
        <p>Definitions live in the bundle. This page does not invent a production extract.</p>
      </footer>
    </>
  );
}

function SectionHead({ index, title, text }: { index: string; title: string; text: string }) {
  return (
    <div className="section-head">
      <p>{index}</p>
      <h2>{title}</h2>
      <p>{text}</p>
    </div>
  );
}

function Card({ kicker, title, children }: { kicker?: string; title: string; children: string }) {
  return (
    <article className="glass card">
      {kicker ? <p className="kicker">{kicker}</p> : null}
      <h3>{title}</h3>
      <p>{children}</p>
    </article>
  );
}

function Kpi({ name, text }: { name: string; text: string }) {
  return (
    <article className="glass kpi-card">
      <h3>{name}</h3>
      <p>{text}</p>
    </article>
  );
}

function Metric({ n, label }: { n: string; label: string }) {
  return (
    <article className="glass metric">
      <strong>{n}</strong>
      <span>{label}</span>
    </article>
  );
}

function Faq({ q, children }: { q: string; children: string }) {
  return (
    <details className="glass">
      <summary>{q}</summary>
      <p>{children}</p>
    </details>
  );
}

function FlowStep({ n, title, text }: { n: string; title: string; text: string }) {
  return (
    <article>
      <span>{n}</span>
      <h3>{title}</h3>
      <p>{text}</p>
    </article>
  );
}

function Medallion() {
  return (
    <div className="medallion" aria-hidden="true">
      <Layer tone="bronze" name="Bronze" detail="JSON batches" />
      <div className="stream">
        <i />
        <i />
        <i />
      </div>
      <Layer tone="silver" name="Silver" detail="Rules and CDC" />
      <div className="stream">
        <i />
        <i />
        <i />
      </div>
      <Layer tone="gold" name="Gold" detail="KPIs and Genie" />
    </div>
  );
}

function Layer({ tone, name, detail }: { tone: string; name: string; detail: string }) {
  return (
    <div className={`layer ${tone}`}>
      <strong>{name}</strong>
      <span>{detail}</span>
    </div>
  );
}

function Lineage() {
  const nodes = [
    "Orders CSV",
    "Replay",
    "Event batches",
    "Clean / quarantine",
    "Orders current",
    "Gold KPIs",
    "Genie and boards",
    "Check results",
  ];
  return (
    <ol className="lineage">
      {nodes.map((node) => (
        <li key={node}>{node}</li>
      ))}
    </ol>
  );
}

function CdcTimeline() {
  const events = [
    ["10:00", "delivered", "Arrives first. Sequence wins."],
    ["09:40", "shipped", "Arrives later. Older sequence is ignored."],
    ["11:05", "category", "Product weight changes. SCD2 opens a version."],
  ];
  return (
    <ol className="timeline">
      {events.map(([time, title, text]) => (
        <li key={time}>
          <time>{time}</time>
          <div className="glass">
            <h3>{title}</h3>
            <p>{text}</p>
          </div>
        </li>
      ))}
    </ol>
  );
}

function Governance() {
  return (
    <div className="gov">
      <article className="glass">
        <h3>Retail Admin</h3>
        <p>Every state. Full ZIP prefix.</p>
      </article>
      <article className="glass core">
        <h3>customer_geo</h3>
        <p>Row filter on state. Mask on the ZIP prefix. PII tags on the person and the prefix.</p>
      </article>
      <article className="glass">
        <h3>Analyst</h3>
        <p>Every state. First two ZIP characters.</p>
      </article>
      <article className="glass">
        <h3>Regional Manager</h3>
        <p>Assigned states only. Person-level RFM stays closed.</p>
      </article>
    </div>
  );
}

function Dashboard({
  name,
  source,
  kpis,
  chart,
  caption,
  board,
  onPick,
}: {
  name: string;
  source: string;
  kpis: readonly (readonly [string, string])[];
  chart: "line" | "bar";
  caption: string;
  board: number;
  onPick: (index: number) => void;
}) {
  const points = line
    .map((value, index) => `${index * 28 + 8},${110 - value * 2.2}`)
    .join(" ");
  return (
    <figure className="board">
      <div className="board-tabs" role="tablist" aria-label="Dashboards">
        {dashboards.map((item, index) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={index === board}
            className={index === board ? "on" : ""}
            onClick={() => onPick(index)}
          >
            {item.name}
          </button>
        ))}
      </div>
      <div className="glass screen">
        <header>
          <strong>{name}</strong>
          <span>{source}</span>
        </header>
        <div className="counters">
          {kpis.map(([label, detail]) => (
            <div key={label}>
              <span>{label}</span>
              <b>{detail}</b>
            </div>
          ))}
        </div>
        {chart === "line" ? (
          <svg viewBox="0 0 340 130" role="img" aria-label={caption}>
            <polyline points={points} />
          </svg>
        ) : (
          <div className="bars" aria-label={caption}>
            {(board === 3 ? segments : bars.map((_, index) => `S${index + 1}`)).map(
              (label, index) => (
                <div key={label}>
                  <span style={{ height: `${bars[index]}%` }} />
                  <em>{label}</em>
                </div>
              ),
            )}
          </div>
        )}
        <figcaption>{caption} Illustrative shape, not a warehouse extract.</figcaption>
      </div>
    </figure>
  );
}
