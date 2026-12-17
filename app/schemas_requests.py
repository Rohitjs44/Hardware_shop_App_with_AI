from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from .gst import clean_gstin

from .models import RequestStatus


class RequestItemIn(BaseModel):
    product_id: int
    qty: int = Field(ge=1, le=10000)


class RequestIn(BaseModel):
    note: str = Field(default="", max_length=500)
    items: list[RequestItemIn] = Field(min_length=1, max_length=50)
    gstin: str = ""                                    # optional: bill pe GST number chahiye to
    bill_name: str = Field(default="", max_length=120)  # optional: bill pe firm ka naam

    @field_validator("gstin")
    @classmethod
    def _gstin(cls, v):
        return clean_gstin(v)


class RequestItemOut(BaseModel):
    product_id: int
    product_name: str
    qty: int
    price_at_request: float
    mrp: float = 0
    discount_percent: float = 0
    discount_label: str = ""


class RequestOut(BaseModel):
    id: int
    customer_id: int
    status: RequestStatus
    note: str
    owner_note: str
    gstin: str = ""
    bill_name: str = ""
    created_at: datetime
    items: list[RequestItemOut]
    total: float


class StatusUpdate(BaseModel):
    status: RequestStatus
    owner_note: str = Field(default="", max_length=500)