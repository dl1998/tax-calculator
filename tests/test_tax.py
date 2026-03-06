"""Unit tests for ESPP, RSU, and STOCK tax calculation."""
from datetime import date
from decimal import Decimal

import pytest

from app.models.schemas import StockType
from app.services.tax import calculate_tax_for_year


def test_espp_cost_basis_gain_only():
    """ESPP: cost basis = purchase price; taxable = gain only (sell - buy)."""
    ops = [
        {
            "id": "1",
            "type": "buy",
            "stock_type": StockType.ESPP,
            "date": "2024-01-15",
            "quantity": 10,
            "price_per_stock": 50,
            "currency": "USD",
            "currency_rate": 4.0,
            "fee": None,
        },
        {
            "id": "2",
            "type": "sell",
            "stock_type": StockType.ESPP,
            "date": "2024-06-01",
            "quantity": 10,
            "price_per_stock": 80,
            "currency": "USD",
            "currency_rate": 4.0,
            "fee": None,
        },
    ]
    report = calculate_tax_for_year(ops, 2024)
    assert len(report.sales) == 1
    s = report.sales[0]
    assert s.proceeds_pln == Decimal("3200")  # 10 * 80 * 4
    assert s.cost_basis_pln == Decimal("2000")  # 10 * 50 * 4
    assert s.income_pln == Decimal("1200")  # 3200 - 2000
    assert report.total_income_pln == Decimal("1200")
    assert report.tax_pln == Decimal("228")  # 1200 * 0.19


def test_stock_cost_basis_gain_only():
    """STOCK (market purchase): cost basis = purchase price; taxable = gain only (same as ESPP)."""
    ops = [
        {
            "id": "1",
            "type": "buy",
            "stock_type": StockType.STOCK,
            "date": "2024-01-15",
            "quantity": 10,
            "price_per_stock": 50,
            "currency": "USD",
            "currency_rate": 4.0,
            "fee": None,
        },
        {
            "id": "2",
            "type": "sell",
            "stock_type": StockType.STOCK,
            "date": "2024-06-01",
            "quantity": 10,
            "price_per_stock": 80,
            "currency": "USD",
            "currency_rate": 4.0,
            "fee": None,
        },
    ]
    report = calculate_tax_for_year(ops, 2024)
    assert len(report.sales) == 1
    s = report.sales[0]
    assert s.proceeds_pln == Decimal("3200")  # 10 * 80 * 4
    assert s.cost_basis_pln == Decimal("2000")  # 10 * 50 * 4
    assert s.income_pln == Decimal("1200")  # 3200 - 2000
    assert report.total_income_pln == Decimal("1200")
    assert report.tax_pln == Decimal("228")  # 1200 * 0.19


def test_rsu_cost_basis_zero_full_proceeds():
    """RSU: cost basis = 0; taxable = full sale value."""
    ops = [
        {
            "id": "1",
            "type": "buy",
            "stock_type": StockType.RSU,
            "date": "2024-01-15",
            "quantity": 10,
            "price_per_stock": 50,
            "currency": "USD",
            "currency_rate": 4.0,
            "fee": None,
        },
        {
            "id": "2",
            "type": "sell",
            "stock_type": StockType.RSU,
            "date": "2024-06-01",
            "quantity": 10,
            "price_per_stock": 80,
            "currency": "USD",
            "currency_rate": 4.0,
            "fee": None,
        },
    ]
    report = calculate_tax_for_year(ops, 2024)
    assert len(report.sales) == 1
    s = report.sales[0]
    assert s.proceeds_pln == Decimal("3200")  # 10 * 80 * 4
    assert s.cost_basis_pln == Decimal("0")  # RSU employer-paid
    assert s.income_pln == Decimal("3200")  # full proceeds
    assert report.total_income_pln == Decimal("3200")
    assert report.tax_pln == Decimal("608")  # 3200 * 0.19


def test_mixed_fifo_espp_then_rsu():
    """Mixed FIFO: ESPP buy then RSU buy, sell both → correct cost basis per lot type."""
    ops = [
        {
            "id": "1",
            "type": "buy",
            "stock_type": StockType.ESPP,
            "date": "2024-01-15",
            "quantity": 5,
            "price_per_stock": 50,
            "currency": "USD",
            "currency_rate": 4.0,
            "fee": None,
        },
        {
            "id": "2",
            "type": "buy",
            "stock_type": StockType.RSU,
            "date": "2024-02-01",
            "quantity": 5,
            "price_per_stock": 55,
            "currency": "USD",
            "currency_rate": 4.0,
            "fee": None,
        },
        {
            "id": "3",
            "type": "sell",
            "stock_type": StockType.ESPP,
            "date": "2024-06-01",
            "quantity": 10,
            "price_per_stock": 80,
            "currency": "USD",
            "currency_rate": 4.0,
            "fee": None,
        },
    ]
    report = calculate_tax_for_year(ops, 2024)
    assert len(report.sales) == 1
    s = report.sales[0]
    # FIFO: 5 ESPP @ 50*4 = 1000 PLN, then 5 RSU @ 0 = 0 PLN
    assert s.cost_basis_pln == Decimal("1000")
    assert s.proceeds_pln == Decimal("3200")  # 10 * 80 * 4
    assert s.income_pln == Decimal("2200")  # 3200 - 1000
    assert len(s.matched_lots) == 2
    assert s.matched_lots[0].stock_type == StockType.ESPP
    assert s.matched_lots[0].cost_pln == Decimal("1000")
    assert s.matched_lots[1].stock_type == StockType.RSU
    assert s.matched_lots[1].cost_pln == Decimal("0")
