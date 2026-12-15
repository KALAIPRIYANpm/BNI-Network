"""Authentication: phone OTP for members, email + password for admins, bearer tokens."""
import functools
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import urllib.request
from datetime import datetime, timedelta, timezone

from flask import Blueprint, current_app, g, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash

from .db import audit, execute, get_db, one
from .errors import ApiError

bp = Blueprint("auth", __name__, url_prefix="/api/auth")
log = logging.getLogger(__name__)

TOKEN_MAX_AGE = 60 * 60 * 24 * 30      # 30 days
OTP_TTL_MINUTES = 10
OTP_MAX_ATTEMPTS = 5
ADMIN_ROLES = ("super_admin", "partner", "chapter_leader")


def normalize_phone(raw):
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 10:
        digits = "91" + digits
    if len(digits) < 11 or len(digits) > 13:
        raise ApiError("Enter a valid mobile number", 400)
    return "+" + digits


def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="auth-token")


def issue_token(user):
    return _serializer().dumps({"uid": user["id"], "v": user["token_version"]})


def _hash_code(phone, code):
    key = current_app.config["SECRET_KEY"].encode()
    return hmac.new(key, f"{phone}:{code}".encode(), hashlib.sha256).hexdigest()


def send_sms(phone, message):
    """Send an SMS through MSG91 when configured; otherwise log it (development)."""
    authkey = os.environ.get("MSG91_AUTH_KEY")
    template = os.environ.get("MSG91_OTP_TEMPLATE_ID")
    if not (authkey and template):
        log.warning("SMS not configured. Message to %s: %s", phone, message)
        return False
    code = re.search(r"\d{6}", message).group(0)
    body = json.dumps({"template_id": template, "mobile": phone.lstrip("+"), "otp": code}).encode()
    req = urllib.request.Request(
        "https://control.msg91.com/api/v5/otp", data=body,
        headers={"authkey": authkey, "Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return 200 <= resp.status < 300
    except Exception:  # pragma: no cover - network failure path
        log.exception("SMS sending failed")
        return False


def current_user():
    return g.get("user")


def _load_user_from_token():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    try:
        data = _serializer().loads(header[7:], max_age=TOKEN_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None
    user = one("SELECT * FROM users WHERE id = ?", (data.get("uid"),))
    if not user or user["status"] != "active" or user["token_version"] != data.get("v"):
        return None
    return user


def login_required(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        user = _load_user_from_token()
        if not user:
            raise ApiError("Please log in again", 401)
        g.user = user
        return fn(*args, **kwargs)
    return wrapper


def roles_required(*roles):
    def decorator(fn):
        @functools.wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            if g.user["role"] not in roles:
                raise ApiError("You don't have access to this", 403)
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def public_user(u):
    """Fields safe to return about a user."""
    if not u:
        return None
    hidden = {"password_hash", "token_version"}
    return {k: v for k, v in u.items() if k not in hidden}


@bp.post("/otp/request")
def otp_request():
    phone = normalize_phone((request.get_json(silent=True) or {}).get("phone"))
    user = one("SELECT id, status FROM users WHERE phone = ?", (phone,))
    if not user or user["status"] != "active":
        # Same message either way would hide membership, but members need a clear answer.
        raise ApiError("This number is not registered as an active member", 404)
    code = f"{secrets.randbelow(1_000_000):06d}"
    expires = (datetime.now(timezone.utc) + timedelta(minutes=OTP_TTL_MINUTES)).isoformat()
    execute(
        "INSERT INTO otp_codes(phone, code_hash, expires_at, attempts) VALUES(?,?,?,0) "
        "ON CONFLICT(phone) DO UPDATE SET code_hash=excluded.code_hash, "
        "expires_at=excluded.expires_at, attempts=0",
        (phone, _hash_code(phone, code), expires),
    )
    send_sms(phone, f"{code} is your login code. It expires in {OTP_TTL_MINUTES} minutes.")
    resp = {"ok": True, "phone": phone}
    if current_app.config.get("OTP_DEV_MODE"):
        resp["dev_otp"] = code       # only when OTP_DEV_MODE=1 (never in production)
    return jsonify(resp)


@bp.post("/otp/verify")
def otp_verify():
    data = request.get_json(silent=True) or {}
    phone = normalize_phone(data.get("phone"))
    code = str(data.get("code", "")).strip()
    row = one("SELECT * FROM otp_codes WHERE phone = ?", (phone,))
    if not row:
        raise ApiError("Request a new code", 400)
    if row["attempts"] >= OTP_MAX_ATTEMPTS:
        raise ApiError("Too many attempts. Request a new code", 429)
    if datetime.fromisoformat(row["expires_at"]) < datetime.now(timezone.utc):
        raise ApiError("Code expired. Request a new code", 400)
    if not hmac.compare_digest(row["code_hash"], _hash_code(phone, code)):
        execute("UPDATE otp_codes SET attempts = attempts + 1 WHERE phone = ?", (phone,))
        raise ApiError("Wrong code", 400)
    execute("DELETE FROM otp_codes WHERE phone = ?", (phone,))
    user = one("SELECT * FROM users WHERE phone = ? AND status = 'active'", (phone,))
    if not user:
        raise ApiError("Account not active", 403)
    audit(user["id"], "login_otp", "users", user["id"])
    return jsonify({"token": issue_token(user), "user": public_user(user)})


@bp.post("/login")
def admin_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    user = one("SELECT * FROM users WHERE lower(email) = ?", (email,))
    if (not user or not user["password_hash"] or user["status"] != "active"
            or not check_password_hash(user["password_hash"], data.get("password") or "")):
        raise ApiError("Wrong email or password", 401)
    if user["role"] not in ADMIN_ROLES:
        raise ApiError("Admin panel access is for leaders, partners and HQ", 403)
    audit(user["id"], "login_password", "users", user["id"])
    return jsonify({"token": issue_token(user), "user": public_user(user)})


@bp.post("/logout-all")
@login_required
def logout_all():
    """Invalidate every token for this user (e.g. lost phone)."""
    execute("UPDATE users SET token_version = token_version + 1 WHERE id = ?", (g.user["id"],))
    return jsonify({"ok": True})
