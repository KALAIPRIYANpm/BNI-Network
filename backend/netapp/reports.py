"""Reports for the admin panel: traffic signal, attendance, inductions and chapter comparison.

Every report is scoped by role (HQ: all, partner: their city, leader: their chapter) and can be
downloaded with ?format=csv (opens in Excel, rupee sign included).
"""
import csv
import io
from datetime import date, timedelta

from flask import Blueprint, Response, jsonify, request

from .api_admin import admin_only, check_chapter, scope_chapter_ids, scope_sql
from .db import many, one, setting
from .errors import ApiError, to_int
from .stats import WINDOW_DAYS, member_stats

bp = Blueprint("reports", __name__, url_prefix="/api/admin/reports")
COLOURS = ("green", "amber", "red")


def _dates():
    """from/to query args (YYYY-MM-DD); default the last 90 days."""
    try:
        to = date.fromisoformat(request.args["to"]) if request.args.get("to") else date.today()
        frm = date.fromisoformat(request.args["from"]) if request.args.get("from") else to - timedelta(days=WINDOW_DAYS)
    except ValueError:
        raise ApiError("Dates must look like 2026-12-31")
    if frm > to:
        raise ApiError("The start date is after the end date")
    return frm.isoformat(), to.isoformat()


def _chapters():
    """Chapters in scope, optionally narrowed to ?chapter_id=."""
    s, p = scope_sql("ch.id", scope_chapter_ids())
    if request.args.get("chapter_id"):
        cid = to_int(request.args["chapter_id"], "chapter_id")
        check_chapter(cid)
        s += " AND ch.id = ?"
        p.append(cid)
    return many("SELECT ch.id, ch.name, ci.name AS city FROM chapters ch JOIN cities ci ON ci.id = ch.city_id "
                "WHERE ch.status != 'closed'" + s + " ORDER BY ci.name, ch.name", p)


def _members(chapter_id):
    return many("SELECT u.id, u.name, u.business_name, u.membership_expires, c.name AS category, "
                "u.inducted_by, u.inductions_before "
                "FROM users u LEFT JOIN categories c ON c.id = u.category_id "
                "WHERE u.chapter_id = ? AND u.status = 'active' ORDER BY u.name", (chapter_id,))


def _respond(name, payload, columns, rows):
    """JSON for the screen, or CSV (Excel-friendly) with ?format=csv."""
    if request.args.get("format") != "csv":
        return jsonify(payload)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([c[1] for c in columns])
    for r in rows:
        w.writerow(["" if r.get(c[0]) is None else r.get(c[0]) for c in columns])
    stamp = date.today().isoformat()
    return Response("﻿" + buf.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={name}-{stamp}.csv"})


def _pct(x):
    return None if x is None else round(x * 100)


# ---------------------------------------------------------------- traffic signal
@bp.get("/traffic")
@admin_only
def traffic():
    rows = []
    for ch in _chapters():
        for m in _members(ch["id"]):
            s = member_stats(m["id"])
            rows.append({
                "member": m["name"], "business": m["business_name"], "category": m["category"],
                "chapter": ch["name"], "city": ch["city"], "score": s["score"], "signal": s["score_colour"],
                "attendance_pct": _pct(s["attendance_rate"]), "referrals_given": s["referrals_given"],
                "referrals_received": s["referrals_received"], "one_to_ones": s["one_to_ones"],
                "business_generated": s["tyfcb_generated"], "business_received": s["tyfcb_received"],
                "membership_expires": m["membership_expires"],
            })
    signal = request.args.get("signal")
    if signal in COLOURS:
        rows = [r for r in rows if r["signal"] == signal]
    rows.sort(key=lambda r: (r["score"], r["member"]))
    summary = {c: sum(1 for r in rows if r["signal"] == c) for c in COLOURS}
    summary["average_score"] = round(sum(r["score"] for r in rows) / len(rows)) if rows else None
    columns = [("member", "Member"), ("business", "Business"), ("category", "Category"), ("chapter", "Chapter"),
               ("city", "City"), ("signal", "Signal"), ("score", "Score (0-100)"), ("attendance_pct", "Attendance %"),
               ("referrals_given", "Referrals given"), ("referrals_received", "Referrals received"),
               ("one_to_ones", "One-to-ones"), ("business_generated", "Business generated (Rs)"),
               ("business_received", "Business received (Rs)"), ("membership_expires", "Membership valid until")]
    return _respond("traffic-signal-report", {"window_days": WINDOW_DAYS, "summary": summary, "rows": rows},
                    columns, rows)


# ---------------------------------------------------------------- attendance
@bp.get("/attendance")
@admin_only
def attendance():
    frm, to = _dates()
    rows, meetings_total = [], 0
    for ch in _chapters():
        held = many("SELECT id FROM meetings WHERE chapter_id = ? AND status != 'cancelled' "
                    "AND meeting_date BETWEEN ? AND ? AND meeting_date <= ?", (ch["id"], frm, to, date.today().isoformat()))
        meetings_total += len(held)
        counts = {r["user_id"]: r for r in many(
            "SELECT a.user_id, "
            "SUM(CASE WHEN a.status='present' THEN 1 ELSE 0 END) AS present, SUM(CASE WHEN a.status='late' THEN 1 ELSE 0 END) AS late, "
            "SUM(CASE WHEN a.status='substitute' THEN 1 ELSE 0 END) AS substitute, SUM(CASE WHEN a.status='medical' THEN 1 ELSE 0 END) AS medical, "
            "SUM(CASE WHEN a.status='absent' THEN 1 ELSE 0 END) AS absent FROM attendance a JOIN meetings m ON m.id = a.meeting_id "
            "WHERE m.chapter_id = ? AND m.status != 'cancelled' AND m.meeting_date BETWEEN ? AND ? GROUP BY a.user_id",
            (ch["id"], frm, to))}
        for m in _members(ch["id"]):
            c = counts.get(m["id"], {})
            p, l, sub, med, ab = (int(c.get(k) or 0) for k in ("present", "late", "substitute", "medical", "absent"))
            marked = p + l + sub + med + ab
            rows.append({"member": m["name"], "business": m["business_name"], "chapter": ch["name"],
                         "meetings": len(held), "present": p, "late": l, "substitute": sub, "medical": med,
                         "absent": ab, "not_marked": max(0, len(held) - marked),
                         "attendance_pct": round((p + l + sub + med) / len(held) * 100) if held else None})
    rows.sort(key=lambda r: (r["attendance_pct"] if r["attendance_pct"] is not None else 101, r["member"]))
    rated = [r["attendance_pct"] for r in rows if r["attendance_pct"] is not None]
    summary = {"from": frm, "to": to, "meetings": meetings_total,
               "average_pct": round(sum(rated) / len(rated)) if rated else None,
               "below_75": sum(1 for x in rated if x < 75)}
    columns = [("member", "Member"), ("business", "Business"), ("chapter", "Chapter"), ("meetings", "Meetings held"),
               ("present", "Present"), ("late", "Late"), ("substitute", "Substitute"), ("medical", "Medical"),
               ("absent", "Absent"), ("not_marked", "Not marked"), ("attendance_pct", "Attendance %")]
    return _respond(f"attendance-report-{frm}-to-{to}", {"summary": summary, "rows": rows}, columns, rows)


# ---------------------------------------------------------------- chapter comparison
@bp.get("/chapters")
@admin_only
def chapters():
    frm, to = _dates()
    to_end = to + " 23:59:59"
    rows = []
    for ch in _chapters():
        members = _members(ch["id"])
        stats = [member_stats(m["id"]) for m in members]
        att = [s["attendance_rate"] for s in stats if s["attendance_rate"] is not None]
        q = lambda sql: one(sql, (ch["id"], frm, to_end))["n"]  # noqa: E731
        rows.append({
            "chapter": ch["name"], "city": ch["city"], "members": len(members),
            "green": sum(1 for s in stats if s["score_colour"] == "green"),
            "amber": sum(1 for s in stats if s["score_colour"] == "amber"),
            "red": sum(1 for s in stats if s["score_colour"] == "red"),
            "average_score": round(sum(s["score"] for s in stats) / len(stats)) if stats else None,
            "attendance_pct": round(sum(att) / len(att) * 100) if att else None,
            "referrals": q("SELECT COUNT(*) n FROM referrals r JOIN users u ON u.id = r.from_user "
                           "WHERE u.chapter_id = ? AND r.created_at BETWEEN ? AND ?"),
            "referrals_closed": q("SELECT COUNT(*) n FROM referrals r JOIN users u ON u.id = r.from_user "
                                  "WHERE u.chapter_id = ? AND r.status = 'closed' AND r.updated_at BETWEEN ? AND ?"),
            "business_closed": q("SELECT COALESCE(SUM(t.amount),0) n FROM tyfcb t JOIN users u ON u.id = t.user_id "
                                 "WHERE u.chapter_id = ? AND t.created_at BETWEEN ? AND ?"),
            "one_to_ones": q("SELECT COUNT(*) n FROM one_to_ones o JOIN users u ON u.id = o.user_a "
                             "WHERE u.chapter_id = ? AND o.met_on BETWEEN ? AND ?"),
            "visitors": q("SELECT COUNT(*) n FROM visitors WHERE chapter_id = ? AND created_at BETWEEN ? AND ?"),
            "new_members": q("SELECT COUNT(*) n FROM applications WHERE chapter_id = ? AND status = 'approved' "
                             "AND created_at BETWEEN ? AND ?"),
        })
    rows.sort(key=lambda r: -(r["average_score"] or 0))
    columns = [("chapter", "Chapter"), ("city", "City"), ("members", "Members"), ("green", "Green"),
               ("amber", "Amber"), ("red", "Red"), ("average_score", "Average score"),
               ("attendance_pct", "Attendance % (90 days)"), ("referrals", "Referrals given"),
               ("referrals_closed", "Referrals closed"), ("business_closed", "Business closed (Rs)"),
               ("one_to_ones", "One-to-ones"), ("visitors", "Visitors"), ("new_members", "New members")]
    return _respond(f"chapter-comparison-{frm}-to-{to}", {"summary": {"from": frm, "to": to}, "rows": rows},
                    columns, rows)


# ---------------------------------------------------------------- inductions
@bp.get("/inductions")
@admin_only
def inductions():
    """Who brought in how many members: before the platform + recorded here = total, ranked, plus the dates chosen.

    A member above the star threshold (setting induction_star_threshold, default 10) is starred.
    """
    frm, to = _dates()
    threshold = int(setting("induction_star_threshold") or 10)
    recorded = {r["inducted_by"]: r for r in many(
        "SELECT inducted_by, COUNT(*) AS total, MAX(inducted_on) AS last_on, "
        "SUM(CASE WHEN inducted_on BETWEEN ? AND ? THEN 1 ELSE 0 END) AS in_dates "
        "FROM users WHERE inducted_by IS NOT NULL GROUP BY inducted_by", (frm, to + " 99"))}
    names = {}
    for r in many("SELECT inducted_by, name FROM users WHERE inducted_by IS NOT NULL AND inducted_on BETWEEN ? AND ? "
                  "ORDER BY inducted_on, name", (frm, to + " 99")):
        names.setdefault(r["inducted_by"], []).append(r["name"])
    rows, missing, chapter_ids = [], 0, []
    for ch in _chapters():
        chapter_ids.append(ch["id"])
        for m in _members(ch["id"]):
            t = recorded.get(m["id"], {})
            before, here = int(m["inductions_before"] or 0), int(t.get("total") or 0)
            missing += 0 if m["inducted_by"] else 1
            rows.append({"id": m["id"], "member": m["name"], "business": m["business_name"], "chapter": ch["name"],
                         "chapter_id": ch["id"], "before": before, "recorded": here,
                         "inductions_total": before + here, "star": before + here > threshold,
                         "last_induction": (t.get("last_on") or "")[:10] or None,
                         "inductions": int(t.get("in_dates") or 0), "inducted": ", ".join(names.get(m["id"], []))})
    rows.sort(key=lambda r: (-r["inductions_total"], -r["inductions"], r["member"]))
    for i, r in enumerate(rows, start=1):
        r["rank"] = i
    latest = many(
        "SELECT u.id, u.name, u.business_name, u.inducted_on, ib.id AS inducted_by, ib.name AS inducted_by_name, "
        "ch.name AS chapter FROM users u JOIN users ib ON ib.id = u.inducted_by JOIN chapters ch ON ch.id = u.chapter_id "
        f"WHERE u.inducted_on BETWEEN ? AND ? AND u.chapter_id IN ({','.join('?' * len(chapter_ids)) or 'NULL'}) "
        "ORDER BY u.inducted_on DESC, u.id DESC LIMIT 50", (frm, to + " 99", *chapter_ids))
    summary = {"from": frm, "to": to, "threshold": threshold,
               "inductions": sum(r["inductions"] for r in rows),
               "members_inducting": sum(1 for r in rows if r["inductions"]),
               "inductions_total": sum(r["inductions_total"] for r in rows),
               "members_over": sum(1 for r in rows if r["star"]),
               "missing_inducted_by": missing}
    columns = [("rank", "Rank"), ("member", "Member"), ("business", "Business"), ("chapter", "Chapter"),
               ("before", "Before platform"), ("recorded", "Recorded here"), ("inductions_total", "Total"),
               ("last_induction", "Last induction"), ("inductions", "Inductions in these dates"),
               ("inducted", "Members inducted in these dates")]
    csv_rows = [{**r, "member": r["member"] + (" *" if r["star"] else "")} for r in rows]
    return _respond(f"inductions-report-{frm}-to-{to}", {"summary": summary, "rows": rows, "latest": latest},
                    columns, csv_rows)
