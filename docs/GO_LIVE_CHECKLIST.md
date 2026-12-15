# Go-live checklist (4 weeks, 2 developers)

The software is complete and tested. This month is for accounts, approvals, setup and a pilot. Approvals take time, so start week 1's applications on day 1.

## Week 1: accounts and approvals (start these first)

| Task | Who | Notes |
|---|---|---|
| Buy the domain (e.g. `yourbrand.in`) | Founder | |
| Cloud server, Mumbai region, 2 vCPU / 2 GB, Ubuntu | Dev 1 | About ₹1,500–2,500 a month |
| MSG91 account + DLT registration + OTP template | Founder | DLT approval takes several days. It is needed to send SMS login codes in India |
| Razorpay account (KYC with company PAN, GST, bank) | Founder | Optional at launch: UPI with a reference number works without it |
| Google Play developer account (one-time US$25) | Founder | Use the company's details (D-U-N-S number for an organisation account) |
| Apple developer account (US$99 a year) | Founder | Optional for month 1: Android plus the web app covers most members |
| GitHub account (private repository) | Dev 1 | Builds the Android app automatically |
| Privacy policy and terms pages (DPDP Act) | Founder | Put the links in Admin → Settings |

## Week 2: put it live

1. Upload this folder to a private GitHub repository.
2. On the server, install Docker, point the domain's DNS at the server, then:
   ```bash
   cp deploy/.env.example deploy/.env      # fill in DOMAIN, SECRET_KEY (openssl rand -hex 32), MSG91, Razorpay
   docker compose up -d --build
   docker compose exec api flask --app wsgi create-admin --name "HQ" --email you@yourbrand.in --password "..."
   ```
3. Open `https://yourdomain/admin` and set up Settings (brand name, logo, colours, fees, UPI ID, revenue split). Then add the city, chapter(s) and meetings.
4. Check the whole journey on the live server: `python backend/tools/smoke_test.py --url https://yourdomain`. This needs `OTP_DEV_MODE=1` and demo data, so run it on a test copy, not the real database.
5. Razorpay: add the webhook `https://yourdomain/api/webhooks/razorpay` with the same secret as `RAZORPAY_WEBHOOK_SECRET`.
6. Set up a daily database backup (see `docs/DEPLOY.md`).

## Week 3: mobile app and pilot

1. GitHub → Actions → **Build platform and app** → Run workflow. Enter your domain, app name and package ID (for example `com.yourbrand.network`).
2. Download `android-app` from the finished run:
   - The `.apk` installs directly on phones. Share it with the pilot members.
   - The `.aab` is for the Play Store. Set up Play App Signing, then upload it to an internal test track. Store review can take a few days.
3. Until the store listing is approved, members use the web app at `https://yourdomain/app`. It can be added to the home screen.
4. Run 1–2 pilot meetings with real members: QR check-in, referrals, business closed, payment.

## Week 4: launch

- Fix anything the pilot found. Then publish the Play Store listing.
- Import the founding members: Admin → Members, or approve their website applications.
- Train the chapter leaders: admin panel, meetings, attendance, reports (about 1 hour).
- Weekly routine from now on:
  - Monday: check the traffic-signal report.
  - Meeting day: show the QR code and close the meeting.
  - Month end: Finance → payouts.

## Before you switch it on

- [ ] `OTP_DEV_MODE=0` and a real `SECRET_KEY` in `deploy/.env`
- [ ] No demo data on the live database (never run `seed-demo` there)
- [ ] HTTPS works (the padlock shows in the browser)
- [ ] SMS login works with a real phone
- [ ] A test payment of ₹1 goes through and shows in Finance
- [ ] Backup runs and you have restored it once to check
