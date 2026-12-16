"""Import a chapter roster (members list) from CSV text.

Accepted columns (header names are matched loosely, any order; only a name column is required):
    name            "Name", "Member", "Full name". "Abhishek Thunga (Turiya)" is split into name + business.
    business_name   "Business", "Company", "Firm"
    phone           "Phone", "Ph No", "Mobile", "WhatsApp"
    category        "Category", "Profession"
    industry_group  "Industry group", "Group" (used only when a new category is created)
    email           "Email"
    leader_title    "Title", "Role", "Leader title"

Members are matched by mobile number (or, without one, by name inside the chapter), so running the same file again
updates people instead of adding them twice. With dry_run nothing is saved: the report says what would happen.
"""
import csv
import io
import re

from .auth import normalize_phone
from .db import get_db, one
from .errors import ApiError
from .seats import holder

HEADERS = {
    "name": ("name", "member", "member name", "full name"),
    "business_name": ("business", "business name", "business_name", "company", "firm", "organisation", "organization"),
    "phone": ("phone", "ph no", "ph. no", "phone no", "phone number", "mobile", "mobile number", "mobile no",
              "whatsapp", "contact"),
    "category": ("category", "profession", "business category"),
    "industry_group": ("industry group", "industry_group", "group", "industry"),
    "email": ("email", "e-mail", "email id"),
    "leader_title": ("title", "role", "leader title", "leader_title", "position"),
}
DEFAULT_GROUP = "Other Services"
MAX_ROWS = 2000


def _key(header):
    h = re.sub(r"\s+", " ", (header or "").strip().lower().replace("_", " "))
    for field, names in HEADERS.items():
        if h in names or h.replace(" ", "_") in names:
            return field
    return None


def split_name(raw):
    """'Abhishek Thunga (Turiya)' -> ('Abhishek Thunga', 'Turiya'); 'K S Ramkumar' -> ('K S Ramkumar', '')."""
    raw = re.sub(r"\s+", " ", (raw or "").strip())
    m = re.match(r"^(.*?)\s*\(\s*(.*?)\s*\)\s*$", raw)
    if m and m.group(1):
        return m.group(1).strip(), m.group(2).strip()
    return raw, ""


def parse(text):
    """CSV text -> list of dicts with the fields above (plus 'row', the line number in the file)."""
    text = (text or "").lstrip("﻿").strip()
    if not text:
        raise ApiError("The file is empty")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    rows = [r for r in reader]
    header_at = next((i for i, r in enumerate(rows[:10]) if sum(1 for c in r if _key(c)) >= 2
                      and any(_key(c) == "name" for c in r)), None)
    if header_at is None:
        raise ApiError("Could not find a header row. The first row should have column names such as "
                       "Name, Phone, Category, Business.")
    keys = [_key(c) for c in rows[header_at]]
    out = []
    for n, r in enumerate(rows[header_at + 1:], start=header_at + 2):
        rec = {"row": n}
        for k, v in zip(keys, r):
            if k and v.strip():
                rec[k] = re.sub(r"\s+", " ", v.strip())
        if not rec.get("name"):
            continue                       # blank or decorative line
        if not rec.get("business_name"):
            rec["name"], rec["business_name"] = split_name(rec["name"])
        out.append(rec)
    if not out:
        raise ApiError("No members found under the header row")
    if len(out) > MAX_ROWS:
        raise ApiError(f"Import at most {MAX_ROWS} members at a time")
    return out


def _category(db, name, group, create, cache, created):
    key = name.lower()
    if key in cache:
        return cache[key]
    row = db.execute("SELECT id FROM categories WHERE lower(name) = ? OR lower(code) = ?", (key, key)).fetchone()
    cid = row["id"] if row else None
    if cid is None and create:
        cid = db.execute("INSERT INTO categories(name, industry_group, priority) VALUES(?,?, 'Optional')",
                         (name, group or DEFAULT_GROUP)).lastrowid
        created.append(name)
    cache[key] = cid
    return cid


def import_members(chapter_id, records, dry_run=False, create_categories=True, actor_id=None):
    """Create or update members of one chapter. Returns a report; writes nothing when dry_run is true."""
    chapter = one("SELECT id, name FROM chapters WHERE id = ?", (chapter_id,))
    if not chapter:
        raise ApiError("Chapter not found", 404)
    db = get_db()
    report = {"chapter": chapter["name"], "dry_run": bool(dry_run), "created": 0, "updated": 0, "skipped": 0,
              "categories_created": [], "rows": []}
    cat_cache, seen_phones = {}, set()
    try:
        for rec in records:
            line = {"row": rec.get("row"), "name": rec["name"], "business_name": rec.get("business_name") or "",
                    "category": rec.get("category") or "", "phone": None, "action": "", "notes": []}
            report["rows"].append(line)
            phone = None
            if rec.get("phone"):
                try:
                    phone = normalize_phone(rec["phone"])
                except ApiError:
                    line["notes"].append(f"Mobile number '{rec['phone']}' is not valid: saved without one, "
                                         "fix it under Members")
            if phone and phone in seen_phones:
                line["action"] = "skipped"
                line["notes"].append("Same mobile number as an earlier row in this file")
                report["skipped"] += 1
                continue
            if phone:
                seen_phones.add(phone)
            line["phone"] = phone

            category_id = None
            if rec.get("category"):
                category_id = _category(db, rec["category"], rec.get("industry_group"), create_categories,
                                        cat_cache, report["categories_created"])
                if category_id is None:
                    line["notes"].append(f"Category '{rec['category']}' does not exist: left blank")

            existing = None
            if phone:
                existing = db.execute("SELECT * FROM users WHERE phone = ?", (phone,)).fetchone()
            else:
                existing = db.execute("SELECT * FROM users WHERE chapter_id = ? AND lower(name) = ?",
                                      (chapter_id, rec["name"].lower())).fetchone()
            existing = dict(existing) if existing else None
            if existing and existing["chapter_id"] and existing["chapter_id"] != chapter_id:
                other = one("SELECT name FROM chapters WHERE id = ?", (existing["chapter_id"],))
                line["action"] = "skipped"
                line["notes"].append(f"Already a member of {other['name'] if other else 'another chapter'}")
                report["skipped"] += 1
                continue
            if category_id:
                taken = holder(chapter_id, category_id, existing["id"] if existing else None)
                if taken:
                    line["notes"].append(f"Category already taken by {taken['name']} in this chapter: left blank")
                    category_id = None
            email = (rec.get("email") or "").lower() or None
            if email and db.execute("SELECT 1 FROM users WHERE lower(email) = ? AND id != ?",
                                    (email, existing["id"] if existing else 0)).fetchone():
                line["notes"].append(f"Email {email} is used by someone else: not saved")
                email = None

            if existing:
                db.execute("UPDATE users SET name = ?, business_name = COALESCE(?, business_name), "
                           "category_id = COALESCE(?, category_id), chapter_id = ?, status = 'active', "
                           "email = COALESCE(?, email), leader_title = COALESCE(?, leader_title) WHERE id = ?",
                           (rec["name"], rec.get("business_name") or None, category_id, chapter_id, email,
                            rec.get("leader_title"), existing["id"]))
                line["action"] = "updated"
                line["id"] = existing["id"]
                report["updated"] += 1
            else:
                line["id"] = db.execute(
                    "INSERT INTO users(name, phone, email, business_name, category_id, chapter_id, leader_title) "
                    "VALUES(?,?,?,?,?,?,?)",
                    (rec["name"], phone, email, rec.get("business_name") or None, category_id, chapter_id,
                     rec.get("leader_title"))).lastrowid
                line["action"] = "added"
                report["created"] += 1
        if dry_run:
            db.rollback()
        else:
            if actor_id:
                db.execute("INSERT INTO audit_log(user_id, action, entity, entity_id) VALUES(?,?,?,?)",
                           (actor_id, "import_members", "chapters", chapter_id))
            db.commit()
    except Exception:
        db.rollback()
        raise
    report["warnings"] = sum(1 for r in report["rows"] if r["notes"])
    return report
