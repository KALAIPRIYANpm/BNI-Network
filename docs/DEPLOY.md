# Going live

## Server

A small cloud server is enough for the first few thousand members (for example 2 vCPU / 2 GB RAM in an Indian region such as Mumbai).

### Option A: Docker (simplest)

```bash
cd backend
docker build -t network-api .
docker run -d --name network -p 8000:8000 -v /srv/network-data:/data \
  -e SECRET_KEY="$(openssl rand -hex 32)" \
  -e MSG91_AUTH_KEY=... -e MSG91_OTP_TEMPLATE_ID=... \
  -e RAZORPAY_KEY_ID=... -e RAZORPAY_KEY_SECRET=... -e RAZORPAY_WEBHOOK_SECRET=... \
  network-api
docker exec -it network flask --app wsgi create-admin --name "HQ" --email hq@yourbrand.in --password "..."
```

### Option B: plain Linux

```bash
sudo apt install python3-venv nginx
cd /opt/network/backend && python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
cp .env.example .env   # fill in values, then load them in your systemd unit (EnvironmentFile=)
gunicorn -w 3 -b 127.0.0.1:8000 wsgi:app
```

Put **nginx** (or Caddy) in front for HTTPS (Let's Encrypt). With nginx, also set `client_max_body_size 3m;` for logo uploads.

## Required settings (environment variables)

| Variable | Why |
|---|---|
| `SECRET_KEY` | Signs login tokens. Long random value. Changing it logs everyone out. |
| `APP_ENV=production` | Refuses to start without a `SECRET_KEY` |
| `DATA_DIR` | Where the database (`network.db`) and uploaded logos live. Back this up. |
| `OTP_DEV_MODE=0` | Must be 0 in production (1 shows login codes in the API) |
| `MSG91_AUTH_KEY`, `MSG91_OTP_TEMPLATE_ID` | SMS login codes. Needs a DLT-approved OTP template in India. |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | In-app card/UPI payments (optional) |
| `RAZORPAY_WEBHOOK_SECRET` | Webhook to `https://yourdomain/api/webhooks/razorpay`, events `payment.captured` and `order.paid` |
| `APP_TIMEZONE` | Default `Asia/Kolkata`, used for meeting check-in times |

## Backups

The whole system is one SQLite file plus the uploads folder. Back up `DATA_DIR` daily, for example:

```bash
sqlite3 /srv/network-data/network.db ".backup '/backups/network-$(date +%F).db'"
```

Keep copies off the server (cloud storage). Test a restore once.

## When to move to PostgreSQL

SQLite (with WAL mode, already on) is fine for a pilot and early growth. Move to PostgreSQL when you run several app servers or pass roughly 50–100 chapters. The SQL is written to be portable; the main change is the connection code in `netapp/db.py` (`?` placeholders become `%s` with psycopg) and `datetime('now')` defaults becoming `now()`.

## Security notes

- Members log in by OTP; admins by email + password (hashed). Tokens expire after 30 days. Deactivating a member signs them out everywhere.
- Every admin action is scoped by role on the server, not just hidden in the screen.
- Payments from Razorpay are only marked paid after the signature is verified.
- Keep the server patched, use HTTPS only, and limit who has HQ logins.
- Member phone numbers are personal data under the DPDP Act 2023: publish a privacy policy, collect consent on the application form (already shown), and delete data on request.

## App stores

- Android: Google Play developer account (one-time fee), `flutter build appbundle --release ...`
- iOS: Apple developer account (yearly fee), needs a Mac with Xcode, `flutter build ipa --release ...`
- Both stores need a privacy policy URL and a demo login for review. Create a reviewer member and, if needed, temporarily share a code with the reviewer.
