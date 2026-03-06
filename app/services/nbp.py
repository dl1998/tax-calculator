"""NBP API client for currency exchange rates."""
from datetime import date, timedelta

import httpx
from decimal import Decimal

NBP_BASE = "https://api.nbp.pl/api/exchangerates/rates/a"
NBP_TABLES_A = "https://api.nbp.pl/api/exchangerates/tables/a/"
MAX_FALLBACK_DAYS = 5


async def fetch_currencies() -> list[dict]:
    """Fetch list of currencies from NBP Table A. Returns [{"code": "USD", "name": "dolar amerykański"}, ...]."""
    async with httpx.AsyncClient() as client:
        resp = await client.get(NBP_TABLES_A, params={"format": "json"})
        if resp.status_code != 200:
            return []
        data = resp.json()
        rates = data[0].get("rates", []) if isinstance(data, list) and data else []
        return [{"code": r.get("code"), "name": r.get("currency", "")} for r in rates if r.get("code")]


async def fetch_rates_range(
    currency: str, start_date: date, end_date: date
) -> list[dict]:
    """
    Fetch NBP Table A exchange rates for currency to PLN over a date range.

    Returns list of {"date": "YYYY-MM-DD", "rate": float}.
    """
    if start_date > end_date:
        return []
    url = f"{NBP_BASE}/{currency.upper()}/{start_date.isoformat()}/{end_date.isoformat()}/"
    async with httpx.AsyncClient() as client:
        resp = await client.get(url, params={"format": "json"})
        if resp.status_code != 200:
            return []
        data = resp.json()
        rates = data.get("rates", [])
        return [
            {"date": r.get("effectiveDate", ""), "rate": float(r.get("mid", 0))}
            for r in rates
            if r.get("effectiveDate") and r.get("mid") is not None
        ]


async def fetch_rate(currency: str, target_date: date) -> Decimal | None:
    """
    Fetch NBP Table A (average) exchange rate for currency to PLN.

    If the date falls on weekend/holiday (404), tries previous days up to MAX_FALLBACK_DAYS.
    """
    for offset in range(MAX_FALLBACK_DAYS):
        try_date = target_date - timedelta(days=offset)
        url = f"{NBP_BASE}/{currency.upper()}/{try_date.isoformat()}/"
        async with httpx.AsyncClient() as client:
            resp = await client.get(url, params={"format": "json"})
            if resp.status_code == 200:
                data = resp.json()
                rates = data.get("rates", [])
                if rates:
                    mid = rates[0].get("mid")
                    if mid is not None:
                        return Decimal(str(mid))
            elif resp.status_code != 404:
                resp.raise_for_status()
    return None
