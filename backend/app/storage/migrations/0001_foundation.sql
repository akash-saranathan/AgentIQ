-- 0001: foundation. Minimal app metadata so the health endpoint can prove the DB is writable.
-- Domain tables (customers, accounts, conversations, ...) arrive in later phases as new migrations.

CREATE TABLE app_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

INSERT INTO app_meta (key, value) VALUES ('schema_created_by', 'migration 0001_foundation');
