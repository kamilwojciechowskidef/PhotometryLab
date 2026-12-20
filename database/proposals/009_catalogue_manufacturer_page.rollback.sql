-- DRAFT ONLY: explicit rollback approval; psql autocommit, never -1 / BEGIN.
\set ON_ERROR_STOP on
\if :{?approved_database}
\else
  \echo 'Missing approved_database; nothing changed.'
  \quit 3
\endif
\if :{?approve_009}
\else
  \echo 'Missing explicit rollback approval; nothing changed.'
  \quit 3
\endif
SELECT current_database() = :'approved_database'
       AND :'approve_009' = 'DROP_CATALOGUE_INDEX_009'
       AND current_setting('transaction_read_only') = 'off' AS approved_target \gset
\if :approved_target
\else
  \echo 'Wrong target, approval, or read-only connection; nothing changed.'
  \quit 3
\endif
-- Operator must first verify the index belongs to this proposal using
-- pg_get_indexdef and pg_index (including INVALID remains of failed builds).
SET lock_timeout = '5s';
SET statement_timeout = '30min';
DROP INDEX CONCURRENTLY IF EXISTS photolab.photometries_manufacturer_file_id_idx;
DELETE FROM photolab.schema_migrations WHERE version = '009';
RESET lock_timeout;
RESET statement_timeout;
