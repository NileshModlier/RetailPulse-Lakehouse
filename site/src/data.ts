export const nav = [
  ["problem", "Problem"],
  ["architecture", "Architecture"],
  ["medallion", "Medallion"],
  ["ingestion", "Ingestion"],
  ["quality", "Quality"],
  ["cdc", "CDC"],
  ["gold", "Gold"],
  ["governance", "Governance"],
  ["genie", "Genie"],
  ["dashboards", "Dashboards"],
  ["delivery", "CI/CD"],
  ["interview", "Interview"],
] as const;

export const genieQuestions = [
  {
    question: "What is total revenue?",
    synonym: "sales, merchandise revenue",
    sql: "SELECT SUM(revenue) AS revenue\nFROM gold.daily_sales",
    note: "Revenue is item price. Freight stays in its own column.",
  },
  {
    question: "What is the on-time rate?",
    synonym: "on time delivery, OTD",
    sql: "SELECT SUM(on_time_orders) / SUM(delivered_orders)\n  AS on_time_rate\nFROM gold.seller_delivery",
    note: "Ratio of sums. An average of seller rates would hide volume.",
  },
  {
    question: "What is the late share?",
    synonym: "late rate, delay share",
    sql: "SELECT SUM(late_orders) / SUM(delivered_orders)\n  AS late_share\nFROM gold.seller_delivery",
    note: "On-time rate and late share add to 1. Only delivered orders count.",
  },
  {
    question: "What is the repeat customer rate?",
    synonym: "repeat customer",
    sql: "SELECT SUM(CASE WHEN is_repeat THEN 1 ELSE 0 END)\n  / COUNT(*) AS repeat_customer_rate\nFROM gold.customer_rfm",
    note: "A person is customer_unique_id. Repeat means frequency of at least 2.",
  },
  {
    question: "What is the average review score?",
    synonym: "rating, customer satisfaction",
    sql: "SELECT SUM(average_score * reviews) / SUM(reviews)\n  AS average_review_score\nFROM gold.review_trend",
    note: "Each day is weighted by its review count. Scores are 1 through 5.",
  },
] as const;

export const dashboards = [
  {
    id: "revenue",
    name: "Revenue Analysis",
    source: "gold.daily_sales",
    kpis: [
      ["Revenue", "price, not freight"],
      ["Orders", "distinct saleable orders"],
      ["AOV", "revenue / orders"],
    ],
    chart: "line" as const,
    caption: "Daily merchandise revenue.",
  },
  {
    id: "delivery",
    name: "Delivery Analysis",
    source: "gold.seller_delivery",
    kpis: [
      ["On-time rate", "ratio of sums"],
      ["Late share", "after the estimate"],
      ["Delivered", "one outcome per seller"],
    ],
    chart: "bar" as const,
    caption: "Late share by seller.",
  },
  {
    id: "reviews",
    name: "Review Trends",
    source: "gold.review_trend",
    kpis: [
      ["Review score", "weighted mean"],
      ["Reviews", "scores 1 to 5"],
      ["Low-score share", "scores of 1 or 2"],
    ],
    chart: "line" as const,
    caption: "Daily average score.",
  },
  {
    id: "rfm",
    name: "RFM Segmentation",
    source: "gold.customer_rfm",
    kpis: [
      ["Repeat rate", "frequency ≥ 2"],
      ["Customers", "one person per row"],
      ["Champions", "R, F, and M at least 4"],
    ],
    chart: "bar" as const,
    caption: "Customers by segment.",
  },
] as const;

export const quirks = [
  ["cancelled_spelling", "British spelling is quarantined, not promoted."],
  ["missing_approval", "No approval timestamp means no approved event."],
  ["estimated_delivery_ignored", "The estimate is a promise, not a status."],
  ["no_invented_statuses", "Delivered orders do not gain invoiced or processing."],
  ["freight_excluded", "Freight is stored beside revenue, never inside it."],
  ["canceled_excluded", "Canceled and unavailable orders stay out of sales."],
] as const;
