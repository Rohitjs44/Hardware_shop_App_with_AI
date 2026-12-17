import enum
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Date, DateTime, Enum, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now():
    return datetime.now(timezone.utc)


class Role(str, enum.Enum):
    customer = "customer"
    owner = "owner"
    developer = "developer"


class Unit(str, enum.Enum):
    piece = "piece"
    meter = "meter"
    kg = "kg"
    box = "box"
    coil = "coil"


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), default="")
    phone: Mapped[str] = mapped_column(String(15), unique=True, index=True)
    role: Mapped[Role] = mapped_column(Enum(Role), default=Role.customer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    pin_hash: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    brand: Mapped[str] = mapped_column(String(100), default="")
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    description: Mapped[str] = mapped_column(Text, default="")
    size: Mapped[str] = mapped_column(String(60), default="")
    unit: Mapped[Unit] = mapped_column(Enum(Unit), default=Unit.piece)
    price: Mapped[float] = mapped_column(Float)
    image_url: Mapped[str] = mapped_column(String(500), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    stock_qty: Mapped[int] = mapped_column(Integer, default=0)
    low_stock_limit: Mapped[int] = mapped_column(Integer, default=5)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    category: Mapped[Category] = relationship()


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(60))
    entity: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[int] = mapped_column(Integer)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RequestStatus(str, enum.Enum):
    pending = "pending"
    accepted = "accepted"
    ready = "ready"
    delivered = "delivered"
    rejected = "rejected"
    cancelled = "cancelled"


class Request(Base):
    __tablename__ = "requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[RequestStatus] = mapped_column(Enum(RequestStatus), default=RequestStatus.pending)
    note: Mapped[str] = mapped_column(Text, default="")
    owner_note: Mapped[str] = mapped_column(Text, default="")
    gstin: Mapped[str] = mapped_column(String(15), default="")          # customer ka GST number (optional)
    bill_name: Mapped[str] = mapped_column(String(120), default="")     # bill pe firm/naam (optional)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    items: Mapped[list["RequestItem"]] = relationship(cascade="all, delete-orphan")


class RequestItem(Base):
    __tablename__ = "request_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("requests.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    qty: Mapped[int] = mapped_column(Integer)
    price_at_request: Mapped[float] = mapped_column(Float)   # us waqt ka price, baad mein nahi badlega
    mrp: Mapped[float] = mapped_column(Float, default=0)                 # discount se pehle ka price (0 = purani request)
    discount_percent: Mapped[float] = mapped_column(Float, default=0)
    discount_label: Mapped[str] = mapped_column(String(60), default="")
    product: Mapped[Product] = relationship()


class AiLog(Base):
    __tablename__ = "ai_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(20))
    tools_used: Mapped[list] = mapped_column(JSON, default=list)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    steps: Mapped[int] = mapped_column(Integer, default=0)        # model ko kitni baar call kiya
    model: Mapped[str] = mapped_column(String(60), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PendingAction(Base):
    """AI ka banaya hua kaam jo user ke Confirm dabane ka intezaar kar raha hai."""
    __tablename__ = "pending_actions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    tool: Mapped[str] = mapped_column(String(60))
    args: Mapped[dict] = mapped_column(JSON, default=dict)
    summary: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="pending")   # pending/done/cancelled/expired
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ShopProfile(Base):
    """Dukaan ki details (bill ke header ke liye). Hamesha ek hi row (id=1)."""
    __tablename__ = "shop_profile"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), default="Hardware Shop")
    address: Mapped[str] = mapped_column(Text, default="")
    phone: Mapped[str] = mapped_column(String(20), default="")
    gstin: Mapped[str] = mapped_column(String(15), default="")           # optional
    gst_percent: Mapped[float] = mapped_column(Float, default=0)         # 0 = GST nahi
    bill_prefix: Mapped[str] = mapped_column(String(6), default="HS")
    footer: Mapped[str] = mapped_column(String(200), default="Dhanyavaad! Phir padhariye.")
    default_format: Mapped[str] = mapped_column(String(12), default="a4")


class Bill(Base):
    __tablename__ = "bills"
    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("requests.id"), unique=True, index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    customer_name: Mapped[str] = mapped_column(String(120), default="")
    customer_phone: Mapped[str] = mapped_column(String(15), default="")
    customer_gstin: Mapped[str] = mapped_column(String(15), default="")
    customer_address: Mapped[str] = mapped_column(Text, default="")
    note: Mapped[str] = mapped_column(String(200), default="")
    shop_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)      # bill banate waqt ki shop details (baad mein nahi badlengi)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Discount(Base):
    """kind='public': sale/festival, sabko dikhta hai. kind='customer': khaas customer ke liye, sirf owner dekhta hai."""
    __tablename__ = "discounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), index=True)
    name: Mapped[str] = mapped_column(String(60))
    percent: Mapped[float] = mapped_column(Float)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    scope: Mapped[str] = mapped_column(String(10), default="all")        # all / category / product
    scope_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    starts_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    ends_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)