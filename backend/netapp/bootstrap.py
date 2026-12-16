"""Start-up set-up that keeps a site usable even on a fresh (empty) database.

1. Chapters listed in data/chapters.json are created with their roster if they don't exist yet (looked up by
   "chapter" or any of "also_known_as" in that city). A chapter that already exists is never touched, so edits
   made in the admin panel are kept.
   Turn off with SEED_CHAPTERS=0.
2. An HQ admin is created from ADMIN_EMAIL / ADMIN_PASSWORD (and optional ADMIN_NAME, ADMIN_PHONE)
   if no user has that email yet. An existing admin's password is never changed here.
3. storage_is_temporary(): true when the site keeps its data in a SQLite file on a hosting platform
   without a permanent disk (e.g. Render's free plan), where every restart wipes it.
"""
import json
import logging
import os

from werkzeug.security import generate_password_hash

from .auth import normalize_phone
from .db import BACKEND_DIR, execute, is_mysql, one
from .errors import ApiError
from .roster import import_members, parse

log = logging.getLogger(__name__)
CHAPTERS_FILE = os.path.join(BACKEND_DIR, "data", "chapters.json")
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def ensure_chapter(spec):
    """Create the city and chapter in spec (and import its roster) unless the chapter already exists.
    Returns a short description of what was done, or None if nothing was needed."""
    city_name, chapter_name = spec["city"].strip(), spec["chapter"].strip()
    city = one("SELECT id FROM cities WHERE lower(name) = ?", (city_name.lower(),))
    # A chapter renamed in the admin panel is still found by the names listed in "also_known_as".
    names = [chapter_name] + [n.strip() for n in spec.get("also_known_as", []) if n.strip()]
    if city and one(f"SELECT id FROM chapters WHERE city_id = ? AND lower(name) IN ({','.join('?' * len(names))})",
                    (city["id"], *[n.lower() for n in names])):
        return None
    city_id = city["id"] if city else execute(
        "INSERT INTO cities(name, state, tier) VALUES(?,?, 'Metro')", (city_name, spec.get("state")))
    day = spec.get("meeting_day") if spec.get("meeting_day") in DAYS else "Wednesday"
    cid = execute("INSERT INTO chapters(name, city_id, meeting_day, meeting_time, venue, status, about, "
                  "category_exclusive) VALUES(?,?,?,?,?, 'active', ?, ?)",
                  (chapter_name, city_id, day, spec.get("meeting_time") or "07:30", spec.get("venue") or None,
                   spec.get("about") or None, 0 if spec.get("shared_categories", True) else 1))
    added = 0
    if spec.get("roster"):
        path = os.path.join(BACKEND_DIR, "data", spec["roster"])
        with open(path, encoding="utf-8-sig") as fh:
            added = import_members(cid, parse(fh.read()))["created"]
    return f"chapter {chapter_name} ({city_name}) with {added} members"


def ensure_chapters():
    if not os.path.exists(CHAPTERS_FILE):
        return
    with open(CHAPTERS_FILE, encoding="utf-8") as fh:
        specs = json.load(fh)
    for spec in specs:
        try:
            done = ensure_chapter(spec)
            if done:
                log.warning("Set up %s from data/chapters.json", done)
        except (ApiError, OSError, KeyError, ValueError) as e:     # a bad entry must not stop the site
            log.error("Could not set up chapter %s: %s", spec.get("chapter"), getattr(e, "message", e))


def ensure_admin():
    email = (os.environ.get("ADMIN_EMAIL") or "").strip().lower()
    password = os.environ.get("ADMIN_PASSWORD") or ""
    if not email or not password:
        return
    if one("SELECT id FROM users WHERE lower(email) = ?", (email,)):
        return
    if len(password) < 8:
        log.error("ADMIN_PASSWORD must be at least 8 characters: admin %s not created", email)
        return
    phone = None
    if os.environ.get("ADMIN_PHONE"):
        try:
            phone = normalize_phone(os.environ["ADMIN_PHONE"])
            if one("SELECT id FROM users WHERE phone = ?", (phone,)):
                phone = None                      # the number already belongs to someone (e.g. a member)
        except ApiError:
            phone = None
    execute("INSERT INTO users(name, email, phone, password_hash, role) VALUES(?,?,?,?, 'super_admin')",
            (os.environ.get("ADMIN_NAME") or "HQ Admin", email, phone, generate_password_hash(password)))
    log.warning("Created HQ admin %s from ADMIN_EMAIL", email)


def storage_is_temporary():
    """SQLite on a host whose disk is wiped on restart (Render sets RENDER=true)."""
    if is_mysql():
        return False
    return bool(os.environ.get("RENDER")) and os.environ.get("PERSISTENT_DISK") != "1"


def run(app):
    with app.app_context():
        if app.config.get("SEED_CHAPTERS"):
            ensure_chapters()
        ensure_admin()
        if storage_is_temporary():
            log.error("DATA IS NOT SAVED PERMANENTLY: no DATABASE_URL, so this site uses a SQLite file that is "
                      "wiped on every restart. Set DATABASE_URL to your MySQL (Aiven) Service URI.")
