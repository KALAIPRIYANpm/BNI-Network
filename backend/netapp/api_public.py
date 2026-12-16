"""Public endpoints: brand config for apps, chapter finder, visit booking, applications."""
from flask import Blueprint, current_app, jsonify, request

from .auth import normalize_phone, sms_configured
from .db import execute, get_settings, many, one
from .errors import ApiError, body, require, to_int
from . import seats
from .seats import taken_category_ids

bp = Blueprint("public", __name__, url_prefix="/api")


@bp.get("/health")
def health():
    return jsonify({"ok": True})


@bp.get("/config")
def config():
    """Branding and fees. The mobile app and web pages theme themselves from this."""
    cfg = get_settings(public_only=True)
    # Which login methods the member app should offer.
    cfg["otp_login"] = sms_configured() or bool(current_app.config.get("OTP_DEV_MODE"))
    cfg["password_login"] = True
    return jsonify(cfg)


@bp.get("/public/chapters")
def public_chapters():
    city = request.args.get("city_id")
    sql = ("SELECT ch.id, ch.name, ch.meeting_day, ch.meeting_time, ch.venue, ch.status, ch.chapter_type, "
           "ci.id AS city_id, ci.name AS city, ci.state, "
           "(SELECT COUNT(*) FROM users u WHERE u.chapter_id = ch.id AND u.status='active') AS members "
           "FROM chapters ch JOIN cities ci ON ci.id = ch.city_id "
           "WHERE ch.status != 'closed' AND ci.active = 1")
    params = []
    if city:
        sql += " AND ci.id = ?"
        params.append(to_int(city, "city_id"))
    return jsonify(many(sql + " ORDER BY ci.name, ch.name", params))


@bp.get("/public/cities")
def public_cities():
    return jsonify(many("SELECT id, name, state FROM cities WHERE active = 1 ORDER BY name"))


@bp.get("/public/categories")
def public_categories():
    """All categories; with ?chapter_id= each one says whether its seat is taken."""
    chapter_id = request.args.get("chapter_id")
    cats = many("SELECT id, code, name, industry_group, priority FROM categories WHERE active = 1 "
                "ORDER BY industry_group, name")
    if chapter_id:
        taken = taken_category_ids(to_int(chapter_id, "chapter_id"))
        for c in cats:
            c["taken"] = c["id"] in taken
    return jsonify(cats)


@bp.post("/public/visitors")
def book_visit():
    d = body()
    name, phone, chapter_id = require(d, "name", "phone", "chapter_id")
    if not one("SELECT id FROM chapters WHERE id = ? AND status != 'closed'", (chapter_id,)):
        raise ApiError("Chapter not found", 404)
    vid = execute(
        "INSERT INTO visitors(name, phone, business_name, category_text, chapter_id, visit_date) "
        "VALUES(?,?,?,?,?,?)",
        (name.strip(), normalize_phone(phone), d.get("business_name"), d.get("category_text"),
         chapter_id, d.get("visit_date")))
    return jsonify({"ok": True, "id": vid}), 201


@bp.post("/public/applications")
def apply():
    d = body()
    name, phone, business, chapter_id, category_id = require(
        d, "name", "phone", "business_name", "chapter_id", "category_id")
    phone = normalize_phone(phone)
    if not one("SELECT id FROM chapters WHERE id = ? AND status != 'closed'", (chapter_id,)):
        raise ApiError("Chapter not found", 404)
    if not one("SELECT id FROM categories WHERE id = ? AND active = 1", (category_id,)):
        raise ApiError("Category not found", 404)
    if seats.holder(chapter_id, category_id):
        raise ApiError("This category is already taken in that chapter. Please pick another chapter.", 409)
    if one("SELECT id FROM users WHERE phone = ?", (phone,)):
        raise ApiError("This mobile number is already registered as a member. Please log in to the app.", 409)
    if one("SELECT id FROM applications WHERE phone = ? AND status = 'pending'", (phone,)):
        raise ApiError("You already have an application under review", 409)
    programme = d.get("programme") or "business"
    if programme not in ("business", "udyamini", "yuva"):
        raise ApiError("Programme must be business, udyamini or yuva")
    aid = execute(
        "INSERT INTO applications(name, phone, email, business_name, category_id, chapter_id, about, "
        "reference_name, programme) VALUES(?,?,?,?,?,?,?,?,?)",
        (name.strip(), phone, d.get("email"), business.strip(), category_id, chapter_id,
         d.get("about"), d.get("reference_name"), programme))
    execute("UPDATE visitors SET status='applied' WHERE phone = ? AND status IN ('booked','attended')", (phone,))
    return jsonify({"ok": True, "id": aid}), 201


# ---------------------------------------------------------------- public business directory
PUBLIC_MEMBER = ("SELECT u.id, u.name, u.business_name, u.about, u.website, u.photo_url, u.leader_title, "
                 "cat.name AS category, cat.industry_group, ch.name AS chapter, ci.name AS city, "
                 "(SELECT COALESCE(SUM(t.amount),0) FROM tyfcb t WHERE t.thanked_user_id = u.id) AS business_generated "
                 "FROM users u JOIN chapters ch ON ch.id = u.chapter_id JOIN cities ci ON ci.id = ch.city_id "
                 "LEFT JOIN categories cat ON cat.id = u.category_id "
                 "WHERE u.status = 'active' AND u.public_listing = 1 AND ch.status != 'closed' ")


def public_members(q="", city="", group=""):
    sql, params = PUBLIC_MEMBER, []
    if q:
        sql += "AND (u.name LIKE ? OR u.business_name LIKE ? OR cat.name LIKE ? OR u.about LIKE ?) "
        params += [f"%{q}%"] * 4
    if city:
        sql += "AND ci.name = ? "
        params.append(city)
    if group:
        sql += "AND cat.industry_group = ? "
        params.append(group)
    return many(sql + "ORDER BY cat.name, u.name LIMIT 300", params)


@bp.get("/public/members")
def directory():
    """Members who chose to be listed. No phone numbers: customers send an enquiry instead."""
    a = request.args
    return jsonify(public_members(a.get("q", "").strip(), a.get("city", ""), a.get("group", "")))


@bp.post("/public/enquiries")
def send_enquiry():
    d = body()
    if d.get("website"):                     # hidden field: filled only by spam bots
        return jsonify({"ok": True}), 201
    member_id, name, phone = require(d, "member_id", "name", "phone")
    phone = normalize_phone(phone)
    m = one(PUBLIC_MEMBER + "AND u.id = ?", (to_int(member_id, "member_id"),))
    if not m:
        raise ApiError("This business is not listed", 404)
    recent = one("SELECT COUNT(*) n FROM enquiries WHERE phone = ? AND created_at >= datetime('now', '-1 day')",
                 (phone,))["n"]
    if recent >= 5:
        raise ApiError("Too many enquiries today. Please try again tomorrow.", 429)
    if one("SELECT id FROM enquiries WHERE phone = ? AND member_id = ? AND created_at >= datetime('now', '-1 day')",
           (phone, m["id"])):
        raise ApiError("You already sent this business an enquiry today. They will contact you.", 409)
    message = (d.get("message") or "").strip()[:1000]
    eid = execute("INSERT INTO enquiries(member_id, name, phone, message) VALUES(?,?,?,?)",
                  (m["id"], str(name).strip()[:120], phone, message))
    execute("INSERT INTO notifications(user_id, title, body) VALUES(?,?,?)",
            (m["id"], "New customer enquiry", f"{str(name).strip()[:60]} contacted you from the website."))
    return jsonify({"ok": True, "id": eid}), 201
