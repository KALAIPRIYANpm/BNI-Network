"""Payments: revenue splits, membership renewal effects, Razorpay orders and verification."""
import base64
import hashlib
import hmac
import json
import os
import urllib.error
import urllib.request
from datetime import date, timedelta

from .db import execute, get_db, get_settings, now_iso, one
from .errors import ApiError

FEE_PURPOSES = ("annual", "renewal")


def compute_split(amount, purpose, has_partner, has_chapter, s):
    """Return {'hq': x, 'partner': y, 'chapter_fund': z}; parts always add up to amount."""
    hq = partner = chapter = 0
    if purpose in FEE_PURPOSES:
        chapter = amount * s["fee_chapter_pct"] // 100 if has_chapter else 0
        partner = amount * s["fee_partner_pct"] // 100 if has_partner else 0
        hq = amount - chapter - partner
    elif purpose == "joining":
        partner = amount - amount * s["joining_hq_pct"] // 100 if has_partner else 0
        hq = amount - partner
    elif purpose in ("event", "sponsor"):
        partner = amount * s["event_partner_pct"] // 100 if has_partner else 0
        hq = amount - partner
    else:  # franchise, other
        hq = amount
    return {"hq": hq, "partner": partner, "chapter_fund": chapter}


def mark_paid(payment_id, mode=None, reference=None):
    """Mark a payment paid (once), write its ledger split and apply membership effects."""
    db = get_db()
    p = one("SELECT * FROM payments WHERE id = ?", (payment_id,))
    if not p:
        raise ApiError("Payment not found", 404)
    if p["status"] == "paid":
        return p
    paid_at = now_iso()
    db.execute(
        "UPDATE payments SET status='paid', paid_at=?, mode=COALESCE(?, mode), "
        "reference=COALESCE(?, reference) WHERE id=?",
        (paid_at, mode, reference, payment_id))

    city = one("SELECT * FROM cities WHERE id = ?", (p["city_id"],)) if p["city_id"] else None
    has_partner = bool(city and city["partner_user_id"])
    parts = compute_split(p["amount"], p["purpose"], has_partner, bool(p["chapter_id"]), get_settings())
    period = paid_at[:7]
    for party, amt in parts.items():
        if amt:
            db.execute(
                "INSERT INTO ledger(payment_id, party, city_id, chapter_id, amount, period) "
                "VALUES(?,?,?,?,?,?)",
                (payment_id, party, p["city_id"], p["chapter_id"], amt, period))

    if p["user_id"] and p["purpose"] in FEE_PURPOSES + ("joining",):
        user = one("SELECT membership_expires FROM users WHERE id = ?", (p["user_id"],))
        if p["purpose"] in FEE_PURPOSES:
            start = date.today()
            if user and user["membership_expires"]:
                start = max(start, date.fromisoformat(user["membership_expires"]))
            db.execute("UPDATE users SET membership_expires = ? WHERE id = ?",
                       ((start + timedelta(days=365)).isoformat(), p["user_id"]))
        db.execute("INSERT INTO notifications(user_id, title, body) VALUES(?,?,?)",
                   (p["user_id"], "Payment received",
                    f"We received ₹{p['amount']:,} for {p['purpose']}. Thank you!"))
    db.commit()
    return one("SELECT * FROM payments WHERE id = ?", (payment_id,))


def create_payment(user_id, purpose, amount, mode="upi", reference=None, payer_name=None,
                   city_id=None, chapter_id=None, recorded_by=None, gateway_order_id=None):
    if purpose not in ("joining", "annual", "renewal", "event", "sponsor", "franchise", "other"):
        raise ApiError("Unknown payment purpose", 400)
    if amount <= 0:
        raise ApiError("Amount must be more than zero", 400)
    if user_id and not (city_id or chapter_id):
        u = one("SELECT u.chapter_id, c.city_id FROM users u LEFT JOIN chapters c ON c.id = u.chapter_id "
                "WHERE u.id = ?", (user_id,))
        if u:
            chapter_id, city_id = u["chapter_id"], u["city_id"]
    if chapter_id and not city_id:
        ch = one("SELECT city_id FROM chapters WHERE id = ?", (chapter_id,))
        city_id = ch["city_id"] if ch else None
    return execute(
        "INSERT INTO payments(user_id, payer_name, purpose, amount, mode, reference, status, city_id, "
        "chapter_id, gateway_order_id, recorded_by) VALUES(?,?,?,?,?,?, 'pending', ?,?,?,?)",
        (user_id, payer_name, purpose, amount, mode, reference, city_id, chapter_id,
         gateway_order_id, recorded_by))


# ---------------------------------------------------------------- Razorpay
def _razorpay_keys():
    key_id = get_settings().get("razorpay_key_id") or os.environ.get("RAZORPAY_KEY_ID", "")
    secret = os.environ.get("RAZORPAY_KEY_SECRET", "")
    if not (key_id and secret):
        raise ApiError("Online payment is not set up yet. Please pay by UPI and share the reference.", 503)
    return key_id, secret


def razorpay_create_order(amount_rupees, receipt):
    key_id, secret = _razorpay_keys()
    payload = json.dumps({"amount": amount_rupees * 100, "currency": "INR", "receipt": receipt}).encode()
    token = base64.b64encode(f"{key_id}:{secret}".encode()).decode()
    req = urllib.request.Request(
        "https://api.razorpay.com/v1/orders", data=payload, method="POST",
        headers={"Authorization": f"Basic {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return key_id, json.loads(resp.read())
    except urllib.error.URLError as e:  # pragma: no cover - network path
        raise ApiError(f"Could not reach the payment gateway: {e}", 502)


def razorpay_verify_signature(order_id, payment_id, signature):
    _, secret = _razorpay_keys()
    expected = hmac.new(secret.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def razorpay_verify_webhook(raw_body, signature):
    secret = os.environ.get("RAZORPAY_WEBHOOK_SECRET", "")
    if not secret:
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")
