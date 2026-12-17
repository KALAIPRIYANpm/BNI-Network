"""White-label business networking platform: Flask application factory."""
import json
import logging
import os
import secrets

import click
from flask import Flask, jsonify, send_from_directory
from markupsafe import escape
from werkzeug.security import generate_password_hash

from . import api_admin, api_chapters, bootstrap, api_member, api_public, auth, reports, site, programmes
from .db import BACKEND_DIR, close_db, execute, get_db, get_settings, init_db, many, one
from .errors import register_error_handlers
from . import validation

#defining the adaptation 

def create_app(test_config=None):
    app = Flask(__name__, static_folder=None,
                template_folder=os.path.join(BACKEND_DIR, "templates"))
    data_dir = os.environ.get("DATA_DIR", os.path.join(BACKEND_DIR, "instance"))
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", ""),
        DATABASE=os.environ.get("DATABASE_PATH", os.path.join(data_dir, "network.db")),
        # Set to mysql://user:password@host:3306/dbname to use MySQL instead of the SQLite file above.
        DATABASE_URL=os.environ.get("DATABASE_URL", ""),
        UPLOAD_DIR=os.environ.get("UPLOAD_DIR", os.path.join(data_dir, "uploads")),
        OTP_DEV_MODE=os.environ.get("OTP_DEV_MODE", "0") == "1",
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
        CORS_ORIGINS=os.environ.get("CORS_ORIGINS", ""),
        # Create the chapters in data/chapters.json (with their rosters) when they are missing.
        SEED_CHAPTERS=os.environ.get("SEED_CHAPTERS", "1") == "1",
    )
    if test_config:
        app.config.update(test_config)
    if not app.config["SECRET_KEY"]:
        if os.environ.get("FLASK_ENV") == "production" or os.environ.get("APP_ENV") == "production":
            raise RuntimeError("Set the SECRET_KEY environment variable in production")
        app.config["SECRET_KEY"] = "dev-only-" + secrets.token_hex(8)
        logging.getLogger(__name__).warning("SECRET_KEY not set: using a temporary development key")

    os.makedirs(os.path.dirname(app.config["DATABASE"]) or ".", exist_ok=True)
    os.makedirs(app.config["UPLOAD_DIR"], exist_ok=True)

    app.teardown_appcontext(close_db)
    register_error_handlers(app)
    validation.register(app)
    for bp in (auth.bp, api_public.bp, api_member.bp, api_admin.bp, api_chapters.bp, reports.bp, programmes.bp,
               programmes.member_bp, site.bp):
        app.register_blueprint(bp)

    admin_dir = os.path.join(BACKEND_DIR, "admin_web")

    def _revalidate(resp):
        """Browsers keep the file but ask the server each time (a quick 304 when unchanged)."""
        resp.cache_control.no_cache = True
        return resp

    @app.get("/admin/")
    @app.get("/admin")
    def admin_index():
        return _revalidate(send_from_directory(admin_dir, "index.html"))

    @app.get("/admin/<path:path>")
    def admin_assets(path):
        return _revalidate(send_from_directory(admin_dir, path))

    member_dir = os.path.join(BACKEND_DIR, "member_web")

    @app.get("/app/")
    @app.get("/app")
    def member_app():
        return send_from_directory(member_dir, "index.html")

    @app.get("/app/manifest.webmanifest")
    def member_manifest():
        s = get_settings(public_only=True)
        data = {"name": s["brand_name"], "short_name": s["brand_name"][:12], "start_url": "/app/",
                "scope": "/app/", "display": "standalone", "background_color": "#f4f5f8",
                "theme_color": s["primary_color"],
                "icons": [{"src": "/app/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"}]}
        return app.response_class(json.dumps(data), mimetype="application/manifest+json")

    @app.get("/app/icon.svg")
    def member_icon():
        """App icon: the brand's first letter on the brand colour, so every client gets their own icon."""
        s = get_settings(public_only=True)
        letter = escape((s["brand_name"] or "N")[0].upper())
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" rx="112" '
               f'fill="{escape(s["primary_color"])}"/><text x="256" y="340" font-size="260" font-family="Arial, sans-serif" '
               f'font-weight="700" text-anchor="middle" fill="#fff">{letter}</text></svg>')
        return app.response_class(svg, mimetype="image/svg+xml")

    @app.get("/app/<path:path>")
    def member_assets(path):
        resp = send_from_directory(member_dir, path)
        if path == "sw.js":
            resp.headers["Service-Worker-Allowed"] = "/app/"
        return resp

    @app.get("/uploads/<path:name>")
    def uploads(name):
        return send_from_directory(app.config["UPLOAD_DIR"], name)

    @app.after_request
    def headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        origins = [o.strip() for o in app.config["CORS_ORIGINS"].split(",") if o.strip()]
        from flask import request
        origin = request.headers.get("Origin")
        if origin and (origin in origins or "*" in origins):
            resp.headers["Access-Control-Allow-Origin"] = origin
            resp.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
            resp.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        return resp

    init_db(app)
    bootstrap.run(app)
    _register_cli(app)
    return app


def _register_cli(app):
    @app.cli.command("create-admin")
    @click.option("--name", required=True)
    @click.option("--email", required=True)
    @click.option("--password", required=True)
    @click.option("--phone", default=None)
    def create_admin(name, email, password, phone):
        """Create an HQ super admin login."""
        if len(password) < 8:
            raise click.ClickException("Password must be at least 8 characters")
        execute("INSERT INTO users(name, email, phone, password_hash, role) VALUES(?,?,?,?, 'super_admin')",
                (name, email.lower(), phone, generate_password_hash(password)))
        click.echo(f"Super admin {email} created.")

    @app.cli.command("reset-password")
    @click.option("--email", required=True, help="Email (or mobile number) of the login to reset")
    @click.option("--password", required=True)
    def reset_password(email, password):
        """Set a new password for an existing login and make sure it is active."""
        if len(password) < 8:
            raise click.ClickException("Password must be at least 8 characters")
        user = auth._find_by_login(email)
        if not user:
            admins = [r["email"] for r in many(
                "SELECT email FROM users WHERE role IN ('super_admin','partner','chapter_leader') "
                "AND email IS NOT NULL ORDER BY id")]
            raise click.ClickException(f"No login {email}. Admin logins in this database: "
                                       + (", ".join(admins) or "none (use create-admin)"))
        execute("UPDATE users SET password_hash = ?, status = 'active' WHERE id = ?",
                (generate_password_hash(password), user["id"]))
        click.echo(f"Password reset for {user['email'] or email} ({user['role']}).")

    @app.cli.command("import-roster")
    @click.argument("csv_path", type=click.Path(exists=True, dir_okay=False))
    @click.option("--city", required=True, help="City name, created if it does not exist")
    @click.option("--state", default=None, help="State, used when the city is created")
    @click.option("--chapter", required=True, help="Chapter name, created (active) if it does not exist")
    @click.option("--shared-categories/--one-per-category", default=True,
                  help="Whether several members of a new chapter may share a category (default: shared)")
    @click.option("--dry-run", is_flag=True, help="Show what would change without saving anything")
    def import_roster(csv_path, city, state, chapter, shared_categories, dry_run):
        """Import a chapter's members from a CSV file (Name, Business, Phone, Category columns)."""
        from .roster import import_members, parse
        from .errors import ApiError
        with open(csv_path, encoding="utf-8-sig") as fh:
            text = fh.read()
        try:
            records = parse(text)
        except ApiError as e:
            raise click.ClickException(e.message)
        c = one("SELECT id FROM cities WHERE lower(name) = ?", (city.strip().lower(),))
        city_id = c["id"] if c else None
        if not city_id and not dry_run:
            city_id = execute("INSERT INTO cities(name, state, tier) VALUES(?,?, 'Metro')", (city.strip(), state))
            click.echo(f"Created city {city}")
        ch = one("SELECT id FROM chapters WHERE lower(name) = ? AND city_id = ?",
                 (chapter.strip().lower(), city_id)) if city_id else None
        if not ch:
            if dry_run:
                click.echo(f"Would create chapter {chapter} in {city} and add {len(records)} members.")
                return
            cid = execute("INSERT INTO chapters(name, city_id, status, category_exclusive) VALUES(?,?, 'active', ?)",
                          (chapter.strip(), city_id, 0 if shared_categories else 1))
            click.echo(f"Created chapter {chapter} (members {'may share' if shared_categories else 'may not share'} "
                       "a category)")
        else:
            cid = ch["id"]
        try:
            report = import_members(cid, records, dry_run=dry_run)
        except ApiError as e:
            raise click.ClickException(e.message)
        for r in report["rows"]:
            if r["notes"] or r["action"] == "skipped":
                click.echo(f"  line {r['row']}: {r['name']} - {r['action']}: {'; '.join(r['notes'])}")
        if report["categories_created"]:
            click.echo(f"New categories: {', '.join(report['categories_created'])}")
        click.echo(f"{'Dry run: ' if dry_run else ''}{report['created']} added, {report['updated']} updated, "
                   f"{report['skipped']} skipped in chapter {report['chapter']}.")

    @app.cli.command("seed-demo")
    def seed_demo():
        """Load a small demo network (one city, one chapter, five members)."""
        from .demo import seed
        click.echo(seed())
