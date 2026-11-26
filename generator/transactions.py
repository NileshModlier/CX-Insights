"""Read Online Retail II transactions from CSV or Excel.

The loader keeps the UCI column layout. It does not clean returns into a
warehouse table and it does not drop cancellations. Callers decide which
rows are visible at a point in time.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

REQUIRED_HEADERS = {
    "invoice": "invoice",
    "stockcode": "stock_code",
    "description": "description",
    "quantity": "quantity",
    "invoicedate": "invoice_date",
    "price": "price",
    "customerid": "customer_id",
    "country": "country",
}

TIMESTAMP_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
    "%Y/%m/%d %H:%M:%S",
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %H:%M",
    "%m/%d/%Y %H:%M:%S",
    "%m/%d/%Y %H:%M",
)


class TransactionFileError(ValueError):
    """The file is not a readable Online Retail II extract."""


@dataclass(frozen=True)
class Line:
    invoice: str
    stock_code: str
    description: str
    quantity: int
    invoice_date: datetime
    price: float
    customer_id: str | None
    country: str
    source_row: int


@dataclass(frozen=True)
class Invoice:
    invoice: str
    timestamp: datetime
    customer_id: str | None
    country: str
    lines: tuple[Line, ...]

    @property
    def is_cancellation(self) -> bool:
        if self.invoice.upper().startswith("C"):
            return True
        quantities = [line.quantity for line in self.lines if line.quantity != 0]
        return bool(quantities) and all(quantity < 0 for quantity in quantities)

    @property
    def is_sales(self) -> bool:
        if self.invoice.upper().startswith("C"):
            return False
        return any(line.quantity > 0 for line in self.lines)


def parse_timestamp(value: object) -> datetime:
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    text = str(value).strip()
    if not text:
        raise TransactionFileError("invoice date is blank")
    for fmt in TIMESTAMP_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise TransactionFileError(f"unrecognised invoice date: {value!r}")


def format_timestamp(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S")


def _normalise_header(name: object) -> str:
    text = "" if name is None else str(name)
    return "".join(character for character in text.strip().lower() if character not in " _")


def _as_text_id(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, float):
        if value != value:  # NaN
            return None
        if value.is_integer():
            return str(int(value))
        return str(value).strip() or None
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        return None
    if text.endswith(".0") and text[:-2].lstrip("-").isdigit():
        return text[:-2]
    return text


def _as_int(value: object) -> int:
    if isinstance(value, bool) or value is None or str(value).strip() == "":
        raise TransactionFileError(f"quantity is missing or invalid: {value!r}")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    return int(float(str(value).strip()))


def _as_float(value: object) -> float:
    if isinstance(value, bool) or value is None or str(value).strip() == "":
        raise TransactionFileError(f"price is missing or invalid: {value!r}")
    return float(value)


def _map_headers(raw_headers: list[object]) -> dict[str, int]:
    positions: dict[str, int] = {}
    for index, header in enumerate(raw_headers):
        key = _normalise_header(header)
        if key in REQUIRED_HEADERS and key not in positions:
            positions[key] = index
    missing = [REQUIRED_HEADERS[key] for key in REQUIRED_HEADERS if key not in positions]
    if missing:
        readable = ", ".join(missing)
        raise TransactionFileError(
            "This file does not have the Online Retail II columns "
            f"({readable}). Online Retail I uses InvoiceNo and is not this source."
        )
    return positions


def _line_from_values(values: list[object], positions: dict[str, int], source_row: int) -> Line | None:
    if not values or all(cell is None or str(cell).strip() == "" for cell in values):
        return None

    def cell(name: str) -> object:
        index = positions[name]
        if index >= len(values):
            return None
        return values[index]

    invoice = _as_text_id(cell("invoice"))
    if invoice is None:
        raise TransactionFileError(f"row {source_row} has no invoice")
    try:
        invoice_date = parse_timestamp(cell("invoicedate"))
    except TransactionFileError as exc:
        raise TransactionFileError(f"row {source_row}: {exc}") from exc
    description = cell("description")
    description_text = "" if description is None else str(description).strip()
    if description_text.lower() == "nan":
        description_text = ""
    country = cell("country")
    try:
        return Line(
            invoice=invoice,
            stock_code=_as_text_id(cell("stockcode")) or "",
            description=description_text,
            quantity=_as_int(cell("quantity")),
            invoice_date=invoice_date,
            price=_as_float(cell("price")),
            customer_id=_as_text_id(cell("customerid")),
            country="" if country is None else str(country).strip(),
            source_row=source_row,
        )
    except TransactionFileError as exc:
        raise TransactionFileError(f"row {source_row}: {exc}") from exc


def _lines_from_rows(rows: list[list[object]], sheet_name: str) -> list[Line]:
    if not rows:
        return []
    try:
        positions = _map_headers(rows[0])
    except TransactionFileError as exc:
        raise TransactionFileError(f"sheet {sheet_name}: {exc}") from exc
    lines: list[Line] = []
    for offset, values in enumerate(rows[1:], start=2):
        line = _line_from_values(list(values), positions, offset)
        if line is not None:
            lines.append(line)
    return lines


def load_lines(path: Path) -> list[Line]:
    """Load every data line from a CSV file or from every sheet of a workbook."""
    path = Path(path)
    if not path.exists():
        raise TransactionFileError(f"transaction file not found: {path}")
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return _load_csv(path)
    if suffix in {".xlsx", ".xlsm"}:
        return _load_xlsx(path)
    raise TransactionFileError(
        f"unsupported transaction file type {suffix!r}. Use the UCI .xlsx workbook or a CSV with the same columns."
    )


def _load_csv(path: Path) -> list[Line]:
    import csv

    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = [list(row) for row in csv.reader(handle)]
    lines = _lines_from_rows(rows, path.name)
    if not lines:
        raise TransactionFileError(f"no transaction lines in {path}")
    return lines


def _load_xlsx(path: Path) -> list[Line]:
    try:
        import openpyxl
    except ImportError as exc:
        raise TransactionFileError(
            "Reading the Online Retail II workbook requires openpyxl. Install it with: pip install -r requirements.txt"
        ) from exc

    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        lines: list[Line] = []
        for sheet_name in workbook.sheetnames:
            sheet = workbook[sheet_name]
            rows = [list(row) for row in sheet.iter_rows(values_only=True)]
            if not rows or all(cell is None or str(cell).strip() == "" for cell in rows[0]):
                continue
            lines.extend(_lines_from_rows(rows, sheet_name))
    finally:
        workbook.close()
    if not lines:
        raise TransactionFileError(f"no transaction lines in {path}")
    return lines


def build_invoices(lines: list[Line]) -> list[Invoice]:
    """Collapse lines into invoices.

    The invoice timestamp is the latest line timestamp on that invoice.
    A later line cannot hide behind an earlier one when the snapshot cutoff
    is applied.
    """
    grouped: dict[str, list[Line]] = {}
    for line in lines:
        grouped.setdefault(line.invoice, []).append(line)

    invoices: list[Invoice] = []
    for invoice_id, group in grouped.items():
        customers = {line.customer_id for line in group}
        if len(customers) > 1:
            raise TransactionFileError(
                f"invoice {invoice_id} is linked to more than one customer id"
            )
        countries = {line.country for line in group if line.country}
        timestamp = max(line.invoice_date for line in group)
        invoices.append(
            Invoice(
                invoice=invoice_id,
                timestamp=timestamp,
                customer_id=next(iter(customers)),
                country=sorted(countries)[0] if countries else "",
                lines=tuple(sorted(group, key=lambda line: (line.stock_code, line.source_row))),
            )
        )
    invoices.sort(key=lambda invoice: (invoice.timestamp, invoice.invoice))
    return invoices


def load_invoices(path: Path) -> list[Invoice]:
    return build_invoices(load_lines(path))
