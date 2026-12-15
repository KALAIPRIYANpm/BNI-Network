# Technology stack (final)

One server, one database, three front ends: the public website, the web apps (admin and member), and the Android/iPhone app.

```
 Phones (Flutter app: Android + iPhone)      Browsers (website, admin panel, member web app)
                 \                                   /
                  HTTPS (Caddy, automatic Let's Encrypt certificates)
                                   |
                 Python 3.12 + Flask 3 API, served by Gunicorn (Docker)
                                   |
                 SQLite database (WAL) on a Docker volume  ->  PostgreSQL when it outgrows one server
                                   |
          MSG91 (SMS login codes)   Razorpay + UPI (payments)
```

| Layer | Technology | Why |
| --- | --- | --- |
| **Mobile app** | Flutter (Dart 3.3+), one codebase for **Android and iPhone** | One team, two stores, native performance |
| Mobile packages | `provider` (state), `http` (API), `shared_preferences` (login token), `mobile_scanner` (QR check-in), `url_launcher` (call, WhatsApp, UPI), `razorpay_flutter` (payments) | Small, well-maintained packages |
| Mobile minimums | Android 5.0 (API 21)+, iOS 13+ | Covers almost all phones in tier 2/3 India |
| **Public website** | Server-rendered HTML (Flask + Jinja templates), plain CSS | Fast on slow mobile data, good for Google search |
| **Admin panel** | Single-page app in plain JavaScript (no framework) at `/admin` | No build step; loads quickly; easy to white-label |
| **Member web app** | Installable PWA in plain JavaScript at `/app`, with a service worker | Members without the store app can still use everything |
| **Backend API** | Python 3.12, Flask 3, Gunicorn 22 (3 workers) | Simple, proven, cheap to host |
| Validation | Field rules on every request (`netapp/validation.py`) + database CHECK/UNIQUE/FOREIGN KEY rules | Bad data stopped twice |
| **Database** | SQLite 3 in WAL mode (pilot); portable SQL ready for PostgreSQL | Zero set-up for a pilot; clear path to scale |
| Login | Members: SMS one-time code (MSG91, DLT-registered template), code stored as an HMAC hash with expiry and attempt limit. Admins: email + password (Werkzeug salted hash). Sessions: signed tokens (itsdangerous) that can be revoked | No passwords for members to forget |
| Access control | Roles: HQ, city partner, chapter leader, member; every admin query limited to the user's city or chapter | Partners see only their own data |
| Payments | Razorpay (cards, UPI, net banking) with signature and webhook checks; manual UPI with reference number confirmed by admin | Works with or without a gateway |
| Reports | Excel-ready CSV downloads (UTF-8 with BOM), print to PDF from the browser | No extra software |
| **Hosting** | Docker + Docker Compose; Caddy reverse proxy with automatic HTTPS | One command to go live on any ₹500–1,500/month VPS |
| Backups | Daily SQLite `.backup` copy (see `DEPLOY.md`) | Restore in minutes |
| **CI/CD** | GitHub Actions: backend tests and end-to-end check, Android APK + Play Store bundle, iPhone build check | Builds the app without Flutter on your computer |
| Tests | pytest (37 API tests), 16-step end-to-end check, Flutter unit tests | Every push is checked |

## Where each part lives

| Folder | Contents |
| --- | --- |
| `backend/netapp/` | API: auth, public, member, admin, programmes (women & youth), payments, reports, validation |
| `backend/schema.sql` | Database tables and rules |
| `backend/templates/` | Public website pages |
| `backend/admin_web/` | Admin panel |
| `backend/member_web/` | Member web app (PWA) |
| `backend/tests/`, `backend/tools/` | Tests, end-to-end check, database document generator |
| `mobile/lib/` | Flutter app (screens, API client, state) |
| `mobile/tool/setup_platforms.sh` | Creates the Android and iOS project folders with the right permissions |
| `deploy/`, `docker-compose.yml` | Live server set-up |
| `docs/` | API, database design, ER diagrams, deployment, white-label and go-live guides |

## Scaling path

| Stage | Members | Change |
| --- | --- | --- |
| Pilot | Up to about 2,000 | As shipped: one small VPS, SQLite |
| Several cities | 2,000–20,000 | Move to PostgreSQL (managed), keep the same code; add a second app server behind Caddy |
| State-wide | 20,000+ | Background job queue for SMS and reports, object storage for photos, read replica for reports |
