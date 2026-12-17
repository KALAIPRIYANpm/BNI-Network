"""Admin: chapter details page, attendance register, member logins (credentials) and roster import."""
import csv
import io
import secrets
from datetime import date, timedelta

from flask import Blueprint, Response, g, jsonify, request
from werkzeug.security import generate_password_hash

from .api_admin import _meeting_in_scope, _member_in_scope, admin_only, check_chapter
from .db import audit, execute, get_db, many, one
from .errors import ApiError, body, require
from .roster import import_members, parse
from .stats import member_stats
from .timeutil import local_now

bp = Blueprint("chapters_admin", __name__, url_prefix="/api/admin")
ATTENDED = ("present", "late", "substitute", "medical")
STATUSES = ("present", "late", "absent", "substitute", "medical")
PASSWORD_ALPHABET = "abcdefghjkmnpqrstuvwxyz"   # no i, l, o: easy to read out over the phone


def _chapter(cid):
    check_chapter(cid)
    ch = one("SELECT ch.*, ci.name AS city, ci.state FROM chapters ch JOIN cities ci ON ci.id = ch.city_id "
             "WHERE ch.id = ?", (cid,))
    if not ch:
        raise ApiError("Chapter not found", 404)
    return ch


def chapter_overview(cid, since_days=90):
    """Facts shown on a chapter page (admin and member app): leaders, members, categories, meetings, attendance."""
    today = local_now().date()
    since = (today - timedelta(days=since_days)).isoformat()
    members = many(
        "SELECT u.id, u.name, u.business_name, u.phone, u.role, u.leader_title, u.photo_url, "
        "cat.name AS category, cat.industry_group FROM users u LEFT JOIN categories cat ON cat.id = u.category_id "
        "WHERE u.chapter_id = ? AND u.status = 'active' ORDER BY u.name", (cid,))
    held = many("SELECT id, meeting_date FROM meetings WHERE chapter_id = ? AND status != 'cancelled' "
                "AND meeting_date >= ? AND meeting_date <= ? ORDER BY meeting_date", (cid, since, today.isoformat()))
    attended = one(
        "SELECT COUNT(*) n FROM attendance a JOIN meetings m ON m.id = a.meeting_id JOIN users u ON u.id = a.user_id "
        "WHERE m.chapter_id = ? AND m.status != 'cancelled' AND m.meeting_date >= ? AND m.meeting_date <= ? "
        "AND u.status = 'active' AND a.status IN ('present','late','substitute','medical')",
        (cid, since, today.isoformat()))["n"]
    possible = len(held) * len(members)
    groups = {}
    for m in members:
        groups.setdefault(m["industry_group"] or "Other", set()).add(m["category"] or "—")
    return {
        "leaders": [m for m in members if m["leader_title"] or m["role"] == "chapter_leader"],
        "members": members,
        "member_count": len(members),
        "category_count": len({m["category"] for m in members if m["category"]}),
        "industry_groups": sorted(({"group": k, "categories": len(v)} for k, v in groups.items()),
                                  key=lambda x: -x["categories"]),
        "upcoming_meetings": many(
            "SELECT id, meeting_date, start_time, status FROM meetings WHERE chapter_id = ? AND meeting_date >= ? "
            "AND status != 'cancelled' ORDER BY meeting_date LIMIT 6", (cid, today.isoformat())),
        "meetings_held_90d": len(held),
        "attendance_pct_90d": round(attended / possible * 100) if possible else None,
        "referrals_90d": one("SELECT COUNT(*) n FROM referrals r JOIN users u ON u.id = r.from_user "
                             "WHERE u.chapter_id = ? AND r.created_at >= ?", (cid, since))["n"],
        "business_closed_total": one("SELECT COALESCE(SUM(t.amount),0) n FROM tyfcb t JOIN users u ON u.id = t.user_id "
                                     "WHERE u.chapter_id = ?", (cid,))["n"],
        "top_inducters": many(
            "SELECT * FROM (SELECT u.id, u.name, u.business_name, u.inductions_before + "
            "(SELECT COUNT(*) FROM users x WHERE x.inducted_by = u.id) AS inductions FROM users u "
            "WHERE u.chapter_id = ? AND u.status = 'active') t WHERE inductions > 0 "
            "ORDER BY inductions DESC, name LIMIT 5", (cid,)),
    }


# ---------------------------------------------------------------- chapter page
@bp.get("/chapters/<int:cid>/details")
@admin_only
def chapter_details(cid):
    ch = _chapter(cid)
    ov = chapter_overview(cid)
    logins = {r["id"] for r in many("SELECT id FROM users WHERE chapter_id = ? AND status='active' "
                                    "AND password_hash IS NOT NULL", (cid,))}
    for m in ov["members"]:
        m["has_login"] = 1 if m["id"] in logins else 0
    ov["with_login"] = len(logins)
    ov["without_phone"] = sum(1 for m in ov["members"] if not m["phone"])
    ov["pending_applications"] = one("SELECT COUNT(*) n FROM applications WHERE chapter_id = ? AND status='pending'",
                                     (cid,))["n"]
    return jsonify({**ch, **ov})


# ---------------------------------------------------------------- attendance
def _register(cid, date_from, date_to):
    meetings = many("SELECT id, meeting_date, start_time, status FROM meetings WHERE chapter_id = ? "
                    "AND meeting_date >= ? AND meeting_date <= ? ORDER BY meeting_date", (cid, date_from, date_to))
    members = many("SELECT id, name, business_name FROM users WHERE chapter_id = ? AND status = 'active' "
                   "ORDER BY name", (cid,))
    marks = {}
    if meetings:
        for r in many("SELECT a.meeting_id, a.user_id, a.status FROM attendance a JOIN meetings m ON m.id = a.meeting_id "
                      "WHERE m.chapter_id = ? AND m.meeting_date >= ? AND m.meeting_date <= ?",
                      (cid, date_from, date_to)):
            marks[(r["meeting_id"], r["user_id"])] = r["status"]
    counted = [m for m in meetings if m["status"] != "cancelled"]
    for u in members:
        u["marks"] = {str(m["id"]): marks.get((m["id"], u["id"])) for m in meetings}
        done = [marks.get((m["id"], u["id"])) for m in counted if marks.get((m["id"], u["id"]))]
        u["marked"] = len(done)
        u["attended"] = sum(1 for s in done if s in ATTENDED)
        u["absent"] = sum(1 for s in done if s == "absent")
        u["attendance_pct"] = round(u["attended"] / len(done) * 100) if done else None
    for m in meetings:
        statuses = [marks.get((m["id"], u["id"])) for u in members]
        m["attended"] = sum(1 for s in statuses if s in ATTENDED)
        m["absent"] = sum(1 for s in statuses if s == "absent")
        m["unmarked"] = sum(1 for s in statuses if not s)
    return meetings, members


@bp.get("/chapters/<int:cid>/attendance")
@admin_only
def attendance_register(cid):
    ch = _chapter(cid)
    today = local_now().date()
    date_to = request.args.get("to") or today.isoformat()
    date_from = request.args.get("from") or (today - timedelta(days=90)).isoformat()
    for v in (date_from, date_to):
        try:
            date.fromisoformat(v)
        except ValueError:
            raise ApiError("Dates must look like 2027-01-31")
    meetings, members = _register(cid, date_from, date_to)
    if request.args.get("format") == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Member", "Business"] + [m["meeting_date"] for m in meetings] + ["Attended", "Absent", "Attendance %"])
        for u in members:
            w.writerow([u["name"], u["business_name"] or ""] + [u["marks"][str(m["id"])] or "" for m in meetings]
                       + [u["attended"], u["absent"], "" if u["attendance_pct"] is None else u["attendance_pct"]])
        return Response(buf.getvalue(), mimetype="text/csv", headers={
            "Content-Disposition": f"attachment; filename=attendance-{ch['name'].replace(' ', '-')}-{date_from}-{date_to}.csv"})
    return jsonify({"chapter": ch, "from": date_from, "to": date_to, "meetings": meetings, "members": members})


@bp.post("/meetings/<int:mid>/attendance/bulk")
@admin_only
def bulk_attendance(mid):
    """Mark many members at once: the ones listed in user_ids, or everyone not marked yet."""
    m = _meeting_in_scope(mid)
    d = body()
    status = require(d, "status")[0]
    if status not in STATUSES:
        raise ApiError("Unknown attendance status")
    members = {r["id"] for r in many("SELECT id FROM users WHERE chapter_id = ? AND status = 'active'",
                                     (m["chapter_id"],))}
    if d.get("user_ids"):
        ids = {int(x) for x in d["user_ids"]}
        if not ids <= members:
            raise ApiError("Some of those people are not active members of this chapter")
        replace = True
    else:
        marked = {r["user_id"] for r in many("SELECT user_id FROM attendance WHERE meeting_id = ?", (mid,))}
        ids, replace = members - marked, False
    db = get_db()
    for uid in ids:
        if replace:
            db.execute("INSERT INTO attendance(meeting_id, user_id, status) VALUES(?,?,?) "
                       "ON CONFLICT(meeting_id, user_id) DO UPDATE SET status = excluded.status", (mid, uid, status))
        else:
            db.execute("INSERT INTO attendance(meeting_id, user_id, status) VALUES(?,?,?) "
                       "ON CONFLICT(meeting_id, user_id) DO NOTHING", (mid, uid, status))
    db.commit()
    audit(g.user["id"], f"attendance_bulk_{status}", "meetings", mid)
    return jsonify({"ok": True, "marked": len(ids)})


@bp.patch("/meetings/<int:mid>")
@admin_only
def update_meeting(mid):
    """Move the start time, add notes, cancel a meeting or re-open a closed one."""
    _meeting_in_scope(mid)
    d = {k: v for k, v in body().items() if k in ("start_time", "notes", "status")}
    if "status" in d and d["status"] not in ("scheduled", "closed", "cancelled"):
        raise ApiError("Status must be scheduled, closed or cancelled")
    if "start_time" in d and not d["start_time"]:
        raise ApiError("Enter a start time")
    if "notes" in d:
        d["notes"] = (d["notes"] or "").strip() or None
    if d:
        execute(f"UPDATE meetings SET {', '.join(k + ' = ?' for k in d)} WHERE id = ?", (*d.values(), mid))
    return jsonify(one("SELECT * FROM meetings WHERE id = ?", (mid,)))


# ---------------------------------------------------------------- member logins
def new_password():
    """Easy to read and type on a phone: e.g. 'kuvx-4827'."""
    return ("".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(4)) + "-"
            + "".join(secrets.choice("23456789") for _ in range(4)))


def _login_card(m, password):
    url = request.host_url.rstrip("/") + "/app/"
    return {"id": m["id"], "name": m["name"], "phone": m["phone"], "password": password, "app_url": url,
            "message": (f"Hello {m['name']}, your member app login is ready.\n"
                        f"Open: {url}\nMobile: {(m['phone'] or '').replace('+91', '')}\nPassword: {password}\n"
                        "Please change the password after you log in (Profile > Change password).")}


@bp.post("/members/<int:uid>/credentials")
@admin_only
def give_credentials(uid):
    """Set (or reset) a member's app password. Returned once, so the admin can share it with the member."""
    m = _member_in_scope(uid)
    if m["status"] != "active":
        raise ApiError("Activate the member first")
    if not m["phone"]:
        raise ApiError("Add a mobile number for this member first: they log in with it")
    if m["role"] in ("super_admin", "partner") and g.user["role"] != "super_admin":
        raise ApiError("Only HQ can reset this person's password", 403)
    password = (body().get("password") or "").strip() or new_password()
    if len(password) < 6:
        raise ApiError("Password must be at least 6 characters")
    # A new password logs the member out everywhere else.
    execute("UPDATE users SET password_hash = ?, token_version = token_version + 1 WHERE id = ?",
            (generate_password_hash(password), uid))
    audit(g.user["id"], "give_credentials", "users", uid)
    return jsonify(_login_card(m, password))


@bp.post("/chapters/<int:cid>/credentials")
@admin_only
def chapter_credentials(cid):
    """Give app logins to every member of a chapter who has none yet (or to everyone with reset_all)."""
    _chapter(cid)
    reset_all = bool(body().get("reset_all"))
    sql = "SELECT * FROM users WHERE chapter_id = ? AND status = 'active' AND phone IS NOT NULL"
    # Resetting everyone never touches leaders: their password is also their admin panel login.
    sql += " AND role = 'member'" if reset_all else " AND role IN ('member', 'chapter_leader') AND password_hash IS NULL"
    cards = []
    db = get_db()
    for m in many(sql + " ORDER BY name", (cid,)):
        password = new_password()
        db.execute("UPDATE users SET password_hash = ?, token_version = token_version + 1 WHERE id = ?",
                   (generate_password_hash(password), m["id"]))
        cards.append(_login_card(m, password))
    db.commit()
    audit(g.user["id"], "chapter_credentials", "chapters", cid)
    return jsonify({"count": len(cards), "logins": cards})


# ---------------------------------------------------------------- roster import
@bp.post("/chapters/<int:cid>/import")
@admin_only
def import_roster(cid):
    """Body: {csv: "...", dry_run: true|false}. Categories that don't exist are created (HQ only)."""
    _chapter(cid)
    d = body()
    records = parse(require(d, "csv")[0])
    report = import_members(cid, records, dry_run=d.get("dry_run", True) is not False,
                            create_categories=g.user["role"] == "super_admin", actor_id=g.user["id"])
    return jsonify(report)
