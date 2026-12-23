"""Daily review volume and average score."""

from pyspark import pipelines as dp

from retailpulse.gold_sql import REVIEW_TREND_SQL


@dp.materialized_view(
    name="gold.review_trend",
    comment=(
        "One row per review date. Scores outside 1 through 5 are excluded. "
        "average_score is the mean score that day."
    ),
)
def review_trend():
    return spark.sql(REVIEW_TREND_SQL)  # noqa: F821
