-- Operator only: execute on the verified target database after review.
-- Set the password interactively with psql: \password photolab_demo
BEGIN;
CREATE ROLE photolab_demo LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION;
GRANT CONNECT ON DATABASE photolab_sql_restore TO photolab_demo;
GRANT USAGE ON SCHEMA photolab TO photolab_demo;
GRANT SELECT ON ALL TABLES IN SCHEMA photolab TO photolab_demo;
ALTER ROLE photolab_demo SET default_transaction_read_only = on;
ALTER ROLE photolab_demo SET statement_timeout = '120s';
ALTER ROLE photolab_demo SET lock_timeout = '5s';
COMMIT;
-- No sequence, write, schema CREATE or role membership privileges are granted.
