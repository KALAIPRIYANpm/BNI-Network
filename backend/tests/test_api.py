import hashlib
import hmac
import json
import os

import pytest

from netapp import create_app
from netapp import mysql_backend
from netapp.db import IntegrityError, get_db
from netapp.demo import seed
from netapp.payments import compute_split
from netapp.timeutil import local_now


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    config = {"TESTING": True, "SECRET_KEY": "test", "OTP_DEV_MODE": True, "SEED_CHAPTERS": False}
    # Run the same tests on MySQL: TEST_DATABASE_URL=mysql://user:pass@localhost:3306/netplatform_test
    # (that database is dropped and re-created for every test, so never point it at real data).
    mysql_url = os.environ.get("TEST_DATABASE_URL")
    if mysql_url:
        mysql_backend.drop_database(mysql_url)
        config["DATABASE_URL"] = mysql_url
    app = create_app(config)
    with app.app_context():
        seed()
    return app


@pytest.fixture()
def client(app):
    return app.test_client()


def login_admin(client, email="admin@example.com", password="ChangeMe123"):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.json
    return {"Authorization": "Bearer " + r.json["token"]}


def login_member(client, phone="9000000001"):
    r = client.post("/api/auth/otp/request", json={"phone": phone})
    assert r.status_code == 200, r.json
    r = client.post("/api/auth/otp/verify", json={"phone": phone, "code": r.json["dev_otp"]})
    assert r.status_code == 200, r.json
    return {"Authorization": "Bearer " + r.json["token"]}, r.json["user"]


# ------------------------------------------------------------------ public
def test_config_and_pages(client):
    cfg = client.get("/api/config").json
    assert cfg["brand_name"] == "Your Network" and cfg["annual_fee"] == 4000
    assert "razorpay_key_secret" not in cfg
    for path in ("/", "/chapters", "/join", "/join?programme=yuva", "/women-and-youth", "/visit", "/admin/", "/app/", "/app/app.js", "/app/sw.js"):
        assert client.get(path).status_code == 200, path


def test_categories_show_taken_seats(client):
    cats = client.get("/api/public/categories?chapter_id=1").json
    assert len(cats) == 163
    assert next(c for c in cats if c["name"] == "Dentist")["taken"] is True
    assert next(c for c in cats if c["name"] == "Architect")["taken"] is False


def test_application_rejects_taken_category(client):
    dentist = next(c for c in client.get("/api/public/categories").json if c["name"] == "Dentist")
    r = client.post("/api/public/applications", json={
        "name": "Dr X", "phone": "9111111111", "business_name": "X Dental", "chapter_id": 1,
        "category_id": dentist["id"]})
    assert r.status_code == 409


# ------------------------------------------------------------------ auth
def test_otp_login_and_wrong_code(client):
    r = client.post("/api/auth/otp/request", json={"phone": "9000000002"})
    bad = client.post("/api/auth/otp/verify", json={"phone": "9000000002", "code": "000000"
                                                      if r.json["dev_otp"] != "000000" else "111111"})
    assert bad.status_code == 400
    headers, user = login_member(client, "9000000002")
    assert user["name"] == "Priya Verma" and "password_hash" not in user
    assert client.get("/api/me", headers=headers).status_code == 200


def test_unknown_phone_and_no_token(client):
    assert client.post("/api/auth/otp/request", json={"phone": "9999999999"}).status_code == 404
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_member_cannot_use_admin_panel(client):
    h, _ = login_member(client, "9000000003")   # plain member (not a leader)
    assert client.get("/api/admin/dashboard", headers=h).status_code == 403


# ------------------------------------------------------------------ member flows
def test_referral_tyfcb_and_score(client):
    h, me = login_member(client, "9000000003")
    target = next(m for m in client.get("/api/members", headers=h).json if m["name"] == "Neha Gupta")
    r = client.post("/api/referrals", headers=h, json={"to_user": target["id"], "contact_name": "Office staff",
                                                       "temperature": "hot"})
    assert r.status_code == 201
    rid = r.json["id"]
    # Only the receiver can update the referral and log the business
    assert client.patch(f"/api/referrals/{rid}", headers=h, json={"status": "contacted"}).status_code == 403
    h2, _ = login_member(client, "9000000004")
    assert client.patch(f"/api/referrals/{rid}", headers=h2, json={"status": "in_progress"}).json["status"] == "in_progress"
    t = client.post("/api/tyfcb", headers=h2, json={"referral_id": rid, "amount": 12000})
    assert t.status_code == 201 and t.json["thanked_user_id"] == me["id"]
    assert client.get("/api/referrals?box=received", headers=h2).json[0]["status"] == "closed"
    dash = client.get("/api/me/dashboard", headers=h).json
    assert dash["stats"]["tyfcb_generated"] >= 12000
    assert dash["stats"]["score_colour"] in ("green", "amber", "red")
    notes = client.get("/api/notifications", headers=h).json
    assert any("closed" in n["body"] for n in notes)


def test_self_referral_blocked(client):
    h, me = login_member(client)
    r = client.post("/api/referrals", headers=h, json={"to_user": me["id"], "contact_name": "x"})
    assert r.status_code == 400


def test_checkin_today(client):
    h, _ = login_member(client, "9000000005")
    assert client.post("/api/meetings/checkin", headers=h, json={"code": "WRONG1"}).status_code == 400
    r = client.post("/api/meetings/checkin", headers=h, json={"code": "demo42"})
    assert r.status_code == 200 and r.json["status"] in ("present", "late")
    # Checking in twice keeps the first record
    again = client.post("/api/meetings/checkin", headers=h, json={"code": "DEMO42"})
    assert again.json["checked_in_at"] == r.json["checked_in_at"]


def test_one_to_one_and_profile(client):
    h, _ = login_member(client)
    other = client.get("/api/members", headers=h).json[-1]
    assert client.post("/api/one-to-ones", headers=h, json={"other_user_id": other["id"],
                                                            "met_on": "2026-12-01"}).status_code == 201
    r = client.patch("/api/me", headers=h, json={"about": "Audit, GST and startup compliance", "role": "super_admin"})
    assert r.json["about"].startswith("Audit") and r.json["role"] != "super_admin"


def test_upi_report_then_admin_confirms(client):
    h, me = login_member(client, "9000000006")
    before = client.get("/api/me", headers=h).json["membership_expires"]
    p = client.post("/api/payments/upi", headers=h, json={"reference": "UPI123"}).json
    assert p["status"] == "pending"
    ah = login_admin(client)
    assert client.post(f"/api/admin/payments/{p['id']}/confirm", headers=ah).json["status"] == "paid"
    after = client.get("/api/me", headers=h).json["membership_expires"]
    assert after > before


# ------------------------------------------------------------------ admin flows
def test_approve_application_with_payment_splits_revenue(client, app):
    ah = login_admin(client)
    apps = client.get("/api/admin/applications?status=pending", headers=ah).json
    assert len(apps) == 1
    r = client.post(f"/api/admin/applications/{apps[0]['id']}/approve", headers=ah,
                    json={"payment": {"mode": "upi", "reference": "UPI-777"}})
    assert r.status_code == 200 and r.json["membership_expires"]
    with app.app_context():
        rows = get_db().execute(
            "SELECT party, SUM(l.amount) a FROM ledger l JOIN payments p ON p.id = l.payment_id "
            "WHERE p.user_id = ? GROUP BY party", (r.json["id"],)).fetchall()
    split = {row["party"]: row["a"] for row in rows}
    # Annual 4000 -> HQ 2000, partner 1400, chapter 600; joining 1000 -> HQ 500, partner 500
    assert split == {"hq": 2500, "partner": 1900, "chapter_fund": 600}
    # The new member can log in
    login_member(client, "9000000010")


def test_split_rules():
    s = {"fee_hq_pct": 50, "fee_partner_pct": 35, "fee_chapter_pct": 15, "joining_hq_pct": 50, "event_partner_pct": 60}
    assert compute_split(4000, "annual", True, True, s) == {"hq": 2000, "partner": 1400, "chapter_fund": 600}
    assert compute_split(4000, "annual", False, True, s) == {"hq": 3400, "partner": 0, "chapter_fund": 600}
    assert compute_split(1001, "joining", True, False, s)["hq"] + compute_split(1001, "joining", True, False, s)["partner"] == 1001
    assert compute_split(100000, "franchise", True, True, s) == {"hq": 100000, "partner": 0, "chapter_fund": 0}


def test_category_clash_on_member_edit(client):
    ah = login_admin(client)
    members = client.get("/api/admin/members", headers=ah).json
    a, b = members[0], members[1]
    r = client.patch(f"/api/admin/members/{a['id']}", headers=ah, json={"category_id": b["category_id"]})
    assert r.status_code == 409 and "taken" in r.json["error"]


def test_settings_white_label(client):
    ah = login_admin(client)
    r = client.put("/api/admin/settings", headers=ah, json={"brand_name": "Vyapar Connect",
                                                           "primary_color": "#0B6E4F", "annual_fee": 3500})
    assert r.status_code == 200
    cfg = client.get("/api/config").json
    assert cfg["brand_name"] == "Vyapar Connect" and cfg["primary_color"] == "#0B6E4F" and cfg["annual_fee"] == 3500
    assert b"Vyapar Connect" in client.get("/").data
    bad = client.put("/api/admin/settings", headers=ah, json={"fee_hq_pct": 60})
    assert bad.status_code == 400
    assert client.put("/api/admin/settings", headers=ah, json={"primary_color": "red"}).status_code == 400


def test_leader_scope(client):
    lh = login_admin(client, "leader@example.com")
    assert client.put("/api/admin/settings", headers=lh, json={"brand_name": "X"}).status_code == 403
    assert client.get("/api/admin/members", headers=lh).status_code == 200
    # A chapter in another city is out of scope for the leader and the Indore partner
    ah = login_admin(client)
    city = client.post("/api/admin/cities", headers=ah, json={"name": "Nashik"}).json
    ch = client.post("/api/admin/chapters", headers=ah, json={"name": "Nashik Royals", "city_id": city["id"]}).json
    assert client.get(f"/api/admin/chapters/{ch['id']}/report", headers=lh).status_code == 403
    ph = login_admin(client, "partner@example.com")
    names = [c["name"] for c in client.get("/api/admin/chapters", headers=ph).json]
    assert names == ["Indore Central"]
    assert client.post("/api/admin/chapters", headers=ph, json={"name": "X", "city_id": city["id"]}).status_code == 403


def test_meetings_generate_close_and_report(client):
    ah = login_admin(client)
    assert client.post("/api/admin/meetings/generate", headers=ah, json={"chapter_id": 1, "weeks": 4}).json["created"] >= 3
    today = next(m for m in client.get("/api/admin/meetings", headers=ah).json if m["checkin_code"] == "DEMO42")
    closed = client.post(f"/api/admin/meetings/{today['id']}/close", headers=ah).json
    assert closed["status"] == "closed" and all(a["status"] for a in closed["attendance"])
    report = client.get("/api/admin/chapters/1/report", headers=ah).json
    assert len(report) == 8 and {"score", "attendance_rate"} <= report[0].keys()


def test_finance_and_payout(client):
    ah = login_admin(client)
    period = local_now().date().isoformat()[:7]
    fin = client.get(f"/api/admin/finance?period={period}", headers=ah).json
    due = fin["partner_payouts"][0]["due"]
    assert due > 0
    p = client.post("/api/admin/payouts", headers=ah, json={"city_id": 1, "period": period, "reference": "NEFT1"})
    assert p.status_code == 201 and p.json["amount"] == due
    assert client.post("/api/admin/payouts", headers=ah, json={"city_id": 1, "period": period}).status_code == 409
    dash = client.get("/api/admin/dashboard", headers=ah).json
    assert dash["members"] == 8 and dash["revenue_this_month"] > 0


def test_export_csv(client):
    ah = login_admin(client)
    r = client.get("/api/admin/export/members.csv", headers=ah)
    assert r.status_code == 200 and b"Rahul Sharma" in r.data


def test_razorpay_verify_and_webhook(client, app, monkeypatch):
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_x")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "secret")
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", "whsec")
    h, me = login_member(client, "9000000002")
    with app.app_context():
        db = get_db()
        db.execute("INSERT INTO payments(user_id, purpose, amount, mode, status, gateway_order_id) "
                   "VALUES(?, 'renewal', 4000, 'razorpay', 'pending', 'order_1')", (me["id"],))
        db.execute("INSERT INTO payments(user_id, purpose, amount, mode, status, gateway_order_id) "
                   "VALUES(?, 'renewal', 4000, 'razorpay', 'pending', 'order_2')", (me["id"],))
        db.commit()
    bad = client.post("/api/payments/verify", headers=h, json={"order_id": "order_1", "payment_id": "pay_1",
                                                               "signature": "nope"})
    assert bad.status_code == 400
    sig = hmac.new(b"secret", b"order_1|pay_1", hashlib.sha256).hexdigest()
    ok = client.post("/api/payments/verify", headers=h, json={"order_id": "order_1", "payment_id": "pay_1",
                                                              "signature": sig})
    assert ok.status_code == 200 and ok.json["status"] == "paid"
    event = json.dumps({"event": "payment.captured",
                        "payload": {"payment": {"entity": {"id": "pay_2", "order_id": "order_2"}}}}).encode()
    wsig = hmac.new(b"whsec", event, hashlib.sha256).hexdigest()
    assert client.post("/api/webhooks/razorpay", data=event, headers={"X-Razorpay-Signature": "x",
                                                                       "Content-Type": "application/json"}).status_code == 400
    assert client.post("/api/webhooks/razorpay", data=event, headers={"X-Razorpay-Signature": wsig,
                                                                       "Content-Type": "application/json"}).status_code == 200
    assert all(p["status"] == "paid" for p in client.get("/api/payments/mine", headers=h).json
               if p["mode"] == "razorpay")


def test_deactivated_member_loses_access(client):
    h, me = login_member(client, "9000000004")
    ah = login_admin(client)
    client.patch(f"/api/admin/members/{me['id']}", headers=ah, json={"status": "inactive"})
    assert client.get("/api/me", headers=h).status_code == 401


def test_member_app_manifest_and_icon_follow_branding(client):
    ah = login_admin(client)
    client.put("/api/admin/settings", headers=ah, json={"brand_name": "Vyapar Connect", "primary_color": "#0B6E4F"})
    m = client.get("/app/manifest.webmanifest").json
    assert m["name"] == "Vyapar Connect" and m["theme_color"] == "#0B6E4F" and m["start_url"] == "/app/"
    icon = client.get("/app/icon.svg").data
    assert b"#0B6E4F" in icon and b">V<" in icon


# ------------------------------------------------------------------ reports
def test_traffic_signal_report_and_download(client):
    ah = login_admin(client)
    r = client.get("/api/admin/reports/traffic", headers=ah).json
    assert len(r["rows"]) == 8
    s = r["summary"]
    assert s["green"] + s["amber"] + s["red"] == 8
    assert {"score", "signal", "attendance_pct", "referrals_given"} <= r["rows"][0].keys()
    scores = [x["score"] for x in r["rows"]]
    assert scores == sorted(scores)                              # weakest members first
    only = client.get("/api/admin/reports/traffic?signal=red", headers=ah).json["rows"]
    assert all(x["signal"] == "red" for x in only)
    csv_resp = client.get("/api/admin/reports/traffic?format=csv", headers=ah)
    text = csv_resp.data.decode("utf-8-sig")
    assert csv_resp.status_code == 200 and "attachment" in csv_resp.headers["Content-Disposition"]
    assert text.splitlines()[0].startswith("Member,Business,Category,Chapter") and "Rahul Sharma" in text


def test_attendance_report_counts(client):
    ah = login_admin(client)
    r = client.get("/api/admin/reports/attendance", headers=ah).json
    assert r["summary"]["meetings"] >= 4
    row = r["rows"][0]
    marked = row["present"] + row["late"] + row["substitute"] + row["medical"] + row["absent"] + row["not_marked"]
    assert marked == row["meetings"]
    assert client.get("/api/admin/reports/attendance?from=2026-12-31&to=2026-01-01", headers=ah).status_code == 400
    assert client.get("/api/admin/reports/attendance?from=bad", headers=ah).status_code == 400


def test_chapter_comparison_and_scope(client):
    ah = login_admin(client)
    city = client.post("/api/admin/cities", headers=ah, json={"name": "Nashik"}).json
    other = client.post("/api/admin/chapters", headers=ah, json={"name": "Nashik Royals", "city_id": city["id"]}).json
    rows = client.get("/api/admin/reports/chapters", headers=ah).json["rows"]
    assert {r["chapter"] for r in rows} == {"Indore Central", "Nashik Royals"}
    indore = next(r for r in rows if r["chapter"] == "Indore Central")
    assert indore["members"] == 8 and indore["green"] + indore["amber"] + indore["red"] == 8
    lh = login_admin(client, "leader@example.com")
    assert [r["chapter"] for r in client.get("/api/admin/reports/chapters", headers=lh).json["rows"]] == ["Indore Central"]
    assert client.get(f"/api/admin/reports/traffic?chapter_id={other['id']}", headers=lh).status_code == 403
    mh, _ = login_member(client, "9000000003")
    assert client.get("/api/admin/reports/traffic", headers=mh).status_code == 403


# ------------------------------------------------------------------ return on membership
def test_roi(client):
    h, me = login_member(client, "9000000002")             # Priya: received 85,000 in demo data
    r = client.get("/api/me/roi", headers=h).json
    assert r["fees_paid"] == 5000 and r["business_received"] == 85000 and r["multiple"] == 17.0
    assert r["top_givers"][0]["name"] == "Rahul Sharma"
    assert client.get("/api/me/dashboard", headers=h).json["roi"]["multiple"] == 17.0


# ------------------------------------------------------------------ public directory and enquiries
def test_public_directory_hides_phones_and_respects_listing(client):
    rows = client.get("/api/public/members?q=dental").json
    assert len(rows) == 1 and rows[0]["business_name"] == "Smile Dental Clinic" and "phone" not in rows[0]
    assert client.get("/directory").status_code == 200
    assert b"Smile Dental Clinic" in client.get(f"/directory/{rows[0]['id']}").data
    h, _ = login_member(client, "9000000004")
    assert client.patch("/api/me", headers=h, json={"public_listing": False}).json["public_listing"] == 0
    assert client.get("/api/public/members?q=dental").json == []
    assert client.get(f"/directory/{rows[0]['id']}").status_code == 404


def test_enquiry_reaches_member(client):
    dentist = client.get("/api/public/members?q=dental").json[0]
    r = client.post("/api/public/enquiries", json={"member_id": dentist["id"], "name": "Ravi Kumar",
                                                   "phone": "9812345678", "message": "Need braces consultation"})
    assert r.status_code == 201
    # same customer, same business, same day -> refused
    assert client.post("/api/public/enquiries", json={"member_id": dentist["id"], "name": "Ravi",
                                                      "phone": "9812345678"}).status_code == 409
    # spam bot filling the hidden field is silently ignored
    assert client.post("/api/public/enquiries", json={"member_id": dentist["id"], "name": "x", "phone": "9",
                                                      "website": "spam"}).status_code == 201
    h, _ = login_member(client, "9000000004")
    mine = client.get("/api/enquiries", headers=h).json
    assert len(mine) == 1 and mine[0]["phone"] == "+919812345678"
    assert client.get("/api/me/dashboard", headers=h).json["new_enquiries"] == 1
    assert client.patch(f"/api/enquiries/{mine[0]['id']}", headers=h, json={"status": "won"}).json["status"] == "won"
    other, _ = login_member(client, "9000000003")
    assert client.patch(f"/api/enquiries/{mine[0]['id']}", headers=other, json={"status": "lost"}).status_code == 404
    ah = login_admin(client)
    assert client.get("/api/admin/enquiries", headers=ah).json[0]["member"] == "Neha Gupta"


def test_existing_member_cannot_apply_again(client):
    ch = client.get("/api/public/chapters").json[0]
    free = next(c for c in client.get(f"/api/public/categories?chapter_id={ch['id']}").json if not c["taken"])
    r = client.post("/api/public/applications", json={"name": "Again", "phone": "9000000003", "business_name": "X",
                                                        "chapter_id": ch["id"], "category_id": free["id"]})
    assert r.status_code == 409
    assert "already registered" in r.json["error"]


# ------------------------------------------------------------------ Udyamini / Yuva programmes
def test_programme_application_gets_launch_offer_price(client):
    h = login_admin(client)
    cats = client.get("/api/public/categories?chapter_id=1").json
    tailoring = next(c for c in cats if c["name"] == "Tailoring & Alterations")
    r = client.post("/api/public/applications", json={
        "name": "Lakshmi Devi", "phone": "9123456780", "business_name": "Lakshmi Stitching Centre",
        "chapter_id": 1, "category_id": tailoring["id"], "programme": "udyamini"})
    assert r.status_code == 201
    aid = r.json["id"]
    assert client.post("/api/public/applications", json={
        "name": "X", "phone": "9123456781", "business_name": "X", "chapter_id": 1,
        "category_id": tailoring["id"] + 1, "programme": "vip"}).status_code == 400
    r = client.post(f"/api/admin/applications/{aid}/approve", headers=h,
                    json={"payment": {"mode": "upi", "reference": "OFFER-1"}})
    assert r.status_code == 200, r.json
    uid = r.json["id"]
    assert r.json["programme"] == "udyamini" and r.json["sponsor_id"] and r.json["programme_joined"]
    pays = [p for p in client.get("/api/admin/payments", headers=h).json if p["user_id"] == uid]
    assert [p["amount"] for p in pays] == [2500]          # launch offer, joining fee waived
    mh, _ = login_member(client, "9123456780")
    assert client.get("/api/me", headers=mh).json["membership_fee"] == 2500


def test_participants_mentor_survey_outcome_and_impact(client):
    h = login_admin(client)
    parts = client.get("/api/admin/programmes/participants", headers=h).json
    assert {p["name"] for p in parts} == {"Meena Patel", "Rohit Yadav"}
    meena = next(p for p in parts if p["name"] == "Meena Patel")
    assert meena["mentor"] == "Neha Gupta" and meena["sponsor_kind"] == "launch_offer"
    assert meena["business_received"] == 12000 and meena["sales_change"] == 0.444
    # Put an ordinary member into Yuva, give a mentor, record baseline and a job
    amit = client.get("/api/admin/members?q=Amit", headers=h).json[0]
    r = client.patch(f"/api/admin/programmes/participants/{amit['id']}", headers=h,
                     json={"programme": "yuva", "mentor_id": amit["id"]})
    assert r.status_code == 400                               # can't mentor yourself
    r = client.patch(f"/api/admin/programmes/participants/{amit['id']}", headers=h,
                     json={"programme": "yuva", "mentor_id": meena["mentor_id"]})
    assert r.status_code == 200 and r.json["sponsor_kind"] == "launch_offer"
    r = client.put(f"/api/admin/programmes/participants/{amit['id']}/surveys/baseline", headers=h,
                   json={"monthly_sales": 10000, "has_bank_account": True, "status_text": "student", "confidence": 3})
    assert r.status_code == 200 and r.json["has_bank_account"] == 1
    assert client.put(f"/api/admin/programmes/participants/{amit['id']}/surveys/final", headers=h,
                      json={}).status_code == 400
    r = client.post(f"/api/admin/programmes/participants/{amit['id']}/outcomes", headers=h,
                    json={"kind": "job", "amount": 15000, "details": "Sales executive"})
    assert r.status_code == 201 and r.json["verified"] == 1
    imp = client.get("/api/admin/programmes/impact", headers=h).json["summary"]
    assert imp["participants"] == 3 and imp["by_programme"] == {"udyamini": 1, "yuva": 2}
    assert imp["loans"]["count"] == 1 and imp["loans"]["amount"] == 50000 and imp["women_loans_own_name"] == 1
    assert imp["jobs"]["count"] == 1 and imp["businesses_started"]["count"] == 1 and imp["hires"]["count"] == 1
    assert imp["business_received"] == 20500 and imp["with_mentor"] == 1.0
    yuva = client.get("/api/admin/programmes/impact?programme=yuva", headers=h).json["summary"]
    assert yuva["participants"] == 2
    csv_text = client.get("/api/admin/programmes/impact?format=csv", headers=h).get_data(as_text=True)
    assert csv_text.startswith("﻿Name,Programme") and "Meena Patel" in csv_text and "Summary" in csv_text


def test_csr_sponsor_takes_over_launch_offer_seats(client):
    h = login_admin(client)
    sponsors = client.get("/api/admin/programmes/sponsors", headers=h).json
    offer = next(s for s in sponsors if s["kind"] == "launch_offer")
    assert offer["participants"] == 2
    r = client.post("/api/admin/programmes/sponsors", headers=h, json={"name": "ABC Industries CSR", "kind": "csr"})
    assert r.status_code == 201
    csr = r.json["id"]
    r = client.post(f"/api/admin/programmes/sponsors/{csr}/assign", headers=h,
                    json={"from_sponsor_id": offer["id"], "programme": "udyamini"})
    assert r.json["participants"] == 1
    imp = client.get(f"/api/admin/programmes/impact?sponsor_id={csr}", headers=h).json["summary"]
    assert imp["participants"] == 1 and imp["by_programme"]["udyamini"] == 1
    # Leaders can read but only HQ manages sponsors
    lh = login_admin(client, "leader@example.com")
    assert client.post("/api/admin/programmes/sponsors", headers=lh, json={"name": "X"}).status_code == 403
    assert client.get("/api/admin/programmes/participants", headers=lh).status_code == 200


def test_member_sees_programme_and_reports_outcome(client):
    mh, _ = login_member(client, "9000000007")
    r = client.get("/api/me/programme", headers=mh).json
    assert r["programme"] == "udyamini" and r["mentor"]["name"] == "Neha Gupta" and r["membership_fee"] == 2500
    assert r["metrics"]["business_received"] == 12000 and len(r["outcomes"]) == 2
    r = client.post("/api/me/programme/outcomes", headers=mh, json={"kind": "order", "amount": 6000, "details": "School canteen order"})
    assert r.status_code == 201 and r.json["verified"] == 0
    # The mentor sees her mentee; ordinary members can't report programme results
    nh, _ = login_member(client, "9000000004")
    assert [m["name"] for m in client.get("/api/me/programme", headers=nh).json["mentees"]] == ["Meena Patel"]
    assert client.post("/api/me/programme/outcomes", headers=nh, json={"kind": "loan"}).status_code == 403


def test_chapter_type_and_programme_settings(client):
    h = login_admin(client)
    r = client.patch("/api/admin/chapters/1", headers=h, json={"chapter_type": "women"})
    assert r.status_code == 200 and r.json["chapter_type"] == "women"
    assert client.patch("/api/admin/chapters/1", headers=h, json={"chapter_type": "vip"}).status_code == 400
    assert client.get("/api/public/chapters").json[0]["chapter_type"] == "women"
    r = client.put("/api/admin/settings", headers=h, json={"udyamini_fee": 3000})
    assert r.status_code == 200 and client.get("/api/config").json["udyamini_fee"] == 3000


# ------------------------------------------------------------------ field validation
def test_api_rejects_bad_fields(client):
    h, _ = login_member(client)
    for body, word in ((({"email": "not-an-email"}), "email"), ({"website": "has spaces in it"}, "web address"),
                       ({"name": "x" * 121}, "too long")):
        r = client.patch("/api/me", json=body, headers=h)
        assert r.status_code == 400 and word in r.json["error"], (body, r.json)
    assert client.patch("/api/me", json={"email": "ok@example.com", "website": "example.com"}, headers=h).status_code == 200
    r = client.post("/api/public/applications", json={"name": "A", "phone": "12ab", "business_name": "B"})
    assert r.status_code == 400 and "phone" in r.json["error"]
    r = client.post("/api/public/visitors", json={"name": "A", "phone": "9876543210", "chapter_id": 1, "visit_date": "2027-02-30"})
    assert r.status_code == 400 and "date" in r.json["error"]


def test_programme_numbers_are_range_checked(client):
    h = login_admin(client)
    meena = next(p for p in client.get("/api/admin/programmes/participants", headers=h).json if p["programme"] == "udyamini")
    base = f"/api/admin/programmes/participants/{meena['id']}"
    assert client.put(base + "/surveys/endline", json={"confidence": 7}, headers=h).status_code == 400
    assert client.put(base + "/surveys/endline", json={"monthly_sales": -5}, headers=h).status_code == 400
    assert client.post(base + "/outcomes", json={"kind": "loan", "quantity": 0}, headers=h).status_code == 400
    assert client.post(base + "/outcomes", json={"kind": "spaceship"}, headers=h).status_code == 400


def test_database_checks_hold_without_the_api(app):
    with app.app_context():
        db = get_db()
        bad = ("INSERT INTO referrals(from_user, to_user, contact_name) VALUES (1, 1, 'Self')",
               "INSERT INTO one_to_ones(user_a, user_b, met_on) VALUES (1, 2, '2027-13-40')",
               "INSERT INTO payouts(city_id, period, amount) VALUES (1, '2027-1', 100)",
               "INSERT INTO tyfcb(user_id, amount) VALUES (1, 0)",
               "UPDATE users SET mentor_id = id WHERE id = 1",
               "UPDATE users SET public_listing = 5 WHERE id = 1")
        for sql in bad:
            if "mentor_id = id" in sql and app.config.get("DATABASE_URL"):
                continue   # MySQL cannot put this rule in a CHECK; the API enforces it (see schema_mysql.sql)
            with pytest.raises(IntegrityError):
                db.execute(sql)


# ------------------------------------------------------------------ inductions
def test_inductions_recorded_counted_and_reported(client):
    ah = login_admin(client)
    members = client.get("/api/admin/members?status=active", headers=ah).json
    rahul = next(m for m in members if m["phone"] == "+919000000001")
    priya = next(m for m in members if m["phone"] == "+919000000002")
    assert rahul["inductions"] == 0

    # The visitor's inviter is offered as the suggestion when they apply
    visitor = client.get("/api/admin/visitors", headers=ah).json[0]
    r = client.patch(f"/api/admin/visitors/{visitor['id']}", headers=ah, json={"invited_by": priya["id"]})
    assert r.status_code == 200 and r.json["invited_by"] == priya["id"]

    # Approving an application records who inducted the new member
    app_ = client.get("/api/admin/applications?status=pending", headers=ah).json[0]
    r = client.post(f"/api/admin/applications/{app_['id']}/approve", headers=ah, json={"inducted_by": rahul["id"]})
    assert r.status_code == 200, r.json
    approved = client.get("/api/admin/applications?status=approved", headers=ah).json[0]
    assert approved["inducted_by_name"] == rahul["name"]

    # An existing member can be marked as inducted by someone, with a past date; not by themselves
    r = client.patch(f"/api/admin/members/{priya['id']}", headers=ah,
                     json={"inducted_by": rahul["id"], "inducted_on": "2025-01-15"})
    assert r.status_code == 200 and r.json["inducted_by_name"] == rahul["name"]
    assert client.patch(f"/api/admin/members/{rahul['id']}", headers=ah,
                        json={"inducted_by": rahul["id"]}).status_code == 400
    assert client.patch(f"/api/admin/members/{priya['id']}", headers=ah,
                        json={"inducted_on": "15/01/2025"}).status_code == 400

    members = client.get("/api/admin/members?status=active", headers=ah).json
    assert next(m for m in members if m["id"] == rahul["id"])["inductions"] == 2

    # Report: one induction in the last 90 days (Karan), two all time
    rep = client.get("/api/admin/reports/inductions", headers=ah).json
    top = rep["rows"][0]
    assert top["member"] == rahul["name"] and top["inductions"] == 1 and top["inductions_total"] == 2
    assert top["inducted"] == "Karan Mehta"
    assert rep["summary"]["inductions"] == 1 and rep["summary"]["inductions_total"] == 2
    csv_ = client.get("/api/admin/reports/inductions?format=csv", headers=ah)
    assert "Before platform,Recorded here,Total" in csv_.get_data(as_text=True)

    # Chapter page leaderboard and the member's own home screen
    details = client.get(f"/api/admin/chapters/{rahul['chapter_id']}/details", headers=ah).json
    assert details["top_inducters"][0]["id"] == rahul["id"] and details["top_inducters"][0]["inductions"] == 2
    mh, _ = login_member(client, "9000000001")
    dash = client.get("/api/me/dashboard", headers=mh).json
    assert dash["inductions"] == 2 and {x["name"] for x in dash["inducted"]} == {"Karan Mehta", priya["name"]}
    assert client.get("/api/chapter", headers=mh).json["top_inducters"][0]["inductions"] == 2


def test_inductions_before_platform_ranking_and_star(client):
    ah = login_admin(client)
    members = client.get("/api/admin/members?status=active", headers=ah).json
    rahul = next(m for m in members if m["phone"] == "+919000000001")
    priya = next(m for m in members if m["phone"] == "+919000000002")
    amit = next(m for m in members if m["phone"] == "+919000000003")

    # Past inductions, typed in once; never negative
    r = client.patch(f"/api/admin/members/{priya['id']}", headers=ah, json={"inductions_before": 9})
    assert r.status_code == 200 and r.json["inductions_before"] == 9 and r.json["inductions"] == 9
    assert client.patch(f"/api/admin/members/{priya['id']}", headers=ah,
                        json={"inductions_before": -1}).status_code == 400

    # Recording an induction without a date counts it from today
    r = client.patch(f"/api/admin/members/{amit['id']}", headers=ah, json={"inducted_by": priya["id"]})
    assert r.status_code == 200 and r.json["inducted_on"]
    m = next(x for x in client.get("/api/admin/members?status=active", headers=ah).json if x["id"] == priya["id"])
    assert (m["inductions_before"], m["inductions_recorded"], m["inductions"]) == (9, 1, 10)

    rep = client.get("/api/admin/reports/inductions", headers=ah).json
    top = rep["rows"][0]
    assert (top["member"], top["before"], top["recorded"], top["inductions_total"], top["rank"]) == \
        (priya["name"], 9, 1, 10, 1)
    assert top["last_induction"] == r.json["inducted_on"][:10] and top["star"] is False   # 10 is not above 10
    sm = rep["summary"]
    assert sm["threshold"] == 10 and sm["inductions_total"] == 10 and sm["members_over"] == 0
    active = len([x for x in client.get("/api/admin/members?status=active", headers=ah).json])
    assert sm["missing_inducted_by"] == active - 1
    assert [(x["name"], x["inducted_by_name"]) for x in rep["latest"]] == [(amit["name"], priya["name"])]

    # HQ lowers the star threshold
    assert client.put("/api/admin/settings", headers=ah, json={"induction_star_threshold": 9}).status_code == 200
    rep = client.get("/api/admin/reports/inductions", headers=ah).json
    assert rep["rows"][0]["star"] is True and rep["summary"]["members_over"] == 1
    assert "*" in client.get("/api/admin/reports/inductions?format=csv", headers=ah).get_data(as_text=True)

    # The member app and the chapter leaderboard count the past inductions too
    mh, _ = login_member(client, "9000000002")
    dash = client.get("/api/me/dashboard", headers=mh).json
    assert (dash["inductions"], dash["inductions_before"], len(dash["inducted"])) == (10, 9, 1)
    assert client.get("/api/chapter", headers=mh).json["top_inducters"][0]["id"] == priya["id"]
    assert rahul["inductions"] == 0
