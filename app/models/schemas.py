"""Pydantic schemas for operations and API."""
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class OperationType(str, Enum):
    BUY = "buy"
    SELL = "sell"


class StockType(str, Enum):
    ESPP = "ESPP"
    RSU = "RSU"
    STOCK = "STOCK"  # Regular market purchase (non-ESPP, non-RSU)


class OperationCreate(BaseModel):
    type: OperationType
    stock_type: StockType
    date: date
    quantity: Decimal = Field(..., gt=0)
    price_per_stock: Decimal = Field(..., ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    currency_rate: Optional[Decimal] = Field(default=None, ge=0)
    fee: Optional[Decimal] = Field(default=None, ge=0)

    model_config = {
        "json_schema_extra": {
            "example": {
                "type": "buy",
                "stock_type": "ESPP",
                "date": "2024-01-15",
                "quantity": 10,
                "price_per_stock": 50.00,
                "currency": "USD",
                "fee": 5.00,
            }
        }
    }


class OperationResponse(BaseModel):
    id: UUID
    type: OperationType
    stock_type: StockType
    date: date
    quantity: Decimal
    price_per_stock: Decimal
    currency: str
    currency_rate: Optional[Decimal]
    fee: Optional[Decimal]
    created_at: datetime

    model_config = {"from_attributes": True}
