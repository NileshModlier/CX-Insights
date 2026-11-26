"""NPS math for the dashboards."""

from __future__ import annotations

import unittest

from bi.metrics import mean, nps, survey_summary


class DashboardMetricTests(unittest.TestCase):
    def test_fixture_nps_is_negative_twenty_five(self) -> None:
        self.assertEqual(nps([8, 6, 8, 8]), -25)
        self.assertEqual(nps([9, 7, 6]), 0)
        self.assertIsNone(nps([]))

    def test_csat_mean(self) -> None:
        self.assertEqual(mean([4, 3, 4, 4]), 3.75)

    def test_summary_uses_the_filtered_rows_only(self) -> None:
        rows = [
            {
                "nps": 6,
                "csat": 3,
                "customer_segment": "Detractor",
                "theme": "delivery",
                "touchpoint": "Delivery",
                "survey_month": "2010-05",
                "delivery_rating": 3,
                "product_quality": 3,
                "value_for_money": 4,
                "support_quality": 3,
                "website_experience": 4,
                "review_status": "accepted",
            }
        ]
        summary = survey_summary(rows)
        self.assertEqual(summary["responses"], 1)
        self.assertEqual(summary["nps"], -100)
        self.assertEqual(summary["csat"], 3)
        self.assertEqual(summary["drivers"]["delivery"], 3)


if __name__ == "__main__":
    unittest.main()
