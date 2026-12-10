-- =============================================================================
-- 82_geo_schema.sql — writable workspace schema for the geologists
-- =============================================================================
-- geo holds interpretive geology produced OUTSIDE the ETL: formation tops,
-- grids, risk grades. A geologist connects from QGIS / DBeaver, reads the
-- warehouse like the land team does, and writes only here.
--
-- Ownership model (ETL never touches geo — like narvi.* and box_econ.*):
--   geo_rw    NOLOGIN group role: USAGE + CREATE on geo, plus membership in
--             analyst_ro (read curated / box). Members create and own their own
--             tables; there is no contract DDL here.
--   <login>   per-person LOGIN role (geo_<initials>), created by Michael with a
--             password set through psql \password (never in the repo), then
--             wired by scripts/apply_geo_schema.py --login <login>, which grants
--             geo_rw, lets postgres manage the login's objects, sets default
--             privileges so every table the login creates is readable by
--             analyst_ro and postgres, and sets the role guardrails.
--
-- Nothing in curated, box or the apps reads geo. A table here that should feed
-- the warehouse is promoted through a numbered sql file, never read in place.
--
-- Not exposed to the Supabase Data API: anon/authenticated get nothing here.
-- Idempotent.
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS geo AUTHORIZATION postgres;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'geo_rw') THEN
        CREATE ROLE geo_rw NOLOGIN;
    END IF;
END
$$;

GRANT USAGE, CREATE ON SCHEMA geo TO geo_rw;
GRANT analyst_ro TO geo_rw;

-- Readers: the analyst role sees everything written here.
GRANT USAGE ON SCHEMA geo TO analyst_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA geo TO analyst_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA geo
    GRANT SELECT ON TABLES TO analyst_ro;

-- Belt-and-braces: keep the schema off the Data API roles.
REVOKE ALL ON SCHEMA geo FROM PUBLIC, anon, authenticated;

COMMENT ON SCHEMA geo IS
    'Geologists'' workspace: tops, grids, risk grades written by geo_rw members '
    'from QGIS / DBeaver. Interpretive and owner-maintained; nothing in curated, '
    'box or the apps reads it. ETL and refresh_all() never touch this schema. '
    'See sql/82.';
