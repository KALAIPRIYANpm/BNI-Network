"""Member performance score and chapter statistics.

Score (0-100) over the last 90 days:
  attendance rate x 40 + referrals given (12 = full) x 30 + one-to-ones (6 = full) x 20
  + 10 if any closed business (TYFCB) was reported.
Green >= 70, amber >= 40, red below 40.
"""
from datetime import date, timedelta

from .db import many, one

WINDOW_DAYS = 90


def _cutoff(days=WINDOW_DAYS):
    return (date.today() - timedelta(days=days)).isoformat()


def attendance_rate(user_id, chapter_id, since):
    if not chapter_id:
        return None
    held = one(
        "SELECT COUNT(*) AS n FROM meetings WHERE chapter_id = ? AND status != 'cancelled' "
        "AND meeting_date >= ? AND meeting_date <= ? "
        "AND meeting_date >= (SELECT substr(created_at, 1, 10) FROM users WHERE id = ?)",
        (chapter_id, since, date.today().isoformat(), user_id))["n"]
    if not held:
        return None
    attended = one(
        "SELECT COUNT(*) AS n FROM attendance a JOIN meetings m ON m.id = a.meeting_id "
        "WHERE a.user_id = ? AND m.meeting_date >= ? AND a.status IN ('present','late','substitute','medical')",
        (user_id, since))["n"]
    return min(1.0, attended / held)


def member_stats(user_id):
    user = one("SELECT id, chapter_id FROM users WHERE id = ?", (user_id,))
    since = _cutoff()
    q = lambda sql: one(sql, (user_id, since))["n"]  # noqa: E731
    given = q("SELECT COUNT(*) AS n FROM referrals WHERE from_user = ? AND created_at >= ?")
    received = q("SELECT COUNT(*) AS n FROM referrals WHERE to_user = ? AND created_at >= ?")
    o2o = one("SELECT COUNT(*) AS n FROM one_to_ones WHERE (user_a = ? OR user_b = ?) AND met_on >= ?",
              (user_id, user_id, since))["n"]
    tyfcb_received = q("SELECT COALESCE(SUM(amount),0) AS n FROM tyfcb WHERE user_id = ? AND created_at >= ?")
    tyfcb_generated = q("SELECT COALESCE(SUM(amount),0) AS n FROM tyfcb WHERE thanked_user_id = ? AND created_at >= ?")
    att = attendance_rate(user_id, user["chapter_id"] if user else None, since)

    att_points = (att if att is not None else 1.0) * 40   # no meetings yet = no penalty
    score = round(att_points + min(given, 12) / 12 * 30 + min(o2o, 6) / 6 * 20
                  + (10 if (tyfcb_received or tyfcb_generated) else 0))
    colour = "green" if score >= 70 else ("amber" if score >= 40 else "red")
    return {
        "window_days": WINDOW_DAYS,
        "referrals_given": given,
        "referrals_received": received,
        "one_to_ones": o2o,
        "tyfcb_received": tyfcb_received,
        "tyfcb_generated": tyfcb_generated,
        "attendance_rate": None if att is None else round(att, 3),
        "score": score,
        "score_colour": colour,
    }


def chapter_summary(chapter_id):
    members = many("SELECT id, name, business_name FROM users WHERE chapter_id = ? AND status='active' "
                   "ORDER BY name", (chapter_id,))
    out = []
    for m in members:
        s = member_stats(m["id"])
        out.append({**m, **s})
    return out
