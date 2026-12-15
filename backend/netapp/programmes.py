"""Udyamini (women) and Yuva (youth) programmes.

Everything a 6-month pilot and a CSR impact report need:
  sponsors      who pays for programme seats (the network's own launch offer now, a CSR company later)
  participants  members tagged udyamini / yuva, with mentor and sponsor
  surveys       baseline at joining, midline, endline at month 6 (sales, income, bank, Udyam, UPI...)
  outcomes      loans, jobs, businesses started, hires, internships, orders
  impact        one dashboard (and Excel download) comparing baseline with latest, plus cost per person

Scope follows the admin rules: HQ sees all, partners their cities, chapter leaders their chapter.
"""
import csv
import io
from datetime import date

from flask import Blueprint, Response, g, jsonify, request

from .api_admin import admin_only, check_chapter, hq_only, scope_chapter_ids, scope_sql
from .auth import login_required
from .db import audit, execute, get_settings, many, one, programme_fees
from .errors import ApiError, body, pick, require, to_int
from .stats import attendance_rate
from .timeutil import local_now

bp = Blueprint("programmes", __name__, url_prefix="/api/admin/programmes")
member_bp = Blueprint("my_programme", __name__, url_prefix="/api/me")

PROGRAMMES = ("udyamini", "yuva")
LABEL = {"business": "Business", "udyamini": "Udyamini (women)", "yuva": "Yuva (youth)"}
SPONSOR_KINDS = ("launch_offer", "csr", "ngo", "other")
STAGES = ("baseline", "midline", "endline")
OUTCOME_KINDS = ("loan", "job", "business_started", "hire", "internship", "training", "order", "other")
SURVEY_INT = ("monthly_sales", "monthly_income", "employees")
SURVEY_FLAGS = ("has_bank_account", "has_udyam", "uses_upi", "has_gst", "online_presence")
YOUTH_STATUS = ("student", "unemployed", "employed", "running_business", "other")


def _today():
    return local_now().date().isoformat()


def _date(value, field):
    if not value:
        return _today()
    try:
        return date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        raise ApiError(f"{field} must look like 2027-03-31")


# ---------------------------------------------------------------- participants (shared helpers)
def _participant_filter():
    """SQL + params for programme participants in the caller's scope, with optional filters."""
    s, p = scope_sql("u.chapter_id", scope_chapter_ids())
    s += " AND u.programme IN ('udyamini','yuva')"
    if request.args.get("programme"):
        if request.args["programme"] not in PROGRAMMES:
            raise ApiError("programme must be udyamini or yuva")
        s += " AND u.programme = ?"
        p.append(request.args["programme"])
    if request.args.get("sponsor_id"):
        s += " AND u.sponsor_id = ?"
        p.append(to_int(request.args["sponsor_id"], "sponsor_id"))
    if request.args.get("chapter_id"):
        cid = to_int(request.args["chapter_id"], "chapter_id")
        check_chapter(cid)
        s += " AND u.chapter_id = ?"
        p.append(cid)
    if request.args.get("status"):
        s += " AND u.status = ?"
        p.append(request.args["status"])
    return s, p


PARTICIPANT = ("SELECT u.id, u.name, u.phone, u.business_name, u.status, u.programme, u.programme_joined, "
               "u.chapter_id, ch.name AS chapter, ci.name AS city, cat.name AS category, "
               "u.mentor_id, m.name AS mentor, m.business_name AS mentor_business, "
               "u.sponsor_id, sp.name AS sponsor, sp.kind AS sponsor_kind "
               "FROM users u LEFT JOIN chapters ch ON ch.id = u.chapter_id "
               "LEFT JOIN cities ci ON ci.id = ch.city_id LEFT JOIN categories cat ON cat.id = u.category_id "
               "LEFT JOIN users m ON m.id = u.mentor_id LEFT JOIN sponsors sp ON sp.id = u.sponsor_id ")


def _surveys(uid):
    return {r["stage"]: r for r in many("SELECT * FROM programme_surveys WHERE user_id = ?", (uid,))}


def _metrics(p):
    """Per-participant numbers since they joined the programme."""
    since = (p.get("programme_joined") or _today())[:10]
    uid = p["id"]
    att = attendance_rate(uid, p["chapter_id"], since)
    business = one("SELECT COALESCE(SUM(amount),0) AS n FROM tyfcb WHERE user_id = ? AND substr(created_at,1,10) >= ?",
                   (uid, since))["n"]
    referrals = one("SELECT COUNT(*) AS n FROM referrals WHERE to_user = ? AND substr(created_at,1,10) >= ?",
                    (uid, since))["n"]
    fees = one("SELECT COALESCE(SUM(amount),0) AS n FROM payments WHERE user_id = ? AND status = 'paid' "
               "AND purpose IN ('joining','annual','renewal')", (uid,))["n"]
    outcomes = many("SELECT kind, COALESCE(SUM(quantity),0) AS qty, COALESCE(SUM(amount),0) AS amount "
                    "FROM programme_outcomes WHERE user_id = ? GROUP BY kind", (uid,))
    sv = _surveys(uid)
    base = sv.get("baseline")
    latest = sv.get("endline") or sv.get("midline")
    change = None
    if base and latest and base.get("monthly_sales"):
        change = round((latest["monthly_sales"] or 0) / base["monthly_sales"] - 1, 3)
    return {
        "attendance_rate": None if att is None else round(att, 3),
        "business_received": business,
        "referrals_received": referrals,
        "fees_paid": fees,
        "outcomes": {o["kind"]: {"count": o["qty"], "amount": o["amount"]} for o in outcomes},
        "baseline_done": bool(base),
        "endline_done": "endline" in sv,
        "baseline_sales": base["monthly_sales"] if base else None,
        "latest_sales": latest["monthly_sales"] if latest else None,
        "sales_change": change,
    }


def _participant(uid):
    p = one(PARTICIPANT + "WHERE u.id = ?", (uid,))
    if not p:
        raise ApiError("Member not found", 404)
    if p["chapter_id"]:
        check_chapter(p["chapter_id"])
    return p


# ---------------------------------------------------------------- sponsors
@bp.get("/sponsors")
@admin_only
def list_sponsors():
    return jsonify(many(
        "SELECT sp.*, (SELECT COUNT(*) FROM users u WHERE u.sponsor_id = sp.id) AS participants "
        "FROM sponsors sp ORDER BY sp.active DESC, sp.kind = 'launch_offer' DESC, sp.name"))


@bp.post("/sponsors")
@hq_only
def create_sponsor():
    d = body()
    name = require(d, "name")[0].strip()
    kind = d.get("kind", "csr")
    if kind not in SPONSOR_KINDS:
        raise ApiError("kind must be launch_offer, csr, ngo or other")
    sid = execute("INSERT INTO sponsors(name, kind, contact_name, phone, email, notes) VALUES(?,?,?,?,?,?)",
                  (name, kind, d.get("contact_name"), d.get("phone"), d.get("email"), d.get("notes")))
    audit(g.user["id"], "create_sponsor", "sponsors", sid)
    return jsonify(one("SELECT * FROM sponsors WHERE id = ?", (sid,))), 201


@bp.patch("/sponsors/<int:sid>")
@hq_only
def update_sponsor(sid):
    if not one("SELECT id FROM sponsors WHERE id = ?", (sid,)):
        raise ApiError("Sponsor not found", 404)
    d = pick(body(), ("name", "kind", "contact_name", "phone", "email", "notes", "active"))
    if "kind" in d and d["kind"] not in SPONSOR_KINDS:
        raise ApiError("kind must be launch_offer, csr, ngo or other")
    if d:
        execute(f"UPDATE sponsors SET {', '.join(k + ' = ?' for k in d)} WHERE id = ?", (*d.values(), sid))
    audit(g.user["id"], "update_sponsor", "sponsors", sid)
    return jsonify(one("SELECT * FROM sponsors WHERE id = ?", (sid,)))


@bp.post("/sponsors/<int:sid>/assign")
@hq_only
def assign_sponsor(sid):
    """Move participants to a sponsor, e.g. when a CSR company takes over launch-offer seats after the pilot.
    Body: {"user_ids": [...]} or {"from_sponsor_id": 1, "programme": "udyamini"}."""
    if not one("SELECT id FROM sponsors WHERE id = ?", (sid,)):
        raise ApiError("Sponsor not found", 404)
    d = body()
    if d.get("user_ids"):
        ids = [to_int(x, "user_ids") for x in d["user_ids"]]
        q = ",".join("?" * len(ids))
        n = execute(f"UPDATE users SET sponsor_id = ? WHERE programme IN ('udyamini','yuva') AND id IN ({q})",
                    (sid, *ids))
    else:
        src = to_int(require(d, "from_sponsor_id")[0], "from_sponsor_id")
        sql, params = "UPDATE users SET sponsor_id = ? WHERE sponsor_id = ?", [sid, src]
        if d.get("programme") in PROGRAMMES:
            sql += " AND programme = ?"
            params.append(d["programme"])
        execute(sql, params)
    audit(g.user["id"], "assign_sponsor", "sponsors", sid)
    return jsonify({"ok": True, "participants": one("SELECT COUNT(*) AS n FROM users WHERE sponsor_id = ?", (sid,))["n"]})


# ---------------------------------------------------------------- participants
@bp.get("/participants")
@admin_only
def list_participants():
    s, p = _participant_filter()
    out = []
    for r in many(PARTICIPANT + "WHERE 1=1" + s + " ORDER BY u.programme, u.name", p):
        out.append({**r, **_metrics(r)})
    return jsonify(out)


@bp.get("/participants/<int:uid>")
@admin_only
def participant_detail(uid):
    p = _participant(uid)
    return jsonify({
        **p, **_metrics(p),
        "surveys": _surveys(uid),
        "outcome_list": many("SELECT o.*, u.name AS recorded_by_name FROM programme_outcomes o "
                             "LEFT JOIN users u ON u.id = o.recorded_by WHERE o.user_id = ? "
                             "ORDER BY o.outcome_date DESC, o.id DESC", (uid,)),
    })


@bp.patch("/participants/<int:uid>")
@admin_only
def update_participant(uid):
    """Put a member into a programme (or back to business), set mentor and sponsor."""
    m = one("SELECT * FROM users WHERE id = ?", (uid,))
    if not m or not m["chapter_id"]:
        raise ApiError("Member not found", 404)
    check_chapter(m["chapter_id"])
    d = pick(body(), ("programme", "mentor_id", "sponsor_id", "programme_joined"))
    if "programme" in d:
        if d["programme"] not in ("business",) + PROGRAMMES:
            raise ApiError("programme must be business, udyamini or yuva")
        if d["programme"] != "business" and not m["programme_joined"] and "programme_joined" not in d:
            d["programme_joined"] = _today()
        if d["programme"] != "business" and not m["sponsor_id"] and "sponsor_id" not in d:
            offer = one("SELECT id FROM sponsors WHERE kind = 'launch_offer' AND active = 1 ORDER BY id LIMIT 1")
            d["sponsor_id"] = offer["id"] if offer else None
    if "programme_joined" in d and d["programme_joined"]:
        d["programme_joined"] = _date(d["programme_joined"], "programme_joined")
    if d.get("mentor_id"):
        mentor = one("SELECT id, chapter_id, status FROM users WHERE id = ?", (d["mentor_id"],))
        if not mentor or mentor["status"] != "active":
            raise ApiError("Mentor not found", 404)
        if int(d["mentor_id"]) == uid:
            raise ApiError("A member can't mentor themselves")
        if mentor["chapter_id"]:
            check_chapter(mentor["chapter_id"])
    if d.get("sponsor_id") and not one("SELECT id FROM sponsors WHERE id = ?", (d["sponsor_id"],)):
        raise ApiError("Sponsor not found", 404)
    if d:
        execute(f"UPDATE users SET {', '.join(k + ' = ?' for k in d)} WHERE id = ?", (*d.values(), uid))
        if d.get("mentor_id"):
            execute("INSERT INTO notifications(user_id, title, body) VALUES(?,?,?)",
                    (d["mentor_id"], "You are a mentor", f"You are now mentoring {m['name']}. Plan a one-to-one this week."))
            execute("INSERT INTO notifications(user_id, title, body) VALUES(?,?,?)",
                    (uid, "Your mentor", "A mentor from your chapter has been assigned. See My programme in the app."))
    audit(g.user["id"], "update_participant", "users", uid)
    p = one(PARTICIPANT + "WHERE u.id = ?", (uid,))
    return jsonify({**p, **_metrics(p)} if p["programme"] != "business" else p)


def _survey_values(d):
    vals = {}
    for k in SURVEY_INT:
        if d.get(k) not in (None, ""):
            vals[k] = to_int(d[k], k, minimum=0)
    for k in SURVEY_FLAGS:
        if k in d and d[k] is not None and d[k] != "":
            vals[k] = 1 if d[k] in (True, 1, "1", "true", "yes") else 0
    if d.get("confidence") not in (None, ""):
        vals["confidence"] = to_int(d["confidence"], "confidence", minimum=1)
        if vals["confidence"] > 5:
            raise ApiError("confidence must be 1 to 5")
    if d.get("status_text"):
        if d["status_text"] not in YOUTH_STATUS:
            raise ApiError("status_text must be student, unemployed, employed, running_business or other")
        vals["status_text"] = d["status_text"]
    if d.get("notes"):
        vals["notes"] = str(d["notes"])[:2000]
    return vals


@bp.put("/participants/<int:uid>/surveys/<stage>")
@admin_only
def save_survey(uid, stage):
    """Create or replace the baseline / midline / endline answers."""
    if stage not in STAGES:
        raise ApiError("stage must be baseline, midline or endline")
    p = _participant(uid)
    if p["programme"] not in PROGRAMMES:
        raise ApiError("Put the member in Udyamini or Yuva first")
    d = body()
    vals = _survey_values(d)
    vals["survey_date"] = _date(d.get("survey_date"), "survey_date")
    vals["recorded_by"] = g.user["id"]
    execute("DELETE FROM programme_surveys WHERE user_id = ? AND stage = ?", (uid, stage))
    cols = ["user_id", "stage", *vals.keys()]
    execute(f"INSERT INTO programme_surveys({', '.join(cols)}) VALUES({', '.join('?' * len(cols))})",
            (uid, stage, *vals.values()))
    audit(g.user["id"], f"survey_{stage}", "users", uid)
    return jsonify(_surveys(uid)[stage])


@bp.post("/participants/<int:uid>/outcomes")
@admin_only
def add_outcome(uid):
    p = _participant(uid)
    if p["programme"] not in PROGRAMMES:
        raise ApiError("Put the member in Udyamini or Yuva first")
    return jsonify(_insert_outcome(uid, body(), verified=True)), 201


def _insert_outcome(uid, d, verified):
    kind = require(d, "kind")[0]
    if kind not in OUTCOME_KINDS:
        raise ApiError("kind must be one of: " + ", ".join(OUTCOME_KINDS))
    amount = to_int(d["amount"], "amount", minimum=0) if d.get("amount") not in (None, "") else None
    qty = to_int(d.get("quantity") or 1, "quantity", minimum=1)
    oid = execute("INSERT INTO programme_outcomes(user_id, kind, outcome_date, amount, quantity, details, verified, "
                  "recorded_by) VALUES(?,?,?,?,?,?,?,?)",
                  (uid, kind, _date(d.get("outcome_date"), "outcome_date"), amount, qty,
                   (d.get("details") or "")[:1000] or None, 1 if verified else 0, g.user["id"]))
    return one("SELECT * FROM programme_outcomes WHERE id = ?", (oid,))


@bp.patch("/outcomes/<int:oid>")
@admin_only
def update_outcome(oid):
    o = one("SELECT * FROM programme_outcomes WHERE id = ?", (oid,))
    if not o:
        raise ApiError("Outcome not found", 404)
    _participant(o["user_id"])
    d = pick(body(), ("verified", "details", "amount", "quantity", "outcome_date"))
    if "verified" in d:
        d["verified"] = 1 if d["verified"] in (True, 1, "1", "true") else 0
    if "outcome_date" in d:
        d["outcome_date"] = _date(d["outcome_date"], "outcome_date")
    if d:
        execute(f"UPDATE programme_outcomes SET {', '.join(k + ' = ?' for k in d)} WHERE id = ?", (*d.values(), oid))
    return jsonify(one("SELECT * FROM programme_outcomes WHERE id = ?", (oid,)))


@bp.delete("/outcomes/<int:oid>")
@admin_only
def delete_outcome(oid):
    o = one("SELECT * FROM programme_outcomes WHERE id = ?", (oid,))
    if not o:
        raise ApiError("Outcome not found", 404)
    _participant(o["user_id"])
    execute("DELETE FROM programme_outcomes WHERE id = ?", (oid,))
    audit(g.user["id"], "delete_outcome", "programme_outcomes", oid)
    return jsonify({"ok": True})


# ---------------------------------------------------------------- impact report
def _share(rows, key):
    vals = [r[key] for r in rows if r.get(key) is not None]
    return None if not vals else round(sum(1 for v in vals if v) / len(vals), 3)


def _impact(participants):
    n = len(participants)
    ids = [p["id"] for p in participants]
    if not n:
        return {"participants": 0}
    q = ",".join("?" * n)
    metrics = {p["id"]: _metrics(p) for p in participants}
    base = {r["user_id"]: r for r in many(f"SELECT * FROM programme_surveys WHERE stage = 'baseline' AND user_id IN ({q})", ids)}
    latest = {}
    for r in many(f"SELECT * FROM programme_surveys WHERE stage IN ('midline','endline') AND user_id IN ({q}) "
                  "ORDER BY CASE stage WHEN 'midline' THEN 1 ELSE 2 END", ids):
        latest[r["user_id"]] = r   # endline overwrites midline
    paired = [(base[i], latest[i]) for i in ids if i in base and i in latest]
    sales_pairs = [(b["monthly_sales"], l["monthly_sales"]) for b, l in paired
                   if b.get("monthly_sales") and l.get("monthly_sales") is not None]
    income_pairs = [(b["monthly_income"], l["monthly_income"]) for b, l in paired
                    if b.get("monthly_income") and l.get("monthly_income") is not None]
    outcomes = {r["kind"]: r for r in many(
        f"SELECT kind, COALESCE(SUM(quantity),0) AS count, COALESCE(SUM(amount),0) AS amount, "
        f"COALESCE(SUM(CASE WHEN verified=1 THEN quantity ELSE 0 END),0) AS verified "
        f"FROM programme_outcomes WHERE user_id IN ({q}) GROUP BY kind", ids)}
    women = [p["id"] for p in participants if p["programme"] == "udyamini"]
    women_loans = 0
    if women:
        women_loans = one(f"SELECT COALESCE(SUM(quantity),0) AS n FROM programme_outcomes WHERE kind = 'loan' "
                          f"AND user_id IN ({','.join('?' * len(women))})", women)["n"]
    att = [m["attendance_rate"] for m in metrics.values() if m["attendance_rate"] is not None]
    business = sum(m["business_received"] for m in metrics.values())
    cost = sum(m["fees_paid"] for m in metrics.values())
    youth_started = [p for p in participants if p["programme"] == "yuva"]

    def avg_change(pairs):
        if not pairs:
            return None
        before, after = sum(a for a, _ in pairs), sum(b for _, b in pairs)
        return round(after / before - 1, 3) if before else None

    def flag_shift(key):
        b = [base[i][key] for i in base if base[i].get(key) is not None]
        latest_vals = [latest.get(i, base.get(i))[key] for i in ids
                       if (latest.get(i) or base.get(i)) and (latest.get(i) or base.get(i)).get(key) is not None]
        return {"baseline": None if not b else round(sum(b) / len(b), 3),
                "now": None if not latest_vals else round(sum(latest_vals) / len(latest_vals), 3)}

    def oc(kind):
        r = outcomes.get(kind)
        return {"count": r["count"], "amount": r["amount"], "verified": r["verified"]} if r else \
            {"count": 0, "amount": 0, "verified": 0}

    return {
        "participants": n,
        "active": sum(1 for p in participants if p["status"] == "active"),
        "by_programme": {k: sum(1 for p in participants if p["programme"] == k) for k in PROGRAMMES},
        "with_mentor": round(sum(1 for p in participants if p["mentor_id"]) / n, 3),
        "baseline_done": round(len(base) / n, 3),
        "endline_done": round(sum(1 for i in ids if i in latest) / n, 3),
        "avg_attendance": None if not att else round(sum(att) / len(att), 3),
        "business_received": business,
        "business_per_participant": round(business / n),
        "referrals_received": sum(m["referrals_received"] for m in metrics.values()),
        "sales_change": avg_change(sales_pairs),
        "sales_pairs": len(sales_pairs),
        "income_change": avg_change(income_pairs),
        "formalisation": {k: flag_shift(k) for k in ("has_bank_account", "has_udyam", "uses_upi", "online_presence")},
        "loans": oc("loan"),
        "women_loans_own_name": women_loans,
        "jobs": oc("job"),
        "internships": oc("internship"),
        "businesses_started": oc("business_started"),
        "hires": oc("hire"),
        "orders": oc("order"),
        "youth": len(youth_started),
        "seat_fees_paid": cost,
        "cost_per_participant": round(cost / n),
        "business_per_rupee": None if not cost else round(business / cost, 2),
        "sponsors": many(f"SELECT COALESCE(sp.name,'No sponsor') AS sponsor, sp.kind, COUNT(*) AS participants "
                         f"FROM users u LEFT JOIN sponsors sp ON sp.id = u.sponsor_id WHERE u.id IN ({q}) "
                         f"GROUP BY sp.id ORDER BY participants DESC", ids),
    }


@bp.get("/impact")
@admin_only
def impact():
    """Impact dashboard for the filter (?programme=, ?sponsor_id=, ?chapter_id=). Add ?format=csv for Excel."""
    s, p = _participant_filter()
    participants = many(PARTICIPANT + "WHERE 1=1" + s + " ORDER BY u.programme, u.name", p)
    if request.args.get("format") == "csv":
        return _impact_csv(participants)
    return jsonify({"summary": _impact(participants), "settings": {
        k: get_settings()[k] for k in ("udyamini_fee", "yuva_fee", "programme_joining_fee")}})


def _impact_csv(participants):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Name", "Programme", "Chapter", "City", "Business", "Joined programme", "Sponsor", "Mentor",
                "Status", "Attendance %", "Referrals received", "Business received (₹)", "Seat fees paid (₹)",
                "Baseline monthly sales (₹)", "Latest monthly sales (₹)", "Sales change %",
                "Loans", "Loan amount (₹)", "Jobs", "Internships", "Businesses started", "People hired", "Orders"])
    for p in participants:
        m = _metrics(p)
        o = m["outcomes"]
        g_ = lambda k, f="count": o.get(k, {}).get(f, 0)  # noqa: E731
        w.writerow([p["name"], LABEL[p["programme"]], p["chapter"], p["city"], p["business_name"],
                    p["programme_joined"], p["sponsor"] or "", p["mentor"] or "", p["status"],
                    "" if m["attendance_rate"] is None else round(m["attendance_rate"] * 100),
                    m["referrals_received"], m["business_received"], m["fees_paid"],
                    m["baseline_sales"] if m["baseline_sales"] is not None else "",
                    m["latest_sales"] if m["latest_sales"] is not None else "",
                    "" if m["sales_change"] is None else round(m["sales_change"] * 100),
                    g_("loan"), g_("loan", "amount"), g_("job"), g_("internship"), g_("business_started"),
                    g_("hire"), g_("order")])
    s = _impact(participants)
    if s.get("participants"):
        w.writerow([])
        w.writerow(["Summary"])
        pct = lambda x: "" if x is None else f"{round(x * 100)}%"  # noqa: E731
        for label, val in [("Participants", s["participants"]), ("Still active", s["active"]),
                           ("With a mentor", pct(s["with_mentor"])), ("Average attendance", pct(s["avg_attendance"])),
                           ("Business received (₹)", s["business_received"]),
                           ("Average sales change (baseline to latest)", pct(s["sales_change"])),
                           ("Loans", s["loans"]["count"]), ("Loan amount (₹)", s["loans"]["amount"]),
                           ("Women's loans in their own name", s["women_loans_own_name"]),
                           ("Jobs + internships", s["jobs"]["count"] + s["internships"]["count"]),
                           ("Businesses started", s["businesses_started"]["count"]),
                           ("People hired by participants", s["hires"]["count"]),
                           ("Seat fees paid (₹)", s["seat_fees_paid"]), ("Cost per participant (₹)", s["cost_per_participant"]),
                           ("Business received per ₹1 of seat fees", s["business_per_rupee"] or "")]:
            w.writerow([label, val])
    stamp = date.today().isoformat()
    return Response("﻿" + buf.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename=programme-impact-{stamp}.csv"})


# ---------------------------------------------------------------- member side
@member_bp.get("/programme")
@login_required
def my_programme():
    u = one(PARTICIPANT + "WHERE u.id = ?", (g.user["id"],))
    fee = programme_fees(u["programme"])[0]
    out = {"programme": u["programme"], "label": LABEL[u["programme"]], "membership_fee": fee,
           "mentees": many("SELECT u.id, u.name, u.business_name, u.phone, u.programme FROM users u "
                           "WHERE u.mentor_id = ? AND u.status = 'active' ORDER BY u.name", (g.user["id"],))}
    if u["programme"] not in PROGRAMMES:
        return jsonify(out)
    mentor = one("SELECT id, name, business_name, phone FROM users WHERE id = ?", (u["mentor_id"],)) if u["mentor_id"] else None
    out.update({
        "joined": u["programme_joined"], "sponsor": u["sponsor"], "sponsor_kind": u["sponsor_kind"],
        "mentor": mentor, "metrics": _metrics(u),
        "outcomes": many("SELECT id, kind, outcome_date, amount, quantity, details, verified FROM programme_outcomes "
                         "WHERE user_id = ? ORDER BY outcome_date DESC, id DESC", (g.user["id"],)),
    })
    return jsonify(out)


@member_bp.post("/programme/outcomes")
@login_required
def report_outcome():
    """Participants can report a loan, order, hire... themselves; staff verify it later."""
    if g.user.get("programme") not in PROGRAMMES:
        raise ApiError("Only Udyamini and Yuva members can report programme results", 403)
    o = _insert_outcome(g.user["id"], body(), verified=False)
    return jsonify(o), 201
