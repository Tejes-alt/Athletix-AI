"""Security primitives: Argon2id password hashing, JWT access tokens, opaque hashed tokens, CSRF."""
import hashlib, hmac, re, secrets
from datetime import datetime, timedelta, timezone
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from app.core.config import get_settings

_ph = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
UPPER_RE = re.compile(r"[A-Z]")
LOWER_RE = re.compile(r"[a-z]")
DIGIT_RE = re.compile(r"\d")
SYMBOL_RE = re.compile(r"[^A-Za-z0-9\s]")


def normalize_email(email: str) -> str:
    val = (email or "").strip().lower()
    if not val or len(val) > 254 or not EMAIL_RE.fullmatch(val):
        raise ValueError("Please provide a valid email address")
    return val


def validate_password(password: str) -> None:
    if not password or len(password) < 10:
        raise ValueError("Password must be at least 10 characters long")
    if len(password) > 128:
        raise ValueError("Password must not exceed 128 characters")
    if not (UPPER_RE.search(password) and LOWER_RE.search(password) and DIGIT_RE.search(password) and SYMBOL_RE.search(password)):
        raise ValueError("Password must include uppercase, lowercase, a digit, and a symbol")


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError, ValueError):
        return False


def generate_opaque_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256((raw_token or "").encode("utf-8")).hexdigest()


def verify_csrf(cookie_token: str, header_token: str) -> bool:
    if not cookie_token or not header_token:
        return False
    return hmac.compare_digest(cookie_token.encode("utf-8"), header_token.encode("utf-8"))


def create_access_token(*, user_id: str, session_id: str, role: str, email: str) -> tuple[str, int]:
    s = get_settings()
    now = datetime.now(timezone.utc)
    expires_in = max(60, s.access_token_minutes * 60)
    payload = {
        "sub": user_id,
        "sid": session_id,
        "role": role,
        "email": email,
        "typ": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
        "jti": secrets.token_hex(12),
    }
    token = jwt.encode(payload, s.jwt_secret_key, algorithm="HS256")
    return token, expires_in


def decode_access_token(token: str) -> dict:
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret_key, algorithms=["HS256"])
    except jwt.ExpiredSignatureError as e:
        raise ValueError("Access token expired") from e
    except jwt.InvalidTokenError as e:
        raise ValueError("Invalid access token") from e
    if payload.get("typ") != "access" or not payload.get("sub") or not payload.get("sid"):
        raise ValueError("Invalid access token claims")
    return payload
