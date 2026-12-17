"""Member endpoints used by the mobile app."""
from datetime import date, datetime, timedelta

from flask import Blueprint, g, jsonify, request

from .api_chapters import chapter_overview
from .auth import login_required
from .db import execute, get_settings, many, one, programme_fees
from .errors import ApiError, body, pick, require, to_int
from .payments import (create_payment, mark_paid, razorpay_create_order, razorpay_verify_signature,
                       razorpay_verify_webhook)
from .stats import member_stats
from .timeutil import local_now

bp = Blueprint("member", __name__, url_prefix="/api")

MEMBER_FIELDS = ("SELECT u.id, u.name, u.phone, u.email, u.role, u.leader_title, u.business_name, "
                 "u.about, u.ideal_referral, u.website, u.photo_url, u.membership_expires, u.public_listing, u.programme, "
                 "u.category_id, cat.name AS category, cat.industry_group, "
                 "u.chapter_id, ch.name AS chapter, ci.name AS city "
                 "FROM users u LEFT JOIN categories cat ON cat.id = u.category_id "
                 "LEFT JOIN chapters ch ON ch.id = u.chapter_id LEFT JOIN cities ci ON ci.id = ch.city_id ")


def _member(uid):
    m = one(MEMBER_FIELDS + "WHERE u.id = ? AND u.status = 'active'", (uid,))
    if not m:
        raise ApiError("Member not found", 404)
    return m


def _notify(user_id, title, text):
    execute("INSERT INTO notifications(user_id, title, body) VALUES(?,?,?)", (user_id, title, text))


# ---------------------------------------------------------------- profile
@bp.get("/me")
@login_required
def me():
    m = _member(g.user["id"])
    m["membership_fee"] = programme_fees(m["programme"])[0]
    return jsonify(m)


@bp.patch("/me")
@login_required
def update_me():
    d = pick(body(), ("name", "business_name", "about", "ideal_referral", "website", "photo_url", "email",
                      "public_listing"))
    if "public_listing" in d:
        d["public_listing"] = 1 if d["public_listing"] in (True, 1, "1", "true") else 0
    if "name" in d and not str(d["name"] or "").strip():
        raise ApiError("Name can't be empty")
    for k in ("business_name", "about", "ideal_referral", "website", "photo_url", "email"):
        if k in d and (d[k] is None or str(d[k]).strip() == ""):
            d[k] = None                      # an empty email would break the email check; blank = cleared
    if d.get("email"):
        d["email"] = str(d["email"]).strip().lower()
        if one("SELECT id FROM users WHERE lower(email) = ? AND id != ?", (d["email"], g.user["id"])):
            raise ApiError("That email is already used by another account", 409)
    if d:
        sets = ", ".join(f"{k} = ?" for k in d)
        execute(f"UPDATE users SET {sets} WHERE id = ?", (*d.values(), g.user["id"]))
    return jsonify(_member(g.user["id"]))


@bp.get("/me/dashboard")
@login_required
def dashboard():
    uid = g.user["id"]
    nxt = None
    if g.user["chapter_id"]:
        nxt = one("SELECT id, meeting_date, start_time FROM meetings WHERE chapter_id = ? AND status='scheduled' "
                  "AND meeting_date >= ? ORDER BY meeting_date LIMIT 1",
                  (g.user["chapter_id"], local_now().date().isoformat()))
    unread = one("SELECT COUNT(*) AS n FROM notifications WHERE user_id = ? AND is_read = 0", (uid,))["n"]
    new_enq = one("SELECT COUNT(*) AS n FROM enquiries WHERE member_id = ? AND status = 'new'", (uid,))["n"]
    exp = g.user["membership_expires"]
    days_left = (date.fromisoformat(exp) - date.today()).days if exp else None
    inducted = many("SELECT name, inducted_on FROM users WHERE inducted_by = ? ORDER BY inducted_on DESC, name", (uid,))
    return jsonify({"stats": member_stats(uid), "next_meeting": nxt, "unread_notifications": unread,
                    "inductions": int(g.user.get("inductions_before") or 0) + len(inducted),
                    "inductions_before": int(g.user.get("inductions_before") or 0),
                    "inducted": inducted[:10],
                    "new_enquiries": new_enq, "roi": roi_summary(uid),
                    "membership_expires": exp, "membership_days_left": days_left})


# ---------------------------------------------------------------- return on membership
FEE_PURPOSES = ("joining", "annual", "renewal")


def roi_summary(uid):
    """What the member paid in fees against the business they received (all time)."""
    q = lambda sql: one(sql, (uid,))["n"]  # noqa: E731
    fees = q("SELECT COALESCE(SUM(amount),0) n FROM payments WHERE user_id = ? AND status = 'paid' "
             "AND purpose IN ('joining','annual','renewal')")
    received = q("SELECT COALESCE(SUM(amount),0) n FROM tyfcb WHERE user_id = ?")
    return {"fees_paid": fees, "business_received": received,
            "multiple": round(received / fees, 1) if fees else None}


@bp.get("/me/roi")
@login_required
def my_roi():
    uid = g.user["id"]
    q = lambda sql: one(sql, (uid,))["n"]  # noqa: E731
    out = roi_summary(uid)
    out.update({
        "member_since": g.user["created_at"][:10],
        "business_generated": q("SELECT COALESCE(SUM(amount),0) n FROM tyfcb WHERE thanked_user_id = ?"),
        "deals_closed": q("SELECT COUNT(*) n FROM tyfcb WHERE user_id = ?"),
        "referrals_received": q("SELECT COUNT(*) n FROM referrals WHERE to_user = ?"),
        "referrals_given": q("SELECT COUNT(*) n FROM referrals WHERE from_user = ?"),
        "enquiries": q("SELECT COUNT(*) n FROM enquiries WHERE member_id = ?"),
        "enquiries_won": q("SELECT COUNT(*) n FROM enquiries WHERE member_id = ? AND status = 'won'"),
        "by_month": many("SELECT substr(created_at, 1, 7) AS month, SUM(amount) AS amount FROM tyfcb "
                         "WHERE user_id = ? GROUP BY month ORDER BY month DESC LIMIT 12", (uid,)),
        "top_givers": many("SELECT u.name, SUM(t.amount) AS amount FROM tyfcb t JOIN users u ON u.id = t.thanked_user_id "
                           "WHERE t.user_id = ? GROUP BY u.id ORDER BY amount DESC LIMIT 5", (uid,)),
    })
    return jsonify(out)


# ---------------------------------------------------------------- customer enquiries (from the public directory)
@bp.get("/enquiries")
@login_required
def my_enquiries():
    return jsonify(many("SELECT * FROM enquiries WHERE member_id = ? ORDER BY created_at DESC LIMIT 300",
                        (g.user["id"],)))


@bp.patch("/enquiries/<int:eid>")
@login_required
def update_enquiry(eid):
    e = one("SELECT * FROM enquiries WHERE id = ?", (eid,))
    if not e or e["member_id"] != g.user["id"]:
        raise ApiError("Enquiry not found", 404)
    status = body().get("status")
    if status not in ("new", "contacted", "won", "lost"):
        raise ApiError("Unknown status")
    execute("UPDATE enquiries SET status = ?, updated_at = datetime('now') WHERE id = ?", (status, eid))
    return jsonify(one("SELECT * FROM enquiries WHERE id = ?", (eid,)))

# ---------------------------------------------------------------- directory -------------------------------------------------------------------- #

@bp.get("/members")
@login_required
def directory():
    q = (request.args.get("q") or "").strip()
    scope = request.args.get("scope", "chapter")
    sql = MEMBER_FIELDS + "WHERE u.status = 'active' AND u.chapter_id IS NOT NULL"
    params = []
    if scope != "all" and g.user["chapter_id"]:
        sql += " AND u.chapter_id = ?"
        params.append(g.user["chapter_id"])
    if q:
        sql += " AND (u.name LIKE ? OR u.business_name LIKE ? OR cat.name LIKE ? OR ci.name LIKE ?)"
        params += [f"%{q}%"] * 4
    if request.args.get("category_id"):
        sql += " AND u.category_id = ?"
        params.append(to_int(request.args["category_id"], "category_id"))
    return jsonify(many(sql + " ORDER BY u.name LIMIT 500", params))


@bp.get("/members/<int:uid>")
@login_required
def member_detail(uid):
    m = _member(uid)
    m["stats"] = {k: v for k, v in member_stats(uid).items()
                  if k in ("referrals_given", "one_to_ones", "tyfcb_generated")}
    return jsonify(m)


# ---------------------------------------------------------------- referrals
REF_SQL = ("SELECT r.*, fu.name AS from_name, fu.business_name AS from_business, "
           "tu.name AS to_name, tu.business_name AS to_business FROM referrals r "
           "JOIN users fu ON fu.id = r.from_user JOIN users tu ON tu.id = r.to_user ")


@bp.post("/referrals")
@login_required
def give_referral():
    d = body()
    to_user, contact_name = require(d, "to_user", "contact_name")
    to_user = to_int(to_user, "to_user")
    if to_user == g.user["id"]:
        raise ApiError("You can't give a referral to yourself")
    _member(to_user)
    temp = d.get("temperature", "warm")
    if temp not in ("hot", "warm", "cold"):
        raise ApiError("Temperature must be hot, warm or cold")
    rid = execute(
        "INSERT INTO referrals(from_user, to_user, contact_name, contact_phone, details, temperature) "
        "VALUES(?,?,?,?,?,?)",
        (g.user["id"], to_user, contact_name.strip(), d.get("contact_phone"), d.get("details"), temp))
    _notify(to_user, "New referral", f"{g.user['name']} passed you a referral: {contact_name}")
    return jsonify(one(REF_SQL + "WHERE r.id = ?", (rid,))), 201


@bp.get("/referrals")
@login_required
def list_referrals():
    box = request.args.get("box", "received")
    col = "r.from_user" if box == "given" else "r.to_user"
    return jsonify(many(REF_SQL + f"WHERE {col} = ? ORDER BY r.created_at DESC LIMIT 300", (g.user["id"],)))


@bp.patch("/referrals/<int:rid>")
@login_required
def update_referral(rid):
    r = one("SELECT * FROM referrals WHERE id = ?", (rid,))
    if not r or r["to_user"] != g.user["id"]:
        raise ApiError("Only the member who received this referral can update it", 403)
    status = body().get("status")
    if status not in ("given", "contacted", "in_progress", "closed", "lost"):
        raise ApiError("Unknown status")
    execute("UPDATE referrals SET status = ?, updated_at = datetime('now') WHERE id = ?", (status, rid))
    return jsonify(one(REF_SQL + "WHERE r.id = ?", (rid,)))


# ---------------------------------------------------------------- TYFCB
@bp.post("/tyfcb")
@login_required
def log_tyfcb():
    d = body()
    amount = to_int(require(d, "amount")[0], "amount", minimum=1)
    thanked = d.get("thanked_user_id")
    referral_id = d.get("referral_id")
    if referral_id:
        r = one("SELECT * FROM referrals WHERE id = ?", (referral_id,))
        if not r or r["to_user"] != g.user["id"]:
            raise ApiError("That referral was not given to you", 403)
        thanked = r["from_user"]
        execute("UPDATE referrals SET status='closed', updated_at=datetime('now') WHERE id = ?", (referral_id,))
    if thanked:
        thanked = to_int(thanked, "thanked_user_id")
        if thanked == g.user["id"]:
            raise ApiError("You can't thank yourself")
        _member(thanked)
    tid = execute("INSERT INTO tyfcb(user_id, thanked_user_id, referral_id, amount, notes) VALUES(?,?,?,?,?)",
                  (g.user["id"], thanked, referral_id, amount, d.get("notes")))
    if thanked:
        _notify(thanked, "Thank you for closed business",
                f"{g.user['name']} closed ₹{amount:,} of business from your referral.")
    return jsonify(one("SELECT * FROM tyfcb WHERE id = ?", (tid,))), 201


@bp.get("/tyfcb")
@login_required
def list_tyfcb():
    return jsonify(many(
        "SELECT t.*, u.name AS thanked_name FROM tyfcb t LEFT JOIN users u ON u.id = t.thanked_user_id "
        "WHERE t.user_id = ? OR t.thanked_user_id = ? ORDER BY t.created_at DESC LIMIT 300",
        (g.user["id"], g.user["id"])))


# ---------------------------------------------------------------- one-to-ones
@bp.post("/one-to-ones")
@login_required
def log_one_to_one():
    d = body()
    other, met_on = require(d, "other_user_id", "met_on")
    other = to_int(other, "other_user_id")
    if other == g.user["id"]:
        raise ApiError("Pick another member")
    _member(other)
    try:
        date.fromisoformat(met_on)
    except ValueError:
        raise ApiError("met_on must be a date like 2027-01-15")
    oid = execute("INSERT INTO one_to_ones(user_a, user_b, met_on, notes) VALUES(?,?,?,?)",
                  (g.user["id"], other, met_on, d.get("notes")))
    return jsonify(one("SELECT * FROM one_to_ones WHERE id = ?", (oid,))), 201


@bp.get("/one-to-ones")
@login_required
def list_one_to_ones():
    uid = g.user["id"]
    return jsonify(many(
        "SELECT o.*, CASE WHEN o.user_a = ? THEN ub.name ELSE ua.name END AS other_name "
        "FROM one_to_ones o JOIN users ua ON ua.id = o.user_a JOIN users ub ON ub.id = o.user_b "
        "WHERE o.user_a = ? OR o.user_b = ? ORDER BY o.met_on DESC LIMIT 300", (uid, uid, uid)))


# ---------------------------------------------------------------- my chapter
@bp.get("/chapter")
@login_required
def my_chapter():
    """The member's chapter: about, meeting schedule, leaders, members by category, attendance."""
    cid = g.user["chapter_id"]
    if not cid:
        raise ApiError("You are not in a chapter yet", 404)
    ch = one("SELECT ch.id, ch.name, ch.meeting_day, ch.meeting_time, ch.venue, ch.status, ch.chapter_type, ch.about, "
             "ch.created_at, ci.name AS city, ci.state FROM chapters ch JOIN cities ci ON ci.id = ch.city_id "
             "WHERE ch.id = ?", (cid,))
    ov = chapter_overview(cid)
    for m in ov["members"]:
        m.pop("role", None)
    for m in ov["leaders"]:
        m.pop("role", None)
    ov["my_attendance_pct"] = member_stats(g.user["id"]).get("attendance_rate")
    return jsonify({**ch, **ov})


# ---------------------------------------------------------------- meetings
@bp.get("/meetings")
@login_required
def my_meetings():
    if not g.user["chapter_id"]:
        return jsonify([])
    return jsonify(many(
        "SELECT m.id, m.meeting_date, m.start_time, m.status, a.status AS my_status, a.checked_in_at "
        "FROM meetings m LEFT JOIN attendance a ON a.meeting_id = m.id AND a.user_id = ? "
        "WHERE m.chapter_id = ? ORDER BY m.meeting_date DESC LIMIT 60",
        (g.user["id"], g.user["chapter_id"])))


@bp.post("/meetings/checkin")
@login_required
def checkin():
    code = str(body().get("code", "")).strip().upper()
    now = local_now()
    m = one("SELECT * FROM meetings WHERE chapter_id = ? AND meeting_date = ? AND status = 'scheduled'",
            (g.user["chapter_id"], now.date().isoformat()))
    if not m:
        raise ApiError("There is no meeting for your chapter today", 404)
    if code != m["checkin_code"]:
        raise ApiError("This QR code is not for today's meeting", 400)
    start = datetime.combine(now.date(), datetime.strptime(m["start_time"], "%H:%M").time(), tzinfo=now.tzinfo)
    late = now > start + timedelta(minutes=int(get_settings()["late_after_minutes"]))
    status = "late" if late else "present"
    mark = one("SELECT status FROM attendance WHERE meeting_id = ? AND user_id = ?", (m["id"], g.user["id"]))
    if not mark:
        execute("INSERT INTO attendance(meeting_id, user_id, status, checked_in_at) VALUES(?,?,?,?) "
                "ON CONFLICT(meeting_id, user_id) DO NOTHING",
                (m["id"], g.user["id"], status, now.isoformat(timespec="seconds")))
    elif mark["status"] == "absent":         # marked absent early by the admin, then actually arrived
        execute("UPDATE attendance SET status = ?, checked_in_at = ? WHERE meeting_id = ? AND user_id = ?",
                (status, now.isoformat(timespec="seconds"), m["id"], g.user["id"]))
    row = one("SELECT status, checked_in_at FROM attendance WHERE meeting_id = ? AND user_id = ?",
              (m["id"], g.user["id"]))
    return jsonify({"ok": True, "meeting_id": m["id"], **row})


# ---------------------------------------------------------------- payments
@bp.get("/payments/mine")
@login_required
def my_payments():
    return jsonify(many("SELECT id, purpose, amount, mode, reference, status, created_at, paid_at "
                        "FROM payments WHERE user_id = ? ORDER BY created_at DESC", (g.user["id"],)))


@bp.post("/payments/upi")
@login_required
def report_upi_payment():
    """Member reports a UPI payment; an admin confirms it after checking the bank."""
    d = body()
    reference = require(d, "reference")[0]
    purpose = d.get("purpose", "renewal")
    amount = to_int(d.get("amount") or programme_fees(g.user.get("programme") or "business")[0], "amount", minimum=1)
    pid = create_payment(g.user["id"], purpose, amount, mode="upi", reference=reference,
                         payer_name=g.user["name"])
    return jsonify(one("SELECT * FROM payments WHERE id = ?", (pid,))), 201


@bp.post("/payments/order")
@login_required
def create_order():
    purpose = body().get("purpose", "renewal")
    if purpose not in ("renewal", "annual"):
        raise ApiError("Only membership fees can be paid in the app")
    s = get_settings()
    amount = programme_fees(g.user.get("programme") or "business", s)[0]
    key_id, order = razorpay_create_order(amount, f"u{g.user['id']}-{int(datetime.now().timestamp())}")
    create_payment(g.user["id"], purpose, amount, mode="razorpay", payer_name=g.user["name"],
                   gateway_order_id=order["id"])
    return jsonify({"key_id": key_id, "order_id": order["id"], "amount": amount * 100, "currency": "INR",
                    "name": s["brand_name"], "description": "Membership fee",
                    "prefill": {"contact": g.user["phone"], "name": g.user["name"],
                                "email": g.user["email"] or ""}})


@bp.post("/payments/verify")
@login_required
def verify_payment():
    d = body()
    order_id, payment_id, signature = require(d, "order_id", "payment_id", "signature")
    p = one("SELECT * FROM payments WHERE gateway_order_id = ? AND user_id = ?", (order_id, g.user["id"]))
    if not p:
        raise ApiError("Order not found", 404)
    if not razorpay_verify_signature(order_id, payment_id, signature):
        raise ApiError("Payment could not be verified", 400)
    return jsonify(mark_paid(p["id"], mode="razorpay", reference=payment_id))


@bp.post("/webhooks/razorpay")
def razorpay_webhook():
    raw = request.get_data()
    if not razorpay_verify_webhook(raw, request.headers.get("X-Razorpay-Signature")):
        raise ApiError("Bad signature", 400)
    event = request.get_json(silent=True) or {}
    if event.get("event") in ("payment.captured", "order.paid"):
        ent = (event.get("payload", {}).get("payment", {}) or {}).get("entity", {})
        p = one("SELECT id FROM payments WHERE gateway_order_id = ?", (ent.get("order_id"),))
        if p:
            mark_paid(p["id"], mode="razorpay", reference=ent.get("id"))
    return jsonify({"ok": True})


# ---------------------------------------------------------------- notifications
@bp.get("/notifications")
@login_required
def notifications():
    return jsonify(many("SELECT * FROM notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT 100",
                        (g.user["id"],)))


@bp.post("/notifications/read-all")
@login_required
def read_all():
    execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (g.user["id"],))
    return jsonify({"ok": True})
