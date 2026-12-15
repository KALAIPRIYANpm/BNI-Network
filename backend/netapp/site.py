"""Public website: landing page, chapter finder, application and visit booking (white-labelled)."""
from flask import Blueprint, abort, render_template, request

from .api_public import PUBLIC_MEMBER, public_members
from .db import get_settings, many, one

bp = Blueprint("site", __name__)


def _ctx(**extra):
    s = get_settings(public_only=True)
    stats = {
        "members": one("SELECT COUNT(*) n FROM users WHERE status='active' AND chapter_id IS NOT NULL")["n"],
        "chapters": one("SELECT COUNT(*) n FROM chapters WHERE status != 'closed'")["n"],
        "cities": one("SELECT COUNT(*) n FROM cities WHERE active = 1")["n"],
        "business": one("SELECT COALESCE(SUM(amount),0) n FROM tyfcb")["n"],
    }
    return {"s": s, "stats": stats, **extra}


def _chapters():
    return many("SELECT ch.id, ch.name, ch.meeting_day, ch.meeting_time, ch.venue, ch.status, ch.chapter_type, ci.name AS city "
                "FROM chapters ch JOIN cities ci ON ci.id = ch.city_id WHERE ch.status != 'closed' AND ci.active = 1 "
                "ORDER BY ci.name, ch.name")


@bp.get("/")
def home():
    return render_template("index.html", **_ctx())


@bp.get("/chapters")
def chapters():
    return render_template("chapters.html", **_ctx(chapters=_chapters()))


@bp.get("/join")
def join():
    programme = request.args.get("programme")
    return render_template("join.html", **_ctx(chapters=_chapters(),
                                               programme=programme if programme in ("udyamini", "yuva") else "business"))


@bp.get("/women-and-youth")
def programmes_page():
    return render_template("programmes.html", **_ctx())


@bp.get("/visit")
def visit():
    return render_template("visit.html", **_ctx(chapters=_chapters()))


@bp.get("/directory")
def directory():
    a = request.args
    q, city, group = a.get("q", "").strip(), a.get("city", ""), a.get("group", "")
    cities = [r["name"] for r in many("SELECT DISTINCT ci.name FROM cities ci JOIN chapters ch ON ch.city_id = ci.id "
                                      "WHERE ci.active = 1 ORDER BY ci.name")]
    groups = [r["industry_group"] for r in many("SELECT DISTINCT industry_group FROM categories WHERE active = 1 "
                                                "ORDER BY industry_group")]
    return render_template("directory.html", **_ctx(members=public_members(q, city, group), q=q, city=city,
                                                    group=group, cities=cities, groups=groups))


@bp.get("/directory/<int:mid>")
def business(mid):
    m = one(PUBLIC_MEMBER + "AND u.id = ?", (mid,))
    if not m:
        abort(404)
    return render_template("business.html", **_ctx(m=m))
