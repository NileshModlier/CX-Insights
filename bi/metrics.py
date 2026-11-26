"""Dashboard measures computed from the BI marts."""

from __future__ import annotations


def nps(scores: list[int]) -> float | None:
    if not scores:
        return None
    promoters = sum(score >= 9 for score in scores)
    detractors = sum(score <= 6 for score in scores)
    return (promoters - detractors) / len(scores) * 100


def mean(values: list[float]) -> float | None:
    if not values:
        return None
    return sum(values) / len(values)


def counts(rows: list[dict], key: str) -> list[dict]:
    totals: dict[str, int] = {}
    for row in rows:
        label = str(row[key])
        totals[label] = totals.get(label, 0) + 1
    return [{"label": label, "count": totals[label]} for label in sorted(totals)]


def survey_summary(rows: list[dict]) -> dict:
    return {
        "responses": len(rows),
        "nps": nps([int(row["nps"]) for row in rows]),
        "csat": mean([float(row["csat"]) for row in rows]),
        "segments": counts(rows, "customer_segment"),
        "themes": counts(rows, "theme"),
        "touchpoints": counts(rows, "touchpoint"),
        "months": _month_nps(rows),
        "drivers": {
            "delivery": mean([float(row["delivery_rating"]) for row in rows]),
            "quality": mean([float(row["product_quality"]) for row in rows]),
            "value": mean([float(row["value_for_money"]) for row in rows]),
            "support": mean([float(row["support_quality"]) for row in rows]),
            "website": mean([float(row["website_experience"]) for row in rows]),
        },
        "review": counts(rows, "review_status"),
    }


def churn_summary(rows: list[dict]) -> dict:
    return {
        "scores": len(rows),
        "mean_probability": mean([float(row["churn_probability"]) for row in rows]),
        "models": counts(rows, "model_name"),
    }


def _month_nps(rows: list[dict]) -> list[dict]:
    grouped: dict[str, list[int]] = {}
    for row in rows:
        grouped.setdefault(str(row["survey_month"]), []).append(int(row["nps"]))
    return [
        {"label": month, "responses": len(scores), "nps": nps(scores)}
        for month, scores in sorted(grouped.items())
    ]
