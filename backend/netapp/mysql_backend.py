"""MySQL support: a small adapter that makes a PyMySQL connection behave like the sqlite3 one the app uses.

Turned on by setting DATABASE_URL, for example:
    DATABASE_URL=mysql://netuser:secret@localhost:3306/netplatform

The application's SQL is written for SQLite. The few SQLite-only pieces are rewritten here, once per statement:
    ?                                  -> %s
    datetime('now'), datetime('now', '-1 day')
                                       -> the same 'YYYY-MM-DD HH:MM:SS' UTC text, computed by MySQL
    INSERT ... ON CONFLICT(..) DO UPDATE SET x = excluded.x
                                       -> INSERT ... ON DUPLICATE KEY UPDATE x = VALUES(x)
    INSERT ... ON CONFLICT(..) DO NOTHING
                                       -> INSERT ... ON DUPLICATE KEY UPDATE c = c
    INSERT OR IGNORE                   -> INSERT IGNORE
Rows come back as dict-like objects that can also be read by position (row[0]), like sqlite3.Row.
"""
import re
from decimal import Decimal
from functools import lru_cache
from urllib.parse import parse_qsl, unquote, urlparse


class IntegrityError(Exception):
    """A broken database rule. The message uses SQLite's wording so one error handler serves both databases."""


_SQL_MODE = "STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION"
_TS_FORMAT = "'%Y-%m-%d %H:%i:%s'"


# ------------------------------------------------------------------ connection settings
def parse_url(url):
    u = urlparse(url)
    if u.scheme not in ("mysql", "mysql+pymysql"):
        raise ValueError("DATABASE_URL must start with mysql://")
    name = (u.path or "/").lstrip("/")
    if not name:
        raise ValueError("DATABASE_URL must name a database, e.g. mysql://user:pass@localhost:3306/netplatform")
    query = {k.lower().replace("_", "-"): v for k, v in parse_qsl(u.query)}
    return {"host": u.hostname or "localhost", "port": u.port or 3306,
            "user": unquote(u.username or "root"), "password": unquote(u.password or ""), "database": name,
            # Hosted MySQL (Aiven, TiDB, PlanetScale...) needs TLS: add ?ssl-mode=REQUIRED to the URL,
            # and &ssl-ca=/path/ca.pem to also check the server's certificate.
            "ssl_mode": query.get("ssl-mode", "").upper(), "ssl_ca": query.get("ssl-ca", "")}


def _ssl_context(cfg):
    """None for a plain connection; otherwise an encrypted one (verified when a CA file is given)."""
    if not cfg.get("ssl_ca") and cfg.get("ssl_mode", "") in ("", "DISABLED", "PREFERRED"):
        return None
    import ssl
    if cfg.get("ssl_ca"):
        ctx = ssl.create_default_context(cafile=cfg["ssl_ca"])
        ctx.check_hostname = cfg.get("ssl_mode") == "VERIFY_IDENTITY"
        return ctx
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE       # ssl-mode=REQUIRED: encrypted, certificate not checked (MySQL's meaning)
    return ctx


def _pymysql():
    try:
        import pymysql
    except ImportError as exc:   # pragma: no cover
        raise RuntimeError("DATABASE_URL points to MySQL: install the driver with  pip install PyMySQL") from exc
    return pymysql


def _raw_connect(cfg, with_database=True):
    pymysql = _pymysql()
    from pymysql.constants import CLIENT
    return pymysql.connect(
        host=cfg["host"], port=cfg["port"], user=cfg["user"], password=cfg["password"],
        database=cfg["database"] if with_database else None,
        charset="utf8mb4", autocommit=False,
        client_flag=CLIENT.FOUND_ROWS,          # rowcount = rows matched, as in SQLite
        ssl=_ssl_context(cfg),
        init_command=(f"SET SESSION sql_mode = '{_SQL_MODE}', time_zone = '+00:00', "
                      "transaction_isolation = 'READ-COMMITTED'"),
    )


def connect(url):
    cfg = parse_url(url)
    try:
        return Connection(_raw_connect(cfg))
    except _pymysql().err.OperationalError as exc:
        if exc.args and exc.args[0] == 1049:     # unknown database: create it, then connect again
            create_database(url)
            return Connection(_raw_connect(cfg))
        raise


def create_database(url):
    cfg = parse_url(url)
    conn = _raw_connect(cfg, with_database=False)
    try:
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{cfg['database']}` "
                        "CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci")
        conn.commit()
    finally:
        conn.close()


def drop_database(url):
    """Used by the tests and the copy tool to start from an empty database."""
    cfg = parse_url(url)
    conn = _raw_connect(cfg, with_database=False)
    try:
        with conn.cursor() as cur:
            cur.execute(f"DROP DATABASE IF EXISTS `{cfg['database']}`")
        conn.commit()
    finally:
        conn.close()


# ------------------------------------------------------------------ SQL translation
_DATETIME_NOW = re.compile(
    r"datetime\(\s*'now'\s*(?:,\s*'([+-]?\d+)\s+(second|minute|hour|day|month|year)s?'\s*)?\)", re.I)
_ON_CONFLICT_UPDATE = re.compile(r"ON\s+CONFLICT\s*\([^)]*\)\s*DO\s+UPDATE\s+SET", re.I)
_ON_CONFLICT_NOTHING = re.compile(r"ON\s+CONFLICT\s*\(([^)]*)\)\s*DO\s+NOTHING", re.I)
_EXCLUDED = re.compile(r"\bexcluded\.(`?\w+`?)", re.I)


def _datetime_now(m):
    expr = "UTC_TIMESTAMP()"
    if m.group(1):
        expr += f" + INTERVAL {int(m.group(1))} {m.group(2).upper()}"
    return f"DATE_FORMAT({expr}, {_TS_FORMAT})"


def _do_nothing(m):
    first = m.group(1).split(",")[0].strip().strip("`")
    return f"ON DUPLICATE KEY UPDATE `{first}` = `{first}`"


@lru_cache(maxsize=2048)
def translate(sql):
    sql = _DATETIME_NOW.sub(_datetime_now, sql)
    sql = _ON_CONFLICT_UPDATE.sub("ON DUPLICATE KEY UPDATE", sql)
    sql = _EXCLUDED.sub(r"VALUES(\1)", sql)
    sql = _ON_CONFLICT_NOTHING.sub(_do_nothing, sql)
    sql = re.sub(r"\bINSERT\s+OR\s+IGNORE\b", "INSERT IGNORE", sql, flags=re.I)
    sql = re.sub(r"\bINSERT\s+OR\s+REPLACE\b", "REPLACE", sql, flags=re.I)
    # ? -> %s outside quotes; every literal % doubled (PyMySQL formats parameters with %)
    out, quote = [], None
    for ch in sql:
        if quote:
            if ch == quote:
                quote = None
            out.append("%%" if ch == "%" else ch)
        elif ch in ("'", '"', "`"):
            quote = ch
            out.append(ch)
        elif ch == "?":
            out.append("%s")
        elif ch == "%":
            out.append("%%")
        else:
            out.append(ch)
    return "".join(out)


def _strip_comments(script):
    """Drop '-- comment' text (the schema has no '--' inside quoted strings)."""
    lines = []
    for line in script.splitlines():
        pos = line.find("--")
        lines.append(line if pos < 0 else line[:pos])
    return "\n".join(lines)


# ------------------------------------------------------------------ errors
def _convert_error(exc):
    code = exc.args[0] if exc.args else None
    msg = exc.args[1] if len(exc.args) > 1 else str(exc)
    if code == 1062:                                    # Duplicate entry 'x' for key 'users.ux_chapter_category'
        key = msg.rsplit("for key", 1)[-1].strip(" '")
        return IntegrityError(f"UNIQUE constraint failed: {key}")
    if code == 3819:                                    # Check constraint 'users_chk_3' is violated.
        name = re.search(r"'([^']*)'", msg)
        return IntegrityError(f"CHECK constraint failed: {name.group(1) if name else msg}")
    if code in (1048, 1364):                            # Column 'x' cannot be null / Field 'x' doesn't have a default
        col = re.search(r"'([^']*)'", msg)
        return IntegrityError(f"NOT NULL constraint failed: {col.group(1) if col else msg}")
    if code in (1451, 1452):
        return IntegrityError("FOREIGN KEY constraint failed")
    if code in (1264, 1265, 1292, 1366, 1406, 1411):  # bad or out-of-range value, text too long
        return IntegrityError(f"CHECK constraint failed: {msg}")
    return None


# ------------------------------------------------------------------ sqlite3-like wrappers
class Row(dict):
    """dict of column -> value that can also be indexed by position, like sqlite3.Row."""

    def __init__(self, names, values):
        super().__init__()
        for k, v in zip(names, values):
            if k not in self:                # duplicate column names: the first one wins, as in sqlite3
                dict.__setitem__(self, k, v)
        self._values = values

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return dict.__getitem__(self, key)


def _plain(v):
    """MySQL returns SUM()/AVG() as Decimal; SQLite returns int/float. Keep the SQLite behaviour."""
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    return v


class Cursor:
    def __init__(self, raw):
        self._cur = raw

    def _row(self, values):
        if values is None:
            return None
        names = [d[0] for d in self._cur.description]
        return Row(names, tuple(_plain(v) for v in values))

    def fetchone(self):
        return self._row(self._cur.fetchone()) if self._cur.description else None

    def fetchall(self):
        if not self._cur.description:
            return []
        return [self._row(r) for r in self._cur.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())

    @property
    def lastrowid(self):
        return self._cur.lastrowid

    @property
    def rowcount(self):
        return self._cur.rowcount

    @property
    def description(self):
        return self._cur.description


class Connection:
    def __init__(self, raw):
        self._conn = raw

    def execute(self, sql, params=()):
        cur = self._conn.cursor()
        try:
            cur.execute(translate(sql), tuple(params))
        except _pymysql().err.MySQLError as exc:
            converted = _convert_error(exc)
            if converted is not None:
                raise converted from exc
            raise
        return Cursor(cur)

    def executescript(self, script):
        """Run a .sql file: one statement at a time, foreign key checks off while tables are created."""
        cur = self._conn.cursor()
        cur.execute("SET FOREIGN_KEY_CHECKS = 0")
        try:
            for stmt in _strip_comments(script).split(";"):
                if stmt.strip():
                    cur.execute(stmt)       # no parameters: % in the script is sent as written
        finally:
            cur.execute("SET FOREIGN_KEY_CHECKS = 1")
        self._conn.commit()

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()
