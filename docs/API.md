# API reference

All responses are JSON. Errors look like `{"error": "message"}` with a 4xx status.
Member and admin endpoints need `Authorization: Bearer <token>` from the login endpoints.

Admin endpoints are scoped: HQ sees all, a city partner sees their city, a chapter leader sees their chapter.


## Public

| Method | Path | What it does |
|---|---|---|
| GET | `/api/config` | Branding and fees. The mobile app and web pages theme themselves from this. |
| GET | `/api/health` | Health |
| POST | `/api/public/applications` | Apply |
| GET | `/api/public/categories` | All categories; with ?chapter_id= each one says whether its seat is taken. |
| GET | `/api/public/chapters` | Public chapters |
| GET | `/api/public/cities` | Public cities |
| POST | `/api/public/visitors` | Book visit |
| POST | `/api/webhooks/razorpay` | Razorpay webhook |

## Auth

| Method | Path | What it does |
|---|---|---|
| POST | `/api/auth/login` | Admin login: `login` (email or mobile number) + `password` |
| POST | `/api/auth/password-login` | Member app login: `phone` + the `password` given by the chapter admin |
| POST | `/api/auth/change-password` | `current_password` (if one is set) + `new_password`; returns a fresh token, other devices are logged out |
| POST | `/api/auth/logout-all` | Invalidate every token for this user (e.g. lost phone). |
| POST | `/api/auth/otp/request` | Otp request |
| POST | `/api/auth/otp/verify` | Otp verify |

## Member

| Method | Path | What it does |
|---|---|---|
| GET | `/api/me` | Me |
| PATCH | `/api/me` | Update me |
| GET | `/api/me/dashboard` | Dashboard |
| GET | `/api/chapter` | My chapter: about, schedule, leaders, members by category, upcoming meetings, attendance |
| GET | `/api/meetings` | My meetings |
| POST | `/api/meetings/checkin` | Checkin |
| GET | `/api/members` | Directory |
| GET | `/api/members/<int:uid>` | Member detail |
| GET | `/api/notifications` | Notifications |
| POST | `/api/notifications/read-all` | Read all |
| POST | `/api/one-to-ones` | Log one to one |
| GET | `/api/one-to-ones` | List one to ones |
| GET | `/api/payments/mine` | My payments |
| POST | `/api/payments/order` | Create order |
| POST | `/api/payments/upi` | Member reports a UPI payment; an admin confirms it after checking the bank. |
| POST | `/api/payments/verify` | Verify payment |
| POST | `/api/referrals` | Give referral |
| GET | `/api/referrals` | List referrals |
| PATCH | `/api/referrals/<int:rid>` | Update referral |
| POST | `/api/tyfcb` | Log tyfcb |
| GET | `/api/tyfcb` | List tyfcb |

## Admin

| Method | Path | What it does |
|---|---|---|
| GET | `/api/admin/applications` | List applications |
| POST | `/api/admin/applications/<int:aid>/approve` | Approve application |
| POST | `/api/admin/applications/<int:aid>/reject` | Reject application |
| GET | `/api/admin/categories` | List categories |
| POST | `/api/admin/categories` | Create category |
| PATCH | `/api/admin/categories/<int:cid>` | Update category |
| GET | `/api/admin/chapters` | List chapters |
| POST | `/api/admin/chapters` | Create chapter |
| PATCH | `/api/admin/chapters/<int:cid>` | Update chapter |
| GET | `/api/admin/chapters/<int:cid>/report` | Chapter report |
| GET | `/api/admin/chapters/<int:cid>/seats` | Category seats: which are filled and by whom. |
| GET | `/api/admin/chapters/<int:cid>/details` | Chapter page: about, leaders, members (with login status), meetings, attendance, KPIs |
| GET | `/api/admin/chapters/<int:cid>/attendance` | Attendance register (`from`, `to`; `format=csv` to download) |
| POST | `/api/admin/chapters/<int:cid>/credentials` | Give app logins to every member without one (`reset_all` to reset members' passwords too) |
| POST | `/api/admin/chapters/<int:cid>/import` | Import a roster: `csv` text, `dry_run` (default true) to preview |
| GET | `/api/admin/cities` | List cities |
| POST | `/api/admin/cities` | Create city |
| PATCH | `/api/admin/cities/<int:cid>` | Update city |
| GET | `/api/admin/dashboard` | Dashboard |
| GET | `/api/admin/export/<name>.csv` | Export csv |
| GET | `/api/admin/finance` | Finance |
| GET | `/api/admin/meetings` | List meetings |
| POST | `/api/admin/meetings` | Create meeting |
| GET | `/api/admin/meetings/<int:mid>` | Meeting detail |
| PATCH | `/api/admin/meetings/<int:mid>` | Change start time, notes or status (scheduled / closed / cancelled) |
| POST | `/api/admin/meetings/<int:mid>/attendance` | Set one member's attendance (`status: null` clears it) |
| POST | `/api/admin/meetings/<int:mid>/attendance/bulk` | Mark `user_ids`, or everyone not yet marked, with one `status` |
| POST | `/api/admin/meetings/<int:mid>/close` | Close meeting |
| POST | `/api/admin/meetings/<int:mid>/new-code` | New code |
| POST | `/api/admin/meetings/generate` | Create the next N weekly meetings on the chapter's meeting day. |
| GET | `/api/admin/members` | List members |
| POST | `/api/admin/members` | Create member |
| PATCH | `/api/admin/members/<int:uid>` | Update member |
| POST | `/api/admin/members/<int:uid>/admin-access` | Give a chapter leader an email + password for the admin panel. |
| POST | `/api/admin/members/<int:uid>/credentials` | Set or reset a member's app password (generated if not given); returned once with a share message |
| POST | `/api/admin/partners` | Create a city partner login and attach them to a city. |
| GET | `/api/admin/payments` | List payments |
| POST | `/api/admin/payments` | Record payment |
| POST | `/api/admin/payments/<int:pid>/confirm` | Confirm payment |
| POST | `/api/admin/payments/<int:pid>/reject` | Reject payment |
| POST | `/api/admin/payouts` | Record payout |
| GET | `/api/admin/referrals` | List referrals |
| GET | `/api/admin/settings` | Get all settings |
| PUT | `/api/admin/settings` | Put settings |
| POST | `/api/admin/upload` | Upload |
| GET | `/api/admin/visitors` | List visitors |
| PATCH | `/api/admin/visitors/<int:vid>` | Update visitor |

## Women & youth programmes

Admin (`/api/admin/programmes`, scoped by role; sponsor changes are HQ only)

| Method | Path | What it does |
|---|---|---|
| GET / POST | `/sponsors` | List or add sponsors (`kind`: launch_offer, csr, ngo, other) |
| PATCH | `/sponsors/<id>` | Edit a sponsor |
| POST | `/sponsors/<id>/assign` | Move seats to this sponsor: `user_ids`, or `from_sponsor_id` (+ optional `programme`) |
| GET | `/participants` | Filter by `programme`, `sponsor_id`, `chapter_id`, `status`; includes progress metrics |
| GET / PATCH | `/participants/<id>` | Detail with surveys and results; set `programme`, `mentor_id`, `sponsor_id`, `programme_joined` |
| PUT | `/participants/<id>/surveys/<stage>` | Baseline, midline or endline survey |
| POST | `/participants/<id>/outcomes` | Add a result (verified) |
| PATCH / DELETE | `/outcomes/<id>` | Verify, edit or remove a result |
| GET | `/impact` | Impact summary; `?format=csv` for Excel |

Member: `GET /api/me/programme` (programme, mentor, mentees, progress, results) and `POST /api/me/programme/outcomes` (self-reported result, checked by HQ).

Applications accept `programme` (`business`, `udyamini`, `yuva`); approval charges the programme fee and links the launch-offer sponsor.
