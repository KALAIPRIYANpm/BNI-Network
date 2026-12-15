"""Error type and small request-validation helpers."""
from flask import jsonify, request

from .db import IntegrityError


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


def register_error_handlers(app):
    @app.errorhandler(ApiError)
    def _api_error(e):
        return jsonify({"error": e.message}), e.status

    def _integrity(e):
        msg = str(e)
        if "ux_chapter_category" in msg or "users.chapter_id, users.category_id" in msg:
            return jsonify({"error": "That category is already taken in this chapter"}), 409
        if "UNIQUE" in msg:
            return jsonify({"error": "This record already exists"}), 409
        if "CHECK constraint failed" in msg:
            rule = msg.split("CHECK constraint failed:", 1)[-1].strip()
            return jsonify({"error": "The data is not valid", "rule": rule}), 400
        if "NOT NULL constraint failed" in msg:
            field = msg.rsplit(".", 1)[-1].strip()
            return jsonify({"error": f"Missing: {field}"}), 400
        return jsonify({"error": "The data is not valid"}), 400

    for exc_class in IntegrityError:          # SQLite and MySQL
        app.register_error_handler(exc_class, _integrity)

    @app.errorhandler(404)
    def _not_found(e):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Not found"}), 404
        return e

    @app.errorhandler(405)
    def _method(e):
        return jsonify({"error": "Method not allowed"}), 405


def body():
    return request.get_json(silent=True) or {}


def require(data, *fields):
    missing = [f for f in fields if data.get(f) in (None, "")]
    if missing:
        raise ApiError("Missing: " + ", ".join(missing), 400)
    return [data.get(f) for f in fields]


def to_int(value, name, minimum=None):
    try:
        v = int(value)
    except (TypeError, ValueError):
        raise ApiError(f"{name} must be a whole number", 400)
    if minimum is not None and v < minimum:
        raise ApiError(f"{name} must be at least {minimum}", 400)
    return v


def pick(data, allowed):
    return {k: data[k] for k in allowed if k in data}
