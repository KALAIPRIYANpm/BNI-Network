"""Copy every row from the SQLite database (instance/network.db) into a MySQL database.

    python tools/sqlite_to_mysql.py mysql://user:password@localhost:3306/netplatform
    python tools/sqlite_to_mysql.py mysql://... --sqlite path/to/network.db --replace

The MySQL database is created if it does not exist. Ids are kept, so every link between rows stays the same.
It refuses to copy into a MySQL database that already has rows, unless --replace is given
(--replace DROPS that MySQL database first: everything in it is lost).
"""
import argparse
import os
import sqlite3
import sys

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

from netapp import mysql_backend  # noqa: E402

# Parents before children (foreign keys are switched off while copying, so this is just tidy).
TABLES = ["settings", "categories", "sponsors", "cities", "chapters", "users", "otp_codes", "visitors",
          "applications", "meetings", "attendance", "referrals", "tyfcb", "one_to_ones", "payments", "ledger",
          "payouts", "enquiries", "notifications", "audit_log", "programme_surveys", "programme_outcomes"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mysql_url", help="mysql://user:password@host:3306/dbname")
    ap.add_argument("--sqlite", default=os.path.join(BACKEND, "instance", "network.db"))
    ap.add_argument("--replace", action="store_true", help="drop the MySQL database first")
    args = ap.parse_args()

    if not os.path.exists(args.sqlite):
        sys.exit(f"SQLite file not found: {args.sqlite}")
    src = sqlite3.connect(args.sqlite)
    src.row_factory = sqlite3.Row

    if args.replace:
        mysql_backend.drop_database(args.mysql_url)
    dst = mysql_backend.connect(args.mysql_url)
    with open(os.path.join(BACKEND, "schema_mysql.sql"), encoding="utf-8") as fh:
        dst.executescript(fh.read())

    for t in TABLES:
        if dst.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]:
            sys.exit(f"MySQL table '{t}' already has rows. Use --replace to start from an empty MySQL database.")

    raw = dst._conn
    cur = raw.cursor()
    cur.execute("SET FOREIGN_KEY_CHECKS = 0")
    total = 0
    for t in TABLES:
        src_cols = [r[1] for r in src.execute(f"PRAGMA table_info({t})")]
        if not src_cols:
            print(f"  {t:20} (not in SQLite file, skipped)")
            continue
        cur.execute(f"SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
                    f"AND TABLE_NAME = %s AND EXTRA NOT LIKE %s", (t, "%GENERATED%"))
        dst_cols = {r[0] for r in cur.fetchall()}
        cols = [c for c in src_cols if c in dst_cols]
        data = [tuple(row[c] for c in cols) for row in src.execute(f"SELECT {', '.join(cols)} FROM {t}")]
        if data:
            col_sql = ", ".join(f"`{c}`" for c in cols)
            cur.executemany(f"INSERT INTO {t} ({col_sql}) VALUES ({', '.join(['%s'] * len(cols))})", data)
        print(f"  {t:20} {len(data):>6} rows")
        total += len(data)
    cur.execute("SET FOREIGN_KEY_CHECKS = 1")
    raw.commit()
    dst.close()
    print(f"Done: {total} rows copied into {mysql_backend.parse_url(args.mysql_url)['database']}.")


if __name__ == "__main__":
    main()
