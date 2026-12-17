import hashlib
import os
import secrets
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import Role, User
from ..schemas import OtpRequest, OtpVerify, TokenOut, UserOut
from ..security import create_token, get_current_user

router = APIRouter(prefix="/auth", tags=["auth"])
_otps: dict[str, tuple[str, float]] = {}   # sirf AUTH_MODE=otp (testing) ke liye
_fails: dict[str, list[float]] = {}        # galat PIN ki ginti (phone ke hisaab se)
MAX_FAILS, LOCK_SECONDS = 5, 15 * 60
PBKDF2_ITER = 200_000


class RegisterIn(BaseModel):
    phone: str = Field(pattern=r"^\d{10}$")
    pin: str = Field(min_length=4, max_length=64)
    name: str = Field(default="", max_length=100)
    setup_code: str = Field(default="", max_length=100)


class LoginIn(BaseModel):
    phone: str = Field(pattern=r"^\d{10}$")
    pin: str = Field(min_length=1, max_length=64)


class ChangePinIn(BaseModel):
    old_pin: str = Field(min_length=1, max_length=64)
    new_pin: str = Field(min_length=4, max_length=64)


# ---------- helpers ----------
def _allow(kind: str):
    """kind = 'pin' ya 'otp'. AUTH_MODE=both mein dono chalte hain."""
    if settings.auth_mode not in (kind, "both"):
        raise HTTPException(404, "Ye login tareeka band hai")


def _sms_real() -> bool:
    return bool(settings.sms_webhook_url)


def _otp_on_screen() -> bool:
    """SMS service nahi hai, par DEBUG on hai: OTP response mein dikhta hai (sirf demo)."""
    return settings.debug and not _sms_real()


def _is_staff(db: Session, phone: str) -> bool:
    if _initial_role(phone) != Role.customer:
        return True
    u = db.scalar(select(User).where(User.phone == phone))
    return bool(u and u.role != Role.customer)


def _send_sms(phone: str, message: str) -> None:
    import httpx
    headers = {"Authorization": f"Bearer {settings.sms_webhook_token}"} if settings.sms_webhook_token else {}
    try:
        r = httpx.post(settings.sms_webhook_url, json={"phone": phone, "message": message}, headers=headers, timeout=10)
        r.raise_for_status()
    except Exception:
        raise HTTPException(502, "SMS nahi ja paya. Thodi der baad try karo ya PIN se login karo.")


def _developer_phone() -> str | None:
    """Developer sirf ek hota hai: .env ke DEVELOPER_PHONES ka pehla number."""
    phones = [p.strip() for p in settings.developer_phones.split(",") if p.strip()]
    return phones[0] if phones else None


def _initial_role(phone: str) -> Role:
    if phone == _developer_phone():
        return Role.developer
    if phone in [p.strip() for p in settings.owner_phones.split(",")]:
        return Role.owner
    return Role.customer


def _hash_pin(pin: str) -> str:
    salt = os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, PBKDF2_ITER)
    return f"pbkdf2${PBKDF2_ITER}${salt.hex()}${h.hex()}"


def _verify_pin(pin: str, stored: str) -> bool:
    try:
        _, it, salt, h = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), int(it))
        return secrets.compare_digest(calc.hex(), h)
    except Exception:
        return False


def _check_policy(staff: bool, pin: str):
    if staff:
        if len(pin) < 8:
            raise HTTPException(400, "Owner/developer ka password kam se kam 8 characters ka hona chahiye")
    elif not (pin.isdigit() and 4 <= len(pin) <= 6):
        raise HTTPException(400, "PIN 4 se 6 digit ka hona chahiye")


def _check_lock(phone: str):
    now = time.time()
    recent = [t for t in _fails.get(phone, []) if now - t < LOCK_SECONDS]
    _fails[phone] = recent
    if len(recent) >= MAX_FAILS:
        raise HTTPException(429, "Bahut galat koshish. 15 minute baad dobara try karo.")


# ---------- PIN login (production) ----------
@router.post("/register", response_model=TokenOut)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    """Naya account banao ya (PIN reset ke baad) PIN set karo. Owner/developer ke numbers ke liye setup code chahiye."""
    _allow("pin")
    want = _initial_role(body.phone)
    staff_phone = want != Role.customer
    user = db.scalar(select(User).where(User.phone == body.phone))
    if staff_phone:
        if not settings.staff_setup_code:
            raise HTTPException(503, "Server par STAFF_SETUP_CODE set nahi hai")
        if not secrets.compare_digest(body.setup_code, settings.staff_setup_code):
            raise HTTPException(403, "Setup code galat hai")
    elif user and user.pin_hash:
        raise HTTPException(409, "Ye number pehle se register hai. Login karo. PIN bhool gaye to shop se reset karwao.")
    _check_policy(staff_phone or (user is not None and user.role != Role.customer), body.pin)
    if not user:
        user = User(phone=body.phone, name=body.name, role=want)
        db.add(user)
    else:
        if body.name and not user.name:
            user.name = body.name
        if body.phone == _developer_phone():
            user.role = Role.developer
    user.pin_hash = _hash_pin(body.pin)
    db.commit()
    db.refresh(user)
    return TokenOut(access_token=create_token(user), role=user.role)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    _allow("pin")
    _check_lock(body.phone)
    user = db.scalar(select(User).where(User.phone == body.phone))
    if not (user and user.is_active and user.pin_hash and _verify_pin(body.pin, user.pin_hash)):
        _fails.setdefault(body.phone, []).append(time.time())
        raise HTTPException(401, "Phone ya PIN galat hai. Pehli baar ho to 'Naya account' se PIN banao.")
    _fails.pop(body.phone, None)
    if body.phone == _developer_phone() and user.role != Role.developer:
        user.role = Role.developer      # developer ka number hamesha developer hi rehta hai
        db.commit()
        db.refresh(user)
    return TokenOut(access_token=create_token(user), role=user.role)


@router.post("/change-pin")
def change_pin(body: ChangePinIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _allow("pin")
    if not user.pin_hash or not _verify_pin(body.old_pin, user.pin_hash):
        raise HTTPException(401, "Purana PIN galat hai")
    _check_policy(user.role != Role.customer, body.new_pin)
    user.pin_hash = _hash_pin(body.new_pin)
    db.commit()
    return {"ok": True}


# ---------- OTP login ----------
@router.post("/send-otp")
def send_otp(body: OtpRequest, db: Session = Depends(get_db)):
    _allow("otp")
    if not _sms_real() and not settings.debug:
        raise HTTPException(503, "SMS service abhi set nahi hai. PIN se login karo.")
    if _otp_on_screen() and not settings.allow_staff_otp_demo and _is_staff(db, body.phone):
        raise HTTPException(403, "Owner/developer PIN ya password se login karein")
    now = time.time()
    if _sms_real() and body.phone in _otps and now - (_otps[body.phone][1] - 300) < 30:
        raise HTTPException(429, "Thoda ruko, 30 second baad dobara OTP maangna")
    code = f"{secrets.randbelow(10**6):06d}"
    _otps[body.phone] = (code, now + 300)
    if _sms_real():
        _send_sms(body.phone, f"Hardware Shop OTP: {code}. 5 minute tak chalega. Kisi ko mat batana.")
        return {"sent": True}
    return {"sent": True, "otp": code}      # sirf DEBUG demo


@router.post("/verify-otp", response_model=TokenOut)
def verify_otp(body: OtpVerify, db: Session = Depends(get_db)):
    _allow("otp")
    _check_lock(body.phone)
    if _otp_on_screen() and not settings.allow_staff_otp_demo and _is_staff(db, body.phone):
        raise HTTPException(403, "Owner/developer PIN ya password se login karein")
    code, exp = _otps.get(body.phone, ("", 0))
    if not code or time.time() > exp or not secrets.compare_digest(code, body.otp):
        _fails.setdefault(body.phone, []).append(time.time())
        raise HTTPException(400, "OTP galat ya expire ho gaya")
    _otps.pop(body.phone, None)
    _fails.pop(body.phone, None)
    user = db.scalar(select(User).where(User.phone == body.phone))
    if not user:
        user = User(phone=body.phone, name=body.name, role=_initial_role(body.phone))
        db.add(user)
    elif body.phone == _developer_phone() and user.role != Role.developer:
        user.role = Role.developer
    db.commit()
    db.refresh(user)
    return TokenOut(access_token=create_token(user), role=user.role)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user