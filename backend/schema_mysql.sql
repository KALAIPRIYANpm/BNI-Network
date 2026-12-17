-- White-label business networking platform: MySQL 8.0+ schema.
-- Same tables, columns and rules as schema.sql (SQLite). Kept deliberately close to it:
--   * dates and timestamps are stored as text ('YYYY-MM-DD' / 'YYYY-MM-DD HH:MM:SS', UTC), exactly like SQLite,
--     so the application code reads and compares them the same way on both databases;
--   * money is stored in whole rupees (INT).
-- Tables are created with FOREIGN_KEY_CHECKS = 0 (some tables reference each other), see netapp/db.py.
-- Differences from SQLite, because MySQL cannot express them:
--   * the rule "a member cannot be their own mentor" is checked by the application (MySQL CHECK constraints
--     cannot refer to an AUTO_INCREMENT column).

CREATE TABLE IF NOT EXISTS settings (
    `key`   VARCHAR(100) PRIMARY KEY,
    value   TEXT NOT NULL                -- JSON-encoded value
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS cities (
    id              INT PRIMARY KEY AUTO_INCREMENT,
    name            VARCHAR(255) NOT NULL,
    state           VARCHAR(255),
    tier            VARCHAR(20) DEFAULT 'Tier 2' CHECK (tier IN ('Metro','Tier 1','Tier 2','Tier 3')),
    partner_user_id INT,
    franchise_fee   INT DEFAULT 0 CHECK (franchise_fee >= 0),
    active          TINYINT NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
    created_at      VARCHAR(19) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s')),
    FOREIGN KEY (partner_user_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS chapters (
    id            INT PRIMARY KEY AUTO_INCREMENT,
    name          VARCHAR(255) NOT NULL,
    city_id       INT NOT NULL,
    meeting_day   VARCHAR(10) DEFAULT 'Wednesday'
                  CHECK (meeting_day IN ('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday')),
    meeting_time  VARCHAR(5) DEFAULT '07:30' CHECK (meeting_time REGEXP '^[0-2][0-9]:[0-5][0-9]$'),
    venue         TEXT,
    status        VARCHAR(10) NOT NULL DEFAULT 'forming' CHECK (status IN ('forming','active','closed')),
    chapter_type  VARCHAR(10) NOT NULL DEFAULT 'mixed' CHECK (chapter_type IN ('mixed','women','campus')),
    about         TEXT,
    category_exclusive TINYINT NOT NULL DEFAULT 1 CHECK (category_exclusive IN (0,1)),
    created_at    VARCHAR(19) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s')),
    FOREIGN KEY (city_id) REFERENCES cities(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS categories (
    id              INT PRIMARY KEY AUTO_INCREMENT,
    code            VARCHAR(50) UNIQUE,
    name            VARCHAR(255) NOT NULL UNIQUE,
    industry_group  VARCHAR(255) NOT NULL,
    priority        VARCHAR(12) NOT NULL DEFAULT 'Optional' CHECK (priority IN ('Core','Recommended','Optional')),
    active          TINYINT NOT NULL DEFAULT 1 CHECK (active IN (0,1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS users (
    id                 INT PRIMARY KEY AUTO_INCREMENT,
    phone              VARCHAR(20) UNIQUE CHECK (phone IS NULL OR phone REGEXP '^[+][0-9]*$'),
    email              VARCHAR(255) UNIQUE CHECK (email IS NULL OR email LIKE '%_@_%._%'),
    password_hash      VARCHAR(255),
    name               VARCHAR(255) NOT NULL,
    role               VARCHAR(20) NOT NULL DEFAULT 'member'
                       CHECK (role IN ('super_admin','partner','chapter_leader','member')),
    leader_title       VARCHAR(255),
    business_name      VARCHAR(255),
    category_id        INT,
    chapter_id         INT,
    city_id            INT,
    about              TEXT,
    ideal_referral     TEXT,
    website            VARCHAR(500),
    photo_url          VARCHAR(500),
    status             VARCHAR(10) NOT NULL DEFAULT 'active' CHECK (status IN ('active','inactive')),
    public_listing     TINYINT NOT NULL DEFAULT 1 CHECK (public_listing IN (0,1)),
    programme          VARCHAR(10) NOT NULL DEFAULT 'business' CHECK (programme IN ('business','udyamini','yuva')),
    programme_joined   VARCHAR(19),
    mentor_id          INT,
    sponsor_id         INT,
    inducted_by        INT,                        -- member who brought them in (not itself: checked by the app)
    inducted_on        VARCHAR(19) CHECK (inducted_on IS NULL OR STR_TO_DATE(LEFT(inducted_on, 10), '%Y-%m-%d') IS NOT NULL),
    inductions_before  INT NOT NULL DEFAULT 0 CHECK (inductions_before >= 0),  -- inducted before the platform was used
    membership_expires VARCHAR(19) CHECK (membership_expires IS NULL OR STR_TO_DATE(LEFT(membership_expires, 10), '%Y-%m-%d') IS NOT NULL),
    token_version      INT NOT NULL DEFAULT 1,
    created_at         VARCHAR(19) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s')),
    -- Category exclusivity is a per-chapter choice (chapters.category_exclusive), checked by the application.
    KEY ix_users_chapter_category (chapter_id, category_id),
    KEY ix_users_chapter (chapter_id),
    KEY ix_users_inducted_by (inducted_by),
    FOREIGN KEY (category_id) REFERENCES categories(id),
    FOREIGN KEY (chapter_id) REFERENCES chapters(id),
    FOREIGN KEY (city_id) REFERENCES cities(id),
    FOREIGN KEY (mentor_id) REFERENCES users(id),
    FOREIGN KEY (sponsor_id) REFERENCES sponsors(id),
    FOREIGN KEY (inducted_by) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS otp_codes (
    phone       VARCHAR(20) PRIMARY KEY,
    code_hash   VARCHAR(255) NOT NULL,
    expires_at  VARCHAR(40) NOT NULL,
    attempts    INT NOT NULL DEFAULT 0 CHECK (attempts >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS visitors (
    id             INT PRIMARY KEY AUTO_INCREMENT,
    name           VARCHAR(255) NOT NULL,
    phone          VARCHAR(20) NOT NULL,
    business_name  VARCHAR(255),
    category_text  VARCHAR(255),
    chapter_id     INT,
    visit_date     VARCHAR(19) CHECK (visit_date IS NULL OR STR_TO_DATE(LEFT(visit_date, 10), '%Y-%m-%d') IS NOT NULL),
    invited_by     INT,
    status         VARCHAR(20) NOT NULL DEFAULT 'booked'
                   CHECK (status IN ('booked','attended','applied','no_show','not_interested')),
    created_at     VARCHAR(19) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s')),
    FOREIGN KEY (chapter_id) REFERENCES chapters(id),
    FOREIGN KEY (invited_by) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS applications (
    id              INT PRIMARY KEY AUTO_INCREMENT,
    name            VARCHAR(255) NOT NULL,
    phone           VARCHAR(20) NOT NULL,
    email           VARCHAR(255),
    business_name   VARCHAR(255) NOT NULL,
    category_id     INT,
    chapter_id      INT,
    about           TEXT,
    reference_name  VARCHAR(255),
    programme       VARCHAR(10) NOT NULL DEFAULT 'business' CHECK (programme IN ('business','udyamini','yuva')),
    status          VARCHAR(10) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
    notes           TEXT,
    reviewed_by     INT,
    user_id         INT,
    created_at      VARCHAR(19) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s')),
    FOREIGN KEY (category_id) REFERENCES categories(id),
    FOREIGN KEY (chapter_id) REFERENCES chapters(id),
    FOREIGN KEY (reviewed_by) REFERENCES users(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS meetings (
    id            INT PRIMARY KEY AUTO_INCREMENT,
    chapter_id    INT NOT NULL,
    meeting_date  VARCHAR(10) NOT NULL CHECK (STR_TO_DATE(meeting_date, '%Y-%m-%d') IS NOT NULL),
    start_time    VARCHAR(5) NOT NULL DEFAULT '07:30' CHECK (start_time REGEXP '^[0-2][0-9]:[0-5][0-9]$'),
    checkin_code  VARCHAR(20) NOT NULL,
    status        VARCHAR(10) NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled','closed','cancelled')),
    notes         TEXT,
    UNIQUE KEY ux_meeting_day (chapter_id, meeting_date),
    FOREIGN KEY (chapter_id) REFERENCES chapters(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS attendance (
    id             INT PRIMARY KEY AUTO_INCREMENT,
    meeting_id     INT NOT NULL,
    user_id        INT NOT NULL,
    status         VARCHAR(12) NOT NULL CHECK (status IN ('present','late','absent','substitute','medical')),
    checked_in_at  VARCHAR(40),
    UNIQUE KEY ux_attendance (meeting_id, user_id),
    FOREIGN KEY (meeting_id) REFERENCES meetings(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS referrals (
    id             INT PRIMARY KEY AUTO_INCREMENT,
    from_user      INT NOT NULL,
    to_user        INT NOT NULL,
    contact_name   VARCHAR(255) NOT NULL,
    contact_phone  VARCHAR(20),
    details        TEXT,
    temperature    VARCHAR(5) NOT NULL DEFAULT 'warm' CHECK (temperature IN ('hot','warm','cold')),
    status         VARCHAR(12) NOT NULL DEFAULT 'given'
                   CHECK (status IN ('given','contacted','in_progress','closed','lost')),
    created_at     VARCHAR(19) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s')),
    updated_at     VARCHAR(19) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s')),
    CONSTRAINT referrals_not_self CHECK (from_user <> to_user),
    KEY ix_referrals_to (to_user),
    KEY ix_referrals_from (from_user),
    FOREIGN KEY (from_user) REFERENCES users(id),
    FOREIGN KEY (to_user) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- "Thank you for closed business": reported by the member who received the business.
CREATE TABLE IF NOT EXISTS tyfcb (
    id               INT PRIMARY KEY AUTO_INCREMENT,
    user_id          INT NOT NULL,          -- received the business
    thanked_user_id  INT,                   -- member who referred it
    referral_id      INT,
    amount           INT NOT NULL CHECK (amount > 0),
    notes            TEXT,
    created_at       VARCHAR(19) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s')),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (thanked_user_id) REFERENCES users(id),
    FOREIGN KEY (referral_id) REFERENCES referrals(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS one_to_ones (
    id          INT PRIMARY KEY AUTO_INCREMENT,
    user_a      INT NOT NULL,
    user_b      INT NOT NULL,
    met_on      VARCHAR(10) NOT NULL CHECK (STR_TO_DATE(met_on, '%Y-%m-%d') IS NOT NULL),
    notes       TEXT,
    created_at  VARCHAR(19) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s')),
    CONSTRAINT one_to_ones_not_self CHECK (user_a <> user_b),
    FOREIGN KEY (user_a) REFERENCES users(id),
    FOREIGN KEY (user_b) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS payments (
    id                 INT PRIMARY KEY AUTO_INCREMENT,
    user_id            INT,
    payer_name         VARCHAR(255),
    purpose            VARCHAR(12) NOT NULL
                       CHECK (purpose IN ('joining','annual','renewal','event','sponsor','franchise','other')),
    amount             INT NOT NULL CHECK (amount > 0),
    mode               VARCHAR(10) NOT NULL DEFAULT 'upi' CHECK (mode IN ('upi','razorpay','bank','cash','other')),
    reference          VARCHAR(255),
    status             VARCHAR(10) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','paid','failed')),
    city_id            INT,
    chapter_id         INT,
    gateway_order_id   VARCHAR(100) UNIQUE,
    recorded_by        INT,
    created_at         VARCHAR(19) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s')),
    paid_at            VARCHAR(40),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (city_id) REFERENCES cities(id),
    FOREIGN KEY (chapter_id) REFERENCES chapters(id),
    FOREIGN KEY (recorded_by) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Every paid payment is split into ledger rows: HQ, city partner, chapter fund.
CREATE TABLE IF NOT EXISTS ledger (
    id          INT PRIMARY KEY AUTO_INCREMENT,
    payment_id  INT NOT NULL,
    party       VARCHAR(12) NOT NULL CHECK (party IN ('hq','partner','chapter_fund')),
    city_id     INT,
    chapter_id  INT,
    amount      INT NOT NULL,
    period      VARCHAR(7) NOT NULL CHECK (period REGEXP '^[0-9]{4}-[0-1][0-9]$'),   -- YYYY-MM
    created_at  VARCHAR(19) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s')),
    KEY ix_ledger_period (period, party),
    FOREIGN KEY (payment_id) REFERENCES payments(id),
    FOREIGN KEY (city_id) REFERENCES cities(id),
    FOREIGN KEY (chapter_id) REFERENCES chapters(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS payouts (
    id          INT PRIMARY KEY AUTO_INCREMENT,
    city_id     INT NOT NULL,
    period      VARCHAR(7) NOT NULL CHECK (period REGEXP '^[0-9]{4}-[0-1][0-9]$'),
    amount      INT NOT NULL CHECK (amount > 0),
    reference   VARCHAR(255),
    paid_at     VARCHAR(40) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s')),
    UNIQUE KEY ux_payout_period (city_id, period),
    FOREIGN KEY (city_id) REFERENCES cities(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Customer enquiries from the public business directory, sent to one member.
CREATE TABLE IF NOT EXISTS enquiries (
    id          INT PRIMARY KEY AUTO_INCREMENT,
    member_id   INT NOT NULL,
    name        VARCHAR(255) NOT NULL,
    phone       VARCHAR(20) NOT NULL,
    message     TEXT,
    status      VARCHAR(10) NOT NULL DEFAULT 'new' CHECK (status IN ('new','contacted','won','lost')),
    created_at  VARCHAR(19) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s')),
    updated_at  VARCHAR(19) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s')),
    KEY ix_enquiries_member (member_id, status),
    FOREIGN KEY (member_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS notifications (
    id          INT PRIMARY KEY AUTO_INCREMENT,
    user_id     INT NOT NULL,
    title       VARCHAR(255) NOT NULL,
    body        TEXT,
    is_read     TINYINT NOT NULL DEFAULT 0 CHECK (is_read IN (0,1)),
    created_at  VARCHAR(19) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s')),
    FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS audit_log (
    id          INT PRIMARY KEY AUTO_INCREMENT,
    user_id     INT,
    action      VARCHAR(100) NOT NULL,
    entity      VARCHAR(100),
    entity_id   INT,
    created_at  VARCHAR(19) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ---------------------------------------------------------------- Udyamini (women) and Yuva (youth)
CREATE TABLE IF NOT EXISTS sponsors (
    id            INT PRIMARY KEY AUTO_INCREMENT,
    name          VARCHAR(255) NOT NULL,
    kind          VARCHAR(15) NOT NULL DEFAULT 'csr' CHECK (kind IN ('launch_offer','csr','ngo','other')),
    contact_name  VARCHAR(255),
    phone         VARCHAR(20),
    email         VARCHAR(255),
    notes         TEXT,
    active        TINYINT NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
    created_at    VARCHAR(19) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS programme_surveys (
    id                INT PRIMARY KEY AUTO_INCREMENT,
    user_id           INT NOT NULL,
    stage             VARCHAR(10) NOT NULL CHECK (stage IN ('baseline','midline','endline')),
    survey_date       VARCHAR(10) NOT NULL CHECK (STR_TO_DATE(survey_date, '%Y-%m-%d') IS NOT NULL),
    monthly_sales     INT CHECK (monthly_sales >= 0),
    monthly_income    INT CHECK (monthly_income >= 0),
    employees         INT CHECK (employees >= 0),
    has_bank_account  TINYINT CHECK (has_bank_account IN (0,1)),
    has_udyam         TINYINT CHECK (has_udyam IN (0,1)),
    uses_upi          TINYINT CHECK (uses_upi IN (0,1)),
    has_gst           TINYINT CHECK (has_gst IN (0,1)),
    online_presence   TINYINT CHECK (online_presence IN (0,1)),
    status_text       VARCHAR(255),
    confidence        INT CHECK (confidence BETWEEN 1 AND 5),
    notes             TEXT,
    recorded_by       INT,
    created_at        VARCHAR(19) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s')),
    UNIQUE KEY ux_survey_stage (user_id, stage),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (recorded_by) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS programme_outcomes (
    id            INT PRIMARY KEY AUTO_INCREMENT,
    user_id       INT NOT NULL,
    kind          VARCHAR(20) NOT NULL CHECK (kind IN ('loan','job','business_started','hire','internship','training','order','other')),
    outcome_date  VARCHAR(10) NOT NULL CHECK (STR_TO_DATE(outcome_date, '%Y-%m-%d') IS NOT NULL),
    amount        INT CHECK (amount >= 0),
    quantity      INT NOT NULL DEFAULT 1 CHECK (quantity >= 1),
    details       TEXT,
    verified      TINYINT NOT NULL DEFAULT 0 CHECK (verified IN (0,1)),
    recorded_by   INT,
    created_at    VARCHAR(19) NOT NULL DEFAULT (DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-%d %H:%i:%s')),
    KEY ix_outcomes_user (user_id),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (recorded_by) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
