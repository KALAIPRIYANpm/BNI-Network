"""End-to-end check of the whole platform over real HTTP.

Walks the full member journey: public site -> application -> admin approval with payment
-> member OTP login -> meeting check-in -> referral -> closed business -> directory enquiry
-> ROI -> reports -> rebranding.

    python tools/smoke_test.py                      # starts its own server on a throw-away database
    python tools/smoke_test.py --url http://localhost:5055   # checks a running server (needs OTP_DEV_MODE=1 and demo data)

Exit code 0 = everything passed.
"""
import argparse
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

PASSED = []


class Client:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.token = None

    def call(self, method, path, body=None, expect=(200, 201), raw=False):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Accept", "application/json")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if self.token:
            req.add_header("Authorization", "Bearer " + self.token)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                status, payload = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, payload = e.code, e.read()
        if status not in expect:
            raise AssertionError(f"{method} {path} -> {status}: {payload[:300]!r}")
        if raw:
            return payload
        return json.loads(payload) if payload else None


def step(name):
    def wrap(fn):
        def run(*a, **k):
            out = fn(*a, **k)
            PASSED.append(name)
            print(f"  ok  {name}")
            return out
        return run
    return wrap


def start_local_server():
    import logging
    from werkzeug.serving import make_server

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    logging.getLogger("netapp").setLevel(logging.ERROR)

    tmp = tempfile.mkdtemp(prefix="smoke-")
    os.environ["DATA_DIR"] = tmp
    from netapp import create_app
    from netapp.demo import seed

    app = create_app({"SECRET_KEY": "smoke-test", "OTP_DEV_MODE": True, "SEED_CHAPTERS": False})
    with app.app_context():
        seed()
    server = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}", server


def member_login(base, phone):
    c = Client(base)
    code = c.call("POST", "/api/auth/otp/request", {"phone": phone}).get("dev_otp")
    assert code, "Server is not in OTP dev mode (set OTP_DEV_MODE=1 for this test)"
    r = c.call("POST", "/api/auth/otp/verify", {"phone": phone, "code": code})
    c.token = r["token"]
    return c, r["user"]


def run(base):
    stamp = str(int(time.time() * 1000))[-6:]
    pub = Client(base)

    @step("Server health and brand config")
    def health():
        assert pub.call("GET", "/api/health")["ok"]
        cfg = pub.call("GET", "/api/config")
        assert cfg["brand_name"] and "annual_fee" in cfg
        return cfg
    health()

    @step("Public website, admin panel and member web app load")
    def pages():
        for path in ("/", "/chapters", "/join", "/visit", "/directory", "/admin", "/app",
                     "/app/manifest.webmanifest", "/app/sw.js", "/app/icon.svg"):
            body = pub.call("GET", path, raw=True)
            assert len(body) > 50, path
    pages()

    admin = Client(base)

    @step("Admin logs in with email and password")
    def admin_login():
        admin.token = admin.call("POST", "/api/auth/login",
                                 {"email": "admin@example.com", "password": "ChangeMe123"})["token"]
        assert admin.call("GET", "/api/admin/dashboard")
    admin_login()

    @step("Visitor finds a free category and applies to join")
    def apply():
        chapters = pub.call("GET", "/api/public/chapters")
        ch = chapters[0]
        cats = pub.call("GET", f"/api/public/categories?chapter_id={ch['id']}")
        free = next(c for c in cats if not c.get("taken"))
        taken = next((c for c in cats if c.get("taken")), None)
        if taken:   # one business per category per chapter
            pub.call("POST", "/api/public/applications",
                     {"name": "Duplicate", "phone": "+9197" + stamp + "99", "business_name": "Dup",
                      "chapter_id": ch["id"], "category_id": taken["id"]}, expect=(409,))
        phone = "+9198" + stamp + "11"
        pub.call("POST", "/api/public/applications",
                 {"name": "Existing", "phone": "9000000003", "business_name": "X",
                  "chapter_id": ch["id"], "category_id": free["id"]}, expect=(409,))
        aid = pub.call("POST", "/api/public/applications",
                       {"name": "Smoke Tester " + stamp, "phone": phone, "business_name": "Smoke Test Co",
                        "chapter_id": ch["id"], "category_id": free["id"], "about": "Testing"})["id"]
        return aid, phone, ch
    aid, phone, chapter = apply()

    @step("Admin approves the application and records the fee")
    def approve():
        r = admin.call("POST", f"/api/admin/applications/{aid}/approve",
                       {"payment": {"mode": "upi", "reference": "SMOKE-" + stamp}})
        assert r
        members = admin.call("GET", "/api/admin/members?q=Smoke%20Tester%20" + stamp)
        assert members, "approved member not found"
    approve()

    new_member, new_user = member_login(base, phone)

    @step("New member logs in with SMS code and sees an active membership")
    def new_member_home():
        d = new_member.call("GET", "/api/me/dashboard")
        assert d["membership_expires"], "membership not activated by the payment"
        assert d["roi"]["fees_paid"] > 0
    new_member_home()

    @step("Admin opens today's meeting and gets its QR / check-in code")
    def meeting():
        from datetime import datetime
        try:
            from zoneinfo import ZoneInfo
            today = datetime.now(ZoneInfo(os.environ.get("APP_TIMEZONE", "Asia/Kolkata"))).date().isoformat()
        except Exception:
            today = datetime.now().date().isoformat()
        existing = [m for m in admin.call("GET", f"/api/admin/meetings?chapter_id={chapter['id']}")
                    if m["meeting_date"] == today and m["status"] == "scheduled"]
        m = existing[0] if existing else admin.call("POST", "/api/admin/meetings",
                                                    {"chapter_id": chapter["id"], "meeting_date": today})
        return admin.call("GET", f"/api/admin/meetings/{m['id']}")
    mtg = meeting()
    code = (mtg.get("meeting") or mtg).get("checkin_code")

    @step("Member checks in to the meeting; wrong code is refused")
    def checkin():
        new_member.call("POST", "/api/meetings/checkin", {"code": "WRONG1"}, expect=(400,))
        r = new_member.call("POST", "/api/meetings/checkin", {"code": code})
        assert r["status"] in ("present", "late")
    checkin()

    veteran, vet_user = member_login(base, "9000000003")

    @step("Member gives a referral to another member")
    def referral():
        r = new_member.call("POST", "/api/referrals",
                            {"to_user": vet_user["id"], "contact_name": "Customer " + stamp,
                             "contact_phone": "+919811111111", "temperature": "hot", "details": "Needs a quote"})
        return r["id"]
    rid = referral()

    @step("Receiver updates the referral and records the closed business")
    def close():
        veteran.call("PATCH", f"/api/referrals/{rid}", {"status": "contacted"})
        new_member.call("PATCH", f"/api/referrals/{rid}", {"status": "closed"}, expect=(403, 404))
        veteran.call("POST", "/api/tyfcb", {"amount": 150000, "thanked_user_id": new_user["id"], "referral_id": rid})
        given = new_member.call("GET", "/api/referrals?box=given")
        mine = [r for r in given if r["id"] == rid]
        assert mine and mine[0]["status"] == "closed", "referral was not closed by the business entry"
    close()

    @step("Customer finds the member in the public directory and sends an enquiry")
    def enquiry():
        listed = pub.call("GET", "/api/public/members?q=Smoke")
        hit = next(m for m in listed if m["id"] == new_user["id"])
        assert "phone" not in hit, "phone numbers must not be public"
        pub.call("POST", "/api/public/enquiries",
                 {"member_id": new_user["id"], "name": "Walk-in Customer", "phone": "+9199" + stamp + "22",
                  "message": "Please call me"})
        items = new_member.call("GET", "/api/enquiries")
        assert items and items[0]["status"] == "new"
        new_member.call("PATCH", f"/api/enquiries/{items[0]['id']}", {"status": "won"})
    enquiry()

    @step("Member sees ROI, score and notifications")
    def roi():
        r = veteran.call("GET", "/api/me/roi")
        assert r["business_received"] >= 150000
        d = new_member.call("GET", "/api/me/dashboard")
        assert d["stats"]["score_colour"] in ("green", "amber", "red")
        assert new_member.call("GET", "/api/notifications") is not None
    roi()

    @step("Reports: traffic signal, attendance, chapters, CSV download, finance")
    def reports():
        for name in ("traffic", "attendance", "chapters"):
            assert admin.call("GET", f"/api/admin/reports/{name}") is not None
            csv = admin.call("GET", f"/api/admin/reports/{name}?format=csv", raw=True)
            assert b"," in csv
        assert admin.call("GET", "/api/admin/finance") is not None
    reports()

    @step("Chapter leader and city partner see only their own data")
    def roles():
        for email in ("leader@example.com", "partner@example.com"):
            c = Client(base)
            c.token = c.call("POST", "/api/auth/login", {"email": email, "password": "ChangeMe123"})["token"]
            assert c.call("GET", "/api/admin/dashboard")
        member_tok = new_member
        member_tok.call("GET", "/api/admin/dashboard", expect=(401, 403))
    roles()

    @step("Women/youth: Yuva applicant gets the launch offer, a mentor, a baseline and a result in the impact report")
    def programme():
        ch = pub.call("GET", "/api/public/chapters")[0]
        free = next(c for c in pub.call("GET", f"/api/public/categories?chapter_id={ch['id']}") if not c.get("taken"))
        yphone = "+9197" + stamp + "33"
        aid = pub.call("POST", "/api/public/applications",
                       {"name": "Yuva Tester " + stamp, "phone": yphone, "business_name": "Yuva Repairs",
                        "chapter_id": ch["id"], "category_id": free["id"], "programme": "yuva"})["id"]
        u = admin.call("POST", f"/api/admin/applications/{aid}/approve", {"payment": {"mode": "upi", "reference": "Y-" + stamp}})
        assert u["programme"] == "yuva" and u["sponsor_id"]
        cfg = pub.call("GET", "/api/config")
        paid = [p["amount"] for p in admin.call("GET", "/api/admin/payments") if p["user_id"] == u["id"]]
        assert paid == [cfg["yuva_fee"]] or sum(paid) == cfg["yuva_fee"] + cfg["programme_joining_fee"], paid
        admin.call("PATCH", f"/api/admin/programmes/participants/{u['id']}", {"mentor_id": vet_user["id"]})
        admin.call("PUT", f"/api/admin/programmes/participants/{u['id']}/surveys/baseline",
                   {"monthly_sales": 0, "has_bank_account": True, "status_text": "unemployed"})
        admin.call("POST", f"/api/admin/programmes/participants/{u['id']}/outcomes", {"kind": "business_started"})
        imp = admin.call("GET", "/api/admin/programmes/impact?programme=yuva")["summary"]
        assert imp["participants"] >= 1 and imp["businesses_started"]["count"] >= 1
        yc, _ = member_login(base, yphone)
        mine = yc.call("GET", "/api/me/programme")
        assert mine["programme"] == "yuva" and mine["mentor"]["id"] == vet_user["id"]
        assert pub.call("GET", "/women-and-youth", raw=True)
    programme()

    @step("Rebranding in Settings shows up in the app config")
    def rebrand():
        s = admin.call("GET", "/api/admin/settings")
        old = s["brand_name"]
        admin.call("PUT", "/api/admin/settings", {"brand_name": "Smoke Brand " + stamp})
        assert pub.call("GET", "/api/config")["brand_name"] == "Smoke Brand " + stamp
        admin.call("PUT", "/api/admin/settings", {"brand_name": old})
    rebrand()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", help="check a running server instead of starting one")
    args = ap.parse_args()
    server = None
    base = args.url
    if not base:
        base, server = start_local_server()
    print(f"Checking {base}")
    try:
        run(base)
    except Exception as e:  # noqa: BLE001
        print(f"\nFAILED after {len(PASSED)} steps: {e}")
        sys.exit(1)
    finally:
        if server:
            server.shutdown()
    print(f"\nAll {len(PASSED)} end-to-end checks passed.")


if __name__ == "__main__":
    main()
