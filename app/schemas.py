from pydantic import BaseModel, ConfigDict, Field

from .models import Role, Unit


class OtpRequest(BaseModel):
    phone: str = Field(pattern=r"^\d{10}$")


class OtpVerify(OtpRequest):
    otp: str = Field(min_length=6, max_length=6)
    name: str = ""


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: Role


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    phone: str
    role: Role
    is_active: bool


class RoleChange(BaseModel):
    role: Role


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    brand: str = ""
    category_id: int
    description: str = ""
    size: str = ""
    unit: Unit = Unit.piece
    price: float = Field(gt=0)
    image_url: str = ""
    stock_qty: int = Field(default=0, ge=0)
    low_stock_limit: int = Field(default=5, ge=0)


class ProductOut(ProductIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    is_active: bool


class ProductView(ProductOut):
    """Product list/detail: public sale discount ke saath (sabko ek jaisa dikhta hai)."""
    sale_price: float | None = None
    discount_percent: float = 0
    discount_label: str = ""


class StockUpdate(BaseModel):
    stock_qty: int = Field(ge=0)


class PriceUpdate(BaseModel):
    price: float = Field(gt=0)