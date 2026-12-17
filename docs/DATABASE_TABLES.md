# Database tables (physical structure)

Generated from `backend/schema.sql` by `backend/tools/db_docs.py`. Do not edit by hand: change the schema, then run the tool again.

Engine: SQLite 3 in WAL mode for pilots (one file, `DATA_DIR/network.db`); the same SQL runs on PostgreSQL. Money is whole rupees (INTEGER). Dates are ISO text: `YYYY-MM-DD`, times `HH:MM`, timestamps `YYYY-MM-DD HH:MM:SS` (UTC). Booleans are INTEGER 0/1.

## Organisation

### `settings`

White-label settings (brand, fees, splits, payment keys) as key/value pairs with JSON values.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| key | TEXT | no |  | PK |  |
| value | TEXT | no |  |  |  |

### `cities`

A city run by one city partner; owns chapters and receives the partner share of payments.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| name | TEXT | no |  |  |  |
| state | TEXT | yes |  |  |  |
| tier | TEXT | yes | 'Tier 2' |  | tier IN ('Metro','Tier 1','Tier 2','Tier 3') |
| partner_user_id | INTEGER | yes |  | FK → users.id |  |
| franchise_fee | INTEGER | yes | 0 |  | franchise_fee >= 0 |
| active | INTEGER | no | 1 |  | active IN (0,1) |
| created_at | TEXT | no | datetime('now') |  |  |

### `chapters`

A weekly meeting group in a city: mixed, women-only or campus.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| name | TEXT | no |  |  |  |
| city_id | INTEGER | no |  | FK → cities.id |  |
| meeting_day | TEXT | yes | 'Wednesday' |  | meeting_day IN ('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday') |
| meeting_time | TEXT | yes | '07:30' |  | meeting_time GLOB '[0-2][0-9]:[0-5][0-9]' |
| venue | TEXT | yes |  |  |  |
| status | TEXT | no | 'forming' |  | status IN ('forming','active','closed') |
| chapter_type | TEXT | no | 'mixed' |  | chapter_type IN ('mixed','women','campus') |
| about | TEXT | yes |  |  |  |
| category_exclusive | INTEGER | no | 1 |  | category_exclusive IN (0,1) |
| created_at | TEXT | no | datetime('now') |  |  |

### `categories`

Business categories; a chapter may allow one active member per category (chapters.category_exclusive).

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| code | TEXT | yes |  |  | unique |
| name | TEXT | no |  |  | unique |
| industry_group | TEXT | no |  |  |  |
| priority | TEXT | no | 'Optional' |  | priority IN ('Core','Recommended','Optional') |
| active | INTEGER | no | 1 |  | active IN (0,1) |

### `users`

Everyone who logs in: HQ admins, city partners, chapter leaders and members (business, Udyamini, Yuva).

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| phone | TEXT | yes |  |  | unique; phone IS NULL OR phone GLOB '+[0-9]*' |
| email | TEXT | yes |  |  | unique; email IS NULL OR email LIKE '%_@_%._%' |
| password_hash | TEXT | yes |  |  |  |
| name | TEXT | no |  |  |  |
| role | TEXT | no | 'member' |  | role IN ('super_admin','partner','chapter_leader','member') |
| leader_title | TEXT | yes |  |  |  |
| business_name | TEXT | yes |  |  |  |
| category_id | INTEGER | yes |  | FK → categories.id |  |
| chapter_id | INTEGER | yes |  | FK → chapters.id |  |
| city_id | INTEGER | yes |  | FK → cities.id |  |
| about | TEXT | yes |  |  |  |
| ideal_referral | TEXT | yes |  |  |  |
| website | TEXT | yes |  |  |  |
| photo_url | TEXT | yes |  |  |  |
| status | TEXT | no | 'active' |  | status IN ('active','inactive') |
| public_listing | INTEGER | no | 1 |  | public_listing IN (0,1) |
| programme | TEXT | no | 'business' |  | programme IN ('business','udyamini','yuva') |
| programme_joined | TEXT | yes |  |  |  |
| mentor_id | INTEGER | yes |  | FK → users.id | mentor_id IS NULL OR mentor_id <> id |
| sponsor_id | INTEGER | yes |  | FK → sponsors.id |  |
| inducted_by | INTEGER | yes |  | FK → users.id | inducted_by IS NULL OR inducted_by <> id |
| inducted_on | TEXT | yes |  |  | inducted_on IS NULL OR date(inducted_on) IS NOT NULL |
| inductions_before | INTEGER | no | 0 |  | inductions_before >= 0 |
| membership_expires | TEXT | yes |  |  | membership_expires IS NULL OR date(membership_expires) IS NOT NULL |
| token_version | INTEGER | no | 1 |  |  |
| created_at | TEXT | no | datetime('now') |  |  |

- Index `ix_users_chapter` on (chapter_id)
- Index `ix_users_chapter_category` on (chapter_id, category_id)

## Joining

### `visitors`

Guests booked to visit a chapter meeting.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| name | TEXT | no |  |  |  |
| phone | TEXT | no |  |  |  |
| business_name | TEXT | yes |  |  |  |
| category_text | TEXT | yes |  |  |  |
| chapter_id | INTEGER | yes |  | FK → chapters.id |  |
| visit_date | TEXT | yes |  |  | visit_date IS NULL OR date(visit_date) IS NOT NULL |
| invited_by | INTEGER | yes |  | FK → users.id |  |
| status | TEXT | no | 'booked' |  | status IN ('booked','attended','applied','no_show','not_interested') |
| created_at | TEXT | no | datetime('now') |  |  |

### `applications`

Membership applications from the website, approved or rejected by admins.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| name | TEXT | no |  |  |  |
| phone | TEXT | no |  |  |  |
| email | TEXT | yes |  |  |  |
| business_name | TEXT | no |  |  |  |
| category_id | INTEGER | yes |  | FK → categories.id |  |
| chapter_id | INTEGER | yes |  | FK → chapters.id |  |
| about | TEXT | yes |  |  |  |
| reference_name | TEXT | yes |  |  |  |
| programme | TEXT | no | 'business' |  | programme IN ('business','udyamini','yuva') |
| status | TEXT | no | 'pending' |  | status IN ('pending','approved','rejected') |
| notes | TEXT | yes |  |  |  |
| reviewed_by | INTEGER | yes |  | FK → users.id |  |
| user_id | INTEGER | yes |  | FK → users.id |  |
| created_at | TEXT | no | datetime('now') |  |  |

### `otp_codes`

Hashed one-time login codes sent by SMS, with expiry and attempt count.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| phone | TEXT | no |  | PK |  |
| code_hash | TEXT | no |  |  |  |
| expires_at | TEXT | no |  |  |  |
| attempts | INTEGER | no | 0 |  | attempts >= 0 |

## Meetings

### `meetings`

One chapter meeting on one date, with its QR check-in code.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| chapter_id | INTEGER | no |  | FK → chapters.id |  |
| meeting_date | TEXT | no |  |  | date(meeting_date) IS NOT NULL |
| start_time | TEXT | no | '07:30' |  | start_time GLOB '[0-2][0-9]:[0-5][0-9]' |
| checkin_code | TEXT | no |  |  |  |
| status | TEXT | no | 'scheduled' |  | status IN ('scheduled','closed','cancelled') |
| notes | TEXT | yes |  |  |  |

- Table rule: `UNIQUE (chapter_id, meeting_date)`

### `attendance`

One member's status at one meeting.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| meeting_id | INTEGER | no |  | FK → meetings.id |  |
| user_id | INTEGER | no |  | FK → users.id |  |
| status | TEXT | no |  |  | status IN ('present','late','absent','substitute','medical') |
| checked_in_at | TEXT | yes |  |  |  |

- Table rule: `UNIQUE (meeting_id, user_id)`

## Business activity

### `referrals`

A business lead passed from one member to another.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| from_user | INTEGER | no |  | FK → users.id |  |
| to_user | INTEGER | no |  | FK → users.id |  |
| contact_name | TEXT | no |  |  |  |
| contact_phone | TEXT | yes |  |  |  |
| details | TEXT | yes |  |  |  |
| temperature | TEXT | no | 'warm' |  | temperature IN ('hot','warm','cold') |
| status | TEXT | no | 'given' |  | status IN ('given','contacted','in_progress','closed','lost') |
| created_at | TEXT | no | datetime('now') |  |  |
| updated_at | TEXT | no | datetime('now') |  |  |

- Table rule: `CHECK (from_user <> to_user)`
- Index `ix_referrals_from` on (from_user)
- Index `ix_referrals_to` on (to_user)

### `tyfcb`

Thank-you for closed business: the rupee value a member received from a referral.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| user_id | INTEGER | no |  | FK → users.id |  |
| thanked_user_id | INTEGER | yes |  | FK → users.id |  |
| referral_id | INTEGER | yes |  | FK → referrals.id |  |
| amount | INTEGER | no |  |  | amount > 0 |
| notes | TEXT | yes |  |  |  |
| created_at | TEXT | no | datetime('now') |  |  |

### `one_to_ones`

A one-to-one meeting between two members.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| user_a | INTEGER | no |  | FK → users.id |  |
| user_b | INTEGER | no |  | FK → users.id |  |
| met_on | TEXT | no |  |  | date(met_on) IS NOT NULL |
| notes | TEXT | yes |  |  |  |
| created_at | TEXT | no | datetime('now') |  |  |

- Table rule: `CHECK (user_a <> user_b)`

### `enquiries`

Customer enquiries from the public business directory, sent to one member.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| member_id | INTEGER | no |  | FK → users.id |  |
| name | TEXT | no |  |  |  |
| phone | TEXT | no |  |  |  |
| message | TEXT | yes |  |  |  |
| status | TEXT | no | 'new' |  | status IN ('new','contacted','won','lost') |
| created_at | TEXT | no | datetime('now') |  |  |
| updated_at | TEXT | no | datetime('now') |  |  |

- Index `ix_enquiries_member` on (member_id, status)

## Money

### `payments`

Money received: joining, annual, renewal, event, sponsor or franchise fees.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| user_id | INTEGER | yes |  | FK → users.id |  |
| payer_name | TEXT | yes |  |  |  |
| purpose | TEXT | no |  |  | purpose IN ('joining','annual','renewal','event','sponsor','franchise','other') |
| amount | INTEGER | no |  |  | amount > 0 |
| mode | TEXT | no | 'upi' |  | mode IN ('upi','razorpay','bank','cash','other') |
| reference | TEXT | yes |  |  |  |
| status | TEXT | no | 'pending' |  | status IN ('pending','paid','failed') |
| city_id | INTEGER | yes |  | FK → cities.id |  |
| chapter_id | INTEGER | yes |  | FK → chapters.id |  |
| gateway_order_id | TEXT | yes |  |  | unique |
| recorded_by | INTEGER | yes |  | FK → users.id |  |
| created_at | TEXT | no | datetime('now') |  |  |
| paid_at | TEXT | yes |  |  |  |

### `ledger`

Each paid payment split into HQ, city partner and chapter fund rows, by month.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| payment_id | INTEGER | no |  | FK → payments.id |  |
| party | TEXT | no |  |  | party IN ('hq','partner','chapter_fund') |
| city_id | INTEGER | yes |  | FK → cities.id |  |
| chapter_id | INTEGER | yes |  | FK → chapters.id |  |
| amount | INTEGER | no |  |  |  |
| period | TEXT | no |  |  | period GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]' |
| created_at | TEXT | no | datetime('now') |  |  |

- Index `ix_ledger_period` on (period, party)

### `payouts`

Money paid out to a city partner for one month.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| city_id | INTEGER | no |  | FK → cities.id |  |
| period | TEXT | no |  |  | period GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]' |
| amount | INTEGER | no |  |  | amount > 0 |
| reference | TEXT | yes |  |  |  |
| paid_at | TEXT | no | datetime('now') |  |  |

- Table rule: `UNIQUE (city_id, period)`

## Women & youth programmes

### `sponsors`

Who pays for Udyamini/Yuva seats: the launch offer, a CSR company (through the NGO), an NGO.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| name | TEXT | no |  |  |  |
| kind | TEXT | no | 'csr' |  | kind IN ('launch_offer','csr','ngo','other') |
| contact_name | TEXT | yes |  |  |  |
| phone | TEXT | yes |  |  |  |
| email | TEXT | yes |  |  |  |
| notes | TEXT | yes |  |  |  |
| active | INTEGER | no | 1 |  | active IN (0,1) |
| created_at | TEXT | no | datetime('now') |  |  |

### `programme_surveys`

Baseline, midline and endline answers for each Udyamini/Yuva participant.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| user_id | INTEGER | no |  | FK → users.id |  |
| stage | TEXT | no |  |  | stage IN ('baseline','midline','endline') |
| survey_date | TEXT | no |  |  | date(survey_date) IS NOT NULL |
| monthly_sales | INTEGER | yes |  |  | monthly_sales >= 0 |
| monthly_income | INTEGER | yes |  |  | monthly_income >= 0 |
| employees | INTEGER | yes |  |  | employees >= 0 |
| has_bank_account | INTEGER | yes |  |  | has_bank_account IN (0,1) |
| has_udyam | INTEGER | yes |  |  | has_udyam IN (0,1) |
| uses_upi | INTEGER | yes |  |  | uses_upi IN (0,1) |
| has_gst | INTEGER | yes |  |  | has_gst IN (0,1) |
| online_presence | INTEGER | yes |  |  | online_presence IN (0,1) |
| status_text | TEXT | yes |  |  |  |
| confidence | INTEGER | yes |  |  | confidence BETWEEN 1 AND 5 |
| notes | TEXT | yes |  |  |  |
| recorded_by | INTEGER | yes |  | FK → users.id |  |
| created_at | TEXT | no | datetime('now') |  |  |

- Table rule: `UNIQUE (user_id, stage)`

### `programme_outcomes`

Verified results: loans, jobs, businesses started, hires, internships, orders.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| user_id | INTEGER | no |  | FK → users.id |  |
| kind | TEXT | no |  |  | kind IN ('loan','job','business_started','hire','internship','training','order','other') |
| outcome_date | TEXT | no |  |  | date(outcome_date) IS NOT NULL |
| amount | INTEGER | yes |  |  | amount >= 0 |
| quantity | INTEGER | no | 1 |  | quantity >= 1 |
| details | TEXT | yes |  |  |  |
| verified | INTEGER | no | 0 |  | verified IN (0,1) |
| recorded_by | INTEGER | yes |  | FK → users.id |  |
| created_at | TEXT | no | datetime('now') |  |  |

- Index `ix_outcomes_user` on (user_id)

## System

### `notifications`

In-app messages to one user.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| user_id | INTEGER | no |  | FK → users.id |  |
| title | TEXT | no |  |  |  |
| body | TEXT | yes |  |  |  |
| is_read | INTEGER | no | 0 |  | is_read IN (0,1) |
| created_at | TEXT | no | datetime('now') |  |  |

### `audit_log`

Who did what, for accountability.

| Column | Type | Null | Default | Key | Rule |
| --- | --- | --- | --- | --- | --- |
| id | INTEGER | no |  | PK |  |
| user_id | INTEGER | yes |  |  |  |
| action | TEXT | no |  |  |  |
| entity | TEXT | yes |  |  |  |
| entity_id | INTEGER | yes |  |  |  |
| created_at | TEXT | no | datetime('now') |  |  |
