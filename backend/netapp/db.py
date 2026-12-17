"""Database access: connection per request, schema creation, settings and seed data."""
import json
import os
import sqlite3
from datetime import datetime, timezone

from flask import current_app, g

from . import mysql_backend

# Raised for a broken rule (unique, check, not null, foreign key) on either database.
IntegrityError = (sqlite3.IntegrityError, mysql_backend.IntegrityError)

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# White-label settings. Every value here can be changed from the admin panel.
DEFAULT_SETTINGS = {
    # Branding
    "brand_name": "Your Network",
    "tagline": "Grow your business through trusted referrals",
    "logo_url": "",
    "primary_color": "#1F3864",
    "accent_color": "#F2A900",
    "support_phone": "",
    "support_email": "",
    "whatsapp_number": "",
    "website_url": "",
    "terms_url": "",
    "privacy_url": "",
    # Money (whole rupees)
    "currency_symbol": "₹",
    "annual_fee": 4000,
    "joining_fee": 1000,
    # Revenue splits (percent)
    "fee_hq_pct": 50,
    "fee_partner_pct": 35,
    "fee_chapter_pct": 15,
    "joining_hq_pct": 50,
    "event_partner_pct": 60,
    # Meetings
    "late_after_minutes": 10,
    # Inductions: members above this many (before platform + recorded) get a star
    "induction_star_threshold": 10,
    # Payments
    "razorpay_key_id": "",          # public key; the secret stays in an environment variable
    "upi_id": "",                   # shown to members for manual UPI payment
    # Women (Udyamini) and youth (Yuva) programmes: launch offer until a CSR sponsor takes over
    "udyamini_fee": 2500,           # yearly seat price for women in Udyamini
    "yuva_fee": 2000,               # yearly seat price for youth in Yuva
    "programme_joining_fee": 0,     # joining fee for programme members (0 = waived)
    "programme_offer_text": "Launch offer for women and young entrepreneurs: half-price membership, a mentor and free coaching.",
}

PUBLIC_SETTING_KEYS = [
    "brand_name", "tagline", "logo_url", "primary_color", "accent_color", "support_phone",
    "support_email", "whatsapp_number", "website_url", "terms_url", "privacy_url",
    "currency_symbol", "annual_fee", "joining_fee", "razorpay_key_id", "upi_id",
    "udyamini_fee", "yuva_fee", "programme_joining_fee", "programme_offer_text",
]


def now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def is_mysql():
    return bool(current_app.config.get("DATABASE_URL"))


def get_db():
    if "db" not in g:
        if is_mysql():
            g.db = mysql_backend.connect(current_app.config["DATABASE_URL"])
        else:
            conn = sqlite3.connect(current_app.config["DATABASE"], detect_types=0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA busy_timeout = 5000")
            g.db = conn
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def rows(cursor_or_list):
    return [dict(r) for r in cursor_or_list]


def one(sql, params=()):
    r = get_db().execute(sql, params).fetchone()
    return dict(r) if r else None


def many(sql, params=()):
    return rows(get_db().execute(sql, params).fetchall())


def execute(sql, params=()):
    cur = get_db().execute(sql, params)
    get_db().commit()
    return cur.lastrowid


def get_settings(public_only=False):
    data = dict(DEFAULT_SETTINGS)
    for r in get_db().execute("SELECT `key`, value FROM settings").fetchall():
        data[r["key"]] = json.loads(r["value"])
    if public_only:
        return {k: data.get(k) for k in PUBLIC_SETTING_KEYS}
    return data


def setting(key):
    return get_settings().get(key)


def save_settings(values):
    db = get_db()
    for k, v in values.items():
        if k not in DEFAULT_SETTINGS:
            continue
        db.execute(
            "INSERT INTO settings(`key`, value) VALUES(?, ?) "
            "ON CONFLICT(`key`) DO UPDATE SET value = excluded.value",
            (k, json.dumps(v)),
        )
    db.commit()


def programme_fees(programme, s=None):
    """(annual seat price, joining fee) for a programme: the launch offer for Udyamini and Yuva."""
    s = s or get_settings()
    if programme == "udyamini":
        return int(s["udyamini_fee"]), int(s["programme_joining_fee"])
    if programme == "yuva":
        return int(s["yuva_fee"]), int(s["programme_joining_fee"])
    return int(s["annual_fee"]), int(s["joining_fee"])


def audit(user_id, action, entity=None, entity_id=None):
    execute("INSERT INTO audit_log(user_id, action, entity, entity_id) VALUES(?,?,?,?)",
            (user_id, action, entity, entity_id))


def init_db(app):
    """Create tables and seed categories if the database is new."""
    with app.app_context():
        db = get_db()
        if is_mysql():
            with open(os.path.join(BACKEND_DIR, "schema_mysql.sql"), encoding="utf-8") as fh:
                db.executescript(fh.read())
        else:
            db.execute("PRAGMA journal_mode = WAL")   # safe concurrent reads with several workers
            with open(os.path.join(BACKEND_DIR, "schema.sql"), encoding="utf-8") as fh:
                db.executescript(fh.read())
        _migrate(db)
        if db.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 0:
            with open(os.path.join(BACKEND_DIR, "seed_categories.json"), encoding="utf-8") as fh:
                for c in json.load(fh):
                    db.execute(
                        "INSERT INTO categories(code, name, industry_group, priority) VALUES(?,?,?,?)",
                        (c["code"], c["name"], c["industry_group"], c["priority"]),
                    )
        db.commit()


def _migrate_mysql(db):
    """Bring a MySQL database created by an older schema_mysql.sql up to date."""
    def has_column(table, column):
        return db.execute("SELECT 1 FROM information_schema.columns WHERE table_schema = DATABASE() "
                          "AND table_name = ? AND column_name = ?", (table, column)).fetchone() is not None

    def has_index(table, index):
        return db.execute("SELECT 1 FROM information_schema.statistics WHERE table_schema = DATABASE() "
                          "AND table_name = ? AND index_name = ? LIMIT 1", (table, index)).fetchone() is not None

    if not has_column("chapters", "about"):
        db.execute("ALTER TABLE chapters ADD COLUMN about TEXT")
    if not has_column("chapters", "category_exclusive"):
        db.execute("ALTER TABLE chapters ADD COLUMN category_exclusive TINYINT NOT NULL DEFAULT 1")
    if has_index("users", "ux_chapter_category"):
        db.execute("ALTER TABLE users DROP INDEX ux_chapter_category")
    if has_column("users", "chapter_category_seat"):
        db.execute("ALTER TABLE users DROP COLUMN chapter_category_seat")
    if not has_index("users", "ix_users_chapter_category"):
        db.execute("CREATE INDEX ix_users_chapter_category ON users(chapter_id, category_id)")
    if not has_column("users", "inducted_by"):
        db.execute("ALTER TABLE users ADD COLUMN inducted_by INT, ADD COLUMN inducted_on VARCHAR(19), "
                   "ADD KEY ix_users_inducted_by (inducted_by), "
                   "ADD CONSTRAINT fk_users_inducted_by FOREIGN KEY (inducted_by) REFERENCES users(id)")
    if not has_column("users", "inductions_before"):
        db.execute("ALTER TABLE users ADD COLUMN inductions_before INT NOT NULL DEFAULT 0 CHECK (inductions_before >= 0)")


def _migrate(db):
    """Add columns introduced after a database was first created (safe to run every start)."""
    def cols(table):
        return {r[1] for r in db.execute(f"PRAGMA table_info({table})").fetchall()}

    adds = {
        "users": [("public_listing", "INTEGER NOT NULL DEFAULT 1"),
                  ("programme", "TEXT NOT NULL DEFAULT 'business'"),
                  ("programme_joined", "TEXT"),
                  ("mentor_id", "INTEGER REFERENCES users(id)"),
                  ("sponsor_id", "INTEGER REFERENCES sponsors(id)"),
                  ("inducted_by", "INTEGER REFERENCES users(id) CHECK (inducted_by IS NULL OR inducted_by <> id)"),
                  ("inducted_on", "TEXT CHECK (inducted_on IS NULL OR date(inducted_on) IS NOT NULL)"),
                  ("inductions_before", "INTEGER NOT NULL DEFAULT 0 CHECK (inductions_before >= 0)")],
        "applications": [("programme", "TEXT NOT NULL DEFAULT 'business'")],
        "chapters": [("chapter_type", "TEXT NOT NULL DEFAULT 'mixed'"),
                     ("about", "TEXT"),
                     ("category_exclusive", "INTEGER NOT NULL DEFAULT 1")],
    }
    if is_mysql():
        _migrate_mysql(db)
    else:
        for table, columns in adds.items():
            have = cols(table)
            for name, ddl in columns:
                if name not in have:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
        # Category exclusivity moved from a unique index to a per-chapter setting checked by the app.
        db.execute("DROP INDEX IF EXISTS ux_chapter_category")
        db.execute("CREATE INDEX IF NOT EXISTS ix_users_inducted_by ON users(inducted_by)")
    # Starter categories for Udyamini / Yuva, added to databases created before they existed
    if db.execute("SELECT COUNT(*) FROM categories").fetchone()[0]:
        with open(os.path.join(BACKEND_DIR, "seed_categories.json"), encoding="utf-8") as fh:
            for c in json.load(fh):
                if c["code"].startswith("SB-"):
                    db.execute("INSERT OR IGNORE INTO categories(code, name, industry_group, priority) VALUES(?,?,?,?)",
                               (c["code"], c["name"], c["industry_group"], c["priority"]))
    if not db.execute("SELECT 1 FROM sponsors WHERE kind = 'launch_offer'").fetchone():
        db.execute("INSERT INTO sponsors(name, kind, notes) VALUES(?,?,?)",
                   ("Launch offer (self-funded)", "launch_offer",
                    "Discounted seats funded by the network until a CSR sponsor takes over"))
