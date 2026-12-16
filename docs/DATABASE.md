# Database design

The platform keeps everything in one relational database: 22 tables and 37 foreign-key relationships.

| Document | What it shows |
| --- | --- |
| `er_logical.png` / `.svg` | Logical model: the main entities and how they relate |
| `er_diagram.png` / `.svg` | Physical ER diagram: every table, column, primary key and foreign key |
| `er_diagram.mmd` | The same physical diagram as Mermaid text (paste into any Mermaid viewer) |
| `DATABASE_TABLES.md` | Physical structure: every column with type, null, default, key and validation rule |

`er_diagram.*`, `er_diagram.mmd` and `DATABASE_TABLES.md` are generated from `backend/schema.sql` by
`python backend/tools/db_docs.py`, so they always match the code. Run it again after any schema change.

## 1. Logical model

Seven groups of entities:

| Group | Entities | What they record |
| --- | --- | --- |
| Organisation | City, Chapter, Category, User, Settings | Who runs what, and the white-label settings |
| Joining | Visitor, Application, OTP code | How people come in |
| Meetings | Meeting, Attendance | The weekly meeting and who came |
| Business activity | Referral, Thank-you for closed business (TYFCB), One-to-one, Customer enquiry | The business members pass to each other |
| Money | Payment, Ledger, Partner payout | Fees received, how they are split, what partners are paid |
| Women & youth | Sponsor, Programme survey, Programme outcome | Who funds a seat, before/after numbers, verified results |
| System | Notification, Audit log | Messages and accountability |

### Relationships (cardinality)

| From | To | Cardinality | Meaning |
| --- | --- | --- | --- |
| City | Chapter | 1 to many | A city has several chapters |
| User (partner) | City | 1 to many | A city partner can run one or more cities |
| Chapter | User | 1 to many | A member belongs to one chapter |
| Category | User | 1 to many; a chapter can allow **only one active member per category** (`chapters.category_exclusive`) | Category exclusivity |
| Chapter | Meeting | 1 to many | One meeting per chapter per date |
| Meeting + User | Attendance | 1 row per member per meeting | Present, late, substitute, medical or absent |
| User | Referral | 1 to many, as giver and as receiver | A member cannot refer to themselves |
| Referral | TYFCB | 1 to 0..many | A closed referral records the business value |
| User | One-to-one | many to many (two users per row) | Two different members |
| User | Customer enquiry | 1 to many | Enquiries from the public directory |
| Chapter | Visitor, Application | 1 to many | Guests and applicants for a chapter |
| Application | User | 1 to 0..1 | An approved application creates a member |
| User | Payment | 1 to many | Fees paid |
| Payment | Ledger | 1 to 3 | Each paid payment is split: HQ, city partner, chapter fund |
| City | Partner payout | 1 per month | One payout per city per month |
| Sponsor | User | 1 to many | Who pays for each Udyamini / Yuva seat |
| User (mentor) | User (mentee) | 1 to many | A member cannot mentor themselves |
| User | Programme survey | 1 to at most 3 | Baseline, midline, endline (one each) |
| User | Programme outcome | 1 to many | Loans, jobs, orders, businesses started... |

## 2. Business rules held by the database

These hold even if someone writes to the database without going through the app:

- **One seat per category (per chapter choice):** when `chapters.category_exclusive = 1`, the app allows one active member per category (`netapp/seats.py`); when 0, members may share a category.
- **Allowed values:** every status, role, programme, chapter type, payment purpose and mode, survey stage and outcome kind is limited to its list by a CHECK rule.
- **Money:** whole rupees; payments, payouts and TYFCB amounts above zero; sales, income and outcome amounts zero or more.
- **No self-links:** no referral to yourself, no one-to-one with yourself, no mentoring yourself.
- **Dates and times:** meeting, visit, survey, outcome and one-to-one dates must be real dates (`YYYY-MM-DD`); times are `HH:MM`; ledger and payout periods are `YYYY-MM`.
- **Yes/no fields** are 0 or 1; survey confidence is 1 to 5; outcome quantity at least 1.
- **Uniqueness:** one meeting per chapter per date, one attendance row per member per meeting, one survey per stage per participant, one payout per city per month, phone and email unique per user, unique payment gateway order id.
- **Referential integrity:** foreign keys are switched on for every connection (`PRAGMA foreign_keys = ON`).

## 3. Column validation (two layers)

1. **API layer** (`backend/netapp/validation.py`): every POST, PUT and PATCH body is checked field by field before any endpoint runs, and a bad field gets a clear 400 message such as "Email is not a valid email address".

   | Field type | Rule |
   | --- | --- |
   | Names and text | Length limits, e.g. name 120, business name 150, notes and about 2,000 characters |
   | Email | `name@domain.tld`, at most 254 characters |
   | Phone | 10 to 13 digits, no letters; stored as `+91...` |
   | Web address | No spaces, at most 300 characters, no `javascript:` or `data:` links |
   | Dates | Real calendar dates as `YYYY-MM-DD` (30 February is refused) |
   | Times | `HH:MM`, 24-hour |
   | Money and counts | Whole numbers in range: amounts 0 to ₹1 crore, quantity 1 or more, confidence 1 to 5 |

   Each endpoint also checks which fields are **required**, that linked records exist (chapter, category, member) and that the user is allowed to touch them (HQ, city partner or chapter leader scope).

2. **Database layer** (`backend/schema.sql`): the CHECK, UNIQUE, NOT NULL and FOREIGN KEY rules above. A rule broken here returns 400 ("The data is not valid") or 409 ("already exists"), never a crash.

Tests for both layers: `backend/tests/test_api.py` (37 tests), plus `backend/tools/smoke_test.py` (16 end-to-end checks).

## 4. Physical structure

| Item | Choice |
| --- | --- |
| Engine (pilot, up to a few thousand members) | SQLite 3, one file `DATA_DIR/network.db`, WAL mode, 5-second busy timeout |
| Engine (scale-up) | PostgreSQL: the schema is portable SQL; change `datetime('now')` to `now()` and `AUTOINCREMENT` to `GENERATED ALWAYS AS IDENTITY` |
| Keys | Integer surrogate primary keys; natural unique keys where they exist (phone, email, category code) |
| Money | INTEGER rupees, never floating point |
| Time | Stored in UTC; shown in India time (Asia/Kolkata) |
| Indexes | Members by chapter, referrals by giver and receiver, ledger by month, enquiries by member, outcomes by participant, plus the unique keys above |
| Upgrades | `netapp/db.py` adds new columns, the default sponsor and new categories to an existing database on start-up, without losing data |
| Backups | Daily copy with `sqlite3 network.db ".backup ..."` (see `DEPLOY.md`) |

New CHECK rules apply to databases created from this schema. A database created by an earlier version keeps working; the API layer applies the same field rules to it.
