-- White-label business networking platform: database schema.
-- Written in portable SQL (SQLite for pilots; the same tables work on PostgreSQL).
-- Money is stored in whole rupees (INTEGER) to avoid rounding errors.

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL              -- JSON-encoded value
);

CREATE TABLE IF NOT EXISTS cities (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    state           TEXT,
    tier            TEXT DEFAULT 'Tier 2' CHECK (tier IN ('Metro','Tier 1','Tier 2','Tier 3')),
    partner_user_id INTEGER REFERENCES users(id),
    franchise_fee   INTEGER DEFAULT 0 CHECK (franchise_fee >= 0),
    active          INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS chapters (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    city_id       INTEGER NOT NULL REFERENCES cities(id),
    meeting_day   TEXT DEFAULT 'Wednesday'
                  CHECK (meeting_day IN ('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday')),
    meeting_time  TEXT DEFAULT '07:30' CHECK (meeting_time GLOB '[0-2][0-9]:[0-5][0-9]'),
    venue         TEXT,
    status        TEXT NOT NULL DEFAULT 'forming' CHECK (status IN ('forming','active','closed')),
    chapter_type  TEXT NOT NULL DEFAULT 'mixed' CHECK (chapter_type IN ('mixed','women','campus')),
    about         TEXT,                                 -- shown on the chapter page
    category_exclusive INTEGER NOT NULL DEFAULT 1 CHECK (category_exclusive IN (0,1)),  -- 1 = one member per category
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS categories (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    code            TEXT UNIQUE,
    name            TEXT NOT NULL UNIQUE,
    industry_group  TEXT NOT NULL,
    priority        TEXT NOT NULL DEFAULT 'Optional' CHECK (priority IN ('Core','Recommended','Optional')),
    active          INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1))
);

CREATE TABLE IF NOT EXISTS users (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    phone              TEXT UNIQUE CHECK (phone IS NULL OR phone GLOB '+[0-9]*'),
    email              TEXT UNIQUE CHECK (email IS NULL OR email LIKE '%_@_%._%'),
    password_hash      TEXT,
    name               TEXT NOT NULL,
    role               TEXT NOT NULL DEFAULT 'member'
                       CHECK (role IN ('super_admin','partner','chapter_leader','member')),
    leader_title       TEXT,                       -- e.g. President, Vice President
    business_name      TEXT,
    category_id        INTEGER REFERENCES categories(id),
    chapter_id         INTEGER REFERENCES chapters(id),
    city_id            INTEGER REFERENCES cities(id),
    about              TEXT,
    ideal_referral     TEXT,
    website            TEXT,
    photo_url          TEXT,
    status             TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','inactive')),
    public_listing     INTEGER NOT NULL DEFAULT 1 CHECK (public_listing IN (0,1)),     -- shown in the public business directory
    programme          TEXT NOT NULL DEFAULT 'business' CHECK (programme IN ('business','udyamini','yuva')),
    programme_joined   TEXT,                           -- date the member entered Udyamini / Yuva
    mentor_id          INTEGER REFERENCES users(id) CHECK (mentor_id IS NULL OR mentor_id <> id),
    sponsor_id         INTEGER REFERENCES sponsors(id),
    inducted_by        INTEGER REFERENCES users(id) CHECK (inducted_by IS NULL OR inducted_by <> id),  -- member who brought them in
    inducted_on        TEXT CHECK (inducted_on IS NULL OR date(inducted_on) IS NOT NULL),
    inductions_before  INTEGER NOT NULL DEFAULT 0 CHECK (inductions_before >= 0),  -- inducted before the platform was used
    membership_expires TEXT CHECK (membership_expires IS NULL OR date(membership_expires) IS NOT NULL),
    token_version      INTEGER NOT NULL DEFAULT 1,
    created_at         TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Category exclusivity (one active member per category) is a per-chapter choice (chapters.category_exclusive),
-- so it is checked by the application (netapp/seats.py), not by a unique index.
CREATE INDEX IF NOT EXISTS ix_users_chapter_category ON users(chapter_id, category_id);

CREATE TABLE IF NOT EXISTS otp_codes (
    phone       TEXT PRIMARY KEY,
    code_hash   TEXT NOT NULL,
    expires_at  TEXT NOT NULL,
    attempts    INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0)
);

CREATE TABLE IF NOT EXISTS visitors (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL,
    phone          TEXT NOT NULL,
    business_name  TEXT,
    category_text  TEXT,
    chapter_id     INTEGER REFERENCES chapters(id),
    visit_date     TEXT CHECK (visit_date IS NULL OR date(visit_date) IS NOT NULL),
    invited_by     INTEGER REFERENCES users(id),
    status         TEXT NOT NULL DEFAULT 'booked'
                   CHECK (status IN ('booked','attended','applied','no_show','not_interested')),
    created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS applications (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    phone           TEXT NOT NULL,
    email           TEXT,
    business_name   TEXT NOT NULL,
    category_id     INTEGER REFERENCES categories(id),
    chapter_id      INTEGER REFERENCES chapters(id),
    about           TEXT,
    reference_name  TEXT,
    programme       TEXT NOT NULL DEFAULT 'business' CHECK (programme IN ('business','udyamini','yuva')),
    status          TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
    notes           TEXT,
    reviewed_by     INTEGER REFERENCES users(id),
    user_id         INTEGER REFERENCES users(id),
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS meetings (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    chapter_id    INTEGER NOT NULL REFERENCES chapters(id),
    meeting_date  TEXT NOT NULL CHECK (date(meeting_date) IS NOT NULL),
    start_time    TEXT NOT NULL DEFAULT '07:30' CHECK (start_time GLOB '[0-2][0-9]:[0-5][0-9]'),
    checkin_code  TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled','closed','cancelled')),
    notes         TEXT,
    UNIQUE (chapter_id, meeting_date)
);

CREATE TABLE IF NOT EXISTS attendance (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id     INTEGER NOT NULL REFERENCES meetings(id),
    user_id        INTEGER NOT NULL REFERENCES users(id),
    status         TEXT NOT NULL CHECK (status IN ('present','late','absent','substitute','medical')),
    checked_in_at  TEXT,
    UNIQUE (meeting_id, user_id)
);

CREATE TABLE IF NOT EXISTS referrals (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    from_user      INTEGER NOT NULL REFERENCES users(id),
    to_user        INTEGER NOT NULL REFERENCES users(id),
    contact_name   TEXT NOT NULL,
    contact_phone  TEXT,
    details        TEXT,
    temperature    TEXT NOT NULL DEFAULT 'warm' CHECK (temperature IN ('hot','warm','cold')),
    status         TEXT NOT NULL DEFAULT 'given'
                   CHECK (status IN ('given','contacted','in_progress','closed','lost')),
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at     TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (from_user <> to_user)
);

-- "Thank you for closed business": reported by the member who received the business.
CREATE TABLE IF NOT EXISTS tyfcb (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          INTEGER NOT NULL REFERENCES users(id),   -- received the business
    thanked_user_id  INTEGER REFERENCES users(id),            -- member who referred it
    referral_id      INTEGER REFERENCES referrals(id),
    amount           INTEGER NOT NULL CHECK (amount > 0),
    notes            TEXT,
    created_at       TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS one_to_ones (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_a      INTEGER NOT NULL REFERENCES users(id),
    user_b      INTEGER NOT NULL REFERENCES users(id),
    met_on      TEXT NOT NULL CHECK (date(met_on) IS NOT NULL),
    notes       TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (user_a <> user_b)
);

CREATE TABLE IF NOT EXISTS payments (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id            INTEGER REFERENCES users(id),
    payer_name         TEXT,
    purpose            TEXT NOT NULL
                       CHECK (purpose IN ('joining','annual','renewal','event','sponsor','franchise','other')),
    amount             INTEGER NOT NULL CHECK (amount > 0),
    mode               TEXT NOT NULL DEFAULT 'upi' CHECK (mode IN ('upi','razorpay','bank','cash','other')),
    reference          TEXT,
    status             TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','paid','failed')),
    city_id            INTEGER REFERENCES cities(id),
    chapter_id         INTEGER REFERENCES chapters(id),
    gateway_order_id   TEXT UNIQUE,
    recorded_by        INTEGER REFERENCES users(id),
    created_at         TEXT NOT NULL DEFAULT (datetime('now')),
    paid_at            TEXT
);

-- Every paid payment is split into ledger rows: HQ, city partner, chapter fund.
CREATE TABLE IF NOT EXISTS ledger (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    payment_id  INTEGER NOT NULL REFERENCES payments(id),
    party       TEXT NOT NULL CHECK (party IN ('hq','partner','chapter_fund')),
    city_id     INTEGER REFERENCES cities(id),
    chapter_id  INTEGER REFERENCES chapters(id),
    amount      INTEGER NOT NULL,
    period      TEXT NOT NULL CHECK (period GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]'),   -- YYYY-MM
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS payouts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    city_id     INTEGER NOT NULL REFERENCES cities(id),
    period      TEXT NOT NULL CHECK (period GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]'),
    amount      INTEGER NOT NULL CHECK (amount > 0),
    reference   TEXT,
    paid_at     TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (city_id, period)
);

-- Customer enquiries from the public business directory, sent to one member.
CREATE TABLE IF NOT EXISTS enquiries (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id   INTEGER NOT NULL REFERENCES users(id),
    name        TEXT NOT NULL,
    phone       TEXT NOT NULL,
    message     TEXT,
    status      TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new','contacted','won','lost')),
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS ix_enquiries_member ON enquiries(member_id, status);

CREATE TABLE IF NOT EXISTS notifications (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    title       TEXT NOT NULL,
    body        TEXT,
    is_read     INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0,1)),
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER,
    action      TEXT NOT NULL,
    entity      TEXT,
    entity_id   INTEGER,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS ix_users_chapter ON users(chapter_id);
CREATE INDEX IF NOT EXISTS ix_referrals_to ON referrals(to_user);
CREATE INDEX IF NOT EXISTS ix_referrals_from ON referrals(from_user);
CREATE INDEX IF NOT EXISTS ix_ledger_period ON ledger(period, party);

-- ---------------------------------------------------------------- Udyamini (women) and Yuva (youth)
-- Who pays for programme seats: the network's own launch offer, a CSR company (through the NGO), the NGO itself...
CREATE TABLE IF NOT EXISTS sponsors (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    kind          TEXT NOT NULL DEFAULT 'csr' CHECK (kind IN ('launch_offer','csr','ngo','other')),
    contact_name  TEXT,
    phone         TEXT,
    email         TEXT,
    notes         TEXT,
    active        INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Baseline (at joining), midline and endline (month 6) answers: the before/after numbers for impact reports.
CREATE TABLE IF NOT EXISTS programme_surveys (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id           INTEGER NOT NULL REFERENCES users(id),
    stage             TEXT NOT NULL CHECK (stage IN ('baseline','midline','endline')),
    survey_date       TEXT NOT NULL CHECK (date(survey_date) IS NOT NULL),
    monthly_sales     INTEGER CHECK (monthly_sales >= 0),     -- rupees
    monthly_income    INTEGER CHECK (monthly_income >= 0),    -- rupees, own earnings
    employees         INTEGER CHECK (employees >= 0),
    has_bank_account  INTEGER CHECK (has_bank_account IN (0,1)),            -- 1/0: business or own bank account
    has_udyam         INTEGER CHECK (has_udyam IN (0,1)),            -- Udyam registration
    uses_upi          INTEGER CHECK (uses_upi IN (0,1)),
    has_gst           INTEGER CHECK (has_gst IN (0,1)),
    online_presence   INTEGER CHECK (online_presence IN (0,1)),            -- WhatsApp Business catalogue, Google listing, website
    status_text       TEXT,               -- youth: student / unemployed / employed / running a business
    confidence        INTEGER CHECK (confidence BETWEEN 1 AND 5),
    notes             TEXT,
    recorded_by       INTEGER REFERENCES users(id),
    created_at        TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (user_id, stage)
);

-- Results CSR companies ask about: loans, jobs, businesses started, hires, internships...
CREATE TABLE IF NOT EXISTS programme_outcomes (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL REFERENCES users(id),
    kind          TEXT NOT NULL CHECK (kind IN ('loan','job','business_started','hire','internship','training','order','other')),
    outcome_date  TEXT NOT NULL CHECK (date(outcome_date) IS NOT NULL),
    amount        INTEGER CHECK (amount >= 0),   -- rupees (loan amount, order value, monthly salary)
    quantity      INTEGER NOT NULL DEFAULT 1 CHECK (quantity >= 1),
    details       TEXT,
    verified      INTEGER NOT NULL DEFAULT 0 CHECK (verified IN (0,1)),   -- 1 = checked by staff (bank letter, offer letter...)
    recorded_by   INTEGER REFERENCES users(id),
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS ix_outcomes_user ON programme_outcomes(user_id);
