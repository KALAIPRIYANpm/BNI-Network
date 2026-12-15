"""Demo data so the admin panel and app have something to show. Safe to run once."""
from datetime import timedelta

from werkzeug.security import generate_password_hash

from .db import execute, get_db, one
from .payments import create_payment, mark_paid
from .timeutil import local_now

DEMO_ADMIN = ("admin@example.com", "ChangeMe123")
DEMO_PARTNER = ("partner@example.com", "ChangeMe123")
MEMBERS = [
    ("Rahul Sharma", "+919000000001", "Sharma & Associates", "Chartered Accountant (CA)", "President"),
    ("Priya Verma", "+919000000002", "Verma Realty", "Real Estate Agent – Residential", "Vice President"),
    ("Amit Jain", "+919000000003", "Jain Insurance Services", "Life Insurance Advisor", None),
    ("Neha Gupta", "+919000000004", "Smile Dental Clinic", "Dentist", None),
    ("Vikram Singh", "+919000000005", "Singh Interiors", "Interior Designer", None),
    ("Sana Khan", "+919000000006", "PixelCraft Studio", "Digital Marketing Agency", None),
    ("Meena Patel", "+919000000007", "Meena's Kitchen", "Home Food & Tiffin Service", None),
    ("Rohit Yadav", "+919000000008", "FixIt Mobile & Laptop Care", "Mobile & Computer Repair", None),
]
# index in MEMBERS -> (programme, mentor index, seat fee)
PROGRAMME_MEMBERS = {6: ("udyamini", 3, 2500), 7: ("yuva", 5, 2000)}


def seed():
    if one("SELECT id FROM users WHERE email = ?", (DEMO_ADMIN[0],)):
        return "Demo data already loaded."
    pw = generate_password_hash(DEMO_ADMIN[1])
    execute("INSERT INTO users(name, email, password_hash, role) VALUES('HQ Admin', ?, ?, 'super_admin')",
            (DEMO_ADMIN[0], pw))
    partner = execute("INSERT INTO users(name, email, password_hash, role, business_name) "
                      "VALUES('Indore Partner', ?, ?, 'partner', 'Indore City Partner')",
                      (DEMO_PARTNER[0], generate_password_hash(DEMO_PARTNER[1])))
    city = execute("INSERT INTO cities(name, state, tier, partner_user_id, franchise_fee) "
                   "VALUES('Indore', 'Madhya Pradesh', 'Tier 2', ?, 100000)", (partner,))
    chapter = execute("INSERT INTO chapters(name, city_id, meeting_day, meeting_time, venue, status) "
                      "VALUES('Indore Central', ?, 'Wednesday', '07:30', 'Hotel Sayaji, Vijay Nagar', 'active')", (city,))
    ids = []
    joined = (local_now().date() - timedelta(days=60)).isoformat() + " 08:00:00"
    for name, phone, biz, cat, title in MEMBERS:
        cat_id = one("SELECT id FROM categories WHERE name = ?", (cat,))["id"]
        role = "chapter_leader" if title else "member"
        uid = execute("INSERT INTO users(name, phone, business_name, category_id, chapter_id, role, leader_title, "
                      "about, created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                      (name, phone, biz, cat_id, chapter, role, title, f"{biz} serves clients across Indore.", joined))
        ids.append(uid)
        if len(ids) - 1 in PROGRAMME_MEMBERS:   # launch-offer seat, no joining fee
            mark_paid(create_payment(uid, "annual", PROGRAMME_MEMBERS[len(ids) - 1][2], "upi", "DEMO-UPI", name,
                                     chapter_id=chapter))
            continue
        mark_paid(create_payment(uid, "joining", 1000, "upi", "DEMO-UPI", name, chapter_id=chapter))
        mark_paid(create_payment(uid, "annual", 4000, "upi", "DEMO-UPI", name, chapter_id=chapter))
    # Leader login for the admin panel
    execute("UPDATE users SET email='leader@example.com', password_hash=? WHERE id = ?",
            (generate_password_hash("ChangeMe123"), ids[0]))
    # Meetings: four past (closed) and next eight
    today = local_now().date()
    last_wed = today - timedelta(days=(today.weekday() - 2) % 7 or 7)
    for i in range(4, 0, -1):
        d = (last_wed - timedelta(weeks=i - 1)).isoformat()
        mid = execute("INSERT INTO meetings(chapter_id, meeting_date, start_time, checkin_code, status) "
                      "VALUES(?,?, '07:30', ?, 'closed')", (chapter, d, f"PAST{i:02d}"))
        for j, uid in enumerate(ids):
            status = "absent" if (i + j) % 5 == 0 else ("late" if (i + j) % 4 == 0 else "present")
            execute("INSERT INTO attendance(meeting_id, user_id, status) VALUES(?,?,?)", (mid, uid, status))
    execute("INSERT INTO meetings(chapter_id, meeting_date, start_time, checkin_code) VALUES(?,?, '07:30', 'DEMO42')",
            (chapter, today.isoformat()))
    # Referrals, TYFCB and one-to-ones
    refs = [(0, 1, "Mr. Mehta – flat purchase", "hot", "closed"), (1, 0, "Patel Traders – GST filing", "warm", "in_progress"),
            (2, 4, "Agarwal family – new home interiors", "hot", "contacted"), (3, 5, "Clinic website revamp", "warm", "given"),
            (4, 1, "Shop space near MG Road", "cold", "given"), (5, 3, "Staff dental camp", "warm", "closed")]
    for a, b, contact, temp, status in refs:
        rid = execute("INSERT INTO referrals(from_user, to_user, contact_name, contact_phone, temperature, status) "
                      "VALUES(?,?,?,?,?,?)", (ids[a], ids[b], contact, "+919800000000", temp, status))
        if status == "closed":
            execute("INSERT INTO tyfcb(user_id, thanked_user_id, referral_id, amount) VALUES(?,?,?,?)",
                    (ids[b], ids[a], rid, 85000 if b == 1 else 24000))
    for a, b in [(0, 1), (2, 4), (3, 5), (1, 4)]:
        execute("INSERT INTO one_to_ones(user_a, user_b, met_on, notes) VALUES(?,?,?, 'Coffee meeting')",
                (ids[a], ids[b], (today - timedelta(days=10)).isoformat()))
    # Udyamini / Yuva participants: mentor, launch-offer sponsor, baseline survey, first results
    offer = one("SELECT id FROM sponsors WHERE kind = 'launch_offer' ORDER BY id LIMIT 1")["id"]
    started = (today - timedelta(days=55)).isoformat()
    for idx, (programme, mentor_idx, _fee) in PROGRAMME_MEMBERS.items():
        execute("UPDATE users SET programme=?, programme_joined=?, mentor_id=?, sponsor_id=? WHERE id=?",
                (programme, started, ids[mentor_idx], offer, ids[idx]))
    meena, rohit = ids[6], ids[7]
    execute("INSERT INTO programme_surveys(user_id, stage, survey_date, monthly_sales, monthly_income, employees, "
            "has_bank_account, has_udyam, uses_upi, has_gst, online_presence, confidence) "
            "VALUES(?, 'baseline', ?, 18000, 9000, 0, 1, 0, 1, 0, 0, 2)", (meena, started))
    execute("INSERT INTO programme_surveys(user_id, stage, survey_date, monthly_sales, monthly_income, employees, "
            "has_bank_account, has_udyam, uses_upi, has_gst, online_presence, confidence) "
            "VALUES(?, 'midline', ?, 26000, 13500, 1, 1, 1, 1, 0, 1, 4)", (meena, (today - timedelta(days=3)).isoformat()))
    execute("INSERT INTO programme_surveys(user_id, stage, survey_date, monthly_sales, monthly_income, employees, "
            "has_bank_account, has_udyam, uses_upi, has_gst, online_presence, status_text, confidence) "
            "VALUES(?, 'baseline', ?, 0, 0, 0, 1, 0, 1, 0, 0, 'unemployed', 2)", (rohit, started))
    execute("INSERT INTO programme_outcomes(user_id, kind, outcome_date, amount, details, verified) "
            "VALUES(?, 'loan', ?, 50000, 'Mudra Shishu loan in her own name', 1)", (meena, (today - timedelta(days=12)).isoformat()))
    execute("INSERT INTO programme_outcomes(user_id, kind, outcome_date, quantity, details, verified) "
            "VALUES(?, 'hire', ?, 1, 'Helper for tiffin deliveries', 1)", (meena, (today - timedelta(days=8)).isoformat()))
    execute("INSERT INTO programme_outcomes(user_id, kind, outcome_date, details, verified) "
            "VALUES(?, 'business_started', ?, 'Opened repair counter at a member''s electronics shop', 1)",
            (rohit, (today - timedelta(days=20)).isoformat()))
    for giver, receiver, contact, amount in [(4, 6, "Site lunch for interior project", 12000),
                                             (0, 7, "Office laptops servicing", 8500)]:
        rid = execute("INSERT INTO referrals(from_user, to_user, contact_name, contact_phone, temperature, status) "
                      "VALUES(?,?,?,?, 'hot', 'closed')", (ids[giver], ids[receiver], contact, "+919800000000"))
        execute("INSERT INTO tyfcb(user_id, thanked_user_id, referral_id, amount) VALUES(?,?,?,?)",
                (ids[receiver], ids[giver], rid, amount))
    # A pending application and a visitor
    cat = one("SELECT id FROM categories WHERE name = 'Printing Press'")["id"]
    execute("INSERT INTO applications(name, phone, business_name, category_id, chapter_id, about, reference_name) "
            "VALUES('Karan Mehta', '+919000000010', 'Mehta Printers', ?, ?, 'Offset and digital printing', 'Rahul Sharma')",
            (cat, chapter))
    execute("INSERT INTO visitors(name, phone, business_name, category_text, chapter_id, visit_date) "
            "VALUES('Pooja Rao', '+919000000011', 'Rao Caterers', 'Caterer', ?, ?)", (chapter, today.isoformat()))
    return ("Demo loaded. Admin: admin@example.com / ChangeMe123 · Partner: partner@example.com / ChangeMe123 · "
            "Leader: leader@example.com / ChangeMe123 · Member app phones: 9000000001–9000000008 "
            "(set OTP_DEV_MODE=1 to see codes) · Today's check-in code: DEMO42")
