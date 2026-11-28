-- Optional: run as the database owner with CREATEROLE. Set login credentials separately.
BEGIN;
DO $$ BEGIN
 IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='fuzzy_admin') THEN CREATE ROLE fuzzy_admin NOLOGIN; END IF;
 IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='fuzzy_app') THEN CREATE ROLE fuzzy_app NOLOGIN; END IF;
END $$;
GRANT USAGE ON SCHEMA public TO fuzzy_admin,fuzzy_app;
GRANT SELECT,INSERT,UPDATE,DELETE ON linguistic_variables,fuzzy_terms,import_batches,import_records,operation_log TO fuzzy_admin;
GRANT SELECT ON linguistic_variables,fuzzy_terms,import_batches,import_records,operation_log TO fuzzy_app;
GRANT INSERT ON linguistic_variables,fuzzy_terms,import_batches,import_records,operation_log TO fuzzy_app;
GRANT UPDATE ON linguistic_variables,fuzzy_terms,import_records TO fuzzy_app;
GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO fuzzy_admin,fuzzy_app;
COMMIT;
