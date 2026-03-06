"""FIFO cost basis and PIT-38 tax calculation.

PIT-38 treatment by stock type:
- ESPP: Cost basis = purchase price (what you paid). Taxable = capital gain only (sell - buy - fee).
- RSU: Cost basis = 0 (employer-paid). Taxable = full proceeds (minus fee).
- STOCK: Cost basis = purchase price (you bought on market). Taxable = capital gain only (sell - buy - fee).
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.models.schemas import StockType

TAX_RATE = Decimal("0.19")


@dataclass
class Lot:
    """A purchase lot for FIFO matching."""

    date: date
    quantity: Decimal
    price_per_stock: Decimal
    currency_rate: Decimal
    stock_type: StockType
    op_id: str

    @property
    def cost_pln(self) -> Decimal:
        """Cost basis in PLN.

        ESPP/STOCK: quantity * price_per_stock * currency_rate (you paid for shares).
        RSU: 0 (employer-paid; full value taxable on sale).
        """
        if self.stock_type == StockType.RSU:
            return Decimal(0)
        return self.quantity * self.price_per_stock * self.currency_rate


@dataclass
class MatchedLot:
    """A lot matched to a sale."""

    quantity: Decimal
    cost_pln: Decimal
    lot_date: date
    stock_type: StockType


@dataclass
class SaleResult:
    """Result of processing a single sale."""

    date: date
    quantity: Decimal
    proceeds_pln: Decimal
    cost_basis_pln: Decimal
    fee_pln: Decimal
    income_pln: Decimal
    tax_pln: Decimal
    matched_lots: list[MatchedLot]


@dataclass
class YearTaxReport:
    """Tax report for a given year."""

    year: int
    total_income_pln: Decimal
    tax_pln: Decimal
    sales: list[SaleResult]


def _get_type_val(v) -> str:
    """Get string value from enum or string."""
    return v.value if hasattr(v, "value") else str(v)


def _to_date(d) -> date:
    """Convert to date."""
    return date.fromisoformat(d) if isinstance(d, str) else d


def _to_decimal(v) -> Decimal:
    """Convert to Decimal."""
    return Decimal(v) if v is not None else Decimal(0)


def calculate_tax_for_year(operations: list[dict], year: int) -> YearTaxReport:
    """
    Calculate PIT-38 tax for a given year using FIFO.

    Operations must have currency_rate set. Use NBP client to fetch missing rates first.
    Processes all sells chronologically to correctly consume lots from prior years.
    """
    # Build lots from all buys (any year), sorted by date
    lots: list[tuple[Lot, Decimal]] = []  # (lot, remaining_qty)
    for op in operations:
        if _get_type_val(op.get("type")) != "buy":
            continue
        rate = op.get("currency_rate")
        if rate is None:
            continue
        lots.append(
            (
                Lot(
                    date=_to_date(op["date"]),
                    quantity=_to_decimal(op["quantity"]),
                    price_per_stock=_to_decimal(op["price_per_stock"]),
                    currency_rate=_to_decimal(rate),
                    stock_type=op["stock_type"],
                    op_id=str(op["id"]),
                ),
                _to_decimal(op["quantity"]),
            )
        )
    lots.sort(key=lambda x: (x[0].date, x[0].op_id))

    # All sells sorted by date (must process chronologically for correct FIFO)
    all_sells = [
        op
        for op in operations
        if _get_type_val(op.get("type")) == "sell" and op.get("currency_rate") is not None
    ]
    all_sells.sort(key=lambda o: (_to_date(o["date"]), str(o.get("id", ""))))

    year_sales: list[SaleResult] = []

    for op in all_sells:
        sell_date = _to_date(op["date"])
        if sell_date.year != year:
            # Still consume lots for sells in other years
            sell_qty = _to_decimal(op["quantity"])
            rate = _to_decimal(op["currency_rate"])
            fee = _to_decimal(op.get("fee"))
            fee_pln = fee * rate
            _consume_lots(lots, sell_qty)
            continue

        sell_qty = _to_decimal(op["quantity"])
        rate = _to_decimal(op["currency_rate"])
        fee = _to_decimal(op.get("fee"))
        fee_pln = fee * rate
        proceeds_pln = sell_qty * _to_decimal(op["price_per_stock"]) * rate

        # FIFO match
        cost_basis, matched = _consume_lots(lots, sell_qty)
        income = proceeds_pln - cost_basis - fee_pln
        tax_pln = income * TAX_RATE if income > 0 else Decimal(0)

        year_sales.append(
            SaleResult(
                date=sell_date,
                quantity=sell_qty,
                proceeds_pln=proceeds_pln,
                cost_basis_pln=cost_basis,
                fee_pln=fee_pln,
                income_pln=income,
                tax_pln=tax_pln,
                matched_lots=matched,
            )
        )

    total_income = sum(s.income_pln for s in year_sales)
    tax = total_income * TAX_RATE if total_income > 0 else Decimal(0)

    return YearTaxReport(year=year, total_income_pln=total_income, tax_pln=tax, sales=year_sales)


def _consume_lots(
    lots: list[tuple[Lot, Decimal]], to_match: Decimal
) -> tuple[Decimal, list[MatchedLot]]:
    """Consume from lots (FIFO), return (cost_basis, matched_lots)."""
    cost_basis = Decimal(0)
    matched: list[MatchedLot] = []
    i = 0
    while i < len(lots) and to_match > 0:
        lot, rem = lots[i]
        if rem <= 0:
            i += 1
            continue
        take = min(to_match, rem)
        lot_cost = (take / lot.quantity) * lot.cost_pln if lot.quantity else Decimal(0)
        cost_basis += lot_cost
        matched.append(
            MatchedLot(
                quantity=take,
                cost_pln=lot_cost,
                lot_date=lot.date,
                stock_type=lot.stock_type,
            )
        )
        to_match -= take
        lots[i] = (lot, rem - take)
        if rem - take <= 0:
            i += 1
    return cost_basis, matched
