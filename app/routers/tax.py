"""Tax report API and pages."""
from datetime import date

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.services import storage
from app.services.nbp import fetch_rate
from app.services.tax import calculate_tax_for_year
from app.templates import templates

router = APIRouter()


def _get_year_end_date(year: int) -> date:
    """Return Dec 31 of year, or today if year is in the future."""
    today = date.today()
    year_end = date(year, 12, 31)
    return min(year_end, today)


@router.get("/tax/{year}", response_class=HTMLResponse)
async def tax_report_page(request: Request, year: int):
    """Tax report page for a given year."""
    ops = storage.list_operations()
    # Convert to dict format for tax service (with string values for enums)
    ops_dict = []
    for o in ops:
        ops_dict.append({
            "id": str(o["id"]),
            "type": o["type"],
            "stock_type": o["stock_type"],
            "date": o["date"],
            "quantity": o["quantity"],
            "price_per_stock": o["price_per_stock"],
            "currency": o["currency"],
            "currency_rate": o["currency_rate"],
            "fee": o["fee"],
        })
    report = calculate_tax_for_year(ops_dict, year)
    ref_date = _get_year_end_date(year)
    usd_rate = await fetch_rate("USD", ref_date)
    usd_rate_f = float(usd_rate) if usd_rate else None
    total_income_usd = float(report.total_income_pln / usd_rate) if usd_rate_f and usd_rate_f != 0 else None
    tax_usd = float(report.tax_pln / usd_rate) if usd_rate_f and usd_rate_f != 0 else None
    return templates.TemplateResponse(
        "tax_report.html",
        {"request": request, "report": report, "year": year, "total_income_usd": total_income_usd, "tax_usd": tax_usd},
    )


@router.get("/api/tax/{year}")
async def tax_report_api(year: int):
    """Tax report for a given year (JSON)."""
    ops = storage.list_operations()
    ops_dict = [
        {
            "id": str(o["id"]),
            "type": o["type"],
            "stock_type": o["stock_type"],
            "date": o["date"],
            "quantity": o["quantity"],
            "price_per_stock": o["price_per_stock"],
            "currency": o["currency"],
            "currency_rate": o["currency_rate"],
            "fee": o["fee"],
        }
        for o in ops
    ]
    report = calculate_tax_for_year(ops_dict, year)
    ref_date = _get_year_end_date(year)
    usd_rate = await fetch_rate("USD", ref_date)
    usd_rate_val = float(usd_rate) if usd_rate else None
    return {
        "year": report.year,
        "total_income_pln": float(report.total_income_pln),
        "total_income_usd": float(report.total_income_pln / usd_rate_val) if usd_rate_val else None,
        "tax_pln": float(report.tax_pln),
        "tax_usd": float(report.tax_pln / usd_rate_val) if usd_rate_val else None,
        "sales": [
            {
                "date": s.date.isoformat(),
                "quantity": float(s.quantity),
                "proceeds_pln": float(s.proceeds_pln),
                "cost_basis_pln": float(s.cost_basis_pln),
                "fee_pln": float(s.fee_pln),
                "income_pln": float(s.income_pln),
                "tax_pln": float(s.tax_pln),
            }
            for s in report.sales
        ],
    }


@router.get("/nbp", response_class=HTMLResponse)
async def nbp_rates_page(request: Request, currency: str = "USD", start_date: str | None = None, end_date: str | None = None):
    """NBP currency rates page with date range picker."""
    from datetime import date as date_type

    from app.services.nbp import fetch_currencies, fetch_rates_range

    today = date_type.today()
    start = date_type.fromisoformat(start_date) if start_date else date_type(today.year, 1, 1)
    end = date_type.fromisoformat(end_date) if end_date else today
    if start > end:
        start, end = end, start

    currencies = await fetch_currencies()
    if not currencies:
        currencies = [
            {"code": "USD", "name": "dolar amerykański"},
            {"code": "EUR", "name": "euro"},
            {"code": "GBP", "name": "funt szterling"},
            {"code": "CHF", "name": "frank szwajcarski"},
        ]

    rates = []
    if start_date and end_date:
        rates = await fetch_rates_range(currency.upper(), start, end)

    return templates.TemplateResponse(
        "nbp_rates.html",
        {
            "request": request,
            "currency": currency.upper(),
            "currencies": currencies,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "rates": rates,
        },
    )


@router.get("/api/nbp/rates/{currency}/{start_date}/{end_date}")
async def get_nbp_rates_range(currency: str, start_date: str, end_date: str):
    """Fetch NBP rates for currency over date range (JSON)."""
    from app.services.nbp import fetch_rates_range

    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)
    rates = await fetch_rates_range(currency.upper(), start, end)
    return {"currency": currency, "start_date": start_date, "end_date": end_date, "rates": rates}


@router.get("/api/nbp/currencies")
async def get_nbp_currencies():
    """List currencies available in NBP Table A."""
    from app.services.nbp import fetch_currencies

    currencies = await fetch_currencies()
    return {"currencies": currencies}


@router.get("/api/nbp/rate/{currency}/{date_str}")
async def get_nbp_rate(currency: str, date_str: str):
    """Fetch NBP rate for currency on date."""
    from app.services.nbp import fetch_rate

    d = date.fromisoformat(date_str)
    rate = await fetch_rate(currency, d)
    if rate is None:
        from fastapi import HTTPException

        raise HTTPException(404, f"No rate found for {currency} on {date_str}")
    return {"currency": currency, "date": date_str, "rate": float(rate)}
