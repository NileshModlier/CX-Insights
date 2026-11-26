"""Local viewer for the five CX dashboards.

The Tableau workbook reads the same marts. This server is the view that can
be opened without Tableau Desktop.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from sqlalchemy import create_engine, text

from bi.metrics import churn_summary, survey_summary
from pipeline.settings import database_url

ROOT = Path(__file__).resolve().parent
PAGE = ROOT / "static" / "index.html"
SURVEY = "marts.mart_bi_survey"
CHURN = "marts.mart_bi_churn"


def create_server(port: int = 8765) -> ThreadingHTTPServer:
    engine = create_engine(database_url(), future=True)
    handler = _handler(engine)
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.engine = engine  # type: ignore[attr-defined]
    return server


def _handler(engine):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            path = urlparse(self.path)
            try:
                if path.path in {"/", "/index.html"}:
                    body = PAGE.read_bytes()
                    self._send(200, "text/html; charset=utf-8", body)
                    return
                if path.path == "/api/survey":
                    self._json(self._survey(parse_qs(path.query)))
                    return
                if path.path == "/api/churn":
                    self._json(self._churn(parse_qs(path.query)))
                    return
                if path.path == "/api/filters":
                    self._json(self._filters())
                    return
                self._send(404, "text/plain; charset=utf-8", b"Not found")
            except Exception as exc:
                message = str(exc).splitlines()[0]
                body = json.dumps({"error": message}).encode("utf-8")
                self._send(503, "application/json; charset=utf-8", body)

        def log_message(self, fmt: str, *args) -> None:
            return

        def _survey(self, query: dict[str, list[str]]) -> dict:
            rows = _rows(engine, SURVEY, "survey_month", query)
            return {"rows": rows, "summary": survey_summary(rows)}

        def _churn(self, query: dict[str, list[str]]) -> dict:
            rows = _rows(engine, CHURN, "score_month", query)
            model = _one(query, "model") or "logistic_regression"
            selected = [row for row in rows if row["model_name"] == model]
            return {"rows": selected, "summary": churn_summary(selected), "model": model}

        def _filters(self) -> dict:
            survey = _rows(engine, SURVEY, "survey_month", {})
            churn = _rows(engine, CHURN, "score_month", {})
            return {
                "country": _options(survey, churn, "country"),
                "touchpoint": _options(survey, churn, "touchpoint"),
                "month": sorted({row["survey_month"] for row in survey} | {row["score_month"] for row in churn}),
                "theme": _options(survey, churn, "theme"),
                "segment": _options(survey, churn, "customer_segment"),
                "model": sorted({row["model_name"] for row in churn}),
            }

        def _json(self, payload: dict) -> None:
            try:
                body = json.dumps(payload, default=_json_default).encode("utf-8")
            except Exception as exc:
                body = json.dumps({"error": str(exc)}).encode("utf-8")
                self._send(500, "application/json; charset=utf-8", body)
                return
            self._send(200, "application/json; charset=utf-8", body)

        def _send(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


def _rows(engine, table: str, month_column: str, query: dict[str, list[str]]) -> list[dict]:
    columns = {
        "country": "country",
        "touchpoint": "touchpoint",
        "month": month_column,
        "theme": "theme",
        "segment": "customer_segment",
    }
    clauses = []
    params = {}
    for key, column in columns.items():
        value = _one(query, key)
        if value:
            clauses.append(f"{column} = :{key}")
            params[key] = value
    where = f" where {' and '.join(clauses)}" if clauses else ""
    statement = text(f"select * from {table}{where} order by 1")
    try:
        with engine.connect() as connection:
            found = connection.execute(statement, params).mappings().all()
    except Exception as exc:
        raise RuntimeError(str(exc).splitlines()[0]) from exc
    return [dict(row) for row in found]


def _options(survey: list[dict], churn: list[dict], key: str) -> list[str]:
    return sorted({str(row[key]) for row in survey} | {str(row[key]) for row in churn})


def _one(query: dict[str, list[str]], key: str) -> str:
    values = query.get(key) or []
    return values[0].strip() if values else ""


def _json_default(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    raise TypeError(f"cannot encode {type(value).__name__}")
