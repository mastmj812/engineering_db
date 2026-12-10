"""Apply sql/82 (geo workspace schema) and wire a geologist login.

  1. sql/82 — schema geo, NOLOGIN group role geo_rw (USAGE + CREATE on geo,
     member of analyst_ro), analyst_ro read grants.
  2. --login <role> (optional; the LOGIN role must already exist — Michael
     creates it and sets the password himself with psql \\password, it never
     touches the repo):
       - GRANT geo_rw TO <login>
       - GRANT <login> TO postgres WITH INHERIT TRUE, SET TRUE — required on
         PG16+ so postgres may ALTER DEFAULT PRIVILEGES FOR ROLE <login> and
         manage the tables the login owns
       - default privileges: tables <login> creates in geo are SELECTable by
         analyst_ro and postgres
       - re-grant SELECT on tables <login> already owns there
       - role settings: statement_timeout 10min, idle-in-transaction 15min,
         search_path geo, curated, extensions, public; connection limit 5
  3. validate by privilege identity (has_*_privilege), then a smoke test as
     <login> inside a transaction that is ROLLED BACK: create + insert a table
     in geo (must work, must be readable by analyst_ro + postgres), and
     CREATE TABLE in curated (must be refused).

--check runs step 3's privilege checks only: no DDL, no smoke test, nothing
written. Use it to compare the live database with this file.

!! DDL on the shared warehouse — explicit authorization required. From repo
root in the venv:
    python -m scripts.apply_geo_schema [--login <role>] [--check]

Creating a new login (Michael, as postgres; the password never enters SQL):
    CREATE ROLE geo_<initials> LOGIN CONNECTION LIMIT 5;      -- SQL editor
    psql ... -c "\\password geo_<initials>"                    -- session pooler 5432
    python -m scripts.apply_geo_schema --login geo_<initials>
He connects through the session pooler (5432) as geo_<initials>.<project-ref>.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from psycopg import errors, sql

from etl.db import get_connection

SQL = Path(__file__).resolve().parent.parent / "sql"
SCHEMA = "geo"
GROUP = "geo_rw"
READERS = ("analyst_ro", "postgres")
# Schemas a geologist must NOT be able to create in.
LOCKED_SCHEMAS = ("curated", "raw_intel", "raw_novi", "raw_enverus", "meta", "narvi", "ref", "box",
                  "box_econ", "vdr", "public")
CONNECTION_LIMIT = 5
ROLE_SETTINGS = {
    "statement_timeout": "10min",
    "idle_in_transaction_session_timeout": "15min",
}
# A schema list, not a string: quoted as one literal it becomes a single (non-existent) schema name.
SEARCH_PATH = ("geo", "curated", "extensions", "public")

_failures: list[str] = []


def _check(ok: bool, msg: str) -> None:
    print(f"    {'ok  ' if ok else 'FAIL'} {msg}", flush=True)
    if not ok:
        _failures.append(msg)


def apply_schema(conn) -> None:
    print("[1/3] sql/82 — geo schema + geo_rw", flush=True)
    with conn.cursor() as cur:
        cur.execute((SQL / "82_geo_schema.sql").read_text(encoding="utf-8"))
    conn.commit()


def wire_login(conn, login: str) -> None:
    print(f"[2/3] wire login {login!r}", flush=True)
    with conn.cursor() as cur:
        row = cur.execute(
            "SELECT rolcanlogin, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = %s",
            (login,),
        ).fetchone()
        if row is None:
            sys.exit(f"role {login!r} does not exist — create it first (see the module docstring)")
        canlogin, superuser, bypassrls = row
        if not canlogin or superuser or bypassrls:
            sys.exit(f"role {login!r} must be LOGIN, non-superuser, non-BYPASSRLS; got {row}")

        r = sql.Identifier(login)
        s = sql.Identifier(SCHEMA)
        readers = sql.SQL(", ").join(sql.Identifier(x) for x in READERS)
        cur.execute(sql.SQL("GRANT {} TO {}").format(sql.Identifier(GROUP), r))
        cur.execute(sql.SQL("GRANT {} TO postgres WITH INHERIT TRUE, SET TRUE").format(r))
        cur.execute(
            sql.SQL("ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA {} GRANT SELECT ON TABLES TO {}")
            .format(r, s, readers)
        )
        owned = cur.execute(
            "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = %s AND c.relkind IN ('r','p','v','m') AND pg_get_userbyid(c.relowner) = %s",
            (SCHEMA, login),
        ).fetchall()
        if owned:
            cur.execute(sql.SQL("SET ROLE {}").format(r))
            for (name,) in owned:
                cur.execute(
                    sql.SQL("GRANT SELECT ON {}.{} TO {}").format(s, sql.Identifier(name), readers)
                )
            cur.execute("RESET ROLE")
        print(f"    re-granted SELECT on {len(owned)} existing table(s)", flush=True)
        for name, value in ROLE_SETTINGS.items():
            cur.execute(
                sql.SQL("ALTER ROLE {} SET {} = {}").format(r, sql.Identifier(name), sql.Literal(value))
            )
        cur.execute(
            sql.SQL("ALTER ROLE {} SET search_path = {}")
            .format(r, sql.SQL(", ").join(sql.Identifier(x) for x in SEARCH_PATH))
        )
        cur.execute(sql.SQL("ALTER ROLE {} CONNECTION LIMIT {}").format(r, sql.Literal(CONNECTION_LIMIT)))
    conn.commit()


def validate(conn, login: str | None, smoke: bool) -> None:
    print("[3/3] validate", flush=True)
    with conn.cursor() as cur:
        q = cur.execute
        exists = q("SELECT to_regnamespace(%s) IS NOT NULL", (SCHEMA,)).fetchone()[0]
        _check(exists, "schema geo exists")
        group = q("SELECT rolcanlogin FROM pg_roles WHERE rolname = %s", (GROUP,)).fetchone()
        _check(group is not None and not group[0], "geo_rw exists and is NOLOGIN")
        if not exists or group is None:
            return
        _check(q("SELECT has_schema_privilege(%s, %s, 'CREATE')", (GROUP, SCHEMA)).fetchone()[0],
               "geo_rw can CREATE in geo")
        _check(q("SELECT pg_has_role(%s, 'analyst_ro', 'USAGE')", (GROUP,)).fetchone()[0],
               "geo_rw is a member of analyst_ro")
        _check(q("SELECT has_schema_privilege('analyst_ro', %s, 'USAGE')", (SCHEMA,)).fetchone()[0],
               "analyst_ro can USE geo")
        for api_role in ("anon", "authenticated"):
            _check(not q("SELECT has_schema_privilege(%s, %s, 'USAGE')", (api_role, SCHEMA)).fetchone()[0],
                   f"{api_role} (Data API) has no USAGE on geo")
        if login is None:
            return

        row = q("SELECT rolcanlogin, rolconfig, rolconnlimit FROM pg_roles WHERE rolname = %s", (login,)).fetchone()
        _check(row is not None and row[0], f"{login} exists and can log in")
        if row is None:
            return
        _check(q("SELECT pg_has_role(%s, %s, 'USAGE')", (login, GROUP)).fetchone()[0], f"{login} is a member of geo_rw")
        _check(q("SELECT pg_has_role('postgres', %s, 'USAGE')", (login,)).fetchone()[0],
               f"postgres inherits {login} (can manage its tables)")
        for nsp in LOCKED_SCHEMAS:
            if not q("SELECT to_regnamespace(%s) IS NOT NULL", (nsp,)).fetchone()[0]:
                continue
            _check(not q("SELECT has_schema_privilege(%s, %s, 'CREATE')", (login, nsp)).fetchone()[0],
                   f"{login} cannot CREATE in {nsp}")
        writable = q(
            "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = ANY(%s) AND c.relkind IN ('r','p') "
            "AND (has_table_privilege(%s, c.oid, 'INSERT') OR has_table_privilege(%s, c.oid, 'UPDATE') "
            "  OR has_table_privilege(%s, c.oid, 'DELETE') OR has_table_privilege(%s, c.oid, 'TRUNCATE'))",
            (list(LOCKED_SCHEMAS), login, login, login, login),
        ).fetchone()[0]
        _check(writable == 0, f"{login} can write 0 tables outside geo (got {writable})")
        _check(q("SELECT has_table_privilege(%s, 'curated.wells_enriched', 'SELECT')", (login,)).fetchone()[0],
               f"{login} can read curated (via analyst_ro)")
        config = dict(c.split("=", 1) for c in (row[1] or []))
        for name, value in ROLE_SETTINGS.items():
            _check(config.get(name) == value, f"{login} {name} = {value} (got {config.get(name)})")
        want = ", ".join(SEARCH_PATH)
        _check(config.get("search_path") == want, f"{login} search_path = {want} (got {config.get('search_path')})")
        _check(row[2] == CONNECTION_LIMIT, f"{login} connection limit {CONNECTION_LIMIT} (got {row[2]})")
        defaults = {
            r[0] for r in q(
                "SELECT pg_get_userbyid(a.grantee) FROM pg_default_acl d "
                "JOIN pg_namespace n ON n.oid = d.defaclnamespace, aclexplode(d.defaclacl) a "
                "WHERE n.nspname = %s AND d.defaclobjtype = 'r' AND pg_get_userbyid(d.defaclrole) = %s "
                "AND a.privilege_type = 'SELECT'",
                (SCHEMA, login),
            ).fetchall()
        }
        for reader in READERS:
            _check(reader in defaults, f"tables {login} creates in geo default to SELECT for {reader}")
        if not smoke:
            return

        # Smoke as the login — everything below is rolled back.
        r = sql.Identifier(login)
        try:
            cur.execute(sql.SQL("SET ROLE {}").format(r))
            cur.execute("CREATE TABLE geo._apply_smoke (api10 text, top_tvd_ft numeric)")
            cur.execute("INSERT INTO geo._apply_smoke VALUES ('smoke', 0)")
            cur.execute("RESET ROLE")
            for reader in READERS:
                _check(q("SELECT has_table_privilege(%s, 'geo._apply_smoke', 'SELECT')", (reader,)).fetchone()[0],
                       f"{reader} can read a table {login} creates")
            _check(q("SELECT count(*) FROM geo._apply_smoke").fetchone()[0] == 1,
                   "postgres reads the login's row")
            cur.execute(sql.SQL("SET ROLE {}").format(r))
            cur.execute("SAVEPOINT s")
            try:
                cur.execute("CREATE TABLE curated._apply_smoke (x int)")
                _check(False, f"{login} was ALLOWED to create in curated")
            except errors.InsufficientPrivilege:
                cur.execute("ROLLBACK TO SAVEPOINT s")
                _check(True, f"{login} refused CREATE in curated")
        finally:
            conn.rollback()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--login", help="existing LOGIN role to wire as a geo_rw member")
    ap.add_argument("--check", action="store_true",
                    help="privilege checks only: no DDL, no smoke test, nothing written")
    args = ap.parse_args()

    conn = get_connection()
    try:
        if args.check:
            conn.rollback()
            conn.read_only = True
        else:
            apply_schema(conn)
            if args.login:
                wire_login(conn, args.login)
        validate(conn, args.login, smoke=not args.check)
    finally:
        conn.close()
    if _failures:
        sys.exit(f"{len(_failures)} check(s) FAILED")
    print("all checks passed", flush=True)


if __name__ == "__main__":
    main()
