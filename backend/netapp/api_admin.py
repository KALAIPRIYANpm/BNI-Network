"""Admin endpoints for HQ (super_admin), city partners and chapter leaders.

Scope rules:
  super_admin    - everything
  partner        - chapters in cities where they are the partner
  chapter_leader - their own chapter
"""
import csv
import io
import os
import re
import secrets
import string
import uuid
from datetime import date, timedelta

from flask import Blueprint, Response, current_app, g, jsonify, request
from werkzeug.security import generate_password_hash

from .auth import ADMIN_ROLES, normalize_phone, public_user, roles_required
from .db import (DEFAULT_SETTINGS, audit, execute, get_db, get_settings, many, one, programme_fees,
                 save_settings)
from .errors import ApiError, body, pick, require, to_int
from .payments import create_payment, mark_paid
from .bootstrap import storage_is_temporary
from .seats import check_seat
from .stats import chapter_summary
from .timeutil import local_now

bp = Blueprint("admin", __name__, url_prefix="/api/admin")
admin_only = roles_required(*ADMIN_ROLES)
hq_only = roles_required("super_admin")
hq_or_partner = roles_required("super_admin", "partner")
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


# ---------------------------------------------------------------- scope helpers
def scope_chapter_ids():
    """None means all chapters."""
    u = g.user
    if u["role"] == "super_admin":
        return None
    if u["role"] == "partner":
        return [r["id"] for r in many(
            "SELECT ch.id FROM chapters ch JOIN cities ci ON ci.id = ch.city_id WHERE ci.partner_user_id = ?",
            (u["id"],))]
    return [u["chapter_id"]] if u["chapter_id"] else []


def scope_city_ids():
    if g.user["role"] == "super_admin":
        return None
    if g.user["role"] == "partner":
        return [r["id"] for r in many("SELECT id FROM cities WHERE partner_user_id = ?", (g.user["id"],))]
    ch = one("SELECT city_id FROM chapters WHERE id = ?", (g.user["chapter_id"],)) if g.user["chapter_id"] else None
    return [ch["city_id"]] if ch else []


def check_chapter(chapter_id):
    ids = scope_chapter_ids()
    if ids is not None and int(chapter_id) not in ids:
        raise ApiError("That chapter is outside your area", 403)


def scope_sql(column, ids):
    """Return (' AND column IN (...)', params) or ('', [])."""
    if ids is None:
        return "", []
    if not ids:
        return " AND 1 = 0", []
    return f" AND {column} IN ({','.join('?' * len(ids))})", list(ids)


# ---------------------------------------------------------------- settings & uploads
@bp.get("/settings")
@admin_only
def get_all_settings():
    return jsonify(get_settings())


HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
INT_KEYS = {"annual_fee", "joining_fee", "fee_hq_pct", "fee_partner_pct", "fee_chapter_pct",
            "joining_hq_pct", "event_partner_pct", "late_after_minutes",
            "udyamini_fee", "yuva_fee", "programme_joining_fee", "induction_star_threshold"}
PROGRAMMES = ("business", "udyamini", "yuva")
CHAPTER_TYPES = ("mixed", "women", "campus")


@bp.put("/settings")
@hq_only
def put_settings():
    d = pick(body(), DEFAULT_SETTINGS.keys())
    for k in INT_KEYS & d.keys():
        d[k] = to_int(d[k], k, minimum=0)
    for k in ("primary_color", "accent_color"):
        if k in d and not HEX.match(str(d[k])):
            raise ApiError(f"{k} must look like #1F3864")
    merged = {**get_settings(), **d}
    if merged["fee_hq_pct"] + merged["fee_partner_pct"] + merged["fee_chapter_pct"] != 100:
        raise ApiError("HQ, partner and chapter fee shares must add up to 100")
    for k in ("joining_hq_pct", "event_partner_pct"):
        if merged[k] > 100:
            raise ApiError(f"{k} can't be more than 100")
    save_settings(d)
    audit(g.user["id"], "update_settings", "settings")
    return jsonify(get_settings())


@bp.post("/upload")
@admin_only
def upload():
    f = request.files.get("file")
    if not f or not f.filename:
        raise ApiError("No file uploaded")
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp", ".svg"):
        raise ApiError("Upload a PNG, JPG, WEBP or SVG image")
    name = uuid.uuid4().hex + ext
    f.save(os.path.join(current_app.config["UPLOAD_DIR"], name))
    return jsonify({"url": f"/uploads/{name}"}), 201


# ---------------------------------------------------------------- dashboard
@bp.get("/dashboard")
@admin_only
def dashboard():
    ids = scope_chapter_ids()
    ch_sql, ch_p = scope_sql("chapter_id", ids)
    since90 = (date.today() - timedelta(days=90)).isoformat()
    since30 = (date.today() - timedelta(days=30)).isoformat()
    month = date.today().isoformat()[:7]
    r = {
        "members": one(f"SELECT COUNT(*) n FROM users WHERE status='active' AND chapter_id IS NOT NULL{ch_sql}", ch_p)["n"],
        "chapters": one(f"SELECT COUNT(*) n FROM chapters WHERE status != 'closed'{scope_sql('id', ids)[0]}",
                        scope_sql("id", ids)[1])["n"],
        "pending_applications": one(f"SELECT COUNT(*) n FROM applications WHERE status='pending'{ch_sql}", ch_p)["n"],
        "visitors_30d": one(f"SELECT COUNT(*) n FROM visitors WHERE created_at >= ?{ch_sql}", [since30] + ch_p)["n"],
        "referrals_90d": one(
            "SELECT COUNT(*) n FROM referrals r JOIN users u ON u.id = r.from_user WHERE r.created_at >= ?"
            + scope_sql("u.chapter_id", ids)[0], [since90] + scope_sql("u.chapter_id", ids)[1])["n"],
        "tyfcb_total": one(
            "SELECT COALESCE(SUM(t.amount),0) n FROM tyfcb t JOIN users u ON u.id = t.user_id WHERE 1=1"
            + scope_sql("u.chapter_id", ids)[0], scope_sql("u.chapter_id", ids)[1])["n"],
        "pending_payments": one(f"SELECT COUNT(*) n FROM payments WHERE status='pending'{ch_sql}", ch_p)["n"],
        "enquiries_30d": one(
            "SELECT COUNT(*) n FROM enquiries e JOIN users u ON u.id = e.member_id WHERE e.created_at >= ?"
            + scope_sql("u.chapter_id", ids)[0], [since30] + scope_sql("u.chapter_id", ids)[1])["n"],
        "expiring_30d": one(
            "SELECT COUNT(*) n FROM users WHERE status='active' AND membership_expires IS NOT NULL "
            f"AND membership_expires <= ?{ch_sql}", [(date.today() + timedelta(days=30)).isoformat()] + ch_p)["n"],
    }
    r["storage_temporary"] = storage_is_temporary()
    if g.user["role"] in ("super_admin", "partner"):
        party = "hq" if g.user["role"] == "super_admin" else "partner"
        c_sql, c_p = scope_sql("city_id", scope_city_ids())
        r["revenue_this_month"] = one(
            f"SELECT COALESCE(SUM(amount),0) n FROM ledger WHERE party = ? AND period = ?{c_sql}",
            [party, month] + c_p)["n"]
        r["revenue_by_month"] = many(
            f"SELECT period, SUM(amount) AS amount FROM ledger WHERE party = ?{c_sql} "
            "GROUP BY period ORDER BY period DESC LIMIT 12", [party] + c_p)
    r["chapters_table"] = many(
        "SELECT ch.id, ch.name, ci.name AS city, ch.status, "
        "(SELECT COUNT(*) FROM users u WHERE u.chapter_id = ch.id AND u.status='active') AS members, "
        "(SELECT COUNT(*) FROM referrals rf JOIN users u ON u.id = rf.from_user "
        " WHERE u.chapter_id = ch.id AND rf.created_at >= ?) AS referrals_90d "
        "FROM chapters ch JOIN cities ci ON ci.id = ch.city_id WHERE 1=1"
        + scope_sql("ch.id", ids)[0] + " ORDER BY members DESC", [since90] + scope_sql("ch.id", ids)[1])
    return jsonify(r)


# ---------------------------------------------------------------- cities & partners
@bp.get("/cities")
@admin_only
def list_cities():
    s, p = scope_sql("ci.id", scope_city_ids())
    return jsonify(many(
        "SELECT ci.*, pu.name AS partner_name, pu.email AS partner_email, "
        "(SELECT COUNT(*) FROM chapters ch WHERE ch.city_id = ci.id AND ch.status != 'closed') AS chapters "
        "FROM cities ci LEFT JOIN users pu ON pu.id = ci.partner_user_id WHERE 1=1" + s + " ORDER BY ci.name", p))


@bp.post("/cities")
@hq_only
def create_city():
    d = body()
    name = require(d, "name")[0]
    cid = execute("INSERT INTO cities(name, state, tier, franchise_fee) VALUES(?,?,?,?)",
                  (name.strip(), d.get("state"), d.get("tier", "Tier 2"), to_int(d.get("franchise_fee", 0), "franchise_fee", 0)))
    audit(g.user["id"], "create_city", "cities", cid)
    return jsonify(one("SELECT * FROM cities WHERE id = ?", (cid,))), 201


@bp.patch("/cities/<int:cid>")
@hq_only
def update_city(cid):
    d = pick(body(), ("name", "state", "tier", "franchise_fee", "active", "partner_user_id"))
    if d:
        execute(f"UPDATE cities SET {', '.join(k + ' = ?' for k in d)} WHERE id = ?", (*d.values(), cid))
    return jsonify(one("SELECT * FROM cities WHERE id = ?", (cid,)))


@bp.post("/partners")
@hq_only
def create_partner():
    """Create a city partner login and attach them to a city."""
    d = body()
    name, email, password, city_id = require(d, "name", "email", "password", "city_id")
    if len(password) < 8:
        raise ApiError("Password must be at least 8 characters")
    if not one("SELECT id FROM cities WHERE id = ?", (city_id,)):
        raise ApiError("City not found", 404)
    phone = normalize_phone(d["phone"]) if d.get("phone") else None
    uid = execute("INSERT INTO users(name, email, phone, password_hash, role, business_name) "
                  "VALUES(?,?,?,?, 'partner', ?)",
                  (name, email.strip().lower(), phone, generate_password_hash(password), d.get("business_name")))
    execute("UPDATE cities SET partner_user_id = ? WHERE id = ?", (uid, city_id))
    audit(g.user["id"], "create_partner", "users", uid)
    return jsonify(public_user(one("SELECT * FROM users WHERE id = ?", (uid,)))), 201


# ---------------------------------------------------------------- chapters
def _flag(v):
    """1/0 from a checkbox, bool, number or text."""
    return 1 if v in (True, 1, "1", "true", "on", "yes") else 0


@bp.get("/chapters")
@admin_only
def list_chapters():
    s, p = scope_sql("ch.id", scope_chapter_ids())
    return jsonify(many(
        "SELECT ch.*, ci.name AS city, "
        "(SELECT COUNT(*) FROM users u WHERE u.chapter_id = ch.id AND u.status='active') AS members "
        "FROM chapters ch JOIN cities ci ON ci.id = ch.city_id WHERE 1=1" + s + " ORDER BY ci.name, ch.name", p))


@bp.post("/chapters")
@hq_or_partner
def create_chapter():
    d = body()
    name, city_id = require(d, "name", "city_id")
    cities = scope_city_ids()
    if cities is not None and int(city_id) not in cities:
        raise ApiError("You can only add chapters in your own city", 403)
    if d.get("meeting_day", "Wednesday") not in DAYS:
        raise ApiError("meeting_day must be a weekday name")
    if d.get("chapter_type", "mixed") not in CHAPTER_TYPES:
        raise ApiError("chapter_type must be mixed, women or campus")
    cid = execute("INSERT INTO chapters(name, city_id, meeting_day, meeting_time, venue, status, chapter_type, about, "
                  "category_exclusive) VALUES(?,?,?,?,?,?,?,?,?)",
                  (name.strip(), city_id, d.get("meeting_day") or "Wednesday", d.get("meeting_time") or "07:30",
                   d.get("venue") or None, d.get("status") or "forming", d.get("chapter_type") or "mixed",
                   d.get("about") or None, _flag(d.get("category_exclusive", 1))))
    audit(g.user["id"], "create_chapter", "chapters", cid)
    return jsonify(one("SELECT * FROM chapters WHERE id = ?", (cid,))), 201


@bp.patch("/chapters/<int:cid>")
@admin_only
def update_chapter(cid):
    check_chapter(cid)
    d = pick(body(), ("name", "meeting_day", "meeting_time", "venue", "status", "chapter_type", "about",
                      "category_exclusive"))
    if "name" in d and not str(d["name"] or "").strip():
        raise ApiError("Chapter name can't be empty")
    if "category_exclusive" in d:
        d["category_exclusive"] = _flag(d["category_exclusive"])
        if d["category_exclusive"]:
            clash = one("SELECT cat.name, COUNT(*) AS n FROM users u JOIN categories cat ON cat.id = u.category_id "
                        "WHERE u.chapter_id = ? AND u.status = 'active' GROUP BY cat.id, cat.name HAVING COUNT(*) > 1 "
                        "LIMIT 1", (cid,))
            if clash:
                raise ApiError(f"{clash['n']} members share the category {clash['name']}. Move one of them to "
                               "another category before allowing only one member per category.", 409)
    for k in ("venue", "about"):
        if k in d and not d[k]:
            d[k] = None
    if "chapter_type" in d and d["chapter_type"] not in CHAPTER_TYPES:
        raise ApiError("chapter_type must be mixed, women or campus")
    if "meeting_day" in d and d["meeting_day"] not in DAYS:
        raise ApiError("meeting_day must be a weekday name")
    if d:
        execute(f"UPDATE chapters SET {', '.join(k + ' = ?' for k in d)} WHERE id = ?", (*d.values(), cid))
    return jsonify(one("SELECT * FROM chapters WHERE id = ?", (cid,)))


@bp.get("/chapters/<int:cid>/report")
@admin_only
def chapter_report(cid):
    check_chapter(cid)
    return jsonify(chapter_summary(cid))


@bp.get("/chapters/<int:cid>/seats")
@admin_only
def chapter_seats(cid):
    """Category seats: which are filled and by whom."""
    check_chapter(cid)
    return jsonify(many(
        "SELECT c.id, c.name, c.industry_group, c.priority, u.id AS member_id, u.name AS member "
        "FROM categories c LEFT JOIN users u ON u.category_id = c.id AND u.chapter_id = ? AND u.status='active' "
        "WHERE c.active = 1 ORDER BY (u.id IS NULL), c.priority, c.industry_group, c.name", (cid,)))


# ---------------------------------------------------------------- categories
@bp.get("/categories")
@admin_only
def list_categories():
    return jsonify(many("SELECT * FROM categories ORDER BY industry_group, name"))


@bp.post("/categories")
@hq_only
def create_category():
    d = body()
    name, group = require(d, "name", "industry_group")
    if d.get("priority", "Optional") not in ("Core", "Recommended", "Optional"):
        raise ApiError("priority must be Core, Recommended or Optional")
    cid = execute("INSERT INTO categories(code, name, industry_group, priority) VALUES(?,?,?,?)",
                  (d.get("code"), name.strip(), group.strip(), d.get("priority", "Optional")))
    return jsonify(one("SELECT * FROM categories WHERE id = ?", (cid,))), 201


@bp.patch("/categories/<int:cid>")
@hq_only
def update_category(cid):
    d = pick(body(), ("name", "industry_group", "priority", "active", "code"))
    if d:
        execute(f"UPDATE categories SET {', '.join(k + ' = ?' for k in d)} WHERE id = ?", (*d.values(), cid))
    return jsonify(one("SELECT * FROM categories WHERE id = ?", (cid,)))


# ---------------------------------------------------------------- visitors & applications
@bp.get("/visitors")
@admin_only
def list_visitors():
    s, p = scope_sql("v.chapter_id", scope_chapter_ids())
    return jsonify(many("SELECT v.*, ch.name AS chapter, ib.name AS invited_by_name FROM visitors v "
                        "LEFT JOIN chapters ch ON ch.id = v.chapter_id LEFT JOIN users ib ON ib.id = v.invited_by "
                        "WHERE 1=1" + s + " ORDER BY v.created_at DESC LIMIT 500", p))


@bp.patch("/visitors/<int:vid>")
@admin_only
def update_visitor(vid):
    v = one("SELECT * FROM visitors WHERE id = ?", (vid,))
    if not v:
        raise ApiError("Visitor not found", 404)
    check_chapter(v["chapter_id"])
    d = body()
    if "status" in d:
        if d["status"] not in ("booked", "attended", "applied", "no_show", "not_interested"):
            raise ApiError("Unknown status")
        execute("UPDATE visitors SET status = ? WHERE id = ?", (d["status"], vid))
    if "invited_by" in d:
        execute("UPDATE visitors SET invited_by = ? WHERE id = ?", (_inductor(d["invited_by"]), vid))
    return jsonify(one("SELECT * FROM visitors WHERE id = ?", (vid,)))


def _inductor(value, member_id=None):
    """Check the member picked as 'inducted by' / 'invited by'; blank clears it."""
    if value in (None, ""):
        return None
    uid = to_int(value, "inducted_by")
    if member_id is not None and uid == member_id:
        raise ApiError("A member can't induct themselves")
    u = one("SELECT id, chapter_id FROM users WHERE id = ?", (uid,))
    if not u or not u["chapter_id"]:
        raise ApiError("Pick a member for 'inducted by'")
    check_chapter(u["chapter_id"])
    return uid


def _induction_date(value):
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        raise ApiError("Induction date must look like 2026-12-31")


@bp.get("/applications")
@admin_only
def list_applications():
    s, p = scope_sql("a.chapter_id", scope_chapter_ids())
    status = request.args.get("status")
    if status:
        s += " AND a.status = ?"
        p.append(status)
    return jsonify(many(
        "SELECT a.*, ch.name AS chapter, c.name AS category, "
        "CASE WHEN ch.category_exclusive = 1 THEN (SELECT u.name FROM users u WHERE u.chapter_id = a.chapter_id "
        " AND u.category_id = a.category_id AND u.status='active' LIMIT 1) END AS category_taken_by, "
        "(SELECT v.invited_by FROM visitors v WHERE v.phone = a.phone AND v.invited_by IS NOT NULL "
        " ORDER BY v.id DESC LIMIT 1) AS visitor_invited_by, ib.name AS inducted_by_name "
        "FROM applications a LEFT JOIN users nu ON nu.id = a.user_id LEFT JOIN users ib ON ib.id = nu.inducted_by "
        "LEFT JOIN chapters ch ON ch.id = a.chapter_id "
        "LEFT JOIN categories c ON c.id = a.category_id WHERE 1=1" + s + " ORDER BY a.created_at DESC", p))


@bp.post("/applications/<int:aid>/approve")
@admin_only
def approve_application(aid):
    a = one("SELECT * FROM applications WHERE id = ?", (aid,))
    if not a or a["status"] != "pending":
        raise ApiError("Application not found or already decided", 404)
    d = body()
    chapter_id = d.get("chapter_id") or a["chapter_id"]
    category_id = d.get("category_id") or a["category_id"]
    if not chapter_id or not category_id:
        raise ApiError("Pick a chapter and a category for this member")
    chapter_id, category_id = to_int(chapter_id, "chapter_id"), to_int(category_id, "category_id")
    check_chapter(chapter_id)
    programme = d.get("programme") or a.get("programme") or "business"
    if programme not in PROGRAMMES:
        raise ApiError("Programme must be business, udyamini or yuva")
    existing = one("SELECT * FROM users WHERE phone = ?", (a["phone"],))
    inducted_by = _inductor(d.get("inducted_by"), existing["id"] if existing else None)
    if existing and existing["status"] == "active":
        raise ApiError("A member with this phone number already exists", 409)
    check_seat(chapter_id, category_id, existing["id"] if existing else None)
    if existing:
        execute("UPDATE users SET status='active', name=?, business_name=?, email=COALESCE(?, email), "
                "chapter_id=?, category_id=?, about=COALESCE(?, about), role='member' WHERE id=?",
                (a["name"], a["business_name"], a["email"], chapter_id, category_id, a["about"], existing["id"]))
        uid = existing["id"]
    else:
        uid = execute("INSERT INTO users(phone, email, name, business_name, category_id, chapter_id, about) "
                      "VALUES(?,?,?,?,?,?,?)",
                      (a["phone"], a["email"], a["name"], a["business_name"], category_id, chapter_id, a["about"]))
    execute("UPDATE applications SET status='approved', reviewed_by=?, user_id=?, chapter_id=?, category_id=? "
            "WHERE id=?", (g.user["id"], uid, chapter_id, category_id, aid))
    if inducted_by:
        execute("UPDATE users SET inducted_by = ?, inducted_on = ? WHERE id = ?",
                (inducted_by, local_now().date().isoformat(), uid))
    sponsor_id = None
    if programme != "business":
        sponsor_id = d.get("sponsor_id") or (one("SELECT id FROM sponsors WHERE kind='launch_offer' AND active=1 "
                                                 "ORDER BY id LIMIT 1") or {}).get("id")
        execute("UPDATE users SET programme=?, sponsor_id=?, programme_joined=COALESCE(programme_joined, ?) "
                "WHERE id=?", (programme, sponsor_id, local_now().date().isoformat(), uid))
    pay = d.get("payment")
    if pay:  # fees received offline (UPI / bank / cash)
        s = get_settings()
        mode, ref = pay.get("mode", "upi"), pay.get("reference")
        annual, joining = programme_fees(programme, s)
        payer = a["name"]
        if sponsor_id and pay.get("paid_by_sponsor"):
            payer = (one("SELECT name FROM sponsors WHERE id = ?", (sponsor_id,)) or {}).get("name") or payer
        if pay.get("include_joining", True) and joining > 0:
            mark_paid(create_payment(uid, "joining", joining, mode, ref, payer,
                                     chapter_id=chapter_id, recorded_by=g.user["id"]))
        mark_paid(create_payment(uid, "annual", int(pay.get("amount") or annual), mode, ref, payer,
                                 chapter_id=chapter_id, recorded_by=g.user["id"]))
    execute("INSERT INTO notifications(user_id, title, body) VALUES(?,?,?)",
            (uid, "Welcome!", "Your membership is approved. See you at the next meeting."))
    audit(g.user["id"], "approve_application", "applications", aid)
    return jsonify(public_user(one("SELECT * FROM users WHERE id = ?", (uid,))))


@bp.post("/applications/<int:aid>/reject")
@admin_only
def reject_application(aid):
    a = one("SELECT * FROM applications WHERE id = ?", (aid,))
    if not a or a["status"] != "pending":
        raise ApiError("Application not found or already decided", 404)
    check_chapter(a["chapter_id"])
    execute("UPDATE applications SET status='rejected', notes=?, reviewed_by=? WHERE id=?",
            (body().get("notes"), g.user["id"], aid))
    return jsonify({"ok": True})


# ---------------------------------------------------------------- members
def _member_in_scope(uid):
    m = one("SELECT * FROM users WHERE id = ?", (uid,))
    if not m:
        raise ApiError("Member not found", 404)
    if m["chapter_id"]:
        check_chapter(m["chapter_id"])
    elif g.user["role"] != "super_admin":
        raise ApiError("That member is outside your area", 403)
    return m


MEMBER_LIST = ("SELECT u.id, u.name, u.phone, u.email, u.role, u.leader_title, u.business_name, u.status, "
               "u.membership_expires, u.created_at, u.category_id, cat.name AS category, u.chapter_id, "
               "u.programme, u.mentor_id, u.sponsor_id, u.inducted_by, u.inducted_on, ib.name AS inducted_by_name, "
               "u.inductions_before, (SELECT COUNT(*) FROM users x WHERE x.inducted_by = u.id) AS inductions_recorded, "
               "u.inductions_before + (SELECT COUNT(*) FROM users x WHERE x.inducted_by = u.id) AS inductions, "
               "CASE WHEN u.password_hash IS NULL THEN 0 ELSE 1 END AS has_login, "
               "ch.name AS chapter, ci.name AS city FROM users u "
               "LEFT JOIN categories cat ON cat.id = u.category_id LEFT JOIN chapters ch ON ch.id = u.chapter_id "
               "LEFT JOIN cities ci ON ci.id = ch.city_id LEFT JOIN users ib ON ib.id = u.inducted_by ")


@bp.get("/members")
@admin_only
def list_members():
    s, p = scope_sql("u.chapter_id", scope_chapter_ids())
    if request.args.get("chapter_id"):
        s += " AND u.chapter_id = ?"
        p.append(to_int(request.args["chapter_id"], "chapter_id"))
    if request.args.get("q"):
        s += " AND (u.name LIKE ? OR u.business_name LIKE ? OR u.phone LIKE ? OR cat.name LIKE ?)"
        p += [f"%{request.args['q'].strip()}%"] * 4
    if request.args.get("status"):
        s += " AND u.status = ?"
        p.append(request.args["status"])
    if request.args.get("programme"):
        s += " AND u.programme = ?"
        p.append(request.args["programme"])
    return jsonify(many(MEMBER_LIST + "WHERE u.chapter_id IS NOT NULL" + s + " ORDER BY u.name LIMIT 1000", p))


@bp.post("/members")
@admin_only
def create_member():
    d = body()
    name, phone, chapter_id = require(d, "name", "phone", "chapter_id")
    chapter_id = to_int(chapter_id, "chapter_id")
    check_chapter(chapter_id)
    phone = normalize_phone(phone)
    if one("SELECT id FROM users WHERE phone = ?", (phone,)):
        raise ApiError("A member with this mobile number already exists", 409)
    category_id = to_int(d["category_id"], "category_id") if d.get("category_id") else None
    check_seat(chapter_id, category_id)
    inducted_by = _inductor(d.get("inducted_by"))
    inducted_on = _induction_date(d.get("inducted_on")) or (local_now().date().isoformat() if inducted_by else None)
    uid = execute("INSERT INTO users(phone, email, name, business_name, category_id, chapter_id, membership_expires, "
                  "inducted_by, inducted_on) VALUES(?,?,?,?,?,?,?,?,?)",
                  (phone, (d.get("email") or "").strip().lower() or None, name.strip(),
                   (d.get("business_name") or "").strip() or None, category_id, chapter_id,
                   d.get("membership_expires") or None, inducted_by, inducted_on))
    audit(g.user["id"], "create_member", "users", uid)
    return jsonify(one(MEMBER_LIST + "WHERE u.id = ?", (uid,))), 201


@bp.patch("/members/<int:uid>")
@admin_only
def update_member(uid):
    m = one("SELECT * FROM users WHERE id = ?", (uid,))
    if not m or not m["chapter_id"]:
        raise ApiError("Member not found", 404)
    check_chapter(m["chapter_id"])
    d = pick(body(), ("name", "business_name", "email", "category_id", "chapter_id", "status",
                      "membership_expires", "leader_title", "role", "inducted_by", "inducted_on",
                      "inductions_before"))
    for k in ("business_name", "email", "category_id", "membership_expires", "leader_title"):
        if k in d and (d[k] is None or str(d[k]).strip() == ""):
            d[k] = None                      # blank = cleared (an empty email would break the email check)
    if d.get("email"):
        d["email"] = str(d["email"]).strip().lower()
    if "inducted_by" in d:
        d["inducted_by"] = _inductor(d["inducted_by"], uid)
    if "inducted_on" in d:
        d["inducted_on"] = _induction_date(d["inducted_on"])
    if d.get("inducted_by") and d["inducted_by"] != m["inducted_by"] and not d.get("inducted_on") \
            and not m["inducted_on"]:
        d["inducted_on"] = local_now().date().isoformat()     # newly recorded without a date: count it from today
    if "inductions_before" in d:
        d["inductions_before"] = to_int(d["inductions_before"] or 0, "Inductions before the platform", minimum=0)
    if "name" in d and not str(d["name"] or "").strip():
        raise ApiError("Name can't be empty")
    if not d.get("chapter_id", m["chapter_id"]):
        raise ApiError("A member must belong to a chapter")
    if "chapter_id" in d:
        check_chapter(d["chapter_id"])
    if {"category_id", "chapter_id", "status"} & d.keys() and d.get("status", m["status"]) == "active":
        check_seat(d.get("chapter_id", m["chapter_id"]), d.get("category_id", m["category_id"]), uid)
    if "role" in d:
        if g.user["role"] != "super_admin" and d["role"] not in ("member", "chapter_leader"):
            raise ApiError("Only HQ can give that role", 403)
        if d["role"] not in ("member", "chapter_leader", "partner", "super_admin"):
            raise ApiError("Unknown role")
    if body().get("phone"):
        d["phone"] = normalize_phone(body()["phone"])
        clash = one("SELECT name FROM users WHERE phone = ? AND id != ?", (d["phone"], uid))
        if clash:
            raise ApiError(f"That mobile number is already used by {clash['name']}", 409)
    if d:
        execute(f"UPDATE users SET {', '.join(k + ' = ?' for k in d)} WHERE id = ?", (*d.values(), uid))
        if d.get("status") == "inactive":
            execute("UPDATE users SET token_version = token_version + 1 WHERE id = ?", (uid,))
    audit(g.user["id"], "update_member", "users", uid)
    return jsonify(one(MEMBER_LIST + "WHERE u.id = ?", (uid,)))


@bp.post("/members/<int:uid>/admin-access")
@admin_only
def grant_admin_access(uid):
    """Give a chapter leader an email + password for the admin panel."""
    m = _member_in_scope(uid)
    d = body()
    email, password = require(d, "email", "password")
    if len(password) < 8:
        raise ApiError("Password must be at least 8 characters")
    role = "chapter_leader" if m["role"] == "member" else m["role"]
    execute("UPDATE users SET email = ?, password_hash = ?, role = ?, leader_title = COALESCE(?, leader_title) "
            "WHERE id = ?", (email.strip().lower(), generate_password_hash(password), role, d.get("leader_title"), uid))
    audit(g.user["id"], "grant_admin_access", "users", uid)
    return jsonify(public_user(one("SELECT * FROM users WHERE id = ?", (uid,))))


# ---------------------------------------------------------------- meetings
def _code():
    alphabet = string.ascii_uppercase.replace("O", "").replace("I", "") + "23456789"
    return "".join(secrets.choice(alphabet) for _ in range(6))


@bp.get("/meetings")
@admin_only
def list_meetings():
    s, p = scope_sql("m.chapter_id", scope_chapter_ids())
    if request.args.get("chapter_id"):
        s += " AND m.chapter_id = ?"
        p.append(to_int(request.args["chapter_id"], "chapter_id"))
    return jsonify(many(
        "SELECT m.*, ch.name AS chapter, "
        "(SELECT COUNT(*) FROM attendance a WHERE a.meeting_id = m.id AND a.status IN ('present','late','substitute')) "
        "AS attended, (SELECT COUNT(*) FROM users u WHERE u.chapter_id = m.chapter_id AND u.status='active') AS members "
        "FROM meetings m JOIN chapters ch ON ch.id = m.chapter_id WHERE 1=1" + s
        + " ORDER BY m.meeting_date DESC LIMIT 200", p))


@bp.post("/meetings")
@admin_only
def create_meeting():
    d = body()
    chapter_id, meeting_date = require(d, "chapter_id", "meeting_date")
    check_chapter(chapter_id)
    ch = one("SELECT * FROM chapters WHERE id = ?", (chapter_id,))
    mid = execute("INSERT INTO meetings(chapter_id, meeting_date, start_time, checkin_code) VALUES(?,?,?,?)",
                  (chapter_id, meeting_date, d.get("start_time") or ch["meeting_time"], _code()))
    return jsonify(one("SELECT * FROM meetings WHERE id = ?", (mid,))), 201


@bp.post("/meetings/generate")
@admin_only
def generate_meetings():
    """Create the next N weekly meetings on the chapter's meeting day."""
    d = body()
    chapter_id = require(d, "chapter_id")[0]
    check_chapter(chapter_id)
    weeks = min(to_int(d.get("weeks", 8), "weeks", 1), 52)
    ch = one("SELECT * FROM chapters WHERE id = ?", (chapter_id,))
    today = local_now().date()
    first = today + timedelta(days=(DAYS.index(ch["meeting_day"]) - today.weekday()) % 7)
    created = 0
    for i in range(weeks):
        day = (first + timedelta(weeks=i)).isoformat()
        if not one("SELECT id FROM meetings WHERE chapter_id = ? AND meeting_date = ?", (chapter_id, day)):
            execute("INSERT INTO meetings(chapter_id, meeting_date, start_time, checkin_code) VALUES(?,?,?,?)",
                    (chapter_id, day, ch["meeting_time"], _code()))
            created += 1
    return jsonify({"created": created})


def _meeting_in_scope(mid):
    m = one("SELECT m.*, ch.name AS chapter FROM meetings m JOIN chapters ch ON ch.id = m.chapter_id "
            "WHERE m.id = ?", (mid,))
    if not m:
        raise ApiError("Meeting not found", 404)
    check_chapter(m["chapter_id"])
    return m


def _meeting_payload(mid):
    m = _meeting_in_scope(mid)
    m["attendance"] = many(
        "SELECT u.id AS user_id, u.name, u.business_name, a.status, a.checked_in_at FROM users u "
        "LEFT JOIN attendance a ON a.user_id = u.id AND a.meeting_id = ? "
        "WHERE u.chapter_id = ? AND u.status = 'active' ORDER BY u.name", (mid, m["chapter_id"]))
    return m


@bp.get("/meetings/<int:mid>")
@admin_only
def meeting_detail(mid):
    return jsonify(_meeting_payload(mid))


@bp.post("/meetings/<int:mid>/attendance")
@admin_only
def set_attendance(mid):
    m = _meeting_in_scope(mid)
    d = body()
    user_id = to_int(require(d, "user_id")[0], "user_id")
    status = d.get("status") or None
    if status and status not in ("present", "late", "absent", "substitute", "medical"):
        raise ApiError("Unknown attendance status")
    if not one("SELECT id FROM users WHERE id = ? AND chapter_id = ?", (user_id, m["chapter_id"])):
        raise ApiError("That person is not a member of this chapter", 400)
    if status is None:                      # "—": clear the mark
        execute("DELETE FROM attendance WHERE meeting_id = ? AND user_id = ?", (mid, user_id))
    else:
        execute("INSERT INTO attendance(meeting_id, user_id, status) VALUES(?,?,?) "
                "ON CONFLICT(meeting_id, user_id) DO UPDATE SET status = excluded.status", (mid, user_id, status))
    return jsonify({"ok": True, "status": status})


@bp.post("/meetings/<int:mid>/close")
@admin_only
def close_meeting(mid):
    m = _meeting_in_scope(mid)
    get_db().execute(
        "INSERT INTO attendance(meeting_id, user_id, status) SELECT ?, u.id, 'absent' FROM users u "
        "WHERE u.chapter_id = ? AND u.status = 'active' "
        "AND NOT EXISTS (SELECT 1 FROM attendance a WHERE a.meeting_id = ? AND a.user_id = u.id)",
        (mid, m["chapter_id"], mid))
    get_db().execute("UPDATE meetings SET status='closed' WHERE id = ?", (mid,))
    get_db().commit()
    return jsonify(_meeting_payload(mid))


@bp.post("/meetings/<int:mid>/new-code")
@admin_only
def new_code(mid):
    _meeting_in_scope(mid)
    execute("UPDATE meetings SET checkin_code = ? WHERE id = ?", (_code(), mid))
    return jsonify(one("SELECT * FROM meetings WHERE id = ?", (mid,)))


# ---------------------------------------------------------------- referrals (read-only)
@bp.get("/referrals")
@admin_only
def list_referrals():
    s, p = scope_sql("fu.chapter_id", scope_chapter_ids())
    return jsonify(many(
        "SELECT r.*, fu.name AS from_name, tu.name AS to_name, ch.name AS chapter, "
        "(SELECT COALESCE(SUM(t.amount),0) FROM tyfcb t WHERE t.referral_id = r.id) AS closed_value "
        "FROM referrals r JOIN users fu ON fu.id = r.from_user JOIN users tu ON tu.id = r.to_user "
        "LEFT JOIN chapters ch ON ch.id = fu.chapter_id WHERE 1=1" + s + " ORDER BY r.created_at DESC LIMIT 500", p))


# ---------------------------------------------------------------- website enquiries (read-only)
@bp.get("/enquiries")
@admin_only
def list_enquiries():
    s, p = scope_sql("u.chapter_id", scope_chapter_ids())
    return jsonify(many(
        "SELECT e.id, e.name, e.phone, e.message, e.status, e.created_at, u.name AS member, "
        "u.business_name, ch.name AS chapter FROM enquiries e JOIN users u ON u.id = e.member_id "
        "LEFT JOIN chapters ch ON ch.id = u.chapter_id WHERE 1=1" + s + " ORDER BY e.created_at DESC LIMIT 500", p))


# ---------------------------------------------------------------- payments & finance
@bp.get("/payments")
@admin_only
def list_payments():
    s, p = scope_sql("p.city_id", scope_city_ids())
    if g.user["role"] == "chapter_leader":
        s, p = scope_sql("p.chapter_id", scope_chapter_ids())
    if request.args.get("status"):
        s += " AND p.status = ?"
        p.append(request.args["status"])
    return jsonify(many(
        "SELECT p.*, COALESCE(u.name, p.payer_name) AS payer, ch.name AS chapter, ci.name AS city "
        "FROM payments p LEFT JOIN users u ON u.id = p.user_id LEFT JOIN chapters ch ON ch.id = p.chapter_id "
        "LEFT JOIN cities ci ON ci.id = p.city_id WHERE 1=1" + s + " ORDER BY p.created_at DESC LIMIT 500", p))


@bp.post("/payments")
@hq_or_partner
def record_payment():
    d = body()
    purpose, amount = require(d, "purpose", "amount")
    amount = to_int(amount, "amount", 1)
    user_id = d.get("user_id")
    if user_id:
        u = one("SELECT chapter_id FROM users WHERE id = ?", (user_id,))
        if not u:
            raise ApiError("Member not found", 404)
        if u["chapter_id"]:
            check_chapter(u["chapter_id"])
    city_id = d.get("city_id")
    if city_id and scope_city_ids() is not None and int(city_id) not in scope_city_ids():
        raise ApiError("That city is outside your area", 403)
    if purpose == "franchise" and g.user["role"] != "super_admin":
        raise ApiError("Only HQ records franchise fees", 403)
    pid = create_payment(user_id, purpose, amount, d.get("mode", "upi"), d.get("reference"), d.get("payer_name"),
                         city_id=city_id, chapter_id=d.get("chapter_id"), recorded_by=g.user["id"])
    if d.get("mark_paid", True):
        mark_paid(pid)
    return jsonify(one("SELECT * FROM payments WHERE id = ?", (pid,))), 201


@bp.post("/payments/<int:pid>/confirm")
@hq_or_partner
def confirm_payment(pid):
    p = one("SELECT * FROM payments WHERE id = ?", (pid,))
    if not p:
        raise ApiError("Payment not found", 404)
    cities = scope_city_ids()
    if cities is not None and p["city_id"] not in cities:
        raise ApiError("That payment is outside your area", 403)
    return jsonify(mark_paid(pid, reference=body().get("reference")))


@bp.post("/payments/<int:pid>/reject")
@hq_or_partner
def reject_payment(pid):
    p = one("SELECT * FROM payments WHERE id = ?", (pid,))
    if not p or p["status"] != "pending":
        raise ApiError("Only pending payments can be rejected", 400)
    cities = scope_city_ids()
    if cities is not None and p["city_id"] not in cities:
        raise ApiError("That payment is outside your area", 403)
    execute("UPDATE payments SET status='failed' WHERE id = ?", (pid,))
    return jsonify({"ok": True})


@bp.get("/finance")
@hq_or_partner
def finance():
    period = request.args.get("period") or date.today().isoformat()[:7]
    s, p = scope_sql("l.city_id", scope_city_ids())
    by_party = many(f"SELECT party, SUM(amount) AS amount FROM ledger l WHERE period = ?{s} GROUP BY party",
                    [period] + p)
    partners = many(
        "SELECT ci.id AS city_id, ci.name AS city, pu.name AS partner, "
        "COALESCE((SELECT SUM(amount) FROM ledger l WHERE l.city_id = ci.id AND l.party='partner' AND l.period = ?),0) AS due, "
        "po.amount AS paid_amount, po.reference AS paid_reference, po.paid_at "
        "FROM cities ci LEFT JOIN users pu ON pu.id = ci.partner_user_id "
        "LEFT JOIN payouts po ON po.city_id = ci.id AND po.period = ? WHERE ci.partner_user_id IS NOT NULL"
        + scope_sql("ci.id", scope_city_ids())[0], [period, period] + scope_sql("ci.id", scope_city_ids())[1])
    funds = many(
        "SELECT ch.id AS chapter_id, ch.name AS chapter, SUM(l.amount) AS amount FROM ledger l "
        "JOIN chapters ch ON ch.id = l.chapter_id WHERE l.party = 'chapter_fund'" + s
        + " GROUP BY ch.id ORDER BY ch.name", p)
    return jsonify({"period": period, "by_party": by_party, "partner_payouts": partners, "chapter_funds_all_time": funds})


@bp.post("/payouts")
@hq_only
def record_payout():
    d = body()
    city_id, period = require(d, "city_id", "period")
    due = one("SELECT COALESCE(SUM(amount),0) n FROM ledger WHERE city_id = ? AND party='partner' AND period = ?",
              (city_id, period))["n"]
    if due <= 0:
        raise ApiError("Nothing is due for that city and month")
    pid = execute("INSERT INTO payouts(city_id, period, amount, reference) VALUES(?,?,?,?)",
                  (city_id, period, due, d.get("reference")))
    audit(g.user["id"], "record_payout", "payouts", pid)
    return jsonify(one("SELECT * FROM payouts WHERE id = ?", (pid,))), 201


# ---------------------------------------------------------------- exports
EXPORTS = {
    "members": MEMBER_LIST + "WHERE u.chapter_id IS NOT NULL ORDER BY u.name",
    "referrals": "SELECT r.*, fu.name AS from_name, tu.name AS to_name FROM referrals r "
                 "JOIN users fu ON fu.id = r.from_user JOIN users tu ON tu.id = r.to_user ORDER BY r.id",
    "tyfcb": "SELECT * FROM tyfcb ORDER BY id",
    "payments": "SELECT * FROM payments ORDER BY id",
    "ledger": "SELECT * FROM ledger ORDER BY id",
    "applications": "SELECT * FROM applications ORDER BY id",
}


@bp.get("/export/<name>.csv")
@hq_only
def export_csv(name):
    if name not in EXPORTS:
        raise ApiError("Unknown export", 404)
    data = many(EXPORTS[name])
    buf = io.StringIO()
    if data:
        w = csv.DictWriter(buf, fieldnames=list(data[0].keys()))
        w.writeheader()
        w.writerows(data)
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={name}.csv"})
