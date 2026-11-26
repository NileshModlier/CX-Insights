"""Gold-set checks, review routing, schema validation, and theme metrics."""

from __future__ import annotations

import csv
import json
import unittest
from pathlib import Path

from generator.comments import TEMPLATES
from ml.themes.classify import classify_comment
from ml.themes.client import LlmClient
from ml.themes.evaluate import GOLD_PATH, evaluation_report
from ml.themes.metrics import cohens_kappa, percent_agreement, score_labels
from ml.themes.prompts import PROMPT_A, PROMPT_B
from ml.themes.review import PromptOutcome, decide, parse_model_output
from ml.themes.schema import CONFIDENCE_THRESHOLD, THEME_JSON_SCHEMA, THEMES, ThemeClassification
from pipeline.settings import ROOT
from pydantic import ValidationError

CLASSIFICATIONS = ROOT / "data" / "inbox" / "comment_classification.csv"
THRESHOLD_SQL = ROOT / "dbt" / "tests" / "assert_comment_theme_matches_seed.sql"


def _payload(theme: str, confidence: float, rationale: str = "The comment is about that subject.") -> str:
    return json.dumps({"theme": theme, "confidence": confidence, "rationale": rationale})


class ScriptedClient:
    def __init__(self, by_prompt: dict[str, str]) -> None:
        self.by_prompt = by_prompt
        self.model = "scripted"
        self.calls: list[str] = []

    def complete(self, prompt: str, comment: str) -> str:
        self.calls.append(comment)
        return self.by_prompt[prompt]


class ThemeMetricTests(unittest.TestCase):
    def test_hand_worked_precision_recall_and_macro_f1(self) -> None:
        report = score_labels(
            ["delivery", "delivery", "quality"],
            ["delivery", "quality", "quality"],
        )
        by_theme = {item.theme: item for item in report.per_class}
        self.assertAlmostEqual(by_theme["delivery"].precision, 1.0)
        self.assertAlmostEqual(by_theme["delivery"].recall, 0.5)
        self.assertAlmostEqual(by_theme["delivery"].f1, 2 / 3)
        self.assertAlmostEqual(by_theme["quality"].precision, 0.5)
        self.assertAlmostEqual(by_theme["quality"].recall, 1.0)
        self.assertAlmostEqual(by_theme["quality"].f1, 2 / 3)
        self.assertAlmostEqual(by_theme["support"].f1, 0.0)
        self.assertAlmostEqual(report.macro_f1, (4 / 3) / 7)
        self.assertAlmostEqual(report.accuracy, 2 / 3)

    def test_abstention_is_a_miss(self) -> None:
        report = score_labels(["returns"], [None])
        by_theme = {item.theme: item for item in report.per_class}
        self.assertEqual(by_theme["returns"].support, 1)
        self.assertEqual(by_theme["returns"].recall, 0.0)
        self.assertEqual(report.accuracy, 0.0)

    def test_agreement_and_kappa(self) -> None:
        left = ["delivery", "delivery", "quality"]
        right = ["delivery", "quality", "quality"]
        self.assertAlmostEqual(percent_agreement(left, right), 2 / 3)
        self.assertAlmostEqual(cohens_kappa(left, right), 0.4)
        self.assertEqual(percent_agreement(left, left), 1.0)
        self.assertEqual(cohens_kappa(left, left), 1.0)

    def test_gold_set_scored_against_itself_is_perfect(self) -> None:
        with GOLD_PATH.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        labels = [row["theme"] for row in rows]
        report = score_labels(labels, labels)
        self.assertEqual(report.macro_f1, 1.0)
        self.assertEqual(percent_agreement(labels, labels), 1.0)
        self.assertEqual(cohens_kappa(labels, labels), 1.0)
        report_text = evaluation_report(GOLD_PATH, GOLD_PATH)
        self.assertIn("macro_f1: 1.000000", report_text)
        self.assertIn("agreement: 1.000000", report_text)
        self.assertIn("kappa: 1.000000", report_text)


class GoldSetTests(unittest.TestCase):
    def test_gold_set_has_150_manual_labels(self) -> None:
        with GOLD_PATH.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 150)
        texts = [row["comment_text"].strip() for row in rows]
        self.assertEqual(len(set(texts)), 150)
        self.assertEqual([row["comment_id"] for row in rows], [f"G{number:03d}" for number in range(1, 151)])
        counts: dict[str, int] = {theme: 0 for theme in THEMES}
        for row in rows:
            self.assertIn(row["theme"], THEMES)
            counts[row["theme"]] += 1
            self.assertGreater(len(row["comment_text"].strip()), 10)
        self.assertEqual(counts, {
            "delivery": 22,
            "quality": 22,
            "value": 22,
            "support": 21,
            "website": 21,
            "returns": 21,
            "other": 21,
        })
        bank = {text for sentiments in TEMPLATES.values() for options in sentiments.values() for text in options}
        self.assertTrue(set(texts).isdisjoint(bank))


class ReviewTests(unittest.TestCase):
    def test_agreement_above_threshold_is_accepted(self) -> None:
        decision = decide(
            PromptOutcome("delivery", 0.95, None),
            PromptOutcome("delivery", 0.80, None),
            "scripted",
        )
        self.assertEqual(decision.review_status, "accepted")
        self.assertIsNone(decision.review_reason)
        self.assertEqual(decision.theme_code, "delivery")
        self.assertEqual(decision.confidence, 0.80)

    def test_prompt_disagreement_goes_to_review(self) -> None:
        decision = decide(
            PromptOutcome("delivery", 0.91, None),
            PromptOutcome("quality", 0.88, None),
            "scripted",
        )
        self.assertEqual(decision.review_status, "pending_review")
        self.assertEqual(decision.review_reason, "prompt_disagreement")
        self.assertIsNone(decision.theme_code)

    def test_low_confidence_goes_to_review_with_the_agreed_theme(self) -> None:
        decision = decide(
            PromptOutcome("support", 0.40, None),
            PromptOutcome("support", 0.90, None),
            "scripted",
        )
        self.assertEqual(decision.review_reason, "low_confidence")
        self.assertEqual(decision.theme_code, "support")
        self.assertLess(decision.confidence, CONFIDENCE_THRESHOLD)

    def test_invalid_schema_goes_to_review_without_a_theme(self) -> None:
        decision = decide(
            parse_model_output("{not json"),
            parse_model_output(_payload("website", 0.9)),
            "scripted",
        )
        self.assertEqual(decision.review_reason, "invalid_schema")
        self.assertIsNone(decision.theme_code)
        self.assertEqual(decision.prompt_b_theme, "website")

    def test_pydantic_rejects_unknown_theme_and_bad_confidence(self) -> None:
        with self.assertRaises(ValidationError):
            ThemeClassification.model_validate({"theme": "loyalty", "confidence": 0.9, "rationale": "seed theme"})
        with self.assertRaises(ValidationError):
            ThemeClassification.model_validate({"theme": "value", "confidence": 1.2, "rationale": "too sure"})
        with self.assertRaises(ValidationError):
            ThemeClassification.model_validate({"theme": "value", "confidence": 0.4, "rationale": "ok", "extra": 1})

    def test_blank_comment_is_low_confidence_and_does_not_call_the_model(self) -> None:
        class Exploding:
            model = "unused"

            def complete(self, prompt: str, comment: str) -> str:
                raise AssertionError("blank comments must not call the model")

        decision = classify_comment("   ", Exploding())  # type: ignore[arg-type]
        self.assertEqual(decision.theme_code, "other")
        self.assertEqual(decision.review_reason, "low_confidence")
        self.assertEqual(decision.confidence, 0.0)
        self.assertEqual(decision.model_name, "blank_comment")

    def test_classifier_uses_both_prompts(self) -> None:
        client = ScriptedClient({
            PROMPT_A: _payload("returns", 0.83),
            PROMPT_B: _payload("returns", 0.77),
        })
        decision = classify_comment("Please refund this order.", client)  # type: ignore[arg-type]
        self.assertEqual(decision.review_status, "accepted")
        self.assertEqual(decision.theme_code, "returns")
        self.assertEqual(decision.confidence, 0.77)
        self.assertEqual(client.calls, ["Please refund this order.", "Please refund this order."])

    def test_checked_in_fixture_matches_the_review_rules(self) -> None:
        with CLASSIFICATIONS.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(
            [row["response_id"] for row in rows],
            ["R_OIvGrv5iFlbCBFN", "R_siaOclRz3AwzKsb", "R_GFYGW2WmQzCudiH", "R_MtECqOxSF2O3GYR"],
        )
        for row in rows:
            if row["model_name"] == "blank_comment":
                decision = classify_comment("", ScriptedClient({}))  # type: ignore[arg-type]
            else:
                decision = decide(
                    PromptOutcome(row["prompt_a_theme"], float(row["prompt_a_confidence"]), None),
                    PromptOutcome(row["prompt_b_theme"], float(row["prompt_b_confidence"]), None),
                    row["model_name"],
                )
            self.assertEqual(decision.review_status, row["review_status"])
            self.assertEqual(decision.theme_code or "", row["theme_code"])
            self.assertEqual(decision.review_reason or "", row["review_reason"])
            self.assertAlmostEqual(decision.confidence, float(row["confidence"]))

    def test_warehouse_threshold_matches_the_python_constant(self) -> None:
        self.assertEqual(CONFIDENCE_THRESHOLD, 0.6)
        self.assertIn("0.6", THRESHOLD_SQL.read_text(encoding="utf-8"))


class StructuredOutputTests(unittest.TestCase):
    def test_request_uses_temperature_zero_and_the_json_schema(self) -> None:
        captured: list[dict] = []

        def transport(url: str, body: dict, headers: dict) -> str:
            captured.append({"url": url, "body": body, "headers": headers})
            content = _payload("website", 0.91)
            return json.dumps({"choices": [{"message": {"content": content}}]})

        client = LlmClient(transport, model="theme-test", api_key="test-key", url="https://example.test/v1/chat/completions")
        raw = client.complete(PROMPT_A, "The site would not load.")
        parsed = ThemeClassification.model_validate(json.loads(raw))
        self.assertEqual(parsed.theme, "website")
        self.assertEqual(len(captured), 1)
        body = captured[0]["body"]
        self.assertEqual(body["temperature"], 0)
        schema = body["response_format"]["json_schema"]
        self.assertEqual(schema["name"], "comment_theme")
        self.assertIs(schema["strict"], True)
        self.assertEqual(schema["schema"], THEME_JSON_SCHEMA)
        self.assertEqual(schema["schema"]["properties"]["theme"]["enum"], list(THEMES))
        self.assertEqual(captured[0]["headers"]["Authorization"], "Bearer test-key")
        self.assertEqual(body["messages"][0]["content"], PROMPT_A)
        self.assertEqual(body["messages"][1]["content"], "The site would not load.")


if __name__ == "__main__":
    unittest.main()
