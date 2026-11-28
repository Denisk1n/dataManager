BEGIN;
CREATE TABLE IF NOT EXISTS linguistic_variables (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 name text NOT NULL UNIQUE CHECK (length(trim(name)) > 0),
 range_min double precision NOT NULL,
 range_max double precision NOT NULL,
 CHECK (range_min > '-Infinity'::float8 AND range_max < 'Infinity'::float8 AND range_min < range_max)
);
CREATE TABLE IF NOT EXISTS fuzzy_terms (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 variable_id bigint NOT NULL REFERENCES linguistic_variables(id),
 name text NOT NULL CHECK (length(trim(name)) > 0),
 type text NOT NULL CHECK (type IN ('triangular','trapezoidal','gaussian','tabular')),
 params jsonb NOT NULL,
 UNIQUE(variable_id,name)
);
CREATE TABLE IF NOT EXISTS import_batches (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 created_at timestamptz NOT NULL DEFAULT now(),
 source text NOT NULL
);
CREATE TABLE IF NOT EXISTS import_records (
 batch_id bigint NOT NULL REFERENCES import_batches(id),
 record_number integer NOT NULL,
 payload jsonb NOT NULL,
 accepted boolean NOT NULL DEFAULT false,
 error text,
 PRIMARY KEY(batch_id,record_number)
);
CREATE TABLE IF NOT EXISTS operation_log (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 created_at timestamptz NOT NULL DEFAULT now(),
 actor text NOT NULL DEFAULT current_user,
 operation text NOT NULL,
 details jsonb NOT NULL
);
COMMIT;
