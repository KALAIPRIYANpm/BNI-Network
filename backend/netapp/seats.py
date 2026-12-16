"""Category seats: whether a chapter allows only one active member per business category.

Each chapter chooses (chapters.category_exclusive): 1 = classic one-member-per-category, 0 = several members may
share a category (e.g. a forum that already has two chartered accountants).
"""
from .db import many, one
from .errors import ApiError


def is_exclusive(chapter_id):
    ch = one("SELECT category_exclusive FROM chapters WHERE id = ?", (chapter_id,)) if chapter_id else None
    return bool(ch and ch["category_exclusive"])


def holder(chapter_id, category_id, exclude_user_id=None):
    """The active member holding this category's seat in an exclusive chapter, or None."""
    if not chapter_id or not category_id or not is_exclusive(chapter_id):
        return None
    sql = "SELECT id, name FROM users WHERE chapter_id = ? AND category_id = ? AND status = 'active'"
    params = [chapter_id, category_id]
    if exclude_user_id:
        sql += " AND id != ?"
        params.append(exclude_user_id)
    return one(sql + " LIMIT 1", params)


def check_seat(chapter_id, category_id, exclude_user_id=None):
    """Raise 409 if the category is already taken in an exclusive chapter."""
    taken = holder(chapter_id, category_id, exclude_user_id)
    if taken:
        raise ApiError(f"That category is already taken in this chapter (by {taken['name']})", 409)


def taken_category_ids(chapter_id):
    """Category ids that are full in this chapter (always empty when the chapter allows sharing)."""
    if not is_exclusive(chapter_id):
        return set()
    return {r["category_id"] for r in many(
        "SELECT category_id FROM users WHERE chapter_id = ? AND status='active' AND category_id IS NOT NULL",
        (chapter_id,))}
