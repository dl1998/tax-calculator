"""Operations CRUD API and pages."""
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse

from app.models.schemas import OperationCreate, OperationResponse, OperationType, StockType
from app.services import storage
from app.services.nbp import fetch_rate
from app.services.tax import calculate_tax_for_year
from app.templates import templates

router = APIRouter()


async def _resolve_rate(data: OperationCreate) -> float | None:
    """Fetch NBP rate if currency_rate not provided."""
    if data.currency_rate is not None:
        return float(data.currency_rate)
    if data.currency.upper() == "PLN":
        return 1.0
    rate = await fetch_rate(data.currency, data.date)
    return float(rate) if rate is not None else None


def _ops_to_dict(ops: list) -> list[dict]:
    """Convert operations to dict format for tax service."""
    return [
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


def _get_year_end_date(year: int) -> date:
    """Return Dec 31 of year, or today if year is in the future."""
    from datetime import date as date_type

    today = date_type.today()
    year_end = date_type(year, 12, 31)
    return min(year_end, today)


@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, year: int | None = None):
    """Dashboard page with tax forecast and operations filtered by year."""
    from datetime import date as date_type

    current_year = date_type.today().year
    selected_year = year if year is not None else current_year

    ops = storage.list_operations()

    # Available years: from operations + current year
    years_from_ops = {o["date"].year if hasattr(o["date"], "year") else date.fromisoformat(str(o["date"])).year for o in ops}
    available_years = sorted(years_from_ops | {current_year}, reverse=True)

    # Filter operations by selected year
    ops_filtered = [o for o in ops if (o["date"].year if hasattr(o["date"], "year") else date.fromisoformat(str(o["date"])).year) == selected_year]

    # Tax forecast for selected year
    ops_dict = _ops_to_dict(ops)
    tax_forecast = calculate_tax_for_year(ops_dict, selected_year)

    ref_date = _get_year_end_date(selected_year)
    usd_rate = await fetch_rate("USD", ref_date)
    usd_rate_f = float(usd_rate) if usd_rate else None
    # Pre-compute USD equivalents to avoid Decimal/float issues in template
    total_income_usd = float(tax_forecast.total_income_pln / usd_rate) if usd_rate_f and usd_rate_f != 0 else None
    tax_usd = float(tax_forecast.tax_pln / usd_rate) if usd_rate_f and usd_rate_f != 0 else None

    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "operations": ops_filtered,
            "year": selected_year,
            "available_years": available_years,
            "tax_forecast": tax_forecast,
            "current_year": current_year,
            "usd_rate": usd_rate_f,
            "total_income_usd": total_income_usd,
            "tax_usd": tax_usd,
        },
    )


@router.get("/operations", response_class=RedirectResponse)
async def operations_redirect():
    """Redirect /operations to dashboard with current year."""
    from datetime import date as date_type

    return RedirectResponse(url=f"/?year={date_type.today().year}", status_code=302)


@router.get("/api/operations")
async def list_operations_api():
    """List all operations (JSON)."""
    ops = storage.list_operations()
    return [OperationResponse.model_validate(o) for o in ops]


@router.post("/api/operations", response_model=OperationResponse)
async def create_operation(data: OperationCreate):
    """Create a new operation (JSON body)."""
    rate = await _resolve_rate(data)
    if rate is None and data.currency != "PLN":
        raise HTTPException(
            400,
            f"Could not fetch NBP rate for {data.currency} on {data.date}. Provide currency_rate manually.",
        )
    rate_val = Decimal(str(rate)) if rate is not None else None
    if data.currency == "PLN":
        rate_val = Decimal(1)
    op = storage.create_operation(
        data,
        op_id=uuid4(),
        created_at=datetime.utcnow(),
        currency_rate=rate_val,
    )
    return OperationResponse.model_validate(op)


@router.post("/operations/{op_id}")
async def update_operation_form(request: Request, op_id: UUID):
    """Update operation from form (redirects to operations page)."""
    from datetime import date as date_type

    form = await request.form()
    op_type = form.get("type") or ""
    if not op_type:
        raise HTTPException(400, "Missing required field: type")
    data = OperationCreate(
        type=OperationType(op_type),
        stock_type=StockType(form.get("stock_type", "")),
        date=date_type.fromisoformat(form.get("date", "")),
        quantity=Decimal(form.get("quantity", "0")),
        price_per_stock=Decimal(form.get("price_per_stock", "0")),
        currency=form.get("currency") or "USD",
        currency_rate=Decimal(form["currency_rate"]) if form.get("currency_rate") else None,
        fee=Decimal(form["fee"]) if form.get("fee") else None,
    )
    rate = await _resolve_rate(data)
    if rate is None and data.currency != "PLN":
        raise HTTPException(
            400,
            f"Could not fetch NBP rate for {data.currency} on {data.date}. Provide currency_rate manually.",
        )
    rate_val = Decimal(str(rate)) if rate is not None else None
    if data.currency == "PLN":
        rate_val = Decimal(1)
    op = storage.update_operation(op_id, data, currency_rate=rate_val)
    if not op:
        raise HTTPException(404, "Operation not found")
    redirect_year = form.get("redirect_year")
    url = f"/?year={redirect_year}" if redirect_year else "/"
    return RedirectResponse(url=url, status_code=303)


def _parse_form_date(form) -> date:
    """Parse date from form: either full 'date' or year+month+day."""
    if form.get("date"):
        return date.fromisoformat(form.get("date"))
    year = int(form.get("year", 0))
    month = int(form.get("month", 1))
    day = int(form.get("day", 1))
    if not year:
        raise HTTPException(400, "Missing year (or date)")
    return date(year, month, day)


@router.post("/operations")
async def create_operation_form(request: Request):
    """Create operation from form (redirects to operations page)."""
    from datetime import date as date_type

    form = await request.form()
    op_type = form.get("type") or ""
    if not op_type:
        raise HTTPException(400, "Missing required field: type")
    op_date = _parse_form_date(form)
    data = OperationCreate(
        type=OperationType(op_type),
        stock_type=StockType(form.get("stock_type", "")),
        date=op_date,
        quantity=Decimal(form.get("quantity", "0")),
        price_per_stock=Decimal(form.get("price_per_stock", "0")),
        currency=form.get("currency") or "USD",
        currency_rate=Decimal(form["currency_rate"]) if form.get("currency_rate") else None,
        fee=Decimal(form["fee"]) if form.get("fee") else None,
    )
    rate = await _resolve_rate(data)
    if rate is None and data.currency != "PLN":
        raise HTTPException(
            400,
            f"Could not fetch NBP rate for {data.currency} on {data.date}. Provide currency_rate manually.",
        )
    rate_val = Decimal(str(rate)) if rate is not None else None
    if data.currency == "PLN":
        rate_val = Decimal(1)
    storage.create_operation(
        data,
        op_id=uuid4(),
        created_at=datetime.utcnow(),
        currency_rate=rate_val,
    )
    redirect_year = form.get("redirect_year")
    url = f"/?year={redirect_year}" if redirect_year else "/"
    return RedirectResponse(url=url, status_code=303)


@router.get("/api/operations/{op_id}", response_model=OperationResponse)
async def get_operation(op_id: UUID):
    """Get operation by ID."""
    op = storage.get_operation(op_id)
    if not op:
        raise HTTPException(404, "Operation not found")
    return OperationResponse.model_validate(op)


@router.put("/api/operations/{op_id}", response_model=OperationResponse)
async def update_operation(op_id: UUID, data: OperationCreate):
    """Update operation."""
    rate = await _resolve_rate(data)
    from decimal import Decimal

    rate_val = Decimal(str(rate)) if rate is not None else None
    if data.currency == "PLN":
        rate_val = Decimal(1)
    op = storage.update_operation(op_id, data, currency_rate=rate_val)
    if not op:
        raise HTTPException(404, "Operation not found")
    return OperationResponse.model_validate(op)


@router.delete("/api/operations/{op_id}")
async def delete_operation(op_id: UUID):
    """Delete operation."""
    if not storage.delete_operation(op_id):
        raise HTTPException(404, "Operation not found")
    return {"ok": True}
