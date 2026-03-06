"""JSON file storage for operations."""
import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from app.config import TRANSACTIONS_FILE
from app.models.schemas import OperationCreate, OperationType, StockType


def _serialize(obj):
    """Serialize objects for JSON."""
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, UUID):
        return str(obj)
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, (OperationType, StockType)):
        return obj.value
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


def _deserialize(obj):
    """Deserialize JSON values."""
    if isinstance(obj, dict):
        return {k: _deserialize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_deserialize(v) for v in obj]
    return obj


def _load() -> list[dict]:
    """Load all operations from JSON file."""
    if not TRANSACTIONS_FILE.exists():
        return []
    with open(TRANSACTIONS_FILE, encoding="utf-8") as f:
        data = json.load(f)
    return data.get("operations", [])


def _save(operations: list[dict]) -> None:
    """Save operations to JSON file."""
    with open(TRANSACTIONS_FILE, "w", encoding="utf-8") as f:
        json.dump({"operations": operations}, f, indent=2, default=_serialize)


def _op_to_dict(op: dict) -> dict:
    """Convert stored dict to response format with proper types. Handles legacy data missing currency/currency_rate."""
    return {
        "id": UUID(op["id"]),
        "type": OperationType(op["type"]),
        "stock_type": StockType(op["stock_type"]),
        "date": date.fromisoformat(op["date"]) if isinstance(op["date"], str) else op["date"],
        "quantity": Decimal(op["quantity"]),
        "price_per_stock": Decimal(op["price_per_stock"]),
        "currency": op.get("currency") or "USD",
        "currency_rate": Decimal(op["currency_rate"]) if op.get("currency_rate") else None,
        "fee": Decimal(op["fee"]) if op.get("fee") else None,
        "created_at": datetime.fromisoformat(op["created_at"]) if isinstance(op.get("created_at"), str) else (op.get("created_at") or datetime.utcnow()),
    }


def list_operations() -> list[dict]:
    """List all operations, sorted by date ascending."""
    ops = _load()
    return sorted(
        [_op_to_dict(o) for o in ops],
        key=lambda x: (x["date"], x["created_at"]),
    )


def get_operation(op_id: UUID) -> dict | None:
    """Get a single operation by ID."""
    ops = _load()
    for o in ops:
        if o["id"] == str(op_id):
            return _op_to_dict(o)
    return None


def create_operation(data: OperationCreate, op_id: UUID, created_at: datetime, currency_rate: Decimal | None = None) -> dict:
    """Create a new operation."""
    ops = _load()
    rate = currency_rate if currency_rate is not None else data.currency_rate
    op = {
        "id": str(op_id),
        "type": data.type.value,
        "stock_type": data.stock_type.value,
        "date": data.date.isoformat(),
        "quantity": str(data.quantity),
        "price_per_stock": str(data.price_per_stock),
        "currency": data.currency,
        "currency_rate": str(rate) if rate is not None else None,
        "fee": str(data.fee) if data.fee is not None else None,
        "created_at": created_at.isoformat(),
    }
    ops.append(op)
    _save(ops)
    return _op_to_dict(op)


def update_operation(op_id: UUID, data: OperationCreate, currency_rate: Decimal | None = None) -> dict | None:
    """Update an existing operation."""
    ops = _load()
    for i, o in enumerate(ops):
        if o["id"] == str(op_id):
            rate = currency_rate if currency_rate is not None else data.currency_rate
            ops[i] = {
                "id": o["id"],
                "type": data.type.value,
                "stock_type": data.stock_type.value,
                "date": data.date.isoformat(),
                "quantity": str(data.quantity),
                "price_per_stock": str(data.price_per_stock),
                "currency": data.currency,
                "currency_rate": str(rate) if rate is not None else None,
                "fee": str(data.fee) if data.fee is not None else None,
                "created_at": o["created_at"],
            }
            _save(ops)
            return _op_to_dict(ops[i])
    return None


def delete_operation(op_id: UUID) -> bool:
    """Delete an operation by ID."""
    ops = _load()
    for i, o in enumerate(ops):
        if o["id"] == str(op_id):
            ops.pop(i)
            _save(ops)
            return True
    return False
