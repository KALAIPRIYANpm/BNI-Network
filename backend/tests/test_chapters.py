"""Chapter page, roster import, shared categories, attendance register and member logins."""
import os

from netapp.db import get_db
from netapp.timeutil import local_now

from .test_api import app, client, login_admin, login_member  # noqa: F401  (pytest fixtures)

ROSTER = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "hef_jayanagar_roster.csv")


def _new_chapter(client, ah, exclusive=0, name="Jayanagar"):
    city = client.post("/api/admin/cities", json={"name": "Bengaluru " + name, "state": "Karnataka"}, headers=ah).json
    r = client.post("/api/admin/chapters", json={"name": name, "city_id": city["id"], "status": "active",
                                                 "category_exclusive": exclusive, "about": "Hindu Economic Forum"},
                    headers=ah)
    assert r.status_code == 201, r.json
    return r.json


# ------------------------------------------------------------------ roster import
def test_hef_roster_imports_and_reimports_without_duplicates(client):
    ah = login_admin(client)
    ch = _new_chapter(client, ah)
    with open(ROSTER, encoding="utf-8") as fh:
        text = fh.read()
    preview = client.post(f"/api/admin/chapters/{ch['id']}/import", json={"csv": text}, headers=ah).json
    assert preview["dry_run"] and preview["created"] == 68
    assert client.get(f"/api/admin/members?chapter_id={ch['id']}", headers=ah).json == []   # nothing saved

    r = client.post(f"/api/admin/chapters/{ch['id']}/import", json={"csv": text, "dry_run": False}, headers=ah).json
    assert (r["created"], r["updated"], r["skipped"]) == (68, 0, 0)
    bad = [x for x in r["rows"] if x["notes"]]
    assert [x["name"] for x in bad] == ["Rahul Gupta"]          # 9-digit number in the PDF
    members = client.get(f"/api/admin/members?chapter_id={ch['id']}", headers=ah).json
    assert len(members) == 68
    abhishek = next(m for m in members if m["name"] == "Abhishek Thunga")
    assert (abhishek["business_name"], abhishek["phone"], abhishek["category"]) == \
        ("Turiya", "+919900066693", "Digital & Virtual Tours")
    assert sum(1 for m in members if m["category"] == "Chartered Accountant (CA)") == 2   # shared category
    assert next(m for m in members if m["name"] == "Naveen Palyam")["phone"] == "+919663374111"

    again = client.post(f"/api/admin/chapters/{ch['id']}/import", json={"csv": text, "dry_run": False}, headers=ah).json
    assert (again["created"], again["updated"]) == (0, 68)
    assert len(client.get(f"/api/admin/members?chapter_id={ch['id']}", headers=ah).json) == 68


def test_import_reads_name_with_business_in_brackets_and_tabs(client):
    ah = login_admin(client)
    ch = _new_chapter(client, ah)
    text = "Sl No\tName\tPh No\tCategory\n1\tAnand Raju (Ideal Drapes & Décor)\t8971831950\tDRAPES & DÉCOR\n"
    r = client.post(f"/api/admin/chapters/{ch['id']}/import", json={"csv": text, "dry_run": False}, headers=ah).json
    assert r["created"] == 1
    m = client.get(f"/api/admin/members?chapter_id={ch['id']}", headers=ah).json[0]
    assert (m["name"], m["business_name"]) == ("Anand Raju", "Ideal Drapes & Décor")


def test_import_reads_inducted_by_and_joined_on(client):
    ah = login_admin(client)
    ch = _new_chapter(client, ah)
    text = ("Name,Phone,Inducted by (sponsor),Joined on\n"
            "Alka Jain,9811100001,,01/02/2024\n"
            "Ravi Kumar,9811100002,Alka Jain,15-Mar-2025\n"
            "Sita Rao,9811100003,Alka,2026-01-10\n"          # first name only: still one clear match
            "Old Member,9811100004,Nobody Here,someday\n")
    r = client.post(f"/api/admin/chapters/{ch['id']}/import", json={"csv": text, "dry_run": False}, headers=ah).json
    assert r["created"] == 4
    notes = {x["name"]: x["notes"] for x in r["rows"]}
    assert "_rec" not in r["rows"][0]
    assert any("Nobody Here" in n for n in notes["Old Member"]) and any("someday" in n for n in notes["Old Member"])
    members = {m["name"]: m for m in client.get(f"/api/admin/members?chapter_id={ch['id']}", headers=ah).json}
    assert (members["Ravi Kumar"]["inducted_by_name"], members["Ravi Kumar"]["inducted_on"]) == ("Alka Jain", "2025-03-15")
    assert members["Sita Rao"]["inducted_by_name"] == "Alka Jain"
    assert (members["Alka Jain"]["inducted_by"], members["Alka Jain"]["inducted_on"]) == (None, "2024-02-01")
    assert members["Alka Jain"]["inductions"] == 2

    # A dry run saves nothing
    ch2 = _new_chapter(client, ah, name="Basavanagudi")
    client.post(f"/api/admin/chapters/{ch2['id']}/import", json={"csv": text.replace("98111", "98222")}, headers=ah)
    assert client.get(f"/api/admin/members?chapter_id={ch2['id']}", headers=ah).json == []


def test_import_keeps_people_in_their_own_chapter(client):
    ah = login_admin(client)
    ch = _new_chapter(client, ah)
    text = "Name,Phone,Category\nSomebody Else,9000000002,Loans\n"     # 9000000002 is a demo member in Indore
    r = client.post(f"/api/admin/chapters/{ch['id']}/import", json={"csv": text, "dry_run": False}, headers=ah).json
    assert r["skipped"] == 1 and "Already a member" in r["rows"][0]["notes"][0]


def test_import_needs_a_header(client):
    ah = login_admin(client)
    r = client.post("/api/admin/chapters/1/import", json={"csv": "a,b\nc,d"}, headers=ah)
    assert r.status_code == 400 and "header" in r.json["error"]


# ------------------------------------------------------------------ shared categories
def test_shared_category_chapter_allows_two_members_and_exclusive_switch_is_guarded(client):
    ah = login_admin(client)
    ch = _new_chapter(client, ah, exclusive=0)
    for phone in ("9811111111", "9822222222"):
        r = client.post("/api/admin/members", json={"name": "CA " + phone, "phone": phone, "chapter_id": ch["id"],
                                                    "category_id": 1}, headers=ah)
        assert r.status_code == 201, r.json
    cats = client.get(f"/api/public/categories?chapter_id={ch['id']}").json
    assert not any(c["taken"] for c in cats)
    r = client.patch(f"/api/admin/chapters/{ch['id']}", json={"category_exclusive": 1}, headers=ah)
    assert r.status_code == 409 and "share the category" in r.json["error"]
    # The demo chapter is still one-per-category
    r = client.post("/api/admin/members", json={"name": "Second CA", "phone": "9833333333", "chapter_id": 1,
                                                "category_id": 1}, headers=ah)
    assert r.status_code == 409


# ------------------------------------------------------------------ logins
def test_admin_gives_login_member_logs_in_with_mobile_and_changes_password(client):
    ah = login_admin(client)
    m = next(x for x in client.get("/api/admin/members", headers=ah).json if x["phone"] == "+919000000003")
    assert m["has_login"] == 0
    assert client.post("/api/auth/password-login", json={"phone": "9000000003", "password": "x"}).status_code == 400
    card = client.post(f"/api/admin/members/{m['id']}/credentials", json={}, headers=ah).json
    assert card["password"] and "9000000003" in card["message"] and card["app_url"].endswith("/app/")
    assert client.post("/api/auth/password-login", json={"phone": "9000000003", "password": "wrong"}).status_code == 401
    r = client.post("/api/auth/password-login", json={"phone": "90000 00003", "password": card["password"]})
    assert r.status_code == 200
    mh = {"Authorization": "Bearer " + r.json["token"]}
    assert client.get("/api/me", headers=mh).json["name"] == m["name"]
    # members can't use the admin panel even with a password
    assert client.post("/api/auth/login", json={"login": "9000000003", "password": card["password"]}).status_code == 403
    # change password: needs the current one; the old token stops working
    assert client.post("/api/auth/change-password", json={"current_password": "nope", "new_password": "longenough1"},
                       headers=mh).status_code == 400
    r = client.post("/api/auth/change-password", json={"current_password": card["password"], "new_password": "longenough1"},
                    headers=mh)
    assert r.status_code == 200
    assert client.get("/api/me", headers=mh).status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer " + r.json["token"]}).status_code == 200
    assert client.post("/api/auth/password-login", json={"phone": "9000000003", "password": "longenough1"}).status_code == 200


def test_bulk_logins_skip_members_who_have_one(client):
    ah = login_admin(client)
    r = client.post("/api/admin/chapters/1/credentials", json={}, headers=ah).json
    phones = {c["phone"] for c in r["logins"]}
    assert "+919000000001" not in phones                    # the leader already has a password
    assert len(phones) == 7
    assert client.post("/api/admin/chapters/1/credentials", json={}, headers=ah).json["count"] == 0


def test_admin_logs_in_with_mobile_and_guessing_is_stopped(client):
    assert client.post("/api/auth/login", json={"login": "9000000001", "password": "ChangeMe123"}).status_code == 200
    for _ in range(10):
        client.post("/api/auth/login", json={"email": "leader@example.com", "password": "guess"})
    r = client.post("/api/auth/login", json={"email": "leader@example.com", "password": "ChangeMe123"})
    assert r.status_code == 429


def test_config_tells_the_app_which_logins_exist(client):
    cfg = client.get("/api/config").json
    assert cfg["password_login"] is True and cfg["otp_login"] is True     # OTP_DEV_MODE in tests


# ------------------------------------------------------------------ chapter page
def test_chapter_details_for_admin_and_member(client):
    ah = login_admin(client)
    client.patch("/api/admin/chapters/1", json={"about": "We meet every Wednesday."}, headers=ah)
    d = client.get("/api/admin/chapters/1/details", headers=ah).json
    assert d["about"] == "We meet every Wednesday." and d["member_count"] == 8
    assert {l["leader_title"] for l in d["leaders"]} == {"President", "Vice President"}
    assert d["with_login"] == 1 and d["meetings_held_90d"] >= 4
    mh, _ = login_member(client, "9000000004")
    c = client.get("/api/chapter", headers=mh).json
    assert c["name"] == "Indore Central" and c["member_count"] == 8 and "role" not in c["members"][0]
    assert "password_hash" not in str(c)


def test_leader_cannot_open_another_chapter(client):
    ah = login_admin(client)
    ch = _new_chapter(client, ah)
    lh = login_admin(client, "leader@example.com")
    assert client.get(f"/api/admin/chapters/{ch['id']}/details", headers=lh).status_code == 403
    assert client.get(f"/api/admin/chapters/{ch['id']}/attendance", headers=lh).status_code == 403


# ------------------------------------------------------------------ attendance
def test_attendance_register_bulk_marking_and_clearing(client, app):
    ah = login_admin(client)
    reg = client.get("/api/admin/chapters/1/attendance", headers=ah).json
    assert len(reg["members"]) == 8 and len(reg["meetings"]) >= 5
    today = next(m for m in reg["meetings"] if m["meeting_date"] == local_now().date().isoformat())
    assert today["unmarked"] == 8
    first = reg["members"][0]["id"]
    assert client.post(f"/api/admin/meetings/{today['id']}/attendance", json={"user_id": first, "status": "late"},
                       headers=ah).status_code == 200
    r = client.post(f"/api/admin/meetings/{today['id']}/attendance/bulk", json={"status": "present"}, headers=ah).json
    assert r["marked"] == 7                                    # everyone except the one already marked
    detail = client.get(f"/api/admin/meetings/{today['id']}", headers=ah).json
    assert next(a for a in detail["attendance"] if a["user_id"] == first)["status"] == "late"
    # clear a mark
    client.post(f"/api/admin/meetings/{today['id']}/attendance", json={"user_id": first, "status": None}, headers=ah)
    reg = client.get("/api/admin/chapters/1/attendance", headers=ah).json
    assert next(m for m in reg["meetings"] if m["id"] == today["id"])["unmarked"] == 1
    csv = client.get("/api/admin/chapters/1/attendance?format=csv", headers=ah)
    assert csv.status_code == 200 and csv.data.decode().startswith("Member,Business")
    # someone from another chapter can't be marked here
    ch = _new_chapter(client, ah)
    other = client.post("/api/admin/members", json={"name": "Outsider", "phone": "9844444444", "chapter_id": ch["id"]},
                        headers=ah).json
    r = client.post(f"/api/admin/meetings/{today['id']}/attendance", json={"user_id": other["id"], "status": "present"},
                    headers=ah)
    assert r.status_code == 400


def test_checkin_after_being_marked_absent_counts(client):
    ah = login_admin(client)
    mh, user = login_member(client, "9000000005")
    meeting = next(m for m in client.get("/api/admin/meetings?chapter_id=1", headers=ah).json
                   if m["meeting_date"] == local_now().date().isoformat())
    client.post(f"/api/admin/meetings/{meeting['id']}/attendance", json={"user_id": user["id"], "status": "absent"},
                headers=ah)
    r = client.post("/api/meetings/checkin", json={"code": "DEMO42"}, headers=mh)
    assert r.status_code == 200 and r.json["status"] in ("present", "late")


def test_cancelled_meeting_is_not_counted(client):
    ah = login_admin(client)
    reg = client.get("/api/admin/chapters/1/attendance", headers=ah).json
    past = [m for m in reg["meetings"] if m["status"] == "closed"]
    before = client.get("/api/admin/chapters/1/details", headers=ah).json["meetings_held_90d"]
    r = client.patch(f"/api/admin/meetings/{past[0]['id']}", json={"status": "cancelled", "notes": "Holiday"}, headers=ah)
    assert r.status_code == 200 and r.json["notes"] == "Holiday"
    assert client.get("/api/admin/chapters/1/details", headers=ah).json["meetings_held_90d"] == before - 1


# ------------------------------------------------------------------ bug fixes
def test_blank_email_can_be_saved(client):
    mh, _ = login_member(client, "9000000006")
    r = client.patch("/api/me", json={"email": "", "about": "Branding studio"}, headers=mh)
    assert r.status_code == 200 and r.json["email"] is None
    ah = login_admin(client)
    m = next(x for x in client.get("/api/admin/members", headers=ah).json if x["phone"] == "+919000000006")
    r = client.patch(f"/api/admin/members/{m['id']}", json={"email": "", "business_name": ""}, headers=ah)
    assert r.status_code == 200


def test_admin_can_fix_a_members_mobile(client):
    ah = login_admin(client)
    m = next(x for x in client.get("/api/admin/members", headers=ah).json if x["phone"] == "+919000000007")
    assert client.patch(f"/api/admin/members/{m['id']}", json={"phone": "9000000008"}, headers=ah).status_code == 409
    r = client.patch(f"/api/admin/members/{m['id']}", json={"phone": "95358 78610"}, headers=ah)
    assert r.status_code == 200 and r.json["phone"] == "+919535878610"


def test_approve_without_category_gives_a_clear_error(client, app):
    ah = login_admin(client)
    with app.app_context():
        get_db().execute("UPDATE applications SET category_id = NULL")
        get_db().commit()
    app_id = client.get("/api/admin/applications?status=pending", headers=ah).json[0]["id"]
    r = client.post(f"/api/admin/applications/{app_id}/approve", json={}, headers=ah)
    assert r.status_code == 400 and "category" in r.json["error"]


def test_partner_cannot_reject_payments_outside_their_city(client, app):
    ah = login_admin(client)
    city = client.post("/api/admin/cities", json={"name": "Elsewhere"}, headers=ah).json
    p = client.post("/api/admin/payments", json={"purpose": "event", "amount": 500, "city_id": city["id"],
                                                 "mark_paid": False}, headers=ah).json
    ph = login_admin(client, "partner@example.com")
    assert client.post(f"/api/admin/payments/{p['id']}/reject", headers=ph).status_code == 403


# ------------------------------------------------------------------ start-up set-up (fresh database)
def _fresh_app(tmp_path, monkeypatch, **env):
    from netapp import create_app
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "fresh"))
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    return create_app({"TESTING": True, "SECRET_KEY": "test", "SEED_CHAPTERS": True})


def test_fresh_database_gets_jayanagar_and_admin_from_environment(tmp_path, monkeypatch):
    if os.environ.get("TEST_DATABASE_URL"):
        return                      # this test checks the SQLite start-up path
    app = _fresh_app(tmp_path, monkeypatch, ADMIN_EMAIL="Owner@Gmail.com", ADMIN_PASSWORD="StrongPass1")
    c = app.test_client()
    r = c.post("/api/auth/login", json={"login": "owner@gmail.com", "password": "StrongPass1"})
    assert r.status_code == 200
    ah = {"Authorization": "Bearer " + r.json["token"]}
    ch = next(x for x in c.get("/api/admin/chapters", headers=ah).json if x["name"] == "Hindu Economic Forum - Jayanagar")
    assert ch["members"] == 68 and ch["meeting_day"] == "Thursday" and ch["category_exclusive"] == 0 and ch["city"] == "Jayanagar"
    # a restart keeps admin-panel edits and adds nobody twice
    c.patch(f"/api/admin/chapters/{ch['id']}", json={"venue": "Jayanagar 4th Block"}, headers=ah)
    app2 = _fresh_app(tmp_path, monkeypatch, ADMIN_EMAIL="owner@gmail.com", ADMIN_PASSWORD="Different99")
    c2 = app2.test_client()
    assert c2.post("/api/auth/login", json={"login": "owner@gmail.com", "password": "StrongPass1"}).status_code == 200
    again = next(x for x in c2.get("/api/admin/chapters", headers=ah).json if x["name"] == "Hindu Economic Forum - Jayanagar")
    assert again["members"] == 68 and again["venue"] == "Jayanagar 4th Block"
    # a chapter still called by an older name (e.g. "Jayanagar") is recognised, not created a second time
    c2.patch(f"/api/admin/chapters/{ch['id']}", json={"name": "Jayanagar"}, headers=ah)
    app3 = _fresh_app(tmp_path, monkeypatch)
    names = [x["name"] for x in app3.test_client().get("/api/admin/chapters", headers=ah).json]
    assert names.count("Jayanagar") == 1 and "Hindu Economic Forum - Jayanagar" not in names


def test_dashboard_warns_when_storage_is_temporary(client, monkeypatch):
    ah = login_admin(client)
    assert client.get("/api/admin/dashboard", headers=ah).json["storage_temporary"] is False
    monkeypatch.setenv("RENDER", "true")
    expected = not bool(os.environ.get("TEST_DATABASE_URL"))     # MySQL is permanent storage
    assert client.get("/api/admin/dashboard", headers=ah).json["storage_temporary"] is expected
