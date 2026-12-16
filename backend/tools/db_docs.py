"""Generate the database documents from schema.sql, so they always match the code.

    python tools/db_docs.py            # writes docs/DATABASE_TABLES.md, docs/er_diagram.dot (+ .svg/.png if Graphviz is installed)

Reads the real schema from a fresh in-memory SQLite database (PRAGMA table_info / foreign_key_list /
index_list) and the CHECK rules from schema.sql's own text.
"""
import re
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT.parent / "docs"

GROUPS = [
    ("Organisation", "#E7ECF3", ["settings", "cities", "chapters", "categories", "users"]),
    ("Joining", "#FFF4E5", ["visitors", "applications", "otp_codes"]),
    ("Meetings", "#EAF6EE", ["meetings", "attendance"]),
    ("Business activity", "#FDECEC", ["referrals", "tyfcb", "one_to_ones", "enquiries"]),
    ("Money", "#F3EEFB", ["payments", "ledger", "payouts"]),
    ("Women & youth programmes", "#FCE7F3", ["sponsors", "programme_surveys", "programme_outcomes"]),
    ("System", "#F1F1F1", ["notifications", "audit_log"]),
]

PURPOSE = {
    "settings": "White-label settings (brand, fees, splits, payment keys) as key/value pairs with JSON values.",
    "cities": "A city run by one city partner; owns chapters and receives the partner share of payments.",
    "chapters": "A weekly meeting group in a city: mixed, women-only or campus.",
    "categories": "Business categories; a chapter may allow one active member per category (chapters.category_exclusive).",
    "users": "Everyone who logs in: HQ admins, city partners, chapter leaders and members (business, Udyamini, Yuva).",
    "otp_codes": "Hashed one-time login codes sent by SMS, with expiry and attempt count.",
    "visitors": "Guests booked to visit a chapter meeting.",
    "applications": "Membership applications from the website, approved or rejected by admins.",
    "meetings": "One chapter meeting on one date, with its QR check-in code.",
    "attendance": "One member's status at one meeting.",
    "referrals": "A business lead passed from one member to another.",
    "tyfcb": "Thank-you for closed business: the rupee value a member received from a referral.",
    "one_to_ones": "A one-to-one meeting between two members.",
    "enquiries": "Customer enquiries from the public business directory, sent to one member.",
    "payments": "Money received: joining, annual, renewal, event, sponsor or franchise fees.",
    "ledger": "Each paid payment split into HQ, city partner and chapter fund rows, by month.",
    "payouts": "Money paid out to a city partner for one month.",
    "sponsors": "Who pays for Udyamini/Yuva seats: the launch offer, a CSR company (through the NGO), an NGO.",
    "programme_surveys": "Baseline, midline and endline answers for each Udyamini/Yuva participant.",
    "programme_outcomes": "Verified results: loans, jobs, businesses started, hires, internships, orders.",
    "notifications": "In-app messages to one user.",
    "audit_log": "Who did what, for accountability.",
}


def load():
    db = sqlite3.connect(":memory:")
    db.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
    tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                       "AND name NOT LIKE 'sqlite_%' ORDER BY rowid")]
    info = {}
    for t in tables:
        cols = db.execute(f"PRAGMA table_info({t})").fetchall()          # cid, name, type, notnull, dflt, pk
        fks = {r[3]: (r[2], r[4]) for r in db.execute(f"PRAGMA foreign_key_list({t})")}
        idx = []
        for _, name, unique, origin, partial in db.execute(f"PRAGMA index_list({t})"):
            icols = [r[2] for r in db.execute(f"PRAGMA index_info({name})")]
            sql = db.execute("SELECT sql FROM sqlite_master WHERE name = ?", (name,)).fetchone()[0]
            where = sql.split(" WHERE ", 1)[1].strip() if sql and " WHERE " in sql else ""
            idx.append((name, bool(unique), origin, icols, where))
        info[t] = (cols, fks, idx)
    return info


def column_rules(table):
    """CHECK / UNIQUE text per column and table-level CHECKs, read from schema.sql."""
    text = (ROOT / "schema.sql").read_text(encoding="utf-8")
    m = re.search(rf"CREATE TABLE IF NOT EXISTS {table} \((.*?)\n\);", text, re.S)
    rules, table_checks = {}, []
    if not m:
        return rules, table_checks
    body = re.sub(r"--[^\n]*", "", m.group(1))
    lines, depth, cur = [], 0, ""
    for ch in body:                       # split on top-level commas
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            lines.append(cur); cur = ""
        else:
            cur += ch
    lines.append(cur)
    for line in (" ".join(l.split()) for l in lines):
        if not line:
            continue
        if line.startswith(("CHECK", "UNIQUE")):
            table_checks.append(line)
            continue
        name = line.split()[0]
        found = re.findall(r"CHECK \((.*)\)$", line) or re.findall(r"CHECK \((.*?)\)(?: |$)", line)
        extra = []
        if " UNIQUE" in line:
            extra.append("unique")
        if found:
            extra.append(found[0])
        rules[name] = "; ".join(extra)
    return rules, table_checks


def markdown(info):
    out = ["# Database tables (physical structure)", "",
           "Generated from `backend/schema.sql` by `backend/tools/db_docs.py`. Do not edit by hand: change the "
           "schema, then run the tool again.", "",
           "Engine: SQLite 3 in WAL mode for pilots (one file, `DATA_DIR/network.db`); the same SQL runs on PostgreSQL. "
           "Money is whole rupees (INTEGER). Dates are ISO text: `YYYY-MM-DD`, times `HH:MM`, timestamps "
           "`YYYY-MM-DD HH:MM:SS` (UTC). Booleans are INTEGER 0/1.", ""]
    for group, _, tables in GROUPS:
        out += [f"## {group}", ""]
        for t in tables:
            cols, fks, idx = info[t]
            rules, tchecks = column_rules(t)
            out += [f"### `{t}`", "", PURPOSE.get(t, ""), "",
                    "| Column | Type | Null | Default | Key | Rule |", "| --- | --- | --- | --- | --- | --- |"]
            for _, name, typ, notnull, dflt, pk in cols:
                key = "PK" if pk else (f"FK → {fks[name][0]}.{fks[name][1]}" if name in fks else "")
                out.append(f"| {name} | {typ or 'ANY'} | {'no' if notnull or pk else 'yes'} | "
                           f"{(dflt or '').replace('|', '/')} | {key} | {rules.get(name, '').replace('|', '/')} |")
            extras = [f"Table rule: `{c}`" for c in tchecks]
            extras += [f"Index `{n}`{' (unique)' if u else ''} on ({', '.join(c)})" + (f" where {w}" if w else "")
                       for n, u, o, c, w in idx if o == "c"]
            if extras:
                out += [""] + [f"- {e}" for e in extras]
            out.append("")
    return "\n".join(out)


def dot(info):
    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    lines = ['digraph ER {', '  graph [rankdir=LR, fontname="Helvetica", fontsize=20, nodesep=0.35, ranksep=1.1, '
             'pad=0.4, label="Business network platform: entity relationship diagram", labelloc=t];',
             '  node [shape=plain, fontname="Helvetica", fontsize=11];',
             '  edge [color="#55657A", arrowsize=0.7, arrowhead=crow, arrowtail=tee, dir=both];']
    for i, (group, colour, tables) in enumerate(GROUPS):
        lines.append(f'  subgraph cluster_{i} {{ label="{group}"; style="rounded,filled"; color="#C9D2DE"; '
                     f'fillcolor="{colour}"; fontsize=14;')
        for t in tables:
            cols, fks, _ = info[t]
            rows = [f'<TR><TD BGCOLOR="#0B2344" COLSPAN="2"><FONT COLOR="white"><B>{t}</B></FONT></TD></TR>']
            for _, name, typ, notnull, dflt, pk in cols:
                mark = "PK" if pk else ("FK" if name in fks else "")
                rows.append(f'<TR><TD ALIGN="LEFT" PORT="{name}">{"<B>" if pk else ""}{esc(name)}{"</B>" if pk else ""}'
                            f'</TD><TD ALIGN="LEFT"><FONT COLOR="#55657A">{esc((typ or "").lower())} {mark}</FONT></TD></TR>')
            lines.append(f'    {t} [label=<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="3" '
                         f'BGCOLOR="white">{"".join(rows)}</TABLE>>];')
        lines.append("  }")
    for t, (cols, fks, _) in info.items():
        for col, (ref, refcol) in fks.items():
            lines.append(f'  {ref}:{refcol} -> {t}:{col};')
    lines.append("}")
    return "\n".join(lines)


def mermaid(info):
    out = ["erDiagram"]
    for t, (cols, fks, _) in info.items():
        out.append(f"    {t} {{")
        for _, name, typ, notnull, dflt, pk in cols:
            mark = " PK" if pk else (" FK" if name in fks else "")
            out.append(f"        {(typ or 'TEXT').lower()} {name}{mark}")
        out.append("    }")
    for t, (cols, fks, _) in info.items():
        for col, (ref, refcol) in fks.items():
            out.append(f'    {ref} ||--o{{ {t} : "{col}"')
    return "\n".join(out)


def main():
    info = load()
    listed = {t for _, _, ts in GROUPS for t in ts}
    missing = set(info) - listed
    if missing:
        sys.exit(f"Add these tables to GROUPS in db_docs.py: {sorted(missing)}")
    DOCS.mkdir(exist_ok=True)
    (DOCS / "DATABASE_TABLES.md").write_text(markdown(info), encoding="utf-8")
    (DOCS / "er_diagram.dot").write_text(dot(info), encoding="utf-8")
    (DOCS / "er_diagram.mmd").write_text(mermaid(info), encoding="utf-8")
    if shutil.which("dot"):
        for fmt in ("svg", "png"):
            subprocess.run(["dot", f"-T{fmt}", "-Gdpi=110" if fmt == "png" else "-Gdpi=72",
                            str(DOCS / "er_diagram.dot"), "-o", str(DOCS / f"er_diagram.{fmt}")], check=True)
    print(f"{len(info)} tables, {sum(len(v[1]) for v in info.values())} relationships -> docs/")


if __name__ == "__main__":
    main()
