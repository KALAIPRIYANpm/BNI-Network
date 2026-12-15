# White-label Business Networking Platform

A complete referral-network platform (chapters, weekly meetings, referrals, closed business, member scores, fees and franchise revenue splits) that you can rebrand for any client.

| Part | Folder | Tech | Who uses it |
|---|---|---|---|
| Backend API | `backend/` | Python 3.11+, Flask, SQLite (PostgreSQL-ready SQL) | Everything talks to it |
| Admin panel | `backend/admin_web/` (served at `/admin`) | Plain HTML/JS, no build step | HQ, city partners, chapter leaders |
| Public website | `backend/templates/` (served at `/`) | Server-rendered pages | Visitors and applicants |
| Member web app | `backend/member_web/` (served at `/app`) | Plain HTML/JS, installable to the home screen | Members, usable today on any phone |
| Member app (native) | `mobile/` | Flutter (Android + iOS) | Members, once built for the stores |

## What it does

**Members (mobile app)**
- Log in with mobile number and SMS code (OTP)
- Home: member score (green / amber / red), referrals, business closed, one-to-ones, attendance, next meeting
- Member directory (own chapter or whole network) with call and WhatsApp buttons
- Give referrals (hot / warm / cold), track received referrals, update status
- Log "thank you for closed business" (TYFCB) and one-to-ones
- Scan the meeting QR to check in (late is marked automatically)
- Pay membership online (Razorpay) or by UPI with a reference, see payment history
- Notifications, profile editing
- **Return on membership**: business received against fees paid (for example "4.8x"), by month and by who sent it, shareable on WhatsApp
- **Customer enquiries** from the public directory, with call / WhatsApp buttons and won / lost tracking; members can hide themselves from the directory

**HQ, partners and leaders (admin panel)**
- Dashboard: members, chapters, referrals, business closed, revenue by month
- **Reports** (download to Excel or print/save as PDF): traffic signal (every member's green/amber/red score), attendance (present, late, substitute, medical, absent for any dates), chapter comparison
- Applications from the website: approve (category clash check) and record fees in one step
- Visitors pipeline, members (add, edit, deactivate, give leader access)
- Chapters: category seat map (which seats are open), member scores
- Meetings: create 8 weeks at a time, QR + code on screen, attendance sheet, close meeting
- Payments: record UPI/bank/cash, confirm member-reported UPI payments
- Finance: HQ / partner / chapter-fund split per month, partner payouts with bank reference
- Cities and partners, 163 business categories (editable), CSV exports
- **Branding & settings**: name, tagline, logo, colours, fees, revenue splits, UPI ID, Razorpay key

**Women & youth programmes (Udyamini and Yuva)**
- One network, three tracks: business members, Udyamini (women) and Yuva (youth). Applicants pick their track on the join form; the website has a "Women & youth" page.
- **Launch offer now, CSR later**: programme seats start at a lower self-funded price (₹2,500 Udyamini / ₹2,000 Yuva, no joining fee, editable in Settings). Every seat is linked to a sponsor, starting with "Launch offer (self-funded)". When a CSR sponsor signs (for example after the 6-month pilot), HQ adds it under Admin → Women & youth → Sponsors and uses **Move seats here**; each participant keeps their baseline and results.
- Mentor per participant (an experienced member), baseline / midline / endline surveys (sales, income, bank account, Udyam, UPI, GST, online presence, confidence)
- Results: loans (in her own name), jobs, internships, businesses started, hires, orders. Admin entries are verified; members can report their own, which HQ checks.
- **Impact report** for CSR partners: participants, attendance, business received per participant, sales change, formalisation before/after, cost per participant, business per rupee; download to Excel or print to PDF, filter by programme or sponsor.
- Chapters can be mixed, women-only or campus; 5 starter-business categories added (163 in total).
- Member app: programme card on Home, "My programme" screen (mentor contact, progress, results, report a result); mentors see their mentees.

**Access is scoped by role**: HQ sees everything; a city partner sees only their city's chapters; a chapter leader sees only their chapter.

**Public website**: landing page with live stats, a **business directory** where customers find verified members and send enquiries (no phone numbers shown), chapter finder, "Visit a meeting" booking, application form that greys out taken categories.

## Try it on your computer (5 minutes)

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export SECRET_KEY=dev OTP_DEV_MODE=1                    # Windows: set SECRET_KEY=dev
flask --app wsgi seed-demo                              # demo city, chapter, 6 members
flask --app wsgi run --host 0.0.0.0 --port 5000
```

- Website: http://localhost:5000
- Admin: http://localhost:5000/admin, log in as `admin@example.com` / `ChangeMe123`
  (also `partner@example.com` and `leader@example.com`, same password)
- Member app: http://localhost:5000/app, log in with phone `9000000001` to `9000000008` (`9000000007` = Meena, a Udyamini participant; `9000000008` = Rohit, a Yuva participant). With `OTP_DEV_MODE=1` the code is filled in automatically.
- Today's meeting check-in code: `DEMO42`

For a real launch, skip `seed-demo` and create your HQ login instead:

```bash
flask --app wsgi create-admin --name "Your Name" --email you@yourbrand.in --password "a-strong-password"
```

Check that everything works:

```bash
cd backend
pip install pytest && python -m pytest          # 29 automated tests: login, referrals, check-in, approvals, splits, roles, Razorpay, payouts
python tools/smoke_test.py                      # 15-step end-to-end journey over real HTTP (apply -> approve -> pay -> log in ->
                                                # check in -> refer -> close business -> directory enquiry -> ROI -> reports -> rebrand)
```

## Use MySQL instead of SQLite (optional)

By default the data lives in one SQLite file (`backend/instance/network.db`). To use MySQL 8.0+, set `DATABASE_URL`;
the database and its tables (`backend/schema_mysql.sql`) are created on first start.

```bash
cd backend
pip install -r requirements.txt                         # includes PyMySQL
set DATABASE_URL=mysql://root:YOUR_PASSWORD@localhost:3306/netplatform     # Mac/Linux: export DATABASE_URL=...
flask --app wsgi seed-demo                              # either load demo data...
python tools/sqlite_to_mysql.py %DATABASE_URL%          # ...or copy everything from network.db (keeps ids)
flask --app wsgi run --host 0.0.0.0 --port 5000
```

Special characters in the password must be URL-encoded (`@` -> `%40`, `#` -> `%23`).
Run the tests on MySQL with `TEST_DATABASE_URL=mysql://.../netplatform_test` (that database is wiped for every test).

## Get the mobile app: Android and iPhone (one Flutter codebase)

### Android (no Flutter install needed)

1. Put this folder in a private GitHub repository.
2. GitHub → **Actions** → **Build platform and app** → **Run workflow**. Enter your server address, app name and package ID.
3. When it finishes (about 10 minutes), download **android-app** from the run page:
   - `app-release.apk` installs directly on Android phones.
   - `app-release.aab` is for the Play Store.

The same workflow runs the backend tests, the end-to-end check and `flutter analyze` on every push. To build on your own computer instead, see `mobile/README.md`.

### iPhone

The same workflow also builds the iPhone app (the `ios` job) to prove it compiles. To install it on iPhones and publish it on the App Store you need an Apple Developer account (US$99 a year) and a Mac with Xcode, or a cloud service such as Codemagic. Steps are in `mobile/README.md` under "iPhone app".

## Put it live

```bash
cp deploy/.env.example deploy/.env       # domain, secret key, SMS and Razorpay keys
docker compose up -d --build             # platform + automatic HTTPS
docker compose exec api flask --app wsgi create-admin --name "HQ" --email you@yourbrand.in --password "..."
```

Step-by-step plan for the launch month: `docs/GO_LIVE_CHECKLIST.md`.

## More

- `docs/WHITE_LABEL.md`: rebranding for a new client, step by step
- `docs/GO_LIVE_CHECKLIST.md`: 4-week launch plan and final checks
- `docs/DEPLOY.md`: putting it live (server, HTTPS, SMS, Razorpay, backups, app stores)
- `docs/API.md`: every API endpoint
- `docs/TECH_STACK.md`: the final technology stack, folder map and scaling path
- `docs/DATABASE.md`: database design: logical model, relationships, business rules and column validation
- `docs/DATABASE_TABLES.md`: every table and column (generated by `python backend/tools/db_docs.py`)
- `docs/er_logical.png` and `docs/er_diagram.png`: logical and full ER diagrams
