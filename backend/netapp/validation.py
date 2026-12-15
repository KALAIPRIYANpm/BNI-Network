"""Field validation for every JSON request to the API.

One rule per field name, applied wherever that field appears in a request body (POST, PUT, PATCH).
Fields are optional here: whether a field is *required* is decided by each endpoint. Blank values
(None or "") are allowed so a field can be cleared. Allowed values for status-like fields
(enums) are enforced by CHECK constraints in schema.sql, and the API turns a failed check into a
400 response.
"""
import re
from datetime import date

from flask import request

from .errors import ApiError

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

# Longest text accepted, by field name.
TEXT_MAX = {
    "name": 120, "business_name": 150, "contact_name": 120, "reference_name": 120, "payer_name": 120,
    "leader_title": 60, "category_text": 120, "industry_group": 80, "code": 20, "state": 60, "tier": 20,
    "venue": 200, "title": 200, "reference": 120, "status_text": 200, "meeting_day": 12,
    "about": 2000, "ideal_referral": 1000, "notes": 2000, "details": 2000, "message": 2000, "body": 2000,
    "contact": 120, "password": 128,
}
EMAIL_FIELDS = {"email", "support_email"}
URL_FIELDS = {"website", "photo_url", "website_url", "terms_url", "privacy_url", "logo_url"}
PHONE_FIELDS = {"phone", "contact_phone", "whatsapp_number"}
DATE_FIELDS = {"meeting_date", "visit_date", "met_on", "survey_date", "outcome_date",
               "programme_joined", "membership_expires", "date_from", "date_to"}
TIME_FIELDS = {"meeting_time", "start_time"}
PERIOD_FIELDS = {"period"}
# (minimum, maximum) for whole numbers; None = no limit.
INT_RANGE = {
    "amount": (0, 10_000_000), "monthly_sales": (0, 100_000_000), "monthly_income": (0, 100_000_000),
    "employees": (0, 100_000), "quantity": (1, 100_000), "confidence": (1, 5),
    "franchise_fee": (0, 10_000_000), "weeks": (1, 52),
}


def _blank(v):
    return v is None or (isinstance(v, str) and v.strip() == "")


def check_field(key, value):
    """Raise ApiError if value is not valid for a field called key. Unknown fields pass."""
    if _blank(value) or isinstance(value, (dict, list, bool)):
        return
    label = key.replace("_", " ").capitalize()
    if key in TEXT_MAX and isinstance(value, str) and len(value.strip()) > TEXT_MAX[key]:
        raise ApiError(f"{label} is too long (at most {TEXT_MAX[key]} characters)")
    if key in EMAIL_FIELDS:
        if not isinstance(value, str) or len(value) > 254 or not EMAIL_RE.match(value.strip()):
            raise ApiError(f"{label} is not a valid email address")
    elif key in URL_FIELDS:
        if not isinstance(value, str) or len(value) > 300 or re.search(r"\s", value.strip()) \
                or value.strip().lower().startswith(("javascript:", "data:")):
            raise ApiError(f"{label} is not a valid web address")
    elif key in PHONE_FIELDS:
        digits = re.sub(r"\D", "", str(value))
        if not 10 <= len(digits) <= 13 or re.search(r"[A-Za-z]", str(value)):
            raise ApiError(f"{label} is not a valid phone number")
    elif key in DATE_FIELDS:
        s = str(value).strip()
        try:
            if not DATE_RE.match(s):
                raise ValueError
            date.fromisoformat(s)
        except ValueError:
            raise ApiError(f"{label} must be a date like 2027-01-31")
    elif key in TIME_FIELDS:
        if not TIME_RE.match(str(value).strip()):
            raise ApiError(f"{label} must be a time like 07:30")
    elif key in PERIOD_FIELDS:
        if not PERIOD_RE.match(str(value).strip()):
            raise ApiError(f"{label} must be a month like 2027-01")
    elif key in INT_RANGE:
        lo, hi = INT_RANGE[key]
        try:
            n = int(str(value).strip())
            if str(n) != str(value).strip() and not isinstance(value, (int, float)):
                raise ValueError
            if isinstance(value, float) and value != int(value):
                raise ValueError
        except (TypeError, ValueError):
            raise ApiError(f"{label} must be a whole number")
        if (lo is not None and n < lo) or (hi is not None and n > hi):
            raise ApiError(f"{label} must be between {lo:,} and {hi:,}")


def validate(data):
    """Check every known field in a request body, one level of nesting deep (e.g. approve's 'payment')."""
    if not isinstance(data, dict):
        return
    for k, v in data.items():
        if isinstance(v, dict):
            for k2, v2 in v.items():
                check_field(k2, v2)
        else:
            check_field(k, v)


def register(app):
    @app.before_request
    def _validate_json_body():
        if request.method in ("POST", "PUT", "PATCH") and request.path.startswith("/api/") and request.is_json:
            data = request.get_json(silent=True)
            # The enquiry form's hidden "website" field is a spam trap: bots that fill it get a quiet
            # success from the endpoint, so they are not told why they were caught.
            if request.path == "/api/public/enquiries" and isinstance(data, dict) and data.get("website"):
                return None
            validate(data)
